"""Frozen-set evaluation pipeline tests. Synthetic records in a throwaway folder only; no real comments."""

import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd
import sklearn

from backend.tests.test_eval_set import INELIGIBLE_EN, Folder, big_pool, english_pool
from backend.app.models import tfidf_baseline as tf, xlm_roberta as xr
from backend.app.services.annotation import DATA_USE_NOTICE
from backend.tests.registry_sandbox import consumed, sandbox
from scripts import consumed_registry as cr, dataset_manifest as dm
from scripts import eval_pipeline as ep
from scripts import eval_set as es
from scripts.validate_dataset import load_dataset


def setUpModule():
    unittest.enterModuleContext(sandbox())


@contextlib.contextmanager
def no_side_effects():
    """Fail on file, dataset or fitting access. This also keeps a regressed training path away from real data."""
    blocked = mock.Mock(side_effect=AssertionError("side effect before refusal"))
    with (mock.patch("builtins.open", blocked), mock.patch("pandas.read_csv", blocked),
          mock.patch.multiple(Path, open=blocked, read_text=blocked, read_bytes=blocked, exists=blocked,
                              mkdir=blocked),
          mock.patch.multiple(ep, check_inputs=blocked, official_split=blocked, _check_out=blocked),
          mock.patch.object(tf.TfidfBaseline, "train", blocked), mock.patch.object(xr.XlmRoberta, "train", blocked),
          mock.patch.object(xr, "load_base", blocked)):
        yield
    blocked.assert_not_called()


class Fixture(Folder):
    """A frozen canonical set and a dataset manifest made from 960 synthetic records."""
    freeze_args = ()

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
        self.assertEqual(self.quiet(es.main, "freeze", self.work, "--out", self.dir / "eval", *self.freeze_args)[0], 0)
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

    def trained(self, name="model", model_type="tfidf"):
        """A synthetic model with training provenance, built here because the pipeline's training is blocked."""
        inp = ep.check_inputs(self.ds, self.manifest)
        pool = es.eligible_pool(inp["work"], include_single=False)
        pool = pool[pool["language"].isin(inp["eval_set"]["languages"])].reset_index(drop=True)
        data, hashes, excluded = ep.exclude_members(pool, inp["ids"], inp["norm"])
        if model_type == "tfidf":
            model = tf.TfidfBaseline(tf.build_pipeline().fit(data["text"].tolist(), data["sentiment"].tolist()))
            params = model.pipeline.get_params()
            about = {"name": tf.MODEL_NAME, "sklearn_version": sklearn.__version__,
                     "config": {k: params[k] for k in ep.CONFIG_KEYS}}
        else:  # never fitted: these tests cover the checks around a model, not what it learned
            tok, net, revision = xr.load_base()
            model = xr.XlmRoberta(tok, net, {"base_model": xr.BASE_MODEL, "base_model_revision": revision,
                                            "config": dict(xr.CONFIG),
                                            "training": {"rows": len(data), "validation_rows": 0, "best_epoch": 1,
                                                         "history": []}})
            about = {"name": xr.MODEL_NAME, **model.info}
        record = {"format": ep.TRAIN_FORMAT, "created_utc": ep._now(), "model": about,
                  "dataset": inp["dataset"], "eval_set": inp["eval_set"],
                  "training": {"languages": inp["eval_set"]["languages"], "data_use_notice": DATA_USE_NOTICE,
                               "rows": len(data), "excluded": excluded, **ep._dist(data),
                               "comment_ids": sorted(data["comment_id"]), "normalised_text_sha256": sorted(hashes)}}

        def write(staging):
            model.save(staging, training_rows=len(data))
            meta = json.loads((staging / ep.METADATA_FILE).read_text(encoding="utf-8"))
            record["model"]["model_sha256"] = meta["sha256"]
            ep._write_json(record, staging / ep.PROVENANCE)

        out = self.dir / "artifacts" / name
        ep._publish(out, write)
        return out


class PipelineTests(Fixture):
    def test_evaluate_records_provenance_and_check_still_works(self):
        self.assertEqual(self.run_cli("check"), 0)
        model = self.trained()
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
        self.assertEqual(prov["training"]["data_use_notice"], DATA_USE_NOTICE)
        self.assertEqual(r["data_use_notice"], DATA_USE_NOTICE)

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
        # If the exclusion ever let a member through, the independent re-check finds it.
        self.assertTrue(es.verify(self.manifest, train=pool))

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
        model = self.trained()
        self.refused(ep.evaluate, self.ds, self.manifest, model, self.dir / "elsewhere",
                     match="must be a new folder under")
        self.refused(ep.evaluate, self.ds, self.manifest, model, self.dir / "artifacts",
                     match="must be a new folder under")
        with mock.patch.object(ep, "_write_json", side_effect=OSError("simulated disk full")):
            self.refused(ep.evaluate, self.ds, self.manifest, model, self.dir / "artifacts" / "m",
                         match="nothing written")
        self.assertFalse((self.dir / "artifacts" / "m").exists())
        self.assertEqual(len(list((self.dir / "artifacts").glob(".m.incomplete-*"))), 1)  # kept for inspection


class HistoricalInputTests(Fixture):
    def test_format_1_inputs_are_refused(self):
        for path, old, match in ((self.manifest, "centi-eval-set/1", "never evaluated again"),
                                 (self.ds, dm.HISTORICAL_FORMAT, "is not a dataset manifest")):
            good = path.read_text(encoding="utf-8")
            path.write_text(json.dumps(json.loads(good) | {"format": old}), encoding="utf-8")
            self.refused(ep.check_inputs, self.ds, self.manifest, match=match)
            path.write_text(good, encoding="utf-8")

    def test_rejecting_a_member_invalidates_the_frozen_set(self):
        member = json.loads(self.manifest.read_text(encoding="utf-8"))["members"][0]["comment_id"]
        withdrawn = self.pool.copy()
        withdrawn.loc[withdrawn["comment_id"] == member, "review_status"] = "rejected"
        self.assertIn("no longer eligible", "\n".join(es.verify(self.manifest, withdrawn)))


class EnglishFirstPipelineTests(Fixture):
    """English-only frozen set: training stays English, runs record what reproduces them, and compare."""
    freeze_args = ("--language", "en")

    @classmethod
    def setUpClass(cls):
        cls.pool = english_pool().assign(notes="from src.csv")

    def evaluated(self, model, name):
        return ep.evaluate(self.ds, self.manifest, model, self.dir / "artifacts" / name), self.dir / "artifacts" / name

    def test_training_and_runs_stay_english_and_record_reproducibility(self):
        model = self.trained()
        prov = json.loads((model / ep.PROVENANCE).read_text(encoding="utf-8"))
        language = self.pool.set_index("comment_id")["language"]
        self.assertEqual(set(language[prov["training"]["comment_ids"]]), {"en"})  # no hi/es/ru record trained on
        self.assertEqual(prov["training"]["languages"], ["en"])
        self.assertFalse(set(prov["training"]["comment_ids"]) & set(INELIGIBLE_EN))
        members = json.loads(self.manifest.read_text(encoding="utf-8"))["members"]
        self.assertEqual(prov["training"]["rows"] + len(members), 800)

        r, run = self.evaluated(model, "run1")
        self.assertEqual((r["languages"], r["seed"], r["primary_metric"]), (["en"], 42, "macro_f1"))
        self.assertEqual(r["eval_set"]["split_id"], f"eval@{dm.file_sha256(self.manifest)[:12]}")
        self.assertEqual(r["evaluation_date"], r["created_utc"][:10])
        self.assertTrue(r["dataset"]["manifest_sha256"] and r["model"]["config"])
        self.assertEqual((r["warnings"], r["metrics_reliable"]), ([], True))
        for key in ("accuracy", "macro_precision", "macro_recall", "macro_f1"):
            self.assertIn(key, r["metrics"]["overall"])
        self.assertEqual(sum(r["label_distribution"].values()), r["sample_count"])
        self.assertEqual(r, json.loads((run / "evaluation.json").read_text(encoding="utf-8")))

    def test_compare_lists_runs_on_the_same_set_without_selecting(self):
        model = self.trained()
        (r1, run1), (r2, run2) = self.evaluated(model, "run1"), self.evaluated(model, "run2")
        c = ep.compare(self.ds, self.manifest, [run2, run1])
        self.assertEqual([x["run_id"] for x in c["runs"]], [r2["run_id"], r1["run_id"]])  # order given, not ranked
        self.assertEqual(c["primary_metric"], "macro_f1")
        self.assertIn("no model is selected", c["note"])
        self.assertNotIn("winner", json.dumps(c).lower())
        self.assertTrue(c["all_metrics_reliable"])
        self.assertEqual(c["runs"][0]["macro_f1"], r2["metrics"]["overall"]["macro_f1"])
        self.assertEqual(self.run_cli("compare", "--runs", run1, run2), 0)
        self.refused(ep.compare, self.ds, self.manifest, [run1], match="at least two")
        self.refused(ep.compare, self.ds, self.manifest, [run1, run1], match="more than once")
        # A run on another frozen set (or another dataset manifest) is never put beside these.
        r = json.loads((run2 / "evaluation.json").read_text(encoding="utf-8"))
        r["eval_set"]["manifest_sha256"] = "0" * 64
        (run2 / "evaluation.json").write_text(json.dumps(r), encoding="utf-8")
        self.refused(ep.compare, self.ds, self.manifest, [run1, run2], match="different frozen set")
        r["eval_set"]["manifest_sha256"], r["dataset"]["manifest_sha256"] = r1["eval_set"]["manifest_sha256"], "0" * 64
        (run2 / "evaluation.json").write_text(json.dumps(r), encoding="utf-8")
        self.refused(ep.compare, self.ds, self.manifest, [run1, run2], match="different dataset manifest")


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
        patch = mock.patch.object(xr, "load_base", tiny_xlmr_base)
        patch.start()
        self.addCleanup(patch.stop)

    def test_xlmr_evaluates_with_the_same_safeguards(self):
        model = self.trained("xlmr", "xlmr")
        prov = json.loads((model / ep.PROVENANCE).read_text(encoding="utf-8"))
        members = {m["comment_id"] for m in json.loads(self.manifest.read_text(encoding="utf-8"))["members"]}
        self.assertEqual(prov["model"]["name"], xr.MODEL_NAME)
        self.assertFalse(set(prov["training"]["comment_ids"]) & members)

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


class RecheckTests(Fixture):
    """The guard runs again at each downstream stage, not only when the set was frozen."""

    def setUp(self):
        super().setUp()
        self.model = self.trained()
        self.out = self.dir / "artifacts" / "run"
        self.member = json.loads(self.manifest.read_text(encoding="utf-8"))["members"][0]["comment_id"]

    def guard_refuses(self, code, fn, *args):
        with self.assertRaises(cr.ConsumedGuardError) as caught:
            fn(*args)
        self.assertEqual(caught.exception.code, code)

    def test_a_later_registry_change_refuses_check_evaluate_and_compare(self):
        with consumed(ids=[self.member]):
            self.guard_refuses("consumed_match", ep.check_inputs, self.ds, self.manifest)
            self.guard_refuses("consumed_match", ep.evaluate, self.ds, self.manifest, self.model, self.out)
            self.guard_refuses("consumed_match", ep.compare, self.ds, self.manifest, [self.out, self.out])
            self.assertEqual(self.run_cli("check"), 1)
        self.assertFalse(self.out.exists())

    def test_evaluate_rechecks_even_if_check_inputs_passed(self):
        stale = ep.check_inputs(self.ds, self.manifest)
        with consumed(ids=[self.member]), mock.patch.object(ep, "check_inputs", return_value=stale), \
                mock.patch.object(tf.TfidfBaseline, "predict", side_effect=AssertionError("predicted")), \
                mock.patch.object(tf.TfidfBaseline, "predict_labels", side_effect=AssertionError("predicted")):
            self.guard_refuses("consumed_match", ep.evaluate, self.ds, self.manifest, self.model, self.out)

    def test_a_change_during_prediction_is_refused(self):
        before = ep.check_inputs(self.ds, self.manifest)
        after = {**before, "consumed_registry": {"version": 2, "sha256": ["0" * 64]}}
        with mock.patch.object(ep, "check_inputs", side_effect=[before, after]):
            self.guard_refuses("dataset_changed", ep.evaluate, self.ds, self.manifest, self.model, self.out)
        self.assertFalse(self.out.exists())

    def test_compare_refuses_runs_from_another_registry(self):
        ep.evaluate(self.ds, self.manifest, self.model, self.out)
        with consumed(ids=["syn-unrelated-old-record"]):
            self.refused(ep.compare, self.ds, self.manifest, [self.out, self.out], match="current consumed registry")

    def test_recorded_training_is_recomputed(self):
        path = self.model / ep.PROVENANCE
        good = path.read_text(encoding="utf-8")
        for change, match in ((lambda p: p["training"].update(rows=0, comment_ids=[], normalised_text_sha256=[]), "count or IDs"),
                              (lambda p: p["training"]["comment_ids"].__setitem__(0, "syn-absent"), "count or IDs"),
                              (lambda p: p["training"]["normalised_text_sha256"].__setitem__(0, "0" * 64), "text hashes"),
                              (lambda p: p.update(validation=p["training"]), "has a validation part"),
                              (lambda p: p["dataset"].update(manifest_sha256="0" * 64), "different dataset manifest")):
            with self.subTest(match=match):
                p = json.loads(good)
                change(p)
                path.write_text(json.dumps(p), encoding="utf-8")
                self.refused(ep.evaluate, self.ds, self.manifest, self.model, self.out, match=match)


class TrainingBlockedTests(unittest.TestCase):
    def test_python_callers_are_refused_before_any_side_effect(self):
        for fn, count in ((ep.train, 3), (ep.train, 4), (ep.train_validate, 5), (ep.train_validate, 6)):
            with self.subTest(fn=fn.__name__, count=count), no_side_effects():
                with self.assertRaises(ep.Refused) as caught:
                    fn(*[object() for _ in range(count)])
                self.assertEqual(str(caught.exception), ep.TRAINING_BLOCKED)

    def test_main_refuses_both_training_commands(self):
        for argv in (["train"], ["train", "--help"], [ep.CONTROLLED_MODE],
                     ["train", "--dataset", "d", "--eval-set", "e", "--out", "o", "--model-type", "xlmr"],
                     ["--dataset", "d", "--eval-set", "e", "--out", "o", "train"]):  # options first
            err = io.StringIO()
            with self.subTest(argv=argv), no_side_effects(), contextlib.redirect_stderr(err):
                self.assertEqual(ep.main(argv), 1)
            self.assertEqual(err.getvalue(), f"REFUSED: {ep.TRAINING_BLOCKED}\n")

    def test_command_line_refuses(self):
        # The paths don't exist and the output is outside artifacts/, so a regressed command would not train either.
        with tempfile.TemporaryDirectory() as d:
            none = str(Path(d) / "none")
            for mode in ("train", ep.CONTROLLED_MODE):
                for extra in ([], ["--dataset", none, "--eval-set", none, "--out", none]):
                    r = subprocess.run([sys.executable, "scripts/eval_pipeline.py", mode, *extra],
                                       cwd=ep.ROOT, capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual((r.returncode, r.stdout, r.stderr),
                                     (1, "", f"REFUSED: {ep.TRAINING_BLOCKED}\n"))
            self.assertEqual(list(Path(d).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
