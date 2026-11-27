"""scripts/convert_master_v3.py: master record file v3 -> schema 3 working file. Synthetic records only."""

import unittest
from pathlib import Path

import pandas as pd

from backend.app.services.annotation import ANNOTATION_SCHEMA_3, SCHEMA3_COLUMNS, assess, schema_of
from backend.tests.registry_sandbox import sandbox
from backend.tests.test_annotation import data_tempdir, run_script
from scripts.convert_master_v3 import MASTER_V3_COLUMNS
from scripts.dataset_manifest import text_sha256
from scripts.validate_dataset import load_dataset

NOTICE_LINE = "Usage terms recorded in SDR-SYN-01; this is not a claim of permission."


def setUpModule():
    unittest.enterModuleContext(sandbox())


def master_row(i, privacy="cleared", label="SYN-SOURCE-LABEL-A", **overrides):
    text = f"Synthetic master comment number {i}."
    r = dict.fromkeys(MASTER_V3_COLUMNS, "")
    r.update(record_id=f"syn-m-{i:04d}", comment_text=text, text_sha256=text_sha256(text), language="en",
             source_decision_record_id="SDR-SYN-01", source_platform="synthetic export",
             source_reference=f"abcd1234:row{i}", collection_date="2026-10-0" + str(i % 9 + 1),
             original_collection_date="2026-10-15", acquisition_date="2026-11-01", source_sentiment_label=label,
             privacy_review_status=privacy, provenance_notes="synthetic", duplicate_screen_status="clear")
    r.update(overrides)
    return r


def sdr(record_id="SDR-SYN-01", status="APPROVED", method_rows=("| Collection method | platform export |",),
        terms="| Original platform terms | synthetic terms |"):
    return "\n".join([f"# Source decision record: {record_id}", "", f"- **Record ID:** {record_id}",
                      f"- **Status:** {status}", "", "## 2. Original collection", "", "| Field | Value |", "|---|---|",
                      *method_rows, "", "## 3. Usage terms (required for every source)", "", "| Field | Value |",
                      "|---|---|", terms, ""])


class ConvertTests(unittest.TestCase):
    def setUp(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.sdr_dir = self.dir / "sources"
        self.sdr_dir.mkdir()
        self.write_sdr(sdr())
        self.out = self.dir / "work3.csv"

    def write_sdr(self, content, name="SDR-SYN-01"):
        (self.sdr_dir / f"{name}.md").write_text(content, encoding="utf-8")

    def run_convert(self, rows, out=None, columns=MASTER_V3_COLUMNS, name="master.csv"):
        path = self.dir / name
        pd.DataFrame(rows, columns=columns, dtype=str).to_csv(path, index=False, encoding="utf-8")
        return run_script("convert_master_v3.py", path, out or self.out, "--sdr-dir", self.sdr_dir)

    def assert_refused(self, r, code=1):
        self.assertEqual(r.returncode, code, r.stderr)
        self.assertFalse(self.out.exists())
        self.assertNotIn("Synthetic master comment", r.stdout + r.stderr)

    def test_happy_path_maps_columns(self):
        r = self.run_convert([master_row(1, "cleared"), master_row(2, "anonymized")])
        self.assertEqual(r.returncode, 0, r.stderr)
        out = load_dataset(self.out)
        self.assertEqual(list(out.columns), SCHEMA3_COLUMNS)
        self.assertEqual(list(out["anonymized"]), ["not_needed", "yes"])
        m = master_row(2, "anonymized")
        row = out.iloc[1]
        self.assertEqual((row["comment_id"], row["text"], row["source_category"]),
                         (m["record_id"], m["comment_text"], m["source_platform"]))
        for col in ("language", "source_reference", "collection_date", "source_decision_record_id",
                    "original_collection_date", "acquisition_date", "source_sentiment_label"):
            self.assertEqual(row[col], m[col], col)
        self.assertEqual(set(out["collection_method"]), {"platform export"})
        self.assertEqual(set(out["review_status"]), {"pending"})
        for col in ("annotator_1", "label_1", "uncertain_1", "annotator_2", "label_2", "uncertain_2",
                    "adjudicator", "adjudicated_label", "uncertain_adj", "notes"):
            self.assertEqual(set(out[col]), {""}, col)
        self.assertEqual(schema_of(out.columns), ANNOTATION_SCHEMA_3)
        assess(out)  # no AnnotationFileError
        self.assertIn("Data use (project data collected so far)", r.stdout)
        self.assertIn(NOTICE_LINE, r.stdout)
        self.assertNotIn("syn-m-", r.stdout + r.stderr)
        self.assertNotIn("Synthetic master comment", r.stdout + r.stderr)

    def test_pending_and_excluded_are_skipped(self):
        r = self.run_convert([master_row(1), master_row(2, "pending"), master_row(3, "excluded"),
                              master_row(4, "excluded")])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(list(load_dataset(self.out)["comment_id"]), ["syn-m-0001"])
        for line in ("Rows read: 4", "Converted: 1", "review pending: 1", "excluded: 2"):
            self.assertIn(line, r.stdout)

    def test_unknown_privacy_status_refuses(self):
        self.assert_refused(self.run_convert([master_row(1), master_row(2, "maybe")]))

    def test_wrong_header_refuses(self):
        cols = MASTER_V3_COLUMNS[:-1]
        self.assert_refused(self.run_convert([{c: master_row(1)[c] for c in cols}], columns=cols))
        swapped = [MASTER_V3_COLUMNS[1], MASTER_V3_COLUMNS[0], *MASTER_V3_COLUMNS[2:]]
        self.assert_refused(self.run_convert([master_row(1)], columns=swapped))

    def test_unreadable_master_exit_2(self):
        r = run_script("convert_master_v3.py", self.dir / "missing.csv", self.out, "--sdr-dir", self.sdr_dir)
        self.assert_refused(r, code=2)

    def test_sha_mismatch_refuses(self):
        self.assert_refused(self.run_convert([master_row(1), master_row(2, text_sha256="0" * 64)]))

    def test_bad_source_decision_records_refuse(self):
        bad = {
            "missing": (None, "SDR-SYN-01"),
            "draft": (sdr(status="DRAFT"), "SDR-SYN-01"),
            "template status": (sdr(status="DRAFT | APPROVED | REJECTED | WITHDRAWN"), "SDR-SYN-01"),
            "placeholder method": (sdr(method_rows=("| Collection method | <manual copy / platform export> |",)),
                                   "SDR-SYN-01"),
            "blank method": (sdr(method_rows=("| Collection method |  |",)), "SDR-SYN-01"),
            "pipe in method": (sdr(method_rows=("| Collection method | a | b |",)), "SDR-SYN-01"),
            "two method rows": (sdr(method_rows=("| Collection method | platform export |",
                                                 "| Collection method | manual copy |")), "SDR-SYN-01"),
            "record ID mismatch": (sdr(record_id="SDR-SYN-02"), "SDR-SYN-01"),
        }
        for case, (content, name) in bad.items():
            with self.subTest(case):
                (self.sdr_dir / f"{name}.md").unlink(missing_ok=True)
                if content is not None:
                    self.write_sdr(content, name)
                self.assert_refused(self.run_convert([master_row(1)]))
        for bad_id in ("../SDR-SYN-01", "SDR-SYN 01", "sdr-syn-01", ""):
            with self.subTest(bad_id=bad_id):
                self.write_sdr(sdr())
                self.assert_refused(self.run_convert([master_row(1, source_decision_record_id=bad_id)]))

    def test_section_3_content_has_no_effect(self):
        self.assertEqual(self.run_convert([master_row(1)]).returncode, 0)
        first = self.out.read_bytes()
        self.out.unlink()
        self.write_sdr(sdr(terms="| Owner's written assessment | inconsistent; Status: REJECTED |"))
        self.assertEqual(self.run_convert([master_row(1)]).returncode, 0)
        self.assertEqual(self.out.read_bytes(), first)

    def test_source_label_is_opaque(self):
        runs = []
        for label in ("SYN-SOURCE-LABEL-A", "SYN-SOURCE-LABEL-B"):
            self.out.unlink(missing_ok=True)
            r = self.run_convert([master_row(1, label=label), master_row(2, "pending", label=label)])
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("SYN-SOURCE-LABEL", r.stdout + r.stderr)
            runs.append((r.stdout.replace(str(self.out), ""), r.stderr, load_dataset(self.out)))
        (out_a, err_a, df_a), (out_b, err_b, df_b) = runs
        self.assertEqual((out_a, err_a), (out_b, err_b))
        self.assertTrue(df_a.drop(columns="source_sentiment_label").equals(df_b.drop(columns="source_sentiment_label")))
        self.assertEqual(list(df_b["source_sentiment_label"]), ["SYN-SOURCE-LABEL-B"])

    def test_existing_output_refuses(self):
        self.out.write_text("keep", encoding="utf-8")
        r = self.run_convert([master_row(1)])
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.out.read_text(encoding="utf-8"), "keep")

    def test_output_outside_data_refuses(self):
        # data_tempdir() is under the sandbox's data/, so the location check passes for self.out; these do not.
        data = self.dir.parent
        for out in (data.parent / "outside.csv", data / "samples" / "x.csv"):
            with self.subTest(out=out.name):
                r = self.run_convert([master_row(1)], out=out)
                self.assertEqual(r.returncode, 1)
                self.assertIn("under data/", r.stderr)
                self.assertFalse((data.parent / "outside.csv").exists())
                self.assertFalse((data / "samples" / "x.csv").exists())


if __name__ == "__main__":
    unittest.main()
