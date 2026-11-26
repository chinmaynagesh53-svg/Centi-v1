"""M12 regression tests: report rounding, recorded settings, overwrite guards, retired experiment paths."""

import inspect
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.app.models.tfidf_baseline import TfidfBaseline, build_pipeline
from scripts import run_error_analysis_m10 as m10
from scripts import run_experiment_m9 as m9
from scripts import run_tfidf_investigation_m11 as m11
from scripts.evaluate_baseline import EvaluationRefused, _round
from synthetic_data import training_frame

with mock.patch.dict(os.environ):  # importing the checker sets HF_HUB_OFFLINE; keep that out of other tests
    from scripts import check_model_artifacts as checker

M9_METRICS = m9.ROOT / "artifacts" / "experiments" / "m9_single_review_196" / "metrics.json"


class RoundTests(unittest.TestCase):
    def test_small_learning_rates_keep_their_value(self):
        for lr in (3e-5, 2e-5, 5e-6, 1e-4, 0.00012345):
            self.assertNotEqual(_round(lr), 0.0)
            self.assertAlmostEqual(_round(lr), lr, delta=abs(lr) * 1e-3)
        self.assertEqual(_round(3e-5), 3e-5)
        self.assertEqual(_round(-2e-6), -2e-6)

    def test_ordinary_values_unchanged_from_previous_format(self):
        self.assertEqual(_round(0.855172), 0.8552)
        self.assertEqual(_round(0.1), 0.1)
        self.assertEqual(_round(0.001), 0.001)
        self.assertEqual(_round(0.0123456), 0.0123)
        self.assertEqual(_round(1234.567891), 1234.5679)

    def test_zero_ints_and_special_values(self):
        self.assertEqual(_round(0.0), 0.0)
        self.assertEqual(_round(0), 0)
        self.assertIsInstance(_round(7), int)
        self.assertTrue(math.isnan(_round(float("nan"))))
        self.assertEqual(_round(float("inf")), float("inf"))

    def test_nested_structures(self):
        self.assertEqual(_round({"a": [3e-5, 0.123456], "b": (1, 0.5)}), {"a": [3e-5, 0.1235], "b": [1, 0.5]})

    def test_m9_config_written_with_actual_learning_rate(self):
        with tempfile.TemporaryDirectory() as d:
            m9.write_json(Path(d) / "c.json", {"xlm_roberta": m9.XLMR_CFG})
            saved = json.loads((Path(d) / "c.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["xlm_roberta"]["learning_rate"], m9.XLMR_CFG["learning_rate"])
        self.assertEqual(saved["xlm_roberta"], m9.XLMR_CFG)


class RecordedSettingsTests(unittest.TestCase):
    def test_sklearn_settings_separate_configured_from_defaulted(self):
        frame = training_frame()
        model = TfidfBaseline(build_pipeline().fit(frame["text"].tolist(), frame["sentiment"].tolist()))
        s = m9.sklearn_settings(model.pipeline)
        self.assertEqual(s["configured"]["tfidf__analyzer"], "char_wb")
        self.assertEqual(s["configured"]["clf__class_weight"], "balanced")
        self.assertTrue(s["configured"]["tfidf__preprocessor"].endswith("tfidf_baseline.preprocess"))
        self.assertEqual(s["defaulted"]["clf__C"], 1.0)  # C was never chosen; it is the library default
        self.assertEqual(s["defaulted"]["tfidf__min_df"], 1)
        self.assertFalse(set(s["configured"]) & set(s["defaulted"]))

    def test_sklearn_settings_handles_feature_union(self):
        from scripts.run_tfidf_investigation_m11 import make
        s = m9.sklearn_settings(make("char25_word12_C10"))
        self.assertEqual(s["configured"]["tfidf__char__analyzer"], "char_wb")
        self.assertEqual(s["defaulted"]["tfidf__word__analyzer"], "word")
        self.assertEqual(s["configured"]["clf__C"], 10.0)

    def test_seeds_follow_module_settings(self):
        old = m9.SPLIT_SEED, m9.TRAIN_SEED
        try:
            m9.SPLIT_SEED, m9.TRAIN_SEED = 2, 7
            self.assertEqual(m9.seeds(), {"split_seed": 2, "train_seed": 7})
        finally:
            m9.SPLIT_SEED, m9.TRAIN_SEED = old
        self.assertEqual(m9.seeds(), {"split_seed": 42, "train_seed": 42})

    @unittest.skipUnless(M9_METRICS.exists(), "M9 artifacts not present")
    def test_report_heading_uses_recorded_split_seed(self):
        metrics = json.loads(M9_METRICS.read_text(encoding="utf-8"))
        self.assertIn("## Split (seed 42,", m9.render(metrics))
        metrics["split"]["seed"] = 7
        self.assertIn("## Split (seed 7,", m9.render(metrics))


class OverwriteGuardTests(unittest.TestCase):
    def test_historical_folders_are_refused(self):
        for h in m9.HISTORICAL:
            for target in (h, h / "seed_runs" / "new_run", h / "anything.json"):
                with self.assertRaises(SystemExit):
                    m9.refuse_historical(target)

    def test_new_folders_are_allowed(self):
        m9.refuse_historical(m9.ROOT / "artifacts" / "experiments" / "repro_m9")
        m9.refuse_historical(m9.ROOT / "artifacts" / "experiments" / "m9_single_review_196_repro")

    def test_m10_report_refuses_without_changing_an_existing_output(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / "per_class_comparison.csv").write_text("sentinel", encoding="utf-8")
            with self.assertRaises(EvaluationRefused):
                m10.stage_report(out)
            self.assertEqual((out / "per_class_comparison.csv").read_text(encoding="utf-8"), "sentinel")
            self.assertEqual(sorted(p.name for p in out.iterdir()), ["per_class_comparison.csv"])

    def test_write_new_never_overwrites(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.json"
            m9.write_new(p, "first")
            with self.assertRaises(FileExistsError):
                m9.write_new(p, "second")
            self.assertEqual(p.read_text(encoding="utf-8"), "first")


class OptimisedModeTests(unittest.TestCase):
    """Safeguards must not be bare asserts: python -O removes those."""
    SCRIPTS = ["run_experiment_m9.py", "run_error_analysis_m10.py", "run_tfidf_investigation_m11.py",
               "check_model_artifacts.py"]

    def test_no_bare_asserts_in_experiment_scripts(self):
        import ast
        for name in self.SCRIPTS:
            tree = ast.parse((m9.ROOT / "scripts" / name).read_text(encoding="utf-8"))
            self.assertEqual([n.lineno for n in ast.walk(tree) if isinstance(n, ast.Assert)], [], name)

    def test_require_keeps_the_assertion_failure_type(self):
        with self.assertRaisesRegex(AssertionError, "historical artifacts changed"):
            m9.require(False, "historical artifacts changed")
        m9.require(True, "unused")

    def test_safeguard_still_fails_under_python_O(self):
        code = ("assert False  # removed by -O; proves the safeguard below does not rely on assert\n"
                "from scripts import run_experiment_m9 as m\nm.require(False, 'safeguard failed')")
        r = subprocess.run([sys.executable, "-O", "-c", code],
                           cwd=m9.ROOT, capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("IntegrityError: safeguard failed", r.stderr)


class RetiredExperimentTests(unittest.TestCase):
    REFUSING = {
        m9: "main build_dataset load_split stage_tfidf stage_xlmr stage_report",
        m10: "main m9_hashes stage_seeds load_preds class_metrics seed_summary stage_report",
        m11: "main stream_hashes read verify_runs check_baseline_reproduces diagnostics scores "
             "run_validation_experiments run_rows",
        checker: "main read probe check_tfidf check_xlmr",
    }

    def test_python_callers_are_refused_before_any_side_effect(self):
        for module, names in self.REFUSING.items():
            for name in names.split():
                with self.subTest(script=module.__name__, function=name):
                    function = getattr(module, name)
                    args = [object() for _ in inspect.signature(function).parameters]
                    blocked = mock.Mock(side_effect=AssertionError("side effect before refusal"))
                    # These also keep a regression away from real data: some of these functions take no arguments.
                    with (mock.patch("builtins.open", blocked), mock.patch("pandas.read_csv", blocked),
                          mock.patch.multiple(Path, open=blocked, read_text=blocked, read_bytes=blocked,
                                              exists=blocked, mkdir=blocked, rglob=blocked),
                          mock.patch.object(sys, "argv", ["retired"]),
                          self.assertRaises(EvaluationRefused) as caught):
                        function(*args)
                    self.assertEqual(str(caught.exception), m9.RETIRED)
                    blocked.assert_not_called()

    def test_command_line_is_refused(self):
        # A temp output is outside artifacts/, so even a regressed script would stop before reading data.
        with tempfile.TemporaryDirectory() as d:
            for name in OptimisedModeTests.SCRIPTS:
                for flags in ([], ["-O"]):
                    for args in ([], ["--help"], ["report", d]):
                        with self.subTest(script=name, flags=flags, args=args):
                            r = subprocess.run([sys.executable, *flags, str(m9.ROOT / "scripts" / name), *args],
                                               cwd=m9.ROOT, capture_output=True, text=True, encoding="utf-8")
                            self.assertEqual((r.returncode, r.stdout, r.stderr), (1, "", f"ERROR: {m9.RETIRED}\n"))
            self.assertEqual(list(Path(d).iterdir()), [])


class PredictInputTests(unittest.TestCase):
    def test_bare_string_is_rejected_not_split_into_characters(self):
        model = TfidfBaseline(build_pipeline().fit(training_frame()["text"], training_frame()["sentiment"]))
        with self.assertRaises(ValueError):
            model.predict("I love it")
        with self.assertRaises(ValueError):
            model.predict(b"bytes")
        self.assertEqual(len(model.predict(["I love it"])), 1)


if __name__ == "__main__":
    unittest.main()
