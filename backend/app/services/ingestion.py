"""Load an input CSV for classification and check every row without dropping any."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from backend.app.schemas.sentiment import OUTPUT_COLUMNS
from scripts.validate_dataset import SUPPORTED_LANGUAGES, DatasetReadError, load_dataset

MAX_FILE_BYTES = 50 * 1024 * 1024  # shortcut: whole file is read into memory; stream in chunks if larger uploads are needed


class IngestionError(Exception):
    """The file as a whole cannot be processed (no row-level results are possible)."""


def ingest_csv(path: Path, text_column: str = "text") -> pd.DataFrame:
    """Return the original columns, plus `comment_id` (only when absent) and `processing_error`.

    `processing_error` is "" for valid rows. Invalid rows are kept and given the reason.
    """
    path = Path(path)
    if path.suffix.lower() != ".csv":
        raise IngestionError("Only .csv files are accepted")
    if path.is_file() and path.stat().st_size > MAX_FILE_BYTES:
        raise IngestionError(f"File is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB")
    try:
        df = load_dataset(path)  # reuses the validator's encoding / malformed-CSV handling
    except DatasetReadError as exc:
        raise IngestionError(str(exc)) from None

    missing = [c for c in (text_column, "language") if c not in df.columns]
    if missing:
        raise IngestionError(f"Missing required column(s): {', '.join(missing)}")
    clashes = [c for c in OUTPUT_COLUMNS if c in df.columns]
    if clashes:
        raise IngestionError(f"Input already has output column(s) {clashes}; rename them first")
    if df.empty:
        raise IngestionError("CSV has no records")

    if "comment_id" not in df.columns:
        # CSV line number (header = line 1): stable for the same file, traceable back to the source.
        df.insert(0, "comment_id", [f"row_{i + 2}" for i in range(len(df))])

    ids, lang, text = df["comment_id"].str.strip(), df["language"], df[text_column]
    checks = [
        (ids == "", "missing comment_id"),
        ((ids != "") & df["comment_id"].duplicated(keep=False), "duplicate comment_id"),
        (text.str.strip() == "", "empty text"),
        (lang.str.strip() == "", "missing language"),
        ((lang.str.strip() != "") & ~lang.isin(SUPPORTED_LANGUAGES), "unsupported language"),
    ]
    df["processing_error"] = [
        "; ".join(message for mask, message in checks if mask.iloc[i]) for i in range(len(df))
    ]
    return df
