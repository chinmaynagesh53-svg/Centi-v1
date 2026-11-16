"""Mixed-breakdown contract tests. The extractors here are test doubles, not real extraction."""

import unittest

from backend.app.services.mixed_breakdown import run_breakdown


class FixedExtractor:
    """Returns pre-set portions and records whether it was called."""

    def __init__(self, portions):
        self.portions, self.calls = portions, 0

    def extract(self, text):
        self.calls += 1
        return self.portions


class FailingExtractor:
    def extract(self, text):
        raise RuntimeError("boom")


def p(text, sentiment):
    return {"text": text, "sentiment": sentiment}


class MixedBreakdownTests(unittest.TestCase):
    def assert_ok(self, text, portions):
        result = run_breakdown(text, "mixed", FixedExtractor(portions))
        self.assertEqual(result.status, "ok", result.reason)
        self.assertEqual([(x.text, x.sentiment) for x in result.portions],
                         [(x["text"], x["sentiment"]) for x in portions])
        for portion in result.portions:
            self.assertIn(portion.text, text)
        return result

    def assert_flagged(self, text, portions, reason):
        result = run_breakdown(text, "mixed", FixedExtractor(portions))
        self.assertEqual(result.status, "flagged")
        self.assertEqual(result.portions, [])  # nothing invented is ever returned
        self.assertIn(reason, result.reason)

    def test_positive_and_negative(self):
        text = "The product quality is excellent, but delivery was extremely late."
        self.assert_ok(text, [p("The product quality is excellent", "positive"),
                              p("delivery was extremely late", "negative")])

    def test_positive_negative_and_neutral(self):
        text = "The product looks beautiful, delivery was delayed, and the package arrived yesterday."
        self.assert_ok(text, [p("The product looks beautiful", "positive"),
                              p("delivery was delayed", "negative"),
                              p("the package arrived yesterday", "neutral")])

    def test_multiple_positive_and_negative_portions(self):
        text = "Great screen, fast charging, but weak speakers and a terrible camera."
        self.assert_ok(text, [p("Great screen", "positive"), p("fast charging", "positive"),
                              p("weak speakers", "negative"), p("a terrible camera", "negative")])

    def test_multilingual_exact_spans(self):
        text = "Кофе здесь очень вкусный, но цены слишком высокие."
        good, bad = text.rstrip(".").split(", но ")
        self.assert_ok(text, [p(good, "positive"), p(bad, "negative")])

    def test_non_mixed_never_triggers_breakdown(self):
        extractor = FixedExtractor([p("anything", "positive")])
        for label in ("positive", "negative", "neutral"):
            result = run_breakdown("Some comment.", label, extractor)
            self.assertEqual(result.status, "not_applicable")
            self.assertEqual(result.portions, [])
        self.assertEqual(extractor.calls, 0)

    def test_no_extractor_means_unavailable_not_fabricated(self):
        result = run_breakdown("Nice design, but too slow.", "mixed", None)
        self.assertEqual(result.status, "unavailable")
        self.assertEqual(result.portions, [])

    def test_invented_or_rewritten_text_is_flagged(self):
        text = "Nice design, but too slow."
        self.assert_flagged(text, [p("Nice design", "positive"), p("it is very slow", "negative")],
                            "not exact text")
        self.assert_flagged(text, [p("nice design", "positive"), p("too slow", "negative")],
                            "not exact text")

    def test_portion_labelled_mixed_is_rejected(self):
        self.assert_flagged("Nice design, but too slow.", [p("Nice design, but too slow", "mixed")],
                            "positive/negative/neutral")

    def test_one_sided_breakdown_is_flagged(self):
        self.assert_flagged("Nice design, but too slow.", [p("Nice design", "positive")],
                            "at least one positive and one negative")

    def test_overlapping_or_out_of_order_portions_are_flagged(self):
        text = "Nice design, but too slow."
        self.assert_flagged(text, [p("too slow", "negative"), p("Nice design", "positive")], "overlaps")
        self.assert_flagged(text, [p("Nice design", "positive"), p("design, but too slow", "negative")],
                            "overlaps")

    def test_empty_or_failing_extraction_is_flagged(self):
        self.assert_flagged("Nice design, but too slow.", [], "at least one positive")
        result = run_breakdown("Nice design, but too slow.", "mixed", FailingExtractor())
        self.assertEqual((result.status, result.portions), ("flagged", []))


if __name__ == "__main__":
    unittest.main()
