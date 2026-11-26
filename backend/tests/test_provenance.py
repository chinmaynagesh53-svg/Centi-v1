"""Provenance trace and validation-message tests. Synthetic records only; no real comments."""

import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pandas as pd

from backend.app.services.annotation import ANNOTATION_COLUMNS, assess
from backend.tests.test_annotation import TODAY, frame, record
from scripts.check_provenance import main, trace


def canonical(*ids):
    return pd.DataFrame({"comment_id": list(ids), "text": [f"Synthetic text {i}." for i in ids],
                         "language": "en", "sentiment": "positive"})


def working(src, name="pilot.csv"):
    """What a transfer would produce: the same records, notes starting with 'from <file>'."""
    rows = pd.DataFrame("", index=src.index, columns=ANNOTATION_COLUMNS)
    rows[["comment_id", "text", "language"]] = src[["comment_id", "text", "language"]]
    rows["notes"] = f"from {name} | source-provided sentiment (unverified, not an annotation): positive"
    return rows


class TraceTests(unittest.TestCase):
    def setUp(self):
        self.src = canonical("syn-1", "syn-2", "syn-3")
        self.work = working(self.src)

    def check(self, work=None, sources=None):
        return trace(self.work if work is None else work, sources or {"pilot.csv": self.src})

    def test_unchanged_records_trace(self):
        self.assertEqual(self.check(), {})

    def test_edited_text_or_language_is_detected(self):
        self.work.loc[0, "text"] += " "  # one trailing space is an edit
        self.work.loc[1, "language"] = "es"
        p = self.check()
        self.assertEqual(p["text differs from the source record"], ["syn-1"])
        self.assertEqual(p["language differs from the source record"], ["syn-2"])

    def test_dropped_record_is_detected(self):
        p = self.check(self.work.drop(index=2))
        self.assertEqual(p["source record missing from the working file"], ["pilot.csv: syn-3"])

    def test_broken_references(self):
        self.work.loc[0, "notes"] = "reviewer note: no origin"
        self.work.loc[1, "notes"] = "from other.csv"
        self.work.loc[2, "comment_id"] = "syn-9"
        p = self.check()
        self.assertEqual(p["no source reference (notes do not start with 'from <file>')"], ["syn-1"])
        self.assertEqual(p["source file not given on the command line"], ["syn-2"])
        self.assertEqual(p["comment_id not found exactly once in its source file"], ["syn-9"])

    def test_rejected_source_record_need_not_be_transferred(self):
        src = frame(record(1), record(2, review_status="rejected"))
        self.assertEqual(trace(working(src, "batch.csv").iloc[:1], {"batch.csv": src}), {})

    def test_script_is_read_only_and_prints_no_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp, "work.csv"), Path(tmp, "pilot.csv")]
            self.work.loc[0, "text"] = "Edited synthetic text."
            for df, p in zip((self.work, self.src), paths):
                df.to_csv(p, index=False, encoding="utf-8")
            before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(io.StringIO()):
                code = main([str(p) for p in paths])
            self.assertEqual(code, 1)
            self.assertIn("text differs from the source record: 1 ['syn-1']", out.getvalue())
            self.assertNotIn("Synthetic text", out.getvalue())
            self.assertNotIn("Edited", out.getvalue())
            self.assertEqual(before, [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths])


class HistoricalSchemaTests(unittest.TestCase):
    def test_schema_1_files_still_trace(self):
        old = frame(record(1, notes="from old.csv")).assign(permission_status="pending")
        self.assertEqual(trace(old, {"old.csv": old}), {})
        self.assertEqual(trace(old[ANNOTATION_COLUMNS], {"old.csv": old}), {})


class MessageTests(unittest.TestCase):
    def test_blank_required_values_say_missing_and_list_accepted_values(self):
        _, issues = assess(frame(record(1, anonymized=""), record(2, label_1="good")),
                           today=TODAY)
        p = {f"{i['record']}: {i['problem']}" for i in issues}
        self.assertIn("syn-0001: missing anonymized (use one of: yes, not_needed, no)", p)
        self.assertIn("syn-0002: invalid label_1 (use one of: positive, negative, neutral, mixed)", p)
        self.assertFalse(any("invalid anonymized" in x for x in p))


if __name__ == "__main__":
    unittest.main()
