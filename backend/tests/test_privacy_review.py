"""Privacy-review tests. Synthetic records only; no real comments."""

import contextlib
import io
import unittest
from pathlib import Path

import pandas as pd

from backend.app.services.annotation import assess
from backend.tests.test_annotation import data_tempdir, frame, record
from backend.tests.registry_sandbox import sandbox
from scripts import privacy_review as pr
from scripts import second_review as sr
from scripts.check_provenance import trace
from scripts.validate_dataset import REQUIRED_COLUMNS, load_dataset


def setUpModule():
    unittest.enterModuleContext(sandbox())


def sheet_for(work, decisions):
    """decisions: comment_id -> (decision, redacted_text)."""
    rows = [{"comment_id": r.comment_id, "language": r.language, "original_text": r.text,
             "privacy_review_decision": decisions.get(r.comment_id, ("", ""))[0],
             "redacted_text": decisions.get(r.comment_id, ("", ""))[1], "review_notes": ""} for r in work.itertuples()]
    return pd.DataFrame(rows, columns=pr.SHEET_COLUMNS, dtype=str)


class PrivacyTests(unittest.TestCase):
    def setUp(self):
        self.work = frame(*[record(i, anonymized="no", notes="from src.csv") for i in range(1, 7)])

    def test_explicit_decisions_only(self):
        sheet = sheet_for(self.work, {"syn-0001": ("not_needed", ""), "syn-0002": ("redact", "Synthetic [NAME]."),
                                      "syn-0003": ("exclude", "")})
        refusals, contradictions, ok = pr.plan(sheet, self.work)
        self.assertEqual((refusals, contradictions), ([], {}))
        out, log = pr.apply(sheet, self.work, "p.csv", "abc")
        rows = out.set_index("comment_id")
        self.assertEqual(rows.loc["syn-0001", ["text", "anonymized"]].tolist(), [self.work.loc[0, "text"], "not_needed"])
        self.assertEqual(rows.loc["syn-0002", ["text", "anonymized"]].tolist(), ["Synthetic [NAME].", "yes"])
        self.assertEqual(rows.loc["syn-0003", "anonymized"], "no")  # excluded: stays blocked
        self.assertIn("privacy: exclude", rows.loc["syn-0003", "notes"])
        # Pending records unchanged and still blocked.
        self.assertTrue(out.iloc[3:].equals(self.work.iloc[3:]))
        self.assertTrue(assess(out)[0]["approval_blocked"].iloc[3:].all())
        self.assertEqual(log["comment_id"].tolist(), ["syn-0001", "syn-0002", "syn-0003"])
        self.assertEqual(log.loc[1, "original_text_sha256"], pr.text_sha256(self.work.loc[1, "text"]))
        self.assertNotIn("Synthetic", log.to_csv())  # the log holds hashes, never text

    def test_contradictions_leave_record_unchanged(self):
        sheet = sheet_for(self.work, {
            "syn-0001": ("approved", ""), "syn-0002": ("redact", ""), "syn-0003": ("not_needed", "x"),
            "syn-0004": ("", "x"), "syn-0005": ("redact", self.work.loc[4, "text"])})
        _, contradictions, ok = pr.plan(sheet, self.work)
        self.assertEqual(sorted(i for ids in contradictions.values() for i in ids),
                         ["syn-0001", "syn-0002", "syn-0003", "syn-0004", "syn-0005"])
        self.assertTrue(ok.empty)
        self.assertTrue(pr.apply(sheet, self.work, "p.csv", "abc")[0].equals(self.work))

    def test_earlier_decision_is_never_overwritten(self):
        self.work.loc[0, "anonymized"] = "not_needed"
        _, contradictions, _ = pr.plan(sheet_for(self.work, {"syn-0001": ("redact", "x")}), self.work)
        self.assertEqual(list(contradictions.values()), [["syn-0001"]])

    def test_blank_anonymized_is_undecided_like_no(self):
        # syn-0001 blank (pilot-style), syn-0002 explicit no, syn-0003 yes, syn-0004 not_needed (already decided).
        self.work.loc[0, "anonymized"], self.work.loc[1, "anonymized"] = "", "no"
        self.work.loc[2, "anonymized"], self.work.loc[3, "anonymized"] = "yes", "not_needed"
        decide = {f"syn-000{i}": ("not_needed", "") for i in (1, 3, 4)} | {"syn-0002": ("redact", "Synthetic [NAME].")}
        sheet = sheet_for(self.work, decide)
        refusals, contradictions, ok = pr.plan(sheet, self.work)
        self.assertEqual(refusals, [])
        self.assertEqual(sorted(ok["comment_id"]), ["syn-0001", "syn-0002"])
        self.assertEqual([sorted(ids) for ids in contradictions.values()], [["syn-0003", "syn-0004"]])
        self.assertIn("already set", next(iter(contradictions)))
        out, _ = pr.apply(sheet, self.work, "p.csv", "abc")
        self.assertEqual(out["anonymized"].tolist()[:4], ["not_needed", "yes", "yes", "not_needed"])
        self.assertTrue(out.iloc[2:].equals(self.work.iloc[2:]))  # earlier decisions untouched
        # A blank record with no decision stays blank and blocked; a mismatched worksheet is still refused.
        self.assertTrue(pr.apply(sheet_for(self.work, {}), self.work, "p.csv", "abc")[0].equals(self.work))
        sheet.loc[0, "original_text"] += "!"
        self.assertEqual(len(pr.plan(sheet, self.work)[0]), 1)

    def test_mismatched_worksheet_is_refused(self):
        sheet = sheet_for(self.work, {})
        sheet.loc[0, "original_text"] += "!"
        sheet.loc[1, "comment_id"] = "syn-9999"
        refusals, _, _ = pr.plan(sheet, self.work)
        self.assertEqual(len(refusals), 2)
        with self.assertRaises(ValueError):
            pr.apply(sheet, self.work, "p.csv", "abc")

    def test_redacted_record_traces_through_log_only(self):
        src = pd.DataFrame({"comment_id": self.work["comment_id"], "text": self.work["text"],
                            "language": "en", "sentiment": "positive"})[REQUIRED_COLUMNS]
        sheet = sheet_for(self.work, {"syn-0002": ("redact", "Synthetic [NAME].")})
        out, log = pr.apply(sheet, self.work, "p.csv", "abc")
        self.assertEqual(trace(self.work, {"src.csv": src}), {})
        self.assertEqual(trace(out, {"src.csv": src})["text differs from the source record"], ["syn-0002"])
        self.assertEqual(trace(out, {"src.csv": src}, log), {})
        out.loc[1, "text"] = "Edited again."
        self.assertIn("text differs from the source record", trace(out, {"src.csv": src}, log))

    def test_source_reference_blanked_and_inherited(self):
        link = "https://x.com/i/status/1234567890"  # synthetic
        self.work["source_reference"] = link
        sheet = sheet_for(self.work, {"syn-0001": ("not_needed", ""), "syn-0002": ("redact", "Synthetic [NAME].")})
        out, log = pr.apply(sheet, self.work, "p.csv", "abc")
        self.assertTrue((out["source_reference"] == "").all())  # every record, decided or pending
        self.assertTrue((self.work["source_reference"] == link).all())  # input untouched
        self.assertNotIn("1234567890", out.to_csv() + log.to_csv())
        same = [c for c in out.columns if c not in ("source_reference", "text", "anonymized", "notes")]
        self.assertTrue(out[same].equals(self.work[same]))
        self.assertEqual(out["comment_id"].tolist(), self.work["comment_id"].tolist())
        self.assertEqual(out["text"].tolist()[2:], self.work["text"].tolist()[2:])
        self.assertEqual(out.loc[0, "text"], self.work.loc[0, "text"])
        src = pd.DataFrame({"comment_id": self.work["comment_id"], "text": self.work["text"],
                            "language": "en", "sentiment": "positive"})[REQUIRED_COLUMNS]
        self.assertEqual(trace(out, {"src.csv": src}, log), {})  # still traceable without the link
        # The next step (second review) copies the working file, so the blank is inherited.
        sheet2 = pd.DataFrame([{"source_file": "src.csv", "comment_id": "syn-0001", "language": "en",
                                "text": out.loc[0, "text"], "my_label": "positive", "uncertain": "no",
                                "review_notes": ""}], columns=sr.SHEET_COLUMNS, dtype=str)
        refusals, nxt = sr.transfer(sheet2, out.assign(annotator_1="A1", label_2="", annotator_2="", adjudicator="",
                                                     adjudicated_label="", review_status="pending"), "B2", "s.csv")
        self.assertEqual(refusals, [])
        self.assertTrue((nxt["source_reference"] == "").all())

    def test_cli_never_modifies_inputs(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        work, sheet = d / "work.csv", d / "sheet.csv"
        self.work.to_csv(work, index=False, encoding="utf-8")
        sheet_for(self.work, {"syn-0002": ("redact", "Synthetic [NAME].")}).to_csv(sheet, index=False, encoding="utf-8")
        before = [work.read_bytes(), sheet.read_bytes()]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(pr.main([str(sheet), str(work)]), 0)
            self.assertEqual(len(list(d.iterdir())), 2)  # dry run
            args = [str(sheet), str(work), "--write", str(d / "out.csv"), "--log", str(d / "log.csv")]
            self.assertEqual(pr.main(args), 0)
            self.assertEqual(pr.main(args), 1)  # never overwrites
        self.assertEqual([work.read_bytes(), sheet.read_bytes()], before)
        self.assertEqual(load_dataset(d / "out.csv").loc[1, "anonymized"], "yes")


if __name__ == "__main__":
    unittest.main()
