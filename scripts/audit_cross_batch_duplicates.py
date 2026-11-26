"""Find the same comment in two or more dataset files before they are ever combined.

Usage:
    python scripts/audit_cross_batch_duplicates.py data/datasets/twitter_x_reviews_pilot.csv \
        data/annotations/twitter_x_196_batch.csv

Each file must be either a canonical dataset (comment_id,text,language,sentiment) or an
annotation working file (schema 2 or 3, or historical schema 1), with exactly those columns. Texts match
if they are identical ("exact") or identical after the validator's duplicate key: Unicode
NFC, whitespace collapsed, case folded ("normalised"). Nothing fuzzier. Files are only read.

A pair counts as resolved when a reviewer has set one copy's review_status to `rejected` in
an annotation working file (rejected records are never exported). Nothing is rejected,
approved or changed automatically. Only counts, file names and comment IDs are printed.

Exit codes: 0 = no unresolved candidates, 1 = unresolved candidates or shared comment IDs
(do not combine these files yet), 2 = a file is missing, unreadable or has unexpected columns.
"""

from __future__ import annotations

import argparse
import sys
from itertools import combinations
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.services.annotation import (  # noqa: E402
    ANNOTATION_SCHEMA_3, HISTORICAL_V1_COLUMNS, PRIVACY_CLEARED_VALUES, REJECTED, require_schema3_notes, schema_of,
)
from scripts.validate_dataset import (  # noqa: E402
    REQUIRED_COLUMNS, DatasetReadError, load_dataset, normalise_for_duplicates,
)


def load_batch(path: Path, historical: bool = False) -> pd.DataFrame:
    """Read one file into comment_id, text, key, language, label, rejected, privacy_cleared.

    label is the canonical sentiment, or an annotation file's adjudicated_label (blank until
    reviewed); a schema 3 file's source_sentiment_label is never read. privacy_cleared is False
    only for schema 3 records whose anonymized is not yes/not_needed (they must not be annotated).
    Raises DatasetReadError for missing/malformed files or unexpected columns.
    historical also accepts schema 1 files; only for callers that compare and never write records.
    """
    df = load_dataset(path)
    columns = list(df.columns)
    if sorted(columns) == sorted(REQUIRED_COLUMNS):
        label, rejected = df["sentiment"].str.strip(), pd.Series(False, index=df.index)
    elif (schema_of(columns) is not None
          or historical and sorted(columns) == sorted(HISTORICAL_V1_COLUMNS)):
        label = df["adjudicated_label"].str.strip()
        rejected = df["review_status"].str.strip() == REJECTED
    else:
        raise DatasetReadError(f"{path}: unexpected columns; expected {REQUIRED_COLUMNS} "
                               "or the annotation template's columns")
    require_schema3_notes(df)  # a Schema3NotesError is a DatasetReadError
    cleared = (df["anonymized"].str.strip().isin(PRIVACY_CLEARED_VALUES) if schema_of(columns) == ANNOTATION_SCHEMA_3
               else pd.Series(True, index=df.index))
    if df.empty:
        raise DatasetReadError(f"{path}: no records")
    return pd.DataFrame({"comment_id": df["comment_id"].str.strip(), "text": df["text"],
                         "key": normalise_for_duplicates(df["text"]),
                         "language": df["language"].str.strip(), "label": label, "rejected": rejected,
                         "privacy_cleared": cleared})


def find_cross_duplicates(batches: dict[str, pd.DataFrame]) -> list[dict]:
    """Every pair of records in different files whose texts match (exact or normalised)."""
    pairs = []
    for (name_a, a), (name_b, b) in combinations(batches.items(), 2):
        a, b = a[a["key"] != ""], b[b["key"] != ""]
        for _, r in a.merge(b, on="key", suffixes=("_a", "_b")).iterrows():
            labels = (r["label_a"], r["label_b"])
            pairs.append({
                "file_a": name_a, "id_a": r["comment_id_a"], "file_b": name_b, "id_b": r["comment_id_b"],
                "match": "exact" if r["text_a"] == r["text_b"] else "normalised",
                "language": "same" if r["language_a"] == r["language_b"] else "different",
                "label": "unavailable" if "" in labels else "same" if labels[0] == labels[1] else "different",
                "resolved": bool(r["rejected_a"] or r["rejected_b"]),
            })
    return pairs


def cross_batch_problems(batches: dict[str, pd.DataFrame]) -> list[str]:
    """The guard: reasons these files must not be combined yet (empty list = safe to combine).

    Call it on every source file before building any combined training/evaluation dataset.
    """
    problems = [f"duplicate candidate {p['id_a']} ({p['file_a']}) <-> {p['id_b']} ({p['file_b']}): "
                f"{p['match']} match, unresolved" for p in find_cross_duplicates(batches) if not p["resolved"]]
    for (name_a, a), (name_b, b) in combinations(batches.items(), 2):
        if shared := sorted(set(a["comment_id"]) & set(b["comment_id"]) - {""}):
            problems.append(f"comment_id(s) in both {name_a} and {name_b}: {shared[:10]}")
    return problems


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Audit duplicate comments across dataset files (IDs only).")
    parser.add_argument("files", type=Path, nargs="+", help="two or more dataset/annotation CSVs (read only)")
    args = parser.parse_args(argv)
    if len(args.files) < 2 or len({p.resolve() for p in args.files}) < len(args.files):
        parser.error("give at least two different files")
    try:
        batches = {p.name: load_batch(p, historical=True) for p in args.files}
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if len(batches) < len(args.files):
        print("ERROR: file names must differ (they identify records in the report)", file=sys.stderr)
        return 2

    for name, b in batches.items():
        print(f"{name}: {len(b)} records")
    pairs = find_cross_duplicates(batches)
    count = lambda key, value: sum(p[key] == value for p in pairs)  # noqa: E731
    print(f"\nDuplicate candidates: {len(pairs)} (exact {count('match', 'exact')}, "
          f"normalised only {count('match', 'normalised')}; resolved {count('resolved', True)})")
    print(f"Language conflicts: {count('language', 'different')}; label conflicts: {count('label', 'different')}; "
          f"label not comparable (not yet reviewed): {count('label', 'unavailable')}")
    for p in pairs:
        print(f"  {p['id_a']} <-> {p['id_b']}: {p['match']}, language {p['language']}, label {p['label']}, "
              + ("resolved" if p["resolved"] else "UNRESOLVED"))
    problems = cross_batch_problems(batches)
    if problems:
        print(f"\nBLOCKED: {len(problems)} problem(s); do not combine these files until resolved:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    print("\nOK: no unresolved cross-file duplicates or shared comment IDs.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
