"""Validate a Centi V1 sentiment dataset CSV.

Usage:
    python scripts/validate_dataset.py path/to/dataset.csv

Exit codes:
    0  validation passed (warnings may still be reported)
    1  validation failed (one or more errors)
    2  the file could not be read (missing, empty, not UTF-8, malformed CSV)

Only row numbers and comment IDs are printed, never comment text, so the
report is safe to share or log even for real data.
"""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = ["comment_id", "text", "language", "sentiment"]
SUPPORTED_LANGUAGES = ["en", "hi", "es", "ru"]
SENTIMENT_LABELS = ["positive", "negative", "neutral", "mixed"]

# Configurable warning heuristics, not universal training requirements. They only
# produce warnings (never fail validation); adjust them to the project's needs.
# A class smaller than this share of the largest class is reported as imbalanced.
IMBALANCE_RATIO = 0.5
# Below this many rows a warning says the file looks like a smoke-test set.
MIN_TRAINING_ROWS = 400


class DatasetReadError(Exception):
    """The CSV could not be loaded at all."""


def load_dataset(path: Path, data: bytes | None = None) -> pd.DataFrame:
    """Read the CSV as plain strings so no value is silently converted or dropped.

    `data`, if given, is that file's content as already read and hashed: it is parsed instead of reading again.
    """
    if data is None and not path.is_file():
        raise DatasetReadError(f"File not found: {path}")
    try:
        # keep_default_na=False: text such as "NA" or "null" stays as text; blanks become "".
        df = pd.read_csv(path if data is None else io.BytesIO(data), dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except pd.errors.EmptyDataError:
        raise DatasetReadError(f"File is empty: {path}") from None
    except UnicodeDecodeError as exc:
        raise DatasetReadError(f"File is not valid UTF-8 ({exc.reason} at byte {exc.start}): {path}") from None
    except pd.errors.ParserError as exc:
        raise DatasetReadError(f"Malformed CSV: {exc}") from None
    except OSError as exc:
        raise DatasetReadError(f"Cannot read file: {exc}") from None
    # If every data row has more fields than the header, pandas silently turns the extra
    # leading values into the index and shifts all columns. Reject that instead.
    if not isinstance(df.index, pd.RangeIndex):
        raise DatasetReadError("Malformed CSV: data rows have more fields than the header")
    return df.fillna("")  # short rows still yield NaN for their missing trailing fields


def _rows(mask: pd.Series) -> str:
    """Format matching rows as CSV line numbers (header is line 1)."""
    lines = [str(i + 2) for i in mask[mask].index]
    shown = ", ".join(lines[:20])
    return shown + (f" (+{len(lines) - 20} more)" if len(lines) > 20 else "")


def normalise_for_duplicates(text: pd.Series) -> pd.Series:
    """Comparison key for duplicate detection; the original text is never modified.

    NFC makes canonically equivalent Unicode (composed vs decomposed accents or Devanagari)
    compare equal, then whitespace is collapsed and case folded. Nothing fuzzier than that.
    """
    return text.str.normalize("NFC").str.split().str.join(" ").str.casefold()


def validate(df: pd.DataFrame) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). Errors fail validation; warnings do not."""
    errors: list[str] = []
    warnings: list[str] = []

    missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing_cols:
        errors.append(f"Missing required column(s): {', '.join(missing_cols)}")
        return errors, warnings  # remaining checks need these columns

    extra_cols = [c for c in df.columns if c not in REQUIRED_COLUMNS]
    if extra_cols:
        warnings.append(f"Unexpected extra column(s): {', '.join(extra_cols)}")

    if df.empty:
        errors.append("Dataset has no records")
        return errors, warnings

    for col in ("comment_id", "language", "sentiment"):
        missing = df[col].str.strip() == ""
        if missing.any():
            errors.append(f"Missing {col} at CSV line(s): {_rows(missing)}")

    empty_text = df["text"] == ""
    if empty_text.any():
        errors.append(f"Missing text at CSV line(s): {_rows(empty_text)}")
    blank_text = (df["text"] != "") & (df["text"].str.strip() == "")
    if blank_text.any():
        errors.append(f"Whitespace-only text at CSV line(s): {_rows(blank_text)}")

    bad_lang = (df["language"].str.strip() != "") & ~df["language"].isin(SUPPORTED_LANGUAGES)
    if bad_lang.any():
        values = sorted(df.loc[bad_lang, "language"].unique())
        errors.append(
            f"Unsupported language code(s) {values} at CSV line(s): {_rows(bad_lang)}. "
            f"Allowed: {SUPPORTED_LANGUAGES}"
        )

    bad_label = (df["sentiment"].str.strip() != "") & ~df["sentiment"].isin(SENTIMENT_LABELS)
    if bad_label.any():
        values = sorted(df.loc[bad_label, "sentiment"].unique())
        errors.append(
            f"Invalid sentiment label(s) {values} at CSV line(s): {_rows(bad_label)}. "
            f"Allowed: {SENTIMENT_LABELS}"
        )

    ids = df["comment_id"]
    dup_ids = (ids.str.strip() != "") & ids.duplicated(keep=False)
    if dup_ids.any():
        values = sorted(ids[dup_ids].unique())
        errors.append(f"Duplicate comment_id(s) {values} at CSV line(s): {_rows(dup_ids)}")

    normalised = normalise_for_duplicates(df["text"])
    dup_text = (normalised != "") & normalised.duplicated(keep=False)
    if dup_text.any():
        errors.append(
            f"Duplicate text (ignoring case/whitespace/Unicode form) at CSV line(s): {_rows(dup_text)}"
        )

    warnings.extend(_distribution_warnings(df))
    return errors, warnings


def _distribution_warnings(df: pd.DataFrame) -> list[str]:
    warnings: list[str] = []
    valid = df[df["sentiment"].isin(SENTIMENT_LABELS) & df["language"].isin(SUPPORTED_LANGUAGES)]

    counts = valid["sentiment"].value_counts()
    absent = [label for label in SENTIMENT_LABELS if counts.get(label, 0) == 0]
    if absent:
        warnings.append(f"Sentiment label(s) with no records: {absent}")
    elif counts.min() < IMBALANCE_RATIO * counts.max():
        warnings.append(
            f"Class imbalance: smallest class '{counts.idxmin()}' has {counts.min()} records, "
            f"largest '{counts.idxmax()}' has {counts.max()}"
        )

    for lang in SUPPORTED_LANGUAGES:
        lang_labels = set(valid.loc[valid["language"] == lang, "sentiment"])
        if not lang_labels:
            warnings.append(f"Language '{lang}' has no records")
        elif missing := [label for label in SENTIMENT_LABELS if label not in lang_labels]:
            warnings.append(f"Language '{lang}' has no records for label(s): {missing}")

    if len(df) < MIN_TRAINING_ROWS:
        warnings.append(
            f"Only {len(df)} records (below the configurable heuristic of {MIN_TRAINING_ROWS}): "
            f"likely too small for model training or evaluation; treat as a smoke-test set"
        )
    return warnings


def print_report(df: pd.DataFrame, errors: list[str], warnings: list[str]) -> None:
    print(f"Total records: {len(df)}")

    if {"sentiment", "language"} <= set(df.columns) and not df.empty:
        print("\nSentiment distribution:")
        for label, n in df["sentiment"].value_counts().items():
            print(f"  {label:<10} {n:>6}  ({n / len(df):.1%})")

        print("\nLanguage distribution:")
        for lang, n in df["language"].value_counts().items():
            print(f"  {lang:<10} {n:>6}  ({n / len(df):.1%})")

        print("\nSentiment by language:")
        table = pd.crosstab(df["language"], df["sentiment"], margins=True, margins_name="total")
        print("  " + table.to_string().replace("\n", "\n  "))

    print(f"\nWarnings ({len(warnings)}):")
    for w in warnings:
        print(f"  - {w}")
    print(f"\nErrors ({len(errors)}):")
    for e in errors:
        print(f"  - {e}")

    print("\nRESULT: " + ("FAILED" if errors else "PASSED"))


def main(argv: list[str] | None = None) -> int:
    # Hindi/Russian IDs or values must not crash a non-UTF-8 console.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")

    parser = argparse.ArgumentParser(
        description="Validate a Centi V1 dataset CSV "
        f"(columns: {','.join(REQUIRED_COLUMNS)}).",
        epilog="Exit codes: 0 = passed, 1 = validation failed, 2 = file could not be read.",
    )
    parser.add_argument("csv_path", type=Path, help="path to the dataset CSV file")
    args = parser.parse_args(argv)

    try:
        df = load_dataset(args.csv_path)
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(f"Validating: {args.csv_path}\n")
    errors, warnings = validate(df)
    print_report(df, errors, warnings)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
