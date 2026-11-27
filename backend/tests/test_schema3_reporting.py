"""Schema 3 (centi-annotation/3) in eval_set, dataset_manifest and annotation_readiness. Synthetic records only.

source_sentiment_label is never read: changing only it must change no output except a whole-file hash.
"""

import contextlib
import io
import json
import unittest
from pathlib import Path

from backend.app.services.annotation import ANNOTATION_SCHEMA, ANNOTATION_SCHEMA_3, SCHEMA3_COLUMNS
from backend.tests.registry_sandbox import sandbox
from backend.tests.test_annotation import data_tempdir, frame, record, run_script
from backend.tests.test_eval_set import big_pool
from scripts import annotation_readiness as audit, dataset_manifest as dm, eval_set as es
from scripts.validate_dataset import DatasetReadError


def setUpModule():
    unittest.enterModuleContext(sandbox())


def schema3(df, source_label="SYN-SOURCE-LABEL-A"):
    """The same records as a schema 3 working file."""
    return df.assign(source_decision_record_id="SDR-SYNTHETIC-01", original_collection_date="2026-10-01",
                     acquisition_date="2026-11-01", source_sentiment_label=source_label,
                     uncertain_1=df["uncertain"], uncertain_2="", uncertain_adj="")[SCHEMA3_COLUMNS]


def small():
    return frame(*[record(i, notes="from src.csv", label_1=lb, label_2=lb, adjudicated_label=lb)
                   for i, lb in enumerate(["positive", "negative", "neutral", "mixed"] * 2, 1)])


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def save(self, df, name="work.csv"):
        df.to_csv(self.dir / name, index=False, encoding="utf-8")
        return self.dir / name


class EvalSetSchema3Tests(Folder):
    @classmethod
    def setUpClass(cls):
        cls.pool = big_pool()

    def test_freeze_refuses_schema3(self):
        # The schema 2 split freeze never takes schema 3; that needs the P6 options (test_eval_freeze_schema3).
        with self.assertRaisesRegex(ValueError, "--staging-log"):
            es.freeze(schema3(self.pool), False, Path("unused.csv"))
        path, out = self.save(schema3(self.pool)), self.dir / "eval"
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = es.main(["freeze", str(path), "--out", str(out)])
        self.assertEqual(code, 1)
        self.assertIn("--staging-log", err.getvalue())
        self.assertFalse(out.exists())
        self.assertEqual([p.name for p in self.dir.iterdir()], ["work.csv"])  # no staging folder either

    def test_preview_reads_schema3_and_ignores_source_label(self):
        two = es.preview(self.pool, False)
        a = es.preview(schema3(self.pool, "SYN-SOURCE-LABEL-A"), False)
        b = es.preview(schema3(self.pool, "SYN-SOURCE-LABEL-B"), False)
        self.assertEqual(two["annotation_schema"], ANNOTATION_SCHEMA)
        self.assertEqual(a["annotation_schema"], ANNOTATION_SCHEMA_3)
        self.assertEqual(a, b)
        self.assertTrue(a["ready"])
        self.assertEqual({k: v for k, v in a.items() if k != "annotation_schema"},
                         {k: v for k, v in two.items() if k != "annotation_schema"})
        self.assertNotIn("SYN-SOURCE-LABEL", json.dumps(a))

    def test_verify_accepts_schema3_working_file(self):
        path = self.save(self.pool)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(es.main(["freeze", str(path), "--out", str(self.dir / "eval")]), 0)
        manifest = self.dir / "eval" / "manifest.json"
        self.assertEqual(json.loads(manifest.read_text(encoding="utf-8"))["annotation_schema"], ANNOTATION_SCHEMA)
        self.assertEqual(es.verify(manifest, working=schema3(self.pool)), [])

    def test_other_extra_column_refused(self):
        for bad in (schema3(self.pool).assign(extra="x"), self.pool.assign(source_sentiment_label="x")):
            with self.assertRaises(DatasetReadError):
                es.preview(bad, False)


class ManifestSchema3Tests(Folder):
    def test_summary_and_records_ignore_source_label(self):
        a, b = schema3(small(), "SYN-SOURCE-LABEL-A"), schema3(small(), "SYN-SOURCE-LABEL-B")
        self.assertEqual(dm.summary(a), dm.summary(b))
        self.assertEqual(dm.records(a), dm.records(b))
        self.assertEqual(dm.records(a), dm.records(small()))
        for out in (dm.summary(a), dm.records(a)):
            self.assertNotIn("source_sentiment_label", json.dumps(out))
            self.assertNotIn("SYN-SOURCE-LABEL", json.dumps(out))

    def test_working_reads_schema3_refuses_other_columns(self):
        self.assertEqual(len(dm._working(self.save(schema3(small())))), 8)
        for bad in (schema3(small()).assign(extra="x"), small().assign(source_sentiment_label="x")):
            with self.assertRaises(DatasetReadError):
                dm._working(self.save(bad, "bad.csv"))

    def test_snapshot_records_schema(self):
        src = self.save(small()[["comment_id", "text", "language"]].assign(sentiment="positive"), "src.csv")
        two = dm.snapshot(self.save(small(), "w2.csv"), [src], "v")
        a = dm.snapshot(self.save(schema3(small(), "SYN-SOURCE-LABEL-A"), "wa.csv"), [src], "v")
        b = dm.snapshot(self.save(schema3(small(), "SYN-SOURCE-LABEL-B"), "wb.csv"), [src], "v")
        self.assertEqual(two["annotation_schema"], ANNOTATION_SCHEMA)
        self.assertEqual(a["annotation_schema"], ANNOTATION_SCHEMA_3)
        self.assertNotIn("SYN-SOURCE-LABEL", json.dumps(a))
        self.assertNotIn("source_sentiment_label", json.dumps(a))
        # Only the whole-file hash and path of the working file differ.
        strip = lambda m: {k: v for k, v in m.items() if k != "files"}  # noqa: E731
        self.assertEqual(strip(a), strip(b))
        self.assertNotEqual(a["files"][0]["sha256"], b["files"][0]["sha256"])
        self.assertEqual(a["files"][1:], b["files"][1:])


class ReadinessSchema3Tests(Folder):
    def report(self, df, name="f.csv"):
        return audit.build_report([self.save(df, name)])

    def test_schema3_is_an_annotation_file(self):
        a = self.report(schema3(small(), "SYN-SOURCE-LABEL-A"))
        f = a["files"]["f.csv"]
        self.assertEqual((f["schema"], f["annotation_schema"]), ("annotation", ANNOTATION_SCHEMA_3))
        self.assertEqual(f["eligible"], 8)
        self.assertEqual(self.report(schema3(small(), "SYN-SOURCE-LABEL-B")), a)
        self.assertNotIn("SYN-SOURCE-LABEL", json.dumps(a))
        two = self.report(small())
        self.assertEqual(two["files"]["f.csv"]["annotation_schema"], ANNOTATION_SCHEMA)
        # Schema 3 is evaluation-only: its eligible records never count toward training readiness.
        self.assertEqual(a["training"]["eligible_records"], 0)
        self.assertEqual(two["training"]["eligible_records"], 8)

    def test_schema3_beside_schema2(self):
        other = frame(*[record(i) for i in range(11, 15)])
        r = audit.build_report([self.save(schema3(small()), "a.csv"), self.save(other, "b.csv")])
        self.assertEqual(r["cross_file"]["problems"], [])
        self.assertEqual(r["training"]["eligible_records"], 4)  # schema 2 file only

    def test_other_extra_columns_refused(self):
        for bad in (schema3(small()).assign(extra="x"), small().assign(source_sentiment_label="x")):
            with self.assertRaisesRegex(DatasetReadError, "unexpected columns"):
                self.report(bad)


class ExportSchema3Tests(Folder):
    def test_export_refuses_schema3(self):
        out = self.dir / "canonical.csv"
        r = run_script("export_annotations.py", self.save(schema3(small())), out)
        self.assertEqual(r.returncode, 1)
        self.assertIn("never exported for training", r.stderr)
        self.assertNotIn("SYN-SOURCE-LABEL", r.stdout + r.stderr)
        self.assertFalse(out.exists())
        self.assertEqual(run_script("export_annotations.py", self.save(small(), "s2.csv"), out).returncode, 0)


if __name__ == "__main__":
    unittest.main()
