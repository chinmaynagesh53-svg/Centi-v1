"""The pre-registered scoring route (P12). Synthetic records, a temp code tree, a stubbed git and library-version
reader, and a fake model only: no real data, model or evaluation."""

import contextlib
import functools
import io
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pandas as pd

from backend.app.services.annotation import DATA_USE_NOTICE
from backend.tests.registry_sandbox import inactive, sandbox
from backend.tests.test_annotation import data_tempdir
from backend.tests.test_eval_freeze_schema3 import SOURCES, build
from scripts import benchmark_w5 as bw, consumed_registry as cr, eval_pipeline as ep, eval_set as es
from scripts import preregistered_route as pr
from scripts.stage_eval_source import LOG_COLUMNS
from scripts.validate_dataset import SENTIMENT_LABELS


def setUpModule():
    unittest.enterModuleContext(sandbox())


COMMIT = "c" * 40
LIBS = {"torch": "9.9.9", "transformers": "8.8.8", "scikit-learn": "7.7.7", "numpy": "6.6.6", "pandas": "5.5.5"}
WEIGHTS = b"synthetic safetensors bytes"
METADATA = b'{"synthetic": "metadata"}'
SET_ID = "syn_fresh_set_01"


class FakeModel:
    """Scores 0.7 on `answer(true label)`, 0.1 elsewhere; its own .label is always 'positive' (argmax must win)."""

    def __init__(self, truth, answer=lambda t: t, labels=SENTIMENT_LABELS, during=None):
        self.truth, self.answer, self.during, self.calls = truth, answer, during, 0
        self.model = SimpleNamespace(config=SimpleNamespace(id2label=dict(enumerate(labels))))

    def predict(self, texts):
        self.calls += 1
        if self.during:
            self.during()
        return [SimpleNamespace(label="positive", probabilities={
            lb: 0.7 if lb == self.answer(self.truth[t]) else 0.1 for lb in SENTIMENT_LABELS}) for t in texts]


class Route(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = data_tempdir()
        d = Path(cls._tmp.name)
        log, masters, work = build()
        pd.DataFrame(log, columns=LOG_COLUMNS).to_csv(d / "log.csv", index=False)
        paths = []
        for i, m in enumerate(masters, 1):
            m.to_csv(d / f"m{i}.csv", index=False)
            paths.append(d / f"m{i}.csv")
        work.to_csv(d / "work.csv", index=False, encoding="utf-8")
        (d / "p5_placeholder.json").write_text("{}", encoding="utf-8")
        (d / "quota.md").write_text("Synthetic owner decision: 60 per label.\n", encoding="utf-8")
        argv = ["freeze", d / "work.csv", "--out", d / "eval", "--language", "en", "--staging-log", d / "log.csv",
                "--preregistration", d / "p5_placeholder.json", *[x for p in paths for x in ("--master", p)],
                "--quota", "60", "--quota-decision", d / "quota.md"]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            assert es.main([str(a) for a in argv]) == 0
        cls.frozen = d / "eval"

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def setUp(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        self.dir = d = Path(tmp.name)
        shutil.copytree(self.frozen, d / SET_ID)
        self.manifest = d / SET_ID / "manifest.json"
        self.frame = pd.read_csv(d / SET_ID / "eval_set.csv", dtype=str, keep_default_na=False)
        self.truth = dict(zip(self.frame["text"], self.frame["sentiment"]))
        self.code = d / "code"
        for rel in ("backend/app/models/wrapper.py", "backend/app/services/metrics.py", "scripts/route.py"):
            (self.code / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.code / rel).write_text(f"# synthetic {rel}\n", encoding="utf-8")
        # synthetic sys.modules: the pinned project files, a namespace package and an unrelated stdlib module
        self.modules = {"backend.app.models.wrapper": SimpleNamespace(__file__=str(self.code / "backend/app/models/wrapper.py")),
                        "__main__": SimpleNamespace(__file__=str(self.code / "scripts/route.py")),
                        "backend.app.models": SimpleNamespace(__path__=[str(self.code / "backend/app/models")]),
                        "json": json}
        (d / "model").mkdir()
        (d / "model" / pr.WEIGHTS_FILE).write_bytes(WEIGHTS)
        self.weights_sha = cr.sha256(WEIGHTS)
        (d / "model" / pr.METADATA_FILE).write_bytes(METADATA)
        self.write_json(d / "run_record.json", {
            "normaliser": "normalise_for_duplicates",
            "training": {"comment_ids": ["TRAIN-1", "TRAIN-2"], "normalised_text_sha256": ["a" * 64, "b" * 64]},
            "validation": {"comment_ids": ["VAL-1"], "normalised_text_sha256": ["d" * 64]}})
        self.write_w5()
        self.status, self.libs, self.model = "", dict(LIBS), FakeModel(self.truth)
        self.loaded = 0
        self.write_p5()

    # --- fixtures ---

    @staticmethod
    def write_json(path, data):
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def write_w5(self, weights=None, worst_p95=100.0, cpu="Intel(R) Core(TM) i3-1005G1 CPU @ 1.20GHz"):
        h = weights or self.weights_sha
        summary = {k: {"limit": lim, "unit": u, "median": lim / 2, "worst": lim / 2} for k, (lim, u) in bw.LIMITS.items()}
        summary["single_p95_ms"]["worst"] = worst_p95
        self.write_json(self.dir / "w5.json", {"format": bw.FORMAT, "runs": [{"weights_sha256": h}] * bw.RUNS,
                                               "model": {"weights_sha256": h}, "summary": summary,
                                               "machine": {"cpu": cpu}})

    def p5(self, statistic="median"):
        return {"format": pr.FORMAT, "created": "2000-01-01", "set_id": SET_ID,
                "candidate": {"model_dir": str(self.dir / "model"), "safetensors_sha256": self.weights_sha,
                              "metadata_sha256": cr.sha256(METADATA)},
                "run_record": {"path": str(self.dir / "run_record.json"), "normaliser": "normalise_for_duplicates",
                               "sha256": cr.sha256((self.dir / "run_record.json").read_bytes())},
                "code_manifest": {"commit": COMMIT, "files": pr.code_files(self.code)},
                "libraries": dict(LIBS),
                "rules": {"W1_min_accuracy": 0.9, "W2_min_recall": 0.85, "W3_min_mixed_recall": 0.85,
                          "W3_min_mixed_precision": 0.8, "W5_limits": {k: v[0] for k, v in bw.LIMITS.items()},
                          "w5_statistic": statistic},
                "w5_benchmark": {"path": str(self.dir / "w5.json"), "sha256": cr.sha256((self.dir / "w5.json").read_bytes())},
                "calibrator": "none", "threshold": "none", "supplementary_set": "none"}

    def write_p5(self, p5=None, manifest_sha=None):
        """Write P5 and record its hash in the frozen manifest, as a schema 3 freeze does."""
        self.p5_path = self.dir / "p5.json"
        self.write_json(self.p5_path, p5 or self.p5())
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        m["preregistration"] = {"path": str(self.p5_path), "sha256": manifest_sha or cr.sha256(self.p5_path.read_bytes())}
        self.write_json(self.manifest, m)

    def git(self, *args):
        return {"rev-parse": COMMIT, "merge-base": COMMIT}.get(args[0], self.status)

    def load(self, model_dir):
        self.loaded += 1
        return self.model

    def kwargs(self):
        return dict(output_root=self.dir / "artifacts", root=self.code, git=self.git, versions=self.libs.get,
                    load=self.load, modules=self.modules)

    def run_route(self):
        return pr.evaluate_preregistered(self.p5_path, self.manifest, **self.kwargs())

    @property
    def out(self):
        return self.dir / "artifacts" / SET_ID / pr.RUN_DIR

    def refuses(self, match, exc=ep.Refused):
        with self.assertRaises(exc) as ctx:
            self.run_route()
        self.assertIn(match, str(ctx.exception))
        self.assertFalse(self.out.exists())
        self.assertFalse((self.dir / "artifacts").exists() and any((self.dir / "artifacts").rglob("*.json")))
        return ctx.exception

    # --- refusals, one per step ---

    def test_registry_inactive(self):
        with inactive():
            self.refuses("", cr.ConsumedGuardError)

    def test_output_exists(self):
        self.out.mkdir(parents=True)
        with self.assertRaises(ep.Refused) as ctx:
            self.run_route()
        self.assertIn("already scored", str(ctx.exception))
        self.assertEqual(list(self.out.iterdir()), [])
        self.assertEqual(list(self.out.parent.iterdir()), [self.out])
        self.assertEqual(self.model.calls, 0)

    def test_p5_missing_field(self):
        p = self.p5()
        del p["threshold"]
        self.write_p5(p)
        self.refuses("missing ['threshold']")

    def test_p5_extra_or_mistyped_field(self):
        for change in (lambda p: p.update(extra=1), lambda p: p["rules"].update(W1_min_accuracy="0.9"),
                       lambda p: p["rules"].update(W1_min_accuracy=0.85), lambda p: p.update(created="Nov 2026")):
            with self.subTest():
                p = self.p5()
                change(p)
                self.write_p5(p)
                self.refuses("pre-registration file invalid")

    def test_p5_wrong_normaliser(self):
        p = self.p5()
        p["run_record"]["normaliser"] = "casefold_only"
        self.write_p5(p)
        self.refuses("run_record.normaliser must be normalise_for_duplicates")

    def test_p5_calibrator_not_none(self):
        p = self.p5()
        p["calibrator"] = "temperature"
        self.write_p5(p)
        self.refuses("calibrator must be none")

    def test_p5_set_id_differs(self):
        p = self.p5()
        p["set_id"] = "another_set"
        self.write_p5(p)
        self.refuses("set_id")

    def test_code_changed_added_removed(self):
        for change, match in ((lambda: (self.code / "scripts/route.py").write_text("# edited\n"), "1 changed"),
                              (lambda: (self.code / "scripts/new.py").write_text("# new\n"), "1 added"),
                              (lambda: (self.code / "backend/app/services/metrics.py").unlink(), "1 removed")):
            with self.subTest(match=match):
                snapshot = {p: p.read_bytes() for p in self.code.rglob("*.py")}
                change()
                self.refuses(match)
                for p in self.code.rglob("*.py"):
                    p.unlink()
                for p, b in snapshot.items():
                    p.write_bytes(b)

    def test_commit_not_ancestor_of_head(self):
        self.git = lambda *a: {"rev-parse": "e" * 40, "merge-base": "d" * 40}.get(a[0], "")
        self.refuses("not an ancestor of HEAD")

    def test_ancestry_with_real_git(self):
        def git(*a):
            return subprocess.run(["git", "-C", str(self.code), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                                   "-c", "commit.gpgsign=false", *a], capture_output=True, check=True, text=True).stdout
        git("init", "-q")
        git("add", "-A")
        git("commit", "-qm", "pinned")
        p5 = self.p5()
        p5["code_manifest"]["commit"] = pinned = git("rev-parse", "HEAD").strip()
        (self.code / "notes.md").write_text("docs\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-qm", "later docs")
        pr.check_code(p5, self.code, None, self.libs.get)  # later commit, pinned files unchanged: passes
        git("checkout", "-qb", "side", pinned)
        (self.code / "other.md").write_text("x\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-qm", "side")
        p5["code_manifest"]["commit"] = git("rev-parse", "HEAD").strip()
        git("checkout", "-q", "-")  # back to the first branch: the side commit is not an ancestor
        with self.assertRaisesRegex(ep.Refused, "not an ancestor"):
            pr.check_code(p5, self.code, None, self.libs.get)
        p5["code_manifest"]["commit"] = pinned
        route = self.code / "scripts/route.py"
        route.write_text("# edited\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-qm", "later commit modifies a pinned file")
        with self.assertRaisesRegex(ep.Refused, "1 changed"):
            pr.check_code(p5, self.code, None, self.libs.get)
        route.write_text("# synthetic scripts/route.py\n", encoding="utf-8")  # disk restored, HEAD still modified
        with self.assertRaisesRegex(ep.Refused, "1 pinned file"):
            pr.check_code(p5, self.code, None, self.libs.get)
        git("add", "-A")
        git("commit", "-qm", "restored")
        pr.check_code(p5, self.code, None, self.libs.get)  # changed and restored: HEAD's code equals the pin

    def test_dirty_pinned_file(self):
        self.status = " M scripts/route.py\0"
        self.refuses("1 pinned file(s)")
        self.status = "R  scripts/renamed.py\0scripts/route.py\0"
        self.refuses("1 pinned file(s)")

    def test_library_version_differs(self):
        self.libs["transformers"] = "8.8.9"
        self.refuses("['transformers']")
        del self.libs["transformers"]  # not installed
        self.refuses("['transformers']")

    def test_verify_fails(self):
        csv = self.dir / SET_ID / "eval_set.csv"
        csv.write_bytes(csv.read_bytes() + b"\n")
        self.refuses("failed verification")

    def test_manifest_p5_hash_differs(self):
        self.write_p5(manifest_sha="0" * 64)
        self.refuses("recorded pre-registration SHA-256 is not this P5")

    def test_run_record_hash_differs(self):
        self.write_json(self.dir / "run_record.json", {"training": {}, "edited": True})
        self.refuses("run record's SHA-256")

    def test_leakage_by_id(self):
        member = json.loads(self.manifest.read_text(encoding="utf-8"))["members"][5]["comment_id"]
        self.write_json(self.dir / "run_record.json", {
            "normaliser": "normalise_for_duplicates",
            "training": {"comment_ids": ["TRAIN-1"], "normalised_text_sha256": ["a" * 64]},
            "validation": {"comment_ids": [member], "normalised_text_sha256": ["d" * 64]}})
        self.write_p5()
        self.refuses("LEAKAGE: 1 member ID(s) and 0")
        self.assertEqual(self.loaded, 0)

    def test_leakage_by_normalised_hash(self):
        h = json.loads(self.manifest.read_text(encoding="utf-8"))["members"][7]["normalised_text_sha256"]
        self.write_json(self.dir / "run_record.json", {
            "normaliser": "normalise_for_duplicates",
            "training": {"comment_ids": ["TRAIN-1"], "normalised_text_sha256": [h]},
            "validation": {"comment_ids": ["VAL-1"], "normalised_text_sha256": ["d" * 64]}})
        self.write_p5()
        self.refuses("0 member ID(s) and 1 member normalised text(s)")
        self.assertEqual(self.loaded, 0)

    def test_run_record_names_another_normaliser(self):
        self.write_json(self.dir / "run_record.json", {
            "normaliser": "casefold_only",
            "training": {"comment_ids": ["TRAIN-1"], "normalised_text_sha256": ["a" * 64]},
            "validation": {"comment_ids": ["VAL-1"], "normalised_text_sha256": ["d" * 64]}})
        self.write_p5()
        self.refuses("normaliser other than normalise_for_duplicates")

    def test_run_record_without_normaliser_refuses(self):
        self.write_json(self.dir / "run_record.json", {
            "training": {"comment_ids": ["TRAIN-1"], "normalised_text_sha256": ["a" * 64]},
            "validation": {"comment_ids": ["VAL-1"], "normalised_text_sha256": ["d" * 64]}})
        self.write_p5()  # P5 still states the normaliser: that alone is not enough
        self.refuses("does not name its normaliser")
        self.assertEqual(self.loaded, 0)

    def test_run_record_names_normaliser_per_part(self):
        self.write_json(self.dir / "run_record.json", {
            "training": {"normaliser": "normalise_for_duplicates", "comment_ids": ["TRAIN-1"],
                         "normalised_text_sha256": ["a" * 64]},
            "validation": {"comment_ids": ["VAL-1"], "normalised_text_sha256": ["d" * 64]}})
        self.write_p5()
        self.refuses("does not name its normaliser")  # every part must be covered

    # --- evaluation-run companion record (owner decision 2026-11-23; P5 schema unchanged) ---

    def use_companion(self, original=None, **change):
        """A historical-style original (no normaliser) plus a companion pinning it; P5 pins the companion."""
        orig = self.dir / "original_run_record.json"
        self.write_json(orig, original or {
            "training": {"comment_ids": ["TRAIN-1"], "normalised_text_sha256": ["a" * 64]},
            "validation": {"comment_ids": ["VAL-1"], "normalised_text_sha256": ["d" * 64]}})
        c = {"format": pr.COMPANION_FORMAT, "created": "2000-01-01",
             "run_record": {"path": str(orig), "sha256": cr.sha256(orig.read_bytes())},
             "leakage_normaliser": "normalise_for_duplicates", **change}
        self.write_json(self.dir / "run_record.json", c)  # the path P5 pins
        self.write_p5()
        return orig

    def test_companion_pins_unchanged_original(self):
        orig = self.use_companion()
        before = orig.read_bytes()
        r = self.run_route()
        self.assertEqual(orig.read_bytes(), before)  # the original is never edited
        self.assertEqual(r["inputs"]["run_record_sha256"], cr.sha256((self.dir / "run_record.json").read_bytes()))
        self.assertEqual(r["inputs"]["training_run_record_sha256"], cr.sha256(before))
        self.assertEqual(r["inputs"]["run_record_normaliser"], "normalise_for_duplicates")

    def test_companion_original_changed(self):
        orig = self.use_companion()
        orig.write_bytes(orig.read_bytes() + b"\n")
        self.refuses("SHA-256 is not the one its companion pins")
        self.assertEqual(self.loaded, 0)

    def test_companion_changed_after_p5(self):
        self.use_companion()
        c = self.dir / "run_record.json"
        c.write_bytes(c.read_bytes() + b"\n")
        self.refuses("run record's SHA-256 is not the pre-registered one")

    def test_companion_fields_and_normaliser(self):
        for change, match in (({"leakage_normaliser": "casefold_only"}, "leakage_normaliser must be"),
                              ({"extra": 1}, "must have exactly"), ({"created": "Nov 2000"}, "created must be"),
                              ({"run_record": {"path": "x.json"}}, "must have exactly"),
                              ({"run_record": {"path": "x.json", "sha256": "A" * 64}}, "must have exactly")):
            with self.subTest(change=change):
                self.use_companion(**change)
                self.refuses(match)
        self.use_companion()
        c = json.loads((self.dir / "run_record.json").read_text(encoding="utf-8"))
        del c["leakage_normaliser"]
        self.write_json(self.dir / "run_record.json", c)
        self.write_p5()
        self.refuses("must have exactly")

    def test_companion_cannot_chain_or_override_original(self):
        inner = self.dir / "inner.json"
        self.write_json(inner, {"x": 1})
        self.use_companion({"format": pr.COMPANION_FORMAT, "run_record": {"path": str(inner)}})
        self.refuses("not another companion")
        self.use_companion({"normaliser": "casefold_only",
                            "training": {"comment_ids": ["TRAIN-1"], "normalised_text_sha256": ["a" * 64]},
                            "validation": {"comment_ids": ["VAL-1"], "normalised_text_sha256": ["d" * 64]}})
        self.refuses("normaliser other than normalise_for_duplicates")

    def test_companion_leakage_read_from_original(self):
        member = json.loads(self.manifest.read_text(encoding="utf-8"))["members"][3]["comment_id"]
        self.use_companion({"training": {"comment_ids": [member], "normalised_text_sha256": ["a" * 64]},
                            "validation": {"comment_ids": ["VAL-1"], "normalised_text_sha256": ["d" * 64]}})
        self.refuses("LEAKAGE: 1 member ID(s)")
        self.assertEqual(self.loaded, 0)

    def test_tripwire_covers_metrics_computation(self):
        real = pr.ev.compute_metrics

        def compute(*a, **k):
            self.modules["backend.app.services.late_metrics"] = SimpleNamespace(__file__=str(self.dir / "late.py"))
            return real(*a, **k)
        with mock.patch.object(pr.ev, "compute_metrics", compute), self.assertRaises(ep.Refused) as ctx:
            self.run_route()
        self.assertIn("loaded project module(s)", str(ctx.exception))
        self.assertFalse(self.out.exists())

    def test_tripwire_project_module_loaded_from_elsewhere(self):
        other = self.dir / "other_checkout" / "backend/app/services/metrics.py"
        other.parent.mkdir(parents=True)
        other.write_text("# synthetic backend/app/services/metrics.py\n", encoding="utf-8")  # same bytes as pinned
        self.modules["backend.app.services.metrics"] = SimpleNamespace(__file__=str(other))
        self.write_p5()
        pr.check_code(self.p5(), self.code, self.git, self.libs.get)  # file hashes alone pass: not equivalent
        self.refuses("1 loaded project module(s)")
        self.assertEqual(self.loaded, 0)

    def test_tripwire_unpinned_or_changed_module(self):
        extra = self.code / "scripts/extra.pyc"
        extra.write_bytes(b"synthetic")
        for name, mod in (("scripts.extra", SimpleNamespace(__file__=str(extra))),
                          ("backend.app.ns", SimpleNamespace(__path__=[str(self.dir)]))):
            with self.subTest(name=name):
                self.modules[name] = mod
                self.refuses("loaded project module(s)")
                del self.modules[name]
        self.assertEqual(pr.check_loaded_modules(self.p5(), self.code, self.modules), 3)

    def test_tripwire_rechecks_modules_imported_during_load(self):
        def load(_d):
            self.modules["scripts.late"] = SimpleNamespace(__file__=str(self.dir / "late.py"))
            return self.load(_d)
        with self.assertRaises(ep.Refused) as ctx:
            pr.evaluate_preregistered(self.p5_path, self.manifest, **{**self.kwargs(), "load": load})
        self.assertIn("loaded project module(s)", str(ctx.exception))
        self.assertFalse(self.out.exists())

    def test_weights_hash_differs(self):
        (self.dir / "model" / pr.WEIGHTS_FILE).write_bytes(WEIGHTS + b"!")
        self.refuses("safetensors SHA-256")
        self.assertEqual(self.loaded, 0)  # checked before loading

    def test_metadata_hash_differs_or_missing(self):
        meta = self.dir / "model" / pr.METADATA_FILE
        for change in (lambda: meta.write_bytes(METADATA + b" "), lambda: meta.write_text("{not json"), meta.unlink):
            with self.subTest():
                change()
                self.refuses("metadata.json SHA-256")
                self.assertEqual(self.loaded, 0)  # checked before loading, so a malformed file is never parsed

    def test_p5_metadata_hash_missing_or_invalid(self):
        for change in (lambda c: c.pop("metadata_sha256"), lambda c: c.update(metadata_sha256="A" * 64),
                       lambda c: c.update(metadata_sha256=None), lambda c: c.update(tokenizer_sha256="a" * 64)):
            with self.subTest():
                p = self.p5()
                change(p["candidate"])
                self.write_p5(p)
                self.refuses("pre-registration file invalid")
                self.assertEqual(self.loaded, 0)

    def test_w5_weights_sha_differs(self):
        self.write_w5(weights="e" * 64)
        self.write_p5()
        self.refuses("weights_sha256 differs")
        self.assertEqual(self.loaded, 0)

    def test_w5_other_cpu_refused(self):
        self.write_w5(cpu="Intel(R) Core(TM) i7-1165G7 CPU @ 2.80GHz")
        self.write_p5()
        self.refuses("approved i3-1005G1 test machine")
        self.assertEqual(self.loaded, 0)

    def test_w5_result_hash_differs(self):
        self.write_w5(worst_p95=1.0)  # after P5 was written
        self.refuses("W5 benchmark result's SHA-256")

    def test_model_labels_not_the_four(self):
        for labels in (["negative", "positive", "neutral", "mixed"], SENTIMENT_LABELS[:3]):
            with self.subTest(labels=labels):
                self.model = FakeModel(self.truth, labels=labels)
                self.refuses("exactly the four sentiment labels")
                self.assertEqual(self.model.calls, 0)

    def test_input_changed_during_run(self):
        csv = self.dir / SET_ID / "eval_set.csv"
        original = csv.read_bytes()
        self.model = FakeModel(self.truth, during=lambda: csv.write_bytes(original + b"\n"))
        self.refuses("failed verification")
        csv.write_bytes(original)
        self.model = FakeModel(self.truth, during=lambda: (self.dir / "w5.json").write_text("{}"))
        self.refuses("W5 benchmark result's SHA-256")
        self.write_w5()
        self.write_p5()
        meta = self.dir / "model" / pr.METADATA_FILE
        self.model = FakeModel(self.truth, during=lambda: meta.write_bytes(METADATA + b" "))
        self.refuses("metadata.json SHA-256")  # step 10 re-check

    # --- passing runs ---

    def test_passing_run(self):
        r = self.run_route()
        saved = json.loads((self.out / "evaluation.json").read_text(encoding="utf-8"))
        self.assertEqual(saved, json.loads(json.dumps(r)))
        self.assertEqual(self.model.calls, 1)
        self.assertEqual(r["records"], 240)
        self.assertEqual(r["result"], "MEETS W1–W3 AND W5")
        self.assertEqual(r["missed_rules"], [])
        self.assertEqual(r["metrics"]["balanced_set_accuracy"], 1.0)  # argmax, not the wrapper's 'positive'
        self.assertNotIn("accuracy", r["metrics"])
        self.assertEqual(r["metrics"]["mixed"]["row_true_mixed"], [0, 0, 0, 60])
        self.assertEqual({p["predicted_label"] for p in r["predictions"]}, set(SENTIMENT_LABELS))
        self.assertEqual(r["predictions"][0], {"comment_id": self.frame["comment_id"][0],
                                               "predicted_label": self.frame["sentiment"][0],
                                               "uncalibrated_model_score": 0.7})
        self.assertIsNotNone(r["verdicts"]["wilson_95"]["accuracy"])
        self.assertTrue(r["verdicts"]["W5"]["passed"])
        self.assertEqual(r["calibration"]["score_wording"], "uncalibrated model score")
        self.assertAlmostEqual(r["calibration"]["ece"], 0.3)
        self.assertEqual(r["inputs"]["preregistration_sha256"], cr.sha256(self.p5_path.read_bytes()))
        self.assertEqual(r["inputs"]["candidate_safetensors_sha256"], self.weights_sha)
        self.assertEqual(r["inputs"]["candidate_metadata_sha256"], cr.sha256(METADATA))
        d = r["disclosures"]
        self.assertEqual(d["data_use_notice"], DATA_USE_NOTICE)
        self.assertEqual(d["usage_terms"], [f"Usage terms recorded in {sdr}; this is not a claim of permission."
                                            for _, sdr in SOURCES])
        self.assertEqual(sorted(d["per_source_counts"]["per_source"]), [sdr for _, sdr in SOURCES])
        self.assertEqual(d["per_source_counts"]["records"], 240)
        self.assertIn("not a proven exact pretraining cutoff", d["independence"])
        self.assertIn("§2.5", d["code_version_limitation"])
        self.assertIn("mixed-sentiment breakdown", d["mixed_breakdown"])
        self.assertTrue(d["metrics_reliable"])
        raw = (self.out / "evaluation.json").read_text(encoding="utf-8")
        self.assertFalse([t for t in self.frame["text"] if t in raw])  # no text in the output
        self.assertFalse([p for p in self.out.parent.iterdir() if p.name.startswith(".")])  # no staging left

    def test_not_met_names_every_missed_rule(self):
        self.write_w5(worst_p95=900.0)
        self.write_p5(self.p5(statistic="worst"))
        self.model = FakeModel(self.truth, answer=lambda t: "negative" if t == "mixed" else t)
        r = self.run_route()
        self.assertEqual(r["result"], "TARGET NOT MET ON INDEPENDENT EVALUATION")
        self.assertEqual(r["missed_rules"], ["W1 (accuracy)", "W2 (mixed_recall)",
                                             "W3 (mixed_recall, mixed_precision)", "W5 (single_p95_ms)"])
        self.assertEqual(r["metrics"]["balanced_set_accuracy"], 0.75)

    def test_w5_median_statistic_passes_when_only_worst_fails(self):
        self.write_w5(worst_p95=900.0)
        self.write_p5()
        self.assertEqual(self.run_route()["result"], "MEETS W1–W3 AND W5")

    def test_second_run_refuses(self):
        self.run_route()
        before = (self.out / "evaluation.json").read_bytes()
        with self.assertRaises(ep.Refused):
            self.run_route()
        self.assertEqual((self.out / "evaluation.json").read_bytes(), before)
        self.assertEqual(self.model.calls, 1)

    def test_draft_sections(self):
        self.assertEqual(pr.draft_sections(self.code, self.git, self.libs.get),
                         {"code_manifest": self.p5()["code_manifest"], "libraries": LIBS})

    # --- the eval_pipeline subcommand ---

    def cli(self, *argv):
        patched = functools.partial(pr.evaluate_preregistered, **self.kwargs())
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(pr, "evaluate_preregistered", patched), \
                mock.patch.object(pr, "OUTPUT_ROOT", self.dir / "artifacts"), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ep.main(["evaluate-preregistered", *map(str, argv)])
        return code, out.getvalue() + err.getvalue()

    def test_cli_exit_codes_and_no_text_ids_or_labels(self):
        code, text = self.cli(self.dir / "missing.json", "--set", self.manifest)
        self.assertEqual(code, 2)
        self.status = " M scripts/route.py\0"
        self.assertEqual(self.cli(self.p5_path, "--set", self.manifest)[0], 1)
        self.status = ""
        code, text = self.cli(self.p5_path, "--set", self.manifest)
        self.assertEqual(code, 0, text)
        self.assertIn("Result: MEETS W1–W3 AND W5", text)
        self.assertIn("Usage terms recorded in SDR-SYNTHETIC-A; this is not a claim of permission.", text)
        self.assertIn(DATA_USE_NOTICE, text)
        for leak in [*self.frame["text"], *self.frame["comment_id"], "SYNA-0", "Synthetic evaluation comment"]:
            self.assertNotIn(leak, text)
        self.assertEqual(self.cli(self.p5_path, "--set", self.manifest)[0], 1)  # second run


if __name__ == "__main__":
    unittest.main()
