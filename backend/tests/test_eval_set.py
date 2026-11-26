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
from backend.tests.registry_sandbox import consumed, sandbox
from scripts import consumed_registry as cr, dataset_manifest as dm
from scripts import eval_set as es
from backend.app.services.evaluation import split_dataset
from scripts.validate_dataset import SENTIMENT_LABELS, SUPPORTED_LANGUAGES, load_dataset


def setUpModule():
    unittest.enterModuleContext(sandbox())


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


INELIGIBLE_EN = ["syn-0921", "syn-0922", "syn-0923", "syn-0924"]  # pending, rejected, single-reviewed, privacy-blocked


def english_pool():
    """800 eligible English records (200 per label, enough to freeze English-only), 40 per other language
    (far too few for those), and four English records that must never be selected."""
    rows, i = [], 0
    for lg, per_label in (("en", 200), ("hi", 10), ("es", 10), ("ru", 10)):
        for lb in SENTIMENT_LABELS:
            for _ in range(per_label):
                i += 1
                rows.append(record(i, language=lg, label_1=lb, label_2=lb, adjudicated_label=lb))
    rows += [record(921, review_status="pending"), record(922, review_status="rejected"),
             record(923, annotator_2="", label_2="", review_status="approved_single_review"),
             record(924, anonymized="no")]  # marked approved, but privacy review not done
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
        # Editing the frozen file fails verification (evaluation refuses it: test_eval_pipeline).
        csv = self.dir / "eval" / "eval_set.csv"
        df = load_dataset(csv)
        df.loc[0, "sentiment"] = "mixed" if df.loc[0, "sentiment"] != "mixed" else "positive"
        df.to_csv(csv, index=False, encoding="utf-8")
        problems = "\n".join(es.verify(manifest))
        self.assertIn("sha256 differs", problems)
        self.assertIn("members changed", problems)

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
        self.assertIn("in the training file: 1", problems[0])
        self.assertIn("evaluation record: 1", problems[1])
        self.assertNotIn(member, " ".join(problems))  # counts only, never IDs
        self.assertIn("no records", " ".join(es.verify(manifest, train=train.iloc[:0])))  # nothing to check is no pass

    def test_external_scoring_is_retired(self):
        self.freeze()
        manifest = self.dir / "eval" / "manifest.json"
        with self.assertRaisesRegex(ValueError, "retired"):
            es.evaluation_report(manifest, pd.DataFrame(columns=["comment_id", "predicted"]))
        self.assertEqual(self.quiet(es.main, "evaluate", manifest, "preds.csv", "--train", "train.csv")[0], 1)

    def test_small_language_samples_warn(self):
        counts = {lg: dict.fromkeys(SENTIMENT_LABELS, 40) for lg in SUPPORTED_LANGUAGES}
        with mock.patch.object(es, "MIN_EVAL_PER_LANGUAGE", 1000):
            self.assertEqual(len([w for w in es.sample_warnings(counts, SUPPORTED_LANGUAGES) if "do not quote" in w]), 4)


class ConsumedSetTests(Folder):
    @classmethod
    def setUpClass(cls):
        cls.pool = english_pool()

    def setUp(self):
        super().setUp()
        self.path = self.save(self.pool)

    def frozen(self):
        self.assertEqual(self.quiet(es.main, "freeze", self.path, "--out", self.dir / "eval", "--language", "en")[0], 0)
        manifest = self.dir / "eval" / "manifest.json"
        return manifest, json.loads(manifest.read_text(encoding="utf-8"))

    def refuses(self, code, fn, *args):
        with self.assertRaises(cr.ConsumedGuardError) as caught:
            fn(*args)
        self.assertEqual(caught.exception.code, code)

    def test_a_match_in_any_part_refuses_the_whole_input(self):
        pool = es.eligible_pool(self.pool, False)
        pool = pool[pool["language"] == "en"].reset_index(drop=True)
        split = split_dataset(pool)
        picked = {part: pool[split == part].iloc[0] for part in ("train", "validation", "test")}
        picked["filtered-out language"] = self.pool[self.pool["language"] == "hi"].iloc[0]
        picked["rejected"] = self.pool[self.pool["review_status"] == "rejected"].iloc[0]
        for part, row in picked.items():
            for name, old in (("id", {"ids": [row["comment_id"]]}), ("text", {"texts": [row["text"].upper()]}),
                              ("hash", {"hashes": [dm.text_sha256(row["text"])]})):
                with self.subTest(part=part, key=name), consumed(**old):
                    self.refuses("consumed_match", es.preview, self.pool, False, ["en"])
                    self.refuses("consumed_match", es.freeze, self.pool, False, self.path, ["en"])
                    self.assertEqual(self.quiet(es.main, "freeze", self.path, "--out", self.dir / "eval",
                                                "--language", "en")[0], 1)
                    self.assertFalse((self.dir / "eval").exists())

    def test_verify_independently_rechecks_the_registry(self):
        manifest, m = self.frozen()
        self.assertEqual(es.verify(manifest), [])
        with consumed(ids=[m["members"][0]["comment_id"]]):
            self.refuses("consumed_match", es.verify, manifest)  # with no working or training file at all
            self.assertEqual(self.quiet(es.main, "verify", manifest)[0], 1)

    def test_edited_member_hash_or_file_name_fails_verify(self):
        manifest, m = self.frozen()
        good = json.dumps(m)
        edited = json.loads(good)
        edited["members"][0]["normalised_text_sha256"] = "0" * 64
        manifest.write_text(json.dumps(edited), encoding="utf-8")
        self.assertIn("members changed", " ".join(es.verify(manifest)))
        edited = json.loads(good)
        edited["eval_csv"]["file"] = "other.csv"
        manifest.write_text(json.dumps(edited), encoding="utf-8")
        self.assertIn("must name eval_set.csv", " ".join(es.verify(manifest)))

    def test_source_changed_after_loading_refuses_freeze(self):
        self.save(self.pool.iloc[1:])
        self.refuses("dataset_changed", es.freeze, self.pool, False, self.path, ["en"])

    def test_format_1_set_is_refused_before_its_csv_is_opened(self):
        manifest = self.dir / "manifest.json"
        manifest.write_text(json.dumps({"format": "centi-eval-set/1"}), encoding="utf-8")
        with mock.patch.object(es, "load_dataset", side_effect=AssertionError("set file opened")):
            self.assertIn("never evaluated again", es.verify(manifest)[0])


class EnglishFirstTests(Folder):
    @classmethod
    def setUpClass(cls):
        cls.pool = english_pool()

    def setUp(self):
        super().setUp()
        self.path = self.save(self.pool)

    def test_preview_reports_english_counts_and_writes_nothing(self):
        code, out = self.quiet(es.main, "preview", self.path, "--language", "en")
        self.assertEqual(code, 0, out)
        self.assertNotIn("Synthetic", out)  # counts only, never text
        r = json.loads(out)
        self.assertEqual((r["languages"], r["seed"], r["ready"], r["blockers"]), (["en"], 42, True, []))
        self.assertEqual(r["eligible_pool"]["sentiment"], dict.fromkeys(SENTIMENT_LABELS, 200))
        self.assertEqual(list(r["eligible_pool"]["by_language"]), ["en"])
        self.assertEqual(r["evaluation_set"]["sentiment"], dict.fromkeys(SENTIMENT_LABELS, 30))
        self.assertEqual(r["evaluation_set"]["records"] + r["training_pool"]["records"], 800)
        self.assertEqual([p.name for p in self.dir.iterdir()], ["work.csv"])
        # All four languages: hi/es/ru are far too small, so the same data is not ready.
        r = es.preview(self.pool, False)
        self.assertFalse(r["ready"])
        self.assertTrue(any("language 'hi'" in b for b in r["blockers"]))
        self.assertNotIn("evaluation_set", r)

    def test_english_freeze_selects_only_eligible_english_reproducibly(self):
        code, out = self.quiet(es.main, "freeze", self.path, "--out", self.dir / "eval", "--language", "en")
        self.assertEqual(code, 0, out)
        self.assertIn("evaluation set by label", out)
        manifest = self.dir / "eval" / "manifest.json"
        m = json.loads(manifest.read_text(encoding="utf-8"))
        ids = [x["comment_id"] for x in m["members"]]
        self.assertEqual({x["language"] for x in m["members"]}, {"en"})
        self.assertFalse(set(ids) & set(INELIGIBLE_EN))
        self.assertEqual((m["selection"]["languages"], m["selection"]["seed"]), (["en"], 42))
        self.assertEqual(m["selection"]["eligible_pool"], 800)
        dist = m["selection"]["distribution"]
        self.assertEqual(dist["evaluation_set"]["records"], len(ids))
        self.assertEqual(dist["evaluation_set"]["records"] + dist["training_pool"]["records"], 800)
        self.assertEqual(es.verify(manifest, self.pool), [])
        # Same data and seed: the same members, whatever the row order.
        _, again, _ = es.freeze(self.pool.sample(frac=1, random_state=7), False, self.path, ["en"])
        self.assertEqual(sorted(again["comment_id"]), sorted(ids))
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            es.main(["verify", str(manifest), "--language", "en"])  # a frozen set records its own languages

    def test_duplicates_are_never_selected_and_block_freeze(self):
        text = self.pool.loc[0, "text"]
        dup_text = pd.concat([self.pool, frame(record(925, text="  " + text.upper()))], ignore_index=True)
        dup_id = pd.concat([self.pool, frame(record(1, text="Synthetic other text."))], ignore_index=True)
        for work, ids in ((dup_text, {"syn-0001", "syn-0925"}), (dup_id, {"syn-0001"})):
            pool = es.eligible_pool(work, False)
            self.assertFalse(ids & set(pool["comment_id"]))  # both copies held back, neither chosen
            self.assertFalse(es.preview(work, False, ["en"])["ready"])  # 199 'positive' left: below the minimum

    def test_sample_warnings_for_missing_classes_and_small_samples(self):
        counts = {lg: dict.fromkeys(SENTIMENT_LABELS, 0) for lg in SUPPORTED_LANGUAGES}
        counts["en"].update(positive=40, negative=40, neutral=5)
        w = "\n".join(es.sample_warnings(counts, ["en"]))
        self.assertIn("label 'mixed': no records", w)
        self.assertIn("Do not compare models", w)
        self.assertIn("label 'neutral': only 5 record(s)", w)
        self.assertIn("language 'en': no record(s) for ['mixed']", w)
        self.assertNotIn("'hi'", w)  # outside the set's languages
        self.assertIn("language 'hi': only 0 record(s)", "\n".join(es.sample_warnings(counts, SUPPORTED_LANGUAGES)))


class DatasetManifestTests(Folder):
    def test_pipeline_counts_keep_stages_separate(self):
        work = frame(record(1), record(2, annotator_2="", label_2="", review_status="approved_single_review"),
                     record(3, annotator_2="", label_2="", review_status="pending", anonymized="no"),
                     record(4, review_status="rejected"))
        c = pipeline_counts(work, today=TODAY)
        self.assertEqual((c["total_records"], c["active"], c["labelled"]), (4, 3, 3))
        self.assertEqual((c["labelled_by_one_annotator_only"], c["labelled_by_two_independent_annotators"]), (2, 1))
        self.assertEqual((c["approved_single_review_valid"], c["independently_verified"], c["canonical_training_eligible"],
                          c["evaluation_eligible"], c["privacy_cleared"]), (1, 1, 1, 1, 2))

    def test_gap_report_presents_target_as_a_guide_not_a_required_size(self):
        text = "\n".join(dm.gap_report(frame(record(1), record(2, label_1="mixed", label_2="mixed",
                                                                  adjudicated_label="mixed"))))
        self.assertIn("planning guide (not a required dataset size)", text)
        self.assertIn("decided by the readiness audit", text)
        self.assertIn("Canonically eligible (independently verified, passing every check) now: 2", text)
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

    def test_snapshot_pins_evidence_files_and_verify_rechecks_them(self):
        work = frame(*[record(i, notes="from src.csv") for i in range(1, 3)])
        wp, sp = self.save(work), self.save(work[["comment_id", "text", "language"]].assign(sentiment="positive"), "src.csv")
        ev = self.dir / "worksheet.csv"
        ev.write_text("comment_id,decision\nsyn-0001,not_needed\n", encoding="utf-8")
        self.assertEqual(self.quiet(dm.main, "snapshot", wp, "--sources", sp, "--out", self.dir / "m.json",
                                    "--evidence", ev)[0], 0)
        m = json.loads((self.dir / "m.json").read_text(encoding="utf-8"))
        self.assertEqual([f["role"] for f in m["files"]], ["working", "source", "evidence"])
        self.assertEqual(dm.verify(m), [])
        ev.write_text("changed\n", encoding="utf-8")
        self.assertEqual(dm.verify(m), [f"evidence file changed since the snapshot (sha256 differs): {ev}"])
        missing = self.dir / "absent.csv"
        self.assertEqual(self.quiet(dm.main, "snapshot", wp, "--sources", sp, "--out", self.dir / "m2.json",
                                    "--evidence", missing)[0], 2)
        self.assertFalse((self.dir / "m2.json").exists())

    def test_snapshot_accepts_two_privacy_logs(self):
        import hashlib
        h = lambda t: hashlib.sha256(t.encode("utf-8")).hexdigest()  # noqa: E731
        raw = frame(*[record(i, notes="from src.csv") for i in range(1, 3)])
        sp = self.save(raw[["comment_id", "text", "language"]].assign(sentiment="positive"), "src.csv")
        work = raw.copy()
        work.loc[1, "text"] = "Synthetic redacted."
        wp = self.save(work)
        cols = ["comment_id", "decision", "worksheet", "worksheet_sha256", "original_text_sha256", "new_text_sha256",
                "applied_on"]
        row = lambda i, a, b, d: [i, d, "w.csv", "x", h(a), h(b), "2026-01-01"]  # noqa: E731
        first = self.save(pd.DataFrame([row("syn-0002", raw.loc[1, "text"], raw.loc[1, "text"], "not_needed")],
                                       columns=cols), "log1.csv")
        second = self.save(pd.DataFrame([row("syn-0002", raw.loc[1, "text"], work.loc[1, "text"], "redact")],
                                        columns=cols), "log2.csv")
        self.assertEqual(self.quiet(dm.main, "snapshot", wp, "--sources", sp, "--out", self.dir / "a.json",
                                    "--redaction-log", first)[0], 1)  # the later redaction is not in log 1
        self.assertEqual(self.quiet(dm.main, "snapshot", wp, "--sources", sp, "--out", self.dir / "b.json",
                                    "--redaction-log", first, second)[0], 0)
        m = json.loads((self.dir / "b.json").read_text(encoding="utf-8"))
        self.assertEqual([f["role"] for f in m["files"]].count("redaction_log"), 2)
        self.assertEqual(dm.verify(m), [])

    def test_historical_manifest_is_verified_by_file_hashes_and_can_be_a_previous_version(self):
        work = frame(record(1, notes="from src.csv"))
        old_file = self.save(work.assign(permission_status="granted"), "old.csv")
        recs = [r | {"permission_status": "granted"} for r in dm.records(work)]
        old = {"format": dm.HISTORICAL_FORMAT, "version": "v0", "created": "2026-01-01", "history": [],
               "files": [{"role": "working", "path": str(old_file), "sha256": dm.file_sha256(old_file)}],
               "records": recs}
        self.assertEqual(dm.verify(old), [])
        previous = self.dir / "v0.json"
        previous.write_text(json.dumps(old), encoding="utf-8")
        src = self.save(work[["comment_id", "text", "language"]].assign(sentiment="positive"), "src.csv")
        new = dm.snapshot(self.save(work), [src], "v1", previous)
        self.assertEqual(new["format"], dm.FORMAT)
        self.assertEqual({k: v for k, v in new["changes_since_previous"].items() if v}, {})
        self.assertNotIn("permission_status", new["records"][0])
        self.save(work, "old.csv")
        self.assertTrue(any("sha256 differs" in x for x in dm.verify(old)))


if __name__ == "__main__":
    unittest.main()
