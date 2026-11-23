"""TF-IDF baseline pipeline tests (plumbing only, synthetic data; no accuracy claims)."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pydantic import ValidationError

from backend.app.models import tfidf_baseline as tf, xlm_roberta as xr
from backend.app.models.tfidf_baseline import METADATA_FILE, MODEL_FILE, TfidfBaseline, preprocess
from backend.app.schemas.sentiment import Prediction
from scripts import eval_pipeline as ep
from synthetic_data import training_frame

LABELS = {"positive", "negative", "neutral", "mixed"}


class TfidfBaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        frame = training_frame()
        cls.model = TfidfBaseline(tf.build_pipeline().fit(frame["text"].tolist(), frame["sentiment"].tolist()))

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

    def test_direct_training_refuses_before_any_side_effect(self):
        for model_class, options in ((TfidfBaseline, {}), (TfidfBaseline, {"C": 0.5}), (tf.TfidfLinearSvm, {}),
                                     (xr.XlmRoberta, {}), (xr.XlmRoberta, {"config": {}})):
            blocked = mock.Mock(side_effect=AssertionError("side effect before refusal"))
            with (self.subTest(model=model_class.__name__, options=options),
                  mock.patch.multiple(tf, validate=blocked, build_pipeline=blocked),
                  mock.patch.multiple(xr, validate=blocked, load_base=blocked)):
                with self.assertRaises(RuntimeError) as caught:
                    model_class.train(object(), **options)
                self.assertEqual(str(caught.exception), ep.TRAINING_BLOCKED)
                blocked.assert_not_called()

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
