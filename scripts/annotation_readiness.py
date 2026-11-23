"""Annotation quality and training-readiness audit for Centi V1 (read-only, local).

Usage:
    python scripts/annotation_readiness.py data/annotations/twitter_x_196_batch.csv \
        data/datasets/twitter_x_reviews_pilot.csv [--include-single-reviewed] [--policy v1|multilingual]

Each file is either an annotation working file (the template's columns) or a canonical
dataset (comment_id,text,language,sentiment). Only annotation files can hold reviewed
labels: a record's label counts as reviewed only when assess() says it is approved and
valid. A canonical file has no review metadata, so its `sentiment` is reported as an
unverified label and none of its records are eligible. Source labels kept in `notes`, and a
schema 3 file's source_sentiment_label, are never read. Nothing is changed, approved, rejected or labelled.

Training readiness is judged on the records export_annotations.py would export, using
the existing safeguards (validator, MIN_TRAINING_ROWS, split_dataset, assess_adequacy).
Prints counts, comment IDs and problem descriptions only, never comment text.

Language scope (docs/decisions/d8_v1_english_only_readiness.md): the default policy `v1` judges
readiness on the eligible English records only; eligible records in other languages are reported
separately and never counted. `multilingual` is the future release's policy: all four languages.
Every threshold and safeguard is the same under both policies.

It refuses (exit 1, no report) if any record of any file is consumed, and until the consumed registry
is activated (docs/decisions/consumed_registry.md).

Exit codes: 0 = ready for a meaningful experiment, 1 = not ready (blockers listed),
2 = a file is missing, unreadable or has unexpected columns.
"""

from __future__ import annotations

import argparse
import math
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.services.annotation import (  # noqa: E402
    ANNOTATION_SCHEMA, DATA_USE_NOTICE, REJECTED, assess, export_canonical, progress, schema_of,
)
from backend.app.services.evaluation import (  # noqa: E402
    DEFAULT_RATIOS, MIN_EVAL_PER_LABEL, MIN_EVAL_PER_LANGUAGE, SplitError, assess_adequacy, split_dataset,
)
from scripts.audit_cross_batch_duplicates import cross_batch_problems, find_cross_duplicates, load_batch  # noqa: E402
from scripts import consumed_registry as cr  # noqa: E402
from scripts.consumed_registry import guarded_cli, load_checked, require_frame  # noqa: E402
from scripts.validate_dataset import (  # noqa: E402
    MIN_TRAINING_ROWS, REQUIRED_COLUMNS, SENTIMENT_LABELS, SUPPORTED_LANGUAGES, DatasetReadError,
    normalise_for_duplicates, validate,
)

# Reviewed records a label or language needs before a 15% test split can plausibly hold
# the minimum the evaluation requires (derived from the existing thresholds, not new ones).
NEEDED_PER_LABEL = math.ceil(MIN_EVAL_PER_LABEL / DEFAULT_RATIOS["test"])
NEEDED_PER_LANGUAGE = math.ceil(MIN_EVAL_PER_LANGUAGE / DEFAULT_RATIOS["test"])
MAX_IDS = 10  # IDs listed per problem type
# Languages each readiness policy requires (decision D8). Only the language scope differs.
POLICIES = {"v1": ["en"], "multilingual": SUPPORTED_LANGUAGES}


def _ids(series: pd.Series) -> list[str]:
    return sorted(series.tolist())


def audit_annotation_file(df: pd.DataFrame, include_single: bool) -> tuple[dict, pd.DataFrame]:
    """Counts, problems and eligibility for one working file, plus its exportable records."""
    state, issues = assess(df)
    report = progress(df)
    ids = df["comment_id"].str.strip().where(lambda s: s != "", "(no id)")
    active = state["status"] != REJECTED
    problems = defaultdict(list)
    for issue in issues:
        problems[issue["problem"]].append(issue["record"])
    approved = state["approved"] & (include_single | ~state["single"])
    reviewed = df.loc[approved, "adjudicated_label"].str.strip()
    out = {
        "schema": "annotation",
        "annotation_schema": schema_of(df.columns),  # centi-annotation/2 or /3
        "records": len(df),
        "language": report["by_language"],
        "status": {k: report["totals"][k] for k in ("pending_review", "annotated", "approved",
                                                     "approved_single_review", "approval_blocked",
                                                     "rejected", "uncertain", "invalid_status")},
        "reviewed_labels": {lb: int((reviewed == lb).sum()) for lb in SENTIMENT_LABELS},
        "unverified_labels": None,
        "disagreements": _ids(ids[state["disagreement"]]),
        "needs_adjudication": _ids(ids[active & state["annotated"] & ~state["adjudicated"]]),
        "missing_explanation": sorted({r for p, rs in problems.items() if "in notes (" in p for r in rs}),
        "problems": dict(problems),
        "eligible": int(approved.sum()),
        "ineligible": int((~approved).sum()),
    }
    return out, export_canonical(df, include_single_review=include_single)


def audit_canonical_file(df: pd.DataFrame) -> dict:
    """A canonical file has no review trail: its labels are unverified and nothing is eligible."""
    lang, label = df["language"].str.strip(), df["sentiment"].str.strip()
    cid, norm = df["comment_id"].str.strip(), normalise_for_duplicates(df["text"])
    problems = {}
    if (dup := cid[(cid != "") & cid.duplicated(keep=False)]).any():
        problems["duplicate comment_id"] = sorted(set(dup))
    if (dup := cid[(norm != "") & norm.duplicated(keep=False)]).any():
        problems["duplicate text (same after case, spacing and Unicode normalisation)"] = _ids(dup)
    return {
        "schema": "canonical (no review metadata)",
        "records": len(df),
        "language": {lg: {"collected": int((lang == lg).sum())} for lg in SUPPORTED_LANGUAGES}
        | {"missing_or_unsupported": {"collected": int((~lang.isin(SUPPORTED_LANGUAGES)).sum())}},
        "status": {"no_review_metadata": len(df)},
        "reviewed_labels": dict.fromkeys(SENTIMENT_LABELS, 0),
        "unverified_labels": {lb: int((label == lb).sum()) for lb in SENTIMENT_LABELS},
        "disagreements": [], "needs_adjudication": [], "missing_explanation": [],
        "problems": problems,
        "eligible": 0,
        "ineligible": len(df),
    }


def training_readiness(pool: pd.DataFrame, collected: dict[str, int], cross: list[str],
                       languages=SUPPORTED_LANGUAGES) -> dict:
    """Blockers to a meaningful experiment on the eligible pool for `languages` (empty list = ready).
    `languages` only narrows which languages need enough records; eligibility is decided before this."""
    blockers = []
    if cross:
        blockers.append(f"{len(cross)} unresolved cross-file duplicate/ID problem(s); resolve before combining")
    n = len(pool)
    if n == 0:
        blockers.append("no reviewed records are eligible for training")
    elif n < MIN_TRAINING_ROWS:
        blockers.append(f"only {n} eligible record(s) (< {MIN_TRAINING_ROWS} minimum for a real experiment)")
    if n and (errors := validate(pool)[0]):
        blockers.append("combined eligible records fail validation: " + "; ".join(errors))
    lang, label = pool["language"], pool["sentiment"]
    for lb in SENTIMENT_LABELS:
        if (k := int((label == lb).sum())) < NEEDED_PER_LABEL:
            blockers.append(f"label '{lb}': {k} eligible (need about {NEEDED_PER_LABEL} for {MIN_EVAL_PER_LABEL} "
                            "in validation and in test)")
    for lg in languages:
        k = int((lang == lg).sum())
        if k < NEEDED_PER_LANGUAGE:
            note = (f"; only {collected[lg]} collected across all files (cross-file duplicates counted twice), "
                    "so even full approval is insufficient "
                    f"for meaningful '{lg}' evaluation") if collected[lg] < NEEDED_PER_LANGUAGE else ""
            blockers.append(f"language '{lg}': {k} eligible (need about {NEEDED_PER_LANGUAGE} for "
                            f"{MIN_EVAL_PER_LANGUAGE} in test){note}")
    empty_cells = [f"{lg}/{lb}" for lg in languages for lb in SENTIMENT_LABELS
                   if not ((lang == lg) & (label == lb)).any()]
    split_feasible = False
    if n:
        try:
            split = split_dataset(pool)
            split_feasible = True
            blockers += [f"held-out data too small: {r}" for r in assess_adequacy(pool, split, languages)]
        except SplitError as exc:
            blockers.append(f"stratified train/validation/test split not possible: {exc}")
    else:
        blockers.append("stratified train/validation/test split not possible: no eligible records")
    return {"eligible_records": n, "split_feasible": split_feasible, "empty_language_label_cells": empty_cells,
            "blockers": list(dict.fromkeys(blockers)), "ready": not blockers}


def build_report(paths: list[Path], include_single: bool = False, policy: str = "v1") -> dict:
    """Read every file (never written) and assemble the readiness report for `policy` (see POLICIES).
    Raises DatasetReadError."""
    cr.load()  # refuse first, also for an empty list of files
    languages = POLICIES[policy]
    files, pools = {}, []
    for path in paths:
        df = load_checked(path)
        if schema_of(df.columns):  # schema 2 or 3; source_sentiment_label is never read
            files[path.name], pool = audit_annotation_file(df, include_single)
            if schema_of(df.columns) == ANNOTATION_SCHEMA:  # schema 3 is evaluation-only, never a training pool
                pools.append(pool)
        elif sorted(df.columns) == sorted(REQUIRED_COLUMNS):
            files[path.name] = audit_canonical_file(df)
        else:
            raise DatasetReadError(f"{path}: unexpected columns; expected {REQUIRED_COLUMNS} "
                                   "or the annotation template's columns")
    cross_pairs, cross = [], []
    if len(paths) > 1:
        batches = {p.name: require_frame(load_batch(p)) for p in paths}  # a second read: checked again
        cross_pairs, cross = find_cross_duplicates(batches), cross_batch_problems(batches)
    pool = pd.concat(pools, ignore_index=True) if pools else pd.DataFrame(columns=REQUIRED_COLUMNS)
    # Out-of-scope eligible records are reported, never counted toward any minimum.
    in_scope = pool["language"].isin(languages)
    outside = {lg: int(n) for lg, n in pool.loc[~in_scope, "language"].value_counts().sort_index().items()}
    pool = pool[in_scope].reset_index(drop=True)
    collected = {lg: sum(f["language"][lg]["collected"] for f in files.values()) for lg in languages}
    training = training_readiness(pool, collected, cross, languages)
    return {"files": files, "include_single_reviewed": include_single, "policy": policy,
            "languages": list(languages), "cross_file": {"pairs": cross_pairs, "problems": cross},
            "training": training | {"eligible_outside_scope": outside}}


def render(report: dict) -> str:
    lines = ["# Centi V1 annotation quality and training readiness", "",
             "Counts and comment IDs only; no comment text. Reviewed labels = approved, valid records only.",
             "Unverified labels (canonical files without review metadata) are never counted as reviewed.",
             "", DATA_USE_NOTICE]
    for name, f in report["files"].items():
        lines += ["", f"## {name} ({f['schema']})", "", f"- Records: {f['records']}",
                  "- Languages: " + ", ".join(f"{lg} {c['collected']}" for lg, c in f["language"].items()),
                  "- Status: " + ", ".join(f"{k} {v}" for k, v in f["status"].items()),
                  "- Reviewed labels: " + ", ".join(f"{k} {v}" for k, v in f["reviewed_labels"].items())]
        if f["unverified_labels"] is not None:
            lines.append("- Unverified labels (NOT reviewed): "
                         + ", ".join(f"{k} {v}" for k, v in f["unverified_labels"].items()))
        for key, title in (("disagreements", "Annotator disagreements"),
                           ("needs_adjudication", "Needs adjudication"),
                           ("missing_explanation", "Missing required explanation in notes")):
            lines.append(f"- {title}: {len(f[key])} {f[key][:MAX_IDS] if f[key] else ''}".rstrip())
        lines.append(f"- Eligible for canonical export: {f['eligible']}; ineligible: {f['ineligible']}")
        lines.append(f"- Problems by type ({len(f['problems'])}):" if f["problems"] else "- Problems: none")
        lines += [f"  - {p}: {len(ids)} {sorted(ids)[:MAX_IDS]}" for p, ids in f["problems"].items()]

    pairs = report["cross_file"]["pairs"]
    lines += ["", "## Cross-file duplicate candidates", "",
              f"- Pairs: {len(pairs)} (exact {sum(p['match'] == 'exact' for p in pairs)}; "
              f"resolved {sum(p['resolved'] for p in pairs)})"]
    lines += [f"  - {p['id_a']} <-> {p['id_b']}: {p['match']}, "
              + ("resolved" if p["resolved"] else "UNRESOLVED") for p in pairs]

    t = report["training"]
    single = "including" if report["include_single_reviewed"] else "excluding"
    outside = ", ".join(f"{lg} {n}" for lg, n in t["eligible_outside_scope"].items()) or "none"
    lines += ["", f"## Training readiness ({single} single-reviewed records)", "",
              f"- Policy: {report['policy']} (languages required: {', '.join(report['languages'])})",
              f"- Eligible records: {t['eligible_records']}",
              f"- Eligible records outside this policy's languages (not counted, not validated): {outside}",
              f"- Stratified split feasible: {'yes' if t['split_feasible'] else 'no'}",
              f"- Language/label combinations with no eligible record ({len(t['empty_language_label_cells'])}): "
              + (", ".join(t["empty_language_label_cells"]) or "none"),
              f"- RESULT: {'READY' if t['ready'] else 'NOT READY'}"]
    lines += [f"  - {b}" for b in t["blockers"]]
    return "\n".join(lines) + "\n"


@guarded_cli
def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Annotation quality and training-readiness audit (read-only).")
    parser.add_argument("files", type=Path, nargs="+", help="annotation working files and/or canonical datasets")
    parser.add_argument("--include-single-reviewed", action="store_true",
                        help="count approved_single_review records as eligible (as the export flag does)")
    parser.add_argument("--policy", choices=POLICIES, default="v1",
                        help="v1 (default): English-only V1 readiness; multilingual: en, hi, es and ru (future release)")
    args = parser.parse_args(argv)
    if len({p.resolve() for p in args.files}) < len(args.files) or len({p.name for p in args.files}) < len(args.files):
        parser.error("give each file once, with distinct file names")
    try:
        report = build_report(args.files, args.include_single_reviewed, args.policy)
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(render(report), end="")
    return 0 if report["training"]["ready"] else 1


if __name__ == "__main__":
    sys.exit(main())
