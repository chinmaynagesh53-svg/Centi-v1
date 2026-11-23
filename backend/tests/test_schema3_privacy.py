"""Schema 3 in privacy review, progressive release and provenance trace. Synthetic records only."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from backend.app.services.annotation import (ANNOTATION_COLUMNS, BLIND_EXCLUDED_COLUMNS, SCHEMA3_COLUMNS,
                                             SCHEMA3_SOURCE_COLUMNS)
from backend.tests.isolation import isolated
from backend.tests.registry_sandbox import data_dir
from scripts import privacy_review, progressive_release as rel, second_review
from scripts.check_provenance import trace
from scripts.validate_dataset import DatasetReadError, load_dataset

TEXTS = ["Synthetic: great service", "Synthetic: @someone was rude", "Synthetic: arrived today",
         "Synthetic: awful app", "Synthetic: fine overall"]
SOURCE_LABEL = "SYNTHETIC-SOURCE-LABEL"  # must never reach a release sheet


def setUpModule():
    unittest.enterModuleContext(isolated())


def quiet(fn, *args):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return fn(list(map(str, args)))


def work3(columns=SCHEMA3_COLUMNS):
    rows = pd.DataFrame("", index=range(len(TEXTS)), columns=columns)
    rows["comment_id"] = [f"SYN3-00{i}" for i in range(1, len(TEXTS) + 1)]
    rows["text"], rows["language"] = TEXTS, "en"
    rows["source_category"], rows["collection_date"], rows["collection_method"] = "synthetic", "2026-01-01", "csv"
    rows["source_reference"] = "https://example.invalid/post"
    rows["anonymized"], rows["review_status"] = "no", "pending"
    rows["notes"] = "from synthetic_source.csv"
    if "source_sentiment_label" in columns:
        rows["source_decision_record_id"] = "SDR-SYNTHETIC-1"
        rows["original_collection_date"], rows["acquisition_date"] = "2025-12-01", "2026-01-02"
        rows["source_sentiment_label"] = SOURCE_LABEL
    return rows


def sheet_for(work, decisions, redacted=None):
    return pd.DataFrame({"comment_id": work["comment_id"], "language": work["language"],
                         "original_text": work["text"], "privacy_review_decision": decisions,
                         "redacted_text": redacted or [""] * len(work), "review_notes": ""})


class PrivacyReviewSchema3Tests(unittest.TestCase):
    def test_apply_keeps_schema3_and_clears_only_source_reference(self):
        work = work3()
        sheet = sheet_for(work, ["not_needed", "redact", "exclude", "", "pending"],
                          ["", "Synthetic: [USER] was rude", "", "", ""])
        out, log = privacy_review.apply(sheet, work, "privacy.csv", "0" * 64)
        self.assertEqual(list(out.columns), SCHEMA3_COLUMNS)
        self.assertTrue((out["source_reference"] == "").all())
        for c in SCHEMA3_SOURCE_COLUMNS:
            self.assertTrue(out[c].equals(work[c]), c)
        self.assertEqual(out["text"].tolist()[:2], [TEXTS[0], "Synthetic: [USER] was rude"])
        self.assertEqual(out["anonymized"].tolist(), ["not_needed", "yes", "no", "no", "no"])
        self.assertEqual(log["comment_id"].tolist(), ["SYN3-001", "SYN3-002", "SYN3-003"])

    def test_column_order_of_the_input_is_kept(self):
        work = work3()[list(reversed(SCHEMA3_COLUMNS))]
        out, _ = privacy_review.apply(sheet_for(work, ["not_needed"] * 5), work, "p.csv", "0" * 64)
        self.assertEqual(list(out.columns), list(reversed(SCHEMA3_COLUMNS)))

    def test_contradictory_decision_is_held_back(self):
        work = work3()
        sheet = sheet_for(work, ["not_needed", "not_needed", "redact", "", ""], ["", "x", "", "", ""])
        refusals, contradictions, ok = privacy_review.plan(sheet, work)
        self.assertEqual(refusals, [])
        held = {i for ids in contradictions.values() for i in ids}
        self.assertEqual(held, {"SYN3-002", "SYN3-003"})
        self.assertEqual(ok["comment_id"].tolist(), ["SYN3-001"])
        out, _ = privacy_review.apply(sheet, work, "p.csv", "0" * 64)
        self.assertEqual(out["anonymized"].tolist()[1:3], ["no", "no"])

    def test_other_extra_columns_are_refused(self):
        for work in (work3().assign(extra=""), work3().drop(columns="acquisition_date"),
                     work3(ANNOTATION_COLUMNS).assign(source_sentiment_label="")):
            with self.assertRaises(DatasetReadError):
                privacy_review.plan(sheet_for(work, [""] * 5), work)

    def test_schema2_unchanged(self):
        work = work3(ANNOTATION_COLUMNS)
        out, _ = privacy_review.apply(sheet_for(work, ["not_needed"] * 5), work, "p.csv", "0" * 64)
        self.assertEqual(list(out.columns), ANNOTATION_COLUMNS)
        self.assertTrue((out["source_reference"] == "").all())


class ProgressiveReleaseSchema3Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=data_dir(), prefix="_test_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.work = work3()
        self.work.loc[2, "review_status"] = "rejected"
        self.work.loc[3, "annotator_2"] = "FICTIONAL-PERSON-13"
        self.work.loc[4, "label_2"] = "positive"
        self.frozen = self.d / "frozen.csv"
        self.work.to_csv(self.frozen, index=False, encoding="utf-8-sig")
        self.privacy, self.out = self.d / "privacy.csv", self.d / "releases"

    def release_ids(self, sheet):
        refusals, _, out = rel.next_release(sheet, self.work, "frozen.csv", rel.earlier_releases(self.out))
        self.assertEqual(refusals, [])
        return sorted(out["comment_id"])

    def test_only_cleared_unblocked_records_released(self):
        sheet = sheet_for(self.work, ["not_needed"] * 5)
        self.assertEqual(self.release_ids(sheet), ["SYN3-001", "SYN3-002"])
        sheet.loc[1, "privacy_review_decision"] = "exclude"
        sheet.loc[0, "redacted_text"] = "x"  # contradictory -> held back
        self.assertEqual(self.release_ids(sheet), [])

    def test_out_of_order_privacy_sheet_gives_same_release_set(self):
        sheet = sheet_for(self.work, ["not_needed", "redact", "not_needed", "not_needed", ""],
                          ["", "Synthetic: [USER] was rude", "", "", ""])
        self.assertEqual(self.release_ids(sheet.iloc[::-1].reset_index(drop=True)), self.release_ids(sheet))

    def test_release_sheet_is_blind(self):
        sheet_for(self.work, ["not_needed"] * 5).to_csv(self.privacy, index=False, encoding="utf-8-sig")
        self.assertEqual(quiet(rel.main, self.privacy, self.frozen, self.out, "--write"), 0)
        path = self.out / "release_01.csv"
        r = load_dataset(path)
        self.assertEqual(list(r.columns), second_review.SHEET_COLUMNS)
        self.assertFalse(set(BLIND_EXCLUDED_COLUMNS) & set(r.columns))
        raw = path.read_text(encoding="utf-8-sig")
        self.assertNotIn(SOURCE_LABEL, raw)
        self.assertNotIn("SDR-SYNTHETIC-1", raw)


class ProvenanceSchema3Tests(unittest.TestCase):
    def setUp(self):
        self.src = pd.DataFrame({"comment_id": [f"SYN3-00{i}" for i in range(1, 6)], "text": TEXTS,
                                 "language": "en", "sentiment": "positive"})

    def test_schema3_working_file_traces(self):
        work = work3().assign(notes="from synthetic_source.csv")
        self.assertEqual(trace(work, {"synthetic_source.csv": self.src}), {})
        work.loc[0, "text"] += " "
        self.assertEqual(trace(work, {"synthetic_source.csv": self.src})["text differs from the source record"],
                         ["SYN3-001"])

    def test_schema3_source_file_accepted(self):
        src = work3()
        work = src.copy()
        work["notes"] = "from s3.csv"
        self.assertEqual(trace(work, {"s3.csv": src}), {})

    def test_other_extra_columns_still_refused(self):
        with self.assertRaises(DatasetReadError):
            trace(work3().assign(extra=""), {"synthetic_source.csv": self.src})
        with self.assertRaises(DatasetReadError):
            trace(work3(), {"synthetic_source.csv": self.src.assign(source_sentiment_label="")})

    def test_schema2_unchanged(self):
        self.assertEqual(trace(work3(ANNOTATION_COLUMNS), {"synthetic_source.csv": self.src}), {})


if __name__ == "__main__":
    unittest.main()
