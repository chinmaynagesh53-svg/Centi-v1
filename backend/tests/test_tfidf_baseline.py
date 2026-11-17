"""TF-IDF baseline pipeline tests (plumbing only, synthetic data; no accuracy claims)."""

import json
import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

from backend.app.models.tfidf_baseline import METADATA_FILE, MODEL_FILE, TfidfBaseline, preprocess
from backend.app.schemas.sentiment import Prediction
from synthetic_data import training_frame

LABELS = {"positive", "negative", "neutral", "mixed"}


class TfidfBaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = TfidfBaseline.train(training_frame())

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_predictions_are_structured_four_class(self):
        preds = self.model.predict(["I love it", "Это ужасно", "El pedido llegó"])
        self.assertEqual(len(preds), 3)
        for p in preds:
            self.assertIsInstance(p, Prediction)
            self.assertIn(p.label, LABELS)
            self.assertEqual(set(p.probabilities), LABELS)
            self.assertAlmostEqual(sum(p.probabilities.values()), 1.0, places=6)
            self.assertEqual(p.confidence, max(p.probabilities.values()))

    def test_prediction_schema_rejects_unknown_label(self):
        with self.assertRaises(ValidationError):
            Prediction(label="happy", confidence=0.5, probabilities={})

    def test_predict_rejects_malformed_input(self):
        for bad in ([""], ["   "], [None], [3], [float("nan")], "a bare string"):
            with self.assertRaises(ValueError):
                self.model.predict(bad)
        self.assertEqual(self.model.predict([]), [])

    def test_training_rejects_invalid_label(self):
        df = training_frame()
        df.loc[0, "sentiment"] = "happy"
        with self.assertRaisesRegex(ValueError, "Invalid sentiment label"):
            TfidfBaseline.train(df)

    def test_training_rejects_missing_class_and_column(self):
        df = training_frame()
        with self.assertRaisesRegex(ValueError, "no records for label.*mixed"):
            TfidfBaseline.train(df[df["sentiment"] != "mixed"])
        with self.assertRaisesRegex(ValueError, "Missing required column"):
            TfidfBaseline.train(df.drop(columns=["language"]))

    def test_training_rejects_duplicate_text(self):
        df = training_frame()
        df.loc[1, "text"] = df.loc[0, "text"].upper()
        with self.assertRaisesRegex(ValueError, "Duplicate text"):
            TfidfBaseline.train(df)

    def test_preprocessing_is_consistent(self):
        self.assertEqual(preprocess("  Great  PRODUCT\n"), "great product")
        self.assertIs(self.model.pipeline.named_steps["tfidf"].preprocessor, preprocess)
        a, b = self.model.predict(["Great screen, but the battery is terrible",
                                   "  GREAT   screen, but the BATTERY is terrible "])
        self.assertEqual(a, b)

    def test_save_load_roundtrip(self):
        self.model.save(self.tmp / "m", training_rows=48)
        loaded = TfidfBaseline.load(self.tmp / "m")
        texts = ["I love it", "Заказ доставлен", "बैटरी खराब है"]
        self.assertEqual(loaded.predict(texts), self.model.predict(texts))
        meta = json.loads((self.tmp / "m" / METADATA_FILE).read_text(encoding="utf-8"))
        self.assertEqual(meta["training_rows"], 48)
        self.assertEqual(set(meta["labels"]), LABELS)

    def test_save_refuses_overwrite(self):
        self.model.save(self.tmp / "m", training_rows=48)
        with self.assertRaises(FileExistsError):
            self.model.save(self.tmp / "m", training_rows=48)

    def test_load_refuses_tampered_or_mismatched_files(self):
        self.model.save(self.tmp / "m", training_rows=48)
        meta_path = self.tmp / "m" / METADATA_FILE
        meta = json.loads(meta_path.read_text(encoding="utf-8"))

        meta_path.write_text(json.dumps({**meta, "sklearn_version": "0.0"}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "retrain"):
            TfidfBaseline.load(self.tmp / "m")

        meta_path.write_text(json.dumps(meta), encoding="utf-8")
        with open(self.tmp / "m" / MODEL_FILE, "ab") as f:
            f.write(b"tampered")
        with self.assertRaisesRegex(ValueError, "hash"):
            TfidfBaseline.load(self.tmp / "m")

    def test_load_missing_folder(self):
        with self.assertRaises(FileNotFoundError):
            TfidfBaseline.load(self.tmp / "absent")


if __name__ == "__main__":
    unittest.main()
