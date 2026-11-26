"""Progressive second-review release, end to end on synthetic rows only."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from backend.app.services.annotation import ANNOTATION_COLUMNS
from backend.tests.isolation import isolated
from backend.tests.registry_sandbox import data_dir
from scripts import privacy_review, progressive_release as rel, review_worksheet, second_review
from scripts.validate_dataset import load_dataset

TEXTS = ["Synthetic: great service", "Synthetic: @someone was rude", "Synthetic: arrived today",
         "Synthetic: awful app"]


def setUpModule():
    unittest.enterModuleContext(isolated())


def quiet(fn, *args):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return fn(list(map(str, args)))


class ProgressiveReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=data_dir(), prefix="_test_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        rows = pd.DataFrame("", index=range(4), columns=ANNOTATION_COLUMNS)
        rows["comment_id"] = [f"SYNTEST-00{i}" for i in range(1, 5)]
        rows["text"], rows["language"] = TEXTS, "en"
        rows["source_category"], rows["collection_date"], rows["collection_method"] = "Twitter/X", "2026-01-01", "csv"
        rows["anonymized"], rows["review_status"] = "no", "pending"
        rows["notes"] = "source-provided sentiment (unverified, not an annotation): positive"
        self.frozen = self.d / "frozen.csv"
        rows.to_csv(self.frozen, index=False, encoding="utf-8-sig")
        sheet = pd.DataFrame({"comment_id": rows["comment_id"], "language": "en", "original_text": TEXTS,
                              "privacy_review_decision": "", "redacted_text": "", "review_notes": ""})
        self.privacy, self.out = self.d / "privacy.csv", self.d / "releases"
        self.set_privacy(sheet)

    def set_privacy(self, sheet):
        self.privacy.unlink(missing_ok=True)
        sheet.to_csv(self.privacy, index=False, encoding="utf-8-sig")
        self.sheet = sheet

    def release(self):
        return quiet(rel.main, self.privacy, self.frozen, self.out, "--write")

    def test_only_individually_cleared_records_are_released_once(self):
        self.assertEqual(self.release(), 0)
        self.assertFalse(self.out.exists())  # nothing decided -> nothing released

        s = self.sheet.copy()
        s.loc[0, "privacy_review_decision"] = "not_needed"
        s.loc[1, ["privacy_review_decision", "redacted_text"]] = ["redact", "Synthetic: [USER] was rude"]
        s.loc[2, "privacy_review_decision"] = "exclude"  # row 3 stays blank
        self.set_privacy(s)
        self.assertEqual(self.release(), 0)
        r1 = load_dataset(self.out / "release_01.csv")
        self.assertEqual(r1["comment_id"].tolist(), ["SYNTEST-001", "SYNTEST-002"])
        self.assertEqual(r1["text"].tolist(), [TEXTS[0], "Synthetic: [USER] was rude"])
        self.assertEqual(list(r1.columns), second_review.SHEET_COLUMNS)  # no notes / source label

        s.loc[3, "privacy_review_decision"] = "not_needed"
        self.set_privacy(s)
        self.assertEqual(self.release(), 0)
        self.assertEqual(load_dataset(self.out / "release_02.csv")["comment_id"].tolist(), ["SYNTEST-004"])

        s.loc[1, "redacted_text"] = "Synthetic: someone was rude"  # changed after release
        self.set_privacy(s)
        self.assertEqual(self.release(), 1)
        self.assertEqual(len(list(self.out.glob("release_*.csv"))), 2)

    def test_released_sheets_pass_the_existing_transfers(self):
        s = self.sheet.copy()
        s["privacy_review_decision"] = ["not_needed", "redact", "", "not_needed"]
        s.loc[1, "redacted_text"] = "Synthetic: [USER] was rude"
        self.set_privacy(s)
        self.assertEqual(self.release(), 0)

        a1 = self.d / "a1.csv"  # annotator 1 labels every record blind, then transfers
        self.assertEqual(quiet(review_worksheet.main, "create", a1, self.frozen), 0)
        sheet = load_dataset(a1).assign(my_label="positive", uncertain="no")
        a1.unlink()
        sheet.to_csv(a1, index=False, encoding="utf-8-sig")
        w1, w2, log, w3 = (self.d / n for n in ("w1.csv", "w2.csv", "log.csv", "w3.csv"))
        self.assertEqual(quiet(review_worksheet.main, "transfer", a1, self.frozen, "--annotator", "FICTIONAL-PERSON-12", "--write", w1), 0)
        self.assertEqual(quiet(privacy_review.main, self.privacy, w1, "--write", w2, "--log", log), 0)

        filled = load_dataset(self.out / "release_01.csv").assign(my_label="negative", uncertain="no")
        done = self.d / "release_01_done.csv"
        filled.to_csv(done, index=False, encoding="utf-8-sig")
        self.assertEqual(quiet(second_review.main, "transfer", done, w2, "--annotator", "FICTIONAL-PERSON-13", "--write", w3), 0)
        w = load_dataset(w3).set_index("comment_id")
        self.assertEqual(w["label_2"].tolist(), ["negative", "negative", "", "negative"])
        self.assertTrue((w["review_status"] == "pending").all() and (w["adjudicated_label"] == "").all())

    def test_completed_sheets_in_the_folder_are_not_releases(self):
        s = self.sheet.copy()
        s.loc[[0, 1], "privacy_review_decision"] = "not_needed"
        self.set_privacy(s)
        self.assertEqual(self.release(), 0)
        r1 = load_dataset(self.out / "release_01.csv")
        for name in ("release_01_done.csv", "release_01_done_fixed.csv"):  # completed copies, same IDs
            r1.assign(my_label="positive", uncertain="no").to_csv(self.out / name, index=False, encoding="utf-8-sig")
        self.assertEqual(rel.earlier_releases(self.out)["comment_id"].tolist(), ["SYNTEST-001", "SYNTEST-002"])

        s.loc[[2, 3], "privacy_review_decision"] = "not_needed"
        self.set_privacy(s)
        self.assertEqual(self.release(), 0)  # numbered after release_01, not after the done files
        self.assertEqual(load_dataset(self.out / "release_02.csv")["comment_id"].tolist(), ["SYNTEST-003", "SYNTEST-004"])
        self.assertFalse((self.out / "release_04.csv").exists())
        self.assertEqual(rel.earlier_releases(self.out)["comment_id"].tolist(),
                         ["SYNTEST-001", "SYNTEST-002", "SYNTEST-003", "SYNTEST-004"])
        self.assertEqual(quiet(rel.main, self.privacy, self.frozen, self.out), 0)  # nothing new, no refusal

    def test_an_id_in_two_numbered_releases_is_still_refused(self):
        s = self.sheet.copy()
        s.loc[0, "privacy_review_decision"] = "not_needed"
        self.set_privacy(s)
        self.assertEqual(self.release(), 0)
        dup = (self.out / "release_01.csv").read_bytes()
        (self.out / "release_02.csv").write_bytes(dup)
        self.assertEqual(self.release(), 1)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["release_01.csv", "release_02.csv"])


if __name__ == "__main__":
    unittest.main()
