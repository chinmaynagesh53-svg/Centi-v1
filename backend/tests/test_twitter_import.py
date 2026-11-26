"""Twitter/X pilot importer tests. Synthetic rows only; never the real review file."""

import contextlib
import csv
import hashlib
import io
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from backend.tests.isolation import isolated
from backend.tests.registry_sandbox import data_dir
from scripts import import_twitter_reviews
from scripts.import_twitter_reviews import SOURCE_COLUMNS, convert, main
from scripts.validate_dataset import load_dataset


ROWS = [  # (#, Language, Review, Sentiment): quoted commas, quotes, newline, Unicode, spaces
    ("1", "English", "Synthetic: great, fast, \"cheap\" service", "Positive"),
    ("2", "Spanish", "Sintético: el envío llegó tarde 😞", "Negative"),
    ("3", "Hindi", "सिंथेटिक: उत्पाद अच्छा है, पर डिलीवरी धीमी थी", "Mixed"),
    ("4", "english", "  Synthetic: line one\nline two  ", " NEGATIVE "),
]


PRODUCTION_PREFIX = import_twitter_reviews.ID_PREFIX  # read before it is patched
PREFIX_SHA256 = "42612d4d68371e89ca9e6499b2b59f498748126ebbedb1b1ed66ab87fee07801"


def setUpModule():
    unittest.enterModuleContext(isolated())
    unittest.enterModuleContext(mock.patch.object(import_twitter_reviews, "ID_PREFIX", "SYNTEST-PILOT"))


def source_csv(rows=ROWS, header=SOURCE_COLUMNS, bom=True, raw=None):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(header)
    for n, lang, text, label in rows:
        w.writerow([n, lang, text, "Synthetic product", label, "@synthetic", "https://example.invalid"])
    body = raw if raw is not None else buf.getvalue()
    return (b"\xef\xbb\xbf" if bom else b"") + body.encode("utf-8")


class ImportTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=data_dir(), prefix="_test_")
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.out = self.tmp / "out" / "pilot.csv"

    def write(self, data):
        src = self.tmp / "source.csv"
        src.write_bytes(data)
        return src

    def run_script(self, src, out=None):
        stdout, stderr = io.StringIO(), io.StringIO()  # in-process, so the sandbox's synthetic registry applies
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main([str(src), str(out or self.out)])
        return types.SimpleNamespace(returncode=code, stdout=stdout.getvalue(), stderr=stderr.getvalue())

    def test_maps_columns_and_preserves_text_exactly(self):
        self.assertEqual(hashlib.sha256(PRODUCTION_PREFIX.encode()).hexdigest(), PREFIX_SHA256)
        for bom in (True, False):
            with self.subTest(bom=bom):
                df, errors = convert(self.write(source_csv(bom=bom)))
                self.assertEqual(errors, [])
                self.assertEqual(list(df["comment_id"]), ["SYNTEST-PILOT-001", "SYNTEST-PILOT-002", "SYNTEST-PILOT-003", "SYNTEST-PILOT-004"])
                self.assertEqual(list(df["language"]), ["en", "es", "hi", "en"])
                self.assertEqual(list(df["sentiment"]), ["positive", "negative", "mixed", "negative"])
                self.assertEqual(list(df["text"]), [r[2] for r in ROWS])

    def test_import_writes_canonical_file_without_printing_text(self):
        src = self.write(source_csv())
        before = src.read_bytes()
        r = self.run_script(src)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Records: 4", r.stdout)
        self.assertIn("en=2", r.stdout)
        self.assertIn("Sentiment label(s) with no records: ['neutral']", r.stdout)
        self.assertIn("Language 'ru' has no records", r.stdout)
        for _, _, text, _ in ROWS:
            self.assertNotIn(text.strip()[:15], r.stdout + r.stderr)
        out = load_dataset(self.out)
        self.assertEqual(list(out.columns), ["comment_id", "text", "language", "sentiment"])
        self.assertEqual(list(out["text"]), [r[2] for r in ROWS])
        self.assertEqual(src.read_bytes(), before)  # source untouched
        self.assertEqual([p.name for p in self.out.parent.iterdir()], ["pilot.csv"])  # no temp leftovers

    def test_existing_destination_is_not_overwritten(self):
        self.out.parent.mkdir()
        self.out.write_text("keep me", encoding="utf-8")
        r = self.run_script(self.write(source_csv()))
        self.assertEqual(r.returncode, 1)
        self.assertIn("already exists", r.stderr)
        self.assertEqual(self.out.read_text(encoding="utf-8"), "keep me")

    def test_destination_outside_data_refused(self):
        r = self.run_script(self.write(source_csv()), data_dir() / "samples" / "x.csv")
        self.assertEqual(r.returncode, 1)
        self.assertFalse((data_dir() / "samples" / "x.csv").exists())

    def test_invalid_sources_rejected_and_nothing_written(self):
        cases = {
            "missing column": dict(header=SOURCE_COLUMNS[:-1]),
            "duplicate id": dict(rows=ROWS[:1] + [("01",) + ROWS[1][1:]]),
            "bad id": dict(rows=[("x",) + ROWS[0][1:]]),
            "unsupported language": dict(rows=[(ROWS[0][0], "French") + ROWS[0][2:]]),
            "missing language": dict(rows=[(ROWS[0][0], "") + ROWS[0][2:]]),
            "unsupported sentiment": dict(rows=[ROWS[0][:3] + ("Sarcastic",)]),
            "missing sentiment": dict(rows=[ROWS[0][:3] + ("",)]),
            "empty text": dict(rows=[ROWS[0][:2] + ("   ",) + ROWS[0][3:]]),
            "duplicate text": dict(rows=[ROWS[0], ("2",) + ROWS[0][1:]]),
            "short row": dict(raw=",".join(SOURCE_COLUMNS) + "\r\n1,English,Synthetic text\r\n"),
            "long row": dict(raw=",".join(SOURCE_COLUMNS) + "\r\n1,English,a,b,Positive,c,d,EXTRA\r\n"),
        }
        for name, kwargs in cases.items():
            with self.subTest(name):
                r = self.run_script(self.write(source_csv(**kwargs)))
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn("nothing written", r.stderr)
                self.assertFalse(self.out.exists())

    def test_unreadable_sources_exit_2(self):
        for name, data in {"not utf-8": b"#,Lang\xffuage\r\n",
                           "broken quoting": source_csv(raw=",".join(SOURCE_COLUMNS) + '\r\n1,"English\r\n')}.items():
            with self.subTest(name):
                self.assertEqual(self.run_script(self.write(data)).returncode, 2)
        self.assertEqual(self.run_script(self.tmp / "missing.csv").returncode, 2)


if __name__ == "__main__":
    unittest.main()
