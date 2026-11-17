"""Frozen-set evaluation pipeline tests. Synthetic records in a throwaway folder only; no real comments."""

import json
import shutil
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from backend.tests.test_eval_set import Folder, big_pool
from backend.app.models import xlm_roberta as xr
from scripts import dataset_manifest as dm
from scripts import eval_pipeline as ep
from scripts import eval_set as es
from scripts.validate_dataset import load_dataset


class Fixture(Folder):
    """A frozen canonical set and a dataset manifest made from 960 synthetic records."""
    @classmethod
    def setUpClass(cls):
        cls.pool = big_pool().assign(notes="from src.csv")

    def setUp(self):
        super().setUp()
        patch = mock.patch.object(ep, "OUTPUT_ROOT", self.dir / "artifacts")
        patch.start()
        self.addCleanup(patch.stop)
        self.work = self.save(self.pool)
        src = self.save(self.pool[["comment_id", "text", "language"]].assign(sentiment="positive"), "src.csv")
        self.assertEqual(self.quiet(es.main, "freeze", self.work, "--out", self.dir / "eval")[0], 0)
        self.manifest = self.dir / "eval" / "manifest.json"
        self.assertEqual(self.quiet(dm.main, "snapshot", self.work, "--sources", src,
                                    "--out", self.dir / "ds.json")[0], 0)
        self.ds = self.dir / "ds.json"

    def run_cli(self, mode, *extra, eval_set=None):
        code, _ = self.quiet(ep.main, mode, "--dataset", self.ds, "--eval-set", eval_set or self.manifest, *extra)
        return code

    def refused(self, fn, *args, match):
        with self.assertRaises(ep.Refused) as ctx:
            fn(*args)
        self.assertIn(match, str(ctx.exception))

    def trained(self, name="model"):
        out = self.dir / "artifacts" / name
        ep.train(self.ds, self.manifest, out)
        return out


class PipelineTests(Fixture):
    def test_train_and_evaluate_record_provenance(self):
        self.assertEqual(self.run_cli("check"), 0)
        model = self.dir / "artifacts" / "model"
        self.assertEqual(self.run_cli("train", "--out", model), 0)
        prov = json.loads((model / ep.PROVENANCE).read_text(encoding="utf-8"))
        members = {m["comment_id"] for m in json.loads(self.manifest.read_text(encoding="utf-8"))["members"]}
        self.assertFalse(set(prov["training"]["comment_ids"]) & members)
        self.assertEqual(prov["training"]["rows"] + len(members), len(self.pool))
        self.assertEqual(prov["training"]["excluded"], {"by_comment_id": len(members), "by_normalised_text_only": 0})

        run = self.dir / "artifacts" / "run1"
        self.assertEqual(self.run_cli("evaluate", "--model", model, "--out", run), 0)
        r = json.loads((run / "evaluation.json").read_text(encoding="utf-8"))
        self.assertEqual(r["format"], ep.RUN_FORMAT)
        self.assertEqual(r["sample_count"], len(members))
        self.assertEqual(sum(r["label_distribution"].values()), len(members))
        self.assertEqual(r["eval_set"]["manifest_sha256"], dm.file_sha256(self.manifest))
        self.assertEqual(r["dataset"]["manifest_sha256"], dm.file_sha256(self.ds))
        self.assertEqual(r["model"]["model_sha256"], prov["model"]["model_sha256"])
        self.assertEqual(r["model"]["config"]["tfidf__analyzer"], "char_wb")
        self.assertTrue(r["run_id"] and r["created_utc"])
        self.assertIn("macro_f1", r["metrics"]["overall"])
        preds = load_dataset(run / "predictions.csv")
        self.assertEqual(list(preds.columns), ["comment_id", "predicted"])
        self.assertEqual(set(preds["comment_id"]), members)
        for f in (run / "evaluation.json", model / ep.PROVENANCE):
            self.assertNotIn("Synthetic", f.read_text(encoding="utf-8"))  # IDs and hashes only, never text

        # Same inputs, new run: new run ID, identical metrics. Existing outputs are never overwritten.
        r2 = ep.evaluate(self.ds, self.manifest, model, self.dir / "artifacts" / "run2")
        self.assertNotEqual(r2["run_id"], r["run_id"])
        self.assertEqual(r2["metrics"], r["metrics"])
        before = (run / "evaluation.json").read_bytes()
        self.assertEqual(self.run_cli("evaluate", "--model", model, "--out", run), 1)
        self.assertEqual(self.run_cli("train", "--out", model), 1)
        self.assertEqual((run / "evaluation.json").read_bytes(), before)

    def test_missing_or_corrupted_evaluation_set(self):
        self.refused(ep.check_inputs, self.ds, self.dir / "none" / "manifest.json", match="no frozen evaluation set")
        self.assertEqual(self.run_cli("check", eval_set=self.dir / "none" / "manifest.json"), 1)
        broken = self.dir / "eval" / "broken.json"
        broken.write_text("{not json", encoding="utf-8")
        self.refused(ep.check_inputs, self.ds, broken, match="corrupted")
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        del m["members"]
        broken = self.dir / "eval" / "no_members.json"
        broken.write_text(json.dumps(m), encoding="utf-8")
        self.refused(ep.check_inputs, self.ds, broken, match="incomplete or corrupted")
        m = json.loads(self.manifest.read_text(encoding="utf-8")) | {"canonical": False}
        broken = self.dir / "eval" / "single.json"
        broken.write_text(json.dumps(m), encoding="utf-8")
        self.refused(ep.check_inputs, self.ds, broken, match="NON-CANONICAL")

    def test_modified_evaluation_csv_is_refused_and_never_repaired(self):
        model = self.trained()
        csv = self.dir / "eval" / "eval_set.csv"
        df = load_dataset(csv)
        df.loc[0, "sentiment"] = "mixed" if df.loc[0, "sentiment"] != "mixed" else "positive"
        df.to_csv(csv, index=False, encoding="utf-8")
        edited = csv.read_bytes()
        self.refused(ep.check_inputs, self.ds, self.manifest, match="failed verification")
        self.assertEqual(self.run_cli("evaluate", "--model", model, "--out", self.dir / "artifacts" / "run"), 1)
        self.assertFalse((self.dir / "artifacts" / "run").exists())
        self.assertEqual(csv.read_bytes(), edited)  # left as found, not regenerated

    def test_changed_dataset_or_insufficient_provenance_is_refused(self):
        changed = self.pool.copy()
        changed.loc[0, "review_status"] = "pending"
        changed.to_csv(self.work, index=False, encoding="utf-8")
        self.refused(ep.check_inputs, self.ds, self.manifest, match="changed since its manifest")
        ds = json.loads(self.ds.read_text(encoding="utf-8")) | {"provenance_problems": {"no source reference": 3}}
        bad = self.dir / "ds_bad.json"
        bad.write_text(json.dumps(ds), encoding="utf-8")
        self.pool.to_csv(self.work, index=False, encoding="utf-8")
        self.refused(ep.check_inputs, bad, self.manifest, match="provenance is insufficient")

    def test_training_excludes_members_by_id_and_normalised_text(self):
        m = json.loads(self.manifest.read_text(encoding="utf-8"))["members"]
        ids, norm = {m[0]["comment_id"]}, {m[1]["normalised_text_sha256"]}
        text = self.pool.set_index("comment_id").loc[m[1]["comment_id"], "text"]
        pool = pd.DataFrame({"comment_id": [m[0]["comment_id"], "new-1", "new-2"],
                             "text": ["Unrelated synthetic one.", "  " + text.upper() + " ", "Unrelated synthetic two."],
                             "language": "en", "sentiment": "positive"})
        data, hashes, excluded = ep.exclude_members(pool, ids, norm)
        self.assertEqual(data["comment_id"].tolist(), ["new-2"])
        self.assertEqual(excluded, {"by_comment_id": 1, "by_normalised_text_only": 1})
        self.assertEqual(len(hashes), 1)
        # If the exclusion ever let a member through, the independent re-check refuses to train.
        with mock.patch.object(ep, "exclude_members", return_value=(pool, [], {})):
            self.refused(ep.train, self.ds, self.manifest, self.dir / "artifacts" / "leaky", match="overlaps")
        self.assertFalse((self.dir / "artifacts" / "leaky").exists())

    def test_evaluation_refuses_leaky_or_unverifiable_models(self):
        model = self.trained()
        prov_path = model / ep.PROVENANCE
        good = prov_path.read_text(encoding="utf-8")
        member = json.loads(self.manifest.read_text(encoding="utf-8"))["members"][0]
        out = self.dir / "artifacts" / "run"

        def with_prov(change, match):
            p = json.loads(good)
            change(p)
            prov_path.write_text(json.dumps(p), encoding="utf-8")
            self.refused(ep.evaluate, self.ds, self.manifest, model, out, match=match)

        with_prov(lambda p: p["training"]["comment_ids"].append(member["comment_id"]), "LEAKAGE")
        with_prov(lambda p: p["training"]["normalised_text_sha256"].append(member["normalised_text_sha256"]), "LEAKAGE")
        with_prov(lambda p: p["eval_set"].update(manifest_sha256="0" * 64), "different frozen evaluation set")
        with_prov(lambda p: p["model"].update(model_sha256="0" * 64), "not the one its training provenance")
        with_prov(lambda p: p.pop("training"), "incomplete or corrupted")
        prov_path.write_text(good, encoding="utf-8")
        # A model saved without provenance (e.g. by train_baseline.py) cannot be checked for leakage.
        bare = self.dir / "artifacts" / "bare"
        bare.mkdir(parents=True)
        shutil.copy(model / "model.joblib", bare)
        shutil.copy(model / "metadata.json", bare)
        self.refused(ep.evaluate, self.ds, self.manifest, bare, out, match="no training_provenance.json")
        self.assertFalse(out.exists())

    def test_missing_or_corrupted_model_artifact(self):
        model = self.trained()
        out = self.dir / "artifacts" / "run"
        (model / "model.joblib").rename(model / "moved.joblib")
        self.refused(ep.evaluate, self.ds, self.manifest, model, out, match="model artifact missing or invalid")
        (model / "moved.joblib").rename(model / "model.joblib")
        with (model / "model.joblib").open("ab") as f:
            f.write(b"x")
        self.refused(ep.evaluate, self.ds, self.manifest, model, out, match="model artifact missing or invalid")
        self.assertFalse(out.exists())

    def test_outputs_only_in_new_folders_under_the_output_root(self):
        self.refused(ep.train, self.ds, self.manifest, self.dir / "elsewhere", match="must be a new folder under")
        self.refused(ep.train, self.ds, self.manifest, self.dir / "artifacts", match="must be a new folder under")
        with mock.patch.object(ep, "_write_json", side_effect=OSError("simulated disk full")):
            self.refused(ep.train, self.ds, self.manifest, self.dir / "artifacts" / "m", match="nothing written")
        self.assertFalse((self.dir / "artifacts" / "m").exists())
        self.assertEqual(len(list((self.dir / "artifacts").glob(".m.incomplete-*"))), 1)  # kept for inspection


def tiny_xlmr_base():
    """A tiny, randomly initialised XLM-R with the real (locally cached) tokenizer: fast, offline, no base weights."""
    from huggingface_hub import snapshot_download
    from transformers import AutoTokenizer, XLMRobertaConfig, XLMRobertaForSequenceClassification

    from scripts.validate_dataset import SENTIMENT_LABELS
    try:
        local = snapshot_download(xr.BASE_MODEL, local_files_only=True,
                                  allow_patterns=["sentencepiece.bpe.model", "tokenizer.json", "tokenizer_config.json"])
    except Exception as exc:  # not cached on this machine
        raise unittest.SkipTest(f"XLM-R tokenizer not in the local cache: {exc}")
    tok = AutoTokenizer.from_pretrained(local)
    cfg = XLMRobertaConfig(vocab_size=len(tok), hidden_size=8, num_hidden_layers=1, num_attention_heads=2,
                           intermediate_size=16, max_position_embeddings=xr.CONFIG["max_length"] + 2, num_labels=4,
                           id2label=dict(enumerate(SENTIMENT_LABELS)),
                           label2id={lb: i for i, lb in enumerate(SENTIMENT_LABELS)})
    return tok, XLMRobertaForSequenceClassification(cfg), "tiny-test"


class XlmrPipelineTests(Fixture):
    """XLM-R goes through the same model-independent checks tested above; this covers what differs."""
    def setUp(self):
        super().setUp()
        for patch in (mock.patch.object(xr, "load_base", tiny_xlmr_base), mock.patch.object(xr, "MIN_MEMORY_GB", 0),
                      mock.patch.dict(xr.CONFIG, epochs=2, batch_size=64)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_xlmr_trains_and_evaluates_with_the_same_safeguards(self):
        model = self.dir / "artifacts" / "xlmr"
        self.assertEqual(self.run_cli("train", "--out", model, "--model-type", "xlmr"), 0)
        prov = json.loads((model / ep.PROVENANCE).read_text(encoding="utf-8"))
        members = {m["comment_id"] for m in json.loads(self.manifest.read_text(encoding="utf-8"))["members"]}
        self.assertEqual(prov["model"]["name"], xr.MODEL_NAME)
        self.assertFalse(set(prov["training"]["comment_ids"]) & members)
        self.assertEqual(prov["model"]["training"]["rows"] + prov["model"]["training"]["validation_rows"],
                         prov["training"]["rows"])  # validation slice comes from the training data only
        self.assertEqual(prov["model"]["config"]["epochs"], 2)

        r = ep.evaluate(self.ds, self.manifest, model, self.dir / "artifacts" / "run")
        self.assertEqual(r["sample_count"], len(members))
        self.assertEqual(r["model"]["name"], xr.MODEL_NAME)
        self.assertIn("macro_f1", r["metrics"]["overall"])

        # Leakage, changed or extra files: refused exactly as for TF-IDF.
        good = (model / ep.PROVENANCE).read_text(encoding="utf-8")
        p = json.loads(good)
        p["training"]["comment_ids"].append(next(iter(members)))
        (model / ep.PROVENANCE).write_text(json.dumps(p), encoding="utf-8")
        self.refused(ep.evaluate, self.ds, self.manifest, model, self.dir / "artifacts" / "r2", match="LEAKAGE")
        (model / ep.PROVENANCE).write_text(good, encoding="utf-8")
        for f in ("config.json", xr.WEIGHTS_FILE):
            original = (model / f).read_bytes()
            (model / f).write_bytes(original + b" ")
            self.refused(ep.evaluate, self.ds, self.manifest, model, self.dir / "artifacts" / "r2",
                         match="model artifact missing or invalid")
            (model / f).write_bytes(original)
        (model / "extra.bin").write_bytes(b"x")
        self.refused(ep.evaluate, self.ds, self.manifest, model, self.dir / "artifacts" / "r2",
                     match="model artifact missing or invalid")
        self.assertFalse((self.dir / "artifacts" / "r2").exists())


if __name__ == "__main__":
    unittest.main()
