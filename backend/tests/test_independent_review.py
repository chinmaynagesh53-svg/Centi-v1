"""Independent review round tests. Synthetic records only; no real comments."""

import contextlib
import io
import unittest
from pathlib import Path

import pandas as pd

from backend.app.services import annotation as annotation_service
from backend.tests.isolation import isolated
from backend.tests.test_annotation import data_tempdir, frame, record
from scripts import independent_review as ir
from scripts import second_review as sr
from scripts.validate_dataset import load_dataset


def setUpModule():
    unittest.enterModuleContext(isolated())


def single_after_uncertain(i, **kw):
    """approved_single_review after reviewer FICTIONAL-PERSON-10 was uncertain and FICTIONAL-PERSON-03 adjudicated."""
    fields = dict(annotator_2="FICTIONAL-PERSON-10", label_2="", uncertain="no", adjudicator="FICTIONAL-PERSON-03", adjudicated_label="positive",
                  review_status="approved_single_review",
                  notes="from batch.csv | second review from s1.csv | adjudication: kept label_1")
    return record(i, **{**fields, **kw})


class IndependentReviewTests(unittest.TestCase):
    def setUp(self):
        others = [record(100),  # double-reviewed and approved
                  record(101, annotator_2="", label_2="", review_status="pending", adjudicator="",
                         adjudicated_label=""),  # never second-reviewed: normal workflow, not this round
                  single_after_uncertain(102, review_status="rejected"),
                  single_after_uncertain(103, label_2="negative"),  # already has a second label
                  single_after_uncertain(104, annotator_2="")]  # single review without that history
        self.work = frame(*[single_after_uncertain(i) for i in range(1, 46)], *others)
        self.sheet = ir.build_round_sheet(self.work)

    def filled(self, label="neutral"):
        s = self.sheet.copy()
        s["my_label"], s["uncertain"] = label, "no"
        return s

    def test_exactly_the_45_eligible_records_are_prepared_blind_and_in_order(self):
        self.assertEqual(int(ir.eligible(self.work).sum()), 45)
        self.assertEqual(self.sheet["comment_id"].tolist(), [f"syn-{i:04d}" for i in range(1, 46)])
        self.assertEqual(list(self.sheet.columns), sr.SHEET_COLUMNS)
        blob = self.sheet.to_csv()
        for hidden in ("FICTIONAL-PERSON-10", "FICTIONAL-PERSON-03", "FICTIONAL-PERSON-01", "adjudication", "positive", "approved"):
            self.assertNotIn(hidden, blob)

    def test_new_reviewer_is_recorded_separately_and_history_is_untouched(self):
        before = self.work.copy()
        s = self.filled()
        s.loc[0, ["my_label", "uncertain", "review_notes"]] = ["", "yes", "sarcasm?"]
        refusals, out = ir.record(s, self.work, "FICTIONAL-PERSON-11", "round.csv")
        self.assertEqual(refusals, [])
        self.assertTrue(self.work.equals(before))  # annotator_2, notes, adjudication, status all unchanged
        self.assertEqual(list(out.columns), ir.INDEPENDENT_COLUMNS)
        self.assertEqual(len(out), 45)
        self.assertEqual(out.loc[0, ["independent_reviewer", "independent_label", "independent_uncertain",
                                     "independent_notes"]].tolist(), ["FICTIONAL-PERSON-11", "", "yes", "sarcasm?"])
        self.assertEqual(set(out["independent_label"][1:]), {"neutral"})

    def test_reviewer_must_be_independent_of_everyone_before(self):
        for person in ("fictional-person-01", " FICTIONAL-PERSON-10 ", "fictional-person-03"):
            refusals, out = ir.record(self.filled(), self.work, person, "round.csv")
            self.assertTrue(any("not independent" in r for r in refusals), person)
            self.assertTrue(out.empty)

    def test_duplicate_invalid_and_uncertain_with_label_are_refused(self):
        s = self.filled()
        s.loc[1, "comment_id"] = s.loc[0, "comment_id"]
        s.loc[2, "my_label"] = "great"
        s.loc[3, "uncertain"] = "yes"  # still has a label
        text = "\n".join(ir.record(s, self.work, "FICTIONAL-PERSON-11", "round.csv")[0])
        for expected in ("appears more than once", "needs exactly one of", "uncertain=yes must leave my_label empty"):
            self.assertIn(expected, text)

    def test_other_record_types_cannot_enter_this_round(self):
        for i in range(100, 105):
            s = self.filled()
            s.loc[0, ["comment_id", "text"]] = [f"syn-{i:04d}", f"Synthetic comment number {i}."]
            refusals, out = ir.record(s, self.work, "FICTIONAL-PERSON-11", "round.csv")
            self.assertTrue(any("not eligible for this round" in r for r in refusals), i)
            self.assertTrue(out.empty)

    def test_schema3_working_file_is_refused_by_every_step(self):
        from backend.tests.test_schema3_worksheets import frame3, s3
        work = frame3(s3(1, review_status="approved_single_review", annotator_1="a1", label_1="positive",
                         annotator_2="a2", uncertain="yes", adjudicator="adj", adjudicated_label="positive",
                         anonymized="not_needed"), s3(2))
        for step in (ir.eligible, ir.build_round_sheet, lambda w: ir.record(self.filled(), w, "FP-11", "r.csv"),
                     lambda w: ir.preview(pd.DataFrame(columns=ir.ADJUDICATION_COLUMNS),
                                          pd.DataFrame(columns=ir.INDEPENDENT_COLUMNS), w)):
            with self.subTest(step=step), self.assertRaisesRegex(ir.DatasetReadError, "schema 3"):
                step(work)

    def test_normal_transfer_still_refuses_these_records(self):
        refusals, _ = sr.transfer(self.filled(), self.work, "FICTIONAL-PERSON-11", "round.csv")
        self.assertTrue(any("already has a second review" in r for r in refusals))

    def test_cli_dry_run_writes_nothing_and_write_creates_separate_file(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        work, sheet, out = d / "work.csv", d / "sheet.csv", d / "out.csv"
        self.work.to_csv(work, index=False, encoding="utf-8")
        run = lambda *a: ir.main([str(x) for x in a])  # noqa: E731
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(run("create", sheet, work), 0)
            self.assertEqual(run("create", sheet, work), 1)  # never overwrites
            self.filled().to_csv(sheet, index=False, encoding="utf-8")
            before = work.read_bytes()
            self.assertEqual(run("record", sheet, work), 1)  # reviewer required
            self.assertEqual(run("record", sheet, work, "--reviewer", "FICTIONAL-PERSON-11"), 0)
            self.assertFalse(out.exists())
            self.assertEqual(run("record", sheet, work, "--reviewer", "FICTIONAL-PERSON-11", "--write", out), 0)
            self.assertEqual(run("record", sheet, work, "--reviewer", "FICTIONAL-PERSON-11", "--write", out), 1)
        self.assertEqual(work.read_bytes(), before)
        self.assertEqual(len(load_dataset(out)), 45)


class PromotionPreviewTests(unittest.TestCase):
    def setUp(self):
        self.work = frame(*[single_after_uncertain(i, language="hi" if i in (44, 45) else "en") for i in range(1, 46)],
                          record(100))
        sheet = ir.build_round_sheet(self.work)
        sheet["my_label"], sheet["uncertain"] = "negative", "no"
        self.reviews = ir.record(sheet, self.work, "FICTIONAL-PERSON-11", "round.csv")[1]
        rows = []
        for w in self.work[ir.eligible(self.work)].itertuples():
            pending = w.language == "hi"
            rows.append({"comment_id": w.comment_id, "language": w.language, "annotator_1": w.annotator_1,
                         "label_1": w.label_1, "earlier_adjudicator": w.adjudicator,
                         "earlier_adjudicated_label": w.adjudicated_label, "earlier_review_status": w.review_status,
                         "reviewer_2": w.annotator_2, "reviewer_2_uncertain": "yes", "reviewer_3": "FICTIONAL-PERSON-11",
                         "reviewer_3_label": "negative", "reviewer_3_uncertain": "no",
                         "final_label": "" if pending else "negative",
                         "adjudicator_notes": "needs a Hindi reviewer" if pending else "adjudication: clear complaint",
                         "adjudication_status": ir.PENDING_HINDI if pending else ir.ADJUDICATED, "worksheet": "adj.csv"})
        self.legacy = pd.DataFrame(rows, columns=ir.LEGACY_ADJUDICATION_COLUMNS, dtype=str)
        refusals, self.adj = ir.assign_adjudicator(self.legacy, "fictional-person-07")
        self.assertEqual(refusals, [])

    def reasons(self, plan, cid):
        return plan.set_index("comment_id").loc[cid, "reasons"]

    def test_completed_records_would_promote_and_pending_hindi_is_excluded(self):
        before = [x.copy() for x in (self.adj, self.reviews, self.work)]
        plan = ir.preview(self.adj, self.reviews, self.work)
        self.assertEqual(list(plan.columns), ir.PREVIEW_COLUMNS)
        self.assertEqual(int((plan["decision"] == "would_promote").sum()), 43)
        excluded = plan[plan["decision"] == "excluded"]
        self.assertEqual(excluded["comment_id"].tolist(), ["syn-0044", "syn-0045"])
        self.assertTrue(excluded["reasons"].str.contains("pending qualified Hindi review").all())
        for x, b in zip((self.adj, self.reviews, self.work), before):
            self.assertTrue(x.equals(b))  # inputs, history included, never changed

    def test_duplicates_and_already_promoted_records_are_never_overwritten(self):
        adj = pd.concat([self.adj, self.adj.iloc[[0]]], ignore_index=True)
        work = self.work.copy()
        work.loc[1, ["annotator_2", "label_2", "review_status"]] = ["FICTIONAL-PERSON-11", "negative", "approved"]  # already promoted
        work = pd.concat([work, work.iloc[[2]]], ignore_index=True)  # duplicate ID in the working file
        plan = ir.preview(adj, self.reviews, work)
        self.assertIn("duplicate comment_id in the adjudication record", self.reasons(plan, "syn-0001").iloc[0])
        self.assertIn("never overwritten", self.reasons(plan, "syn-0002"))
        self.assertIn("not found exactly once in the working file", self.reasons(plan, "syn-0003"))
        self.assertEqual(int((plan["decision"] == "would_promote").sum()), 40)

    def test_invalid_label_note_history_or_reviewer_are_excluded(self):
        adj = self.adj.copy()
        adj.loc[0, "final_label"] = "great"
        adj.loc[1, "adjudicator_notes"] = "clear complaint"  # no adjudication: marker
        adj.loc[2, "label_1"] = "mixed"  # history differs from the working file
        adj.loc[3, "reviewer_3_label"] = "positive"  # differs from the independent review file
        adj.loc[4, "reviewer_3"] = "fictional-person-03"  # same person as the earlier adjudicator
        adj.loc[5, "final_label"] = "negative"
        adj.loc[5, "adjudication_status"] = ir.PENDING_HINDI  # pending with a final label
        adj.loc[6, "adjudicator_id"] = ""  # completed decision without its adjudicator
        adj.loc[7, "adjudicator_id"] = "FICTIONAL-PERSON-11"  # final adjudicator is reviewer 3
        adj.loc[43, "adjudicator_id"] = "fictional-person-07"  # pending Hindi record given an adjudicator
        plan = ir.preview(adj, self.reviews, self.work)
        for cid, expected in (("syn-0001", "final_label must be one of"), ("syn-0002", "adjudicator_notes lack"),
                              ("syn-0003", "history differs"), ("syn-0004", "differ from the independent review"),
                              ("syn-0005", "not independent"), ("syn-0006", "already has a final_label"),
                              ("syn-0007", "has no adjudicator_id"), ("syn-0008", "final adjudicator is not independent"),
                              ("syn-0044", "pending record already has an adjudicator_id")):
            self.assertIn(expected, self.reasons(plan, cid), cid)
        self.assertEqual(int((plan["decision"] == "would_promote").sum()), 35)

    def test_assign_sets_adjudicator_on_completed_only_and_copies_everything_else(self):
        before = self.legacy.copy()
        self.assertEqual(list(self.adj.columns), ir.ADJUDICATION_COLUMNS)
        self.assertTrue(self.legacy.equals(before))  # the original record is never changed
        done = self.adj["adjudication_status"] == ir.ADJUDICATED
        self.assertEqual(set(self.adj.loc[done, "adjudicator_id"]), {"fictional-person-07"})
        self.assertEqual(int(done.sum()), 43)
        pending = self.adj[~done]
        self.assertEqual(pending["comment_id"].tolist(), ["syn-0044", "syn-0045"])
        self.assertTrue((pending[["adjudicator_id", "final_label"]] == "").all().all())
        self.assertTrue(self.adj[ir.LEGACY_ADJUDICATION_COLUMNS].equals(self.legacy))  # labels, notes, people kept
        self.assertEqual(int((ir.preview(self.adj, self.reviews, self.work)["decision"] == "would_promote").sum()), 43)

    def test_assign_refuses_missing_or_non_independent_adjudicator_and_bad_status(self):
        for who in ("", "  ", "fictional-person-01", " FICTIONAL-PERSON-10 ", "fictional-person-03", "fictional-person-11"):
            refusals, out = ir.assign_adjudicator(self.legacy, who)
            self.assertTrue(refusals, repr(who))
            self.assertTrue(out.empty)
        bad = self.legacy.copy()
        bad.loc[0, "adjudication_status"] = "done"
        self.assertTrue(any("adjudication_status must be" in r for r in ir.assign_adjudicator(bad, "fictional-person-07")[0]))
        with self.assertRaises(ir.DatasetReadError):
            ir.assign_adjudicator(self.adj, "fictional-person-07")  # already has adjudicator_id

    def test_cli_assign_dry_run_then_new_file_never_overwriting(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        old, new, work = d / "adj_01.csv", d / "adj_02.csv", d / "work.csv"
        self.legacy.to_csv(old, index=False, encoding="utf-8")
        before = old.read_bytes()
        run = lambda *a: ir.main([str(x) for x in a])  # noqa: E731
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(run("assign", old, "--adjudicator", "fictional-person-07"), 0)
            self.assertFalse(new.exists())
            self.assertEqual(run("assign", old, "--adjudicator", "FICTIONAL-PERSON-11", "--write", new), 1)
            self.assertFalse(new.exists())
            for bad in (("assign", old), ("assign", old, work, "--adjudicator", "fictional-person-07"),
                        ("preview", old, work, "--reviews", old, "--adjudicator", "fictional-person-07")):
                with self.assertRaises(SystemExit):
                    run(*bad)
            self.assertEqual(run("assign", old, "--adjudicator", "fictional-person-07", "--write", new), 0)
            self.assertEqual(run("assign", old, "--adjudicator", "fictional-person-07", "--write", new), 1)
        self.assertEqual(old.read_bytes(), before)
        self.assertTrue(load_dataset(new).equals(self.adj))
        self.assertNotIn("clear complaint", out.getvalue())

    def promote(self, adj=None, work=None):
        return ir.promote(self.adj if adj is None else adj, self.reviews, self.work if work is None else work,
                          "adj_02.csv", "round.csv")

    def test_promote_exactly_the_completed_decisions_keeping_history(self):
        before = [x.copy() for x in (self.adj, self.reviews, self.work)]
        refusals, out, _ = self.promote()
        self.assertEqual(refusals, [])
        for x, b in zip((self.adj, self.reviews, self.work), before):
            self.assertTrue(x.equals(b))
        changed = (out != self.work).any(axis=1)
        promoted = [f"syn-{i:04d}" for i in range(1, 44)]
        self.assertEqual(out["comment_id"][changed].tolist(), promoted)  # syn-0044/45 (Hindi) and others untouched
        self.assertEqual(list(out.columns), list(self.work.columns))
        kept = [c for c in self.work.columns if c not in ir.PROMOTED_COLUMNS]  # text, provenance, label_1...
        self.assertTrue(out[kept].equals(self.work[kept]))
        p = out[changed]
        self.assertEqual(set(p["review_status"]), {"approved"})
        self.assertEqual((set(p["annotator_2"]), set(p["label_2"])), ({"FICTIONAL-PERSON-11"}, {"negative"}))
        self.assertEqual((set(p["adjudicator"]), set(p["adjudicated_label"])), ({"fictional-person-07"}, {"negative"}))
        self.assertEqual((set(p["annotator_1"]), set(p["label_1"])), ({"FICTIONAL-PERSON-01"}, {"positive"}))
        for old, new in zip(self.work.loc[changed, "notes"], p["notes"]):
            self.assertTrue(new.startswith(old + " | "))  # earlier notes, incl. fictional-person-14's, kept first
            for trace in ("earlier annotator_2 FICTIONAL-PERSON-10 (uncertain=yes, no label_2)",
                          "earlier adjudicator FICTIONAL-PERSON-03 (positive, approved_single_review)", "round.csv", "adj_02.csv",
                          "adjudication: clear complaint"):
                self.assertIn(trace, new)
        state = ir.assess(out)[0]
        self.assertTrue((state["approved"] & ~state["single"])[changed].all())

    def test_promoted_records_join_the_eligible_pool(self):
        out = self.promote()[1]
        c = ir.pipeline_counts(out)
        self.assertEqual((c["independently_verified"], c["canonical_training_eligible"], c["evaluation_eligible"]),
                         (44, 44, 44))  # 43 + syn-0100
        self.assertEqual(len(annotation_service.export_canonical(out)), 44)

    def test_promote_refuses_everything_on_any_other_exclusion_and_never_repromotes(self):
        dup = pd.concat([self.adj, self.adj.iloc[[0]]], ignore_index=True)
        bad = self.adj.copy()
        bad.loc[0, "final_label"] = "great"
        dup_work = pd.concat([self.work, self.work.iloc[[2]]], ignore_index=True)
        for adj, work, expected in ((dup, None, "syn-0001: duplicate comment_id"), (bad, None, "syn-0001: final_label"),
                                    (None, dup_work, "syn-0003: not found exactly once in the working file")):
            refusals, out, _ = self.promote(adj, work)
            self.assertTrue(any(r.startswith(expected) for r in refusals), refusals)
            self.assertTrue(out.empty)
        once = self.promote()[1]
        refusals, out, _ = self.promote(work=once)
        self.assertTrue(out.empty)
        self.assertEqual(len([r for r in refusals if "never overwritten" in r]), 43)

    def test_cli_promote_dry_run_then_new_file_and_failures_change_nothing(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        bad = self.adj.copy()
        bad.loc[0, "final_label"] = "great"
        paths = {n: d / f"{n}.csv" for n in ("adj", "bad", "reviews", "work")}
        for n, df in (("adj", self.adj), ("bad", bad), ("reviews", self.reviews), ("work", self.work)):
            df.to_csv(paths[n], index=False, encoding="utf-8")
        before = {p: p.read_bytes() for p in paths.values()}
        new = d / "review_16.csv"
        run = lambda adj, *a: ir.main(["promote", str(adj), str(paths["work"]),  # noqa: E731
                                       "--reviews", str(paths["reviews"]), *map(str, a)])
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(run(paths["adj"]), 0)  # dry run
            self.assertFalse(new.exists())
            self.assertEqual(run(paths["bad"], "--write", new), 1)  # failed validation: nothing written
            self.assertFalse(new.exists())
            with self.assertRaises(SystemExit):
                ir.main(["promote", str(paths["adj"]), str(paths["work"]), "--write", str(new)])  # --reviews required
            self.assertEqual(run(paths["adj"], "--write", new), 0)
            self.assertEqual(run(paths["adj"], "--write", new), 1)  # never overwritten
            self.assertEqual(run(paths["adj"], "--write", paths["work"]), 1)
        self.assertEqual({p: p.read_bytes() for p in paths.values()}, before)
        expected = ir.promote(*(load_dataset(paths[n]) for n in ("adj", "reviews", "work")), "adj.csv", "reviews.csv")[1]
        self.assertTrue(load_dataset(new).equals(expected))
        printed = out.getvalue()
        self.assertIn("Would promote: 43; excluded: 2.", printed)
        self.assertIn("'canonical_training_eligible': 44", printed)
        for hidden in ("Synthetic comment", "clear complaint", "Hindi reviewer"):
            self.assertNotIn(hidden, printed)

    def test_cli_preview_writes_nothing_and_prints_no_text(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        paths = {n: d / f"{n}.csv" for n in ("adj", "reviews", "work")}
        for n, df in (("adj", self.adj), ("reviews", self.reviews), ("work", self.work)):
            df.to_csv(paths[n], index=False, encoding="utf-8")
        before = {p: p.read_bytes() for p in paths.values()}
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(ir.main(["preview", str(paths["adj"]), str(paths["work"]),
                                      "--reviews", str(paths["reviews"])]), 0)
            with self.assertRaises(SystemExit):
                ir.main(["preview", str(paths["adj"]), str(paths["work"])])  # --reviews required
            self.assertEqual(ir.main(["preview", str(paths["reviews"]), str(paths["work"]),
                                      "--reviews", str(paths["reviews"])]), 2)  # wrong file
        self.assertEqual({p: p.read_bytes() for p in paths.values()}, before)
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["adj.csv", "reviews.csv", "work.csv"])
        printed = out.getvalue()
        self.assertIn("Would promote: 43; excluded: 2.", printed)
        self.assertIn("they become eligible for canonical export and training", printed)
        for hidden in ("Synthetic comment", "clear complaint", "Hindi reviewer"):
            self.assertNotIn(hidden, printed)


if __name__ == "__main__":
    unittest.main()
