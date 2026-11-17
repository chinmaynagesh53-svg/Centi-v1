"""Annotation workflow tests. Synthetic records only; no real comments."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import pandas as pd

from backend.app.services.annotation import (
    ANNOTATION_COLUMNS, TARGET_PER_CELL, AnnotationFileError, assess, export_canonical, progress,
)
from scripts.validate_dataset import REQUIRED_COLUMNS, validate

ROOT = Path(__file__).resolve().parents[2]
TODAY = date(2026, 11, 16)
TEMPLATE = ROOT / "docs" / "templates" / "annotation_template.csv"

# Unicode pairs that look identical but are stored differently (NFC vs NFD).
ES_NFC, ES_NFD = "Synthetic: el envío fue rápido.", "Synthetic: el envío fue rápido."
HI_NFC = "Synthetic: क़िला"    # QA (U+0958) decomposed: KA + NUKTA
HI_NFD = "Synthetic: क़िला"          # QA precomposed; NFC turns it into KA + NUKTA


def record(i, **overrides):
    """A fully valid, double-reviewed, approved synthetic record; override any field."""
    r = {
        "comment_id": f"syn-{i:04d}", "text": f"Synthetic comment number {i}.", "language": "en",
        "source_category": "synthetic_test", "collection_date": "2026-11-01", "source_reference": "",
        "permission_status": "granted", "anonymized": "not_needed", "collection_method": "written for tests",
        "annotator_1": "A1", "label_1": "positive", "annotator_2": "A2", "label_2": "positive",
        "uncertain": "", "adjudicator": "OWNER", "adjudicated_label": "positive",
        "review_status": "approved", "notes": "",
    }
    r.update(overrides)
    return r


def frame(*records):
    return pd.DataFrame(list(records), columns=ANNOTATION_COLUMNS, dtype=str)


def problems(df):
    _, issues = assess(df, today=TODAY)
    return [f"{i['record']}: {i['problem']}" for i in issues]


class ReviewStateTests(unittest.TestCase):
    def test_template_matches_columns_and_has_no_rows(self):
        self.assertEqual(TEMPLATE.read_text(encoding="utf-8").splitlines(), [",".join(ANNOTATION_COLUMNS)])

    def test_valid_double_reviewed_record_is_approved(self):
        state, issues = assess(frame(record(1)), today=TODAY)
        self.assertEqual(issues, [])
        self.assertTrue(state.loc[0, "approved"] and state.loc[0, "double_reviewed"])
        self.assertFalse(state.loc[0, "single"])

    def test_status_tracking(self):
        df = frame(
            record(1, label_1="", annotator_1="", label_2="", annotator_2="", adjudicator="",
                   adjudicated_label="", review_status=""),                       # collected only
            record(2, label_2="", annotator_2="", adjudicator="", adjudicated_label="",
                   review_status="pending"),                                      # one label
            record(3, adjudicator="", adjudicated_label="", review_status="pending"),  # two labels
            record(4, review_status="rejected"),
            record(5),
        )
        t = progress(df, today=TODAY)["totals"]
        self.assertEqual((t["collected"], t["annotated"], t["independently_reviewed"], t["adjudicated"]),
                         (5, 3, 2, 1))
        self.assertEqual((t["pending_review"], t["rejected"], t["approved"]), (3, 1, 1))
        self.assertEqual(t["approved"] + t["approval_blocked"] + t["pending_review"] + t["rejected"],
                         t["collected"])

    def test_agreement_and_disagreement(self):
        df = frame(record(1), record(2, label_2="mixed", adjudicated_label="", review_status="pending"))
        t = progress(df, today=TODAY)["totals"]
        self.assertEqual((t["agreements"], t["disagreements"]), (1, 1))
        self.assertIn("syn-0002: annotators disagree; needs adjudication", problems(df))

    def test_disagreement_resolved_by_adjudication(self):
        df = frame(record(1, label_1="positive", label_2="mixed", adjudicated_label="mixed",
                          notes="adjudication: praise and complaint both present"))
        state, issues = assess(df, today=TODAY)
        self.assertEqual(issues, [])
        self.assertTrue(state.loc[0, "approved"] and state.loc[0, "disagreement"])

    def test_disagreement_is_never_silently_resolved(self):
        # Marked approved without an adjudicated label: blocked, not resolved by picking a label.
        df = frame(record(1, label_2="negative", adjudicated_label=""))
        state, _ = assess(df, today=TODAY)
        self.assertFalse(state.loc[0, "approved"])
        self.assertTrue(state.loc[0, "approval_blocked"])
        self.assertTrue(export_canonical(df, today=TODAY).empty)

    def test_adjudication_requirements(self):
        self.assertIn("syn-0001: approved without an adjudicator", problems(frame(record(1, adjudicator=""))))
        self.assertIn("syn-0001: approved without a valid adjudicated_label",
                      problems(frame(record(1, adjudicated_label=""))))

    def test_approved_needs_two_independent_annotators(self):
        p = problems(frame(record(1, label_2="", annotator_2="")))
        self.assertTrue(any("needs two independent annotator labels" in x for x in p), p)
        p = problems(frame(record(1, annotator_2="a1")))  # same person, different case
        self.assertTrue(any("not independent" in x for x in p), p)

    def test_single_reviewed_records(self):
        single = record(1, label_2="", annotator_2="", review_status="approved_single_review")
        df = frame(single, record(2))
        state, issues = assess(df, today=TODAY)
        self.assertEqual(issues, [])
        self.assertTrue(state.loc[0, "approved"] and state.loc[0, "single"])
        self.assertFalse(state.loc[0, "double_reviewed"])
        self.assertEqual(progress(df, today=TODAY)["totals"]["approved_single_review"], 1)
        self.assertEqual(list(export_canonical(df, today=TODAY)["comment_id"]), ["syn-0002"])
        self.assertEqual(len(export_canonical(df, include_single_review=True, today=TODAY)), 2)
        # A record with a second label must not be marked single-reviewed.
        self.assertTrue(any("use 'approved'" in x for x in
                            problems(frame(record(1, review_status="approved_single_review")))))

    def test_uncertain_records_are_not_approved(self):
        df = frame(record(1, uncertain="yes"), record(2, uncertain="yes", label_1="", adjudicated_label="",
                                                      label_2="", adjudicator="", review_status="pending"))
        state, issues = assess(df, today=TODAY)
        self.assertFalse(state["approved"].any())
        self.assertEqual(progress(df, today=TODAY)["totals"]["uncertain"], 2)
        self.assertIn("syn-0001: flagged uncertain; resolve before approval", [f"{i['record']}: {i['problem']}"
                                                                              for i in issues])

    def test_invalid_labels_and_languages(self):
        p = problems(frame(record(1, label_1="Positive"), record(2, language="fr"),
                           record(3, adjudicated_label="happy"), record(4, review_status="done")))
        for expected in ("syn-0001: invalid label_1 (use one of: positive, negative, neutral, mixed)", "syn-0002: missing or unsupported language",
                         "syn-0003: invalid adjudicated_label (use one of: positive, negative, neutral, mixed)", "syn-0004: invalid review_status (use one of: pending, approved, approved_single_review, rejected)"):
            self.assertIn(expected, p)

    def test_missing_and_duplicate_ids(self):
        df = frame(record(1, comment_id=""), record(2), record(3, comment_id="syn-0002"))
        p = problems(df)
        self.assertIn("line 2: missing comment_id", p)
        self.assertEqual(p.count("syn-0002: duplicate comment_id"), 2)
        self.assertEqual(progress(df, today=TODAY)["totals"]["approved"], 0)

    def test_empty_text(self):
        self.assertIn("syn-0001: empty text", problems(frame(record(1, text="   "))))

    def test_unicode_nfc_duplicates_detected(self):
        for a, b in ((ES_NFC, ES_NFD), (HI_NFC, HI_NFD)):
            self.assertNotEqual(a, b)
            p = problems(frame(record(1, text=a), record(2, text=b.upper() + "  ")))
            self.assertIn("syn-0001: duplicate text (same after case, spacing and Unicode normalisation)", p)

    def test_rejected_duplicate_does_not_block_the_kept_copy(self):
        df = frame(record(1, text=ES_NFC), record(2, text=ES_NFD, review_status="rejected"))
        self.assertEqual(problems(df), [])

    def test_provenance_required(self):
        df = frame(record(1, source_category="", collection_method="", collection_date="16/11/2026"),
                   record(2, collection_date="2027-01-01"), record(3, permission_status="unknown"),
                   record(4, anonymized="no"), record(5, permission_status="public"))
        p = problems(df)
        for expected in ("syn-0001: missing source_category", "syn-0001: missing collection_method",
                         "syn-0001: missing or invalid collection_date (use YYYY-MM-DD)",
                         "syn-0002: collection_date is in the future", "syn-0004: approved but anonymized is 'no'",
                         "syn-0005: invalid permission_status (use one of: granted, licensed, pending, unknown, denied)"):
            self.assertIn(expected, p)
        self.assertTrue(any(x.startswith("syn-0003: approved but permission_status") for x in p))
        self.assertEqual(progress(df, today=TODAY)["totals"]["approved"], 0)

    def test_missing_columns_rejected(self):
        with self.assertRaises(AnnotationFileError):
            assess(frame(record(1)).drop(columns=["label_2"]))

    def test_empty_working_file(self):
        t = progress(frame(), today=TODAY)["totals"]
        self.assertEqual((t["collected"], t["approved"]), (0, 0))


class AdjudicationNoteTests(unittest.TestCase):
    OVERRIDE = "adjudicated_label overrides both annotators' agreed label; explain why in notes"
    DISAGREE = "disagreement resolved without an explanation in notes"
    SOLE = "adjudicated_label differs from the only annotator's label; explain why in notes"
    SINGLE = dict(label_2="", annotator_2="", review_status="approved_single_review")
    # Notes a tool writes during import or transfer; none of them is an adjudicator's explanation.
    GENERATED = [
        "from twitter_x_196_batch.csv",
        "source #3; source-provided sentiment (unverified, not an annotation): negative",
        "canonical source: no provenance, permission or anonymisation recorded, fill these in before "
        "approval; source-provided sentiment (unverified, not an annotation): mixed",
        "UNRESOLVED DUPLICATE of pilot.csv:P-1",
        "reviewer note: sarcasm?",
        "from pilot.csv | source-provided sentiment (unverified, not an annotation): positive"
        " | UNRESOLVED DUPLICATE of b.csv:syn-0001 | reviewer note: praise is ironic",
    ]

    def approved(self, **kw):
        state, issues = assess(frame(record(1, **kw)), today=TODAY)
        return bool(state.loc[0, "approved"]), [i["problem"] for i in issues]

    def assert_blocked(self, message, **kw):
        ok, p = self.approved(**kw)
        self.assertFalse(ok)
        self.assertTrue(any(x.startswith(message) and "'adjudication: <reason>'" in x for x in p), p)

    def test_agreement_confirmed_needs_no_note(self):
        self.assertEqual(self.approved(), (True, []))
        # Generated notes do not get in the way of an ordinary approval either.
        self.assertEqual(self.approved(notes=self.GENERATED[-1]), (True, []))
        self.assertEqual(self.approved(notes=self.GENERATED[-1], **self.SINGLE), (True, []))

    def test_override_of_agreement_needs_note(self):
        self.assert_blocked(self.OVERRIDE, adjudicated_label="negative")
        # A justified override is kept as entered, not changed back.
        df = frame(record(1, adjudicated_label="negative", notes="adjudication: sarcasm, praise is ironic"))
        self.assertEqual(assess(df, today=TODAY)[1], [])
        self.assertEqual(list(export_canonical(df, today=TODAY)["sentiment"]), ["negative"])

    def test_disagreement_resolution_needs_note(self):
        self.assert_blocked(self.DISAGREE, label_2="negative", adjudicated_label="negative")
        self.assertEqual(self.approved(label_2="negative", adjudicated_label="mixed",
                                       notes="adjudication: both present"), (True, []))

    def test_single_review_discrepancy_needs_note(self):
        self.assertEqual(self.approved(**self.SINGLE), (True, []))
        self.assert_blocked(self.SOLE, adjudicated_label="neutral", **self.SINGLE)
        df = frame(record(1, adjudicated_label="neutral", notes="adjudication: question only", **self.SINGLE))
        state, issues = assess(df, today=TODAY)
        self.assertEqual(issues, [])
        self.assertTrue(state.loc[0, "single"])
        self.assertFalse(state.loc[0, "double_reviewed"] or state.loc[0, "disagreement"])
        # Single-reviewed records stay out of the default export.
        self.assertEqual(len(export_canonical(df, today=TODAY)), 0)
        self.assertEqual(len(export_canonical(df, include_single_review=True, today=TODAY)), 1)

    def test_generated_notes_never_count_as_an_explanation(self):
        cases = [(self.OVERRIDE, {"adjudicated_label": "negative"}),
                 (self.DISAGREE, {"label_2": "negative", "adjudicated_label": "negative"}),
                 (self.SOLE, {"adjudicated_label": "neutral", **self.SINGLE})]
        for message, kw in cases:
            for notes in self.GENERATED:
                with self.subTest(message=message, notes=notes):
                    self.assert_blocked(message, notes=notes, **kw)

    def test_blank_or_unmarked_explanations_fail(self):
        for notes in ["", "   ", "adjudication:", "adjudication:    ", "adjudication: | from x.csv",
                      "sarcasm: praise is ironic", "reviewer note: adjudication: x",
                      "from x.csv adjudication: x"]:
            with self.subTest(notes=notes):
                self.assert_blocked(self.SOLE, adjudicated_label="neutral", notes=notes, **self.SINGLE)

    def test_explanation_added_to_generated_notes_passes(self):
        notes = self.GENERATED[-1] + " | adjudication: the praise is sarcastic"
        self.assertEqual(self.approved(adjudicated_label="negative", notes=notes, **self.SINGLE), (True, []))
        self.assertEqual(self.approved(adjudicated_label="negative", notes="Adjudication: ironic"), (True, []))

    def test_explanation_never_unblocks_uncertain_or_duplicates(self):
        ok, p = self.approved(uncertain="yes", adjudicated_label="negative", notes="adjudication: ironic")
        self.assertFalse(ok)
        self.assertIn("flagged uncertain; resolve before approval", p)
        dup = dict(adjudicated_label="negative", notes="adjudication: ironic", **self.SINGLE)
        state, _ = assess(frame(record(1, **dup), record(2, text="Synthetic comment number 1.", **dup)),
                          today=TODAY)
        self.assertFalse(state["approved"].any())



class ProgressCountTests(unittest.TestCase):
    def test_invalid_status_and_language_are_accounted_for(self):
        df = frame(record(1), record(2, review_status="done"), record(3, review_status="Approved"),
                   record(4, language="fr"), record(5, language=""), record(6, language="fr", review_status="pending"))
        r = progress(df, today=TODAY)
        t = r["totals"]
        self.assertEqual(t["invalid_status"], 2)
        self.assertEqual(t["missing_or_unsupported_language"], 3)
        self.assertEqual(t["approved"] + t["approval_blocked"] + t["pending_review"] + t["rejected"]
                         + t["invalid_status"], t["collected"])
        self.assertEqual(sum(row["collected"] for row in r["by_language"].values()), t["collected"])
        self.assertEqual(r["by_language"]["missing_or_unsupported"]["collected"], 3)
        # Invalid rows never inflate review or approval counts: only syn-0001 counts.
        for key in ("approved", "independently_reviewed", "adjudicated", "annotated", "agreements"):
            self.assertEqual(t[key], 1, key)
        self.assertEqual(t["records_with_problems"], 5)
        self.assertEqual(sum(sum(row.values()) for row in r["approved_by_language_and_label"].values()), 1)
        p = {f"{i['record']}: {i['problem']}" for i in r["issues"]}
        for expected in ("syn-0002: invalid review_status (use one of: pending, approved, approved_single_review, rejected)", "syn-0003: invalid review_status (use one of: pending, approved, approved_single_review, rejected)",
                         "syn-0004: missing or unsupported language", "syn-0005: missing or unsupported language"):
            self.assertIn(expected, p)

    def test_markdown_lists_every_total(self):
        from scripts.annotation_progress import TOTAL_LABELS, render_markdown
        report = progress(frame(record(1), record(2, language="fr")), today=TODAY)
        self.assertEqual(set(TOTAL_LABELS), set(report["totals"]))
        md = render_markdown(report)
        for key, label in TOTAL_LABELS.items():
            self.assertIn(f"| {label} | {report['totals'][key]} |", md)
        self.assertIn("| missing_or_unsupported | 1 |", md)

    def test_per_language_and_label_counts_and_gaps(self):
        df = frame(record(1), record(2, language="hi", label_1="mixed", label_2="mixed", adjudicated_label="mixed"),
                   record(3, language="hi", label_1="mixed", label_2="mixed", adjudicated_label="mixed"),
                   record(4, language="ru", review_status="pending"))       # pending: not counted
        r = progress(df, today=TODAY)
        self.assertEqual(r["approved_by_language_and_label"]["en"]["positive"], 1)
        self.assertEqual(r["approved_by_language_and_label"]["hi"]["mixed"], 2)
        self.assertEqual(r["remaining_to_target"]["hi"]["mixed"], TARGET_PER_CELL - 2)
        self.assertEqual(r["approved_by_language_and_label"]["ru"]["positive"], 0)
        self.assertEqual(r["by_language"]["ru"], {"collected": 1, "annotated": 1, "approved": 0,
                                                  "approved_single_review": 0})
        gaps = {(g["language"], g["label"]): g["status"] for g in r["gaps"]}
        self.assertEqual(len(gaps), 16)  # every cell is below 60
        self.assertEqual(gaps[("hi", "mixed")], "below target")
        self.assertEqual(gaps[("es", "neutral")], "empty")

    def test_unresolved_records_excluded_from_approved_counts(self):
        df = frame(record(1), record(2, review_status="pending"), record(3, review_status="rejected"),
                   record(4, uncertain="yes"), record(5, label_2="negative", adjudicated_label=""))
        r = progress(df, today=TODAY)
        self.assertEqual(r["totals"]["approved"], 1)
        self.assertEqual(r["approved_by_language_and_label"]["en"]["positive"], 1)


class ExportTests(unittest.TestCase):
    def test_canonical_export_preserves_text_exactly(self):
        texts = ["  Synthetic, \"quoted\"; with spacing  ", ES_NFD, HI_NFD, "Синтетический: всё хорошо", "NA"]
        df = frame(*[record(i, text=t, language=lg) for i, (t, lg) in
                     enumerate(zip(texts, ["en", "es", "hi", "ru", "en"]))],
                   record(9, review_status="pending"))
        out = export_canonical(df, today=TODAY)
        self.assertEqual(list(out.columns), REQUIRED_COLUMNS)
        self.assertEqual(list(out["text"]), texts)  # unchanged: no strip, no NFC
        self.assertEqual(set(out["sentiment"]), {"positive"})
        self.assertEqual(validate(out)[0], [])


def data_tempdir():
    """Exports may only go under data/, so fixtures live in a throwaway folder there."""
    return tempfile.TemporaryDirectory(dir=ROOT / "data", prefix="_test_")


def run_script(name, *args):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / name), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8")


class ScriptTests(unittest.TestCase):
    """Runs the command-line tools on a small synthetic fixture."""

    SECRET = "Synthetic secret-looking text 7c1f"

    def setUp(self):
        self._tmp = data_tempdir()
        self.tmp = Path(self._tmp.name)
        self.work = self.tmp / "annotations.csv"
        frame(record(1, text=self.SECRET), record(2, text=ES_NFD, language="es"),
              record(3, review_status="pending"), record(4, label_2="mixed", adjudicated_label="",
                                                         review_status="pending"),
              record(5, label_2="", annotator_2="", review_status="approved_single_review")
              ).to_csv(self.work, index=False, encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_progress_report_has_counts_but_no_text(self):
        js, md = self.tmp / "p.json", self.tmp / "p.md"
        result = run_script("annotation_progress.py", self.work, "--json", js, "--markdown", md)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(js.read_text(encoding="utf-8"))
        self.assertEqual(report["totals"]["approved"], 3)
        self.assertEqual(report["totals"]["approved_single_review"], 1)
        self.assertEqual(report["totals"]["disagreements"], 1)
        self.assertIn({"record": "syn-0004", "problem": "annotators disagree; needs adjudication"},
                      report["issues"])
        self.assertIn("- syn-0004: annotators disagree", result.stdout)
        for output in (result.stdout, md.read_text(encoding="utf-8"), js.read_text(encoding="utf-8")):
            for i in range(1, 6):
                self.assertNotIn(f"Synthetic comment number {i}", output)
            self.assertNotIn(self.SECRET, output)
            self.assertNotIn("envi", output)
        # Never overwrites an existing report.
        self.assertEqual(run_script("annotation_progress.py", self.work, "--json", js).returncode, 1)

    def test_export_then_validate(self):
        out = self.tmp / "canonical.csv"
        result = run_script("export_annotations.py", self.work, out)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(self.SECRET, result.stdout)
        exported = pd.read_csv(out, dtype=str, keep_default_na=False, encoding="utf-8")
        self.assertEqual(list(exported["comment_id"]), ["syn-0001", "syn-0002"])  # single-reviewed left out
        self.assertEqual(exported.loc[1, "text"], ES_NFD)
        self.assertEqual(run_script("validate_dataset.py", out).returncode, 0)
        self.assertEqual(run_script("export_annotations.py", self.work, out).returncode, 1)  # exists

        out2 = self.tmp / "with_single.csv"
        self.assertEqual(run_script("export_annotations.py", self.work, out2,
                                    "--include-single-reviewed").returncode, 0)
        self.assertEqual(len(pd.read_csv(out2, dtype=str)), 3)

    def test_export_refuses_locations_outside_data(self):
        outside = Path(tempfile.gettempdir()) / f"centi_leak_{os.getpid()}.csv"
        for target in (ROOT / "docs" / "leak.csv", ROOT / "data" / "samples" / "leak.csv", outside):
            result = run_script("export_annotations.py", self.work, target)
            self.assertEqual(result.returncode, 1)
            self.assertIn("must be a file under data/", result.stderr)
            self.assertFalse(target.exists())


SINGLE = dict(label_2="", annotator_2="", review_status="approved_single_review")


class ExportSafetyTests(unittest.TestCase):
    """Single-review bypass attempts, path checks, and failure handling of the exporter."""

    def setUp(self):
        self._tmp = data_tempdir()
        self.tmp = Path(self._tmp.name)
        self.work = self.tmp / "annotations.csv"
        self.texts = {"syn-0001": "Synthetic: शानदार डिलीवरी, धन्यवाद",
                      "syn-0002": "Синтетический отзыв: всё отлично",
                      "syn-0003": "Sintético: la cámara es buenísima, ¡señor!"}
        frame(*[record(i + 1, text=t, language=lg) for i, (t, lg) in
                enumerate(zip(self.texts.values(), ["hi", "ru", "es"]))]).to_csv(self.work, index=False,
                                                                                encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def leftovers(self, folder):
        return sorted(p.name for p in folder.iterdir() if p.name.endswith(".tmp.csv"))

    def test_include_single_reviewed_does_not_bypass_checks(self):
        blocked = [record(1, permission_status="unknown", **SINGLE), record(2, permission_status="", **SINGLE),
                   record(3, anonymized="no", **SINGLE), record(4, adjudicated_label="", **SINGLE),
                   record(5, adjudicator="", **SINGLE), record(6, uncertain="yes", **SINGLE),
                   record(7, comment_id="", **SINGLE), record(8, comment_id="syn-0009", **SINGLE),
                   record(9, **SINGLE), record(10, text="Same text", **SINGLE),
                   record(11, text="  same TEXT ", **SINGLE), record(12, language="fr", **SINGLE),
                   record(13, review_status="Approved_Single_Review", label_2="", annotator_2="")]
        out = export_canonical(frame(*blocked), include_single_review=True, today=TODAY)
        self.assertTrue(out.empty, list(out["comment_id"]))

    def test_tracked_locations_refused_including_traversal(self):
        from scripts.export_annotations import location_problem
        for bad in (ROOT / "data" / ".." / "docs" / "x.csv", ROOT / "data" / "samples" / ".." / ".." / "x.csv",
                    ROOT / "data" / "datasets" / ".." / ".." / "x.csv", ROOT / "data" / "samples" / "x.csv",
                    ROOT / "data" / "samples" / "sub" / "x.csv", ROOT / "x.csv", ROOT / "data" / "samples",
                    ROOT / "data", ROOT.parent / "x.csv", Path(tempfile.gettempdir()) / "x.csv"):
            self.assertIsNotNone(location_problem(bad), bad)
        for ok in (ROOT / "data" / "datasets" / "x.csv", ROOT / "data" / "other" / "deep" / "x.csv",
                   ROOT / "data" / "samples" / ".." / "datasets" / "x.csv"):
            self.assertIsNone(location_problem(ok), ok)

    def test_valid_export_into_data_datasets(self):
        datasets = ROOT / "data" / "datasets"
        created = not datasets.exists()
        datasets.mkdir(exist_ok=True)
        try:
            with tempfile.TemporaryDirectory(dir=datasets, prefix="_test_") as d:
                out = Path(d) / "canonical.csv"
                result = run_script("export_annotations.py", self.work, out)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(len(pd.read_csv(out, dtype=str)), 3)
                self.assertEqual(self.leftovers(Path(d)), [])
        finally:
            if created:
                datasets.rmdir()  # only if this test created it and it is empty again

    @unittest.skipUnless(os.name == "nt", "case-insensitive paths are a Windows behaviour")
    def test_uppercase_path_components_refused(self):
        from scripts.export_annotations import location_problem
        upper = Path(str(ROOT).upper()) / "DATA" / "SAMPLES" / "X.CSV"
        self.assertIsNotNone(location_problem(upper))
        self.assertIsNotNone(location_problem(Path(str(ROOT).upper()) / "DOCS" / "X.CSV"))

    def test_link_inside_data_cannot_escape(self):
        from scripts.export_annotations import location_problem
        outside = tempfile.TemporaryDirectory(prefix="centi_outside_")  # outside the repository
        self.addCleanup(outside.cleanup)
        for target in (ROOT / "docs", ROOT / "data" / "samples", Path(outside.name)):
            with self.subTest(target=target):
                link = self.tmp / "link"  # inside data/, removed with self.tmp
                try:
                    try:
                        os.symlink(target, link, target_is_directory=True)
                    except (OSError, NotImplementedError):
                        try:
                            import _winapi
                            _winapi.CreateJunction(str(target), str(link))
                        except (ImportError, AttributeError, OSError):
                            self.skipTest("cannot create symlinks or junctions here")
                    self.assertIsNotNone(location_problem(link / "leak.csv"))
                    result = run_script("export_annotations.py", self.work, link / "leak.csv")
                    self.assertEqual(result.returncode, 1)
                    self.assertFalse((target / "leak.csv").exists())
                finally:
                    if os.path.lexists(link):  # removes the link only, never the target's contents
                        os.rmdir(link) if os.name == "nt" else os.unlink(link)

    def test_folder_swapped_for_link_before_publish_is_refused(self):
        out = self.tmp / "swap" / "race.csv"
        with mock.patch("scripts.export_annotations.location_problem",
                        side_effect=[None, "the output must be a file under data/"]):
            self.assert_failed_cleanly(self.run_main(out), out)

    def test_empty_eligible_export_writes_nothing(self):
        work = self.tmp / "pending.csv"
        frame(record(1, review_status="pending"), record(2, **SINGLE)).to_csv(work, index=False, encoding="utf-8")
        out = self.tmp / "out" / "empty.csv"
        result = run_script("export_annotations.py", work, out)
        self.assertEqual(result.returncode, 1)
        self.assertIn("no records to export", result.stderr)
        self.assertFalse(out.exists())

    def test_existing_output_unchanged(self):
        out = self.tmp / "existing.csv"
        out.write_bytes(b"keep me\n")
        self.assertEqual(run_script("export_annotations.py", self.work, out).returncode, 1)
        self.assertEqual(out.read_bytes(), b"keep me\n")

    def test_unicode_text_and_ids_preserved_exactly(self):
        out = self.tmp / "canonical.csv"
        self.assertEqual(run_script("export_annotations.py", self.work, out).returncode, 0)
        exported = pd.read_csv(out, dtype=str, keep_default_na=False, encoding="utf-8")
        self.assertEqual(dict(zip(exported["comment_id"], exported["text"])), self.texts)
        self.assertEqual(self.leftovers(self.tmp), [])

    def run_main(self, out):
        from scripts import export_annotations
        with mock.patch("sys.stderr"), mock.patch("sys.stdout"):
            return export_annotations.main([str(self.work), str(out)])

    def assert_failed_cleanly(self, code, out, before=None):
        self.assertEqual(code, 1)
        if before is None:
            self.assertFalse(out.exists())
        else:
            self.assertEqual(out.read_bytes(), before)
        self.assertEqual(self.leftovers(out.parent), [])

    def test_write_failure_leaves_no_file(self):
        out = self.tmp / "w.csv"
        real = pd.DataFrame.to_csv

        def partial_then_fail(df, f, **kw):
            real(df.head(1), f, **kw)
            raise OSError("disk full (simulated)")
        with mock.patch.object(pd.DataFrame, "to_csv", partial_then_fail):
            self.assert_failed_cleanly(self.run_main(out), out)

    def test_validation_failure_leaves_no_file(self):
        out = self.tmp / "v.csv"
        with mock.patch("scripts.export_annotations.validate", return_value=(["simulated error"], [])):
            self.assert_failed_cleanly(self.run_main(out), out)

    def test_publication_failure_leaves_no_file(self):
        out = self.tmp / "p.csv"
        with mock.patch("scripts.export_annotations.os.link", side_effect=OSError("links unsupported")):
            self.assert_failed_cleanly(self.run_main(out), out)

    def test_destination_created_during_export_is_not_overwritten(self):
        from scripts import export_annotations
        out = self.tmp / "race.csv"
        real_validate = export_annotations.validate

        def create_dest_then_validate(df):
            out.write_bytes(b"created by someone else\n")
            return real_validate(df)
        with mock.patch("scripts.export_annotations.validate", create_dest_then_validate):
            self.assert_failed_cleanly(self.run_main(out), out, before=b"created by someone else\n")


if __name__ == "__main__":
    unittest.main()
