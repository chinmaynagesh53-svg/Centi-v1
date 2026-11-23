"""Cross-batch duplicate audit and guard tests. Synthetic rows only; never the real datasets."""

import contextlib
import csv
import io
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from backend.app.models.tfidf_baseline import TfidfBaseline
from backend.app.services.annotation import ANNOTATION_COLUMNS, assess
from backend.app.services.evaluation import SplitError, split_dataset
from scripts import audit_cross_batch_duplicates as audit
from scripts.validate_dataset import REQUIRED_COLUMNS, validate

# Canonical "pilot": (comment_id, text, language, sentiment)
PILOT = [
    ("P-1", "Synthetic: the delivery was late again", "en", "negative"),
    ("P-2", "Sintético: me encanta este producto", "es", "positive"),
    ("P-3", "Synthetic: store opens at nine", "en", "neutral"),
]


def annotation_rows(rows):
    """(comment_id, text, language, adjudicated_label, review_status) -> template rows."""
    return [{**dict.fromkeys(ANNOTATION_COLUMNS, ""), "comment_id": i, "text": t, "language": lang,
             "adjudicated_label": label, "review_status": status} for i, t, lang, label, status in rows]


class CrossBatchAuditTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def write(self, name, rows, columns):
        path = self.dir / name
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(columns)
            w.writerows([[r[c] for c in columns] if isinstance(r, dict) else r for r in rows])
        return path

    def files(self, batch_rows, pilot_rows=PILOT):
        return (self.write("pilot.csv", pilot_rows, REQUIRED_COLUMNS),
                self.write("batch.csv", annotation_rows(batch_rows), ANNOTATION_COLUMNS))

    def test_historical_schema_1_file_is_still_audited(self):
        old = [r | {"permission_status": "pending"} for r in annotation_rows([("B-1", PILOT[0][1], "en", "", "pending")])]
        pilot = self.write("pilot.csv", PILOT, REQUIRED_COLUMNS)
        batch = self.write("old.csv", old, ANNOTATION_COLUMNS + ["permission_status"])
        self.assertEqual(self.run_main(pilot, batch)[0], 1)  # the duplicate is still found

    def run_main(self, *paths):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = audit.main([str(p) for p in paths])
        return code, out.getvalue() + err.getvalue()

    def pairs(self, batch_rows, pilot_rows=PILOT):
        return audit.find_cross_duplicates({p.name: audit.load_batch(p) for p in self.files(batch_rows, pilot_rows)})

    def test_exact_duplicate(self):
        [p] = self.pairs([("B-1", PILOT[0][1], "en", "", "pending")])
        self.assertEqual((p["id_a"], p["id_b"], p["match"], p["language"], p["label"], p["resolved"]),
                         ("P-1", "B-1", "exact", "same", "unavailable", False))

    def test_case_and_whitespace_normalised_duplicate(self):
        variant = "  SYNTHETIC:  the delivery\nwas LATE again "
        [p] = self.pairs([("B-1", variant, "en", "negative", "pending")])
        self.assertEqual((p["match"], p["label"]), ("normalised", "same"))

    def test_different_comments_pass(self):
        pilot, batch = self.files([("B-1", "Synthetic: a completely different comment", "en", "", "pending")])
        self.assertEqual(self.run_main(pilot, batch)[0], 0)

    def test_same_text_conflicting_label_and_language(self):
        [p] = self.pairs([("B-1", PILOT[1][1], "ru", "negative", "pending")])
        self.assertEqual((p["language"], p["label"]), ("different", "different"))

    def test_multiple_duplicates_reported_by_id_only(self):
        pilot, batch = self.files([("B-1", PILOT[0][1], "en", "", "pending"),
                                   ("B-2", PILOT[2][1].upper(), "en", "", "pending"),
                                   ("B-3", "Synthetic: unrelated", "en", "", "pending")])
        code, out = self.run_main(pilot, batch)
        self.assertEqual(code, 1)
        self.assertIn("Duplicate candidates: 2 (exact 1, normalised only 1; resolved 0)", out)
        self.assertIn("P-1 <-> B-1", out)
        self.assertIn("P-3 <-> B-2", out)
        for _, text, _, _ in PILOT:
            self.assertNotIn(text, out)  # never prints comment text

    def test_guard_blocks_unresolved_and_accepts_rejected_copy(self):
        dup = [("B-1", PILOT[0][1], "en", "", "pending")]
        self.assertEqual(self.run_main(*self.files(dup))[0], 1)
        batches = {p.name: audit.load_batch(p) for p in self.files(dup)}
        self.assertEqual(len(audit.cross_batch_problems(batches)), 1)
        resolved = [("B-1", PILOT[0][1], "en", "", "rejected")]  # a reviewer's decision, not automatic
        code, out = self.run_main(*self.files(resolved))
        self.assertEqual(code, 0, out)
        self.assertIn("resolved 1", out)

    def test_shared_comment_id_blocks(self):
        code, out = self.run_main(*self.files([("P-1", "Synthetic: other text", "en", "", "pending")]))
        self.assertEqual(code, 1)
        self.assertIn("comment_id(s) in both", out)

    def test_source_files_unchanged(self):
        paths = self.files([("B-1", PILOT[0][1], "en", "", "pending")])
        before = [p.read_bytes() for p in paths]
        self.run_main(*paths)
        self.assertEqual([p.read_bytes() for p in paths], before)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["batch.csv", "pilot.csv"])

    def test_missing_malformed_or_unexpected_input_exit_2(self):
        pilot, batch = self.files([("B-1", "Synthetic: x", "en", "", "pending")])
        extra = self.write("extra.csv", [r + ("x",) for r in PILOT], REQUIRED_COLUMNS + ["source"])
        ragged = self.dir / "ragged.csv"
        ragged.write_text("comment_id,text,language,sentiment\nP-1,a,en,negative,EXTRA\n", encoding="utf-8")
        empty = self.write("empty.csv", [], REQUIRED_COLUMNS)
        bad_utf8 = self.dir / "bad.csv"
        bad_utf8.write_bytes(b"comment_id,text,language,sentiment\nP-1,\xff,en,negative\n")
        for bad in (self.dir / "missing.csv", extra, ragged, empty, bad_utf8):
            with self.subTest(bad.name):
                self.assertEqual(self.run_main(pilot, bad)[0], 2)
        with self.assertRaises(SystemExit):  # one file, or the same file twice
            self.run_main(pilot)
        with self.assertRaises(SystemExit):
            self.run_main(pilot, pilot)


class CombinedDatasetBlockedTests(unittest.TestCase):
    """A file holding both copies is refused everywhere a dataset is trained, split or exported."""

    def test_combined_canonical_file_refused(self):
        rows = list(PILOT) + [("B-1", "  " + PILOT[0][1].upper(), "en", "negative"),
                              ("P-4", "Synthetic: mixed but fine", "en", "mixed")]
        combined = pd.DataFrame(rows, columns=REQUIRED_COLUMNS)
        self.assertTrue(any("Duplicate text" in e for e in validate(combined)[0]))
        with self.assertRaises(SplitError):
            split_dataset(combined)
        with self.assertRaisesRegex(RuntimeError, "Training is temporarily blocked"):  # refused for any data
            TfidfBaseline.train(combined)

    def test_combined_annotation_file_flags_both_copies(self):
        df = pd.DataFrame(annotation_rows([("P-1", PILOT[0][1], "en", "", "pending"),
                                           ("B-1", PILOT[0][1].upper(), "en", "", "pending")]))
        dup = {i["record"] for i in assess(df)[1] if "duplicate text" in i["problem"]}
        self.assertEqual(dup, {"P-1", "B-1"})


if __name__ == "__main__":
    unittest.main()
