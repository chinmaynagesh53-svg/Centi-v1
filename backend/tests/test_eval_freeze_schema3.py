"""Schema 3 evaluation freeze (protocol P6: C1, C2, D1-D4, P-c, P-f, cutoff). Synthetic records only."""

import contextlib
import io
import json
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from backend.app.services.annotation import DATA_USE_NOTICE, SCHEMA3_COLUMNS
from backend.tests.registry_sandbox import sandbox
from backend.tests.test_annotation import data_tempdir, record
from scripts import eval_set as es
from scripts.convert_master_v3 import MASTER_V3_COLUMNS
from scripts.dataset_manifest import text_sha256
from scripts.stage_eval_source import LOG_COLUMNS
from scripts.validate_dataset import SENTIMENT_LABELS


def setUpModule():
    unittest.enterModuleContext(sandbox())


SOURCES = (("SYNA", "SDR-SYNTHETIC-A"), ("SYNB", "SDR-SYNTHETIC-B"))


def build(rows_per_source=(130, 130), master=None, work=None, absent=(), source_label="SYN-SOURCE-LABEL-A"):
    """(log rows, master frames, schema 3 working frame). Row k (0-based, across sources in staging order) is
    labelled SENTIMENT_LABELS[k % 4]. master/work map record_id -> field overrides; absent ids are not released."""
    master, work = master or {}, work or {}
    log, masters, working, k = [], [], [], 0
    for pos, ((prefix, sdr), n) in enumerate(zip(SOURCES, rows_per_source), 1):
        log.append([str(pos), prefix, sdr, f"{pos:x}" * 64, str(n), f"m{pos}.csv", "2026-11-20", "text", "date", ""])
        mrows = []
        for row in range(1, n + 1):
            rid, text, lb = f"{prefix}-{row:06d}", f"Synthetic evaluation comment {prefix} {row}.", SENTIMENT_LABELS[k % 4]
            k += 1
            m = dict.fromkeys(MASTER_V3_COLUMNS, "")
            m.update(record_id=rid, comment_text=text, text_sha256=text_sha256(text), language="en",
                     source_decision_record_id=sdr, collection_date="2026-11-01", source_sentiment_label=source_label,
                     duplicate_screen_status="clear", privacy_review_status="cleared", inclusion_status="pending")
            m.update(master.get(rid, {}))
            mrows.append(m)
            if rid not in absent:
                w = record(0, comment_id=rid, text=text, label_1=lb, label_2=lb, adjudicated_label=lb)
                w.update(source_decision_record_id=sdr, original_collection_date="unknown",
                         acquisition_date="2026-11-01", source_sentiment_label=source_label,
                         uncertain_1="no", uncertain_2="no", uncertain_adj="")
                w.update(work.get(rid, {}))
                working.append(w)
        masters.append(pd.DataFrame(mrows, columns=MASTER_V3_COLUMNS, dtype=str))
    return log, masters, pd.DataFrame(working, columns=SCHEMA3_COLUMNS, dtype=str)


class Schema3Freeze(unittest.TestCase):
    def setUp(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "p5.md").write_text("Synthetic pre-registration.\n", encoding="utf-8")
        (self.dir / "quota_decision.md").write_text("Synthetic owner decision: 60 per label.\n", encoding="utf-8")

    def save(self, log, masters, work, tag=""):
        pd.DataFrame(log, columns=LOG_COLUMNS).to_csv(self.dir / f"log{tag}.csv", index=False)
        paths = []
        for i, m in enumerate(masters, 1):
            m.to_csv(self.dir / f"m{i}{tag}.csv", index=False)
            paths.append(self.dir / f"m{i}{tag}.csv")
        work.to_csv(self.dir / f"work{tag}.csv", index=False, encoding="utf-8")
        return self.dir / f"work{tag}.csv", self.dir / f"log{tag}.csv", paths

    def args(self, files, *extra, quota=("--quota", "60", "--quota-decision")):
        work, log, masters = files
        a = ["freeze", work, "--out", self.dir / "eval", "--language", "en", "--staging-log", log,
             "--preregistration", self.dir / "p5.md", *[x for m in masters for x in ("--master", m)], *extra]
        return a + ([*quota, self.dir / "quota_decision.md"] if quota else [])

    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = es.main([str(a) for a in argv])
        return code, out.getvalue(), err.getvalue()

    def select(self, built, **kw):
        """freeze_schema3 directly: (blockers, manifest)."""
        files = self.save(*built)
        work = built[2] if "work" not in kw else kw.pop("work")
        blockers, _, manifest = es.freeze_schema3(work, files[0], files[1], files[2], self.dir / "p5.md",
                                                   60, self.dir / "quota_decision.md")
        return blockers, manifest

    def assertNothingWritten(self):
        self.assertFalse((self.dir / "eval").exists())
        self.assertFalse([p for p in self.dir.iterdir() if p.name.startswith(".eval")])

    def test_freeze_verify_and_manifest(self):
        files = self.save(*build())
        before = {p: p.read_bytes() for p in self.dir.iterdir()}
        code, out, err = self.run_main(self.args(files))
        self.assertEqual(code, 0, err)
        m = json.loads((self.dir / "eval" / "manifest.json").read_text(encoding="utf-8"))
        ids = [x["comment_id"] for x in m["members"]]
        self.assertEqual(len(ids), 240)
        self.assertEqual(ids[:2], ["SYNA-000001", "SYNA-000002"])  # collection order
        sl = m["selection"]
        self.assertEqual(sl["over_quota"], [f"SYNB-{r:06d}" for r in range(111, 131)])  # last 20, in order
        self.assertEqual((sl["quota"], sl["cutoff"], sl["stop_position"], sl["excluded"]), (60, "2019-01-01", None, []))
        self.assertIn("staging-log position, source row number", sl["rule"])
        self.assertEqual(sl["quota_decision"]["sha256"], es._sha(self.dir / "quota_decision.md"))
        self.assertEqual(m["preregistration"]["sha256"], es._sha(self.dir / "p5.md"))
        self.assertEqual(m["staging_log"]["sha256"], es._sha(files[1]))
        self.assertEqual([x["sha256"] for x in m["masters"]], [es._sha(p) for p in files[2]])
        self.assertEqual(m["kappa"], {"value": 1.0, "records": 260, "incomplete_pairs": 0})
        self.assertEqual(m["annotation_schema"], "centi-annotation/3")
        self.assertEqual([(s["source_decision_record_id"], s["staging_position"], s["usage_terms"]) for s in m["sources"]],
                         [(sdr, i, f"Usage terms recorded in {sdr}; this is not a claim of permission.")
                          for i, (_, sdr) in enumerate(SOURCES, 1)])
        self.assertEqual(es.verify(self.dir / "eval" / "manifest.json"), [])
        self.assertEqual(es.verify(self.dir / "eval" / "manifest.json", working=build()[2]), [])
        # Printed: counts, the notice and the usage-terms lines; never text, IDs or source labels.
        self.assertIn(DATA_USE_NOTICE, out)
        self.assertIn("Usage terms recorded in SDR-SYNTHETIC-B; this is not a claim of permission.", out)
        for leak in ("Synthetic evaluation comment", "SYNA-0", "SYN-SOURCE-LABEL"):
            self.assertNotIn(leak, out + err)
        # D3: no input was written to.
        self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_working_file_order_does_not_change_selection(self):
        built = build()
        _, a = self.select(built)
        shuffled = built[2].sample(frac=1, random_state=7).reset_index(drop=True)
        _, b = self.select(built, work=shuffled)
        self.assertEqual((a["members"], a["selection"]), (b["members"], b["selection"]))

    def test_unresolved_privacy_pauses_the_prefix(self):
        for fields in ({"anonymized": ""},  # blank privacy decision
                       {"anonymized": "no", "review_status": "pending",  # contradictory decision held back
                        "notes": "privacy: exclude per sheet.csv (stays blocked)"}):
            with self.subTest(fields=fields):
                blockers, _ = self.select(build(work={"SYNA-000010": fields}))
                self.assertIn("position [1, 10]", "\n".join(blockers))
                _, m = self.select(build(work={"SYNB-000115": fields}))  # late: the prefix still fills
                self.assertEqual(m["selection"]["stop_position"], [2, 115])
                self.assertEqual(len(m["selection"]["over_quota"]), 4)  # 244 resolved records before it
        blockers, _ = self.select(build(absent={"SYNA-000010"}))  # not released, privacy still pending
        self.assertIn("position [1, 10]", "\n".join(blockers))

    def test_held_near_duplicate_or_unscreened_pauses_and_keeps_position(self):
        for status in ("near_duplicate_held", "pending"):
            with self.subTest(status=status):
                _, m = self.select(build(master={"SYNB-000115": {"duplicate_screen_status": status}}))
                self.assertEqual(m["selection"]["stop_position"], [2, 115])
                self.assertNotIn("SYNB-000116", [x["comment_id"] for x in m["members"]])
        _, m = self.select(build(master={"SYNB-000115": {"duplicate_screen_status": "near_duplicate_cleared"}}))
        self.assertIsNone(m["selection"]["stop_position"])

    def test_final_exclusions_are_listed_with_reason(self):
        built = build(master={"SYNA-000005": {"privacy_review_status": "excluded"},
                              "SYNA-000007": {"duplicate_screen_status": "exact_duplicate"},
                              "SYNA-000002": {"collection_date": "2018-12-31"}},
                      work={"SYNA-000003": {"review_status": "rejected"},
                            "SYNA-000002": {"collection_date": "2018-12-31"}},
                      absent={"SYNA-000005"})
        _, m = self.select(built)
        self.assertEqual(m["selection"]["excluded"], [
            {"comment_id": "SYNA-000002", "reason": "before_cutoff"}, {"comment_id": "SYNA-000003", "reason": "rejected"},
            {"comment_id": "SYNA-000005", "reason": "privacy_excluded"},
            {"comment_id": "SYNA-000007", "reason": "exact_duplicate"}])
        self.assertIsNone(m["selection"]["stop_position"])
        self.assertEqual(len(m["members"]), 240)
        self.assertNotIn("sentiment", json.dumps(m["selection"]["excluded"]))

    def test_unknown_or_early_post_date_is_excluded_without_pausing(self):
        # checklist item 15: unknown, partial and pre-2019 post dates are excluded, never waited on (P9 not authorised)
        for date, reason in (("unknown", "unknown_post_date"), ("2019", "before_cutoff"),
                             ("2018-12-31", "before_cutoff")):
            with self.subTest(date=date):
                rid = "SYNA-000010"
                built = build(master={rid: {"collection_date": date}},
                              work={rid: {"collection_date": date, "review_status": "pending", "label_2": ""}})
                _, m = self.select(built)
                self.assertIsNone(m["selection"]["stop_position"])
                self.assertEqual(m["selection"]["excluded"], [{"comment_id": rid, "reason": reason}])
                self.assertNotIn(rid, [x["comment_id"] for x in m["members"]])
        _, m = self.select(build(master={"SYNA-000010": {"collection_date": "unknown"}}, absent={"SYNA-000010"}))
        self.assertEqual(m["selection"]["excluded"], [{"comment_id": "SYNA-000010", "reason": "unknown_post_date"}])

    def test_working_date_must_match_staged_date(self):
        with self.assertRaisesRegex(ValueError, "differs from its staged master"):
            self.select(build(work={"SYNA-000002": {"collection_date": "2019-02-02"}}))

    def test_not_ready_writes_nothing(self):
        code, out, _ = self.run_main(self.args(self.save(*build((100, 100)))))  # 50 per label
        self.assertEqual(code, 1)
        self.assertIn("NOT READY", out)
        self.assertIn("label 'positive': 50 of 60 selected", out)
        self.assertNothingWritten()

    def test_low_kappa_refuses(self):
        flips = {f"SYNA-{r:06d}": {"label_2": "negative" if r % 2 else "neutral"} for r in range(1, 131)}
        code, _, err = self.run_main(self.args(self.save(*build(work=flips))))
        self.assertEqual(code, 1)
        self.assertIn("kappa", err)
        self.assertNothingWritten()
        no_second = {f"SYN{s}-{r:06d}": {"label_2": ""} for s in "AB" for r in range(1, 131)}
        with self.assertRaisesRegex(ValueError, "P-c"):
            self.select(build(work=no_second))

    def test_quota_rules(self):
        files = self.save(*build())
        for quota, msg in ((("--quota", "60"), "quota-decision"), (("--quota", "59"), "between 60 and 100"),
                           (("--quota", "101"), "between 60 and 100")):
            code, _, err = self.run_main(self.args(files, *quota, quota=None))
            self.assertEqual(code, 1)
            self.assertIn(msg, err)
        code, out, _ = self.run_main(self.args(files, quota=None))  # default 100: 65 per label is not ready
        self.assertEqual(code, 1)
        self.assertIn("65 of 100", out)
        self.assertNothingWritten()

    def test_preregistration_change_during_freeze_refuses(self):
        files = self.save(*build())
        real = es.publish_csv

        def publish_and_edit_p5(*a, **k):
            real(*a, **k)
            with open(self.dir / "p5.md", "a", encoding="utf-8") as f:
                f.write("edited\n")
        with mock.patch.object(es, "publish_csv", publish_and_edit_p5):
            code, _, err = self.run_main(self.args(files))
        self.assertEqual(code, 1)
        self.assertIn("source_changed", err)
        self.assertFalse((self.dir / "eval").exists())

    def test_source_label_is_never_read(self):
        _, a = self.select(build(source_label="SYN-SOURCE-LABEL-A"))
        _, b = self.select(build(source_label="SYN-SOURCE-LABEL-B"))
        self.assertEqual((a["members"], a["selection"], a["sources"]), (b["members"], b["selection"], b["sources"]))
        self.assertNotIn("SYN-SOURCE-LABEL", json.dumps(a))

    def test_inputs_must_describe_the_staged_batch(self):
        log, masters, work = build()
        with self.assertRaisesRegex(ValueError, "exactly the staged records"):
            self.select((log, [masters[0].iloc[:-1], masters[1]], work))
        with self.assertRaisesRegex(ValueError, "one --master per"):
            self.select((log, masters[:1], work))
        extra = pd.concat([work, work.iloc[[0]].assign(comment_id="SYNC-000001", text="Synthetic extra.")])
        with self.assertRaisesRegex(ValueError, "not staged"):
            self.select((log, masters, extra.reset_index(drop=True)))
        with self.assertRaisesRegex(ValueError, "unknown duplicate_screen_status"):
            self.select(build(master={"SYNA-000001": {"duplicate_screen_status": "maybe"}}))

    def test_master_review_columns_must_stay_blank(self):
        # Option A: the working file is the sole annotation record; master columns 16-27 are never filled.
        from scripts.eval_selection import MASTER_REVIEW_COLUMNS
        self.assertEqual((MASTER_REVIEW_COLUMNS[0], MASTER_REVIEW_COLUMNS[-1], len(MASTER_REVIEW_COLUMNS)),
                         ("annotator_1_ref", "final_gold_label", 12))
        for col in MASTER_REVIEW_COLUMNS:
            with self.assertRaisesRegex(ValueError, "columns 16-27"):
                self.select(build(master={"SYNB-000130": {col: "positive"}}))
        code, _, err = self.run_main(self.args(self.save(*build(master={"SYNA-000001": {"final_gold_label": "x"}}))))
        self.assertEqual(code, 1)
        self.assertIn("columns 16-27", err)
        self.assertNothingWritten()

    def test_kappa_population_uses_original_responses_only(self):
        # Uncertain responses are a fifth category; rejected records stay in; adjudication is never read;
        # incomplete pairs are counted and left out.
        unsure = {f"SYNA-{r:06d}": {"label_1": "", "uncertain_1": "yes", "label_2": "", "uncertain_2": "yes",
                                    "review_status": "rejected", "adjudicated_label": "", "uncertain_adj": "yes"}
                  for r in range(1, 11)}
        one = {"SYNB-000130": {"label_2": "", "uncertain_2": "", "annotator_2": ""}}
        _, m = self.select(build(work={**unsure, **one}))
        self.assertEqual((m["kappa"]["records"], m["kappa"]["incomplete_pairs"]), (259, 1))
        self.assertEqual(m["kappa"]["value"], 1.0)
        split = {f"SYNA-{r:06d}": {"label_2": "", "uncertain_2": "yes"} for r in range(1, 81)}
        with self.assertRaisesRegex(ValueError, "P-c"):  # uncertain vs a label is a disagreement
            self.select(build(work=split))

    def test_cli_refuses_schema3_without_its_options(self):
        files = self.save(*build())
        bad = [["freeze", files[0], "--out", self.dir / "eval", "--language", "en"],
               self.args(files, "--include-single-reviewed"),
               [a if a != "en" else "es" for a in self.args(files)]]
        for argv in bad:
            code, _, err = self.run_main(argv)
            self.assertEqual(code, 1)
            self.assertIn("--staging-log", err)
        self.assertNothingWritten()

    def test_schema2_freeze_refuses_schema3_options(self):
        work = build()[2].drop(columns=["source_decision_record_id", "original_collection_date",
                                        "acquisition_date", "source_sentiment_label"])
        work.to_csv(self.dir / "w2.csv", index=False)
        code, _, err = self.run_main(["freeze", self.dir / "w2.csv", "--out", self.dir / "eval", "--quota", "60"])
        self.assertEqual(code, 1)
        self.assertIn("schema 3", err.replace("centi-annotation/3", "schema 3"))


if __name__ == "__main__":
    unittest.main()
