"""Blind independent adjudication tests. Synthetic records only; no real comments."""

import contextlib
import io
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from backend.app.services.annotation import assess
from backend.tests.isolation import isolated
from backend.tests.test_annotation import data_tempdir, frame, record
from scripts import adjudication as adj
from scripts.validate_dataset import load_dataset

SOURCE_NOTE = "from batch.csv | source-provided sentiment (unverified, not an annotation): mixed"


def setUpModule():
    unittest.enterModuleContext(isolated())


def pending(i, **kw):
    """Double-reviewed by FICTIONAL-PERSON-01 and FICTIONAL-PERSON-02, privacy-cleared, not adjudicated, pending."""
    return record(i, **{**dict(adjudicator="", adjudicated_label="", review_status="pending",
                               notes=SOURCE_NOTE), **kw})


def confirmations(*ids, language="en"):
    return pd.DataFrame({"comment_id": list(ids), "source_row": "", "assigned_language": "en",
                         "text": [f"Synthetic language check {i}." for i in ids],
                         "confirmed_language": language, "review_notes": ""}, dtype=str)


class AdjudicationTests(unittest.TestCase):
    def setUp(self):
        self.work = frame(pending(1), pending(2, label_2="negative"),
                          pending(3, annotator_2="", label_2="", anonymized="no"),  # privacy-excluded
                          pending(4, review_status="rejected"),
                          pending(5, anonymized="yes", notes=""))
        self.conf = confirmations("syn-0001", "syn-0005")
        refusals, self.sheet = adj.build_sheet(self.work, self.conf, seed=0)
        self.assertEqual(refusals, [])

    def filled(self, **cols):
        s = self.sheet.copy()
        s["adjudicated_label"], s["uncertain"], s["adjudication_reason"] = "neutral", "no", "factual statement"
        for col, values in cols.items():
            s[col] = values
        return s

    def test_sheet_is_blind_and_covers_only_cleared_double_reviewed_records(self):
        self.assertEqual(list(self.sheet.columns), adj.SHEET_COLUMNS)
        self.assertEqual(sorted(self.sheet["comment_id"]), ["syn-0001", "syn-0002", "syn-0005"])
        blob = self.sheet.to_csv()
        for hidden in ("FICTIONAL-PERSON-01", "FICTIONAL-PERSON-02", "positive", "negative", "mixed", "source-provided", "batch.csv", "pending"):
            self.assertNotIn(hidden, blob)
        self.assertTrue((self.sheet[["adjudicated_label", "uncertain", "adjudication_reason"]] == "").all().all())

    def test_order_is_shuffled(self):
        work = frame(*(pending(i) for i in range(1, 21)))
        orders = {tuple(adj.build_sheet(work, self.conf, seed=s)[1]["comment_id"]) for s in range(3)}
        self.assertEqual(len(orders), 3)
        self.assertNotIn(tuple(work["comment_id"]), orders)

    def test_language_confirmations_must_be_complete_and_match(self):
        for conf, expect in ((confirmations("syn-0001", language=""), "not confirmed yet"),
                             (confirmations("syn-0001", language="xx"), "must be one of"),
                             (confirmations("syn-0001", language="es"), "differs from the working record"),
                             (confirmations("syn-0099"), "not found exactly once"),
                             (confirmations("syn-0001", "syn-0001"), "more than once"),
                             (confirmations(), "no rows")):
            refusals, sheet = adj.build_sheet(self.work, conf)
            self.assertTrue(any(expect in r for r in refusals), (expect, refusals))
            self.assertTrue(sheet.empty)
            self.assertTrue(any(expect in r for r in adj.transfer(self.filled(), self.work, conf, "FICTIONAL-PERSON-08")[0]))

    def test_transfer_records_decisions_and_changes_nothing_else(self):
        before = self.work.copy()
        sheet = self.filled()
        sheet.loc[sheet["comment_id"] == "syn-0005", "uncertain"] = "yes"
        refusals, out = adj.transfer(sheet, self.work, self.conf, "FICTIONAL-PERSON-08")
        self.assertEqual(refusals, [])
        self.assertTrue(self.work.equals(before))  # input untouched
        rows = out.set_index("comment_id")
        self.assertEqual(rows.loc["syn-0002", ["annotator_1", "label_1", "annotator_2", "label_2"]].tolist(),
                         ["FICTIONAL-PERSON-01", "positive", "FICTIONAL-PERSON-02", "negative"])
        self.assertEqual(rows.loc["syn-0002", ["adjudicator", "adjudicated_label", "review_status"]].tolist(),
                         ["FICTIONAL-PERSON-08", "neutral", "pending"])
        self.assertEqual(rows.loc["syn-0001", "notes"], SOURCE_NOTE + " | adjudication: factual statement")
        self.assertEqual(rows.loc["syn-0005", "notes"], "adjudication: factual statement")
        self.assertEqual(rows.loc["syn-0005", "uncertain"], "yes")
        for excluded in (2, 3):  # privacy-excluded and rejected rows: byte-for-byte unchanged
            self.assertTrue(out.iloc[excluded].equals(before.iloc[excluded]))
        self.assertEqual(int(assess(out)[0]["approved"].sum()), 0)
        self.assertEqual(adj.verify(before, out, "FICTIONAL-PERSON-08"), [])

    def test_bad_worksheets_and_dependent_adjudicators_are_refused(self):
        s = self.filled()
        extra = pd.DataFrame([{"comment_id": "syn-0003", "language": "en", "text": "Synthetic comment number 3.",
                               "adjudicated_label": "neutral", "uncertain": "no", "adjudication_reason": "x"}])
        cases = {
            "missing from the worksheet": s.iloc[1:],
            "more than once": pd.concat([s, s.iloc[:1]], ignore_index=True),
            "not an expected record": pd.concat([s, extra], ignore_index=True),
            "reason is required": self.filled(adjudication_reason=["", "x", "x"]),
            "without '|'": self.filled(adjudication_reason=["a | b", "x", "x"]),
            "adjudicated_label must be": self.filled(adjudicated_label=["", "neutral", "neutral"]),
            "uncertain must be": self.filled(uncertain=["", "no", "no"]),
            "text differs": self.filled(text=["edited", "edited", "edited"]),
        }
        for expect, sheet in cases.items():
            refusals, out = adj.transfer(sheet, self.work, self.conf, "FICTIONAL-PERSON-08")
            self.assertTrue(any(expect in r for r in refusals), (expect, refusals))
            self.assertTrue(out.empty)
        def refused(who):
            return any("independent" in r or "blank" in r
                       for r in adj.transfer(s, self.work, self.conf, who)[0])

        # Each built-in exclusion must refuse, without this test naming or printing one.
        self.assertTrue(adj.NOT_INDEPENDENT)
        self.assertTrue(all(refused(who) for who in adj.NOT_INDEPENDENT))
        with mock.patch.object(adj, "NOT_INDEPENDENT", {"fictional-person-07"}):
            for who in ("FICTIONAL-PERSON-01", " fictional-person-02 ", "fictional-person-07", ""):
                self.assertTrue(refused(who), who)
        done = self.work.copy()
        done.loc[0, "adjudicated_label"] = "positive"
        self.assertTrue(any("already adjudicated" in r for r in adj.transfer(s, done, self.conf, "FICTIONAL-PERSON-08")[0]))
        self.assertTrue(any("already adjudicated" in r for r in adj.build_sheet(done, self.conf)[0]))

    def test_verify_catches_tampering(self):
        _, good = adj.transfer(self.filled(), self.work, self.conf, "FICTIONAL-PERSON-08")
        for col, row, value, expect in (("notes", 0, "adjudication: replaced", "replaced, not appended"),
                                        ("text", 0, "changed", "text changed"),
                                        ("review_status", 0, "approved", "review_status changed"),
                                        ("adjudicated_label", 2, "neutral", "not up for adjudication"),
                                        ("adjudicator", 1, "FICTIONAL-PERSON-09", "not the expected")):
            bad = good.copy()
            bad.loc[row, col] = value
            self.assertTrue(any(expect in p for p in adj.verify(self.work, bad, "FICTIONAL-PERSON-08")), (col, expect))
        for extra in (" | other: x", " | ", "|x", " |"):  # an extra '|' part after a valid reason
            bad = good.copy()
            bad.loc[0, "notes"] += extra
            self.assertTrue(any("is not one" in p for p in adj.verify(self.work, bad, "FICTIONAL-PERSON-08")), extra)
        self.assertTrue(any("not independent" in p for p in adj.verify(self.work, good, "FICTIONAL-PERSON-02")))

    def test_cli_never_overwrites_and_leaves_inputs_unchanged(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        work, conf, sheet, done, out = (d / n for n in ("work.csv", "lang.csv", "sheet.csv", "done.csv", "out.csv"))
        self.work.to_csv(work, index=False)
        self.conf.to_csv(conf, index=False)
        original = work.read_bytes()

        def run(*a):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return adj.main([str(x) for x in a])

        confirmations("syn-0001", language="").to_csv(d / "blank.csv", index=False)
        self.assertEqual(run("create", sheet, work, "--languages", d / "blank.csv"), 1)
        self.assertFalse(sheet.exists())  # no worksheet before the language confirmations
        self.assertEqual(run("create", sheet, work, "--languages", conf), 0)
        self.assertEqual(run("create", sheet, work, "--languages", conf), 1)  # never overwritten
        filled = load_dataset(sheet)
        filled["adjudicated_label"], filled["uncertain"], filled["adjudication_reason"] = "mixed", "no", "both"
        filled.to_csv(done, index=False)
        transfer = ("transfer", done, work, "--languages", conf, "--adjudicator")
        self.assertEqual(run(*transfer, "FICTIONAL-PERSON-01", "--write", out), 1)
        self.assertEqual(run(*transfer, "FICTIONAL-PERSON-08"), 0)
        self.assertFalse(out.exists())  # dry run
        self.assertEqual(run(*transfer, "FICTIONAL-PERSON-08", "--write", out), 0)
        self.assertEqual(run(*transfer, "FICTIONAL-PERSON-08", "--write", out), 1)  # never overwritten
        self.assertEqual(run("verify", work, out, "--adjudicator", "FICTIONAL-PERSON-08"), 0)
        self.assertEqual(run("verify", work, out, "--adjudicator", "FICTIONAL-PERSON-09"), 1)
        self.assertEqual(work.read_bytes(), original)


class SelectedAdjudicationTests(unittest.TestCase):
    """--ids: only owner-selected unresolved records (disagreements and second-annotator-uncertain ones)."""

    SEL = ["syn-0002", "syn-0003", "syn-0004"]

    def setUp(self):
        self.work = frame(pending(1),  # agreement: never selectable
                          pending(2, label_2="negative"),  # disagreement
                          pending(3, label_2="", uncertain="yes"),  # FICTIONAL-PERSON-02 reviewed, uncertain, no label
                          pending(4, label_1="mixed", label_2="neutral"),  # disagreement
                          pending(5, label_2="", uncertain="no"),  # malformed: blank label_2 but not uncertain
                          pending(6, annotator_2="", label_2="", uncertain="yes"),  # no second review at all
                          pending(7, label_2="negative", anonymized="no"),  # privacy not cleared
                          pending(8, label_2="negative", review_status="rejected"))
        self.conf = confirmations(*self.work["comment_id"])
        refusals, self.sheet = adj.build_sheet(self.work, self.conf, seed=0, ids=self.SEL)
        self.assertEqual(refusals, [])

    def filled(self, **cols):
        s = self.sheet.copy()
        s["adjudicated_label"], s["uncertain"], s["adjudication_reason"] = "neutral", "no", "factual statement"
        for col, values in cols.items():
            s[col] = values
        return s

    def test_sheet_holds_exactly_the_selection_and_is_blind(self):
        self.assertEqual(list(self.sheet.columns), adj.SHEET_COLUMNS)
        self.assertEqual(sorted(self.sheet["comment_id"]), self.SEL)  # each once, no agreement
        blob = self.sheet.to_csv()
        for hidden in ("FICTIONAL-PERSON-01", "FICTIONAL-PERSON-02", "positive", "negative", "mixed", "neutral", "yes", "source-provided", "pending"):
            self.assertNotIn(hidden, blob)
        self.assertTrue((self.sheet[["adjudicated_label", "uncertain", "adjudication_reason"]] == "").all().all())
        # The default full-batch mode is unchanged: every double-reviewed record, never the uncertain one.
        self.assertEqual(sorted(adj.build_sheet(self.work, self.conf)[1]["comment_id"]),
                         ["syn-0001", "syn-0002", "syn-0004"])

    def test_bad_selections_are_refused(self):
        for ids, expect in (([], "no record IDs"), (self.SEL + ["syn-0002"], "more than once"),
                            (self.SEL + ["syn-0099"], "not found exactly once"), (self.SEL + [" "], "blank ID"),
                            *((self.SEL + [f"syn-000{i}"], "not up for selected adjudication") for i in (1, 5, 6, 7, 8))):
            refusals, sheet = adj.build_sheet(self.work, self.conf, ids=ids)
            self.assertTrue(any(expect in r for r in refusals), (ids, refusals))
            self.assertTrue(sheet.empty)
            self.assertTrue(any(expect in r for r in adj.transfer(self.filled(), self.work, self.conf, "FICTIONAL-PERSON-08", ids)[0]))

    def test_transfer_records_selected_decisions_only(self):
        before = self.work.copy()
        refusals, out = adj.transfer(self.filled(), self.work, self.conf, "FICTIONAL-PERSON-08", self.SEL)
        self.assertEqual(refusals, [])
        self.assertTrue(self.work.equals(before))
        rows = out.set_index("comment_id")
        self.assertEqual(rows.loc["syn-0003", ["annotator_2", "label_2", "uncertain", "adjudicator", "adjudicated_label",
                                               "review_status"]].tolist(), ["FICTIONAL-PERSON-02", "", "yes", "FICTIONAL-PERSON-08", "neutral", "pending"])
        self.assertTrue(rows.loc["syn-0003", "notes"].endswith(" | adjudication: factual statement"))
        selected = out["comment_id"].isin(self.SEL)
        self.assertTrue(out[~selected].equals(before[~selected]))  # every unselected record untouched
        self.assertEqual(int(assess(out)[0]["approved"].sum()), 0)
        self.assertEqual(adj.verify(before, out, "FICTIONAL-PERSON-08", self.SEL), [])
        self.assertNotEqual(adj.verify(before, out, "FICTIONAL-PERSON-08"), [])  # the selection must be given to verify too

    def test_bad_responses_are_refused(self):
        s = self.filled()
        agreement = pd.DataFrame([{"comment_id": "syn-0001", "language": "en", "text": "Synthetic comment number 1.",
                                   "adjudicated_label": "neutral", "uncertain": "no", "adjudication_reason": "x"}])
        for expect, sheet in {
            "missing from the worksheet": s.iloc[1:],
            "more than once": pd.concat([s, s.iloc[:1]], ignore_index=True),
            "not an expected record": pd.concat([s, agreement], ignore_index=True),
            "adjudicated_label must be": self.filled(adjudicated_label=["angry", "neutral", "neutral"]),
            "uncertain must be": self.filled(uncertain=["maybe", "", "no"]),
            "reason is required": self.filled(adjudication_reason=["x", "", "x"]),
            "text differs": self.filled(text=["edited"] * 3),
        }.items():
            refusals, out = adj.transfer(sheet, self.work, self.conf, "FICTIONAL-PERSON-08", self.SEL)
            self.assertTrue(any(expect in r for r in refusals), (expect, refusals))
            self.assertTrue(out.empty)
        self.assertTrue(any("independent" in r for r in adj.transfer(s, self.work, self.conf, "FICTIONAL-PERSON-02", self.SEL)[0]))

    def test_cli_with_ids(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        work, conf, sheet, done, out = (d / n for n in ("work.csv", "lang.csv", "sheet.csv", "done.csv", "out.csv"))
        self.work.to_csv(work, index=False)
        self.conf.to_csv(conf, index=False)
        original = work.read_bytes()

        def run(*a):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return adj.main([str(x) for x in a])

        self.assertEqual(run("create", sheet, work, "--languages", conf, "--ids", *self.SEL, "syn-0001"), 1)
        self.assertFalse(sheet.exists())
        self.assertEqual(run("create", sheet, work, "--languages", conf, "--ids", *self.SEL), 0)
        filled = load_dataset(sheet)
        self.assertEqual(sorted(filled["comment_id"]), self.SEL)
        filled["adjudicated_label"], filled["uncertain"], filled["adjudication_reason"] = "mixed", "yes", "both"
        filled.to_csv(done, index=False)
        transfer = ("transfer", done, work, "--languages", conf, "--adjudicator", "FICTIONAL-PERSON-08")
        self.assertEqual(run(*transfer), 1)  # without --ids the full double-reviewed set is expected
        self.assertEqual(run(*transfer, "--ids", *self.SEL), 0)
        self.assertFalse(out.exists())  # dry run
        self.assertEqual(run(*transfer, "--ids", *self.SEL, "--write", out), 0)
        self.assertEqual(run("verify", work, out, "--adjudicator", "FICTIONAL-PERSON-08", "--ids", *self.SEL), 0)
        self.assertEqual(run("verify", work, out, "--adjudicator", "FICTIONAL-PERSON-08"), 1)
        self.assertEqual(work.read_bytes(), original)


class AgreementAdjudicationTests(unittest.TestCase):
    """--agreements: confirm the agreements of a batch whose disputed records were already adjudicated (SYNTEST-R2)."""

    AGREE = ["syn-0001", "syn-0002", "syn-0003"]
    DONE = {"adjudicator": "FICTIONAL-PERSON-08", "notes": "adjudication: earlier decision"}

    def setUp(self):
        self.work = frame(pending(1),  # agreement
                          pending(2, label_1="neutral", label_2="neutral"),  # agreement
                          pending(3, anonymized="yes"),  # agreement, redacted (privacy-cleared)
                          pending(4, label_2="negative", adjudicated_label="negative", **self.DONE),  # adjudicated disagreement
                          pending(5, label_2="", uncertain="yes", adjudicated_label="mixed", **self.DONE),  # adjudicated FICTIONAL-PERSON-02-uncertain
                          pending(6, label_2="negative"),  # disagreement, not adjudicated
                          pending(7, review_status="rejected"),  # rejected agreement
                          pending(8, anonymized="no"),  # privacy not cleared
                          pending(9, annotator_2="", label_2=""))  # single annotator
        self.conf = confirmations(*self.work["comment_id"])
        refusals, self.sheet = adj.build_sheet(self.work, self.conf, seed=0, agreements=True)
        self.assertEqual(refusals, [])

    def filled(self, **cols):
        s = self.sheet.assign(adjudicated_label="positive", uncertain="no", adjudication_reason="clear praise")
        for col, values in cols.items():
            s[col] = values
        return s

    def test_sheet_holds_exactly_the_agreements_and_is_blind(self):
        self.assertEqual(list(self.sheet.columns), adj.SHEET_COLUMNS)
        self.assertEqual(sorted(self.sheet["comment_id"]), self.AGREE)  # each once; 4-9 all excluded
        blob = self.sheet.to_csv()
        for hidden in ("FICTIONAL-PERSON-01", "FICTIONAL-PERSON-02", "FICTIONAL-PERSON-08", "positive", "negative", "neutral", "mixed", "earlier decision", "yes", "pending"):
            self.assertNotIn(hidden, blob)
        self.assertTrue((self.sheet[["adjudicated_label", "uncertain", "adjudication_reason"]] == "").all().all())
        rows = self.work.set_index("comment_id").loc[self.sheet["comment_id"]]
        self.assertEqual(self.sheet["text"].tolist(), rows["text"].tolist())  # text copied exactly

    def test_default_and_ids_behaviour_unchanged(self):
        # With adjudicated disputes present (SYNTEST-R2 shape), the default mode still refuses as a whole.
        self.assertTrue(any("already adjudicated" in r for r in adj.build_sheet(self.work, self.conf)[0]))
        self.assertTrue(any("not up for selected adjudication" in r
                            for r in adj.build_sheet(self.work, self.conf, ids=["syn-0001"])[0]))
        # Nothing adjudicated yet (TWX000/TWX0000 shape): default = agreements + disagreements; --agreements a subset.
        fresh = frame(pending(1), pending(2, label_2="negative"), pending(3, label_2="", uncertain="yes"))
        conf = confirmations(*fresh["comment_id"])
        self.assertEqual(sorted(adj.build_sheet(fresh, conf)[1]["comment_id"]), ["syn-0001", "syn-0002"])
        self.assertEqual(adj.build_sheet(fresh, conf, agreements=True)[1]["comment_id"].tolist(), ["syn-0001"])
        with self.assertRaises(ValueError):
            adj.up_for_adjudication(fresh, ["syn-0002"], agreements=True)

    def test_already_adjudicated_agreement_refuses_everything(self):
        done = self.work.copy()
        done.loc[0, "adjudicated_label"] = "positive"
        refusals, sheet = adj.build_sheet(done, self.conf, agreements=True)
        self.assertTrue(any("already adjudicated" in r for r in refusals) and sheet.empty)
        self.assertTrue(any("already adjudicated" in r for r in adj.transfer(self.filled(), done, self.conf, "FICTIONAL-PERSON-08",
                                                                             agreements=True)[0]))

    def test_transfer_records_agreement_decisions_only(self):
        before = self.work.copy()
        sheet = self.filled()
        sheet.loc[sheet["comment_id"] == "syn-0002", ["adjudicated_label", "uncertain"]] = ["neutral", "yes"]
        refusals, out = adj.transfer(sheet, self.work, self.conf, "FICTIONAL-PERSON-08", agreements=True)
        self.assertEqual(refusals, [])
        self.assertTrue(self.work.equals(before))  # input untouched
        agree = out["comment_id"].isin(self.AGREE)
        self.assertTrue(out[~agree].equals(before[~agree]))  # earlier decisions and every other record untouched
        changed = {c for c in out.columns if (out.loc[agree, c] != before.loc[agree, c]).any()}
        self.assertEqual(changed, adj.TRANSFER_COLUMNS)
        keep = ["annotator_1", "label_1", "annotator_2", "label_2", "review_status"]
        self.assertTrue(out[keep].equals(before[keep]))
        rows = out.set_index("comment_id")
        self.assertEqual(rows.loc["syn-0002", "uncertain"], "yes")  # only ever set, never cleared
        self.assertEqual(rows.loc["syn-0001", ["adjudicator", "adjudicated_label"]].tolist(), ["FICTIONAL-PERSON-08", "positive"])
        self.assertTrue(rows.loc["syn-0001", "notes"].endswith(" | adjudication: clear praise"))
        self.assertEqual(int(assess(out)[0]["approved"].sum()), 0)
        self.assertEqual(adj.verify(before, out, "FICTIONAL-PERSON-08", agreements=True), [])
        self.assertNotEqual(adj.verify(before, out, "FICTIONAL-PERSON-08"), [])  # the flag must be given to verify too
        # Reverse: a default-mode transfer does not verify as an agreements-only one.
        fresh = frame(pending(1), pending(2, label_2="negative"))
        conf = confirmations(*fresh["comment_id"])
        s = adj.build_sheet(fresh, conf)[1].assign(adjudicated_label="positive", uncertain="no", adjudication_reason="x")
        _, full = adj.transfer(s, fresh, conf, "FICTIONAL-PERSON-08")
        self.assertNotEqual(adj.verify(fresh, full, "FICTIONAL-PERSON-08", agreements=True), [])

    def test_bad_responses_are_refused(self):
        s = self.filled()
        extra = pd.DataFrame([{"comment_id": "syn-0006", "language": "en", "text": "Synthetic comment number 6.",
                               "adjudicated_label": "neutral", "uncertain": "no", "adjudication_reason": "x"}])
        for expect, sheet in {"missing from the worksheet": s.iloc[1:],
                              "not an expected record": pd.concat([s, extra], ignore_index=True),
                              "reason is required": self.filled(adjudication_reason=["", "x", "x"]),
                              "text differs": self.filled(text=["edited"] * 3)}.items():
            refusals, out = adj.transfer(sheet, self.work, self.conf, "FICTIONAL-PERSON-08", agreements=True)
            self.assertTrue(any(expect in r for r in refusals), (expect, refusals))
            self.assertTrue(out.empty)
        self.assertTrue(any("independent" in r for r in adj.transfer(s, self.work, self.conf, "FICTIONAL-PERSON-01", agreements=True)[0]))

    def test_cli_with_agreements(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        work, conf, sheet, done, out = (d / n for n in ("work.csv", "lang.csv", "sheet.csv", "done.csv", "out.csv"))
        self.work.to_csv(work, index=False)
        self.conf.to_csv(conf, index=False)
        original = work.read_bytes()

        def run(*a):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                try:
                    return adj.main([str(x) for x in a])
                except SystemExit as exc:  # argparse usage error
                    return exc.code

        self.assertEqual(run("create", sheet, work, "--languages", conf, "--agreements", "--ids", "syn-0006"), 2)
        self.assertFalse(sheet.exists())
        self.assertEqual(run("create", sheet, work, "--languages", conf), 1)  # default refuses: adjudicated disputes
        self.assertEqual(run("create", sheet, work, "--languages", conf, "--agreements"), 0)
        self.assertEqual(run("create", sheet, work, "--languages", conf, "--agreements"), 1)  # never overwritten
        filled = load_dataset(sheet)
        self.assertEqual(sorted(filled["comment_id"]), self.AGREE)
        filled["adjudicated_label"], filled["uncertain"], filled["adjudication_reason"] = "positive", "no", "praise"
        filled.to_csv(done, index=False)
        transfer = ("transfer", done, work, "--languages", conf, "--adjudicator", "FICTIONAL-PERSON-08")
        self.assertEqual(run(*transfer), 1)  # without the flag the full double-reviewed set is expected
        self.assertEqual(run(*transfer, "--agreements"), 0)
        self.assertFalse(out.exists())  # dry run
        self.assertEqual(run(*transfer, "--agreements", "--write", out), 0)
        self.assertEqual(run(*transfer, "--agreements", "--write", out), 1)  # never overwritten
        self.assertEqual(run("verify", work, out, "--adjudicator", "FICTIONAL-PERSON-08", "--agreements"), 0)
        self.assertEqual(run("verify", work, out, "--adjudicator", "FICTIONAL-PERSON-08"), 1)
        self.assertEqual(run("verify", work, out, "--adjudicator", "FICTIONAL-PERSON-08", "--agreements", "--ids", "syn-0001"), 2)
        self.assertEqual(work.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
