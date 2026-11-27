"""Schema 3 (independent evaluation source) worksheets: blind, privacy-gated, schema kept. Synthetic rows only."""

import contextlib
import io
import unittest
from pathlib import Path

import pandas as pd

from backend.app.services.annotation import BLIND_EXCLUDED_COLUMNS, SCHEMA3_COLUMNS
from backend.tests.isolation import isolated
from backend.tests.test_annotation import data_tempdir, frame, record
from scripts import adjudication as adj
from scripts import audit_cross_batch_duplicates as audit
from scripts import review_worksheet as ws
from scripts import second_review as sr
from scripts.validate_dataset import DatasetReadError, load_dataset

SDR = "SDR-SYN-0042"
SOURCE_LABEL = "mixed"  # never used by the reviewers below, so any appearance is a leak
UNREVIEWED = dict(annotator_1="", label_1="", annotator_2="", label_2="", adjudicator="", adjudicated_label="",
                  review_status="pending", notes="", uncertain_1="", uncertain_2="", uncertain_adj="")


def setUpModule():
    unittest.enterModuleContext(isolated())


def s3(i, **kw):
    """A schema 3 record: by default unreviewed, privacy-cleared, with a hidden source label."""
    return {**record(i, **{**UNREVIEWED, **kw}), **{
        "source_decision_record_id": SDR, "original_collection_date": "unknown",
        "acquisition_date": "2026-11-01", "source_sentiment_label": SOURCE_LABEL}}


def frame3(*records):
    return pd.DataFrame(list(records), columns=SCHEMA3_COLUMNS, dtype=str)


class Blind(unittest.TestCase):
    def assertBlind(self, sheet):
        self.assertFalse(set(BLIND_EXCLUDED_COLUMNS) & set(sheet.columns))
        blob = sheet.to_csv(index=False)
        self.assertNotIn(SDR, blob)
        self.assertNotIn(SOURCE_LABEL, blob)


class ReviewWorksheetTests(Blind):
    def setUp(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.src = self.write("eval.csv", frame3(s3(1), s3(2, anonymized="yes"),
                                                 s3(3, anonymized="no"),  # privacy review not applied
                                                 s3(4, review_status="rejected")))
        self.sheet = self.dir / "sheet.csv"

    def write(self, name, df):
        df.to_csv(self.dir / name, index=False, encoding="utf-8")
        return self.dir / name

    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = ws.main([str(a) for a in args])
        return code, out.getvalue()

    def test_create_is_blind_and_withholds_uncleared(self):
        code, log = self.run_main("create", self.sheet, self.src)
        self.assertEqual(code, 0, log)
        sheet = load_dataset(self.sheet)
        self.assertEqual(sheet["comment_id"].tolist(), ["syn-0001", "syn-0002"])
        self.assertBlind(sheet)
        self.assertIn("Withheld until their privacy review is applied (schema 3, anonymized not yes/not_needed): 1", log)

    def test_withheld_record_is_never_named_as_duplicate(self):
        src = frame3(s3(1), s3(3, anonymized="no", text="Synthetic comment number 1."))
        sheet = ws.build_worksheet({"eval.csv": audit.load_batch(self.write("dup.csv", src))})
        self.assertEqual(sheet["comment_id"].tolist(), ["syn-0001"])
        self.assertEqual(sheet["duplicate_warning"].tolist(), [""])

    def test_compare_refuses_schema3(self):
        self.assertEqual(self.run_main("create", self.sheet, self.src)[0], 0)
        sheet = load_dataset(self.sheet)
        sheet["my_label"], sheet["uncertain"] = "negative", "no"
        sheet.to_csv(self.sheet, index=False, encoding="utf-8")
        with self.assertRaises(DatasetReadError):
            ws.source_labels(self.src)
        code, log = self.run_main("compare", self.sheet, self.src)
        self.assertEqual(code, 2, log)
        self.assertIn("never compared", log)
        self.assertNotIn(SOURCE_LABEL, log)

    def test_transfer_keeps_schema3_and_never_mixes(self):
        self.assertEqual(self.run_main("create", self.sheet, self.src)[0], 0)
        sheet = load_dataset(self.sheet)
        sheet["my_label"], sheet["uncertain"] = "negative", "no"
        sheet.to_csv(self.sheet, index=False, encoding="utf-8")
        out = self.dir / "working" / "t.csv"
        code, log = self.run_main("transfer", self.sheet, self.src, "--annotator", "FICTIONAL-PERSON-01",
                                  "--write", out)
        self.assertEqual(code, 0, log)
        work = load_dataset(out)
        self.assertEqual(list(work.columns), SCHEMA3_COLUMNS)
        self.assertEqual(work["label_1"].tolist(), ["negative", "negative"])
        self.assertEqual(work["source_sentiment_label"].tolist(), [SOURCE_LABEL] * 2)  # copied, never read
        self.assertNotIn(SOURCE_LABEL, "".join(work["notes"]))
        # a schema 3 source together with a schema 2 one: refused, not converted
        s2 = self.write("s2.csv", frame(record(9, **UNREVIEWED)))
        sheet2 = self.dir / "sheet2.csv"
        self.assertEqual(self.run_main("create", sheet2, self.src, s2)[0], 0)
        code, log = self.run_main("transfer", sheet2, self.src, s2, "--annotator", "FICTIONAL-PERSON-01")
        self.assertEqual(code, 2, log)

    def test_transfer_refuses_withheld_record(self):
        self.assertEqual(self.run_main("create", self.sheet, self.src)[0], 0)
        sheet = load_dataset(self.sheet)
        leaked = pd.DataFrame([{"source_file": "eval.csv", "comment_id": "syn-0003", "language": "en",
                                "duplicate_warning": "", "text": "Synthetic comment number 3."}])
        sheet = pd.concat([sheet, leaked], ignore_index=True).fillna("")
        sheet["my_label"], sheet["uncertain"] = "negative", "no"
        sheet.to_csv(self.sheet, index=False, encoding="utf-8")
        code, log = self.run_main("transfer", self.sheet, self.src, "--annotator", "FICTIONAL-PERSON-01")
        self.assertEqual(code, 1, log)
        self.assertIn("syn-0003", log)


class SecondReviewTests(Blind):
    def setUp(self):
        first = dict(annotator_1="FICTIONAL-PERSON-01", label_1="positive")
        self.work = frame3(s3(1, **first), s3(2, **first, anonymized="no"),
                           s3(3, **first, review_status="rejected"),
                           s3(4, **first, annotator_2="FICTIONAL-PERSON-02"),
                           s3(5, **first, label_2="negative"))

    def test_sheet_is_blind_privacy_gated_and_d4(self):
        sheet = sr.build_sheet(self.work)
        self.assertEqual(sheet["comment_id"].tolist(), ["syn-0001"])
        self.assertBlind(sheet)

    def test_transfer_refuses_blocked_and_keeps_schema3(self):
        sheet = sr.build_sheet(self.work)
        sheet["my_label"], sheet["uncertain"] = "neutral", "no"
        refusals, out = sr.transfer(sheet, self.work, "FICTIONAL-PERSON-02", "s.csv")
        self.assertEqual(refusals, [])
        self.assertEqual(list(out.columns), SCHEMA3_COLUMNS)
        self.assertEqual(out["source_sentiment_label"].tolist(), self.work["source_sentiment_label"].tolist())
        for blocked in ("syn-0002", "syn-0003", "syn-0004", "syn-0005"):
            bad = sheet.assign(comment_id=blocked, text=self.work.set_index("comment_id").loc[blocked, "text"])
            self.assertTrue(sr.transfer(bad, self.work, "FICTIONAL-PERSON-02", "s.csv")[0], blocked)


class AdjudicationTests(Blind):
    def setUp(self):
        two = dict(annotator_1="FICTIONAL-PERSON-01", label_1="positive",
                   annotator_2="FICTIONAL-PERSON-02", label_2="negative")
        self.work = frame3(s3(1, **two), s3(2, **two, anonymized="no"))
        self.conf = pd.DataFrame({"comment_id": ["syn-0001"], "confirmed_language": ["en"]}, dtype=str)

    def test_sheet_blind_gated_and_transfer_keeps_schema3(self):
        refusals, sheet = adj.build_sheet(self.work, self.conf, seed=0)
        self.assertEqual(refusals, [])
        self.assertEqual(sheet["comment_id"].tolist(), ["syn-0001"])
        self.assertBlind(sheet)
        sheet["adjudicated_label"], sheet["uncertain"], sheet["adjudication_reason"] = "neutral", "no", "factual"
        refusals, out = adj.transfer(sheet, self.work, self.conf, "FICTIONAL-PERSON-03")
        self.assertEqual(refusals, [])
        self.assertEqual(list(out.columns), SCHEMA3_COLUMNS)
        self.assertEqual(adj.verify(self.work, out, "FICTIONAL-PERSON-03"), [])
        tampered = out.assign(source_sentiment_label="positive")
        self.assertTrue(adj.verify(self.work, tampered, "FICTIONAL-PERSON-03"))
        self.assertTrue(adj.verify(self.work, out[list(reversed(SCHEMA3_COLUMNS))], "FICTIONAL-PERSON-03"))


class LoadBatchTests(unittest.TestCase):
    def setUp(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def test_accepts_schema3_never_reads_source_label_and_refuses_extras(self):
        path = self.dir / "e.csv"
        frame3(s3(1), s3(2, anonymized="no")).to_csv(path, index=False)
        b = audit.load_batch(path)
        self.assertEqual(b["label"].tolist(), ["", ""])  # adjudicated_label, not source_sentiment_label
        self.assertEqual(b["privacy_cleared"].tolist(), [True, False])
        frame3(s3(1)).assign(extra="x").to_csv(path, index=False)
        with self.assertRaises(DatasetReadError):
            audit.load_batch(path)
        frame(record(1)).assign(source_sentiment_label="x").to_csv(path, index=False)  # partial schema 3
        with self.assertRaises(DatasetReadError):
            audit.load_batch(path, historical=True)

    def test_schema2_unchanged(self):
        path = self.dir / "s2.csv"
        frame(record(1, anonymized="no")).to_csv(path, index=False)
        b = audit.load_batch(path)
        self.assertEqual(b["label"].tolist(), ["positive"])
        self.assertEqual(b["privacy_cleared"].tolist(), [True])  # schema 2 gating is unchanged (not here)


if __name__ == "__main__":
    unittest.main()


class UncertaintyFlowTests(Blind):
    """Owner decisions 2026-11-27: uncertainty kept per person, five-category kappa, coordinator-only compare."""
    A, B, C, COORD = "FICTIONAL-PERSON-01", "FICTIONAL-PERSON-02", "FICTIONAL-PERSON-03", "FICTIONAL-COORD-09"

    def first_done(self):
        return frame3(s3(1, annotator_1=self.A, label_1="positive", uncertain_1="no"),
                      s3(2, annotator_1=self.A, label_1="", uncertain_1="yes"),
                      s3(3, annotator_1=self.A, label_1="negative", uncertain_1="no"))

    def both_done(self):
        sheet = sr.build_sheet(self.first_done())
        sheet["my_label"] = ["positive", "", "neutral"]
        sheet["uncertain"] = ["no", "yes", "no"]
        refusals, out = sr.transfer(sheet, self.first_done(), self.B, "s.csv")
        self.assertEqual(refusals, [])
        return out

    def test_first_transfer_writes_uncertain_1(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        frame3(s3(1), s3(2)).to_csv(d / "eval.csv", index=False)
        sources = {"eval.csv": (audit.load_batch(d / "eval.csv"), load_dataset(d / "eval.csv"))}
        sheet = ws.build_worksheet({"eval.csv": sources["eval.csv"][0]})
        sheet["my_label"], sheet["uncertain"] = ["positive", ""], ["no", "yes"]
        refusals, out = ws.transfer(sheet, sources, self.A)
        self.assertEqual(refusals, [])
        self.assertEqual(list(out.columns), SCHEMA3_COLUMNS)
        self.assertEqual(out[["label_1", "uncertain_1", "uncertain_2", "uncertain_adj"]].values.tolist(),
                         [["positive", "no", "", ""], ["", "yes", "", ""]])
        # a record with any earlier review field, uncertain_2 or uncertain_adj included, is never overwritten
        frame3(s3(1, uncertain_adj="no")).to_csv(d / "e2.csv", index=False)
        src2 = {"e2.csv": (audit.load_batch(d / "e2.csv"), load_dataset(d / "e2.csv"))}
        sheet2 = ws.build_worksheet({"e2.csv": src2["e2.csv"][0]}).assign(my_label="positive", uncertain="no")
        self.assertIn("already has review data", " ".join(ws.transfer(sheet2, src2, self.A)[0]))

    def test_second_transfer_keeps_each_persons_uncertainty(self):
        out = self.both_done().set_index("comment_id")
        self.assertEqual(out.loc["syn-0001", ["uncertain_1", "label_2", "uncertain_2"]].tolist(), ["no", "positive", "no"])
        self.assertEqual(out.loc["syn-0002", ["uncertain_1", "label_2", "uncertain_2"]].tolist(), ["yes", "", "yes"])

    def test_compare_is_coordinator_only_after_both_transfers_and_aggregate(self):
        with self.assertRaisesRegex(DatasetReadError, "--coordinator"):
            sr.compare(self.both_done())
        for who in (self.A, self.B.lower()):
            with self.assertRaisesRegex(DatasetReadError, "coordinator-only"):
                sr.compare(self.both_done(), who)
        with self.assertRaisesRegex(DatasetReadError, "after both transfers"):
            sr.compare(self.first_done(), self.COORD)
        result = sr.compare(self.both_done(), self.COORD)
        self.assertEqual(result["kappa_records"], 3)
        self.assertEqual(result["incomplete_pairs_excluded"], 0)
        self.assertEqual(result["needs_adjudication"], 2)  # the uncertain pair and the disagreement
        blob = repr(result)
        for leak in ("syn-", "positive", "negative", "neutral", SOURCE_LABEL):
            self.assertNotIn(leak, blob)
        # CLI: the same refusal without --coordinator, and no ID in the printed report
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "w.csv"
        self.both_done().to_csv(path, index=False)
        log = io.StringIO()
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            self.assertEqual(sr.main(["compare", str(path)]), 2)
            self.assertEqual(sr.main(["compare", str(path), "--coordinator", self.COORD]), 0)
        self.assertNotIn("syn-", log.getvalue())

    def test_adjudicator_uncertainty_is_separate_and_never_changes_kappa(self):
        from backend.app.services.annotation import agreement, assess
        work = self.both_done()
        conf = pd.DataFrame({"comment_id": work["comment_id"], "confirmed_language": "en"}, dtype=str)
        refusals, sheet = adj.build_sheet(work, conf, seed=0, ids=["syn-0002", "syn-0003"])
        self.assertEqual(refusals, [])  # an uncertain pair is unresolved, like a disagreement
        sheet = sheet.set_index("comment_id")
        sheet.loc["syn-0002", ["adjudicated_label", "uncertain", "adjudication_reason"]] = ["neutral", "yes", "x"]
        sheet.loc["syn-0003", ["adjudicated_label", "uncertain", "adjudication_reason"]] = ["mixed", "no", "both"]
        refusals, _ = adj.transfer(sheet.reset_index(), work, conf, self.C, ids=["syn-0002", "syn-0003"])
        self.assertIn("uncertain=yes must leave adjudicated_label empty", " ".join(refusals))
        sheet.loc["syn-0002", "adjudicated_label"] = ""
        refusals, out = adj.transfer(sheet.reset_index(), work, conf, self.C, ids=["syn-0002", "syn-0003"])
        self.assertEqual(refusals, [])
        self.assertEqual(adj.verify(work, out, self.C, ["syn-0002", "syn-0003"]), [])
        for col in ("label_1", "uncertain_1", "label_2", "uncertain_2"):
            self.assertTrue(out[col].equals(work[col]), col)  # original responses never change
        self.assertEqual(out.set_index("comment_id")["uncertain_adj"].tolist(), ["", "yes", "no"])
        self.assertEqual(agreement(out), agreement(work))
        unsure = out["comment_id"] == "syn-0002"
        approved = out.assign(review_status=["pending", "approved", "pending"])
        self.assertFalse(assess(approved)[0]["approved"][unsure].any())
        self.assertIn("must be rejected", " ".join(p["problem"] for p in assess(approved)[1]))
