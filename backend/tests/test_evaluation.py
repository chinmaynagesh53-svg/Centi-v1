"""Split and metric tests, plus the retired evaluator's refusal. Synthetic data only, no accuracy claims."""

import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from backend.app.services.evaluation import (
    SPLITS, SplitError, assess_adequacy, compute_metrics, distributions, evaluate_predictions,
    find_leakage, split_dataset,
)
from scripts import evaluate_baseline as baseline
from synthetic_data import training_frame

ROOT = Path(__file__).resolve().parents[2]
LABELS = ["positive", "negative", "neutral", "mixed"]


class SplitTests(unittest.TestCase):
    def setUp(self):
        self.df = training_frame(repeats=50)  # 200 per label, 50 per label and language

    def test_reproducible_and_order_independent(self):
        a = split_dataset(self.df, seed=7)
        pd.testing.assert_series_equal(a, split_dataset(self.df, seed=7))
        self.assertFalse(a.equals(split_dataset(self.df, seed=8)))
        shuffled = self.df.sample(frac=1, random_state=1)
        b = split_dataset(shuffled, seed=7)
        self.assertEqual(dict(zip(shuffled["comment_id"], b)), dict(zip(self.df["comment_id"], a)))

    def test_proportions_and_stratification(self):
        dist = distributions(self.df, split_dataset(self.df))
        self.assertEqual([dist[s]["rows"] for s in SPLITS], [560, 120, 120])  # exactly 70/15/15
        for s, n in zip(SPLITS, (140, 30, 30)):
            self.assertEqual(dist[s]["sentiment"], dict.fromkeys(LABELS, n))

    def test_no_dropped_records_and_no_overlap(self):
        split = split_dataset(self.df)
        self.assertTrue(split.isin(SPLITS).all())
        ids = [set(self.df.loc[split == s, "comment_id"]) for s in SPLITS]
        self.assertEqual(sum(map(len, ids)), len(self.df))
        self.assertEqual(set.union(*ids), set(self.df["comment_id"]))
        self.assertEqual(find_leakage(self.df, split), [])
        # Language is kept on every record of every split.
        self.assertEqual(distributions(self.df, split)["test"]["rows"],
                         sum(distributions(self.df, split)["test"]["language"].values()))

    def test_leakage_detection(self):
        df = training_frame(repeats=1).iloc[:3].copy()
        df.loc[2, "text"] = df.loc[0, "text"].upper()
        problems = find_leakage(df, pd.Series(["train", "test", "test"], index=df.index))
        self.assertTrue(any("identical text" in p for p in problems))
        df.loc[1, "comment_id"] = df.loc[0, "comment_id"]
        problems = find_leakage(df, pd.Series(["train", "test", ""], index=df.index))
        self.assertTrue(any("comment_id(s) in both train and test" in p for p in problems))
        self.assertTrue(any("not assigned" in p for p in problems))

    def test_languages_spread_proportionally(self):
        # Regression: sentiment-only shuffling gave 1-15 test records per label x language here.
        for seed in range(10):
            test = self.df[split_dataset(self.df, seed=seed) == "test"]
            cells = test.groupby(["sentiment", "language"]).size()
            self.assertEqual(len(cells), 16)
            self.assertTrue(cells.between(7, 8).all(), cells.to_dict())
        uneven = self.df[(self.df["language"] != "ru") | (self.df.index % 25 == 0)]  # 2 'ru' per label
        self.assertEqual(len(split_dataset(uneven)), len(uneven))  # rare language does not break the split

    def test_unicode_form_variants_count_as_leakage(self):
        df = training_frame(repeats=1).iloc[:2].copy()
        df.loc[0, "text"], df.loc[1, "text"] = "Me encantó", "Me encantó"  # composed vs decomposed
        problems = find_leakage(df, pd.Series(["train", "test"], index=df.index))
        self.assertTrue(any("identical text" in p for p in problems))
        df.loc[1, "text"] = "Me encantó mucho"  # similar but genuinely different comments are fine
        self.assertEqual(find_leakage(df, pd.Series(["train", "test"], index=df.index)), [])

    def test_insufficient_class_counts_fail_clearly(self):
        small = self.df[(self.df["sentiment"] != "mixed") | (self.df.index.isin(
            self.df[self.df["sentiment"] == "mixed"].index[:3]))]
        with self.assertRaisesRegex(SplitError, "'mixed' has 3 record"):
            split_dataset(small)

    def test_missing_class_fails(self):
        with self.assertRaisesRegex(SplitError, "'mixed' has 0 record"):
            split_dataset(self.df[self.df["sentiment"] != "mixed"])

    def test_duplicates_fail(self):
        dup_id = self.df.copy()
        dup_id.loc[1, "comment_id"] = dup_id.loc[0, "comment_id"]
        with self.assertRaisesRegex(SplitError, "Duplicate comment_id"):
            split_dataset(dup_id)
        dup_text = self.df.copy()
        dup_text.loc[1, "text"] = dup_text.loc[0, "text"]
        with self.assertRaisesRegex(SplitError, "Duplicate text"):
            split_dataset(dup_text)

    def test_invalid_ratios(self):
        with self.assertRaisesRegex(SplitError, "Ratios"):
            split_dataset(self.df, ratios={"train": 0.8, "validation": 0.15, "test": 0.15})

    def test_adequacy(self):
        df = training_frame(repeats=60)
        # Deterministic split: per label and language 42 train / 9 validation / 9 test.
        i = df["comment_id"].str.rsplit("_", n=1).str[1].astype(int)
        split = pd.Series("train", index=df.index).mask(i >= 42, "validation").mask(i >= 51, "test")
        self.assertEqual(assess_adequacy(df, split), [])
        small = training_frame(repeats=30)
        reasons = assess_adequacy(small, split_dataset(small))
        self.assertTrue(any("'mixed' record(s) (< 30)" in r for r in reasons))


class MetricTests(unittest.TestCase):
    def test_hand_computed_metrics(self):
        y_true = ["positive", "positive", "negative", "neutral", "mixed", "mixed"]
        y_pred = ["positive", "negative", "negative", "neutral", "mixed", "positive"]
        m = compute_metrics(y_true, y_pred)
        self.assertEqual(m["confusion_matrix"]["rows_true_columns_predicted"],
                         [[1, 1, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [1, 0, 0, 1]])
        self.assertAlmostEqual(m["accuracy"], 4 / 6)
        pos = m["per_class"]["positive"]
        self.assertEqual((pos["precision"], pos["recall"], pos["f1"]), (0.5, 0.5, 0.5))
        self.assertEqual(m["per_class"]["negative"]["precision"], 0.5)
        self.assertEqual(m["per_class"]["negative"]["recall"], 1.0)
        mixed = m["per_class"]["mixed"]
        self.assertEqual((mixed["precision"], mixed["recall"]), (1.0, 0.5))
        self.assertAlmostEqual(mixed["f1"], 2 / 3)
        self.assertAlmostEqual(m["macro_f1"], (0.5 + 2 / 3 + 1 + 2 / 3) / 4)
        self.assertAlmostEqual(m["macro_precision"], (0.5 + 0.5 + 1 + 1) / 4)
        self.assertAlmostEqual(m["macro_recall"], (0.5 + 1 + 1 + 0.5) / 4)
        self.assertAlmostEqual(m["weighted_f1"], (0.5 * 2 + 2 / 3 * 1 + 1 * 1 + 2 / 3 * 2) / 6)
        self.assertEqual(m["undefined"], [])

    def test_undefined_metrics_are_explicit(self):
        m = compute_metrics(["positive", "negative", "neutral"], ["positive", "positive", "neutral"])
        neg, mixed = m["per_class"]["negative"], m["per_class"]["mixed"]
        self.assertIsNone(neg["precision"])          # never predicted
        self.assertEqual(neg["f1"], 0.0)             # but present, so F1 is a real 0
        self.assertIsNone(mixed["recall"])
        self.assertIsNone(mixed["f1"])               # absent and never predicted
        self.assertIsNone(m["macro_f1"])             # not averaged over a silent 0
        self.assertIsNone(m["macro_precision"])      # negative never predicted
        self.assertIsNone(m["macro_recall"])         # mixed absent
        self.assertIn("mixed: F1 undefined (absent and never predicted)", m["undefined"])
        self.assertIsNone(compute_metrics([], [])["accuracy"])

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            compute_metrics(["positive"], [])
        with self.assertRaises(ValueError):
            compute_metrics(["positive"], ["happy"])

    def test_per_language_and_mixed(self):
        df = training_frame(repeats=1)
        df = df[df["language"] != "ru"]
        y_pred = ["mixed" if lang == "en" else label for lang, label in zip(df["language"], df["sentiment"])]
        result = evaluate_predictions(df, y_pred)
        self.assertIsNone(result["per_language"]["ru"])   # absent language is shown, not skipped
        self.assertEqual(result["per_language"]["es"]["accuracy"], 1.0)
        en = result["per_language"]["en"]
        self.assertEqual(en["accuracy"], 0.25)
        self.assertEqual(en, compute_metrics(df.loc[df["language"] == "en", "sentiment"].tolist(),
                                             ["mixed"] * 4))
        self.assertEqual(result["mixed"], result["overall"]["per_class"]["mixed"])
        self.assertEqual(result["mixed"]["predicted"], 6)


class RetiredEvaluatorTests(unittest.TestCase):
    """evaluate_baseline.py refuses every call before any data access or side effect. No dataset is needed."""

    REASON = "evaluate_baseline.py is retired because it cannot protect held-out data. Use eval_pipeline.py instead."
    # Everything the old evaluator used to resolve paths, read, split, train, score or clean up.
    WORK = ("Path", "load_dataset", "validate", "split_dataset", "TfidfBaseline", "evaluate_predictions", "shutil")

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.csv, self.out = self.tmp / "absent.csv", self.tmp / "run"  # never created
        self.work = {}
        for name in self.WORK:
            patch = mock.patch.object(baseline, name, side_effect=AssertionError(f"{name} was used"))
            self.work[name] = patch.start()
            self.addCleanup(patch.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def assert_refused(self, *args, **kwargs):
        with self.assertRaises(baseline.EvaluationRefused) as caught:
            baseline.run_evaluation(*args, **kwargs)
        self.assertEqual(str(caught.exception), self.REASON)
        self.assert_untouched()

    def assert_untouched(self):
        for name, used in self.work.items():
            self.assertEqual(used.mock_calls, [], name)
        self.assertFalse(self.csv.exists() or self.out.exists())

    def test_refuses_before_using_its_arguments(self):
        self.assert_refused(object(), object())  # neither is a path, so any use would fail differently

    def test_refuses_a_normal_call_without_reading_or_writing(self):
        self.assert_refused(self.csv, self.out)
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_seed_does_not_bypass_the_refusal(self):
        for seed in (0, 3, 42):
            with self.subTest(seed=seed):
                self.assert_refused(self.csv, self.out, seed=seed)

    def test_allow_small_does_not_bypass_the_refusal(self):
        self.assert_refused(self.csv, self.out, allow_small=True)

    def test_refuses_before_checking_or_changing_an_existing_output(self):
        existing = self.tmp / "existing"
        existing.mkdir()
        (existing / "keep.txt").write_text("keep me", encoding="utf-8")
        self.assert_refused(self.csv, existing)
        self.assertEqual([p.name for p in existing.iterdir()], ["keep.txt"])
        self.assertEqual((existing / "keep.txt").read_text(encoding="utf-8"), "keep me")

    def test_main_refuses_when_called_from_python(self):
        for argv in ([str(self.csv), str(self.out)], [], ["--help"]):
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(baseline.main(argv), 1)
                self.assertEqual(err.getvalue().strip(), f"ERROR: {self.REASON}")
        self.assert_untouched()

    def test_command_line(self):
        for args in ([str(self.csv), str(self.out), "--seed", "5"], [], ["--help"]):
            with self.subTest(args=args):
                result = subprocess.run([sys.executable, "scripts/evaluate_baseline.py", *args],
                                        cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(result.returncode, 1)
                self.assertEqual((result.stdout, result.stderr.strip()), ("", f"ERROR: {self.REASON}"))
                self.assertEqual(list(self.tmp.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
