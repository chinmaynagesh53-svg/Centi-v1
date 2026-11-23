"""CSV workflow: ingest -> classify valid rows -> breakdown for mixed -> export."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pandas as pd

from backend.app.models.base import SentimentClassifier
from backend.app.schemas.sentiment import OUTPUT_COLUMNS, Prediction
from backend.app.services.annotation import DATA_USE_NOTICE
from backend.app.services.ingestion import IngestionError, ingest_csv
from backend.app.services.mixed_breakdown import BreakdownExtractor, run_breakdown
from scripts.validate_dataset import load_dataset

# The classifiers are trained on project data, so every exported row carries the CLAUDE.md section 10 notice.
# A column, not a comment line: a comment line would break CSV readers. Disclosure only; nothing branches on it.
NOTICE_COLUMN = "data_use_notice"

def _predict(classifier: SentimentClassifier, texts: list[str]) -> list[Prediction | str]:
    """One Prediction per text, or the failure reason for that text.

    A failing batch is retried row by row, so one bad row cannot stop the others. Only the exception type is
    kept: a model's error message may quote the comment.
    """
    try:
        predictions = classifier.predict(texts)
    except Exception:
        predictions = None
    if predictions is not None:
        if len(predictions) != len(texts):  # rows can no longer be matched to predictions: stop the run
            raise RuntimeError("Classifier returned a different number of predictions than inputs")
        return predictions
    results = []
    for text in texts:
        try:
            [prediction] = classifier.predict([text])
            results.append(prediction)
        except Exception as exc:
            results.append(f"prediction failed ({type(exc).__name__})")
    return results


def classify_frame(df: pd.DataFrame, classifier: SentimentClassifier,
                   extractor: BreakdownExtractor | None = None,
                   text_column: str = "text") -> pd.DataFrame:
    """Add the output columns to an ingested frame. Every row is kept. Only valid rows are classified, each once."""
    if not df.index.is_unique:
        raise ValueError("Frame index must be unique so each result goes to exactly one row")
    if NOTICE_COLUMN in df.columns:  # same rule as ingestion's check for the other output columns
        raise IngestionError(f"Input already has output column(s) {[NOTICE_COLUMN]}; rename them first")
    out = df.copy()
    for col in OUTPUT_COLUMNS[:-1]:  # processing_error already exists
        out[col] = ""
    valid = out["processing_error"] == ""
    texts = out.loc[valid, text_column].tolist()

    for idx, text, pred in zip(out.index[valid], texts, _predict(classifier, texts)):
        if isinstance(pred, str):  # never replaced by a default label
            out.at[idx, "processing_error"] = pred
            continue
        breakdown = run_breakdown(text, pred.label, extractor)
        out.at[idx, "overall_sentiment"] = pred.label
        out.at[idx, "confidence"] = f"{pred.confidence:.4f}"
        out.at[idx, "breakdown_status"] = breakdown.status
        out.at[idx, "breakdown_note"] = breakdown.reason
        if breakdown.portions:
            out.at[idx, "sentiment_breakdown"] = json.dumps(
                [p.model_dump() for p in breakdown.portions], ensure_ascii=False)

    out[NOTICE_COLUMN] = DATA_USE_NOTICE
    original = [c for c in df.columns if c != "processing_error"]
    return out[original + OUTPUT_COLUMNS + [NOTICE_COLUMN]]


def export_csv(df: pd.DataFrame, path: Path) -> None:
    """UTF-8 with BOM, so Excel shows Hindi/Russian correctly. Refuses to overwrite an existing file."""
    df.to_csv(path, index=False, encoding="utf-8-sig", mode="x")


def process_csv(input_path: Path, output_path: Path, classifier: SentimentClassifier,
                extractor: BreakdownExtractor | None = None, text_column: str = "text") -> dict:
    """Run the full workflow and return a summary with counts only (no comment text)."""
    input_path, output_path = Path(input_path), Path(output_path)
    if output_path.resolve() == input_path.resolve():
        raise IngestionError("Output path must be different from the input file")
    if output_path.exists():
        raise IngestionError(f"Output file already exists: {output_path}")
    result = classify_frame(ingest_csv(input_path, text_column), classifier, extractor, text_column)
    export_csv(result, output_path)
    # Reconciliation: the written file must hold every input record once, in the same order.
    if load_dataset(output_path)["comment_id"].tolist() != result["comment_id"].tolist():
        raise RuntimeError(f"Output file {output_path} does not match the input records; do not use it")
    classified = result["overall_sentiment"] != ""
    return {
        "rows": len(result),
        "classified": int(classified.sum()),
        "invalid": int((~classified).sum()),
        "overall_sentiment": dict(Counter(result.loc[classified, "overall_sentiment"])),
        "breakdown_status": dict(Counter(result.loc[classified, "breakdown_status"])),
        "processing_error": dict(Counter(result.loc[~classified, "processing_error"])),
    }
