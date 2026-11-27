"""Frozen evaluation set: freeze it from eligible records, verify it, evaluate predictions against it.

Usage:
    # Preview (read-only, writes nothing, prints counts only): what freeze would select, by label and
    # language, for the evaluation set and the training pool, or the blockers
    python scripts/eval_set.py preview WORKING.csv --language en

    # Freeze (refuses and prints the blockers if the eligible pool is not ready). --language (repeatable)
    # restricts the set and its readiness checks to those languages; English-first V1 uses --language en.
    python scripts/eval_set.py freeze data/annotations/working/review_01_duplicates_resolved.csv \
        --out data/evaluation/eval_v1 [--language en] [--include-single-reviewed]

    # Freeze a schema 3 evaluation batch (protocol P6): quota selection over the staging order key
    python scripts/eval_set.py freeze WORKING3.csv --out DIR --language en --staging-log LOG.csv \
        --master MASTER.csv [--master ...] --preregistration P5_FILE [--quota N --quota-decision FILE]

    # Verify: unchanged, valid, still eligible, no consumed record, no overlap with a training CSV
    python scripts/eval_set.py verify data/evaluation/eval_v1/manifest.json \
        [--working CURRENT_WORKING_FILE] [--train TRAINING.csv]

evaluate is RETIRED: predictions from elsewhere are never scored (the model's training data cannot be
verified). Use scripts/eval_pipeline.py evaluate.

Eligible = approved by two independent annotators and passing every check (export_canonical), in
annotation schema 2. preview and verify --working also read a schema 3 working file
(its source_sentiment_label is never read); freeze takes it only in schema 3 mode (below). Sets frozen in format 1 are historical: they are never verified, evaluated or
compared here. preview, freeze and verify refuse a whole input holding any consumed record, in any
language, status or part, and refuse everything until the consumed registry is activated
(docs/decisions/consumed_registry.md).
approved_single_review records are excluded unless --include-single-reviewed is given; such a
set is marked NON-CANONICAL in its manifest and in every report. The set is the seeded test
part of split_dataset() on the eligible pool, so the remaining records are the training pool.

Freezing writes eval_set.csv (canonical columns; it holds text, so it stays in Git-ignored data/)
and manifest.json: selection rule, seed, source file hash, the set's sha256, and per member its
comment_id, label, language and the sha256 of its text and of its normalised text. Any later
change to the file, a member, its eligibility, or overlap with training data fails `verify`, and
eval_pipeline.py refuses a set that fails it. No text or record ID is printed.

Both files are written and verified in a staging folder next to --out, which is renamed to --out
only when both are valid. If anything fails, --out does not exist and the staging folder
(.<name>.incomplete-*) is kept for inspection; remove it by hand and rerun freeze.

Schema 3 freeze (P6; scripts/eval_selection.py) freezes a whole staged evaluation batch, not a split. It needs
--language en, the staging log, one --master per log entry and the dated pre-registration file (P5); it refuses
--include-single-reviewed. Records are walked in staging order ((log position, source row), never working-file or
worksheet order) up to the first record that is not final (C1, C2, D1); rejected, privacy-excluded, exact-duplicate
and pre-2019 candidates are listed with their reason; each label's quota (100, or 60-99 with --quota-decision, an
owner decision file, P-f) is filled in that order and later candidates are over_quota. It refuses, writing nothing,
unless every quota is filled and the pre-adjudication Cohen's kappa is at least 0.70 (P-c): five categories (the four
labels and uncertain) over every record with two valid original responses, rejected ones included, before adjudication
and selection (annotation.agreement); incomplete pairs are counted and left out. Every --master must leave columns
16-27 blank: the working file is the sole authoritative annotation record. The manifest also records
the rule, quota, cutoff, stop point, exclusions, kappa, and the SHA-256 of the P5 file, staging log and masters, and
per contributing source its record ID, file SHA-256 and usage-terms line. It never writes to its inputs (D3), and
refuses if any of them changes before the set is published.

Exit codes: 0 = ok, 1 = refused / not ready / verification failed, 2 = unreadable input.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.services.annotation import (  # noqa: E402
    ANNOTATION_SCHEMA, ANNOTATION_SCHEMA_3, DATA_USE_NOTICE, REJECTED, agreement, assess, export_canonical,
    schema_of,
)
from scripts import eval_selection as sel  # noqa: E402
from scripts.stage_eval_source import read_log  # noqa: E402
from backend.app.services.evaluation import (  # noqa: E402
    DEFAULT_RATIOS, DEFAULT_SEED, MIN_EVAL_PER_LABEL, MIN_EVAL_PER_LANGUAGE, split_dataset,
)
from scripts import consumed_registry as cr  # noqa: E402
from scripts.annotation_readiness import training_readiness  # noqa: E402
from scripts.dataset_manifest import file_sha256, text_sha256, write_json_once  # noqa: E402
from scripts.export_annotations import location_problem, publish_csv  # noqa: E402
from scripts.validate_dataset import (  # noqa: E402
    REQUIRED_COLUMNS, SENTIMENT_LABELS, SUPPORTED_LANGUAGES, DatasetReadError, load_dataset,
    normalise_for_duplicates, validate,
)

FORMAT = "centi-eval-set/2"  # format 1 includes the consumed eval_v1_en_01: never evaluable again
EVAL_CSV = "eval_set.csv"  # the only file name a frozen set may use: what is verified is what is scored
SCHEMA3_FREEZE_ARGS = (f"a {ANNOTATION_SCHEMA_3} working file is frozen only with --language en, --staging-log, "
                       "--master and --preregistration, never --include-single-reviewed. Nothing written.")
SCHEMA3_OPTIONS = ("staging_log", "master", "preregistration", "quota", "quota_decision")
NON_CANONICAL = "NON-CANONICAL: includes approved_single_review records (labels not independently verified)"


def eligible_pool(work: pd.DataFrame, include_single: bool) -> pd.DataFrame:
    cr.load()  # refuse before anything else
    if not schema_of(work.columns):  # schema 2 or 3 exactly; source_sentiment_label is never read
        raise DatasetReadError(f"not a {ANNOTATION_SCHEMA} or {ANNOTATION_SCHEMA_3} working file")
    return export_canonical(work, include_single_review=include_single)


def _dist(df: pd.DataFrame, languages) -> dict:
    """Record counts by label, language and label within language (zeros shown, never hidden)."""
    return {"records": len(df), "sentiment": {lb: int((df["sentiment"] == lb).sum()) for lb in SENTIMENT_LABELS},
            "by_language": {lg: {lb: int(((df["language"] == lg) & (df["sentiment"] == lb)).sum())
                                 for lb in SENTIMENT_LABELS} for lg in languages}}


def _same_records(a: pd.DataFrame, b: pd.DataFrame) -> bool:
    """The same rows and columns, in any order."""
    rows = lambda df: sorted(df[sorted(df.columns)].astype(str).itertuples(index=False, name=None))  # noqa: E731
    return sorted(a.columns) == sorted(b.columns) and rows(a) == rows(b)


def _select(work: pd.DataFrame, include_single: bool, languages) -> tuple[pd.DataFrame, dict, pd.Series | None]:
    """(eligible pool restricted to `languages`, readiness, seeded split or None). Eligibility itself is
    export_canonical() unchanged; the language filter only narrows it."""
    pool = eligible_pool(work, include_single)  # refuses if ANY row of work is consumed, before filtering
    cr.require_distinct(pool["comment_id"], pool["text"])
    pool = pool[pool["language"].isin(languages)].reset_index(drop=True)
    active = assess(work)[0]["status"] != REJECTED
    collected = {lg: int((active & (work["language"].str.strip() == lg)).sum()) for lg in languages}
    readiness = training_readiness(pool, collected, [], languages)
    split = split_dataset(pool, seed=DEFAULT_SEED) if readiness["ready"] else None
    return pool, readiness, split


def preview(work: pd.DataFrame, include_single: bool, languages=SUPPORTED_LANGUAGES) -> dict:
    """Read-only: what freeze would select (counts only, no text), and why it would refuse if it would."""
    languages = list(languages)
    pool, readiness, split = _select(work, include_single, languages)
    out = {"annotation_schema": schema_of(work.columns), "languages": languages, "seed": DEFAULT_SEED, "include_single_reviewed": include_single,
           "eligible_pool": _dist(pool, languages), "data_use_notice": DATA_USE_NOTICE,
           "ready": readiness["ready"], "blockers": readiness["blockers"]}
    if split is not None:
        out["evaluation_set"] = _dist(pool[split == "test"], languages)
        out["training_pool"] = _dist(pool[split != "test"], languages)
    return out


def freeze(work: pd.DataFrame, include_single: bool, source: Path,
           languages=SUPPORTED_LANGUAGES) -> tuple[list[str], pd.DataFrame, dict]:
    """(blockers, eval set, manifest). Blockers non-empty -> nothing may be written."""
    cr.load()  # refuse before anything else, as eligible_pool() does
    if schema_of(work.columns) == ANNOTATION_SCHEMA_3:
        raise ValueError(SCHEMA3_FREEZE_ARGS)  # freeze_schema3() is the schema 3 path
    languages = list(languages)
    pool, readiness, split = _select(work, include_single, languages)
    if not readiness["ready"]:
        return readiness["blockers"], pd.DataFrame(), {}
    test = pool[split == "test"].reset_index(drop=True)
    source_work, source_sha = cr.read_checked(source)
    if not _same_records(source_work, work):
        raise cr.ConsumedGuardError("dataset_changed")
    norm = normalise_for_duplicates(test["text"])
    manifest = {
        "consumed_registry": cr.load().identity,
        "format": FORMAT, "created": date.today().isoformat(), "canonical": not include_single,
        "warning": None if not include_single else NON_CANONICAL,
        "annotation_schema": ANNOTATION_SCHEMA, "data_use_notice": DATA_USE_NOTICE,
        "selection": {"rule": "export_canonical() eligible pool in the listed languages, test part of split_dataset()",
                      "languages": languages,
                      "include_single_reviewed": include_single, "seed": DEFAULT_SEED, "ratios": DEFAULT_RATIOS,
                      "eligible_pool": len(pool), "training_pool": int((split != "test").sum()),
                      "distribution": {"evaluation_set": _dist(test, languages),
                                       "training_pool": _dist(pool[split != "test"], languages)}},
        "source": {"path": str(source), "sha256": source_sha},
        "eval_csv": {"file": EVAL_CSV, "records": len(test)},
        "members": [{"comment_id": r.comment_id, "language": r.language, "sentiment": r.sentiment,
                     "text_sha256": text_sha256(r.text), "normalised_text_sha256": text_sha256(n)}
                    for r, n in zip(test.itertuples(), norm)],
    }
    return [], test, manifest


def _sha(path: Path) -> str:
    return cr.sha256(Path(path).read_bytes())


def freeze_schema3(work: pd.DataFrame, source: Path, staging_log: Path, masters: list[Path], preregistration: Path,
                   quota: int = sel.DEFAULT_QUOTA,
                   quota_decision: Path | None = None) -> tuple[list[str], pd.DataFrame, dict]:
    """(blockers, eval set, manifest) for a whole staged schema 3 batch. Blockers non-empty -> nothing may be
    written. Raises ValueError to refuse. Only reads its inputs (D3)."""
    cr.load()
    if schema_of(work.columns) != ANNOTATION_SCHEMA_3:
        raise ValueError(f"freeze_schema3 needs a {ANNOTATION_SCHEMA_3} working file")
    if not sel.MIN_QUOTA <= quota <= sel.DEFAULT_QUOTA:
        raise ValueError(f"--quota must be between {sel.MIN_QUOTA} and {sel.DEFAULT_QUOTA} per label")
    if (quota < sel.DEFAULT_QUOTA) != (quota_decision is not None):
        raise ValueError("a quota below 100 needs --quota-decision (a recorded owner decision, P-f), and only then")
    for path in (preregistration, quota_decision):
        if path is not None and not Path(path).is_file():
            raise ValueError(f"file not found: {path}")
    log_raw, log_rows = read_log(Path(staging_log))
    if not log_rows:
        raise ValueError("the staging log is missing or has no entries")
    frames, hashes = [], []
    for path in masters:
        data = Path(path).read_bytes()
        m = load_dataset(Path(path), data)
        if list(m.columns) == sel.MASTER_V3_COLUMNS:  # every row guarded before any selection
            cr.require_clean(m["record_id"], m["comment_text"])
        frames.append(m)
        hashes.append({"path": str(path), "sha256": cr.sha256(data)})
    kappa = agreement(work)  # five categories, before adjudication and selection; incomplete pairs left out
    if kappa["value"] is None or kappa["value"] < sel.MIN_KAPPA:
        raise ValueError(f"pre-adjudication Cohen's kappa {kappa['value']} over {kappa['records']} record(s) "
                         f"({kappa['incomplete_pairs']} incomplete pair(s) left out) is below {sel.MIN_KAPPA} or "
                         "undefined: the set is not frozen (P-c)")
    s = sel.select(work, log_rows, frames, quota)
    if not s["ready"]:
        stop = s["stop_position"]
        return ([f"label '{lb}': {k} of {quota} selected" for lb, k in s["filled"].items() if k < quota]
                + [f"selection stopped at collection-order position {stop} (staging-log position, source row), the "
                   "first record that is not final" if stop else "every staged record is resolved"]), pd.DataFrame(), {}
    test = s["members"]
    source_work, source_sha = cr.read_checked(source)
    if not _same_records(source_work, work):
        raise cr.ConsumedGuardError("dataset_changed")
    norm = normalise_for_duplicates(test["text"])
    languages = ["en"]
    manifest = {
        "consumed_registry": cr.load().identity,
        "format": FORMAT, "created": date.today().isoformat(), "canonical": True, "warning": None,
        "annotation_schema": ANNOTATION_SCHEMA_3, "data_use_notice": DATA_USE_NOTICE,
        "selection": {"rule": sel.RULE, "languages": languages, "include_single_reviewed": False,
                      "seed": DEFAULT_SEED, "ratios": None, "eligible_pool": len(test), "training_pool": 0,
                      "distribution": {"evaluation_set": _dist(test, languages),
                                       "training_pool": _dist(test.iloc[0:0], languages)},
                      "quota": quota,
                      "quota_decision": None if quota_decision is None else
                      {"path": str(quota_decision), "sha256": _sha(quota_decision)},
                      "cutoff": sel.CUTOFF, "stop_position": s["stop_position"],
                      "excluded": s["excluded"], "over_quota": s["over_quota"]},
        "kappa": kappa,
        "preregistration": {"path": str(preregistration), "sha256": _sha(preregistration)},
        "staging_log": {"path": str(staging_log), "sha256": cr.sha256(log_raw)},
        "masters": hashes,
        "sources": [{"source_decision_record_id": log_rows[i][2], "source_file_sha256": log_rows[i][3],
                     "staging_position": int(log_rows[i][0]),
                     "usage_terms": f"Usage terms recorded in {log_rows[i][2]}; this is not a claim of permission."}
                    for i in s["member_entries"]],
        "source": {"path": str(source), "sha256": source_sha},
        "eval_csv": {"file": EVAL_CSV, "records": len(test)},
        "members": [{"comment_id": r.comment_id, "language": r.language, "sentiment": r.sentiment,
                     "text_sha256": text_sha256(r.text), "normalised_text_sha256": text_sha256(n)}
                    for r, n in zip(test.itertuples(), norm)],
    }
    return [], test, manifest


def verify(manifest_path: Path, working: pd.DataFrame | None = None, train: pd.DataFrame | None = None) -> list[str]:
    """Every reason the frozen set can no longer be trusted (empty = ok). Counts only, never IDs."""
    return inspect_set(manifest_path, working, train)[0]


def inspect_set(manifest_path: Path, working: pd.DataFrame | None = None,
                train: pd.DataFrame | None = None) -> tuple[list[str], dict | None]:
    """(problems, {manifest_sha256, frame}): the frame is parsed from the bytes that were verified. Re-runs the
    consumed-record guard on every member, and on every row of `working` and `train` when they are given."""
    cr.load()  # refuse before reading
    raw = manifest_path.read_bytes()
    m = json.loads(raw.decode("utf-8"))
    if m.get("format") != FORMAT:
        return [f"{manifest_path}: not a {FORMAT} manifest (format 1 sets are historical and never evaluated again)"], None
    if m["eval_csv"]["file"] != EVAL_CSV:
        return [f"the manifest must name {EVAL_CSV} as its evaluation file"], None
    csv = manifest_path.parent / EVAL_CSV
    if not csv.is_file():
        return [f"evaluation set file missing: {csv}"], None
    data = csv.read_bytes()
    problems = []
    if cr.sha256(data) != m["eval_csv"]["sha256"]:
        problems.append("eval_set.csv changed since it was frozen (sha256 differs)")
    df = load_dataset(csv, data)
    if list(df.columns) != REQUIRED_COLUMNS:
        return problems + ["eval_set.csv does not have the canonical columns"], None
    if errors := validate(df)[0]:  # their text lists IDs, so only the count is reported
        problems.append(f"eval_set.csv invalid: {len(errors)} validation error(s)")
    cr.require_frame(df)
    cr.require_distinct(df["comment_id"], df["text"])
    cr.require_clean([x["comment_id"] for x in m["members"]], hashes=[x["text_sha256"] for x in m["members"]])
    members = {x["comment_id"]: x for x in m["members"]}
    if not len(members) == len(m["members"]) == m["eval_csv"]["records"] == len(df):
        problems.append("member and record counts disagree")
    now = {r.comment_id: (r.language, r.sentiment, text_sha256(r.text), text_sha256(n))
           for r, n in zip(df.itertuples(), normalise_for_duplicates(df["text"]))}
    if set(now) != set(members):
        problems.append(f"members added or removed: {len(set(now) ^ set(members))}")
    fields = ("language", "sentiment", "text_sha256", "normalised_text_sha256")
    changed = [i for i in set(now) & set(members) if now[i] != tuple(members[i][k] for k in fields)]
    if changed:
        problems.append(f"members changed (text, label or language): {len(changed)}")
    if working is not None:
        pool = eligible_pool(working, m["selection"]["include_single_reviewed"])
        cr.require_distinct(pool["comment_id"], pool["text"])
        still = {(r.comment_id, r.sentiment, text_sha256(r.text)) for r in pool.itertuples()}
        gone = [i for i, x in members.items() if (i, x["sentiment"], x["text_sha256"]) not in still]
        if gone:
            problems.append(f"members no longer eligible, or changed, in the working file: {len(gone)}")
    if train is not None:
        if not set(REQUIRED_COLUMNS) <= set(train.columns):
            return problems + ["training file needs comment_id and text columns"], None
        if train.empty:
            return problems + ["training file has no records, so leakage cannot be checked"], None
        cr.require_frame(train)
        ids = set(train["comment_id"].str.strip()) & set(members)
        hashes = {x["normalised_text_sha256"] for x in members.values()}
        dup = sum(text_sha256(t) in hashes for t in normalise_for_duplicates(train["text"]))
        if ids:
            problems.append(f"LEAKAGE: evaluation comment_id(s) in the training file: {len(ids)}")
        if dup:
            problems.append(f"LEAKAGE: training record(s) with the same normalised text as an evaluation record: {dup}")
    return problems, {"manifest_sha256": cr.sha256(raw), "frame": df}


def evaluation_report(*args, **kwargs) -> dict:
    """RETIRED: refuses before reading anything. Predictions from elsewhere are never scored."""
    raise ValueError(cr.EXTERNAL_SCORING_RETIRED)


def sample_warnings(counts: dict[str, dict[str, int]], languages) -> list[str]:
    """Why metrics on these per-language/label counts would mislead; only the set's `languages` are judged."""
    warnings = []
    for lb in SENTIMENT_LABELS:
        n = sum(counts[lg][lb] for lg in languages)
        if n == 0:
            warnings.append(f"label '{lb}': no records; its recall and F1 cannot be measured, so macro averages "
                            "are undefined or incomplete. Do not compare models on this set")
        elif n < MIN_EVAL_PER_LABEL:
            warnings.append(f"label '{lb}': only {n} record(s) (< {MIN_EVAL_PER_LABEL}); its metrics are unreliable")
    for lg in languages:
        c = counts[lg]
        if (n := sum(c.values())) < MIN_EVAL_PER_LANGUAGE:
            warnings.append(f"language '{lg}': only {n} record(s) (< {MIN_EVAL_PER_LANGUAGE}); do not quote its "
                            "metrics as reliable")
        if empty := [lb for lb, k in c.items() if k == 0]:
            warnings.append(f"language '{lg}': no record(s) for {empty}")
    return warnings


def main(argv: list[str] | None = None) -> int:
    given = sys.argv[1:] if argv is None else [str(a) for a in argv]
    if "evaluate" in given:  # before parsing and before the registry is needed
        print(f"REFUSED: {cr.EXTERNAL_SCORING_RETIRED}", file=sys.stderr)
        return 1
    return _main(given)


@cr.guarded_cli
def _main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Frozen evaluation set (no text printed).")
    parser.add_argument("mode", choices=["preview", "freeze", "verify"])
    parser.add_argument("file", type=Path, help="preview/freeze: working file; verify: manifest.json")
    parser.add_argument("--language", action="append", choices=SUPPORTED_LANGUAGES,
                        help="preview/freeze: only this language (repeatable; default: all four). English-first: en")
    parser.add_argument("--out", type=Path, help="freeze: new folder under data/")
    parser.add_argument("--include-single-reviewed", action="store_true",
                        help="freeze: allow approved_single_review records (marks the set NON-CANONICAL)")
    parser.add_argument("--staging-log", type=Path, help="schema 3 freeze: the staging log")
    parser.add_argument("--master", type=Path, action="append",
                        help="schema 3 freeze: master record file v3 (repeat: one per staging-log entry)")
    parser.add_argument("--preregistration", type=Path, help="schema 3 freeze: the dated pre-registration file (P5)")
    parser.add_argument("--quota", type=int, help="schema 3 freeze: records per label (default 100; 60-99 needs "
                        "--quota-decision)")
    parser.add_argument("--quota-decision", type=Path, help="schema 3 freeze: owner decision file for --quota < 100")
    parser.add_argument("--working", type=Path, help="verify: current working file (members must still be eligible)")
    parser.add_argument("--train", type=Path, help="verify: training CSV to check for leakage")
    args = parser.parse_args(argv)
    if args.language and args.mode not in ("preview", "freeze"):
        parser.error("--language applies to preview and freeze only (a frozen set records its languages)")
    languages = sorted(set(args.language), key=SUPPORTED_LANGUAGES.index) if args.language else SUPPORTED_LANGUAGES
    try:
        if args.mode == "preview":
            report = preview(cr.load_checked(args.file), args.include_single_reviewed, languages)
        elif args.mode == "freeze":
            return _freeze(args, languages)
        else:
            problems = verify(args.file, _working(args.working), cr.load_checked(args.train) if args.train else None)
            print("\n".join(f"  - {p}" for p in problems) or "OK: the frozen evaluation set is unchanged and valid.")
            return 1 if problems else 0
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:  # OSError: e.g. manifest missing
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


def _working(path: Path | None) -> pd.DataFrame | None:
    return cr.load_checked(path) if path else None


def _freeze(args, languages) -> int:
    if not args.out:
        print("ERROR: freeze needs --out FOLDER", file=sys.stderr)
        return 1
    if args.out.exists():
        print(f"ERROR: already exists, nothing written: {args.out}", file=sys.stderr)
        return 1
    if problem := location_problem(args.out / "eval_set.csv"):
        print(f"ERROR: {problem}", file=sys.stderr)
        return 1
    work = cr.load_checked(args.file)
    schema3 = schema_of(work.columns) == ANNOTATION_SCHEMA_3
    inputs = []  # (path, sha256) of every other input that must not change before the rename
    if schema3:
        if set(args.language or ()) != {"en"} or args.include_single_reviewed or not (
                args.staging_log and args.master and args.preregistration):
            raise ValueError(SCHEMA3_FREEZE_ARGS)
        blockers, test, manifest = freeze_schema3(
            work, args.file, args.staging_log, args.master, args.preregistration,
            sel.DEFAULT_QUOTA if args.quota is None else args.quota, args.quota_decision)
        if not blockers:
            q = manifest["selection"]["quota_decision"]
            inputs = [(Path(x["path"]), x["sha256"])
                      for x in (manifest["staging_log"], manifest["preregistration"], *manifest["masters"], *[q] * bool(q))]
    else:
        if any(getattr(args, o) is not None for o in SCHEMA3_OPTIONS):
            raise ValueError("--staging-log, --master, --preregistration, --quota and --quota-decision apply to a "
                             f"{ANNOTATION_SCHEMA_3} working file only")
        blockers, test, manifest = freeze(work, args.include_single_reviewed, args.file, languages)
    if blockers:
        print("NOT READY: no evaluation set frozen, nothing written. Blockers:")
        print("\n".join(f"  - {b}" for b in blockers))
        return 1
    # Both files are written and verified in a new staging folder, which only then becomes --out in one
    # rename. A failure leaves nothing at --out, so a partial set can never pass for a frozen one.
    args.out.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{args.out.name}.incomplete-", dir=args.out.parent))
    try:
        csv = staging / "eval_set.csv"
        publish_csv(test, csv)
        manifest["eval_csv"]["sha256"] = file_sha256(csv)
        write_json_once(manifest, staging / "manifest.json")
        if problems := verify(staging / "manifest.json"):
            raise ValueError("the staged set failed verification: " + "; ".join(problems))
        cr.require_unchanged(args.file, manifest["source"]["sha256"])
        for path, sha in inputs:
            cr.require_unchanged(path, sha, "source_changed")
        if args.out.exists():  # shortcut: check-then-rename; Windows also refuses an existing folder itself
            raise FileExistsError(f"{args.out} appeared while freezing")
        os.rename(staging, args.out)
    except (OSError, ValueError, DatasetReadError) as exc:
        print(f"ERROR: nothing frozen at {args.out}: {exc}\nThe incomplete files were kept in {staging} for "
              "inspection; they are not a frozen set. Remove that folder by hand, then rerun freeze.", file=sys.stderr)
        return 1
    d = manifest["selection"]["distribution"]
    if schema3:
        sl, k = manifest["selection"], manifest["kappa"]
        reasons = {r: sum(x["reason"] == r for x in sl["excluded"]) for r in sorted({x["reason"] for x in sl["excluded"]})}
        print(f"Frozen {len(test)} records (en; schema 3; quota {sl['quota']} per label) in {args.out}\n"
              f"  evaluation set by label: {d['evaluation_set']['sentiment']}\n"
              f"  excluded by reason: {reasons}\n  over quota: {len(sl['over_quota'])}\n"
              f"  pre-adjudication kappa (5 categories): {k['value']:.3f} over {k['records']} records; "
              f"incomplete pairs left out: {k['incomplete_pairs']}\n{DATA_USE_NOTICE}")
        print("\n".join(x["usage_terms"] for x in manifest["sources"]))
        return 0
    print(f"Frozen {len(test)} records ({', '.join(languages)}; seed {DEFAULT_SEED}) in {args.out}\n"
          f"  evaluation set by label: {d['evaluation_set']['sentiment']}\n"
          f"  training pool by label:  {d['training_pool']['sentiment']}"
          + (f"\n{NON_CANONICAL}" if manifest["warning"] else "")
          + f"\n{DATA_USE_NOTICE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
