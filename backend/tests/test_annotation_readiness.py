"""Annotation quality / training-readiness audit tests. Synthetic rows only; never the real datasets."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from backend.tests.synthetic_data import training_frame
from backend.tests.test_annotation import frame, record
from backend.app.services.evaluation import MIN_EVAL_PER_LABEL, MIN_EVAL_PER_LANGUAGE
from backend.tests.registry_sandbox import sandbox
from scripts import annotation_readiness as audit
from scripts.validate_dataset import MIN_TRAINING_ROWS, REQUIRED_COLUMNS

SOURCE_NOTE = "source #1; source-provided sentiment (unverified, not an annotation): positive"


def setUpModule():
    unittest.enterModuleContext(sandbox())


def approved(canonical):
    """Double-reviewed, approved annotation records carrying a canonical frame's labels."""
    return [record(i, comment_id=r.comment_id, text=r.text, language=r.language, label_1=r.sentiment,
                   label_2=r.sentiment, adjudicated_label=r.sentiment) for i, r in enumerate(canonical.itertuples())]


def english(per_label):
    df = training_frame(repeats=per_label)
    return df[df["language"] == "en"]


def pending(i, **kw):
    """An imported record awaiting review: no annotator labels, source label only in notes."""
    return record(i, annotator_1="", label_1="", annotator_2="", label_2="", adjudicator="",
                  adjudicated_label="", review_status="pending", notes=SOURCE_NOTE, **kw)


class ReadinessAuditTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def write(self, name, df):
        path = self.dir / name
        df.to_csv(path, index=False, encoding="utf-8")
        return path

    def report(self, *frames, single=False, policy="v1"):
        paths = [self.write(f"f{n}.csv", df) for n, df in enumerate(frames)]
        return audit.build_report(paths, single, policy)

    def run_main(self, *paths):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = audit.main([str(p) for p in paths])
        return code, out.getvalue()

    def test_source_labels_never_counted_as_reviewed(self):
        canonical = pd.DataFrame([("P-1", "Synthetic pilot text", "en", "negative")], columns=REQUIRED_COLUMNS)
        f = self.report(frame(pending(1), pending(2)), canonical)["files"]
        batch, pilot = f["f0.csv"], f["f1.csv"]
        self.assertEqual(sum(batch["reviewed_labels"].values()), 0)
        self.assertEqual((batch["eligible"], batch["status"]["annotated"]), (0, 0))
        self.assertEqual(sum(pilot["reviewed_labels"].values()), 0)
        self.assertEqual(pilot["unverified_labels"]["negative"], 1)
        self.assertEqual((pilot["eligible"], pilot["ineligible"]), (0, 1))

    def test_pending_excluded_and_status_counts(self):
        df = frame(record(1), pending(2), record(3, review_status="rejected"),
                   record(4, uncertain="yes", review_status="pending"))
        f = self.report(df)["files"]["f0.csv"]
        self.assertEqual(f["status"]["approved"], 1)
        self.assertEqual(f["status"]["pending_review"], 2)
        self.assertEqual((f["status"]["rejected"], f["status"]["uncertain"]), (1, 1))
        self.assertEqual(f["reviewed_labels"], {"positive": 1, "negative": 0, "neutral": 0, "mixed": 0})
        self.assertEqual((f["eligible"], f["ineligible"]), (1, 3))

    def test_missing_and_invalid_labels(self):
        df = frame(record(1, adjudicated_label=""), record(2, label_1="happy"))
        f = self.report(df)["files"]["f0.csv"]
        self.assertEqual(f["problems"]["approved without a valid adjudicated_label"], ["syn-0001"])
        self.assertEqual(f["problems"]["invalid label_1 (use one of: positive, negative, neutral, mixed)"], ["syn-0002"])
        self.assertEqual(f["eligible"], 0)

    def test_disagreement_adjudication_and_missing_explanation(self):
        df = frame(record(1, label_2="negative", adjudicated_label="", review_status="pending"),
                   record(2, label_2="negative", adjudicated_label="mixed"),  # resolved but no note
                   record(3, label_2="", annotator_2="", adjudicated_label="", review_status="pending"))
        f = self.report(df)["files"]["f0.csv"]
        self.assertEqual(f["disagreements"], ["syn-0001", "syn-0002"])
        self.assertEqual(f["needs_adjudication"], ["syn-0001", "syn-0003"])
        self.assertEqual(f["missing_explanation"], ["syn-0002"])

    def test_duplicates_within_and_across_files(self):
        dup = frame(record(1), record(2, text="  SYNTHETIC comment number 1. "), record(1))
        f = self.report(dup)["files"]["f0.csv"]
        self.assertIn("duplicate comment_id", f["problems"])
        self.assertEqual(len(f["problems"]["duplicate text (same after case, spacing and Unicode normalisation)"]), 3)
        canonical = pd.DataFrame([("P-1", "synthetic COMMENT number 5.", "en", "positive")], columns=REQUIRED_COLUMNS)
        r = self.report(frame(record(5)), canonical)
        [pair] = r["cross_file"]["pairs"]
        self.assertEqual((pair["id_a"], pair["id_b"], pair["match"]), ("syn-0005", "P-1", "normalised"))
        self.assertTrue(any("cross-file" in b for b in r["training"]["blockers"]))

    def test_language_distribution(self):
        df = frame(pending(1), pending(2, language="es"), pending(3, language="es"), pending(4, language="hi"))
        langs = self.report(df)["files"]["f0.csv"]["language"]
        self.assertEqual({lg: v["collected"] for lg, v in langs.items()},
                         {"en": 1, "hi": 1, "es": 2, "ru": 0, "missing_or_unsupported": 0})
        hi = [b for b in self.report(df, policy="multilingual")["training"]["blockers"]
              if b.startswith("language 'hi'")]
        self.assertIn("even full approval is insufficient for meaningful 'hi' evaluation", hi[0])
        v1 = self.report(df)["training"]["blockers"]  # English-only V1: other languages never block
        self.assertFalse([b for b in v1 if b.startswith(("language 'hi'", "language 'es'", "language 'ru'"))])
        self.assertTrue(any(b.startswith("language 'en': 0 eligible") for b in v1))

    def test_no_text_printed_and_inputs_unchanged(self):
        canonical = pd.DataFrame([("P-1", "Synthetic secret pilot words", "en", "negative")], columns=REQUIRED_COLUMNS)
        paths = [self.write("batch.csv", frame(pending(1), record(2, label_2="negative"))),
                 self.write("pilot.csv", canonical)]
        before = [p.read_bytes() for p in paths]
        code, out = self.run_main(*paths)
        self.assertEqual(code, 1)
        self.assertIn("RESULT: NOT READY", out)
        self.assertIn("Policy: v1 (languages required: en)", out)  # the default
        for text in ("Synthetic comment number", "Synthetic secret pilot words", "source #1"):
            self.assertNotIn(text, out)
        self.assertEqual([p.read_bytes() for p in paths], before)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["batch.csv", "pilot.csv"])

    def test_ready_only_with_enough_approved_records(self):
        rows = approved(training_frame(repeats=60))
        path = self.write("big.csv", frame(*rows))
        code, out = self.run_main(path, "--policy", "multilingual")
        self.assertEqual(code, 0, out)
        self.assertIn("RESULT: READY", out)
        # The same records, single-reviewed, stay ineligible unless explicitly included.
        single = frame(*[dict(r, annotator_2="", label_2="", review_status="approved_single_review") for r in rows])
        self.assertEqual(self.report(single, policy="multilingual")["training"]["eligible_records"], 0)
        self.assertTrue(self.report(single, single=True, policy="multilingual")["training"]["ready"])

    # --- Decision D8: English-only V1 readiness; the multilingual policy is kept for the future release ---

    def test_thresholds_unchanged(self):
        self.assertEqual((MIN_TRAINING_ROWS, audit.NEEDED_PER_LABEL, audit.NEEDED_PER_LANGUAGE), (400, 200, 200))
        self.assertEqual((MIN_EVAL_PER_LABEL, MIN_EVAL_PER_LANGUAGE), (30, 30))
        self.assertEqual(audit.POLICIES, {"v1": ["en"], "multilingual": ["en", "hi", "es", "ru"]})

    def test_v1_ready_without_other_languages_but_multilingual_still_needs_all_four(self):
        rows = approved(english(200))
        v1 = self.report(frame(*rows))["training"]
        self.assertTrue(v1["ready"], v1["blockers"])
        self.assertEqual((v1["eligible_records"], v1["eligible_outside_scope"]), (800, {}))
        multi = self.report(frame(*rows), policy="multilingual")["training"]
        self.assertFalse(multi["ready"])
        self.assertEqual({b.split(":")[0] for b in multi["blockers"] if b.startswith("language")},
                         {"language 'hi'", "language 'es'", "language 'ru'"})

    def test_non_english_records_cannot_inflate_english_counts(self):
        # 150 English + 50 Spanish per label: 200 per label only if Spanish were (wrongly) counted.
        df = training_frame(repeats=150)
        df = pd.concat([df[df["language"] == "en"],
                        df[(df["language"] == "es") & (df["comment_id"].str.rsplit("_", n=1).str[1].astype(int) < 50)]])
        rows = approved(df)
        v1 = self.report(frame(*rows))["training"]
        self.assertFalse(v1["ready"])
        self.assertEqual((v1["eligible_records"], v1["eligible_outside_scope"]), (600, {"es": 200}))
        for lb in ("positive", "negative", "neutral", "mixed"):
            self.assertTrue(any(b.startswith(f"label '{lb}': 150 eligible") for b in v1["blockers"]), lb)
        self.assertTrue(any(b.startswith("held-out data too small: validation has") for b in v1["blockers"]))
        multi = self.report(frame(*rows), policy="multilingual")["training"]
        self.assertFalse(any(b.startswith("label") for b in multi["blockers"]))  # Spanish counts only here

    def test_v1_still_requires_200_english_and_400_overall(self):
        rows = approved(english(40))
        blockers = self.report(frame(*rows))["training"]["blockers"]
        self.assertIn("only 160 eligible record(s) (< 400 minimum for a real experiment)", blockers)
        self.assertTrue(any(b.startswith("language 'en': 160 eligible (need about 200") for b in blockers))
        self.assertTrue(any(b.startswith("held-out data too small: test has") for b in blockers))

    def test_v1_requires_200_for_each_label(self):
        pool = english(200).reset_index(drop=True)
        self.assertTrue(audit.training_readiness(pool, {"en": 800}, [], audit.POLICIES["v1"])["ready"])
        for lb in ("positive", "negative", "neutral", "mixed"):
            with self.subTest(lb):
                short = pool.drop(pool.index[pool["sentiment"] == lb][:1]).reset_index(drop=True)
                r = audit.training_readiness(short, {"en": 799}, [], audit.POLICIES["v1"])
                self.assertFalse(r["ready"])
                self.assertTrue(any(b.startswith(f"label '{lb}': 199 eligible") for b in r["blockers"]))

    def test_v1_excludes_single_reviewed_records(self):
        rows = [dict(r, annotator_2="", label_2="", review_status="approved_single_review")
                for r in approved(english(200))]
        self.assertEqual(self.report(frame(*rows))["training"]["eligible_records"], 0)
        self.assertTrue(self.report(frame(*rows), single=True)["training"]["ready"])  # only when explicitly asked

    def test_bad_input_exit_2(self):
        ragged = self.dir / "ragged.csv"
        ragged.write_text("comment_id,text,language,sentiment\nP-1,a,en,negative,EXTRA\n", encoding="utf-8")
        extra = self.write("extra.csv", pd.DataFrame([("P-1", "x", "en", "negative", "y")],
                                                     columns=REQUIRED_COLUMNS + ["source"]))
        for bad in (self.dir / "missing.csv", ragged, extra):
            with self.subTest(bad.name):
                self.assertEqual(self.run_main(bad)[0], 2)


if __name__ == "__main__":
    unittest.main()
