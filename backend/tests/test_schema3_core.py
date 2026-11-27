"""P8 core: schema 3 definition and assessment in annotation.py. Synthetic records only; no real comments."""

import unittest
from datetime import date

import pandas as pd

from backend.app.services.annotation import (
    ANNOTATION_COLUMNS, ANNOTATION_SCHEMA, ANNOTATION_SCHEMA_3, BLIND_EXCLUDED_COLUMNS, SCHEMA3_COLUMNS,
    AnnotationFileError, assess, export_canonical, pipeline_counts, progress, schema_of,
)
from backend.tests.isolation import isolated

TODAY = date(2026, 11, 16)
# Copied from docs/evaluation/templates/annotation_schema3_template.csv; written out so a schema change fails here.
TEMPLATE3_HEADER = ("comment_id,text,language,source_category,collection_date,source_reference,anonymized,"
                    "collection_method,source_decision_record_id,original_collection_date,acquisition_date,"
                    "source_sentiment_label,annotator_1,label_1,uncertain_1,annotator_2,label_2,uncertain_2,adjudicator,"
                    "adjudicated_label,uncertain_adj,review_status,notes")


def setUpModule():
    unittest.enterModuleContext(isolated())


def row(i: int, **kw) -> dict:
    r = {c: "" for c in SCHEMA3_COLUMNS}
    r.update(comment_id=f"syn3-{i:04d}", text=f"Synthetic schema three comment number {i}.", language="en",
             source_category="forum", collection_date="2020-01-01", anonymized="not_needed",
             collection_method="manual copy", source_decision_record_id="SDR-001",
             original_collection_date="unknown", acquisition_date="2026-01-01", source_sentiment_label="negative",
             annotator_1="ann-a", label_1="positive", annotator_2="ann-b", label_2="positive",
             adjudicator="adj-c", adjudicated_label="positive", review_status="approved")
    r.update(kw)
    return r


def frame(*rows) -> pd.DataFrame:
    return pd.DataFrame(list(rows), columns=SCHEMA3_COLUMNS).astype(str)


def problems(df) -> list[str]:
    return [i["problem"] for i in assess(df, TODAY)[1]]


class Schema3DefinitionTests(unittest.TestCase):
    def test_columns_match_the_approved_blank_template(self):
        self.assertEqual(TEMPLATE3_HEADER.split(","), SCHEMA3_COLUMNS)
        self.assertEqual(len(SCHEMA3_COLUMNS), 23)

    def test_schema_detection_is_by_exact_column_set(self):
        self.assertEqual(schema_of(ANNOTATION_COLUMNS), ANNOTATION_SCHEMA)
        self.assertEqual(schema_of(reversed(SCHEMA3_COLUMNS)), ANNOTATION_SCHEMA_3)
        self.assertIsNone(schema_of(SCHEMA3_COLUMNS[:-1]))
        self.assertIsNone(schema_of(SCHEMA3_COLUMNS + ["extra"]))
        self.assertIsNone(schema_of(ANNOTATION_COLUMNS + ["source_sentiment_label"]))

    def test_blind_exclusions_are_schema3_columns(self):
        self.assertTrue(set(BLIND_EXCLUDED_COLUMNS) <= set(SCHEMA3_COLUMNS) - set(ANNOTATION_COLUMNS))


class Schema3AssessTests(unittest.TestCase):
    def test_valid_record_is_approved(self):
        df = frame(row(1))
        self.assertEqual(problems(df), [])
        self.assertTrue(assess(df, TODAY)[0]["approved"].all())

    def test_partial_schema3_columns_still_refused(self):
        df = frame(row(1)).drop(columns=["acquisition_date"])
        with self.assertRaisesRegex(AnnotationFileError, "unexpected column|Missing annotation column"):
            assess(df, TODAY)

    def test_source_fields_are_checked(self):
        df = frame(row(1, source_decision_record_id=" ", original_collection_date="2019-13-01",
                        acquisition_date="unknown"))
        found = problems(df)
        self.assertIn("missing source_decision_record_id", found)
        self.assertIn("missing or invalid original_collection_date (use YYYY-MM-DD or unknown)", found)
        self.assertIn("missing or invalid acquisition_date (use YYYY-MM-DD)", found)
        self.assertIn("acquisition_date is in the future", problems(frame(row(1, acquisition_date="2027-01-01"))))

    def test_collection_date_unknown_still_refused_before_p9(self):
        self.assertIn("missing or invalid collection_date (use YYYY-MM-DD)",
                      problems(frame(row(1, collection_date="unknown"))))

    def test_rejected_records_skip_source_checks(self):
        self.assertEqual(problems(frame(row(1, review_status="rejected", acquisition_date=""))), [])

    def test_labels_before_privacy_clearance_are_flagged(self):
        msg = "labelled before privacy review was applied (anonymized must be yes or not_needed)"
        for anonymized in ("no", ""):
            self.assertIn(msg, problems(frame(row(1, anonymized=anonymized, review_status="pending",
                                                  adjudicator="", adjudicated_label=""))))
        unlabelled = row(1, anonymized="no", review_status="pending", annotator_1="", label_1="", annotator_2="",
                         label_2="", adjudicator="", adjudicated_label="")
        self.assertNotIn(msg, problems(frame(unlabelled)))

    def test_source_label_is_never_read(self):
        """Changing only source_sentiment_label changes no assessment, count or export."""
        a = frame(row(1), row(2, label_2="negative", adjudicated_label="negative", notes="adjudication: synthetic"))
        outputs = []
        for value in ("negative", "positive", "", "not-a-label"):
            df = a.assign(source_sentiment_label=value)
            state, issues = assess(df, TODAY)
            outputs.append((state.to_json(), issues, progress(df, today=TODAY), pipeline_counts(df, TODAY)))
        self.assertTrue(all(o == outputs[0] for o in outputs))

    def test_export_is_canonical_and_ignores_source_label(self):
        from backend.tests.registry_sandbox import sandbox
        with sandbox():
            df = frame(row(1), row(2))
            out = export_canonical(df, today=TODAY)
            self.assertEqual(list(out.columns), ["comment_id", "text", "language", "sentiment"])
            self.assertEqual(list(out["sentiment"]), ["positive", "positive"])
            pd.testing.assert_frame_equal(out, export_canonical(df.assign(source_sentiment_label="neutral"),
                                                                today=TODAY))


class Schema2UnchangedTests(unittest.TestCase):
    def test_schema2_does_not_get_schema3_checks(self):
        r = {k: v for k, v in row(1, anonymized="no", review_status="pending", adjudicator="",
                                  adjudicated_label="").items() if k in ANNOTATION_COLUMNS}
        found = problems(pd.DataFrame([r], columns=ANNOTATION_COLUMNS).astype(str))
        self.assertFalse(any("privacy review was applied" in p or "source_decision" in p for p in found))


if __name__ == "__main__":
    unittest.main()


class Schema3Uncertainty(unittest.TestCase):
    """uncertain_1 / uncertain_2 / uncertain_adj (owner decisions 2026-11-27)."""

    def test_uncertain_response_is_a_review_that_needs_adjudication(self):
        unsure = dict(label_2="", uncertain_2="yes", adjudicated_label="")
        state, issues = assess(frame(row(1, review_status="", **unsure)), TODAY)
        self.assertTrue(state["double_reviewed"][0])
        self.assertTrue(state["disagreement"][0])
        self.assertIn("annotators disagree; needs adjudication", [i["problem"] for i in issues])
        done = row(1, **{**unsure, "adjudicated_label": "neutral", "notes": "adjudication: no opinion"})
        self.assertTrue(assess(frame(done), TODAY)[0]["approved"][0])  # two responses, explained
        self.assertTrue(assess(frame({**done, "uncertain_1": "yes", "label_1": ""}), TODAY)[0]["approved"][0])
        self.assertIn("has two independent responses",
                      " ".join(problems(frame({**done, "review_status": "approved_single_review"}))))

    def test_malformed_responses_are_flagged(self):
        found = " ".join(problems(frame(row(1, uncertain_1="yes"), row(2, label_2=""),
                                        row(3, annotator_2="", label_2="", uncertain_2="no"),
                                        row(4, uncertain_1="maybe"))))
        for msg in ("uncertain_1=yes must leave label_1 empty", "annotator_2 gave no label_2",
                    "uncertain_2 has no annotator_2", "invalid uncertain_1"):
            self.assertIn(msg, found)

    def test_adjudicator_uncertain_is_never_approved(self):
        r = row(1, uncertain_adj="yes", adjudicated_label="")
        self.assertFalse(assess(frame(r), TODAY)[0]["approved"][0])
        self.assertIn("this record must be rejected", " ".join(problems(frame(r))))
        self.assertEqual(problems(frame({**r, "review_status": "rejected"})), [])
        self.assertIn("uncertain_adj=yes must leave adjudicated_label empty",
                      " ".join(problems(frame(row(1, uncertain_adj="yes")))))

    def test_agreement_population_and_categories(self):
        from backend.app.services.annotation import KAPPA_CATEGORIES, agreement
        self.assertEqual(KAPPA_CATEGORIES, ["positive", "negative", "neutral", "mixed", "uncertain"])
        df = frame(row(1), row(2, label_1="negative", label_2="negative", review_status="rejected"),
                   row(3, label_1="", uncertain_1="yes", label_2="", uncertain_2="yes"),
                   row(4, label_2="", annotator_2=""),                  # incomplete pair
                   row(5, annotator_2="ANN-A"),                         # same person: incomplete
                   row(6, annotator_1="", label_1="", annotator_2="", label_2=""))  # no response at all
        k = agreement(df)
        self.assertEqual((k["value"], k["records"], k["incomplete_pairs"]), (1.0, 3, 2))
        adjudicated = df.assign(adjudicated_label="mixed", uncertain_adj="yes", adjudicator="adj-x")
        self.assertEqual(agreement(adjudicated), k)  # adjudication never read
        self.assertIsNone(agreement(frame(row(1)))["value"])  # one category: undefined
        with self.assertRaises(AnnotationFileError):
            agreement(pd.DataFrame(columns=ANNOTATION_COLUMNS))
