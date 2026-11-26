"""End-to-end tests: CSV -> validation -> classification -> conditional breakdown -> export."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from backend.app.models.tfidf_baseline import TfidfBaseline, build_pipeline
from backend.app.schemas.sentiment import OUTPUT_COLUMNS, Prediction
from backend.app.services.annotation import DATA_USE_NOTICE
from backend.app.services.csv_pipeline import classify_frame, process_csv
from backend.app.services.ingestion import IngestionError, ingest_csv
from scripts import eval_pipeline as ep, train_baseline
from synthetic_data import training_frame

ROOT = Path(__file__).resolve().parents[2]
SMOKE = ROOT / "data" / "samples" / "smoke_test.csv"
# model_info as load_model returns it, for tests that replace the loader with a stand-in model
FAKE_INFO = {"model_type": "tfidf", "weights_sha256": "0" * 64, "production": False, "provenance": None}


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
        self.assertEqual(list(out.columns), list(source.columns) + OUTPUT_COLUMNS + ["data_use_notice"])
        self.assertEqual(out["data_use_notice"].tolist(), [DATA_USE_NOTICE] * len(out))  # every row, invalid ones too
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

    def test_input_with_notice_column_is_refused_like_other_output_columns(self):
        clash = self.tmp / "clash.csv"
        clash.write_text("comment_id,text,language,data_use_notice\n1,good,en,mine\n", encoding="utf-8")
        with self.assertRaisesRegex(IngestionError, r"output column\(s\) \['data_use_notice'\]"):
            process_csv(clash, self.tmp / "o.csv", LookupClassifier())
        self.assertFalse((self.tmp / "o.csv").exists())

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

    def test_train_baseline_main_refuses_before_reading_or_fitting(self):
        for argv in ([], ["--help"], ["in.csv", "out"], ["in.csv", "out", "--allow-small"]):
            blocked = mock.Mock(side_effect=AssertionError("side effect before refusal"))
            with mock.patch.object(train_baseline, "load_dataset", blocked), \
                    mock.patch.object(TfidfBaseline, "train", blocked):
                self.assertEqual(train_baseline.main(argv), 1)
            blocked.assert_not_called()

    def test_command_line_training_is_blocked_and_classify_works(self):
        train_csv, model_dir, out_csv = self.tmp / "train.csv", self.tmp / "model", self.tmp / "out.csv"
        py = sys.executable

        for args in ([], ["--help"], [str(train_csv), str(model_dir), "--allow-small"]):  # train_csv doesn't exist
            refused = subprocess.run([py, "scripts/train_baseline.py", *args],
                                     cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual((refused.returncode, refused.stderr), (1, f"REFUSED: {ep.TRAINING_BLOCKED}\n"))
            self.assertFalse(model_dir.exists())
        frame = training_frame()
        pipeline = build_pipeline().fit(frame["text"].tolist(), frame["sentiment"].tolist())
        TfidfBaseline(pipeline).save(model_dir, training_rows=len(frame))  # synthetic fixture model

        cmd = [py, "scripts/classify_csv.py", str(self.input), str(out_csv), "--model-type", "tfidf",
               "--model-dir", str(model_dir)]
        # A model saved like this has no training provenance, so a production run is refused and writes nothing
        refused = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(refused.returncode, 1)
        self.assertIn("not_production (provenance_missing)", refused.stderr)
        self.assertFalse(out_csv.exists())

        run = subprocess.run(cmd + ["--research"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(run.returncode, 0, run.stderr)
        summary = json.loads(run.stdout)
        self.assertEqual((summary["rows"], summary["classified"], summary["invalid"]), (18, 16, 2))
        self.assertIs(summary["model"]["production"], False)
        self.assertEqual(summary["model"]["model_name"], "tfidf_logreg")
        self.assertEqual(len(summary["model"]["weights_sha256"]), 64)
        self.assertEqual(len(pd.read_csv(out_csv, dtype=str, encoding="utf-8-sig")), 18)
        self.assertIn('"event": "run_finished"', run.stderr)


class KeywordClassifier:
    """Synthetic stand-in: label from a keyword, fails on texts containing BOOM, records every call."""

    def __init__(self, confidence=0.9):
        self.calls, self.confidence = [], confidence

    def predict(self, texts):
        self.calls.append(list(texts))
        if any("BOOM" in t for t in texts):
            raise ValueError(f"cannot read {texts}")  # message quotes the text; it must not reach the output
        label = lambda t: next((lb for lb in ("positive", "negative", "mixed") if lb in t), "neutral")
        return [Prediction(label=label(t), confidence=self.confidence, probabilities={}) for t in texts]


# Synthetic fixture covering every row outcome. Text 5 has a quote, a comma and an embedded line break.
OUTCOMES_CSV = (
    "comment_id,text,language,source\n"
    'p1,"positive one",en,a\n'
    'm1,"mixed good, but bad",es,b\n'
    'm2,"mixed no separator",ru,c\n'
    'x1,"BOOM positive",en,d\n'
    'n1,"neutral ""quoted"", with comma\nsecond line",hi,e\n'
    'u1,"positive in French",fr,f\n'
    'e1,"   ",en,g\n'
    'd1,"negative one",en,h\n'
    'd1,"negative two",en,i\n'
)


class RowOutcomeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.input = self.tmp / "in.csv"
        self.input.write_text(OUTCOMES_CSV, encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def run_pipeline(self, classifier, extractor=None):
        out_path = self.tmp / "out.csv"
        summary = process_csv(self.input, out_path, classifier, extractor)
        out = pd.read_csv(out_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        return summary, out.set_index("comment_id", drop=False)

    def test_every_row_has_one_outcome_and_counts_reconcile(self):
        classifier = KeywordClassifier()
        summary, out = self.run_pipeline(classifier, SplitExtractor())
        source = pd.read_csv(self.input, dtype=str, keep_default_na=False, encoding="utf-8")

        # same records, same order, original values untouched, no row added or lost
        self.assertEqual(out["comment_id"].tolist(), source["comment_id"].tolist())
        pd.testing.assert_frame_equal(out[source.columns].reset_index(drop=True), source)
        self.assertEqual(summary["rows"], len(source))
        self.assertEqual(summary["classified"] + summary["invalid"], summary["rows"])
        self.assertEqual(sum(summary["breakdown_status"].values()), summary["classified"])
        self.assertEqual(sum(summary["processing_error"].values()), summary["invalid"])

        expected = {  # comment_id: (overall_sentiment, breakdown_status, processing_error)
            "p1": ("positive", "not_applicable", ""),
            "m1": ("mixed", "ok", ""),
            "m2": ("mixed", "flagged", ""),
            "x1": ("", "", "prediction failed (ValueError)"),
            "n1": ("neutral", "not_applicable", ""),
            "u1": ("", "", "unsupported language"),
            "e1": ("", "", "empty text"),
        }
        for cid, want in expected.items():
            row = out.loc[cid]
            self.assertEqual((row["overall_sentiment"], row["breakdown_status"], row["processing_error"]), want, cid)
        dups = out[out["comment_id"] == "d1"]
        self.assertEqual(dups["processing_error"].tolist(), ["duplicate comment_id"] * 2)
        self.assertEqual(summary["processing_error"], {"prediction failed (ValueError)": 1, "unsupported language": 1,
                                                       "empty text": 1, "duplicate comment_id": 2})
        self.assertNotIn("BOOM", out.loc["x1", "processing_error"])  # exception message not exported

    def test_prediction_failure_does_not_stop_other_rows_or_classify_twice(self):
        classifier = KeywordClassifier()
        self.run_pipeline(classifier)
        batch, *single = classifier.calls
        # one batch with the 5 valid rows (p1 m1 m2 x1 n1), then, after it failed, one call per row, each once
        self.assertEqual(len(batch), 5)
        self.assertEqual([c for [c] in single], batch)

    def test_model_that_always_fails_marks_rows_not_neutral(self):
        class Dead:
            def predict(self, texts):
                raise RuntimeError("weights missing")
        summary, out = self.run_pipeline(Dead())
        self.assertEqual(summary["classified"], 0)
        self.assertTrue((out["overall_sentiment"] == "").all())
        self.assertEqual(summary["processing_error"]["prediction failed (RuntimeError)"], 5)

    def test_breakdown_failure_keeps_overall_sentiment(self):
        class Crashing:
            def extract(self, text):
                raise KeyError("bad")

        class Inventing:
            def extract(self, text):
                return [{"text": "lovely", "sentiment": "positive"}, {"text": "awful", "sentiment": "negative"}]

        for extractor, note in ((Crashing(), "extractor failed (KeyError)"), (Inventing(), "not exact text")):
            summary, out = self.run_pipeline(KeywordClassifier(), extractor)
            (self.tmp / "out.csv").unlink()
            m1 = out.loc["m1"]
            self.assertEqual((m1["overall_sentiment"], m1["breakdown_status"], m1["sentiment_breakdown"]),
                             ("mixed", "flagged", ""))
            self.assertIn(note, m1["breakdown_note"])
            self.assertEqual(m1["processing_error"], "")

    def test_low_confidence_is_reported_not_relabelled(self):
        # no uncertainty threshold exists: the label stands and the confidence is exported as given
        _, out = self.run_pipeline(KeywordClassifier(confidence=0.26))
        self.assertEqual((out.loc["p1", "overall_sentiment"], out.loc["p1", "confidence"]), ("positive", "0.2600"))

    def test_non_unique_index_refused(self):
        df = ingest_csv(self.input)
        with self.assertRaisesRegex(ValueError, "unique"):
            classify_frame(pd.concat([df, df]), KeywordClassifier())

    def test_command_line_reports_broken_model_contract(self):
        from scripts import classify_csv
        from unittest import mock

        class Short:
            def predict(self, texts):
                return []
        with mock.patch.object(classify_csv, "load_model", return_value=(Short(), FAKE_INFO)):
            code = classify_csv.main([str(self.input), str(self.tmp / "o.csv"), "--model-type", "tfidf",
                                      "--model-dir", "x"])
        self.assertEqual(code, 1)

    def test_command_line_exit_3_when_nothing_classified(self):
        import contextlib
        import io
        from scripts import classify_csv
        from unittest import mock

        class Dead:
            def predict(self, texts):
                raise RuntimeError("weights missing")
        all_invalid = self.tmp / "invalid.csv"
        all_invalid.write_text('comment_id,text,language\nf1,"bien",fr\ne1,"",en\n', encoding="utf-8")
        cases = [  # (input, model, expected exit code, expected classified count)
            (self.input, Dead(), 3, 0),            # every prediction failed
            (all_invalid, KeywordClassifier(), 3, 0),  # every row invalid
            (self.input, KeywordClassifier(), 0, 4),   # partial failure is still a normal run
        ]
        for i, (src, model, want_code, want_classified) in enumerate(cases):
            out_path, stdout = self.tmp / f"o{i}.csv", io.StringIO()
            with mock.patch.object(classify_csv, "load_model", return_value=(model, FAKE_INFO)), \
                    contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
                code = classify_csv.main([str(src), str(out_path), "--model-type", "tfidf", "--model-dir", "x"])
            self.assertEqual(code, want_code, src.name)
            self.assertTrue(out_path.exists())  # output and summary are kept either way
            printed = json.loads(stdout.getvalue())
            self.assertEqual(printed["classified"], want_classified)
            self.assertEqual(printed["data_use_notice"], DATA_USE_NOTICE)


if __name__ == "__main__":
    unittest.main()
