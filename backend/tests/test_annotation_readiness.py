"""Annotation quality / training-readiness audit tests. Synthetic rows only; never the real datasets."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from backend.tests.synthetic_data import training_frame
from backend.tests.test_annotation import frame, record
from scripts import annotation_readiness as audit
from scripts.validate_dataset import REQUIRED_COLUMNS

SOURCE_NOTE = "source #1; source-provided sentiment (unverified, not an annotation): positive"


def pending(i, **kw):
    """An imported record awaiting review: no annotator labels, source label only in notes."""
    return record(i, annotator_1="", label_1="", annotator_2="", label_2="", adjudicator="",
                  adjudicated_label="", review_status="pending", notes=SOURCE_NOTE, **kw)


class ReadinessAuditTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def write(self, name, df):
        path = self.dir / name
        df.to_csv(path, index=False, encoding="utf-8")
        return path

    def report(self, *frames, single=False):
        paths = [self.write(f"f{n}.csv", df) for n, df in enumerate(frames)]
        return audit.build_report(paths, single)

    def run_main(self, *paths):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = audit.main([str(p) for p in paths])
        return code, out.getvalue()

    def test_source_labels_never_counted_as_reviewed(self):
        canonical = pd.DataFrame([("P-1", "Synthetic pilot text", "en", "negative")], columns=REQUIRED_COLUMNS)
        f = self.report(frame(pending(1), pending(2)), canonical)["files"]
        batch, pilot = f["f0.csv"], f["f1.csv"]
        self.assertEqual(sum(batch["reviewed_labels"].values()), 0)
        self.assertEqual((batch["eligible"], batch["status"]["annotated"]), (0, 0))
        self.assertEqual(sum(pilot["reviewed_labels"].values()), 0)
        self.assertEqual(pilot["unverified_labels"]["negative"], 1)
        self.assertEqual((pilot["eligible"], pilot["ineligible"]), (0, 1))

    def test_pending_excluded_and_status_counts(self):
        df = frame(record(1), pending(2), record(3, review_status="rejected"),
                   record(4, uncertain="yes", review_status="pending"))
        f = self.report(df)["files"]["f0.csv"]
        self.assertEqual(f["status"]["approved"], 1)
        self.assertEqual(f["status"]["pending_review"], 2)
        self.assertEqual((f["status"]["rejected"], f["status"]["uncertain"]), (1, 1))
        self.assertEqual(f["reviewed_labels"], {"positive": 1, "negative": 0, "neutral": 0, "mixed": 0})
        self.assertEqual((f["eligible"], f["ineligible"]), (1, 3))

    def test_missing_and_invalid_labels(self):
        df = frame(record(1, adjudicated_label=""), record(2, label_1="happy"))
        f = self.report(df)["files"]["f0.csv"]
        self.assertEqual(f["problems"]["approved without a valid adjudicated_label"], ["syn-0001"])
        self.assertEqual(f["problems"]["invalid label_1 (use one of: positive, negative, neutral, mixed)"], ["syn-0002"])
        self.assertEqual(f["eligible"], 0)

    def test_disagreement_adjudication_and_missing_explanation(self):
        df = frame(record(1, label_2="negative", adjudicated_label="", review_status="pending"),
                   record(2, label_2="negative", adjudicated_label="mixed"),  # resolved but no note
                   record(3, label_2="", annotator_2="", adjudicated_label="", review_status="pending"))
        f = self.report(df)["files"]["f0.csv"]
        self.assertEqual(f["disagreements"], ["syn-0001", "syn-0002"])
        self.assertEqual(f["needs_adjudication"], ["syn-0001", "syn-0003"])
        self.assertEqual(f["missing_explanation"], ["syn-0002"])

    def test_duplicates_within_and_across_files(self):
        dup = frame(record(1), record(2, text="  SYNTHETIC comment number 1. "), record(1))
        f = self.report(dup)["files"]["f0.csv"]
        self.assertIn("duplicate comment_id", f["problems"])
        self.assertEqual(len(f["problems"]["duplicate text (same after case, spacing and Unicode normalisation)"]), 3)
        canonical = pd.DataFrame([("P-1", "synthetic COMMENT number 5.", "en", "positive")], columns=REQUIRED_COLUMNS)
        r = self.report(frame(record(5)), canonical)
        [pair] = r["cross_file"]["pairs"]
        self.assertEqual((pair["id_a"], pair["id_b"], pair["match"]), ("syn-0005", "P-1", "normalised"))
        self.assertTrue(any("cross-file" in b for b in r["training"]["blockers"]))

    def test_language_distribution(self):
        df = frame(pending(1), pending(2, language="es"), pending(3, language="es"), pending(4, language="hi"))
        langs = self.report(df)["files"]["f0.csv"]["language"]
        self.assertEqual({lg: v["collected"] for lg, v in langs.items()},
                         {"en": 1, "hi": 1, "es": 2, "ru": 0, "missing_or_unsupported": 0})
        hi = [b for b in self.report(df)["training"]["blockers"] if b.startswith("language 'hi'")]
        self.assertIn("even full approval is insufficient for meaningful 'hi' evaluation", hi[0])

    def test_no_text_printed_and_inputs_unchanged(self):
        canonical = pd.DataFrame([("P-1", "Synthetic secret pilot words", "en", "negative")], columns=REQUIRED_COLUMNS)
        paths = [self.write("batch.csv", frame(pending(1), record(2, label_2="negative"))),
                 self.write("pilot.csv", canonical)]
        before = [p.read_bytes() for p in paths]
        code, out = self.run_main(*paths)
        self.assertEqual(code, 1)
        self.assertIn("RESULT: NOT READY", out)
        for text in ("Synthetic comment number", "Synthetic secret pilot words", "source #1"):
            self.assertNotIn(text, out)
        self.assertEqual([p.read_bytes() for p in paths], before)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["batch.csv", "pilot.csv"])

    def test_ready_only_with_enough_approved_records(self):
        rows = [record(i, comment_id=r.comment_id, text=r.text, language=r.language, label_1=r.sentiment,
                       label_2=r.sentiment, adjudicated_label=r.sentiment)
                for i, r in enumerate(training_frame(repeats=60).itertuples())]
        path = self.write("big.csv", frame(*rows))
        code, out = self.run_main(path)
        self.assertEqual(code, 0, out)
        self.assertIn("RESULT: READY", out)
        # The same records, single-reviewed, stay ineligible unless explicitly included.
        single = frame(*[dict(r, annotator_2="", label_2="", review_status="approved_single_review") for r in rows])
        self.assertEqual(self.report(single)["training"]["eligible_records"], 0)
        self.assertTrue(self.report(single, single=True)["training"]["ready"])

    def test_bad_input_exit_2(self):
        ragged = self.dir / "ragged.csv"
        ragged.write_text("comment_id,text,language,sentiment\nP-1,a,en,negative,EXTRA\n", encoding="utf-8")
        extra = self.write("extra.csv", pd.DataFrame([("P-1", "x", "en", "negative", "y")],
                                                     columns=REQUIRED_COLUMNS + ["source"]))
        for bad in (self.dir / "missing.csv", ragged, extra):
            with self.subTest(bad.name):
                self.assertEqual(self.run_main(bad)[0], 2)


if __name__ == "__main__":
    unittest.main()
