"""Fresh X batch staging tests. Synthetic rows only; never the real source file."""

import contextlib
import csv
import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.app.services.annotation import ANNOTATION_COLUMNS
from backend.tests.isolation import isolated
from backend.tests.registry_sandbox import data_dir
from scripts import prepare_x_fresh_batch as prep
from scripts.review_worksheet import SOURCE_NOTE

NAME = "synthetic_source_a (7 verified synthetic rows).csv"
ROWS = [  # (#, Sentiment, text, Date)
    ("1", "Positive", "Synthetic: the service was great and fast", "11/18/2026 10:05"),
    ("2", "Neutral", "  SYNTHETIC:  the parcel   arrived today ", "3/14/2025 9:00:01"),
    ("3", "Mixed", "Sintético bueno pero envío lento muy caro hoy", "1/2/2020 0:00"),
    ("4", "Negative", "Synthetic: @someone call 555 123 4567 it is broken", "11/1/2026 8:00"),
]


REAL_STAGE = prep.stage
DEFAULT_PREFIX_SHA256 = "bf4078726548ebf3bad9a693153004be834210e1dcec1c56cafd534afda2813f"
# The CLI accepts only TWX<digits>, so all-zero placeholders are passed and mapped where the IDs are made.
SYNTHETIC_IDS = {"TWX000": "SYNTEST-A", "TWX0000": "SYNTEST-B"}


def synthetic_stage(source, references, prefix):
    return REAL_STAGE(source, references, SYNTHETIC_IDS[prefix])


def setUpModule():
    unittest.enterModuleContext(isolated())
    unittest.enterModuleContext(mock.patch.object(prep, "stage", synthetic_stage))


class PrepareFreshBatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=data_dir(), prefix="_test_")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.src, self.ref, self.out = self.tmp / NAME, self.tmp / "ref.csv", self.tmp / "staged"
        with open(self.src, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(prep.SOURCE_COLUMNS)
            for n, s, t, d in ROWS:
                w.writerow([n, s, t, "synthetic_user", d, f"https://x.com/synthetic_user/status/{n}0"])
        ref = dict.fromkeys(ANNOTATION_COLUMNS, "")
        ref.update(comment_id="SYNTEST-R1-001", text="synthetic: the parcel arrived today", language="en",
                   review_status="approved", adjudicated_label="negative")
        with open(self.ref, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=ANNOTATION_COLUMNS)
            w.writeheader()
            w.writerow(ref)

    def run_main(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return prep.main([str(self.src), str(self.ref), str(self.out), "--prefix", "TWX000"])

    def read(self, name):
        with open(self.out / name, encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    def test_stages_pending_records_and_excludes_duplicates(self):
        # The default prefix is checked by hash, and stops before any file or ID is made.
        with mock.patch.object(prep, "stage", return_value=({}, ["stop"])) as stage, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(prep.main([str(self.src), str(self.ref), str(self.out)]), 1)
        self.assertEqual(hashlib.sha256(stage.call_args.args[2].encode()).hexdigest(), DEFAULT_PREFIX_SHA256)
        self.assertEqual(self.run_main(), 0)
        batch = self.read("TWX000_batch_pending.csv")
        self.assertEqual([r["comment_id"] for r in batch], ["SYNTEST-A-001", "SYNTEST-A-003", "SYNTEST-A-004"])
        self.assertEqual(batch[0]["text"], ROWS[0][2])  # text preserved exactly
        for r in batch:
            self.assertEqual((r["anonymized"], r["review_status"]), ("no", "pending"))
            self.assertEqual([r[c] for c in ("annotator_1", "label_1", "label_2", "adjudicated_label")], [""] * 4)
            self.assertNotIn("http", r["source_reference"])
        self.assertEqual([SOURCE_NOTE.search(r["notes"]).group(1) for r in batch], ["positive", "mixed", "negative"])
        self.assertEqual(batch[1]["collection_date"], "2020-01-02")

        excl = self.read("TWX000_exclusions.csv")
        self.assertEqual([(e["source_row"], e["matched_comment_id"], e["labels_agree"]) for e in excl],
                         [("2", "SYNTEST-R1-001", "no")])
        meta = {m["comment_id"]: m for m in self.read("TWX000_source_metadata.csv")}
        self.assertEqual(meta["SYNTEST-A-004"]["privacy_flags"], "mention;long_digits")
        self.assertEqual(meta["SYNTEST-A-001"]["source_verification_claim"], "7 verified synthetic rows")
        self.assertEqual([r["comment_id"] for r in self.read("language_confirmation_TWX000.csv")], ["SYNTEST-A-003"])
        self.assertEqual(len(self.read("privacy_review_TWX000.csv")), 3)
        for f in ("TWX000_source_metadata.csv", "TWX000_exclusions.csv"):
            self.assertNotIn("synthetic_user", (self.out / f).read_text(encoding="utf-8-sig"))

    def test_refuses_existing_output_folder(self):
        self.out.mkdir()
        self.assertEqual(self.run_main(), 1)
        self.assertEqual(list(self.out.iterdir()), [])


ISO_ROWS = [  # (#, Sentiment, Comment, Date): 'Comment' column and ISO dates, like the synthetic-row source
    ("1", "Positive", "Synthetic: battery life on this phone is superb", "2026-11-19"),
    ("2", "Negative", "Synthetic: @old_name the original wording before redaction", "2025-03-14"),  # pre-redaction
    ("3", "Neutral", "Synthetic: the train leaves at nine from platform two", "2026-11-20"),
    ("4", "Mixed", "SYNTHETIC: Review 23 record   text", "2015-06-01"),  # matches review_23 (normalised)
    ("5", "Neutral", "Synthetic: the store opens at ten every weekday morning", "2026-01-02"),
    ("6", "Neutral", "Synthetic: the store opens at ten every weekday mornings!", "2026-01-03"),  # near #5
    ("7", "Mixed", "Sintético bueno pero envío lento muy caro hoy", "2026-02-02"),  # language 'check'
]


class SecondBatchStagingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=data_dir(), prefix="_test_")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.src = self.tmp / "synthetic_source_b.csv"
        with open(self.src, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["#", "Sentiment", "Comment", "Posted by", "Date", "Link"])
            for n, s, t, d in ISO_ROWS:
                w.writerow([n, s, t, f"handle_{n}x", d, f"https://x.com/handle_{n}x/status/{n}99"])
        # TWX000 lineage: pending (pre-redaction text) then a later working copy with redacted text.
        self.refs = [self.write_ref("reference_a.csv", "SYNTEST-A-010", ISO_ROWS[1][2], "pending", ""),
                     self.write_ref("reference_b.csv", "SYNTEST-A-010", "Synthetic: [USER] wording", "approved", "negative"),
                     self.write_ref("reference_c.csv", "SYNTEST-R1-041", "synthetic: review 23 record text", "approved", "neutral")]
        self.before = {p: p.read_bytes() for p in self.refs + [self.src]}

    def write_ref(self, name, cid, text, status, label):
        path = self.tmp / name
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=ANNOTATION_COLUMNS)
            w.writeheader()
            w.writerow({**dict.fromkeys(ANNOTATION_COLUMNS, ""), "comment_id": cid, "text": text, "language": "en",
                        "review_status": status, "adjudicated_label": label})
        return path

    def run_main(self, out, prefix="TWX0000"):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return prep.main([str(self.src), *map(str, self.refs), str(out), "--prefix", prefix])

    def read(self, out, name):
        with open(out / name, encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    def test_stages_new_rows_only_with_safeguards(self):
        out = self.tmp / "batch_b_out"
        self.assertEqual(self.run_main(out), 0)
        batch = self.read(out, "TWX0000_batch_pending.csv")
        self.assertEqual([r["comment_id"] for r in batch], ["SYNTEST-B-001", "SYNTEST-B-003", "SYNTEST-B-007"])
        self.assertEqual([r["collection_date"] for r in batch], ["2026-11-19", "2026-11-20", "2026-02-02"])
        self.assertEqual(batch[0]["text"], ISO_ROWS[0][2])
        for r in batch:
            self.assertEqual((r["review_status"], r["anonymized"]), ("pending", "no"))
            self.assertEqual({r[c] for c in ("annotator_1", "label_1", "annotator_2", "label_2", "uncertain",
                                              "adjudicator", "adjudicated_label")}, {""})
            self.assertIn("not confirmed", r["notes"])
        self.assertEqual([SOURCE_NOTE.search(r["notes"]).group(1) for r in batch], ["positive", "neutral", "mixed"])

        # Exact duplicates: pre-redaction TWX000 text and review_23; existing state and label stand.
        excl = {e["source_row"]: e for e in self.read(out, "TWX0000_exclusions.csv")}
        self.assertEqual(set(excl), {"2", "4"})
        self.assertEqual((excl["2"]["matched_comment_id"], excl["2"]["matched_reference"],
                          excl["2"]["matched_review_status"], excl["2"]["matched_adjudicated_label"]),
                         ("SYNTEST-A-010", "reference_a.csv", "approved", "negative"))
        self.assertEqual((excl["4"]["matched_comment_id"], excl["4"]["labels_agree"]), ("SYNTEST-R1-041", "no"))

        # Near-duplicates are held back in their own pending file, not staged as new.
        held = self.read(out, "TWX0000_near_duplicates_pending.csv")
        self.assertEqual([r["comment_id"] for r in held], ["SYNTEST-B-005", "SYNTEST-B-006"])
        self.assertTrue(all(r["review_status"] == "pending" and r["label_1"] == "" and "near-duplicate" in r["notes"]
                            for r in held))
        meta = {m["comment_id"]: m for m in self.read(out, "TWX0000_source_metadata.csv")}
        self.assertEqual(meta["SYNTEST-B-005"]["staging"], "held_near_duplicate")
        self.assertTrue(meta["SYNTEST-B-005"]["near_duplicate_of"].startswith("SYNTEST-B-006 ("))
        self.assertEqual({m["language_confirmed"] for m in meta.values()}, {"no"})
        self.assertEqual(meta["SYNTEST-B-007"]["language_check"], "check")
        self.assertEqual([r["comment_id"] for r in self.read(out, "language_confirmation_TWX0000.csv")], ["SYNTEST-B-007"])
        self.assertEqual(len(self.read(out, "privacy_review_TWX0000.csv")), 3)

        # Source labels never in worksheets; handles and links nowhere; inputs untouched.
        for f in ("privacy_review_TWX0000.csv", "language_confirmation_TWX0000.csv"):
            content = (out / f).read_text(encoding="utf-8-sig").casefold()
            self.assertFalse([w for w in ("positive", "negative", "neutral", "mixed") if w in content], f)
        for f in out.iterdir():
            text = f.read_text(encoding="utf-8-sig")
            self.assertNotIn("handle_", text, f.name)
            self.assertNotIn("x.com", text, f.name)
        self.assertEqual({p: p.read_bytes() for p in self.before}, self.before)

    def test_ids_are_deterministic(self):
        a, b = self.tmp / "a", self.tmp / "b"
        self.assertEqual((self.run_main(a), self.run_main(b)), (0, 0))
        self.assertEqual((a / "TWX0000_batch_pending.csv").read_bytes(), (b / "TWX0000_batch_pending.csv").read_bytes())

    def test_refuses_id_already_in_a_reference(self):
        self.refs.append(self.write_ref("other.csv", "SYNTEST-B-003", "Synthetic: unrelated text", "pending", ""))
        out = self.tmp / "clash"
        self.assertEqual(self.run_main(out), 1)
        self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
