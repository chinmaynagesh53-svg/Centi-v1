"""Splitting, metrics and report tests. Synthetic data only: plumbing checks, no accuracy claims."""

import json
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
from scripts.evaluate_baseline import ADEQUATE, PIPELINE_TEST, EvaluationRefused, run_evaluation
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


class ReportTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, df, name="data.csv"):
        path = self.tmp / name
        df.to_csv(path, index=False, encoding="utf-8")
        return path

    def test_report_generation(self):
        df = training_frame(repeats=30)  # 480 rows: passes the row guard, too small held-out sets
        out = self.tmp / "run"
        report = run_evaluation(self.write(df), out, seed=3)
        self.assertEqual({p.name for p in out.iterdir()},
                         {"evaluation.json", "evaluation.md", "split_assignments.csv", "model"})
        self.assertEqual(json.loads((out / "evaluation.json").read_text(encoding="utf-8")), report)
        self.assertEqual(report["status"], PIPELINE_TEST)
        self.assertEqual(report["split"]["seed"], 3)
        self.assertEqual(report["test_metrics"]["role"], "final held-out test evaluation")
        self.assertNotEqual(report["validation_metrics"]["role"], report["test_metrics"]["role"])
        self.assertEqual(report["test_metrics"]["overall"]["records"], 72)
        self.assertEqual(report["model"]["trained_on"], "train split only")
        md = (out / "evaluation.md").read_text(encoding="utf-8")
        for heading in ("PIPELINE TEST ONLY", "## Validation metrics", "## Final held-out test evaluation",
                        "Confusion matrix", "Mixed class", "Per language"):
            self.assertIn(heading, md)
        # No comment text in any report.
        everything = md + (out / "evaluation.json").read_text(encoding="utf-8") + \
            (out / "split_assignments.csv").read_text(encoding="utf-8")
        for text in df["text"]:
            self.assertNotIn(text, everything)
        assignments = pd.read_csv(out / "split_assignments.csv", dtype=str)
        self.assertEqual(sorted(assignments["comment_id"]), sorted(df["comment_id"]))
        self.assertEqual(json.loads((out / "model" / "metadata.json").read_text(encoding="utf-8"))
                         ["training_rows"], (assignments["split"] == "train").sum())

    def test_refuses_overwrite(self):
        out = self.tmp / "run"
        out.mkdir()
        (out / "keep.txt").write_text("keep me", encoding="utf-8")
        with self.assertRaisesRegex(EvaluationRefused, "already exists"):
            run_evaluation(self.write(training_frame(repeats=30)), out)
        self.assertEqual([p.name for p in out.iterdir()], ["keep.txt"])

    def test_refuses_smoke_file_small_and_invalid_data(self):
        with self.assertRaisesRegex(EvaluationRefused, "smoke-test file"):
            run_evaluation(ROOT / "data" / "samples" / "smoke_test.csv", self.tmp / "a", allow_small=True)
        with self.assertRaisesRegex(EvaluationRefused, "--allow-small"):
            run_evaluation(self.write(training_frame(repeats=5)), self.tmp / "b")
        bad = training_frame(repeats=30)
        bad.loc[0, "sentiment"] = "happy"
        with self.assertRaisesRegex(EvaluationRefused, "failed validation"):
            run_evaluation(self.write(bad, "bad.csv"), self.tmp / "c")
        self.assertFalse(any((self.tmp / x).exists() for x in "abc"))

    def test_failed_write_leaves_nothing(self):
        out = self.tmp / "run"
        with mock.patch("backend.app.models.tfidf_baseline.TfidfBaseline.save", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                run_evaluation(self.write(training_frame(repeats=30)), out)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["data.csv"])

    def test_markdown_agrees_with_json(self):
        report = run_evaluation(self.write(training_frame(repeats=30)), self.tmp / "run")
        md = (self.tmp / "run" / "evaluation.md").read_text(encoding="utf-8")
        for key in ("validation_metrics", "test_metrics"):
            o = report[key]["overall"]
            self.assertIn(f"Records: {o['records']} · Accuracy: {o['accuracy']:.4f}", md)
            for row in o["confusion_matrix"]["rows_true_columns_predicted"]:
                self.assertIn(" | ".join(map(str, row)), md)

    def test_allow_small_is_marked_pipeline_test(self):
        report = run_evaluation(self.write(training_frame(repeats=10)), self.tmp / "r", allow_small=True)
        self.assertEqual(report["status"], PIPELINE_TEST)
        self.assertIn("< 400", report["status_reasons"][0])
        self.assertNotEqual(report["status"], ADEQUATE)

    def test_command_line(self):
        out = self.tmp / "cli"
        result = subprocess.run([sys.executable, "scripts/evaluate_baseline.py", str(self.write(training_frame(30))),
                                 str(out), "--seed", "5"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"Status: {PIPELINE_TEST}", result.stdout)
        again = subprocess.run([sys.executable, "scripts/evaluate_baseline.py", str(self.tmp / "data.csv"),
                                str(out)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(again.returncode, 1)
        self.assertIn("already exists", again.stderr)


if __name__ == "__main__":
    unittest.main()
