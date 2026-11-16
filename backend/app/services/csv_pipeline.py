"""CSV workflow: ingest -> classify valid rows -> breakdown for mixed -> export."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pandas as pd

from backend.app.models.base import SentimentClassifier
from backend.app.schemas.sentiment import OUTPUT_COLUMNS
from backend.app.services.ingestion import IngestionError, ingest_csv
from backend.app.services.mixed_breakdown import BreakdownExtractor, run_breakdown


def classify_frame(df: pd.DataFrame, classifier: SentimentClassifier,
                   extractor: BreakdownExtractor | None = None,
                   text_column: str = "text") -> pd.DataFrame:
    """Add the output columns to an ingested frame. Every row is kept. Only valid rows are classified, each once."""
    out = df.copy()
    for col in OUTPUT_COLUMNS[:-1]:  # processing_error already exists
        out[col] = ""
    valid = out["processing_error"] == ""
    texts = out.loc[valid, text_column].tolist()
    predictions = classifier.predict(texts)
    if len(predictions) != len(texts):
        raise RuntimeError("Classifier returned a different number of predictions than inputs")

    for idx, text, pred in zip(out.index[valid], texts, predictions):
        breakdown = run_breakdown(text, pred.label, extractor)
        out.at[idx, "overall_sentiment"] = pred.label
        out.at[idx, "confidence"] = f"{pred.confidence:.4f}"
        out.at[idx, "breakdown_status"] = breakdown.status
        out.at[idx, "breakdown_note"] = breakdown.reason
        if breakdown.portions:
            out.at[idx, "sentiment_breakdown"] = json.dumps(
                [p.model_dump() for p in breakdown.portions], ensure_ascii=False)

    original = [c for c in df.columns if c != "processing_error"]
    return out[original + OUTPUT_COLUMNS]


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
    classified = result["overall_sentiment"] != ""
    return {
        "rows": len(result),
        "classified": int(classified.sum()),
        "invalid": int((~classified).sum()),
        "overall_sentiment": dict(Counter(result.loc[classified, "overall_sentiment"])),
        "breakdown_status": dict(Counter(result.loc[classified, "breakdown_status"])),
    }
