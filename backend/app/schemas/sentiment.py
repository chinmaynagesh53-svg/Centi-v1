"""Shared label sets and structured result types for the backend."""

from __future__ import annotations

from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

from scripts.validate_dataset import SENTIMENT_LABELS

OverallSentiment = Literal["positive", "negative", "neutral", "mixed"]
PortionSentiment = Literal["positive", "negative", "neutral"]  # never "mixed"
# not_applicable: overall label is not mixed. unavailable: no extractor configured.
# flagged: extraction was rejected (uncertain or invented text). ok: validated breakdown.
BreakdownStatus = Literal["not_applicable", "ok", "unavailable", "flagged"]

# The validator owns the canonical label list; fail fast if the two ever drift apart.
if list(get_args(OverallSentiment)) != SENTIMENT_LABELS:
    raise RuntimeError("OverallSentiment does not match scripts/validate_dataset.SENTIMENT_LABELS")

# Columns the classified CSV export adds after the original columns, in this order.
OUTPUT_COLUMNS = [
    "overall_sentiment",
    "confidence",
    "breakdown_status",
    "sentiment_breakdown",
    "breakdown_note",
    "processing_error",
]


class Prediction(BaseModel):
    """One overall sentiment prediction for one complete comment."""

    model_config = ConfigDict(frozen=True)

    label: OverallSentiment
    confidence: float = Field(ge=0.0, le=1.0)
    probabilities: dict[OverallSentiment, float]


class BreakdownPortion(BaseModel):
    """An exact span of the original comment with its own sentiment."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    text: str = Field(min_length=1)
    sentiment: PortionSentiment


class BreakdownResult(BaseModel):
    status: BreakdownStatus
    portions: list[BreakdownPortion] = []
    reason: str = ""
