"""Mixed-sentiment breakdown: runs only for comments whose overall label is `mixed`.

No reliable local extractor exists yet. Without one, mixed comments get status
`unavailable` and an empty breakdown. Nothing is guessed. Every extractor's output
is checked against the original text, so invented or rewritten text is rejected (`flagged`).
"""

from __future__ import annotations

from typing import Any, Iterable, Protocol

from pydantic import ValidationError

from backend.app.schemas.sentiment import BreakdownPortion, BreakdownResult


class BreakdownExtractor(Protocol):
    def extract(self, text: str) -> Iterable[BreakdownPortion | dict[str, Any]]:
        """Return the comment's opinion portions, as exact spans, in order of appearance."""
        ...


def _flag(reason: str) -> BreakdownResult:
    return BreakdownResult(status="flagged", reason=reason)


def check_portions(text: str, portions: list[BreakdownPortion]) -> str:
    """Return "" if the portions are acceptable, otherwise the reason they are not."""
    cursor = 0
    for n, portion in enumerate(portions, start=1):
        if not portion.text.strip():
            return f"portion {n} is blank"
        if portion.text not in text:
            return f"portion {n} is not exact text from the original comment"
        found = text.find(portion.text, cursor)
        if found == -1:
            return f"portion {n} overlaps another portion or is out of order"
        cursor = found + len(portion.text)
    labels = {p.sentiment for p in portions}
    if not {"positive", "negative"} <= labels:
        return "a mixed breakdown needs at least one positive and one negative portion"
    return ""


def run_breakdown(text: str, overall_sentiment: str,
                  extractor: BreakdownExtractor | None) -> BreakdownResult:
    if overall_sentiment != "mixed":
        return BreakdownResult(status="not_applicable")
    if extractor is None:
        return BreakdownResult(status="unavailable", reason="no local breakdown extractor is configured")
    try:
        raw = list(extractor.extract(text))
    except Exception as exc:  # an extractor bug must not stop the whole CSV
        return _flag(f"extractor failed ({type(exc).__name__})")
    try:
        portions = [BreakdownPortion.model_validate(p) for p in raw]
    except ValidationError:
        return _flag("extractor returned a portion without text or a positive/negative/neutral label")
    problem = check_portions(text, portions)
    return _flag(problem) if problem else BreakdownResult(status="ok", portions=portions)
