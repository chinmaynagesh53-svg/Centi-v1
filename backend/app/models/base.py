"""Interface every overall sentiment model implements (TF-IDF baseline now, XLM-RoBERTa later)."""

from __future__ import annotations

from typing import Protocol

from backend.app.schemas.sentiment import Prediction


class SentimentClassifier(Protocol):
    def predict(self, texts: list[str]) -> list[Prediction]:
        """Return exactly one Prediction per input text, in the same order."""
        ...
