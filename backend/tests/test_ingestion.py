"""CSV ingestion tests. Run from the repo root: python -m unittest discover backend/tests"""

import tempfile
import unittest
from pathlib import Path

from backend.app.services.ingestion import ACCEPTED_LANGUAGES, IngestionError, ingest_csv

ROOT = Path(__file__).resolve().parents[2]
SMOKE = ROOT / "data" / "samples" / "smoke_test.csv"
HEADER = "comment_id,text,language\n"


class IngestionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, content: str, name: str = "in.csv") -> Path:
        path = self.tmp / name
        path.write_text(content, encoding="utf-8")
        return path

    def test_valid_smoke_csv(self):
        df = ingest_csv(SMOKE)
        self.assertEqual(len(df), 16)
        self.assertTrue((df["processing_error"] == "").all())
        self.assertEqual(df["comment_id"].iloc[0], "en_001")
        self.assertIn("sentiment", df.columns)  # extra source columns are kept

    def test_multilingual_text_preserved_exactly(self):
        texts = ["यह किताब बहुत रोचक है।", "Отличный сервис, курьер приехал.", '¡Volveré, "sin duda"!']
        body = "".join(f'c{i},"{t.replace(chr(34), chr(34) * 2)}",{lang}\n'
                       for i, (t, lang) in enumerate(zip(texts, ["hi", "ru", "es"])))
        df = ingest_csv(self.write(HEADER + body))
        self.assertEqual(df["text"].tolist(), texts)

    def test_missing_required_column(self):
        with self.assertRaisesRegex(IngestionError, "Missing required column.*language"):
            ingest_csv(self.write('comment_id,text\nc1,"Good."\n'))

    def test_custom_text_column(self):
        df = ingest_csv(self.write('comment,language\n"Good.",en\n'), text_column="comment")
        self.assertEqual(df["processing_error"].iloc[0], "")
        with self.assertRaisesRegex(IngestionError, "text"):
            ingest_csv(self.write('comment,language\n"Good.",en\n', "b.csv"))

    def test_empty_and_whitespace_comments_kept_and_flagged(self):
        df = ingest_csv(self.write(HEADER + 'c1,"Fine.",en\nc2,"",en\nc3,"   ",en\n'))
        self.assertEqual(len(df), 3)
        self.assertEqual(df["processing_error"].tolist(), ["", "empty text", "empty text"])

    def test_unsupported_and_missing_language(self):
        df = ingest_csv(self.write(HEADER + 'c1,"Très bien.",fr\nc2,"Good.",\nc3,"Good one.",EN\n'))
        self.assertEqual(df["processing_error"].tolist(),
                         ["unsupported language", "missing language", "unsupported language"])

    def test_accepted_languages_default_and_app_narrowing(self):
        path = self.write(HEADER + 'c1,"Good.",en\nc2,"Bueno.",es\nc3,"Achha.",hi\n')
        self.assertEqual(ingest_csv(path)["processing_error"].tolist(), ["", "", ""])  # CLI default: unchanged
        token = ACCEPTED_LANGUAGES.set(("en",))
        try:
            df = ingest_csv(path)
        finally:
            ACCEPTED_LANGUAGES.reset(token)
        self.assertEqual(df["processing_error"].tolist(), ["", "unsupported language", "unsupported language"])
        self.assertEqual(df["text"].tolist(), ["Good.", "Bueno.", "Achha."])  # rows kept, not dropped
        self.assertEqual(ingest_csv(path)["processing_error"].tolist(), ["", "", ""])  # reset restores default

    def test_duplicate_and_missing_ids(self):
        df = ingest_csv(self.write(HEADER + 'c1,"One.",en\nc1,"Two.",en\n,"Three.",en\n'))
        self.assertEqual(df["processing_error"].tolist(),
                         ["duplicate comment_id", "duplicate comment_id", "missing comment_id"])

    def test_ids_differing_only_by_spaces_are_duplicates(self):
        df = ingest_csv(self.write(HEADER + 'c1,"One.",en\n c1 ,"Two.",en\nc2,"Three.",en\n'))
        self.assertEqual(df["processing_error"].tolist(), ["duplicate comment_id", "duplicate comment_id", ""])
        self.assertEqual(df["comment_id"].tolist(), ["c1", " c1 ", "c2"])  # original values kept

    def test_repeated_column_name_rejected(self):
        with self.assertRaisesRegex(IngestionError, r"Repeated column name.*'text'"):
            ingest_csv(self.write('comment_id,text,text,language\nc1,"a","b",en\n'))

    def test_ids_assigned_from_line_numbers_when_absent(self):
        df = ingest_csv(self.write('text,language\n"One.",en\n"Two.",es\n'))
        self.assertEqual(df["comment_id"].tolist(), ["row_2", "row_3"])
        self.assertEqual(list(df.columns), ["comment_id", "text", "language", "processing_error"])

    def test_malformed_csv(self):
        with self.assertRaisesRegex(IngestionError, "Malformed CSV"):
            ingest_csv(self.write(HEADER + 'c1,"One.",en,extra,fields\n'))

    def test_non_utf8(self):
        path = self.tmp / "latin1.csv"
        path.write_bytes((HEADER + 'c1,"años",es\n').encode("latin-1"))
        with self.assertRaisesRegex(IngestionError, "not valid UTF-8"):
            ingest_csv(path)

    def test_rejects_non_csv_empty_and_missing_files(self):
        with self.assertRaisesRegex(IngestionError, "Only .csv"):
            ingest_csv(self.write(HEADER, "in.txt"))
        with self.assertRaisesRegex(IngestionError, "no records"):
            ingest_csv(self.write(HEADER))
        with self.assertRaisesRegex(IngestionError, "not found"):
            ingest_csv(self.tmp / "nope.csv")

    def test_rejects_input_with_output_column_names(self):
        with self.assertRaisesRegex(IngestionError, "overall_sentiment"):
            ingest_csv(self.write('text,language,overall_sentiment\n"One.",en,positive\n'))


if __name__ == "__main__":
    unittest.main()
