"""eval_pipeline.py train-validate (blocked), the retired official_split(), and evaluate's checks of existing
train-validate runs, whose membership comes from a frozen split-membership artifact.

SYNTHETIC TEST FIXTURES ONLY ("Synthetic ... comment" records in a system temp folder that is deleted
after each test). Nothing here reads, adds to or counts toward the real dataset or the real frozen set.
"""

import json
import unittest
from pathlib import Path
from unittest import mock

from backend.app.models import loader, tfidf_baseline as tf
from backend.app.services.evaluation import split_dataset
from backend.tests.test_eval_pipeline import Fixture
from backend.tests.test_eval_set import english_pool
from backend.tests.registry_sandbox import sandbox
from scripts import dataset_manifest as dm
from scripts import eval_pipeline as ep
from scripts import eval_set as es
from scripts import split_membership as sm
from scripts.validate_dataset import normalise_for_duplicates


def setUpModule():
    unittest.enterModuleContext(sandbox())


class ControlledFixture(Fixture):
    """English-only synthetic frozen set, its canonical CSV, a dataset manifest that pins both (as the real V1
    manifest does) and the split membership artifact derived from them."""
    freeze_args = ("--language", "en")

    @classmethod
    def setUpClass(cls):
        cls.pool = english_pool().assign(notes="from src.csv")

    def setUp(self):
        super().setUp()
        self.unlinked = self.ds
        pool = es.eligible_pool(self.pool, include_single=False)
        self.canonical = self.save(pool[pool["language"] == "en"], "canonical.csv")
        self.assertEqual(self.quiet(dm.main, "snapshot", self.work, "--sources", self.dir / "src.csv",
                                    "--eval-manifest", self.manifest, "--evidence", self.canonical,
                                    "--out", self.dir / "ds_linked.json")[0], 0)
        self.ds = self.dir / "ds_linked.json"
        self.split = self.dir / "split.json"
        dm.write_json_once(sm.derive(self.ds, self.manifest, self.canonical, "split_syn_01"), self.split)
        # trust exactly this synthetic artifact for the test (the real pin stays in sm.TRUSTED)
        self.enterContext(mock.patch.dict(sm.TRUSTED, {dm.file_sha256(self.split): "split_syn_01"}))
        members = json.loads(self.manifest.read_text(encoding="utf-8"))["members"]
        self.test_ids = {m["comment_id"] for m in members}
        self.test_texts = set(self.pool.loc[self.pool["comment_id"].isin(self.test_ids), "text"])

    def expected_parts(self):
        """Independent recomputation of the official split from the fixture (what the freeze used)."""
        pool = es.eligible_pool(self.pool, include_single=False)
        pool = pool[pool["language"] == "en"].reset_index(drop=True)
        split = split_dataset(pool, seed=42)
        return {p: set(pool.loc[split == p, "comment_id"]) for p in ("train", "validation", "test")}, pool

    def tv(self, candidate="tfidf_logreg", name="tv"):
        """A synthetic train-validate run, built here because the command is blocked: what evaluate verifies."""
        inp, art = ep.check_inputs(self.ds, self.manifest), sm.load(self.split)  # official_split() is retired
        expected, pool = self.expected_parts()

        def part(name):
            rows = pool[pool["comment_id"].isin(expected[name])].sort_values("comment_id").reset_index(drop=True)
            return rows, [dm.text_sha256(n) for n in normalise_for_duplicates(rows["text"])]

        (train, train_hashes), (val, val_hashes) = part("train"), part("validation")
        membership = {"path": str(self.split), "sha256": dm.file_sha256(self.split), "artifact_id": art["artifact_id"],
                      "schema_version": art["schema_version"], "content_sha256": art["integrity"]["content_sha256"]}
        cls, grid = ep.CANDIDATES[candidate], [dict(g) for g in ep.GRIDS[candidate]]
        pipeline = tf.build_pipeline(cls.new_classifier()).set_params(**{f"clf__{k}": v for k, v in grid[0].items()})
        model = cls(pipeline.fit(train["text"].tolist(), train["sentiment"].tolist()))
        record = dict.fromkeys(ep.CONTROLLED_FIELDS) | {
            "format": ep.TRAIN_FORMAT, "mode": ep.CONTROLLED_MODE, "created_utc": ep._now(),
            "dataset": inp["dataset"], "eval_set": inp["eval_set"],
            "model": {"name": cls.name, "candidate": candidate,
                      "vectorizer_fingerprint_sha256": ep.vectorizer_fingerprint(model.pipeline)},
            "split": {"counts": art["counts"], "membership_artifact": membership},
            "training": ep._part_record(train, train_hashes, "train") | {
                "excluded": {"by_comment_id": 0, "by_normalised_text_only": 0}},
            "validation": ep._part_record(val, val_hashes, "validation"),
            "protected_test": dict.fromkeys(ep.ISOLATION_FLAGS, False),
            "search": {"grid": grid, "attempts": [{"validation": {}} for _ in grid], "chosen_index": 0},
            "validation_metrics": {}}

        def write(staging):
            model.save(staging, training_rows=len(train))
            meta = json.loads((staging / ep.METADATA_FILE).read_text(encoding="utf-8"))
            record["model"]["model_sha256"] = meta["sha256"]
            ep._write_json(record, staging / ep.PROVENANCE)

        out = self.dir / "artifacts" / name
        ep._publish(out, write)
        return record, out

    def resigned(self, change, trust=False) -> Path:
        """A copy of the artifact edited by `change` with a recomputed integrity hash. It passes the content check
        but not the trust check, unless trust=True pins its file hash for this test (to reach later checks)."""
        r = json.loads(self.split.read_text(encoding="utf-8"))
        change(r)
        r["integrity"]["content_sha256"] = sm.content_sha256(r)
        p = self.dir / f"split_{len(list(self.dir.glob('split_*.json')))}.json"
        p.write_text(json.dumps(r), encoding="utf-8")
        if trust:
            sm.TRUSTED[dm.file_sha256(p)] = r["artifact_id"]
        return p


class RetiredSplitTests(ControlledFixture):
    def test_official_split_refuses_even_valid_synthetic_inputs_without_reading(self):
        with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("read")), \
                mock.patch.object(sm, "load", side_effect=AssertionError("loaded")):
            self.refused(ep.official_split, self.ds, self.manifest, self.split, match="retired")


class RunTests(ControlledFixture):
    def check_record(self, r, out, candidate):
        prov = json.loads((out / ep.PROVENANCE).read_text(encoding="utf-8"))
        self.assertEqual(prov, json.loads(json.dumps(r)))
        self.assertEqual(ep.controlled_provenance_problems(prov, out, self.test_ids), [])
        self.assertTrue(set(ep.CONTROLLED_FIELDS) <= set(prov))
        self.assertEqual((prov["format"], prov["mode"], prov["model"]["candidate"]),
                         (ep.TRAIN_FORMAT, ep.CONTROLLED_MODE, candidate))
        expected, _ = self.expected_parts()
        self.assertEqual(set(prov["training"]["comment_ids"]), expected["train"])
        self.assertEqual(set(prov["validation"]["comment_ids"]), expected["validation"])
        self.assertEqual(prov["split"]["counts"]["test"], len(self.test_ids))
        self.assertNotIn("comment_ids", prov["protected_test"])  # test part: identifier and count only
        self.assertEqual(prov["protected_test"]["split_id"], f"eval@{dm.file_sha256(self.manifest)[:12]}")
        self.assertEqual({k: prov["protected_test"][k] for k in ep.ISOLATION_FLAGS},
                         dict.fromkeys(ep.ISOLATION_FLAGS, False))
        art = prov["split"]["membership_artifact"]
        self.assertEqual((art["path"], art["sha256"], art["artifact_id"], art["schema_version"]),
                         (str(self.split), dm.file_sha256(self.split), "split_syn_01", sm.SCHEMA_VERSION))
        self.assertEqual(art["content_sha256"], sm.load(self.split)["integrity"]["content_sha256"])
        self.assertEqual((prov["split"]["seed"], prov["split"]["ratios"]),
                         (42, {"train": 0.7, "validation": 0.15, "test": 0.15}))
        self.assertEqual(prov["dataset"]["manifest_sha256"], dm.file_sha256(self.ds))
        self.assertEqual(prov["dataset"]["canonical_sha256"], dm.file_sha256(self.canonical))
        self.assertIn({"role": "working", "path": str(self.work), "sha256": dm.file_sha256(self.work)},
                      prov["dataset"]["pinned_files"])
        self.assertEqual(prov["eval_set"]["eval_csv_sha256"], dm.file_sha256(self.dir / "eval" / "eval_set.csv"))
        # bounded search, chosen by validation macro F1 (earliest wins ties), every attempt recorded
        s = prov["search"]
        self.assertEqual(s["grid"], [dict(g) for g in ep.GRIDS[candidate]])
        self.assertEqual([a["classifier_params"] for a in s["attempts"]], s["grid"])
        f1 = [a["validation"]["overall"]["macro_f1"] for a in s["attempts"]]
        self.assertEqual(s["chosen_index"], f1.index(max(f1)))
        self.assertEqual(prov["model"]["chosen_classifier_params"], s["grid"][s["chosen_index"]])
        self.assertEqual(prov["model"]["classifier"]["C"], s["grid"][s["chosen_index"]]["C"])
        self.assertEqual(prov["validation_metrics"]["overall"]["records"], len(expected["validation"]))
        for a in s["attempts"]:
            self.assertIn("NOT validation performance", a["training_diagnostics"]["note"])
            self.assertEqual(set(a["training_diagnostics"]), {"note", "accuracy", "macro_f1"})
        # hashes
        self.assertEqual(prov["model"]["model_sha256"], dm.file_sha256(out / tf.MODEL_FILE))
        loaded = ep.CANDIDATES[candidate].load(out)
        self.assertEqual(prov["model"]["vectorizer_fingerprint_sha256"], ep.vectorizer_fingerprint(loaded.pipeline))
        # environment and command
        self.assertEqual(set(prov["environment"]["packages"]), set(ep.PACKAGES))
        self.assertTrue(prov["environment"]["python"] and prov["environment"]["os"])
        self.assertTrue(prov["run_id"] and prov["created_utc"] and prov["command"])
        text = (out / ep.PROVENANCE).read_text(encoding="utf-8")
        self.assertNotIn("Synthetic", text)  # IDs and hashes only, never comment text
        # label metrics only: no probability-based metric (log loss, ROC AUC, Brier, calibration) is claimed
        self.assertEqual(set(prov["validation_metrics"]["overall"]),
                         {"records", "accuracy", "macro_precision", "macro_recall", "macro_f1", "weighted_f1",
                          "per_class", "confusion_matrix", "undefined"})
        self.assertNotRegex(text, r"(?i)log_loss|roc_auc|brier|calibrat|predict_proba")
        return prov

    @unittest.skip(ep.TRAINING_BLOCKED)  # tests the blocked writer
    def test_logistic_regression_run(self):
        code = self.run_cli(ep.CONTROLLED_MODE, "--candidate", "tfidf_logreg", "--split", self.split,
                            "--out", self.dir / "artifacts" / "lr")
        self.assertEqual(code, 0)
        out = self.dir / "artifacts" / "lr"
        prov = json.loads((out / ep.PROVENANCE).read_text(encoding="utf-8"))
        prov = self.check_record(prov, out, "tfidf_logreg")
        self.assertEqual(prov["model"]["name"], tf.MODEL_NAME)
        self.assertTrue(prov["model"]["probability_outputs"])
        self.assertEqual(prov["command"][:2], ["eval_pipeline.py", ep.CONTROLLED_MODE])
        # Same record shape as `train`: the production loader's provenance check accepts it.
        meta = json.loads((out / tf.METADATA_FILE).read_text(encoding="utf-8"))
        self.assertEqual(loader.check_provenance(prov, tf.MODEL_NAME, meta), ("", ""))

    def test_linear_svm_run_claims_no_probabilities(self):
        prov, out = self.tv("tfidf_linearsvm")
        self.assertEqual(prov["model"]["name"], tf.SVM_MODEL_NAME)
        model = tf.TfidfLinearSvm.load(out)
        self.assertFalse(hasattr(model.pipeline, "predict_proba") and hasattr(model.pipeline.named_steps["clf"],
                                                                              "predict_proba"))
        with self.assertRaises(ValueError):
            model.predict(["Synthetic text."])
        self.assertIn(model.predict_labels(["Synthetic text."])[0], ("positive", "negative", "neutral", "mixed"))
        with self.assertRaises(ValueError):
            tf.TfidfBaseline.load(out)  # an SVM folder never loads as the Logistic Regression model
        self.assertNotIn(tf.SVM_MODEL_NAME, [n for n, _ in loader.MODEL_TYPES.values()])  # not servable

    @unittest.skip(ep.TRAINING_BLOCKED)  # tests the blocked writer
    def test_search_is_bounded_and_reproducible(self):
        (a, _), (b, _) = self.tv(name="a"), self.tv(name="b")
        self.assertEqual(a["search"], b["search"])
        self.assertEqual(a["model"]["vectorizer_fingerprint_sha256"], b["model"]["vectorizer_fingerprint_sha256"])
        self.assertNotEqual(a["run_id"], b["run_id"])
        self.assertTrue(all(isinstance(g, tuple) and 0 < len(g) <= 5 for g in ep.GRIDS.values()))  # fixed, small
        self.assertEqual(self.run_cli(ep.CONTROLLED_MODE, "--candidate", "tfidf_logreg", "--split", self.split,
                                      "--out", self.dir / "artifacts" / "a"), 1)  # never overwrites

    def test_invalid_provenance_or_tampered_model_is_detected(self):
        _, good = self.tv()
        prov = json.loads((good / ep.PROVENANCE).read_text(encoding="utf-8"))
        self.assertEqual(ep.controlled_provenance_problems(prov, good, self.test_ids), [])
        self.assertIn("LEAKAGE", " ".join(ep.controlled_provenance_problems(
            {**prov, "validation": {**prov["validation"], "comment_ids": prov["validation"]["comment_ids"][:-1]
                                    + [next(iter(self.test_ids))]}}, good, self.test_ids)))
        for flag in ep.ISOLATION_FLAGS:
            flags = {**prov, "protected_test": {**prov["protected_test"], flag: True}}
            self.assertTrue(ep.controlled_provenance_problems(flags, good, self.test_ids), flag)
        no_art = {**prov, "split": {**prov["split"], "membership_artifact": {"sha256": "", "content_sha256": ""}}}
        self.assertTrue(ep.controlled_provenance_problems(no_art, good, self.test_ids))
        self.assertTrue(ep.controlled_provenance_problems({k: v for k, v in prov.items() if k != "split"},
                                                          good, self.test_ids))
        with (good / tf.MODEL_FILE).open("ab") as f:
            f.write(b"x")
        self.assertTrue(ep.controlled_provenance_problems(prov, good, self.test_ids))

    def test_cli_refuses_training_and_keeps_existing_commands(self):
        out = self.dir / "artifacts" / "x"
        for extra in ((ep.CONTROLLED_MODE, "--candidate", "tfidf_logreg", "--split", self.split),
                      (ep.CONTROLLED_MODE, "--split", self.split),  # blocked before its arguments are checked
                      ("train", "--candidate", "tfidf_logreg")):
            self.assertEqual(self.run_cli(*extra, "--out", out), 1)
        with self.assertRaises(SystemExit) as ctx:  # other commands still check their arguments
            self.run_cli("evaluate", "--model", out, "--candidate", "tfidf_logreg", "--out", out)
        self.assertEqual(ctx.exception.code, 2)
        self.assertFalse(out.exists())
        self.assertEqual(self.run_cli("check"), 0)
        # A future, separately authorised protected evaluation accepts these models through the unchanged
        # safeguards (exercised here on the SYNTHETIC frozen set only).
        for c in ep.CANDIDATES:
            prov, model = self.tv(c, name=f"m_{c}")
            if c == "tfidf_logreg":  # the production loader's provenance check accepts the same record shape
                meta = json.loads((model / tf.METADATA_FILE).read_text(encoding="utf-8"))
                self.assertEqual(loader.check_provenance(prov, tf.MODEL_NAME, meta), ("", ""))
            run = ep.evaluate(self.ds, self.manifest, model, self.dir / "artifacts" / f"run_{c}")
            self.assertEqual(run["sample_count"], len(self.test_ids))
            self.assertIn("train-validate run", run["verified_before_scoring"][-1])

    def test_evaluate_refuses_unverifiable_train_validate_runs(self):
        _, model = self.tv()
        out = self.dir / "artifacts" / "never"
        with mock.patch.dict(sm.TRUSTED, clear=True):  # the run's split artifact is no longer trusted
            self.refused(ep.evaluate, self.ds, self.manifest, model, out, match="cannot be verified")
        prov_path = model / ep.PROVENANCE
        prov = json.loads(prov_path.read_text(encoding="utf-8"))
        prov["validation"]["comment_ids"][0] = next(iter(self.test_ids))  # a frozen member in the validation part
        prov_path.write_text(json.dumps(prov), encoding="utf-8")
        self.refused(ep.evaluate, self.ds, self.manifest, model, out, match="LEAKAGE")
        self.assertFalse(out.exists())
