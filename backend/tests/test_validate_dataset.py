"""Tests for scripts/validate_dataset.py. Run: python -m unittest discover backend/tests"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "validate_dataset.py"
SMOKE = ROOT / "data" / "samples" / "smoke_test.csv"

HEADER = "comment_id,text,language,sentiment\n"
GOOD_ROWS = [
    'a1,"Great product, works well.",en,positive\n',
    'a2,"Broke after a day.",en,negative\n',
    'a3,"It arrived on Monday.",en,neutral\n',
    'a4,"Nice design, but too slow.",en,mixed\n',
]


def run(path: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(path)],
        capture_output=True, text=True, encoding="utf-8",
    )


class ValidateDatasetTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, content: str) -> Path:
        path = self.tmp / "data.csv"
        path.write_text(content, encoding="utf-8")
        return path

    def assert_fails(self, content: str, expected: str):
        result = run(self.write(content))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(expected, result.stdout)
        self.assertIn("RESULT: FAILED", result.stdout)

    def test_smoke_dataset_passes(self):
        import pandas as pd

        df = pd.read_csv(SMOKE, dtype=str, encoding="utf-8")
        self.assertEqual(len(df), 16)
        self.assertEqual(list(df.columns), ["comment_id", "text", "language", "sentiment"])
        per_lang = df.groupby("language")["sentiment"].apply(set)
        self.assertEqual(set(per_lang.index), {"en", "hi", "es", "ru"})
        for labels in per_lang:
            self.assertEqual(labels, {"positive", "negative", "neutral", "mixed"})

        result = run(SMOKE)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Total records: 16", result.stdout)
        self.assertIn("Errors (0)", result.stdout)
        self.assertIn("RESULT: PASSED", result.stdout)

    def test_valid_minimal_file_passes(self):
        self.assertEqual(run(self.write(HEADER + "".join(GOOD_ROWS))).returncode, 0)

    def test_invalid_sentiment_label(self):
        self.assert_fails(HEADER + "".join(GOOD_ROWS) + 'a5,"Fine.",en,happy\n', "Invalid sentiment label(s) ['happy']")

    def test_uppercase_label_is_invalid(self):
        self.assert_fails(HEADER + "".join(GOOD_ROWS) + 'a5,"Fine.",en,Positive\n', "Invalid sentiment label(s)")

    def test_unsupported_language(self):
        self.assert_fails(HEADER + "".join(GOOD_ROWS) + 'a5,"Très bien.",fr,positive\n', "Unsupported language code(s) ['fr']")

    def test_missing_required_column(self):
        self.assert_fails('comment_id,text,sentiment\na1,"Good.",positive\n', "Missing required column(s): language")

    def test_duplicate_comment_id(self):
        self.assert_fails(HEADER + "".join(GOOD_ROWS) + 'a1,"Another comment.",en,neutral\n', "Duplicate comment_id(s) ['a1']")

    def test_empty_comment(self):
        self.assert_fails(HEADER + "".join(GOOD_ROWS) + 'a5,"",en,neutral\n', "Missing text at CSV line(s): 6")

    def test_whitespace_only_comment(self):
        self.assert_fails(HEADER + "".join(GOOD_ROWS) + 'a5,"   ",en,neutral\n', "Whitespace-only text at CSV line(s): 6")

    def test_duplicate_text_ignores_case_and_spacing(self):
        self.assert_fails(HEADER + "".join(GOOD_ROWS) + 'a5,"great  PRODUCT, works well.",en,positive\n', "Duplicate text")

    def test_duplicate_text_ignores_unicode_form(self):
        # Composed vs decomposed accents (Spanish) and Devanagari nukta (Hindi) look identical.
        for a, b, lang in (("Envío rápido.", "Envío rápido.", "es"),
                           ("क़िला", "क़िला", "hi")):
            self.assertNotEqual(a, b)
            self.assert_fails(HEADER + "".join(GOOD_ROWS) + f'a5,"{a}",{lang},positive\na6,"{b}",{lang},positive\n',
                              "Duplicate text")

    def test_similar_but_different_texts_are_not_duplicates(self):
        rows = 'a5,"Envío rápido.",es,positive\na6,"Envío rápido!",es,positive\n'
        self.assertEqual(run(self.write(HEADER + "".join(GOOD_ROWS) + rows)).returncode, 0)

    def test_missing_value_and_short_row(self):
        self.assert_fails(HEADER + "".join(GOOD_ROWS) + 'a5,"Okay.",en\n', "Missing sentiment at CSV line(s): 6")

    def test_text_na_is_kept_as_text(self):
        # "NA" is a real comment, not a missing value.
        self.assertEqual(run(self.write(HEADER + "".join(GOOD_ROWS) + 'a5,NA,en,neutral\n')).returncode, 0)

    def test_missing_file(self):
        result = run(self.tmp / "nope.csv")
        self.assertEqual(result.returncode, 2)
        self.assertIn("File not found", result.stderr)

    def test_empty_file(self):
        result = run(self.write(""))
        self.assertEqual(result.returncode, 2)
        self.assertIn("File is empty", result.stderr)

    def test_non_utf8_file(self):
        path = self.tmp / "latin1.csv"
        path.write_bytes((HEADER + 'a1,"Muy bien, años",es,positive\n').encode("latin-1"))
        result = run(path)
        self.assertEqual(result.returncode, 2)
        self.assertIn("not valid UTF-8", result.stderr)

    def test_extra_fields_on_every_row_is_malformed(self):
        # pandas would otherwise shift the columns silently and the file would "pass".
        result = run(self.write(HEADER + 'a1,"One.",en,positive,extra\n'))
        self.assertEqual(result.returncode, 2)
        self.assertIn("Malformed CSV", result.stderr)

    def test_no_argument_shows_usage(self):
        result = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage:", result.stderr)


if __name__ == "__main__":
    unittest.main()
