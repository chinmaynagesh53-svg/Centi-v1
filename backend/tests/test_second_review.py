"""Second-annotator review tests. Synthetic records only; no real comments."""

import contextlib
import io
import unittest
from pathlib import Path

from backend.app.services.annotation import assess
from backend.tests.test_annotation import data_tempdir, frame, record
from backend.tests.registry_sandbox import sandbox
from scripts import second_review as sr
from scripts.validate_dataset import load_dataset


def setUpModule():
    unittest.enterModuleContext(sandbox())


def first_reviewed(i, **kw):
    """What the first-review transfer produces: label_1 only, pending, source label in notes."""
    fields = dict(annotator_2="", label_2="", adjudicator="", adjudicated_label="", review_status="pending",
                  notes="from batch.csv | source-provided sentiment (unverified, not an annotation): mixed")
    return record(i, **{**fields, **kw})


class SecondReviewTests(unittest.TestCase):
    def setUp(self):
        self.work = frame(first_reviewed(1), first_reviewed(2, label_1="negative"),
                          first_reviewed(3, uncertain="yes", label_1=""),
                          first_reviewed(4, review_status="rejected"),
                          record(5))  # already double-reviewed
        self.sheet = sr.build_sheet(self.work)

    def filled(self, labels=("positive", "positive", "neutral")):
        s = self.sheet.copy()
        s["my_label"], s["uncertain"] = list(labels), "no"
        return s

    def test_sheet_hides_first_label_and_source_labels(self):
        self.assertEqual(list(self.sheet.columns), sr.SHEET_COLUMNS)
        self.assertEqual(self.sheet["comment_id"].tolist(), ["syn-0001", "syn-0002", "syn-0003"])
        self.assertEqual(set(self.sheet["source_file"]), {"batch.csv"})  # source reference kept
        blob = self.sheet.to_csv()
        for hidden in ("mixed", "negative", "FICTIONAL-PERSON-01", "source-provided", "pending"):
            self.assertNotIn(hidden, blob)
        self.assertTrue((self.sheet[["my_label", "uncertain", "review_notes"]] == "").all().all())

    def test_transfer_adds_label_2_only_and_never_resolves(self):
        before = self.work.copy()
        refusals, out = sr.transfer(self.filled(), self.work, "B2", "s2.csv")
        self.assertEqual(refusals, [])
        self.assertTrue(self.work.equals(before))  # input untouched
        rows = out.set_index("comment_id")
        self.assertEqual(rows.loc["syn-0002", ["annotator_2", "label_2", "label_1"]].tolist(),
                         ["B2", "positive", "negative"])
        self.assertTrue(rows.loc["syn-0001", "notes"].startswith("from batch.csv"))  # provenance kept
        self.assertIn("second review from s2.csv", rows.loc["syn-0001", "notes"])
        self.assertEqual(rows.loc["syn-0003", "uncertain"], "yes")  # annotator 1's uncertainty never cleared
        state, issues = assess(out)
        self.assertEqual(int(state["approved"].sum()), 1)  # only the pre-existing approved record 5
        self.assertIn({"record": "syn-0002", "problem": "annotators disagree; needs adjudication"}, issues)
        result = sr.compare(out)
        self.assertEqual((result["agree"], result["disagree"]), (2, 1))  # incl. record 5
        self.assertEqual(result["disagreements"], ["syn-0002: label_1 negative, label_2 positive (NEEDS ADJUDICATION)"])

    def test_uncertain_second_reviewer_is_recorded_not_resolved(self):
        s = self.filled()
        s.loc[0, ["my_label", "uncertain"]] = ["", "yes"]
        refusals, out = sr.transfer(s, self.work, "B2", "s2.csv")
        self.assertEqual(refusals, [])
        row, before = out.set_index("comment_id").loc["syn-0001"], self.work.set_index("comment_id").loc["syn-0001"]
        self.assertEqual(row[["annotator_2", "label_2", "uncertain"]].tolist(), ["B2", "", "yes"])
        for col in ("label_1", "review_status", "adjudicator", "adjudicated_label"):
            self.assertEqual(row[col], before[col], col)
        state, _ = assess(out)
        self.assertFalse(state.loc[0, "approved"] or state.loc[0, "double_reviewed"])
        result = sr.compare(out)
        self.assertEqual(result["second_reviewer_uncertain"], ["syn-0001"])
        self.assertNotIn("syn-0001", " ".join(result["disagreements"]))

    def test_records_without_privacy_review_never_reach_the_second_annotator(self):
        work = self.work.copy()
        work.loc[0, "anonymized"], work.loc[1, "anonymized"] = "no", ""  # not yet privacy-reviewed
        self.assertEqual(sr.build_sheet(work)["comment_id"].tolist(), ["syn-0003"])
        refusals, out = sr.transfer(self.filled(), work, "B2", "s2.csv")  # a sheet built before the check
        self.assertTrue(any(r.startswith("privacy review not completed") and "syn-0001" in r and "syn-0002" in r
                            for r in refusals), refusals)
        self.assertTrue(out.empty)

    def test_same_person_is_refused(self):
        refusals, out = sr.transfer(self.filled(), self.work, " fictional-person-01 ", "s2.csv")
        self.assertTrue(any("same person as annotator_1" in r for r in refusals))
        self.assertTrue(out.empty)

    def test_incomplete_invalid_mismatched_or_edited_rows_are_refused(self):
        s = self.filled(("positive", "great", ""))
        s.loc[2, "uncertain"] = ""
        s.loc[0, "text"] += " "
        s.loc[1, "comment_id"] = "syn-0004"  # rejected record
        refusals, _ = sr.transfer(s, self.work, "B2", "s2.csv")
        text = "\n".join(refusals)
        for expected in ("text differs", "rejected in the working file", "uncertain must be exactly",
                         "needs exactly one of"):
            self.assertIn(expected, text)
        s = self.filled()
        s.loc[0, "comment_id"] = "syn-9999"
        self.assertIn("not found exactly once", "\n".join(sr.transfer(s, self.work, "B2", "s2.csv")[0]))

    def test_existing_second_review_is_never_overwritten(self):
        sheet = sr.build_sheet(self.work)
        _, once = sr.transfer(self.filled(), self.work, "B2", "s2.csv")
        self.assertTrue(sr.build_sheet(once).empty)
        refusals, _ = sr.transfer(self.filled(), once, "B3", "s3.csv")
        self.assertTrue(any("already has a second review" in r for r in refusals))
        self.assertEqual(len(sheet), 3)

    def test_language_filter_keeps_eligibility_and_blindness(self):
        work = frame(first_reviewed(1), first_reviewed(2, language="es"), first_reviewed(3, language="hi"),
                     first_reviewed(4, review_status="rejected"), first_reviewed(5, anonymized="no"),
                     record(6), first_reviewed(7, label_1="negative"), first_reviewed(8, language="es"))
        before = work.copy()
        everything = sr.build_sheet(work)
        english = sr.build_sheet(work, "en")
        self.assertTrue(work.equals(before))  # source untouched
        self.assertEqual(everything["comment_id"].tolist(), ["syn-0001", "syn-0002", "syn-0003", "syn-0007", "syn-0008"])
        self.assertEqual(english["comment_id"].tolist(), ["syn-0001", "syn-0007"])  # rejected/uncleared/reviewed still out
        self.assertEqual(set(english["language"]), {"en"})
        self.assertTrue(english.equals(everything[everything["language"] == "en"].reset_index(drop=True)))
        self.assertEqual(list(english.columns), sr.SHEET_COLUMNS)
        self.assertTrue((english[["my_label", "uncertain", "review_notes"]] == "").all().all())
        self.assertEqual(sr.build_sheet(work, "es")["comment_id"].tolist(), ["syn-0002", "syn-0008"])

    def test_cli_language_option(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        work = d / "work.csv"
        frame(first_reviewed(1), first_reviewed(2, language="es"), first_reviewed(3, language="hi")).to_csv(
            work, index=False, encoding="utf-8")
        before = work.read_bytes()
        run = lambda *a: sr.main([str(x) for x in a])  # noqa: E731
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(run("create", d / "en.csv", work, "--language", "en"), 0)
            self.assertEqual(run("create", d / "all.csv", work), 0)
            with self.assertRaises(SystemExit):
                run("create", d / "xx.csv", work, "--language", "fr")
            with self.assertRaises(SystemExit):
                run("compare", work, "--language", "en")
        self.assertEqual(load_dataset(d / "en.csv")["comment_id"].tolist(), ["syn-0001"])
        self.assertEqual(load_dataset(d / "all.csv")["comment_id"].tolist(), ["syn-0001", "syn-0002", "syn-0003"])
        self.assertFalse((d / "xx.csv").exists())
        self.assertEqual(work.read_bytes(), before)

    def test_cli_dry_run_writes_nothing_and_write_creates_new_file(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        work, sheet = d / "work.csv", d / "sheet.csv"
        self.work.to_csv(work, index=False, encoding="utf-8")
        run = lambda *a: sr.main([str(x) for x in a])  # noqa: E731
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(run("create", sheet, work), 0)
            self.filled().to_csv(sheet, index=False, encoding="utf-8")
            before = work.read_bytes()
            self.assertEqual(run("transfer", sheet, work, "--annotator", "B2"), 0)
            self.assertEqual(sorted(p.name for p in d.iterdir()), ["sheet.csv", "work.csv"])
            self.assertEqual(run("transfer", sheet, work, "--annotator", "B2", "--write", d / "out.csv"), 0)
            self.assertEqual(run("transfer", sheet, work, "--annotator", "B2", "--write", d / "out.csv"), 1)
        self.assertEqual(work.read_bytes(), before)
        self.assertEqual(load_dataset(d / "out.csv")["annotator_2"].tolist(), ["B2", "B2", "B2", "", "FICTIONAL-PERSON-02"])


if __name__ == "__main__":
    unittest.main()
