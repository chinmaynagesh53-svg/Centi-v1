"""Calibration metrics, temperature scaling, error categories and the fixed experiment set (synthetic data only)."""
import contextlib
import inspect
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from backend.tests.test_eval_pipeline import no_side_effects
from scripts import eval_pipeline as ep
from scripts import v1_en_improvement as im
from scripts import verify_backend_inference as vb

with mock.patch.dict(os.environ):  # importing the XLM-R runners redirects HF and temp folders for the process
    from scripts import run_experiment_xlmr_470 as x470
    from scripts import run_xlmr_train_validate as xtv


class CalibrationMetricsTest(unittest.TestCase):
    def test_perfect_and_known_values(self):
        y = np.array([0, 1, 2, 3])
        p = np.eye(4)[y]
        m = im.prob_metrics(p, y)
        self.assertEqual((m["accuracy"], m["brier"], m["ece_10_bins"]), (1.0, 0.0, 0.0))
        self.assertAlmostEqual(m["log_loss"], 0.0, places=9)
        u = im.prob_metrics(np.full((4, 4), 0.25), y)  # uniform: Brier 0.75, log loss ln 4
        self.assertAlmostEqual(u["brier"], 0.75)
        self.assertAlmostEqual(u["log_loss"], np.log(4))

    def test_ece_measures_overconfidence(self):
        conf = np.full(10, 0.9)
        correct = np.array([1] * 5 + [0] * 5, dtype=float)
        e, table = im.ece(conf, correct)
        self.assertAlmostEqual(e, 0.4)
        self.assertEqual(table, [{"bin": "0.8-0.9", "n": 10, "mean_confidence": 0.9, "accuracy": 0.5}])

    def test_bands_cover_every_record(self):
        rng = np.random.default_rng(0)
        p = rng.dirichlet(np.ones(4), 200)
        y = rng.integers(0, 4, 200)
        m = im.prob_metrics(p, y)
        self.assertEqual(sum(b["n"] for b in m["confidence_bands"]), 200)
        self.assertEqual(sum(r["n"] for r in m["reliability"]), 200)

    def test_temperature_keeps_argmax_and_fixes_underconfidence(self):
        rng = np.random.default_rng(1)
        y = rng.integers(0, 4, 400)
        logits = np.eye(4)[y] * 4 + rng.normal(0, 1, (400, 4))
        sharp = np.exp(logits) / np.exp(logits).sum(1, keepdims=True)
        soft = im.apply_temperature(sharp, 3.0)  # an under-confident version of a well-fitted model
        t = im.fit_temperature(soft, y)
        self.assertLess(t, 1.0)
        fixed = im.apply_temperature(soft, t)
        np.testing.assert_array_equal(fixed.argmax(1), soft.argmax(1))
        np.testing.assert_allclose(fixed.sum(1), 1.0)
        self.assertLess(im.prob_metrics(fixed, y)["log_loss"], im.prob_metrics(soft, y)["log_loss"])


class CategoriesAndPlanTest(unittest.TestCase):
    def test_categories(self):
        self.assertEqual(im.categories("great"), ["short (<=5 words)"])
        cats = im.categories("I did not like it but the staff were kind and the room was clean overall")
        self.assertIn("negation", cats)
        self.assertIn("contrast / multi-aspect", cats)
        self.assertIn("emoji", im.categories("love it 😂"))
        self.assertIn("possible irony marker", im.categories("yeah right, best service ever"))
        self.assertNotIn("non-ASCII letters (code-mixing proxy)", im.categories("love it 😂"))
        self.assertIn("non-ASCII letters (code-mixing proxy)", im.categories("muy bueno, señor"))

    def test_experiment_set_is_the_preregistered_one(self):
        self.assertEqual([n for n, _, _ in im.EXPERIMENTS], [
            "E1_char_lr_C8", "E1_char_lr_C16", "E1_char_lr_C32", "E2_word_lr_C1", "E2_word_lr_C4", "E2_word_lr_C16",
            "E3_charword_lr_C4", "E3_charword_lr_C16", "E4_char_lr_unweighted_C4", "E5_charword_svm_C0.1",
            "E5_charword_svm_C0.3"])

    def test_refuses_existing_output(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(im.main(["analyse", d]), 1)

    def test_backend_harness_refuses_bad_arguments(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(vb.main(["svm", d, str(Path(d) / "o.json")]), 1)
            self.assertEqual(vb.main(["tfidf", d, d]), 1)  # output exists


class TrainingBlockedTest(unittest.TestCase):
    def test_stage_functions_refuse_before_any_side_effect(self):
        for fn, error in ((im.run_experiments, ep.Refused), (im.run_calibrate, ep.Refused),
                          (x470.train, x470.Refused), (x470.run_train, x470.Refused)):
            args = [object() for _ in inspect.signature(fn).parameters]
            with self.subTest(fn=fn.__name__), no_side_effects():
                with self.assertRaises(error) as caught:
                    fn(*args)
                self.assertEqual(str(caught.exception), ep.TRAINING_BLOCKED)

    def test_mains_refuse_before_any_side_effect(self):
        for main, argv in ((im.main, ["experiments"]), (im.main, ["experiments", "out"]),
                           (im.main, ["calibrate", "out", "--model", "m"]), (x470.main, ["train"]),
                           (xtv.main, ["--help"]), (xtv.main, ["out"])):
            err = io.StringIO()
            with self.subTest(main=main.__module__, argv=argv), no_side_effects(), contextlib.redirect_stderr(err):
                self.assertEqual(main(argv), 1)
            self.assertEqual(err.getvalue(), f"REFUSED: {ep.TRAINING_BLOCKED}\n")

    def test_command_lines_refuse(self):
        # Only argument forms that stop by themselves if a block regresses. `run_experiment_xlmr_470.py train` is
        # tested in-process only, because a regressed subprocess would read real data.
        for script, args in (("v1_en_improvement.py", ["experiments"]), ("v1_en_improvement.py", ["calibrate"]),
                             ("run_xlmr_train_validate.py", [])):
            r = subprocess.run([sys.executable, f"scripts/{script}", *args],
                               cwd=ep.ROOT, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual((r.returncode, r.stderr), (1, f"REFUSED: {ep.TRAINING_BLOCKED}\n"))


if __name__ == "__main__":
    unittest.main()
