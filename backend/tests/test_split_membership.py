"""split_membership.py: the frozen split-membership artifact (IDs and hashes only) and the isolating row loader.

SYNTHETIC TEST FIXTURES ONLY (system temp folders). Nothing here reads the real dataset or frozen set.
"""

import csv
import io
import json
import os
import stat
import unittest
from unittest import mock

from backend.app.services.evaluation import split_dataset
from backend.tests.test_train_validate import ControlledFixture
from backend.tests.registry_sandbox import sandbox
from scripts import dataset_manifest as dm
from scripts import split_membership as sm
from scripts.validate_dataset import SENTIMENT_LABELS, DatasetReadError


def setUpModule():
    unittest.enterModuleContext(sandbox())


class DeriveTests(ControlledFixture):
    def test_artifact_records_the_existing_split_ids_and_hashes_only(self):
        r = sm.load(self.split)
        expected, pool = self.expected_parts()
        self.assertEqual({p: set(v) for p, v in r["members"].items()}, expected)
        self.assertEqual(set(r["members"]["test"]), self.test_ids)  # = the frozen members, exactly
        self.assertEqual(r["counts"], {p: len(v) for p, v in expected.items()})
        self.assertEqual(sum(r["counts"].values()), len(pool))
        self.assertEqual((r["format"], r["schema_version"], r["artifact_id"]), (sm.FORMAT, 1, "split_syn_01"))
        self.assertEqual((r["derivation"]["seed"], r["derivation"]["ratios"], r["derivation"]["languages"]),
                         (42, {"train": 0.7, "validation": 0.15, "test": 0.15}, ["en"]))
        self.assertEqual({k: v["sha256"] for k, v in r["sources"].items()},
                         {"canonical_dataset": dm.file_sha256(self.canonical),
                          "dataset_manifest": dm.file_sha256(self.ds),
                          "eval_manifest": dm.file_sha256(self.manifest),
                          "eval_set_csv": dm.file_sha256(self.dir / "eval" / "eval_set.csv")})
        self.assertEqual(r["integrity"]["content_sha256"], sm.content_sha256(r))
        text = self.split.read_text(encoding="utf-8")
        self.assertNotIn("Synthetic", text)  # no comment text
        for label in SENTIMENT_LABELS:
            self.assertNotIn(f'"{label}"', text)  # no label values
        self.assertEqual(sm.pinned_problems(r), [])

    def test_derivation_never_substitutes_a_different_split(self):
        other = lambda df, seed, ratios: split_dataset(df, seed=7, ratios=ratios)  # noqa: E731
        with mock.patch.object(sm, "split_dataset", side_effect=other), self.assertRaises(sm.SplitMembershipError):
            sm.derive(self.ds, self.manifest, self.canonical, "x")
        with self.assertRaisesRegex(sm.SplitMembershipError, "does not pin this frozen set"):
            sm.derive(self.unlinked, self.manifest, self.canonical, "x")
        stray = self.dir / "stray.csv"  # same rows, different bytes: not pinned by the dataset manifest
        stray.write_bytes(self.canonical.read_bytes() + b"\n")
        with self.assertRaisesRegex(sm.SplitMembershipError, "canonical CSV"):
            sm.derive(self.ds, self.manifest, stray, "x")

    def test_cli_writes_once_read_only_and_verify_detects_changes(self):
        out = self.dir / "cli_split.json"
        self.addCleanup(lambda: out.exists() and os.chmod(out, stat.S_IWRITE | stat.S_IREAD))
        args = ("derive", "--dataset", self.ds, "--eval-set", self.manifest, "--canonical", self.canonical,
                "--id", "split_cli", "--out", out)
        self.assertEqual(self.quiet(sm.main, *args)[0], 0)
        self.assertFalse(os.stat(out).st_mode & stat.S_IWRITE)  # read-only once written
        self.assertEqual(self.quiet(sm.main, *args)[0], 1)  # never overwritten
        self.assertEqual(self.quiet(sm.main, "verify", out)[0], 1)  # not pinned in TRUSTED yet: refused
        sm.TRUSTED[dm.file_sha256(out)] = "split_cli"  # (the fixture restores TRUSTED)
        self.assertEqual(self.quiet(sm.main, "verify", out)[0], 0)
        self.canonical.write_bytes(self.canonical.read_bytes() + b"\n")
        self.assertEqual(self.quiet(sm.main, "verify", out)[0], 1)


class LoadTests(ControlledFixture):
    def test_schema_and_integrity_violations_are_refused(self):
        cases = {
            "integrity": lambda r: r["members"]["train"].append("syn-extra"),  # not re-signed
        }
        for match, change in cases.items():
            r = json.loads(self.split.read_text(encoding="utf-8"))
            change(r)
            p = self.dir / "t.json"
            p.write_text(json.dumps(r), encoding="utf-8")
            with self.assertRaisesRegex(sm.SplitMembershipError, match):
                sm.load(p, trusted=False)
        t0 = lambda r: r["members"]["test"][0]  # noqa: E731
        resigned = {
            "fields differ": lambda r: r.update(text=[]),
            "LEAKAGE": lambda r: (r["members"]["train"].append(t0(r)), r["members"]["train"].sort(),
                                  r["counts"].update(train=r["counts"]["train"] + 1)),
            "match its count": lambda r: r["counts"].update(validation=1),
            "sorted": lambda r: r["members"]["train"].reverse(),
            "sources": lambda r: r["sources"]["canonical_dataset"].update(sha256="0"),
            "not a centi": lambda r: r.update(schema_version=2),
            "IDs must be": lambda r: r["members"]["train"].__setitem__(0, ""),  # invalid ID
            "IDs must be ": lambda r: r["members"]["train"].append(r["members"]["train"][-1]),  # duplicated ID
        }
        for match, change in resigned.items():
            with self.assertRaisesRegex(sm.SplitMembershipError, match):
                sm.load(self.resigned(change), trusted=False)
            with self.assertRaisesRegex(sm.SplitMembershipError, "not a trusted"):
                sm.load(self.resigned(change))  # and in normal use the trust check refuses first

    def test_only_the_pinned_artifact_is_trusted(self):
        self.assertEqual(sm.load(self.split)["artifact_id"], "split_syn_01")
        ok = self.resigned(lambda r: None)  # same content, re-signed and re-serialised: another file hash
        with self.assertRaisesRegex(sm.SplitMembershipError, "not a trusted"):
            sm.load(ok)
        sm.TRUSTED[dm.file_sha256(ok)] = "some_other_id"  # pinned under another artifact_id
        with self.assertRaisesRegex(sm.SplitMembershipError, "artifact_id differs"):
            sm.load(ok)
        with mock.patch.dict(sm.TRUSTED, clear=True):  # nothing pinned: everything refused (fails closed)
            with self.assertRaisesRegex(sm.SplitMembershipError, "not a trusted"):
                sm.load(self.split)
            self.assertEqual(self.quiet(sm.main, "verify", self.split)[0], 1)

    def test_load_rows_keeps_only_requested_ids(self):
        r = sm.load(self.split)
        keep, test = set(r["members"]["train"]) | set(r["members"]["validation"]), set(r["members"]["test"])
        df = sm.load_rows(self.canonical, keep, test)
        self.assertEqual(set(df["comment_id"]), keep)
        self.assertFalse(set(df["text"]) & self.test_texts)
        with self.assertRaisesRegex(sm.SplitMembershipError, "in no part"):
            sm.load_rows(self.canonical, keep - {min(keep)}, test)
        with self.assertRaisesRegex(sm.SplitMembershipError, "missing"):
            sm.load_rows(self.canonical, keep | {"syn-absent"}, test)
        dup = self.dir / "dup.csv"
        dup.write_bytes(self.canonical.read_bytes() + self.canonical.read_bytes().splitlines(keepends=True)[1])
        with self.assertRaisesRegex(sm.SplitMembershipError, "duplicate"):
            sm.load_rows(dup, keep, test)
        bad = self.save(self.pool.head(2), "wrong_columns.csv")
        with self.assertRaises(DatasetReadError):
            sm.load_rows(bad, keep, test)

    def test_scanner_matches_csv_reader_and_never_parses_protected_records(self):
        rows = [["comment_id", "text", "language", "sentiment"],
                ["k1", "Synthetic plain kept comment", "en", "positive"],
                ['k"2', 'Synthetic, "quoted"\r\nmultiline kept comment', "en", "negative"],
                ["p1", 'Synthetic PROTECTED, "secret"\nline two', "en", "mixed"],
                ["k3", "Synthetic third kept comment", "en", "neutral"],
                ["p2", "Synthetic PROTECTED plain", "en", "neutral"]]
        buf = io.StringIO()
        csv.writer(buf).writerows(rows)
        crlf = buf.getvalue()
        lf_blank = crlf.replace("\r\nk", "\nk").replace("\r\np", "\np").replace("\nk3", "\n\nk3")
        for name, body in (("crlf.csv", crlf), ("lf_blank.csv", lf_blank)):
            path = self.dir / name
            path.write_bytes(("\ufeff" + body).encode("utf-8"))
            with path.open(encoding="utf-8-sig", newline="") as f:
                expected = [r for r in csv.reader(f) if r][1:]
            parsed, real_parse = [], sm._parse
            with mock.patch.object(sm, "_parse", side_effect=lambda raw: (parsed.append(raw), real_parse(raw))[1]):
                df = sm.load_rows(path, {"k1", 'k"2', "k3"}, {"p1", "p2"})
            self.assertEqual(df.values.tolist(), [r for r in expected if r[0].startswith("k")])
            self.assertEqual(len(parsed), 4)  # the header and the three kept records only
            self.assertFalse([p for p in parsed if "PROTECTED" in p or "mixed" in p])
        broken = self.dir / "broken.csv"
        broken.write_text('comment_id,text,language,sentiment\nk1,"unterminated,en,positive\n', encoding="utf-8")
        with self.assertRaises(DatasetReadError):
            sm.load_rows(broken, {"k1"}, set())
