"""Tests for the Twitter/X batch importer. SYNTHETIC text, IDs and links only."""

import contextlib
import csv
import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.app.services.annotation import ANNOTATION_COLUMNS, progress
from backend.tests.isolation import TEMPLATE, isolated
from backend.tests.registry_sandbox import data_dir
from scripts import import_twitter_batch as imp
from scripts.import_twitter_reviews import ID_PREFIX as PILOT_PREFIX
from scripts.validate_dataset import load_dataset

PRODUCTION_PREFIX = imp.ID_PREFIX  # read before it is patched
PREFIX_SHA256 = "1ed4649e0aca36cca6dd7f0ce0874cc22b3c646eb00d50d4e1dceae8a7f5b264"
USER, LINK = "synthetic_user", "https://x.com/synthetic_user/status/0000000000"

# (#, Language, Sentiment, text, Date): quoted commas/quotes, newline, Unicode, edge spaces, '='
ROWS = [
    ("1", "English", "positive", 'Synthetic: great, fast, "cheap" service', "2026-10-01"),
    ("2", "Spanish", "Negative", "Sintético: el envío llegó tarde 😞", "2026-10-02"),
    ("3", "HINDI", "mixed", "सिंथेटिक: उत्पाद अच्छा है, पर डिलीवरी धीमी थी", "2026-10-03"),
    ("4", " russian ", " NEUTRAL ", "  Синтетика: строка один\nстрока два  ", "2026-10-04"),
    ("5", "english", "Negative", "=Synthetic text that looks like a formula", "2026-10-05"),
]


def setUpModule():
    unittest.enterModuleContext(isolated())
    unittest.enterModuleContext(mock.patch.object(imp, "ID_PREFIX", "SYNTEST-BATCH"))


def source_csv(rows=ROWS, header=imp.SOURCE_COLUMNS, link=LINK, raw=None):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(header)
    for n, lang, label, text, day in rows:
        w.writerow([n, lang, label, text, USER, day, link])
    return b"\xef\xbb\xbf" + (raw if raw is not None else buf.getvalue()).encode("utf-8")


class BatchImportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=data_dir(), prefix="_test_")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.out = self.tmp / "annotations" / "batch.csv"

    def run_main(self, data=None, src=None, out=None):
        if src is None:
            src = self.tmp / "source.csv"
            src.write_bytes(data if data is not None else source_csv())
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = imp.main([str(src), str(out or self.out)])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_maps_values_and_preserves_text_exactly(self):
        df, errors = imp.convert(self._write(source_csv()))
        self.assertEqual(errors, [])
        self.assertEqual(list(df.columns), ANNOTATION_COLUMNS)
        self.assertEqual(list(df["comment_id"]), [f"SYNTEST-BATCH-00{i}" for i in range(1, 6)])
        self.assertEqual(list(df["language"]), ["en", "es", "hi", "ru", "en"])
        self.assertEqual([n.rsplit(": ", 1)[1] for n in df["notes"]],
                         ["positive", "negative", "mixed", "neutral", "negative"])
        self.assertEqual(list(df["text"]), [r[3] for r in ROWS])

    def test_import_writes_pending_records_with_safe_provenance(self):
        src = self._write(source_csv())
        before = src.read_bytes()
        code, out, err = self.run_main(src=src)
        self.assertEqual(code, 0, err)
        self.assertIn("Records: 5", out)
        for _, _, _, text, _ in ROWS:  # console never shows text, usernames or links
            self.assertNotIn(text.strip()[:12], out + err)
        self.assertNotIn(USER, out + err)
        self.assertEqual(src.read_bytes(), before)
        self.assertEqual([p.name for p in self.out.parent.iterdir()], ["batch.csv"])  # no temp leftovers

        self.assertEqual(self.out.read_text(encoding="utf-8").splitlines()[0], self._template_header())
        self.assertNotIn(USER, self.out.read_text(encoding="utf-8"))  # Posted by and link username dropped
        df = load_dataset(self.out)
        self.assertEqual(list(df["text"]), [r[3] for r in ROWS])
        self.assertEqual(list(df["collection_date"]), [r[4] for r in ROWS])
        self.assertEqual(set(df["source_reference"]), {"https://x.com/i/status/0000000000"})
        for col, value in imp.PROVENANCE.items():
            self.assertEqual(set(df[col]), {value})
        self.assertEqual(set(df["review_status"]), {"pending"})
        for col in ("annotator_1", "label_1", "annotator_2", "label_2", "uncertain",
                    "adjudicator", "adjudicated_label"):
            self.assertEqual(set(df[col]), {""}, col)
        self.assertTrue(all("unverified, not an annotation" in n and n.startswith(f"source #{i}; ")
                            for i, n in enumerate(df["notes"], 1)))
        report = progress(df)["totals"]  # the workflow sees them as pending, never approved
        self.assertEqual((report["pending_review"], report["approved"], report["annotated"],
                          report["records_with_problems"]), (5, 0, 0, 0))

    def test_ids_never_collide_with_pilot(self):
        df, _ = imp.convert(self._write(source_csv()))
        self.assertTrue(df["comment_id"].is_unique)
        self.assertFalse(df["comment_id"].str.match(r"SYNTEST-PILOT-\d").any())
        # The same rule for the production prefixes, without printing either.
        self.assertEqual(hashlib.sha256(PRODUCTION_PREFIX.encode()).hexdigest(), PREFIX_SHA256)
        self.assertFalse(f"{PRODUCTION_PREFIX}-".startswith(f"{PILOT_PREFIX}-"))

    def test_invalid_or_non_post_link_left_blank(self):
        for link in ("", "https://example.invalid/x", "https://x.com/synthetic_user"):
            with self.subTest(link=link):
                df, errors = imp.convert(self._write(source_csv(link=link)))
                self.assertEqual(errors, [])
                self.assertEqual(set(df["source_reference"]), {""})

    def test_invalid_sources_rejected_and_nothing_written(self):
        r = ROWS[0]
        cases = {
            "missing column": dict(header=imp.SOURCE_COLUMNS[:-1]),
            "unsupported language": dict(rows=[(r[0], "French") + r[2:]]),
            "missing language": dict(rows=[(r[0], "") + r[2:]]),
            "unsupported sentiment": dict(rows=[r[:2] + ("Sarcastic",) + r[3:]]),
            "missing sentiment": dict(rows=[r[:2] + ("",) + r[3:]]),
            "empty text": dict(rows=[r[:3] + ("   ",) + r[4:]]),
            "bad id": dict(rows=[("x",) + r[1:]]),
            "ambiguous date": dict(rows=[r[:4] + ("03/04/2026",)]),
            "impossible date": dict(rows=[r[:4] + ("2026-02-30",)]),
            "missing date": dict(rows=[r[:4] + ("",)]),
            "future date": dict(rows=[r[:4] + ("2999-01-01",)]),
            "duplicate id": dict(rows=[r, ("01",) + ROWS[1][1:]]),
            "duplicate text": dict(rows=[r, ("2",) + r[1:]]),
            "duplicate text after case/space": dict(rows=[r, ("2",) + r[1:3] + ("  " + r[3].upper(),) + r[4:]]),
            "short row": dict(raw=",".join(imp.SOURCE_COLUMNS) + "\r\n1,English,positive\r\n"),
            "long row": dict(raw=",".join(imp.SOURCE_COLUMNS) + "\r\n1,English,positive,a,b,2026-10-01,c,EXTRA\r\n"),
            "no records": dict(rows=[]),
        }
        for name, kwargs in cases.items():
            with self.subTest(name):
                code, out, err = self.run_main(source_csv(**kwargs))
                self.assertEqual(code, 1, out + err)
                self.assertIn("nothing written", err)
                self.assertFalse(self.out.exists())

    def test_existing_destination_is_not_overwritten(self):
        self.out.parent.mkdir()
        self.out.write_text("keep me", encoding="utf-8")
        code, _, err = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("already exists", err)
        self.assertEqual(self.out.read_text(encoding="utf-8"), "keep me")

    def test_destination_outside_data_refused(self):
        dest = data_dir() / "samples" / "_batch_test.csv"
        self.assertEqual(self.run_main(out=dest)[0], 1)
        self.assertFalse(dest.exists())

    def test_publish_failure_leaves_nothing_behind(self):
        real_load = load_dataset
        cases = {  # failure at the final link, and a read-back that differs from what was written
            "link fails": ("scripts.export_annotations.os.link", OSError("no hard links")),
            "read-back differs": ("scripts.export_annotations.load_dataset", lambda p: real_load(p).iloc[:1]),
        }
        for name, (target, effect) in cases.items():
            with self.subTest(name), mock.patch(target, side_effect=effect):
                code, _, err = self.run_main()
                self.assertEqual(code, 1)
                self.assertIn("no output file created", err)
                self.assertEqual(list(self.out.parent.iterdir()), [])  # temp file removed too

    def test_unreadable_sources_exit_2(self):
        self.assertEqual(self.run_main(b"#,Lang\xffuage\r\n")[0], 2)
        self.assertEqual(self.run_main(source_csv(raw=",".join(imp.SOURCE_COLUMNS) + '\r\n1,"English\r\n'))[0], 2)
        self.assertEqual(self.run_main(src=self.tmp / "missing.csv")[0], 2)

    def _write(self, data):
        src = self.tmp / "source.csv"
        src.write_bytes(data)
        return src

    @staticmethod
    def _template_header():
        return (data_dir().parent / "docs" / "templates" / TEMPLATE).read_text(encoding="utf-8").splitlines()[0]


if __name__ == "__main__":
    unittest.main()
