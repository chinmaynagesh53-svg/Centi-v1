"""scripts/stage_eval_source.py: evaluation source CSV -> master record file v3 plus staging log. Synthetic only."""

import csv
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from backend.tests.registry_sandbox import consumed, inactive, sandbox
from backend.tests.test_annotation import data_tempdir, run_script
from backend.tests.test_master_v3_conversion import sdr
from scripts.convert_master_v3 import MASTER_V3_COLUMNS
from scripts.dataset_manifest import text_sha256
from scripts import stage_eval_source
from scripts.stage_eval_source import LOG_COLUMNS
from scripts.validate_dataset import load_dataset

TEXTS = ["Synthetic staged comment one.", "  Synthetic, \"quoted\"\nsecond line  ", "Synthetic staged comment three."]
NOTICE_LINE = "Usage terms recorded in SDR-SYN-01; this is not a claim of permission."


def setUpModule():
    unittest.enterModuleContext(sandbox())


class StageTests(unittest.TestCase):
    def setUp(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.sdr_dir = self.dir / "sources"
        self.sdr_dir.mkdir()
        (self.sdr_dir / "SDR-SYN-01.md").write_text(sdr(), encoding="utf-8")
        self.log = self.dir / "staging_log.csv"
        self.out = self.dir / "master_a.csv"

    def write_source(self, rows, name="source.csv", header=("Text", "Posted", "Label", "Handle")):
        path = self.dir / name
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)
        return path

    def default_rows(self, labels=("SYN-LABEL-A",) * 3, dates=("2024-01-02", "", "2025-06-30")):
        return [(t, d, lab, "synthetic_handle") for t, d, lab in zip(TEXTS, dates, labels)]

    def stage(self, source, out=None, prefix="SYNA", extra=(), dates=True, label=True):
        args = [source, out or self.out, "--log", self.log, "--sdr-id", "SDR-SYN-01", "--batch-prefix", prefix,
                "--source-platform", "synthetic export", "--text-column", "Text",
                "--original-collection-date", "unknown", "--acquisition-date", "2026-11-01",
                "--sdr-dir", self.sdr_dir, *(["--post-date-column", "Posted"] if dates else []),
                *(["--label-column", "Label"] if label else []), *extra]
        return run_script("stage_eval_source.py", *args)

    def assert_refused(self, r, code=1, out=None):
        self.assertEqual(r.returncode, code, r.stderr)
        self.assertFalse((out or self.out).exists())
        self.assertNotIn("Synthetic", r.stdout + r.stderr)

    def read_log(self):
        with open(self.log, encoding="utf-8", newline="") as f:
            return list(csv.reader(f))

    def test_happy_path(self):
        src = self.write_source(self.default_rows())
        sha = text_sha256(src.read_bytes().decode("utf-8"))
        r = self.stage(src)
        self.assertEqual(r.returncode, 0, r.stderr)
        m = load_dataset(self.out)
        self.assertEqual(list(m.columns), MASTER_V3_COLUMNS)
        self.assertEqual(list(m["record_id"]), ["SYNA-000001", "SYNA-000002", "SYNA-000003"])
        self.assertEqual(list(m["comment_text"]), TEXTS)  # byte-exact, incl. spaces, quotes, newline
        self.assertEqual(list(m["text_sha256"]), [text_sha256(t) for t in TEXTS])
        self.assertEqual(list(m["source_reference"]), [f"{sha[:12]}:{i}" for i in (1, 2, 3)])
        self.assertEqual(list(m["collection_date"]), ["2024-01-02", "unknown", "2025-06-30"])
        row = m.iloc[0]
        expect = {"language": "en", "source_decision_record_id": "SDR-SYN-01", "source_platform": "synthetic export",
                  "original_collection_date": "unknown", "acquisition_date": "2026-11-01",
                  "source_sentiment_label": "SYN-LABEL-A", "duplicate_screen_status": "pending",
                  "privacy_review_status": "pending", "inclusion_status": "pending"}
        for col in set(MASTER_V3_COLUMNS) - {"record_id", "comment_text", "text_sha256", "collection_date",
                                             "source_reference"}:
            self.assertEqual(row[col], expect.get(col, ""), col)
        self.assertNotIn("synthetic_handle", self.out.read_text(encoding="utf-8"))
        log = self.read_log()
        self.assertEqual(log[0], LOG_COLUMNS)
        self.assertEqual(log[1][:6], ["1", "SYNA", "SDR-SYN-01", sha, "3", f"{self.dir.name}/master_a.csv"])
        self.assertEqual(log[1][7:], ["Text", "Posted", "Label"])
        for line in ("Rows staged: 3", "Post dates unknown: 1", "Staging log position: 1",
                     "Data use (project data collected so far)", NOTICE_LINE):
            self.assertIn(line, r.stdout)
        self.assertNotIn("SYNA-0", r.stdout + r.stderr)
        self.assertNotIn("SYN-LABEL", r.stdout + r.stderr)
        self.assertNotIn("Synthetic", r.stdout + r.stderr)

    def test_no_date_or_label_columns(self):
        r = self.stage(self.write_source(self.default_rows()), dates=False, label=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        m = load_dataset(self.out)
        self.assertEqual(set(m["collection_date"]), {"unknown"})
        self.assertEqual(set(m["source_sentiment_label"]), {""})
        self.assertEqual(self.read_log()[1][8:], ["", ""])

    def test_second_source_appends_and_order_key(self):
        self.assertEqual(self.stage(self.write_source(self.default_rows())).returncode, 0)
        before = self.log.read_bytes()
        src_b = self.write_source([("Synthetic other source text.", "", "x", "h")], name="b.csv")
        r = self.stage(src_b, out=self.dir / "master_b.csv", prefix="SYNB")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Staging log position: 2", r.stdout)
        self.assertTrue(self.log.read_bytes().startswith(before))  # append-only
        log = self.read_log()
        self.assertEqual([row[:2] for row in log[1:]], [["1", "SYNA"], ["2", "SYNB"]])
        # Collection-order key = (log position, source row): every A row before every B row.
        keys = []
        for pos, prefix, master in ((int(row[0]), row[1], row[5]) for row in log[1:]):
            for rid in load_dataset(self.dir.parent / master)["record_id"]:
                keys.append((pos, int(rid.removeprefix(prefix + "-"))))
        self.assertEqual(keys, [(1, 1), (1, 2), (1, 3), (2, 1)])

    def test_same_source_or_prefix_refused(self):
        src = self.write_source(self.default_rows())
        self.assertEqual(self.stage(src).returncode, 0)
        before = self.log.read_bytes()
        self.assert_refused(self.stage(src, out=self.dir / "m2.csv", prefix="SYNB"), out=self.dir / "m2.csv")
        other = self.write_source([("Synthetic different text.", "", "", "")], name="c.csv")
        self.assert_refused(self.stage(other, out=self.dir / "m3.csv"), out=self.dir / "m3.csv")
        self.assertEqual(self.log.read_bytes(), before)

    def test_tampered_log_refused(self):
        src = self.write_source(self.default_rows())
        good = ",".join(LOG_COLUMNS) + "\n"
        row = "{},SYNX,SDR-SYN-01," + "ab" * 32 + ",1,x.csv,2026-11-01,Text,,\n"
        for case, content in {"header": good.replace("position", "pos"), "empty": "",
                              "positions": good + row.format(1) + row.format(3),
                              "starts at 2": good + row.format(2)}.items():
            with self.subTest(case):
                self.log.write_text(content, encoding="utf-8")
                self.assert_refused(self.stage(src))
                self.assertEqual(self.log.read_text(encoding="utf-8"), content)

    def test_empty_text_refuses_whole_source(self):
        rows = self.default_rows()
        rows[1] = ("   ", "", "", "")
        self.assert_refused(self.stage(self.write_source(rows)))
        self.assertFalse(self.log.exists())

    def test_bad_post_dates_refuse(self):
        for bad in ("2024", "2024-13-01", "01/02/2024", "2024-02-30", " 2024-01-02", "2999-01-01", "unknown"):
            with self.subTest(bad=bad):
                self.assert_refused(self.stage(self.write_source(self.default_rows(dates=("2024-01-02", bad, "")))))
        self.assertFalse(self.log.exists())

    def test_bad_arguments_refuse(self):
        src = self.write_source(self.default_rows())
        cases = {"prefix lower": ["--batch-prefix", "syna"], "prefix dash": ["--batch-prefix", "SY-A"],
                 "prefix long": ["--batch-prefix", "S" * 17]}
        for case, extra in cases.items():
            with self.subTest(case):
                self.assert_refused(self.stage(src, extra=extra))
        for opt, bad in (("--acquisition-date", "unknown"), ("--acquisition-date", "2999-01-01"),
                         ("--original-collection-date", "2024"), ("--source-platform", "https://x.example")):
            with self.subTest(opt=opt, bad=bad):
                self.assert_refused(self.stage(src, extra=[opt, bad]))
        self.assertFalse(self.log.exists())

    def test_missing_column_refuses(self):
        src = self.write_source(self.default_rows())
        self.assert_refused(self.stage(src, extra=["--text-column", "Comment"]))
        self.assert_refused(self.stage(src, extra=["--label-column", "Sentiment"]))
        self.assert_refused(self.stage(self.dir / "missing.csv"), code=2)

    def test_sdr_missing_or_draft_refuses(self):
        src = self.write_source(self.default_rows())
        (self.sdr_dir / "SDR-SYN-01.md").write_text(sdr(status="DRAFT"), encoding="utf-8")
        self.assert_refused(self.stage(src))
        (self.sdr_dir / "SDR-SYN-01.md").unlink()
        self.assert_refused(self.stage(src))
        self.assertFalse(self.log.exists())

    def test_consumed_record_refuses_whole_source(self):
        src = self.write_source(self.default_rows())
        self.assertEqual(self.stage(self.write_source([("Synthetic seed.", "", "", "")], name="seed.csv"),
                                    prefix="SYNZ").returncode, 0)
        before = self.log.read_bytes()
        for case, kw in {"text": {"texts": [TEXTS[2].upper()]}, "id": {"ids": ["SYNA-000002"]}}.items():
            with self.subTest(case), consumed(**kw):
                r = self.stage(src, out=self.dir / "m.csv")
                self.assert_refused(r, out=self.dir / "m.csv")
                self.assertIn("consumed_match", r.stderr)
                self.assertEqual(self.log.read_bytes(), before)

    def test_log_failure_removes_master(self):
        with mock.patch.object(stage_eval_source.os, "replace", side_effect=OSError):
            self.assert_refused(self.stage(self.write_source(self.default_rows())))
        self.assertFalse(self.log.exists())
        self.assertEqual([p.name for p in self.dir.iterdir() if p.name.startswith(".")], [])  # no temp files left

    def test_inactive_registry_refuses(self):
        src = self.write_source(self.default_rows())
        with inactive():
            r = self.stage(src)
        self.assert_refused(r)
        self.assertIn("trust_config_invalid", r.stderr)
        self.assertFalse(self.log.exists())

    def test_output_exists_or_outside_data_refuses(self):
        src = self.write_source(self.default_rows())
        self.out.write_text("keep", encoding="utf-8")
        self.assertEqual(self.stage(src).returncode, 1)
        self.assertEqual(self.out.read_text(encoding="utf-8"), "keep")
        data = self.dir.parent
        for out in (data.parent / "outside.csv", data / "samples" / "x.csv"):
            with self.subTest(out=out.name):
                r = self.stage(src, out=out)
                self.assertEqual(r.returncode, 1)
                self.assertIn("under data/", r.stderr)
                self.assertFalse(out.exists())
        self.assertFalse(self.log.exists())

    def test_label_is_opaque(self):
        runs = []
        for n, labels in enumerate([("SYN-LABEL-A",) * 3, ("SYN-LABEL-Z", "SYN-LABEL-B", "")]):
            out = self.dir / f"m{n}.csv"
            self.log.unlink(missing_ok=True)
            src = self.write_source(self.default_rows(labels=labels), name=f"s{n}.csv")
            r = self.stage(src, out=out)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("SYN-LABEL", r.stdout + r.stderr)
            runs.append((r.stdout.replace(str(out), ""), r.stderr, load_dataset(out)))
        (out_a, err_a, a), (out_b, err_b, b) = runs
        self.assertEqual((out_a, err_a), (out_b, err_b))
        differ = [c for c in MASTER_V3_COLUMNS if not a[c].equals(b[c])]
        self.assertEqual(differ, ["source_reference", "source_sentiment_label"])  # hash prefix + label only
        self.assertEqual(list(b["record_id"]), list(a["record_id"]))  # source order, whatever the labels
        self.assertEqual(list(b["comment_text"]), TEXTS)
        self.assertEqual(list(b["source_sentiment_label"]), ["SYN-LABEL-Z", "SYN-LABEL-B", ""])

    def test_staged_master_converts(self):
        src = self.write_source(self.default_rows(dates=("2024-01-02", "2024-03-04", "2025-06-30")))
        self.assertEqual(self.stage(src).returncode, 0)
        m = load_dataset(self.out)
        m["privacy_review_status"] = "cleared"
        cleared = self.dir / "master_cleared.csv"
        m.to_csv(cleared, index=False, encoding="utf-8")
        work = self.dir / "work3.csv"
        r = run_script("convert_master_v3.py", cleared, work, "--sdr-dir", self.sdr_dir)
        self.assertEqual(r.returncode, 0, r.stderr)
        w = load_dataset(work)
        self.assertEqual(list(w["comment_id"]), list(m["record_id"]))
        self.assertEqual(list(w["text"]), TEXTS)
        self.assertTrue(pd.Series(w["collection_method"]).eq("platform export").all())


if __name__ == "__main__":
    unittest.main()
