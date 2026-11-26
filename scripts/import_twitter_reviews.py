"""Import the Twitter/X review pilot CSV into Centi's canonical dataset schema.

Usage:
    python scripts/import_twitter_reviews.py SOURCE.csv data/datasets/twitter_x_reviews_pilot.csv

Source columns: #, Language, Review (original text), Product / service, Sentiment, Posted by,
Link. Output columns: comment_id,text,language,sentiment. `#` becomes TWX-001, TWX-002, ...;
review text is copied exactly; the other source columns stay only in the untouched source.
Every row must map cleanly or nothing is written. The output must not exist yet and must
be under this repository's data/ folder (same rules and atomic publish as
export_annotations.py). Only counts, CSV line numbers and comment IDs are printed, never text.

Exit codes: 0 = imported, 1 = refused (invalid rows, output exists or not allowed),
2 = the source could not be read.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from scripts import consumed_registry as cr  # noqa: E402
from scripts.export_annotations import location_problem, publish_csv  # noqa: E402
from scripts.validate_dataset import REQUIRED_COLUMNS, DatasetReadError, validate  # noqa: E402

ID_COL, LANG_COL, TEXT_COL, LABEL_COL = "#", "Language", "Review (original text)", "Sentiment"
SOURCE_COLUMNS = [ID_COL, LANG_COL, TEXT_COL, "Product / service", LABEL_COL, "Posted by", "Link"]
LANGUAGES = {"english": "en", "spanish": "es", "hindi": "hi", "russian": "ru"}
LABELS = {"positive": "positive", "negative": "negative", "neutral": "neutral", "mixed": "mixed"}
ID_PREFIX = "TWX"


class SourceReadError(Exception):
    """The source file could not be read as CSV at all."""


def convert(path: Path) -> tuple[pd.DataFrame, list[str]]:
    """Return (canonical frame, row errors). Errors name CSV lines and source IDs, never text."""
    cr.load()  # refuse before the source is read
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:  # utf-8-sig: BOM optional
            reader = csv.DictReader(f, strict=True)
            header = reader.fieldnames or []
            if missing := [c for c in SOURCE_COLUMNS if c not in header]:
                return pd.DataFrame(columns=REQUIRED_COLUMNS), [f"missing source column(s): {missing}"]
            if len(set(header)) != len(header):
                return pd.DataFrame(columns=REQUIRED_COLUMNS), ["duplicate source column names"]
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
                if not n.isascii() or not n.isdigit() or int(n) < 1:
                    errors.append(f"{line}: '#' must be a positive whole number")
                if lang is None:
                    errors.append(f"{line} (#{n}): unsupported or missing language")
                if label is None:
                    errors.append(f"{line} (#{n}): unsupported or missing sentiment")
                if not text.strip():
                    errors.append(f"{line} (#{n}): empty review text")
                cid = f"{ID_PREFIX}-{int(n):03d}" if n.isascii() and n.isdigit() else ""
                rows.append({"comment_id": cid, "text": text, "language": lang or "", "sentiment": label or ""})
    except FileNotFoundError:
        raise SourceReadError(f"File not found: {path}") from None
    except UnicodeDecodeError as exc:
        raise SourceReadError(f"File is not valid UTF-8 ({exc.reason} at byte {exc.start})") from None
    except csv.Error as exc:
        raise SourceReadError(f"Malformed CSV: {exc}") from None
    except OSError as exc:
        raise SourceReadError(f"Cannot read file: {exc}") from None

    df = pd.DataFrame(rows, columns=REQUIRED_COLUMNS, dtype=str)
    ids = df["comment_id"]
    for cid in sorted(ids[(ids != "") & ids.duplicated()].unique()):
        errors.append(f"duplicate '#' value: {cid}")
    if not errors:  # a source with errors is refused whole anyway
        cr.require_frame(df)
    return df, errors


@cr.guarded_cli
def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Import the Twitter/X review pilot CSV.")
    parser.add_argument("source", type=Path, help="source CSV (read only)")
    parser.add_argument("output", type=Path, help="new canonical CSV to create under data/")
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
        errors, warnings = validate(df)  # the project's own dataset checks
    if errors:
        print(f"ERROR: source rejected, nothing written ({len(errors)} problem(s)):", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    print(f"Records: {len(df)}")
    for col in ("language", "sentiment"):
        counts = df[col].value_counts()
        print(f"{col.capitalize()} distribution: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    print(f"Validator warnings ({len(warnings)}):")
    for w in warnings:
        print(f"  - {w}")

    try:
        publish_csv(df, args.output)
    except FileExistsError:
        print(f"ERROR: output file already exists: {args.output}; nothing written", file=sys.stderr)
        return 1
    except (OSError, ValueError, DatasetReadError) as exc:
        print(f"ERROR: import failed, no output file created: {exc}", file=sys.stderr)
        return 1
    print(f"Imported {len(df)} records to {args.output}")
    print("Pilot only: far too small for meaningful training or evaluation.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
