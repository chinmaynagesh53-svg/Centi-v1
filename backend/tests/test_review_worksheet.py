"""Blind single-annotator review worksheet tests. Synthetic rows only; never the real datasets."""

import contextlib
import io
import unittest
from pathlib import Path

import pandas as pd

from backend.app.services.annotation import ANNOTATION_COLUMNS, assess, export_canonical
from backend.tests.isolation import isolated
from backend.tests.test_annotation import data_tempdir, frame, record
from backend.tests.registry_sandbox import data_dir
from scripts import review_worksheet as ws
from scripts.validate_dataset import REQUIRED_COLUMNS, DatasetReadError, load_dataset

TRICKY = ['  Spaces kept, "quotes", commas  ', "NA", "Línea uno\nline two", "बहुत अच्छा है"]


def setUpModule():
    unittest.enterModuleContext(isolated())


def pending(i, label="mixed", **kw):
    """An imported record awaiting review; its source label is only in notes, as the importer stores it."""
    fields = dict(annotator_1="", label_1="", annotator_2="", label_2="", adjudicator="", adjudicated_label="",
                  review_status="pending",
                  notes=f"source #{i}; source-provided sentiment (unverified, not an annotation): {label}")
    return record(i, **{**fields, **kw})


class Fixture(unittest.TestCase):
    """Shared helpers; no tests of its own."""

    def setUp(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def write(self, name, df):
        df.to_csv(self.dir / name, index=False, encoding="utf-8")
        return self.dir / name

    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = ws.main([str(a) for a in args])
        return code, out.getvalue()

    def inputs(self):
        batch = frame(*[pending(i, text=t) for i, t in enumerate(TRICKY, 1)],
                      pending(5, text="Synthetic shared comment."),
                      pending(6, review_status="rejected"))
        pilot = pd.DataFrame([("SYN-PILOT-1", "  synthetic SHARED comment. ", "en", "negative")], columns=REQUIRED_COLUMNS)
        return self.write("batch.csv", batch), self.write("pilot.csv", pilot)

    def create(self, *inputs):
        out = self.dir / "sheet.csv"
        code, log = self.run_main("create", out, *inputs)
        self.assertEqual(code, 0, log)
        return out, log

    def complete(self, out, uncertain="", **changes):
        sheet = load_dataset(out)
        sheet["my_label"], sheet["uncertain"] = "negative", uncertain
        for cid, values in changes.items():
            for col, value in values.items():
                sheet.loc[sheet["comment_id"] == cid, col] = value
        sheet.to_csv(out, index=False, encoding="utf-8")


class WorksheetTests(Fixture):
    def test_hides_source_labels_and_preserves_text(self):
        batch, pilot = self.inputs()
        before = [batch.read_bytes(), pilot.read_bytes()]
        out, log = self.create(batch, pilot)
        sheet = load_dataset(out)
        self.assertEqual(list(sheet.columns), ws.WORKSHEET_COLUMNS)
        raw = out.read_text(encoding="utf-8")
        for hidden in ("source-provided", "unverified", "source #", "negative", "mixed"):
            self.assertNotIn(hidden, raw)
        self.assertEqual(sheet["text"].tolist()[:4], TRICKY)  # byte-for-byte, incl. spaces, "NA", newlines
        self.assertNotIn("syn-0006", sheet["comment_id"].tolist())  # rejected records left out
        self.assertTrue((sheet[ws.REVIEW_FIELDS] == "").all().all())  # nothing pre-filled
        self.assertEqual([batch.read_bytes(), pilot.read_bytes()], before)
        for text in TRICKY:
            self.assertNotIn(text.strip(), log)

    def test_duplicates_flagged_on_both_copies(self):
        out, log = self.create(*self.inputs())
        sheet = load_dataset(out).set_index("comment_id")["duplicate_warning"]
        self.assertIn("UNRESOLVED DUPLICATE of SYN-PILOT-1 (pilot.csv)", sheet["syn-0005"])
        self.assertIn("UNRESOLVED DUPLICATE of syn-0005 (batch.csv)", sheet["SYN-PILOT-1"])
        self.assertEqual((sheet != "").sum(), 2)
        self.assertIn("2 flagged as unresolved duplicates", log)

    def test_never_overwrites_or_writes_outside_data(self):
        batch, _ = self.inputs()
        existing = self.write("sheet.csv", pd.DataFrame({"keep": ["fictional-person-05"]}))
        before = existing.read_bytes()
        self.assertEqual(self.run_main("create", existing, batch)[0], 1)
        self.assertEqual(existing.read_bytes(), before)
        outside = data_dir().parent / "docs" / "_should_not_exist.csv"
        self.assertEqual(self.run_main("create", outside, batch)[0], 1)
        self.assertFalse(outside.exists())
        self.assertEqual(self.run_main("create", self.dir / "new.csv", self.dir / "missing.csv")[0], 2)

    def test_compare_refuses_until_review_complete(self):
        batch, pilot = self.inputs()
        out, _ = self.create(batch, pilot)
        code, log = self.run_main("compare", out, batch, pilot)
        self.assertEqual(code, 1)
        self.assertIn("not reviewed yet", log)
        self.assertNotIn("source", log.split("REFUSED")[0])  # nothing revealed before refusal
        self.complete(out, **{"syn-0001": {"text": "edited"}})
        code, log = self.run_main("compare", out, batch, pilot)
        self.assertEqual(code, 1)
        self.assertIn("text differs from the original", log)
        self.assertIn("syn-0001", log)

    def test_compare_counts_and_lists_disagreements(self):
        batch, pilot = self.inputs()
        out, _ = self.create(batch, pilot)
        self.complete(out, **{"syn-0002": {"my_label": "mixed"}, "syn-0003": {"my_label": "", "uncertain": "yes"}})
        before = [batch.read_bytes(), pilot.read_bytes()]
        code, log = self.run_main("compare", out, batch, pilot)
        self.assertEqual(code, 0, log)
        # source: batch rows mixed, pilot negative. Mine: negative except syn-0002 (mixed), syn-0003 uncertain.
        self.assertIn("uncertain (not compared): 1", log)
        self.assertIn("agree: 2", log)  # syn-0002 and SYN-PILOT-1
        self.assertIn("disagree: 3", log)
        self.assertIn("syn-0001 (batch.csv): yours negative, source mixed", log)
        self.assertIn("not independent verification", log)
        self.assertEqual([batch.read_bytes(), pilot.read_bytes()], before)
        for text in TRICKY:
            self.assertNotIn(text.strip(), log)


class TransferTests(Fixture):
    """Worksheet -> new annotation working file. Copies labels; never approves, rejects or resolves."""

    def setUp(self):
        super().setUp()
        self.batch, self.pilot = self.inputs()
        self.sheet, _ = self.create(self.batch, self.pilot)
        self.out = self.dir / "working" / "transferred.csv"

    def fill(self, **changes):
        self.complete(self.sheet, uncertain="no", **changes)

    def transfer(self, *extra, annotator="fictional-person-05"):
        args = ["transfer", self.sheet, self.batch, self.pilot, *extra]
        return self.run_main(*args, *(["--annotator", annotator] if annotator is not None else []))

    def snapshot(self):
        return {p: p.read_bytes() for p in self.dir.rglob("*") if p.is_file()}

    def test_maps_both_sources_without_approving_anything(self):
        self.fill(**{"syn-0002": {"review_notes": "sarcasm?"},
                     "syn-0003": {"my_label": "", "uncertain": "yes"}})
        before = self.snapshot()
        code, log = self.transfer("--write", self.out)
        self.assertEqual(code, 0, log)
        self.assertEqual({p: b for p, b in self.snapshot().items() if p != self.out}, before)  # inputs untouched
        df = load_dataset(self.out)
        self.assertEqual(list(df.columns), ANNOTATION_COLUMNS)
        rows = df.set_index("comment_id")
        self.assertEqual(df["text"].tolist()[:4], TRICKY)  # exact, incl. spaces, "NA", newline, Hindi
        self.assertEqual(rows.loc["SYN-PILOT-1", "text"], "  synthetic SHARED comment. ")
        # Batch provenance is copied unchanged; the pilot has none, so it stays blank (never invented).
        original = load_dataset(self.batch).set_index("comment_id")
        prov = ["source_category", "collection_date", "source_reference",
                "anonymized", "collection_method"]
        self.assertTrue((rows.loc["syn-0001", prov] == original.loc["syn-0001", prov]).all())
        self.assertTrue((rows.loc["SYN-PILOT-1", prov] == "").all())
        self.assertIn("from pilot.csv", rows.loc["SYN-PILOT-1", "notes"])
        self.assertIn("source-provided sentiment (unverified, not an annotation): negative", rows.loc["SYN-PILOT-1", "notes"])
        self.assertIn("reviewer note: sarcasm?", rows.loc["syn-0002", "notes"])
        # Only the first-review fields are filled.
        self.assertTrue((df["annotator_1"] == "fictional-person-05").all())
        self.assertEqual(rows.loc["syn-0003", ["label_1", "uncertain"]].tolist(), ["", "yes"])
        self.assertEqual(rows.loc["syn-0001", ["label_1", "uncertain"]].tolist(), ["negative", "no"])
        self.assertTrue((df["review_status"] == "pending").all())
        self.assertTrue((df[["annotator_2", "label_2", "adjudicator", "adjudicated_label"]] == "").all().all())
        # Duplicates: warning kept on both copies; neither chosen nor rejected.
        for cid in ("syn-0005", "SYN-PILOT-1"):
            self.assertIn("UNRESOLVED DUPLICATE of", rows.loc[cid, "notes"])
        self.assertNotIn("syn-0006", rows.index)  # rejected source record was never in the worksheet
        state, _ = assess(df)
        self.assertFalse(state["approved"].any())
        self.assertTrue(export_canonical(df, include_single_review=True).empty)
        self.assertIn("Unresolved duplicate rows (both copies kept, warning copied to notes): 2", log)
        for text in TRICKY:
            self.assertNotIn(text.strip(), log)

    def test_both_duplicate_copies_can_never_be_approved_together(self):
        self.fill()
        self.assertEqual(self.transfer("--write", self.out)[0], 0)
        df = load_dataset(self.out)
        both = df["comment_id"].isin(["syn-0005", "SYN-PILOT-1"])
        # Even after a person approves both copies and fills every other requirement by hand:
        df.loc[both, ["adjudicator", "adjudicated_label", "review_status", "anonymized",
                      "source_category", "collection_date", "collection_method"]] = \
            ["fictional-person-05", "negative", "approved_single_review", "yes", "x", "2026-11-01", "x"]
        state, issues = assess(df)
        self.assertFalse(state["approved"][both].any())
        self.assertTrue(any("duplicate text" in i["problem"] for i in issues if i["record"] == "SYN-PILOT-1"))
        df.loc[df["comment_id"] == "syn-0005", "review_status"] = "rejected"  # the human decision
        self.assertTrue(assess(df)[0]["approved"][df["comment_id"] == "SYN-PILOT-1"].all())

    def test_refuses_invalid_or_mismatched_rows_and_writes_nothing(self):
        cases = {
            "invalid my_label": ({"syn-0001": {"my_label": "Positive"}}, "uncertain=no needs exactly one"),
            "missing label": ({"syn-0001": {"my_label": ""}}, "uncertain=no needs exactly one"),
            "unreviewed": ({"syn-0001": {"uncertain": ""}}, "blank = not reviewed yet"),
            "invalid uncertain": ({"syn-0001": {"uncertain": "maybe"}}, "exactly 'yes' or 'no'"),
            "uncertain with label": ({"syn-0001": {"uncertain": "yes"}}, "uncertain=yes must leave my_label empty"),
            "language": ({"syn-0004": {"language": "hi"}}, "language differs"),
            "text": ({"syn-0001": {"text": TRICKY[0].strip()}}, "text differs"),
            "newline": ({"syn-0003": {"text": TRICKY[2].replace("\n", " ")}}, "text differs"),
            "unknown file": ({"syn-0001": {"source_file": "other.csv"}}, "unknown source_file"),
            "unknown id": ({"syn-0001": {"comment_id": "syn-9999"}}, "not found exactly once"),
            "rejected id": ({"syn-0001": {"comment_id": "syn-0006"}}, "not found exactly once"),
            "edited warning": ({"syn-0005": {"duplicate_warning": ""}}, "duplicate_warning was edited"),
            "missing id": ({"syn-0001": {"comment_id": ""}}, "fingerprint_empty"),
            "explanation in reviewer note": ({"syn-0001": {"review_notes": "ok | Adjudication: ironic"}},
                                             "notes contain 'adjudication:'"),
        }
        pristine = self.sheet.read_bytes()
        for name, (changes, message) in cases.items():
            with self.subTest(name):
                self.sheet.write_bytes(pristine)
                self.fill(**changes)
                before = self.snapshot()
                code, log = self.transfer("--write", self.out)
                self.assertEqual(code, 1, log)
                self.assertIn(message, log)
                self.assertEqual(self.snapshot(), before)  # no output, no temp file, inputs unchanged
                self.assertFalse(self.out.parent.exists() and any(self.out.parent.iterdir()))

    def test_transferred_notes_never_explain_an_overruled_label(self):
        self.fill(**{"syn-0002": {"review_notes": "sarcasm?"}})
        self.assertEqual(self.transfer("--write", self.out)[0], 0)
        df = load_dataset(self.out)
        row = df["comment_id"] == "syn-0002"
        self.assertTrue(df.loc[row, "notes"].str.contains("reviewer note: sarcasm?", regex=False).all())
        # Approve by hand with a final label that overrules label_1: the generated notes alone
        # (source file, source label, reviewer note) must not count as the explanation.
        df.loc[row, ["adjudicator", "adjudicated_label", "review_status", "anonymized"]] =             ["fictional-person-05", "positive", "approved_single_review", "yes"]
        state, issues = assess(df)
        self.assertFalse(state["approved"][row].any())
        self.assertTrue(any("differs from the only annotator's label" in i["problem"]
                            for i in issues if i["record"] == "syn-0002"))
        before = df.loc[row, "notes"].iloc[0]
        df.loc[row, "notes"] = before + " | adjudication: praise is sincere on re-reading"
        self.assertTrue(assess(df)[0]["approved"][row].all())
        self.assertTrue(df.loc[row, "notes"].iloc[0].startswith(before))  # provenance kept

    def test_refuses_repeated_ambiguous_or_already_reviewed_records(self):
        self.fill()
        sheet = load_dataset(self.sheet)
        pd.concat([sheet, sheet.iloc[[0]]]).to_csv(self.sheet, index=False, encoding="utf-8")
        code, log = self.transfer()
        self.assertEqual(code, 1)
        self.assertIn("appears more than once in the worksheet", log)
        # Same comment_id twice in a source file: ambiguous, so not transferred.
        self.write("batch.csv", frame(pending(1), pending(1, text="Other synthetic text.")))
        self.sheet.unlink()
        self.create(self.batch)
        self.fill()
        code, log = self.transfer_only_batch()
        self.assertEqual(code, 1)
        self.assertIn("not found exactly once", log)
        # Earlier review work in the source is never overwritten.
        self.write("batch.csv", frame(pending(1, annotator_1="fictional-person-06", label_1="positive")))
        self.sheet.unlink()
        self.create(self.batch)
        self.fill()
        code, log = self.transfer_only_batch()
        self.assertEqual(code, 1)
        self.assertIn("already has review data", log)

    def transfer_only_batch(self):
        return self.run_main("transfer", self.sheet, self.batch, "--annotator", "fictional-person-05")

    def test_dry_run_annotator_overwrite_and_location_rules(self):
        self.fill()
        before = self.snapshot()
        code, log = self.transfer()
        self.assertEqual(code, 0, log)
        self.assertIn("DRY RUN: nothing written", log)
        self.assertEqual(self.snapshot(), before)
        for annotator in (None, "   "):
            self.assertEqual(self.transfer("--write", self.out, annotator=annotator)[0], 1)
        self.assertFalse(self.out.exists())
        existing = self.write("existing.csv", pd.DataFrame({"keep": ["fictional-person-05"]}))
        kept = existing.read_bytes()
        self.assertEqual(self.transfer("--write", existing)[0], 1)
        self.assertEqual(existing.read_bytes(), kept)
        outside = data_dir().parent / "docs" / "_should_not_exist.csv"
        self.assertEqual(self.transfer("--write", outside)[0], 1)
        self.assertFalse(outside.exists())
        escape = self.dir / ".." / ".." / "docs" / "_should_not_exist.csv"
        self.assertEqual(self.transfer("--write", escape)[0], 1)
        samples = data_dir() / "samples" / "_should_not_exist.csv"
        self.assertEqual(self.transfer("--write", samples)[0], 1)
        self.assertFalse(samples.exists())
        with self.assertRaises(SystemExit):  # --write belongs to transfer only
            self.run_main("compare", self.sheet, self.batch, "--write", self.out)
        self.assertEqual(self.transfer("--write", self.out)[0], 0)
        self.assertEqual(self.transfer("--write", self.out)[0], 1)  # second run never overwrites


class ApprovalSafeguardsUnchangedTests(unittest.TestCase):
    """The single-review path must not loosen any approval rule."""

    def single(self, i, **kw):
        return record(i, annotator_2="", label_2="", review_status="approved_single_review", **kw)

    def test_rules(self):
        df = frame(
            self.single(1),                                           # valid single review
            self.single(2, uncertain="yes"),                          # uncertain: never approved
            record(3, annotator_2="", label_2=""),                    # 'approved' with one annotator
            record(4, annotator_2="fictional-person-01", annotator_1="FICTIONAL-PERSON-01"),            # same person twice
            self.single(5, adjudicated_label="negative"),             # overrides label_1 with no note
            record(6),                                                # genuinely double-reviewed
        )
        state, _ = assess(df)
        self.assertEqual(state["approved"].tolist(), [True, False, False, False, False, True])
        self.assertEqual(export_canonical(df)["comment_id"].tolist(), ["syn-0006"])
        self.assertEqual(export_canonical(df, include_single_review=True)["comment_id"].tolist(),
                         ["syn-0001", "syn-0006"])


class HistoricalSourceTests(unittest.TestCase):
    def test_schema_1_source_is_never_silently_converted(self):
        with self.assertRaises(DatasetReadError):
            ws.annotation_rows("old.csv", frame(record(1)).assign(permission_status="denied"))


if __name__ == "__main__":
    unittest.main()
