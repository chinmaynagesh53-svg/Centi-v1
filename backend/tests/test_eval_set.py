"""Frozen evaluation set and dataset-manifest tests. Synthetic records only; no real comments."""

import contextlib
import io
import json
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from backend.app.services.annotation import pipeline_counts
from backend.tests.test_annotation import TODAY, data_tempdir, frame, record
from scripts import dataset_manifest as dm
from scripts import eval_set as es
from scripts.validate_dataset import SENTIMENT_LABELS, SUPPORTED_LANGUAGES, load_dataset


def big_pool(single=()):
    """4 languages x 4 labels x 60 approved, double-reviewed synthetic records (enough to freeze)."""
    rows, i = [], 0
    for lg in SUPPORTED_LANGUAGES:
        for lb in SENTIMENT_LABELS:
            for _ in range(60):
                i += 1
                fields = dict(language=lg, label_1=lb, label_2=lb, adjudicated_label=lb)
                if i in single:
                    fields.update(annotator_2="", label_2="", review_status="approved_single_review")
                rows.append(record(i, **fields))
    return frame(*rows)


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def save(self, df, name="work.csv"):
        df.to_csv(self.dir / name, index=False, encoding="utf-8")
        return self.dir / name

    def quiet(self, fn, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            code = fn([str(a) for a in args])
        return code, out.getvalue()


class EvalSetTests(Folder):
    @classmethod
    def setUpClass(cls):
        cls.pool = big_pool()

    def freeze(self, work=None, *extra):
        path = self.save(self.pool if work is None else work)
        return self.quiet(es.main, "freeze", path, "--out", self.dir / "eval", *extra)

    def test_blocked_when_nothing_is_eligible(self):
        pending = frame(*[record(i, review_status="pending") for i in range(1, 30)])
        code, out = self.freeze(pending)
        self.assertEqual(code, 1)
        self.assertIn("NOT READY", out)
        self.assertIn("no reviewed records are eligible", out)
        self.assertFalse((self.dir / "eval").exists())

    def test_single_reviewed_excluded_by_default_and_marked_when_included(self):
        work = big_pool(single=set(range(1, 961, 2)))  # every other record single-reviewed
        self.assertEqual(len(es.eligible_pool(work, False)), 480)
        self.assertEqual(self.freeze(work)[0], 1)  # 480 verified: too few per language/label
        code, out = self.freeze(work, "--include-single-reviewed")
        self.assertEqual(code, 0, out)
        m = json.loads((self.dir / "eval" / "manifest.json").read_text(encoding="utf-8"))
        self.assertFalse(m["canonical"])
        self.assertIn("NON-CANONICAL", m["warning"])
        self.assertIn("NON-CANONICAL", out)

    def test_freeze_verify_and_detect_changes(self):
        code, out = self.freeze()
        self.assertEqual(code, 0, out)
        manifest = self.dir / "eval" / "manifest.json"
        m = json.loads(manifest.read_text(encoding="utf-8"))
        self.assertTrue(m["canonical"])
        self.assertEqual(len(m["members"]), m["eval_csv"]["records"])
        self.assertEqual(es.verify(manifest, self.pool), [])
        self.assertEqual(self.freeze()[0], 1)  # never overwritten
        # Reproducible: freezing the same data again selects the same members.
        _, again, _ = es.freeze(self.pool, False, self.dir / "work.csv")
        self.assertEqual(again["comment_id"].tolist(), [x["comment_id"] for x in m["members"]])
        # A member that is no longer eligible in the working file fails verification.
        changed = self.pool.copy()
        member = m["members"][0]["comment_id"]
        changed.loc[changed["comment_id"] == member, "review_status"] = "pending"
        self.assertIn("no longer eligible", "\n".join(es.verify(manifest, changed)))
        # Editing the frozen file fails verification, and evaluation refuses to run.
        csv = self.dir / "eval" / "eval_set.csv"
        df = load_dataset(csv)
        df.loc[0, "sentiment"] = "mixed" if df.loc[0, "sentiment"] != "mixed" else "positive"
        df.to_csv(csv, index=False, encoding="utf-8")
        problems = "\n".join(es.verify(manifest))
        self.assertIn("sha256 differs", problems)
        self.assertIn("members changed", problems)
        with self.assertRaises(ValueError):
            es.evaluation_report(manifest, pd.DataFrame({"comment_id": df["comment_id"], "predicted": "positive"}))

    def test_failed_manifest_write_leaves_no_frozen_set(self):
        with mock.patch.object(es, "write_json_once", side_effect=OSError("simulated disk full")):
            code, _ = self.freeze()
        self.assertEqual(code, 1)
        self.assertFalse((self.dir / "eval").exists())  # nothing that could pass for a frozen set
        staged = [p for p in self.dir.iterdir() if p.name.startswith(".eval.incomplete-")]
        self.assertEqual([sorted(f.name for f in p.iterdir()) for p in staged], [["eval_set.csv"]])  # kept, not deleted
        # A staged set that fails verification is never published either.
        with mock.patch.object(es, "verify", return_value=["simulated problem"]):
            self.assertEqual(self.freeze()[0], 1)
        self.assertFalse((self.dir / "eval").exists())
        # Recovery: rerun freeze; the earlier staging folders are untouched.
        code, out = self.freeze()
        self.assertEqual(code, 0, out)
        self.assertEqual(es.verify(self.dir / "eval" / "manifest.json", self.pool), [])
        self.assertEqual(len([p for p in self.dir.iterdir() if ".incomplete-" in p.name]), 2)
        self.assertEqual(self.quiet(es.main, "verify", self.dir / "missing" / "manifest.json")[0], 1)

    def test_leakage_by_id_and_normalised_text(self):
        self.freeze()
        manifest = self.dir / "eval" / "manifest.json"
        member = json.loads(manifest.read_text(encoding="utf-8"))["members"][0]["comment_id"]
        text = self.pool.set_index("comment_id").loc[member, "text"]
        train = pd.DataFrame({"comment_id": [member, "other-1", "other-2"],
                              "text": ["x", "  " + text.upper() + " ", "Unrelated synthetic text."],
                              "language": "en", "sentiment": "positive"})
        problems = es.verify(manifest, train=train)
        self.assertEqual(len(problems), 2)
        self.assertIn(member, problems[0])
        self.assertIn("other-1", problems[1])

    def test_evaluation_reports_counts_and_small_sample_warnings(self):
        self.freeze()
        manifest = self.dir / "eval" / "manifest.json"
        df = load_dataset(self.dir / "eval" / "eval_set.csv")
        preds = pd.DataFrame({"comment_id": df["comment_id"], "predicted": df["sentiment"]})
        r = es.evaluation_report(manifest, preds)
        self.assertEqual(r["metrics"]["overall"]["accuracy"], 1.0)
        self.assertEqual(sum(sum(c.values()) for c in r["sample_counts"].values()), len(df))
        self.assertEqual(r["warnings"], [])  # 960-record pool: every label and language meets the minimum
        with mock.patch.object(es, "MIN_EVAL_PER_LANGUAGE", 1000):
            self.assertEqual(len([w for w in es.evaluation_report(manifest, preds)["warnings"] if "do not quote" in w]), 4)
        with self.assertRaises(ValueError):
            es.evaluation_report(manifest, preds.iloc[1:])  # every record exactly once

    def test_cli_evaluate_refuses_bad_predictions(self):
        self.freeze()
        manifest = self.dir / "eval" / "manifest.json"
        bad = self.save(pd.DataFrame({"comment_id": ["nope"], "predicted": ["positive"]}), "pred.csv")
        train = self.save(pd.DataFrame({"comment_id": ["t-1"], "text": ["Unrelated synthetic text."],
                                        "language": ["en"], "sentiment": ["positive"]}), "train.csv")
        self.assertEqual(self.quiet(es.main, "evaluate", manifest, bad, "--train", train)[0], 1)
        # Without the model's training file, leakage could not be checked: refused before anything runs.
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            es.main(["evaluate", str(manifest), str(bad)])
        # Good predictions from a model whose training file contains an evaluation record: refused.
        df = load_dataset(self.dir / "eval" / "eval_set.csv")
        good = self.save(pd.DataFrame({"comment_id": df["comment_id"], "predicted": df["sentiment"]}), "good.csv")
        leaky = self.save(df.iloc[:1], "leaky.csv")
        self.assertEqual(self.quiet(es.main, "evaluate", manifest, good, "--train", train)[0], 0)
        code, _ = self.quiet(es.main, "evaluate", manifest, good, "--train", leaky)
        self.assertEqual(code, 1)


class DatasetManifestTests(Folder):
    def test_pipeline_counts_keep_stages_separate(self):
        work = frame(record(1), record(2, annotator_2="", label_2="", review_status="approved_single_review"),
                     record(3, annotator_2="", label_2="", review_status="pending", anonymized="no"),
                     record(4, review_status="rejected"))
        c = pipeline_counts(work, today=TODAY)
        self.assertEqual((c["total_records"], c["active"], c["labelled"]), (4, 3, 3))
        self.assertEqual((c["labelled_by_one_annotator_only"], c["labelled_by_two_independent_annotators"]), (2, 1))
        self.assertEqual((c["approved_single_review_valid"], c["independently_verified"],
                          c["evaluation_eligible"], c["privacy_cleared"]), (1, 1, 1, 2))

    def test_gap_report_presents_target_as_a_guide_not_a_required_size(self):
        text = "\n".join(dm.gap_report(frame(record(1), record(2, label_1="mixed", label_2="mixed",
                                                                  adjudicated_label="mixed"))))
        self.assertIn("planning guide (not a required dataset size)", text)
        self.assertIn("decided by the readiness audit", text)
        self.assertIn("Canonically eligible (independently verified) now: 2", text)
        self.assertNotIn("960", text)
        self.assertNotIn("needed overall", text)

    def test_snapshot_verify_and_diff(self):
        work = frame(*[record(i, notes="from src.csv") for i in range(1, 5)])
        src = work[["comment_id", "text", "language"]].assign(sentiment="positive")
        wp, sp = self.save(work), self.save(src, "src.csv")
        code, _ = self.quiet(dm.main, "snapshot", wp, "--sources", sp, "--out", self.dir / "v1.json")
        self.assertEqual(code, 0)
        v1 = json.loads((self.dir / "v1.json").read_text(encoding="utf-8"))
        self.assertNotIn("Synthetic", json.dumps(v1))  # hashes and IDs only
        self.assertEqual(v1["summary"]["stages"]["independently_verified"], 4)
        self.assertEqual(dm.verify(v1), [])
        # A silent removal and a text edit in a new working file are listed against v1.
        work2 = work.drop(index=3).copy()
        work2.loc[0, "text"] = "Synthetic edited."
        w2 = self.save(work2, "work2.csv")
        code, _ = self.quiet(dm.main, "snapshot", w2, "--sources", sp, "--out", self.dir / "v2.json",
                             "--previous", self.dir / "v1.json")
        self.assertEqual(code, 1)  # provenance problem: edited text
        v2 = json.loads((self.dir / "v2.json").read_text(encoding="utf-8"))
        self.assertEqual(v2["changes_since_previous"]["removed"], ["syn-0004"])
        self.assertEqual(v2["changes_since_previous"]["text_changed"], ["syn-0001"])
        self.assertEqual(v2["history"][0]["version"], "v1")
        # Changing the working file after a snapshot fails verify.
        self.save(work2, "work.csv")
        self.assertTrue(any("sha256 differs" in p for p in dm.verify(v1)))
        self.assertEqual(self.quiet(dm.main, "snapshot", wp, "--sources", sp, "--out", self.dir / "v1.json")[0], 1)


if __name__ == "__main__":
    unittest.main()
