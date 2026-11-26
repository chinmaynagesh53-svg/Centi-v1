"""Model loader: explicit type, readiness states, production provenance, no random weights, safe logging.

Synthetic data and throwaway folders only. The tiny XLM-R used here has random weights and exists only to test
loading mechanics; the loader under test never accepts such a model without a matching saved checkpoint.
"""

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.app.models import loader, xlm_roberta as xr
from backend.app.models.loader import ModelUnavailable, check_model, load_model
from backend.app.models.tfidf_baseline import TfidfBaseline, build_pipeline
from backend.app.schemas.sentiment import Prediction
from backend.tests.test_eval_pipeline import Fixture, tiny_xlmr_base
from backend.tests.registry_sandbox import sandbox
from scripts import classify_csv, eval_pipeline as ep
from scripts.validate_dataset import SENTIMENT_LABELS
from synthetic_data import training_frame


def setUpModule():
    unittest.enterModuleContext(sandbox())


def write_provenance(model_dir: Path, **changes) -> dict:
    """A training record in eval_pipeline.py's format, naming the checkpoint in model_dir."""
    meta = json.loads((model_dir / "metadata.json").read_text(encoding="utf-8"))
    n = meta["training_rows"]
    model = {"name": meta["model"], "model_sha256": meta["sha256"]}
    if meta["model"] == xr.MODEL_NAME:
        model.update(base_model=meta["base_model"], base_model_revision=meta["base_model_revision"],
                     config=meta["config"], training=meta["training"])
    prov = {"format": ep.TRAIN_FORMAT, "created_utc": "2026-11-20T00:00:00+00:00", "model": model,
            "dataset": {"manifest": "ds.json", "manifest_sha256": "a" * 64, "version": None,
                        "working_file": "w.csv", "working_sha256": "b" * 64},
            "eval_set": {"split_id": "eval@cccccccccccc", "manifest": "m.json", "manifest_sha256": "c" * 64,
                         "eval_csv_sha256": "d" * 64, "created": "2026-11-01", "seed": 1, "languages": ["en"],
                         "records": 10, "canonical": True},
            "training": {"rule": "pool minus frozen members", "languages": ["en"], "rows": n,
                         "excluded": {"by_comment_id": 3, "by_normalised_text_only": 0},
                         "comment_ids": [f"t{i}" for i in range(n)],
                         "normalised_text_sha256": [f"{i:064x}" for i in range(n)]}}
    for path, value in changes.items():  # "training.excluded" -> prov["training"]["excluded"]
        *parents, key = path.split(".")
        target = prov
        for p in parents:
            target = target[p]
        if value is DELETE:
            del target[key]
        else:
            target[key] = value
    (model_dir / ep.PROVENANCE).write_text(json.dumps(prov), encoding="utf-8")
    return prov


DELETE = object()


class TmpDir(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def unavailable(self, status, reason, *args, **kwargs):
        with self.assertRaises(ModelUnavailable) as ctx, self.assertLogs("centi.model") as logs:
            load_model(*args, **kwargs)
        self.assertEqual((ctx.exception.status, ctx.exception.reason), (status, reason), str(ctx.exception))
        event = json.loads(logs.records[-1].getMessage())
        self.assertEqual((event["event"], event["status"], event["reason"]), ("model_unavailable", status, reason))
        return ctx.exception

    def load(self, *args, **kwargs):
        with self.assertLogs("centi.model"):
            return load_model(*args, **kwargs)


class TfidfLoaderTests(TmpDir):
    @classmethod
    def setUpClass(cls):
        cls._src = tempfile.TemporaryDirectory()
        cls.src = Path(cls._src.name) / "tfidf"
        frame = training_frame()
        pipeline = build_pipeline().fit(frame["text"].tolist(), frame["sentiment"].tolist())
        TfidfBaseline(pipeline).save(cls.src, training_rows=len(frame))

    @classmethod
    def tearDownClass(cls):
        cls._src.cleanup()

    def model_dir(self, provenance=True, **changes):
        d = self.tmp / "tfidf"
        shutil.copytree(self.src, d)
        if provenance:
            write_provenance(d, **changes)
        return d

    def test_constants_match_eval_pipeline(self):
        self.assertEqual((loader.PROVENANCE_FILE, loader.TRAIN_FORMAT), (ep.PROVENANCE, ep.TRAIN_FORMAT))

    def test_production_checkpoint_loads_with_identity(self):
        d = self.model_dir()
        with self.assertLogs("centi.model") as logs:
            model, info = load_model(d, "tfidf")
        self.assertIs(info["production"], True)
        meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
        self.assertEqual(info["weights_sha256"], meta["sha256"])
        self.assertEqual(info["provenance"]["eval_set_split_id"], "eval@cccccccccccc")
        self.assertEqual(len(info["provenance"]["sha256"]), 64)
        self.assertIn("not a model-selection", info["selection_note"])
        [pred] = model.predict(["great value"])
        self.assertIsInstance(pred, Prediction)
        self.assertEqual(sorted(pred.probabilities), sorted(SENTIMENT_LABELS))
        event = json.loads(logs.records[-1].getMessage())
        self.assertEqual((event["event"], event["production"]), ("model_loaded", True))

    def test_missing_folder_and_metadata(self):
        self.unavailable("unavailable", "model_dir_missing", self.tmp / "nope", "tfidf")
        d = self.model_dir()
        (d / "metadata.json").unlink()
        self.unavailable("unavailable", "metadata_missing", d, "tfidf")
        (d / "metadata.json").write_text("{not json", encoding="utf-8")
        self.unavailable("invalid", "metadata_unreadable", d, "tfidf")

    def test_changed_model_file_refused(self):
        d = self.model_dir()
        (d / "model.joblib").write_bytes((d / "model.joblib").read_bytes() + b"x")
        self.unavailable("invalid", "checkpoint_invalid", d, "tfidf")

    def test_wrong_type_is_refused_never_substituted(self):
        d = self.model_dir()
        with mock.patch.object(xr.XlmRoberta, "load", side_effect=AssertionError("must not load")), \
                mock.patch.object(TfidfBaseline, "load", side_effect=AssertionError("no fallback")):
            self.unavailable("invalid", "model_type_mismatch", d, "xlmr")
        self.unavailable("invalid", "unknown_model_type", d, "bert")

    def test_research_checkpoint_refused_without_override(self):
        cases = [
            ({"provenance": False}, "provenance_missing"),
            ({"model.model_sha256": "e" * 64}, "provenance_mismatch"),
            ({"model.name": "xlm_roberta"}, "provenance_mismatch"),
            ({"format": "other/1"}, "provenance_invalid"),
            ({"created_utc": DELETE}, "provenance_invalid"),
            ({"dataset.manifest_sha256": DELETE}, "provenance_invalid"),
            ({"eval_set.canonical": False}, "provenance_invalid"),
            ({"eval_set.manifest_sha256": "short"}, "provenance_invalid"),
            ({"training.excluded": {}}, "provenance_invalid"),
            ({"training.rows": 5}, "provenance_invalid"),
            ({"training.comment_ids": DELETE}, "provenance_invalid"),
            ({"eval_set": "not a dict"}, "provenance_invalid"),
        ]
        for changes, reason in cases:
            with self.subTest(reason=reason, changes=list(changes)):
                d = self.model_dir(**changes)
                self.unavailable("not_production", reason, d, "tfidf")
                shutil.rmtree(d)
        d = self.model_dir()
        (d / ep.PROVENANCE).write_text("[]", encoding="utf-8")
        self.unavailable("not_production", "provenance_unreadable", d, "tfidf")

    def test_explicit_research_loading_is_never_production(self):
        for with_provenance in (False, True):
            d = self.model_dir(provenance=with_provenance)
            _, info = self.load(d, "tfidf", research=True)
            self.assertIs(info["production"], False)
            self.assertIn("NOT a production model", info["research_note"])
            with self.assertLogs("centi.model"):
                self.assertEqual(check_model(d, "tfidf", research=True)["status"], "research_only")
            shutil.rmtree(d)
        # research still refuses a broken checkpoint
        d = self.model_dir(provenance=False)
        (d / "model.joblib").write_bytes(b"x")
        self.unavailable("invalid", "checkpoint_invalid", d, "tfidf", research=True)

    def test_check_model_states(self):
        d = self.model_dir()
        with self.assertLogs("centi.model"):
            self.assertEqual(check_model(d, "tfidf")["status"], "ready")
            (d / ep.PROVENANCE).unlink()
            r = check_model(d, "tfidf")
        self.assertEqual((r["status"], r["reason"], r["production"], r["model"]),
                         ("not_production", "provenance_missing", False, None))

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), self.assertLogs("centi.model") as logs:
            code = classify_csv.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue(), [json.loads(r.getMessage()) for r in logs.records]

    def test_readiness_command_exit_codes(self):
        d = self.model_dir()
        code, out, _, _ = self.cli("--check-model", "--model-type", "tfidf", "--model-dir", d)
        self.assertEqual((code, json.loads(out)["status"]), (0, "ready"))
        code, out, _, _ = self.cli("--check-model", "--model-type", "xlmr", "--model-dir", d)
        self.assertEqual((code, json.loads(out)["reason"]), (1, "model_type_mismatch"))
        code, out, _, _ = self.cli("--check-model", "--model-type", "tfidf", "--model-dir", self.tmp / "none")
        self.assertEqual((code, json.loads(out)["status"]), (1, "unavailable"))
        (d / ep.PROVENANCE).unlink()
        code, out, _, _ = self.cli("--check-model", "--model-type", "tfidf", "--model-dir", d)
        self.assertEqual((code, json.loads(out)["status"]), (1, "not_production"))
        code, out, _, _ = self.cli("--check-model", "--model-type", "tfidf", "--model-dir", d, "--research")
        self.assertEqual((code, json.loads(out)["status"], json.loads(out)["production"]), (0, "research_only", False))

    def test_model_type_is_required(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            classify_csv.main(["--check-model", "--model-dir", "x"])

    def test_unavailable_model_writes_no_output_and_logs_no_content(self):
        secret_id, secret_text = "SECRET-ID-123", "my private comment text"
        src, out_csv = self.tmp / "in.csv", self.tmp / "out.csv"
        src.write_text(f"comment_id,text,language\n{secret_id},{secret_text},en\n", encoding="utf-8")
        d = self.model_dir(provenance=False)
        code, _, err, events = self.cli(src, out_csv, "--model-type", "tfidf", "--model-dir", d)
        self.assertEqual(code, 1)
        self.assertIn("not_production (provenance_missing)", err)
        self.assertFalse(out_csv.exists())
        self.assertEqual([e["event"] for e in events], ["model_unavailable"])

        write_provenance(d)
        code, out, _, events = self.cli(src, out_csv, "--model-type", "tfidf", "--model-dir", d)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["model"]["production"], True)
        self.assertEqual([e["event"] for e in events], ["model_loaded", "run_finished"])
        self.assertEqual((events[1]["rows"], events[1]["classified"]), (1, 1))
        logged = json.dumps(events)
        self.assertNotIn(secret_id, logged)
        self.assertNotIn(secret_text, logged)


class RealProvenanceTests(Fixture):
    """The provenance check accepts a synthetic record in the pipeline's training format, and nothing it lacks."""

    def test_eval_pipeline_trained_model_is_production(self):
        model_dir = self.trained()
        with self.assertLogs("centi.model"):
            _, info = load_model(model_dir, "tfidf")
        self.assertIs(info["production"], True)
        prov = json.loads((model_dir / ep.PROVENANCE).read_text(encoding="utf-8"))
        self.assertEqual(info["provenance"]["eval_set_manifest_sha256"], prov["eval_set"]["manifest_sha256"])


class XlmrLoaderTests(TmpDir):
    @classmethod
    def setUpClass(cls):
        tok, model, revision = tiny_xlmr_base()  # skips when the tokenizer is not cached locally
        cls._src = tempfile.TemporaryDirectory()
        cls.src = Path(cls._src.name) / "xlmr"
        info = {"base_model": xr.BASE_MODEL, "base_model_revision": revision,
                "config": {**xr.CONFIG, "max_length": 16}, "training": {"rows": 30}}
        xr.XlmRoberta(tok, model, info).save(cls.src, training_rows=30)

    @classmethod
    def tearDownClass(cls):
        cls._src.cleanup()

    def model_dir(self, provenance=True):
        d = self.tmp / "xlmr"
        shutil.copytree(self.src, d)
        if provenance:
            write_provenance(d)
        return d

    def edit_metadata(self, d, **changes):
        meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
        meta.update(changes)
        (d / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")

    def test_loads_without_base_model_and_uses_saved_max_length(self):
        d = self.model_dir()
        with mock.patch.object(xr, "load_base", side_effect=AssertionError("random-head base model loaded")):
            model, info = self.load(d, "xlmr")
        self.assertEqual((info["production"], info["max_length"]), (True, 16))
        with mock.patch.object(model, "tokenizer", wraps=model.tokenizer) as tok:
            preds = model.predict(["good", "bad " * 100])
        self.assertEqual(tok.call_args.kwargs["max_length"], 16)
        self.assertEqual(len(preds), 2)
        self.assertTrue(all(sorted(p.probabilities) == sorted(SENTIMENT_LABELS) for p in preds))

    def test_loader_source_never_uses_base_model(self):
        import ast
        tree = ast.parse(Path(loader.__file__).read_text(encoding="utf-8"))
        used = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | \
            {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        self.assertNotIn("load_base", used)  # the docstring may name it; the code must never reference it

    def test_hash_and_unexpected_files_refused(self):
        d = self.model_dir()
        (d / "extra.bin").write_bytes(b"x")
        self.unavailable("invalid", "files_mismatch", d, "xlmr")
        (d / "extra.bin").unlink()
        (d / "config.json").write_bytes((d / "config.json").read_bytes() + b" ")
        self.unavailable("invalid", "hash_mismatch", d, "xlmr")

    def test_library_version_mismatch_refused(self):
        for lib in ("torch_version", "transformers_version"):
            with self.subTest(lib=lib):
                d = self.model_dir()
                self.edit_metadata(d, **{lib: "0.0.1"})
                self.unavailable("invalid", "library_version_mismatch", d, "xlmr")
                shutil.rmtree(d)

    def test_missing_max_length_refused(self):
        d = self.model_dir(provenance=False)
        meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
        self.edit_metadata(d, config={k: v for k, v in meta["config"].items() if k != "max_length"})
        self.unavailable("invalid", "config_invalid", d, "xlmr", research=True)

    def test_checkpoint_with_missing_weights_refused(self):
        # transformers would initialise missing weights randomly and only warn
        d = self.model_dir()
        from transformers import AutoModelForSequenceClassification
        real = AutoModelForSequenceClassification.from_pretrained

        def partial(*args, **kwargs):
            model, info = real(*args, **kwargs)
            return model, {**info, "missing_keys": ["classifier.out_proj.weight"]}
        with mock.patch.object(AutoModelForSequenceClassification, "from_pretrained", side_effect=partial):
            self.unavailable("invalid", "weights_incomplete", d, "xlmr")

    def test_provenance_config_must_match_checkpoint(self):
        d = self.model_dir()
        prov = json.loads((d / ep.PROVENANCE).read_text(encoding="utf-8"))
        prov["model"]["config"]["max_length"] = 128
        (d / ep.PROVENANCE).write_text(json.dumps(prov), encoding="utf-8")
        self.unavailable("not_production", "provenance_mismatch", d, "xlmr")


class EncodeTests(unittest.TestCase):
    def test_encode_uses_checkpoint_max_length_not_module_default(self):
        tok = mock.Mock()
        xr.XlmRoberta(tok, mock.Mock(), {"config": {"max_length": 7}})._encode(["x"])
        self.assertEqual(tok.call_args.kwargs["max_length"], 7)
        self.assertNotEqual(xr.CONFIG["max_length"], 7)

    def test_truncates_counts_tokens_against_checkpoint_max_length(self):
        tok = mock.Mock(side_effect=lambda text: {"input_ids": [0] * (len(text.split()) + 2)})  # + <s> and </s>
        model = xr.XlmRoberta(tok, mock.Mock(), {"config": {"max_length": 7}})
        self.assertFalse(model.truncates("one two three four five"))  # exactly 7 tokens: nothing cut
        self.assertTrue(model.truncates("one two three four five six"))


if __name__ == "__main__":
    unittest.main()
