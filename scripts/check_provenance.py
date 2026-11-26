"""Provenance check: does every record in a working file still trace back to its source? (read-only)

Usage:
    python scripts/check_provenance.py data/annotations/working/review_01_duplicates_resolved.csv \
        data/annotations/twitter_x_196_batch.csv data/datasets/twitter_x_reviews_pilot.csv

A working file made by `review_worksheet.py transfer` starts each record's notes with
"from <source file name>". For every working record this checks that the named source file was
given, that its comment_id occurs there exactly once, and that text and language are identical
(byte for byte). In the other direction, every non-rejected source record must be in the working
file, so no record was silently dropped. A difference means one of the two files was edited.

With --redaction-log (made by privacy_review.py), a record whose text differs only because of a
logged redaction still traces: the source text must hash to the log's original_text_sha256 and the
working text to its new_text_sha256. Any other difference is still reported.

Schema 3 working files are accepted like schema 2. Files in historical annotation schema 1 are accepted too: tracing is read-only and grants no eligibility.

Prints counts, comment IDs and the sha256 of each file, never comment text. Nothing is written.
Exit codes: 0 = every record traces, 1 = problems found, 2 = a file is missing or unreadable.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.services.annotation import (ANNOTATION_COLUMNS, HISTORICAL_V1_COLUMNS, REJECTED,  # noqa: E402
                                             SCHEMA3_COLUMNS, require_schema3_notes)
from scripts.validate_dataset import REQUIRED_COLUMNS, DatasetReadError, load_dataset  # noqa: E402

ORIGIN = r"^from ([^|]+?)(?: \||$)"  # the prefix transfer writes into notes


def trace(work: pd.DataFrame, sources: dict[str, pd.DataFrame],
          redactions: pd.DataFrame | None = None) -> dict[str, list[str]]:
    """Problem description -> comment IDs (working-file IDs, or 'file: id' for source records).

    redactions: a privacy_review.py log; logged text changes with matching hashes are not problems.
    """
    annotation = (sorted(ANNOTATION_COLUMNS), sorted(HISTORICAL_V1_COLUMNS), sorted(SCHEMA3_COLUMNS))
    if sorted(work.columns) not in annotation:
        raise DatasetReadError("the working file must have the annotation template's columns")
    for name, src in sources.items():
        if sorted(src.columns) not in (*annotation, sorted(REQUIRED_COLUMNS)):
            raise DatasetReadError(f"{name}: unexpected columns")
    if redactions is not None and not {"comment_id", "original_text_sha256", "new_text_sha256"} <= set(redactions):
        raise DatasetReadError("the redaction log must come from privacy_review.py")
    for df in (work, *sources.values()):
        require_schema3_notes(df)  # a Schema3NotesError is a DatasetReadError
    ids = work["comment_id"].str.strip()
    origin = work["notes"].str.extract(ORIGIN, expand=False).fillna("")
    problems: dict[str, list[str]] = {}

    def add(problem: str, mask: pd.Series, labels: pd.Series) -> None:
        if mask.any():
            problems[problem] = labels[mask].tolist()

    add("no source reference (notes do not start with 'from <file>')", origin == "", ids)
    add("source file not given on the command line", (origin != "") & ~origin.isin(sources), ids)
    add("comment_id appears more than once in the working file", ids.duplicated(keep=False), ids)
    found = pd.Series(False, index=work.index)
    text_diff, lang_diff = found.copy(), found.copy()
    for name, src in sources.items():
        sid = src["comment_id"].str.strip()
        unique = src[~sid.duplicated(keep=False)].assign(cid=sid).set_index("cid")
        mine = origin == name
        hit = mine & ids.isin(unique.index)
        found |= hit
        orig = unique.reindex(ids[hit])
        text_diff[hit] = orig["text"].to_numpy() != work.loc[hit, "text"].to_numpy()
        if redactions is not None and len(redactions):
            logged = {(r.comment_id, r.original_text_sha256, r.new_text_sha256) for r in redactions.itertuples()}
            ok = [(i, _sha(a), _sha(b)) in logged for i, a, b in zip(ids[hit], orig["text"], work.loc[hit, "text"])]
            text_diff[hit] = text_diff[hit].to_numpy() & ~pd.Series(ok, dtype=bool).to_numpy()
        lang_diff[hit] = orig["language"].to_numpy() != work.loc[hit, "language"].to_numpy()
        # Reverse direction: transfer copies every non-rejected source record.
        live = sid[src["review_status"].str.strip() != REJECTED] if "review_status" in src else sid
        missing = live[~live.isin(ids[mine])]
        if len(missing):
            problems.setdefault("source record missing from the working file", []).extend(
                f"{name}: {i}" for i in missing)
    add("comment_id not found exactly once in its source file", origin.isin(sources) & ~found, ids)
    add("text differs from the source record", text_diff, ids)
    add("language differs from the source record", lang_diff, ids)
    return problems


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Check that a working file traces back to its sources (read-only).")
    parser.add_argument("working", type=Path, help="annotation working file made by review_worksheet.py transfer")
    parser.add_argument("sources", type=Path, nargs="+", help="the source files it was made from")
    parser.add_argument("--redaction-log", type=Path, help="privacy_review.py log for redacted records")
    args = parser.parse_args(argv)
    if len({p.name for p in args.sources}) < len(args.sources):
        parser.error("source file names must differ (notes refer to sources by file name)")
    try:
        work = load_dataset(args.working)
        log = load_dataset(args.redaction_log) if args.redaction_log else None
        problems = trace(work, {p.name: load_dataset(p) for p in args.sources}, log)
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    for p in [args.working, *args.sources, *([args.redaction_log] if args.redaction_log else [])]:
        print(f"sha256 {sha256(p)}  {p}")
    print(f"Working records: {len(work)}")
    for problem, ids in problems.items():
        print(f"  - {problem}: {len(ids)} {ids[:10]}")
    print("RESULT: " + ("PROBLEMS FOUND" if problems else "every record traces to its source unchanged"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
