"""Import the 196-record Twitter/X batch into a NEW annotation working file, pending review.

Usage:
    python scripts/import_twitter_batch.py SOURCE.csv data/annotations/twitter_x_196_batch.csv

Source columns: #, Language, Sentiment, Comment (original text), Posted by, Date, Link.
Output: the annotation template's columns, in its order (ANNOTATION_COLUMNS). For each row:
`#` becomes TWX196-001, ... (never colliding with the pilot's TWX-001...); text is copied
exactly; Date (YYYY-MM-DD) becomes collection_date; a valid post link is stored as
https://x.com/i/status/<id>, without the username (the workflow forbids profile links);
Posted by is dropped. anonymized is 'no' because nobody has checked the text. No annotator,
label or adjudication is filled in: review_status is 'pending', and the source's own
sentiment is kept only in `notes`, marked as an unverified source label.

Every row must pass, including the annotation workflow's own checks, or nothing is written.
The output must not exist and must be under data/ (same rules and atomic publish as
export_annotations.py). Only counts, CSV line numbers and comment IDs are printed.

Exit codes: 0 = imported, 1 = refused, 2 = the source could not be read.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.services.annotation import ANNOTATION_COLUMNS, PENDING, assess  # noqa: E402
from scripts import consumed_registry as cr  # noqa: E402
from scripts.export_annotations import location_problem, publish_csv  # noqa: E402
from scripts.import_twitter_reviews import LABELS, LANGUAGES, SourceReadError  # noqa: E402
from scripts.validate_dataset import DatasetReadError  # noqa: E402

ID_COL, LANG_COL, LABEL_COL, TEXT_COL = "#", "Language", "Sentiment", "Comment (original text)"
DATE_COL, LINK_COL = "Date", "Link"
SOURCE_COLUMNS = [ID_COL, LANG_COL, LABEL_COL, TEXT_COL, "Posted by", DATE_COL, LINK_COL]
ID_PREFIX = "TWX196"
PROVENANCE = {"source_category": "Twitter/X", "collection_method": "user-provided CSV import",
              "anonymized": "no"}
STATUS_LINK = re.compile(r"https://(?:www\.|mobile\.)?(?:x|twitter)\.com/[A-Za-z0-9_]{1,15}/status/(\d{1,20})/?")


def parse_date(value: str) -> str | None:
    """Strict YYYY-MM-DD only; anything else (e.g. ambiguous 03/04/2026) is refused."""
    value = value.strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def convert(path: Path) -> tuple[pd.DataFrame, list[str]]:
    """Return (annotation frame, row errors). Errors name CSV lines and source IDs, never text."""
    cr.load()  # refuse before the source is read
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:  # utf-8-sig: BOM optional
            reader = csv.DictReader(f, strict=True)
            header = reader.fieldnames or []
            if missing := [c for c in SOURCE_COLUMNS if c not in header]:
                return pd.DataFrame(columns=ANNOTATION_COLUMNS), [f"missing source column(s): {missing}"]
            if len(set(header)) != len(header):
                return pd.DataFrame(columns=ANNOTATION_COLUMNS), ["duplicate source column names"]
            rows, errors = [], []
            for row in reader:
                line = f"line {reader.line_num}"
                if None in row or None in row.values():  # extra or missing fields
                    errors.append(f"{line}: expected {len(header)} fields")
                    continue
                n = row[ID_COL].strip()
                lang = LANGUAGES.get(row[LANG_COL].strip().casefold())
                label = LABELS.get(row[LABEL_COL].strip().casefold())
                text = row[TEXT_COL]
                day = parse_date(row[DATE_COL])
                link = STATUS_LINK.fullmatch(row[LINK_COL].strip())
                id_ok = n.isascii() and n.isdigit() and int(n) >= 1
                if not id_ok:
                    errors.append(f"{line}: '#' must be a positive whole number")
                if lang is None:
                    errors.append(f"{line} (#{n}): unsupported or missing language")
                if label is None:
                    errors.append(f"{line} (#{n}): unsupported or missing sentiment")
                if not text.strip():
                    errors.append(f"{line} (#{n}): empty comment text")
                if day is None:
                    errors.append(f"{line} (#{n}): missing or invalid Date (use YYYY-MM-DD)")
                rows.append({
                    **dict.fromkeys(ANNOTATION_COLUMNS, ""), **PROVENANCE,
                    "comment_id": f"{ID_PREFIX}-{int(n):03d}" if id_ok else "",
                    "text": text, "language": lang or "", "collection_date": day or "",
                    "source_reference": f"https://x.com/i/status/{link.group(1)}" if link else "",
                    "review_status": PENDING,
                    "notes": f"source #{n}; source-provided sentiment (unverified, not an annotation): {label}",
                })
    except FileNotFoundError:
        raise SourceReadError(f"File not found: {path}") from None
    except UnicodeDecodeError as exc:
        raise SourceReadError(f"File is not valid UTF-8 ({exc.reason} at byte {exc.start})") from None
    except csv.Error as exc:
        raise SourceReadError(f"Malformed CSV: {exc}") from None
    except OSError as exc:
        raise SourceReadError(f"Cannot read file: {exc}") from None
    df = pd.DataFrame(rows, columns=ANNOTATION_COLUMNS, dtype=str)
    if not errors:  # a source with errors is refused whole anyway
        cr.require_frame(df)
    return df, errors


def workflow_problems(df: pd.DataFrame) -> list[str]:
    """The annotation workflow's own checks (duplicate IDs/text, values, dates); IDs only."""
    if list(df.columns) != ANNOTATION_COLUMNS:
        return ["columns differ from the annotation template"]
    return [f"{i['record']}: {i['problem']}" for i in assess(df)[1]]


@cr.guarded_cli
def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Import the Twitter/X batch as pending annotation records.")
    parser.add_argument("source", type=Path, help="source CSV (read only)")
    parser.add_argument("output", type=Path, help="new annotation working CSV to create under data/")
    args = parser.parse_args(argv)

    if args.output.exists():
        print(f"ERROR: output file already exists: {args.output}", file=sys.stderr)
        return 1
    if problem := location_problem(args.output):
        print(f"ERROR: {problem}", file=sys.stderr)
        return 1
    try:
        df, errors = convert(args.source)
    except SourceReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if not errors:
        errors = workflow_problems(df) if len(df) else ["source has no records"]
    if errors:
        print(f"ERROR: source rejected, nothing written ({len(errors)} problem(s)):", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    source_label = df["notes"].str.rsplit(": ", n=1).str[-1]
    print(f"Records: {len(df)}")
    print("Language distribution: " + ", ".join(f"{k}={v}" for k, v in df["language"].value_counts().items()))
    print("Source-provided sentiment (unverified): "
          + ", ".join(f"{k}={v}" for k, v in source_label.value_counts().items()))
    print(f"Post links stored without username: {int((df['source_reference'] != '').sum())}; "
          f"missing or not a post link (left blank): {int((df['source_reference'] == '').sum())}")
    print(f"Review status: {PENDING} for all {len(df)} records (no annotator labels set)")

    try:
        publish_csv(df, args.output, check=workflow_problems)
    except FileExistsError:
        print(f"ERROR: output file already exists: {args.output}; nothing written", file=sys.stderr)
        return 1
    except (OSError, ValueError, DatasetReadError) as exc:
        print(f"ERROR: import failed, no output file created: {exc}", file=sys.stderr)
        return 1
    print(f"Imported {len(df)} records to {args.output}")
    print("Next: independent annotation review (docs/annotation_workflow.md); check progress with "
          "scripts/annotation_progress.py.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
