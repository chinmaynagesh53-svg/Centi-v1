"""P12 metric functions for the pre-registered evaluation path. Synthetic inputs only."""

import math
import unittest

import numpy as np
import pandas as pd

from backend.app.services.evaluation import (
    SENTIMENT_LABELS, calibration_metrics, check_probabilities, compute_metrics, per_source_counts,
    preregistered_rule_verdicts, wilson_interval, wilson_intervals,
)

POS, NEG, NEU, MIX = SENTIMENT_LABELS  # positive, negative, neutral, mixed


class WilsonTests(unittest.TestCase):
    def test_known_values(self):
        lo, hi = wilson_interval(0, 10)
        self.assertEqual(lo, 0.0)
        self.assertAlmostEqual(hi, 3.8416 / 13.8416, places=12)  # z^2 / (n + z^2)
        lo, hi = wilson_interval(10, 10)
        self.assertAlmostEqual(lo, 10 / 13.8416, places=12)  # n / (n + z^2)
        self.assertEqual(hi, 1.0)
        lo, hi = wilson_interval(5, 10)  # textbook: 0.2366 to 0.7634
        self.assertAlmostEqual(lo, 0.23659, places=5)
        self.assertAlmostEqual(hi, 0.76341, places=5)

    def test_n_zero_is_none_and_bad_counts_refused(self):
        self.assertIsNone(wilson_interval(0, 0))
        with self.assertRaises(ValueError):
            wilson_interval(3, 2)

    def test_matches_m9_formula(self):
        from scripts.run_experiment_m9 import wilson
        for k, n in [(0, 7), (3, 7), (7, 7), (88, 101)]:
            for new, old in zip(wilson_interval(k, n), wilson(k, n)):
                self.assertAlmostEqual(new, old, places=12)

    def test_intervals_from_metrics_with_absent_class(self):
        m = compute_metrics([POS, POS, NEG], [POS, NEG, NEG])
        w = wilson_intervals(m)
        self.assertEqual(w["accuracy"], wilson_interval(2, 3))
        self.assertEqual(w["per_class"][POS]["recall"], wilson_interval(1, 2))
        self.assertEqual(w["per_class"][NEG]["precision"], wilson_interval(1, 2))
        self.assertIsNone(w["per_class"][MIX]["recall"])  # no true mixed records
        self.assertIsNone(w["per_class"][MIX]["precision"])  # never predicted


class CalibrationTests(unittest.TestCase):
    def test_hand_computed_small_case(self):
        proba = [[0.7, 0.1, 0.1, 0.1],   # true positive, correct, confidence 0.7
                 [0.4, 0.6, 0.0, 0.0]]   # true positive, predicted negative, confidence 0.6
        r = calibration_metrics([POS, POS], proba)
        self.assertAlmostEqual(r["ece"], 0.5 * 0.3 + 0.5 * 0.6)
        self.assertAlmostEqual(r["log_loss"], -(math.log(0.7) + math.log(0.4)) / 2)
        self.assertAlmostEqual(r["brier"], (0.12 + 0.72) / 2)
        bins = r["reliability"]
        self.assertEqual(len(bins), 10)
        self.assertEqual(bins[7]["records"], 1)
        self.assertEqual(bins[7]["accuracy"], 1.0)
        self.assertEqual(bins[6]["records"], 1)
        self.assertEqual(bins[6]["accuracy"], 0.0)
        self.assertIsNone(bins[0]["mean_confidence"])
        self.assertEqual(sum(b["records"] for b in bins), 2)

    def test_log_loss_floor_for_zero_true_score(self):
        r = calibration_metrics([NEG], [[1.0, 0.0, 0.0, 0.0]])
        self.assertAlmostEqual(r["log_loss"], -math.log(1e-15))
        self.assertAlmostEqual(r["brier"], 2.0)
        self.assertAlmostEqual(r["ece"], 1.0)

    def test_bin_edges(self):
        proba = [[1.0, 0.0, 0.0, 0.0],    # exactly 1.0 -> last bin
                 [0.3, 0.3, 0.2, 0.2],    # exactly 0.3 -> [0.3, 0.4), tie -> first label (positive)
                 [0.5, 0.5, 0.0, 0.0],    # exactly 0.5 -> [0.5, 0.6)
                 [0.1, 0.7, 0.1, 0.1]]    # exactly 0.7 -> [0.7, 0.8)
        r = calibration_metrics([POS, POS, NEG, NEG], proba)
        counts = [b["records"] for b in r["reliability"]]
        self.assertEqual(counts, [0, 0, 0, 1, 0, 1, 0, 1, 0, 1])
        self.assertEqual(r["reliability"][9]["bin"], [0.9, 1.0])
        self.assertEqual(r["reliability"][3]["accuracy"], 1.0)  # tie broken to positive = true
        self.assertEqual(r["reliability"][5]["accuracy"], 0.0)  # tie broken to positive, true negative

    def test_matches_m13_away_from_edges(self):
        from scripts.run_experiment_m13 import probability_metrics
        rng = np.random.default_rng(0)
        p = rng.dirichlet(np.ones(4), size=200)
        y = [SENTIMENT_LABELS[i] for i in rng.integers(0, 4, 200)]
        preds = pd.DataFrame(p, columns=[f"p_{lb}" for lb in SENTIMENT_LABELS])
        preds["sentiment"], preds["predicted"] = y, [SENTIMENT_LABELS[i] for i in p.argmax(1)]
        preds["comment_id"] = [f"s{i:03d}" for i in range(200)]
        old, new = probability_metrics(preds), calibration_metrics(y, p)
        self.assertAlmostEqual(new["ece"], old["reliability"]["ece"], places=12)
        self.assertAlmostEqual(new["log_loss"], old["log_loss"], places=12)
        self.assertAlmostEqual(new["brier"], old["brier"], places=12)
        self.assertEqual([b["records"] for b in new["reliability"]],
                         [b["records"] for b in old["reliability"]["bins"]])

    def test_invalid_probabilities_refused(self):
        bad = {
            "three columns": [[0.5, 0.25, 0.25]],
            "nan": [[float("nan"), 0.5, 0.25, 0.25]],
            "row sum 0.9": [[0.3, 0.3, 0.2, 0.1]],
            "negative": [[1.1, -0.1, 0.0, 0.0]],
            "one-dimensional": [0.25, 0.25, 0.25, 0.25],
        }
        for name, proba in bad.items():
            with self.subTest(name), self.assertRaises(ValueError):
                check_probabilities(proba)
            with self.subTest(name), self.assertRaises(ValueError):
                calibration_metrics([POS], proba)

    def test_bad_labels_length_and_empty_refused(self):
        with self.assertRaises(ValueError):
            calibration_metrics([POS, NEG], [[0.25] * 4])
        with self.assertRaises(ValueError):
            calibration_metrics(["happy"], [[0.25] * 4])
        with self.assertRaises(ValueError):
            calibration_metrics([], np.zeros((0, 4)))


def _metrics(accuracy=0.90, recall=0.85, mixed_recall=0.85, mixed_precision=0.80):
    per_class = {lb: {"recall": recall, "precision": 1.0} for lb in SENTIMENT_LABELS}
    per_class[MIX] = {"recall": mixed_recall, "precision": mixed_precision}
    return {"accuracy": accuracy, "per_class": per_class}


def below(x):
    return math.nextafter(x, 0)


class RuleTests(unittest.TestCase):
    def test_exactly_at_thresholds_passes(self):
        v = preregistered_rule_verdicts(_metrics())
        self.assertTrue(v["passed"])
        self.assertEqual(v["missed"], [])
        self.assertEqual(v["rules"]["W1"]["checks"]["accuracy"],
                         {"measured": 0.90, "threshold": 0.90, "passed": True})
        self.assertNotIn("W5", v["rules"])

    def test_each_rule_just_below_fails(self):
        cases = {"W1": _metrics(accuracy=below(0.90)), "W2": _metrics(recall=below(0.85)),
                 "W3": _metrics(mixed_precision=below(0.80))}
        for rule, m in cases.items():
            with self.subTest(rule):
                v = preregistered_rule_verdicts(m)
                self.assertFalse(v["passed"])
                self.assertFalse(v["rules"][rule]["passed"])
                self.assertEqual([x.split(" ")[0] for x in v["missed"]], [rule])
        # mixed recall below 0.85 misses both W2 (every class) and W3
        v = preregistered_rule_verdicts(_metrics(mixed_recall=below(0.85)))
        self.assertEqual(v["missed"], ["W2 (mixed_recall)", "W3 (mixed_recall)"])

    def test_all_missed_rules_named(self):
        v = preregistered_rule_verdicts(_metrics(accuracy=0.5, recall=0.5, mixed_recall=0.5, mixed_precision=0.5))
        self.assertEqual(v["missed"], [
            "W1 (accuracy)",
            "W2 (positive_recall, negative_recall, neutral_recall, mixed_recall)",
            "W3 (mixed_recall, mixed_precision)",
        ])

    def test_undefined_value_fails(self):
        v = preregistered_rule_verdicts(_metrics(mixed_precision=None))
        self.assertEqual(v["missed"], ["W3 (mixed_precision)"])
        self.assertIsNone(v["rules"]["W3"]["checks"]["mixed_precision"]["measured"])

    def test_end_to_end_with_compute_metrics_at_thresholds(self):
        y_true = [POS] * 40 + [NEG] * 40 + [NEU] * 40 + [MIX] * 40
        y_pred = ([POS] * 37 + [MIX] * 3 + [NEG] * 40 + [NEU] * 34 + [MIX] * 6
                  + [MIX] * 36 + [NEG] * 4)
        m = compute_metrics(y_true, y_pred)
        self.assertEqual(m["per_class"][NEU]["recall"], 0.85)
        self.assertEqual(m["per_class"][MIX]["precision"], 0.80)
        self.assertTrue(preregistered_rule_verdicts(m)["passed"])


class PerSourceTests(unittest.TestCase):
    def test_counts(self):
        r = per_source_counts(["SDR-B", "SDR-A", "SDR-B", "SDR-B"], [POS, MIX, MIX, NEG])
        self.assertEqual(r["records"], 4)
        self.assertEqual(list(r["per_source"]), ["SDR-A", "SDR-B"])
        self.assertEqual(r["per_source"]["SDR-A"], {"records": 1, "sentiment": {POS: 0, NEG: 0, NEU: 0, MIX: 1}})
        self.assertEqual(r["per_source"]["SDR-B"], {"records": 3, "sentiment": {POS: 1, NEG: 1, NEU: 0, MIX: 1}})

    def test_refusals(self):
        for ids, labels in [(["SDR-A"], [POS, NEG]), ([""], [POS]), ([None], [POS]), (["SDR-A"], ["happy"])]:
            with self.subTest(ids=ids, labels=labels), self.assertRaises(ValueError):
                per_source_counts(ids, labels)


if __name__ == "__main__":
    unittest.main()
