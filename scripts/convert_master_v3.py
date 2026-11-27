"""Convert a master record file v3 into a new Schema 3 (centi-annotation/3) tool working file. One way only.

Usage:
    python scripts/convert_master_v3.py MASTER.csv OUTPUT.csv [--sdr-dir DIR]

MASTER.csv must have exactly the 29 columns of docs/evaluation/templates/fresh_v1_en_400_template_v3.csv, in
order, and every text_sha256 must match its comment_text. Only rows whose privacy_review_status is `anonymized`
(anonymized = yes) or `cleared` (anonymized = not_needed) are converted; `pending` and `excluded` rows are counted
and left out; any other value refuses the file. Review columns start empty, review_status pending.
source_sentiment_label is copied unchanged and never inspected.

collection_method comes from each row's source decision record, <DIR>/<ID>.md (default docs/decisions/sources).
Only three lines are read: `- **Record ID:** <ID>`, `- **Status:** APPROVED` and the one `| Collection method |`
row. Usage terms are never read; this is not a permission check (CLAUDE.md section 10).

Prints counts only, the data-use notice and one usage-terms line per contributing record. The output file must
not exist yet and must be under data/ (not data/samples/). It refuses every file until the consumed registry is
activated (docs/decisions/consumed_registry.md).

Exit codes: 0 = converted, 1 = refused (nothing written), 2 = the master file could not be read.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.services.annotation import (  # noqa: E402
    ANNOTATION_SCHEMA_3, DATA_USE_NOTICE, PENDING, SCHEMA3_COLUMNS, SCHEMA3_REVIEW_COLUMNS, AnnotationFileError, assess,
    schema_of,
)
from scripts import consumed_registry as cr  # noqa: E402
from scripts.dataset_manifest import text_sha256  # noqa: E402
from scripts.export_annotations import location_problem, publish_csv  # noqa: E402
from scripts.validate_dataset import DatasetReadError, load_dataset  # noqa: E402

MASTER_V3_COLUMNS = (ROOT / "docs" / "evaluation" / "templates" / "fresh_v1_en_400_template_v3.csv"
                     ).read_text(encoding="utf-8").splitlines()[0].split(",")
ANONYMIZED = {"anonymized": "yes", "cleared": "not_needed"}
SKIPPED = ("pending", "excluded")
RENAMED = {"record_id": "comment_id", "comment_text": "text", "source_platform": "source_category"}
COPIED = ["language", "source_reference", "collection_date", "source_decision_record_id",
          "original_collection_date", "acquisition_date", "source_sentiment_label"]
SDR_ID = re.compile(r"SDR-[A-Za-z0-9-]+")
METHOD_ROW = re.compile(r"\|\s*Collection method\s*\|(.*)\|")


def collection_method(sdr_dir: Path, sdr_id: str) -> str:
    """The Collection method of an APPROVED source decision record. Reads only the three lines named above."""
    if not SDR_ID.fullmatch(sdr_id):
        raise ValueError("a source_decision_record_id is not a valid record ID (SDR-...)")
    path = sdr_dir / f"{sdr_id}.md"
    try:
        lines = [line.rstrip() for line in path.read_text(encoding="utf-8").splitlines()]
    except (OSError, UnicodeDecodeError):
        raise ValueError(f"source decision record {sdr_id} cannot be read") from None
    if [ln for ln in lines if ln.startswith("- **Record ID:**")] != [f"- **Record ID:** {sdr_id}"]:
        raise ValueError(f"source decision record {sdr_id}: Record ID line does not match")
    if [ln for ln in lines if ln.startswith("- **Status:**")] != ["- **Status:** APPROVED"]:
        raise ValueError(f"source decision record {sdr_id} is not APPROVED")
    methods = [m.group(1).strip() for ln in lines if (m := METHOD_ROW.fullmatch(ln))]
    if len(methods) != 1 or not methods[0] or any(c in methods[0] for c in "<>|"):
        raise ValueError(f"source decision record {sdr_id} needs exactly one filled Collection method row")
    return methods[0]


def convert(master: pd.DataFrame, sdr_dir: Path) -> tuple[pd.DataFrame, dict[str, int], list[str]]:
    """(schema 3 frame, counts, contributing record IDs). Raises ValueError to refuse the whole file."""
    if list(master.columns) != MASTER_V3_COLUMNS:
        raise ValueError("the file is not a master record file v3 (its columns must match the v3 template exactly)")
    if any(text_sha256(t) != h for t, h in zip(master["comment_text"], master["text_sha256"])):
        raise ValueError("text_sha256 does not match comment_text on at least one row")
    privacy = master["privacy_review_status"]
    if not privacy.isin([*ANONYMIZED, *SKIPPED]).all():
        raise ValueError("privacy_review_status has a value other than pending, cleared, anonymized or excluded")
    rows = master[privacy.isin(list(ANONYMIZED))].reset_index(drop=True)
    sdr_ids = sorted(set(rows["source_decision_record_id"]))
    methods = {i: collection_method(sdr_dir, i) for i in sdr_ids}
    out = rows.rename(columns=RENAMED)[["comment_id", "text", "source_category", *COPIED]].assign(
        anonymized=rows["privacy_review_status"].map(ANONYMIZED),
        collection_method=rows["source_decision_record_id"].map(methods),
        **{**dict.fromkeys(SCHEMA3_REVIEW_COLUMNS, ""), "review_status": PENDING})[SCHEMA3_COLUMNS]
    counts = {"read": len(master), "converted": len(out),
              **{s: int((privacy == s).sum()) for s in SKIPPED}}
    return out, counts, sdr_ids


def check_schema3(written: pd.DataFrame) -> list[str]:
    if list(written.columns) != SCHEMA3_COLUMNS or schema_of(written.columns) != ANNOTATION_SCHEMA_3:
        return [f"columns are not exactly {ANNOTATION_SCHEMA_3}"]
    try:
        assess(written)
    except AnnotationFileError as exc:
        return [str(exc)]
    return []


@cr.guarded_cli
def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Convert a master record file v3 to a schema 3 working file.")
    parser.add_argument("master", type=Path, help="master record file v3 (CSV)")
    parser.add_argument("output", type=Path, help="new schema 3 working file to create, under data/")
    parser.add_argument("--sdr-dir", type=Path, default=ROOT / "docs" / "decisions" / "sources",
                        help="folder of source decision records (default: docs/decisions/sources)")
    args = parser.parse_args(argv)

    if args.output.exists():
        print(f"ERROR: output file already exists: {args.output}", file=sys.stderr)
        return 1
    if problem := location_problem(args.output):
        print(f"ERROR: {problem}", file=sys.stderr)
        return 1
    try:
        cr.load()
        try:
            data = args.master.read_bytes() if args.master.is_file() else None
        except OSError:
            raise DatasetReadError(f"Cannot read file: {args.master}") from None
        master = load_dataset(args.master, data)
        source_sha = cr.sha256(data)
        if list(master.columns) == MASTER_V3_COLUMNS:  # guard every row, before any filter
            cr.require_frame(master.rename(columns=RENAMED)[["comment_id", "text"]])
        out, counts, sdr_ids = convert(master, args.sdr_dir)
        cr.require_distinct(out["comment_id"], out["text"])
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"ERROR: {exc}; nothing written", file=sys.stderr)
        return 1

    print(f"Rows read: {counts['read']}")
    print(f"Converted: {counts['converted']}")
    print(f"Not converted, privacy review pending: {counts['pending']}")
    print(f"Not converted, excluded: {counts['excluded']}")
    if out.empty:
        print("ERROR: no rows to convert; nothing written", file=sys.stderr)
        return 1
    cr.require_unchanged(args.master, source_sha)
    try:
        publish_csv(out, args.output, check=check_schema3)
    except FileExistsError:
        print(f"ERROR: output file already exists: {args.output}; nothing written", file=sys.stderr)
        return 1
    except (OSError, ValueError, DatasetReadError) as exc:
        print(f"ERROR: conversion failed, no output file created: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote {len(out)} rows to {args.output}")
    print(DATA_USE_NOTICE)
    for sdr_id in sdr_ids:
        print(f"Usage terms recorded in {sdr_id}; this is not a claim of permission.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
