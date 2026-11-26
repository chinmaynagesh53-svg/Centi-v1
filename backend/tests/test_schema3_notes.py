"""Schema 3 notes are controlled (owner decision Q4, 2026-11-23). Synthetic records only.

Every "|"-separated notes part must be one the tools write; free text may not mention "source". A file with one
bad part is refused as a whole, and the rule never reads source_sentiment_label. Schema 2 is unchanged.
"""

import unittest
from pathlib import Path

import pandas as pd

from backend.app.services.annotation import (AnnotationFileError, Schema3NotesError, assess, bad_schema3_notes,
                                             require_schema3_notes)
from backend.tests.isolation import isolated
from backend.tests.test_adjudication import confirmations
from backend.tests.test_annotation import data_tempdir, frame, record, run_script
from backend.tests.test_schema3_worksheets import UNREVIEWED, frame3, s3
from scripts import audit_cross_batch_duplicates as audit
from scripts import eval_set  # noqa: F401  preload: its converter reads a template at import, which isolation blocks
from scripts import privacy_review, second_review as sr
from scripts.validate_dataset import DatasetReadError, load_dataset

GOOD = [
    "from eval.csv",
    "privacy: not_needed per privacy_sheet.csv",
    "privacy: redact per privacy_sheet.csv",
    "privacy: exclude per privacy_sheet.csv (stays blocked)",
    "UNRESOLVED DUPLICATE of syn-0002 (eval.csv); syn-0003 (b.csv): keep only one copy; "
    "the other must be rejected before approval",
    "reviewer note: sarcastic tone",
    "second review from s2.csv",
    "second review from s2.csv: hard one",
    "adjudication: factual statement",
    "from eval.csv | privacy: not_needed per p.csv | reviewer note: x | second review from s.csv: y | adjudication: z",
    "",
    "   ",
]
LEAK = "SYN-LEAK-QQ"  # in every bad note, so a refusal message can be checked for it
BAD = [
    f"source-provided sentiment: {LEAK}", f"label hint: {LEAK}", f"garbage {LEAK}", f"from eval.csv | {LEAK}",
    f"reviewer note: Source said {LEAK}", f"reviewer note: {LEAK} SOURCE",
    f"second review from s.csv: per source {LEAK}", f"second review from s.csv: ok: sOuRcE {LEAK}",
    f"adjudication: the source label was {LEAK}", f"reviewer note: fine | {LEAK}", "adjudication:",
    f"from eval.csv: {LEAK} source", f"from eval.csv | | reviewer note: {LEAK}",
    # free words in a file or ID slot (narrowed 2026-11-23)
    f"from source label positive {LEAK}", f"from {LEAK}", f"from positive {LEAK}.csv",
    f"privacy: redact per source said {LEAK}.csv", f"second review from the source {LEAK}.csv",
    f"UNRESOLVED DUPLICATE of source label {LEAK}: keep only one copy; the other must be rejected before approval",
    f"UNRESOLVED DUPLICATE of syn-0002 (eval.csv); {LEAK} positive (b.csv): keep only one copy; "
    "the other must be rejected before approval",
]


def setUpModule():
    unittest.enterModuleContext(isolated())


def file_with(note, i=2, **kw):
    return frame3(s3(1, notes="from eval.csv"), s3(i, notes=note, **kw))


class RuleTests(unittest.TestCase):
    def test_each_type_accepted(self):
        for note in GOOD:
            with self.subTest(note=note):
                self.assertFalse(bad_schema3_notes(pd.Series([note])).any())
                assess(file_with(note))  # no refusal

    def test_bad_parts_refuse_the_file_without_echoing_notes(self):
        for note in BAD:
            with self.subTest(note=note):
                with self.assertRaises(Schema3NotesError) as cm:
                    assess(file_with(note))
                self.assertIn("syn-0002", str(cm.exception))
                self.assertNotIn(LEAK, str(cm.exception))
                self.assertIsInstance(cm.exception, AnnotationFileError)
                self.assertIsInstance(cm.exception, DatasetReadError)

    def test_rejected_row_still_refuses(self):
        with self.assertRaises(Schema3NotesError):
            assess(file_with(f"label hint: {LEAK}", review_status="rejected"))

    def test_source_sentiment_label_never_changes_the_outcome(self):
        for note, refused in ((GOOD[-3], False), (BAD[0], True)):
            for value in ("", "positive", "source-provided sentiment: x", "reviewer note: x", "|"):
                df = file_with(note).assign(source_sentiment_label=value)
                with self.subTest(note=note, value=value):
                    if refused:
                        self.assertRaises(Schema3NotesError, require_schema3_notes, df)
                    else:
                        require_schema3_notes(df)

    def test_schema2_notes_unchanged(self):
        free = frame(record(1), record(2, notes=f"label hint: {LEAK} | source-provided sentiment: x | garbage"))
        plain = free.assign(notes="")
        self.assertEqual(assess(free)[1], assess(plain)[1])
        require_schema3_notes(free)  # no-op for schema 2


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def save(self, df, name):
        df.to_csv(self.dir / name, index=False, encoding="utf-8")
        return self.dir / name

    def refused(self, script, *args, code=None):
        r = run_script(script, *args)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        if code is not None:
            self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        self.assertNotIn(LEAK, r.stdout + r.stderr)
        return r


class TransferToolTests(Folder):
    def assertNothingWritten(self, r, out, message):
        self.assertIn(message, r.stderr)
        self.assertFalse(out.exists())

    def test_review_worksheet_refuses_bad_review_notes(self):
        src, sheet = self.save(frame3(s3(1), s3(2)), "eval.csv"), self.dir / "sheet.csv"
        self.assertEqual(run_script("review_worksheet", "create", sheet, src).returncode, 0)
        filled = load_dataset(sheet).assign(my_label="negative", uncertain="no")
        out = self.dir / "working" / "t.csv"
        for note in (f"the source said {LEAK}", f"fine | {LEAK}"):
            self.save(filled.assign(review_notes=["ok", note]), "sheet.csv")
            r = self.refused("review_worksheet", "transfer", sheet, src, "--annotator", "FICTIONAL-PERSON-01",
                             "--write", out, code=1)
            self.assertNothingWritten(r, out, "notes rule")
        self.save(filled.assign(review_notes="ok"), "sheet.csv")
        self.assertEqual(run_script("review_worksheet", "transfer", sheet, src, "--annotator", "FICTIONAL-PERSON-01",
                                    "--write", out).returncode, 0)

    def test_second_review_refuses_bad_review_notes(self):
        first = dict(annotator_1="FICTIONAL-PERSON-01", label_1="positive", notes="from eval.csv")
        work, sheet = self.save(frame3(s3(1, **first), s3(2, **first)), "work.csv"), self.dir / "s2.csv"
        self.assertEqual(run_script("second_review", "create", sheet, work).returncode, 0)
        filled = load_dataset(sheet).assign(my_label="neutral", uncertain="no")
        out = self.dir / "working" / "t2.csv"
        for note in (f"SOURCE {LEAK}", f"a | {LEAK}"):
            self.save(filled.assign(review_notes=["", note]), "s2.csv")
            r = self.refused("second_review", "transfer", sheet, work, "--annotator", "FICTIONAL-PERSON-02",
                             "--write", out, code=1)
            self.assertNothingWritten(r, out, "notes rule")
        self.save(filled.assign(review_notes="hard one"), "s2.csv")
        self.assertEqual(run_script("second_review", "transfer", sheet, work, "--annotator", "FICTIONAL-PERSON-02",
                                    "--write", out).returncode, 0)

    def test_adjudication_refuses_reason_naming_source(self):
        two = dict(annotator_1="FICTIONAL-PERSON-01", label_1="positive", annotator_2="FICTIONAL-PERSON-02",
                   label_2="negative", notes="from eval.csv")
        work = self.save(frame3(s3(1, **two)), "work.csv")
        conf, sheet = self.save(confirmations("syn-0001"), "lang.csv"), self.dir / "adj.csv"
        self.assertEqual(run_script("adjudication", "create", sheet, work, "--languages", conf).returncode, 0)
        filled = load_dataset(sheet).assign(adjudicated_label="neutral", uncertain="no")
        out = self.dir / "working" / "t3.csv"
        self.save(filled.assign(adjudication_reason=f"matches the Source {LEAK}"), "adj.csv")
        r = self.refused("adjudication", "transfer", sheet, work, "--languages", conf,
                         "--adjudicator", "FICTIONAL-PERSON-03", "--write", out, code=1)
        self.assertNothingWritten(r, out, "notes rule")
        self.save(filled.assign(adjudication_reason="factual"), "adj.csv")
        self.assertEqual(run_script("adjudication", "transfer", sheet, work, "--languages", conf,
                                    "--adjudicator", "FICTIONAL-PERSON-03", "--write", out).returncode, 0)

    def test_schema2_transfer_accepts_any_review_notes(self):
        first = dict(annotator_1="FICTIONAL-PERSON-01", label_1="positive", notes="from eval.csv")
        work = frame(record(1, **{**UNREVIEWED, **first}))
        sheet = sr.build_sheet(work).assign(my_label="neutral", uncertain="no", review_notes=f"source | {LEAK}")
        self.assertEqual(sr.transfer(sheet, work, "FICTIONAL-PERSON-02", "s.csv")[0], [])


class ReadingToolTests(Folder):
    """Every schema 3 reader refuses a file whose only fault is one bad notes part (on a rejected row)."""

    def setUp(self):
        super().setUp()
        bad = frame3(s3(1, notes="from eval.csv"), s3(2, notes=f"label hint: {LEAK}", review_status="rejected"))
        self.bad = self.save(bad, "bad.csv")
        self.other = self.save(frame3(s3(3)), "other.csv")

    def check(self, script, *args):
        r = self.refused(script, *args)
        self.assertIn("notes hold a part no tool writes", r.stderr, script)

    def test_readers_refuse(self):
        sheet = self.save(pd.DataFrame([{**{c: "" for c in privacy_review.SHEET_COLUMNS}, "comment_id": "syn-0001",
                                     "language": "en", "original_text": "Synthetic comment number 1."}]),
                          "privacy.csv")
        conf = self.save(confirmations("syn-0001"), "lang.csv")
        self.check("eval_set", "preview", self.bad)
        self.check("dataset_manifest", "status", self.bad)
        self.check("annotation_readiness", self.bad)
        self.check("check_provenance", self.bad, self.other)
        self.check("check_provenance", self.other, self.bad)  # as a source too
        self.check("audit_cross_batch_duplicates", self.bad, self.other)
        self.check("review_worksheet", "create", self.dir / "ws.csv", self.bad)
        self.check("privacy_review", sheet, self.bad)
        self.check("second_review", "create", self.dir / "s2.csv", self.bad)
        self.check("second_review", "compare", self.bad)
        self.check("adjudication", "create", self.dir / "adj.csv", self.bad, "--languages", conf)
        self.assertFalse(any((self.dir / n).exists() for n in ("ws.csv", "s2.csv", "adj.csv")))
        self.refused("export_annotations", self.bad, self.dir / "working" / "x.csv")  # refuses all schema 3
        with self.assertRaises(DatasetReadError):
            audit.load_batch(self.bad)


if __name__ == "__main__":
    unittest.main()
