"""M13 tests: the cross-validation path is retired and refuses; the pure metric helpers keep their values.
Synthetic values only; nothing here touches the real dataset or manifests."""

import contextlib
import inspect
import io
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from backend.tests.test_eval_pipeline import no_side_effects
from scripts import run_experiment_m13 as m13
from scripts.validate_dataset import SENTIMENT_LABELS

P_COLS = [f"p_{lb}" for lb in SENTIMENT_LABELS]


def preds(truth, predicted, scores):
    """A pooled-predictions frame from (true label, predicted label, four scores in SENTIMENT_LABELS order)."""
    return pd.DataFrame({"comment_id": [f"syn-{i:04d}" for i in range(len(truth))], "sentiment": truth,
                         "predicted": predicted, **dict(zip(P_COLS, zip(*scores)))})


class MetricTests(unittest.TestCase):
    """Hand-checkable values for the probability and confidence metrics (no data files)."""

    def test_perfect_confident_predictions(self):
        eye = [[float(i == j) for j in range(4)] for i in range(4)]
        r = m13.probability_metrics(preds(SENTIMENT_LABELS, SENTIMENT_LABELS, eye))
        self.assertAlmostEqual(r["log_loss"], 0.0)
        self.assertEqual(r["brier"], 0.0)
        self.assertEqual(r["reliability"]["ece"], 0.0)
        self.assertEqual(r["risk_coverage"]["aurc"], 0.0)
        self.assertEqual({e["value"] for e in r["pr_auc_one_vs_rest"].values()}, {1.0})
        self.assertTrue(all(e["status"].startswith("unreliable") for e in r["pr_auc_one_vs_rest"].values()))

    def test_uniform_scores_match_documented_baselines(self):
        r = m13.probability_metrics(preds(SENTIMENT_LABELS, ["positive"] * 4, [[0.25] * 4] * 4))
        self.assertAlmostEqual(r["brier"], 0.75)
        self.assertAlmostEqual(r["log_loss"], math.log(4))
        self.assertEqual(r["uniform_baselines"], {"log_loss": math.log(4), "brier": 0.75})
        # the true class's own column is used (column order = SENTIMENT_LABELS, not alphabetical)
        r = m13.probability_metrics(preds(["mixed"], ["mixed"], [[0.1, 0.2, 0.2, 0.5]]))
        self.assertAlmostEqual(r["log_loss"], math.log(2))
        self.assertAlmostEqual(r["brier"], 0.01 + 0.04 + 0.04 + 0.25)

    def test_ece_bins_and_undefined_pr_auc_are_explicit(self):
        s = [0.8, 0.1, 0.05, 0.05]
        p = preds(["positive", "negative"], ["positive", "positive"], [s, s])
        r = m13.probability_metrics(p)
        b = r["reliability"]["bins"][8]  # [0.8, 0.9)
        self.assertEqual((b["records"], b["accuracy"]), (2, 0.5))
        self.assertAlmostEqual(b["mean_confidence"], 0.8)
        self.assertAlmostEqual(r["reliability"]["ece"], 0.3)
        self.assertTrue(b["status"].startswith("unreliable"))
        self.assertEqual(r["reliability"]["bins"][0]["status"], "empty")
        for lb in ("neutral", "mixed"):  # no true records: undefined, never 0
            self.assertIsNone(r["pr_auc_one_vs_rest"][lb]["value"])
            self.assertTrue(r["pr_auc_one_vs_rest"][lb]["status"].startswith("undefined"))
        pooled = m13.evaluate_predictions(p.assign(language="en"), p["predicted"].tolist())
        self.assertEqual(m13.balanced_accuracy(pooled["overall"])["value"], None)
        flags = " | ".join(m13.reliability_flags(pooled, r))
        self.assertIn("PR-AUC mixed: undefined", flags)
        self.assertIn("'mixed' has 0 true records", flags)
        self.assertIn("fewer than 10 records", flags)

    def test_risk_coverage_keeps_most_confident_first(self):
        conf = [0.95, 0.9, 0.9, 0.85, 0.8, 0.75, 0.7, 0.65, 0.6, 0.55]
        truth = ["positive"] * 8 + ["negative"] * 2  # the two least confident are wrong
        scores = [[c, 1 - c, 0, 0] for c in conf]
        rc = m13.probability_metrics(preds(truth, ["positive"] * 10, scores))["risk_coverage"]
        by = {c["coverage"]: c for c in rc["curve"]}
        self.assertEqual((by[0.8]["records_kept"], by[0.8]["risk"]), (8, 0.0))
        self.assertAlmostEqual(by[1.0]["risk"], 0.2)
        self.assertAlmostEqual(by[0.9]["risk"], 1 / 9)
        self.assertAlmostEqual(by[0.8]["lowest_kept_confidence"], 0.65)
        self.assertAlmostEqual(rc["aurc"], (1 / 9 + 0.2) / 10)

    def test_invalid_scores_are_refused(self):
        ok = {"positive": 0.7, "negative": 0.1, "neutral": 0.1, "mixed": 0.1}
        for bad in ({**ok, "positive": 0.6}, {**ok, "mixed": float("nan")}, {"positive": 1.0}):
            with self.assertRaisesRegex(m13.Refused, "fold 0"):
                m13.check_proba(pd.DataFrame([bad]), 0)
        self.assertEqual(list(m13.check_proba(pd.DataFrame([ok]), 0).columns), SENTIMENT_LABELS)


class RetiredM13Tests(unittest.TestCase):
    RETIRED = ("load", "folds", "fold_parts", "cross_validate", "summarise", "write_all", "_fit_tfidf", "_fit_xlmr",
               "run_model", "report")

    def test_python_callers_are_refused_before_any_cross_validation(self):
        for name in self.RETIRED:
            fn = getattr(m13, name)
            args = [object() for _ in inspect.signature(fn).parameters]
            with self.subTest(fn=name), no_side_effects():
                with self.assertRaises(m13.Refused) as caught:
                    fn(*args)
                self.assertEqual(str(caught.exception), m13.CV_RETIRED)

    def test_main_refuses_before_parsing(self):
        for argv in ([], ["--help"], ["tfidf", "--out", "o"], ["xlmr", "--out", "o"], ["report", "--out", "o"]):
            err = io.StringIO()
            with self.subTest(argv=argv), no_side_effects(), contextlib.redirect_stderr(err):
                self.assertEqual(m13.main(argv), 1)
            self.assertEqual(err.getvalue(), f"REFUSED: {m13.CV_RETIRED}\n")

    def test_command_line_refuses(self):
        with tempfile.TemporaryDirectory() as d:  # outside artifacts/, so a regressed run would stop before reading
            for args in ([], ["report", "--dataset", str(Path(d) / "none"), "--out", d]):
                r = subprocess.run([sys.executable, "scripts/run_experiment_m13.py", *args],
                                   cwd=m13.ROOT, capture_output=True, text=True, encoding="utf-8")
                self.assertEqual((r.returncode, r.stdout, r.stderr), (1, "", f"REFUSED: {m13.CV_RETIRED}\n"))
            self.assertEqual(list(Path(d).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
