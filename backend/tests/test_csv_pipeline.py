"""End-to-end tests: CSV -> validation -> classification -> conditional breakdown -> export."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from backend.app.schemas.sentiment import OUTPUT_COLUMNS, Prediction
from backend.app.services.csv_pipeline import classify_frame, process_csv
from backend.app.services.ingestion import IngestionError, ingest_csv
from synthetic_data import training_frame

ROOT = Path(__file__).resolve().parents[2]
SMOKE = ROOT / "data" / "samples" / "smoke_test.csv"


class LookupClassifier:
    """Deterministic stand-in model: returns the smoke file's own label for each text."""

    def __init__(self):
        df = pd.read_csv(SMOKE, dtype=str, encoding="utf-8")
        self.labels = dict(zip(df["text"], df["sentiment"]))
        self.seen = []

    def predict(self, texts):
        self.seen.extend(texts)
        return [Prediction(label=self.labels.get(t, "neutral"), confidence=0.9, probabilities={})
                for t in texts]


class SplitExtractor:
    """Test double: splits on the connective ', but ' / ', pero ' etc. into exact spans."""

    def extract(self, text):
        for sep in (", but ", ", pero ", ", но ", ", लेकिन "):
            if sep in text:
                left, right = text.split(sep, 1)
                return [{"text": left, "sentiment": "positive"},
                        {"text": right.rstrip(".।"), "sentiment": "negative"}]
        return []


class CsvPipelineTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.input = self.tmp / "input.csv"
        raw = SMOKE.read_text(encoding="utf-8")
        self.input.write_text(raw + 'bad_001,"",en,neutral\nbad_002,"Bonjour",fr,neutral\n', encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_end_to_end_with_breakdown(self):
        classifier = LookupClassifier()
        out_path = self.tmp / "out.csv"
        summary = process_csv(self.input, out_path, classifier, SplitExtractor())

        self.assertTrue(out_path.read_bytes().startswith(b"\xef\xbb\xbf"))  # UTF-8 BOM
        source = pd.read_csv(self.input, dtype=str, keep_default_na=False, encoding="utf-8")
        out = pd.read_csv(out_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")

        # Every record once, original columns and values untouched, in order.
        self.assertEqual(list(out.columns), list(source.columns) + OUTPUT_COLUMNS)
        pd.testing.assert_frame_equal(out[source.columns], source)
        self.assertEqual(summary["rows"], 18)
        self.assertEqual((summary["classified"], summary["invalid"]), (16, 2))
        self.assertEqual(len(classifier.seen), 16)  # invalid rows are never classified

        for _, row in out.iterrows():
            if row["comment_id"].startswith("bad_"):
                self.assertNotEqual(row["processing_error"], "")
                self.assertEqual(row["overall_sentiment"], "")
                self.assertEqual(row["sentiment_breakdown"], "")
            elif row["overall_sentiment"] == "mixed":
                self.assertEqual(row["breakdown_status"], "ok", row["breakdown_note"])
                portions = json.loads(row["sentiment_breakdown"])
                self.assertEqual({x["sentiment"] for x in portions}, {"positive", "negative"})
                for portion in portions:
                    self.assertIn(portion["text"], row["text"])
            else:
                self.assertEqual(row["breakdown_status"], "not_applicable")
                self.assertEqual(row["sentiment_breakdown"], "")
        self.assertEqual(summary["breakdown_status"], {"not_applicable": 12, "ok": 4})

    def test_without_extractor_mixed_rows_are_unavailable(self):
        out = classify_frame(ingest_csv(SMOKE), LookupClassifier())
        mixed = out[out["overall_sentiment"] == "mixed"]
        self.assertEqual(len(mixed), 4)
        self.assertTrue((mixed["breakdown_status"] == "unavailable").all())
        self.assertTrue((mixed["sentiment_breakdown"] == "").all())

    def test_refuses_to_overwrite(self):
        with self.assertRaisesRegex(IngestionError, "different from the input"):
            process_csv(self.input, self.input, LookupClassifier())
        existing = self.tmp / "exists.csv"
        existing.write_text("keep me", encoding="utf-8")
        with self.assertRaisesRegex(IngestionError, "already exists"):
            process_csv(self.input, existing, LookupClassifier())
        self.assertEqual(existing.read_text(encoding="utf-8"), "keep me")

    def test_classifier_count_mismatch_fails(self):
        class Broken:
            def predict(self, texts):
                return []
        with self.assertRaises(RuntimeError):
            classify_frame(ingest_csv(SMOKE), Broken())

    def test_command_line_train_and_classify(self):
        train_csv, model_dir, out_csv = self.tmp / "train.csv", self.tmp / "model", self.tmp / "out.csv"
        training_frame().to_csv(train_csv, index=False, encoding="utf-8")
        py = sys.executable

        refused = subprocess.run([py, "scripts/train_baseline.py", str(train_csv), str(model_dir)],
                                 cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(refused.returncode, 1)
        self.assertIn("smoke-test", refused.stderr)

        trained = subprocess.run([py, "scripts/train_baseline.py", str(train_csv), str(model_dir), "--allow-small"],
                                 cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(trained.returncode, 0, trained.stderr)

        run = subprocess.run([py, "scripts/classify_csv.py", str(self.input), str(out_csv), "--model-dir", str(model_dir)],
                             cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(run.returncode, 0, run.stderr)
        summary = json.loads(run.stdout)
        self.assertEqual((summary["rows"], summary["classified"], summary["invalid"]), (18, 16, 2))
        self.assertEqual(len(pd.read_csv(out_csv, dtype=str, encoding="utf-8-sig")), 18)


if __name__ == "__main__":
    unittest.main()
