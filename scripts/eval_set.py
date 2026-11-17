"""Frozen evaluation set: freeze it from eligible records, verify it, evaluate predictions against it.

Usage:
    # Freeze (refuses and prints the blockers if the eligible pool is not ready)
    python scripts/eval_set.py freeze data/annotations/working/review_01_duplicates_resolved.csv \
        --out data/evaluation/eval_v1 [--include-single-reviewed]

    # Verify: unchanged, valid, still eligible, no overlap with a training CSV
    python scripts/eval_set.py verify data/evaluation/eval_v1/manifest.json \
        [--working CURRENT_WORKING_FILE] [--train TRAINING.csv]

    # Evaluate an external model's predictions (CSV: comment_id,predicted) on the frozen set; --train is
    # that model's training CSV and is required, so leakage is always checked. For TF-IDF, prefer
    # scripts/eval_pipeline.py, which also trains and records model and dataset provenance.
    python scripts/eval_set.py evaluate data/evaluation/eval_v1/manifest.json predictions.csv --train TRAINING.csv

Eligible = approved by two independent annotators and passing every check (export_canonical).
approved_single_review records are excluded unless --include-single-reviewed is given; such a
set is marked NON-CANONICAL in its manifest and in every report. The set is the seeded test
part of split_dataset() on the eligible pool, so the remaining records are the training pool.

Freezing writes eval_set.csv (canonical columns; it holds text, so it stays in Git-ignored data/)
and manifest.json: selection rule, seed, source file hash, the set's sha256, and per member its
comment_id, label, language and the sha256 of its text and of its normalised text. Any later
change to the file, a member, its eligibility, or overlap with training data fails `verify`, and
`evaluate` refuses to run on a set that fails it. No text is printed.

Both files are written and verified in a staging folder next to --out, which is renamed to --out
only when both are valid. If anything fails, --out does not exist and the staging folder
(.<name>.incomplete-*) is kept for inspection; remove it by hand and rerun freeze.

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

from backend.app.services.annotation import ANNOTATION_COLUMNS, REJECTED, assess, export_canonical  # noqa: E402
from backend.app.services.evaluation import (  # noqa: E402
    DEFAULT_RATIOS, DEFAULT_SEED, MIN_EVAL_PER_LABEL, MIN_EVAL_PER_LANGUAGE, evaluate_predictions, split_dataset,
)
from scripts.annotation_readiness import training_readiness  # noqa: E402
from scripts.dataset_manifest import file_sha256, text_sha256, write_json_once  # noqa: E402
from scripts.export_annotations import location_problem, publish_csv  # noqa: E402
from scripts.validate_dataset import (  # noqa: E402
    REQUIRED_COLUMNS, SENTIMENT_LABELS, SUPPORTED_LANGUAGES, DatasetReadError, load_dataset,
    normalise_for_duplicates, validate,
)

FORMAT = "centi-eval-set/1"
NON_CANONICAL = "NON-CANONICAL: includes approved_single_review records (labels not independently verified)"


def eligible_pool(work: pd.DataFrame, include_single: bool) -> pd.DataFrame:
    if sorted(work.columns) != sorted(ANNOTATION_COLUMNS):
        raise DatasetReadError("not an annotation working file")
    return export_canonical(work, include_single_review=include_single)


def freeze(work: pd.DataFrame, include_single: bool, source: Path) -> tuple[list[str], pd.DataFrame, dict]:
    """(blockers, eval set, manifest). Blockers non-empty -> nothing may be written."""
    pool = eligible_pool(work, include_single)
    active = assess(work)[0]["status"] != REJECTED
    collected = {lg: int((active & (work["language"].str.strip() == lg)).sum()) for lg in SUPPORTED_LANGUAGES}
    readiness = training_readiness(pool, collected, [])
    if not readiness["ready"]:
        return readiness["blockers"], pd.DataFrame(), {}
    split = split_dataset(pool, seed=DEFAULT_SEED)
    test = pool[split == "test"].reset_index(drop=True)
    norm = normalise_for_duplicates(test["text"])
    manifest = {
        "format": FORMAT, "created": date.today().isoformat(), "canonical": not include_single,
        "warning": None if not include_single else NON_CANONICAL,
        "selection": {"rule": "export_canonical() eligible pool, test part of split_dataset()",
                      "include_single_reviewed": include_single, "seed": DEFAULT_SEED, "ratios": DEFAULT_RATIOS,
                      "eligible_pool": len(pool), "training_pool": int((split != "test").sum())},
        "source": {"path": str(source), "sha256": file_sha256(source)},
        "eval_csv": {"file": "eval_set.csv", "records": len(test)},
        "members": [{"comment_id": r.comment_id, "language": r.language, "sentiment": r.sentiment,
                     "text_sha256": text_sha256(r.text), "normalised_text_sha256": text_sha256(n)}
                    for r, n in zip(test.itertuples(), norm)],
    }
    return [], test, manifest


def verify(manifest_path: Path, working: pd.DataFrame | None = None, train: pd.DataFrame | None = None) -> list[str]:
    """Every reason the frozen set can no longer be trusted (empty = ok)."""
    m = json.loads(manifest_path.read_text(encoding="utf-8"))
    if m.get("format") != FORMAT:
        return [f"{manifest_path}: not an evaluation-set manifest"]
    csv = manifest_path.parent / m["eval_csv"]["file"]
    if not csv.is_file():
        return [f"evaluation set file missing: {csv}"]
    problems = []
    if file_sha256(csv) != m["eval_csv"]["sha256"]:
        problems.append("eval_set.csv changed since it was frozen (sha256 differs)")
    df = load_dataset(csv)
    if list(df.columns) != REQUIRED_COLUMNS:
        return problems + ["eval_set.csv does not have the canonical columns"]
    errors, _ = validate(df)
    problems += [f"eval_set.csv invalid: {e}" for e in errors]
    members = {x["comment_id"]: x for x in m["members"]}
    now = {r.comment_id: (r.language, r.sentiment, text_sha256(r.text)) for r in df.itertuples()}
    if set(now) != set(members):
        problems.append(f"members added or removed: {sorted(set(now) ^ set(members))[:10]}")
    changed = [i for i in set(now) & set(members)
               if now[i] != (members[i]["language"], members[i]["sentiment"], members[i]["text_sha256"])]
    if changed:
        problems.append(f"members changed (text, label or language): {sorted(changed)[:10]}")
    if working is not None:
        pool = eligible_pool(working, m["selection"]["include_single_reviewed"])
        still = {(r.comment_id, r.sentiment, text_sha256(r.text)) for r in pool.itertuples()}
        gone = [i for i, x in members.items() if (i, x["sentiment"], x["text_sha256"]) not in still]
        if gone:
            problems.append(f"members no longer eligible, or changed, in the working file: {len(gone)} {sorted(gone)[:10]}")
    if train is not None:
        if not set(REQUIRED_COLUMNS) <= set(train.columns):
            return problems + ["training file needs comment_id and text columns"]
        ids = sorted(set(train["comment_id"].str.strip()) & set(members))
        hashes = {x["normalised_text_sha256"] for x in members.values()}
        dup = train["comment_id"][[text_sha256(t) in hashes for t in normalise_for_duplicates(train["text"])]]
        if ids:
            problems.append(f"LEAKAGE: evaluation comment_id(s) in the training file: {len(ids)} {ids[:10]}")
        if len(dup):
            problems.append(f"LEAKAGE: training record(s) with the same normalised text as an evaluation record: "
                            f"{len(dup)} {sorted(dup)[:10]}")
    return problems


def evaluation_report(manifest_path: Path, predictions: pd.DataFrame, train: pd.DataFrame | None = None) -> dict:
    """Metrics on the frozen set, with sample counts and small-sample warnings. Refuses an unverified set,
    and with `train` (the CLI requires it) also a model whose training file overlaps the set."""
    if problems := verify(manifest_path, train=train):
        raise ValueError("evaluation set failed verification: " + "; ".join(problems))
    m = json.loads(manifest_path.read_text(encoding="utf-8"))
    df = load_dataset(manifest_path.parent / m["eval_csv"]["file"])
    if list(predictions.columns) != ["comment_id", "predicted"]:
        raise ValueError("predictions must have exactly the columns comment_id,predicted")
    p = predictions.assign(comment_id=predictions["comment_id"].str.strip())
    if p["comment_id"].duplicated().any() or set(p["comment_id"]) != set(df["comment_id"]):
        raise ValueError("predictions must cover every evaluation record exactly once, and nothing else")
    y_pred = df["comment_id"].map(p.set_index("comment_id")["predicted"].str.strip()).tolist()
    result = evaluate_predictions(df, y_pred)
    counts = {lg: {lb: int(((df["language"] == lg) & (df["sentiment"] == lb)).sum()) for lb in SENTIMENT_LABELS}
              for lg in SUPPORTED_LANGUAGES}
    warnings = [m["warning"]] if m["warning"] else []
    for lb in SENTIMENT_LABELS:
        if (n := sum(c[lb] for c in counts.values())) < MIN_EVAL_PER_LABEL:
            warnings.append(f"label '{lb}': only {n} record(s) (< {MIN_EVAL_PER_LABEL}); its metrics are unreliable")
    for lg, c in counts.items():
        if (n := sum(c.values())) < MIN_EVAL_PER_LANGUAGE:
            warnings.append(f"language '{lg}': only {n} record(s) (< {MIN_EVAL_PER_LANGUAGE}); do not quote its "
                            "metrics as reliable")
        if empty := [lb for lb, k in c.items() if k == 0]:
            warnings.append(f"language '{lg}': no record(s) for {empty}")
    return {"canonical": m["canonical"], "records": len(df), "sample_counts": counts, "metrics": result,
            "warnings": warnings}


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Frozen evaluation set (no text printed).")
    parser.add_argument("mode", choices=["freeze", "verify", "evaluate"])
    parser.add_argument("file", type=Path, help="freeze: working file; verify/evaluate: manifest.json")
    parser.add_argument("predictions", type=Path, nargs="?", help="evaluate: CSV comment_id,predicted")
    parser.add_argument("--out", type=Path, help="freeze: new folder under data/")
    parser.add_argument("--include-single-reviewed", action="store_true",
                        help="freeze: allow approved_single_review records (marks the set NON-CANONICAL)")
    parser.add_argument("--working", type=Path, help="verify: current working file (members must still be eligible)")
    parser.add_argument("--train", type=Path, help="verify: training CSV to check for leakage; evaluate: required")
    args = parser.parse_args(argv)
    if (args.mode == "evaluate") != bool(args.predictions):
        parser.error("evaluate needs MANIFEST PREDICTIONS; other modes take one file")
    if args.mode == "evaluate" and not args.train:
        parser.error("evaluate needs --train TRAINING.csv (the model's training data) so leakage is always checked")
    try:
        if args.mode == "freeze":
            return _freeze(args)
        if args.mode == "verify":
            problems = verify(args.file, _working(args.working), load_dataset(args.train) if args.train else None)
            print("\n".join(f"  - {p}" for p in problems) or "OK: the frozen evaluation set is unchanged and valid.")
            return 1 if problems else 0
        report = evaluation_report(args.file, load_dataset(args.predictions), load_dataset(args.train))
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:  # OSError: e.g. manifest missing
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


def _working(path: Path | None) -> pd.DataFrame | None:
    return load_dataset(path) if path else None


def _freeze(args) -> int:
    if not args.out:
        print("ERROR: freeze needs --out FOLDER", file=sys.stderr)
        return 1
    if args.out.exists():
        print(f"ERROR: already exists, nothing written: {args.out}", file=sys.stderr)
        return 1
    if problem := location_problem(args.out / "eval_set.csv"):
        print(f"ERROR: {problem}", file=sys.stderr)
        return 1
    blockers, test, manifest = freeze(load_dataset(args.file), args.include_single_reviewed, args.file)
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
        if args.out.exists():  # shortcut: check-then-rename; Windows also refuses an existing folder itself
            raise FileExistsError(f"{args.out} appeared while freezing")
        os.rename(staging, args.out)
    except (OSError, ValueError, DatasetReadError) as exc:
        print(f"ERROR: nothing frozen at {args.out}: {exc}\nThe incomplete files were kept in {staging} for "
              "inspection; they are not a frozen set. Remove that folder by hand, then rerun freeze.", file=sys.stderr)
        return 1
    print(f"Frozen {len(test)} records in {args.out}" + (f"\n{NON_CANONICAL}" if manifest["warning"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
