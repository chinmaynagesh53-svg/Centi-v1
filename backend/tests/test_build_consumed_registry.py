"""Phase 2 registry builder. SYNTHETIC records only, every file under the isolated temp dir."""

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from backend.tests.isolation import isolated
from scripts import build_consumed_registry as b, consumed_registry as cr

ROWS = [("syn-1", "Synthetic good product.", "positive"), ("SYN-2 ", "Synthetic late delivery.", "negative"),
        ("syn-3", "Synthetic &amp; neutral note.", "neutral")]


def setUpModule():
    unittest.enterModuleContext(isolated())


LOG_HEADER = "comment_id,original_text_sha256,new_text_sha256"
PRE = cr.sha256(b"Synthetic pre-redaction text.")
COMMITTED_LOGS = b.REDACTION_LOGS  # captured at import, before any test patches it
COMMITTED_SOURCES = b.SOURCES  # likewise


def csv_bytes(rows, header="comment_id,text,sentiment"):
    out = io.StringIO()
    pd.DataFrame(rows, columns=header.split(",")).to_csv(out, index=False)
    return out.getvalue().encode("utf-8")


class BuilderTests(unittest.TestCase):
    def setUp(self):
        # A synthetic repository: ROOT is patched so every recorded path is relative to it.
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="centi_build_test_"))).resolve()
        self.enterContext(mock.patch.object(b, "ROOT", self.dir))
        (self.dir / "data" / "consumed").mkdir(parents=True)
        (self.dir / "docs" / "provenance").mkdir(parents=True)
        self.out, self.record = b.outputs(1)
        self.src = self.put("synthetic_a.csv", csv_bytes(ROWS))
        self.log = self.put("synthetic_log.csv", csv_bytes([("syn-3", PRE, "")], LOG_HEADER))
        # Never the real approved list: every test uses synthetic logs.
        self.approve(("S1", self.log))
        # Never the real source table either.
        self.sources = self.use(("synthetic_a", self.src, 3))

    def put(self, name, data):
        (self.dir / name).parent.mkdir(parents=True, exist_ok=True)
        (self.dir / name).write_bytes(data)
        return self.dir / name

    def approve(self, *entries):
        """Replace the approved list with (ID, path[, sha256]) entries; sha256 defaults to the file's own."""
        selected = tuple((e[0], Path(e[1]).relative_to(self.dir).as_posix(), e[2] if len(e) > 2 else cr.sha256(Path(e[1]).read_bytes()))
                         for e in entries)
        self.enterContext(mock.patch.object(b, "REDACTION_LOGS", selected))

    def use(self, *entries):
        """Replace SOURCES with (ID, path, expected[, kind[, sha256]]) entries; kind defaults to session, sha256 to
        the file's own. Returns the matching build() sources."""
        table = tuple((e[0], Path(e[1]).relative_to(self.dir).as_posix(), e[2], e[3] if len(e) > 3 else "session",
                       e[4] if len(e) > 4 else cr.sha256(Path(e[1]).read_bytes())) for e in entries)
        self.enterContext(mock.patch.object(b, "SOURCES", table))
        return [(i, self.dir / p, n, k, h) for i, p, n, k, h in table]

    def arg(self):
        """The default --source arguments, matching setUp's table."""
        return ["synthetic_a", str(self.src), "3", "session:" + cr.sha256(self.src.read_bytes())]

    def build(self, sources=None, **kw):
        return self.build_with_evidence(sources, **kw)[0]

    def build_with_evidence(self, sources=None, **kw):
        args = {"version": 1, "created": "2000-01-01", "decision": "synthetic-test", **kw}
        return b.build(self.sources if sources is None else sources, **args)

    def refuses(self, fn, *args, **kw):
        with self.assertRaises(b.BuildError):
            fn(*args, **kw)

    def test_happy_path_parses_with_guard(self):
        raw = self.build()
        r = cr._parse(raw, 1)
        self.assertEqual(raw, cr.canonical_bytes(r))
        self.assertEqual(r["ids"], ["syn-1", "syn-2", "syn-3"])
        self.assertEqual(r["counts"]["records"], 3)
        self.assertIn(cr.sha256(b"Synthetic late delivery."), r["text_sha256"])
        self.assertEqual(r["sources"], [{"name": "synthetic_a", "sha256": cr.sha256(self.src.read_bytes()),
                                         "records": 3}])
        # The built file makes the guard refuse a consumed record once pinned.
        b.write(raw, b"{}\n", self.out, 1)
        with mock.patch.object(cr, "REGISTRY_DIR", self.out.parent), \
                mock.patch.object(cr, "PINS", ((1, cr.sha256(raw)),)):
            with self.assertRaises(cr.ConsumedGuardError) as caught:
                cr.require_clean(texts=["SYNTHETIC  good product."])
            self.assertEqual(caught.exception.code, "consumed_match")
            cr.require_clean(ids=["fresh-1"], texts=["A fresh synthetic sentence."])

    def test_two_sources_and_approved_redaction_logs(self):
        other = self.put("synthetic_b.csv", csv_bytes([("syn-1", "Synthetic good product.", "x")]))
        pre2 = cr.sha256(b"Another synthetic pre-redaction text.")
        log2 = self.put("synthetic_log2.csv", csv_bytes([("syn-1", pre2, "")], LOG_HEADER))
        self.approve(("S1", self.log), ("S2", log2))
        r = cr._parse(self.build(self.use(("synthetic_a", self.src, 3), ("synthetic_b", other, 1))), 1)
        self.assertEqual(r["counts"]["records"], 4)
        self.assertEqual(r["counts"]["ids"], 3)
        self.assertTrue({PRE, pre2} <= set(r["text_sha256"]))

    def test_hash_counts_separate_source_and_log_hashes(self):
        good = cr.sha256(b"Synthetic good product.")  # a source text's own hash, also listed in a log
        overlap = self.put("synthetic_log_overlap.csv", csv_bytes([("syn-1", good, ""), ("syn-3", PRE, "")],
                                                                  LOG_HEADER))
        for case, log, expected in (("disjoint", self.log, (3, 1, 0, 4)), ("overlap", overlap, (3, 2, 1, 4))):
            with self.subTest(case):
                self.approve(("S1", log))
                raw, evidence = self.build_with_evidence()
                counts = evidence["hash_counts"]
                self.assertEqual(counts, dict(zip(
                    ("from_source_text", "from_redaction_logs", "in_both", "registry_text_sha256"), expected)))
                self.assertEqual(counts["from_source_text"] + counts["from_redaction_logs"] - counts["in_both"],
                                 counts["registry_text_sha256"])
                r = cr._parse(raw, 1)
                self.assertEqual(r["counts"]["text_sha256"], counts["registry_text_sha256"])
                self.assertEqual(len(r["text_sha256"]), counts["registry_text_sha256"])
                self.assertNotIn(good.encode(), repr(evidence).encode())

    def test_approved_list_is_the_owner_selection(self):
        # The committed list is exactly the 2026-11-25 owner selection. Checked without touching the files.
        self.assertEqual(COMMITTED_LOGS, (
            ("P1", "data/annotations/working/review_08_privacy_log_combined.csv",
             "c69d673f257d3b956d72ebc4f793bfa1b4b25a33186dd5dc2eec6b7ba017cd43"),
            ("P2", "data/annotations/working/twx384_02_privacy_log.csv",
             "d2b1f20897ed33196f66e855702b142853fbc4cb31a8af402b69f93b13f1ed16"),
            ("P4", "data/annotations/working/twx627_01_privacy_applied_log.csv",
             "56d1833a9a8f5d61e1e853ddb021f3953624dd2d032eb151bc29fbd955dacf3b")))

    def test_log_hash_checked_before_parsing(self):
        changed = self.put("synthetic_changed.csv", csv_bytes([("syn-3", PRE, "")], LOG_HEADER) + b"\n")
        self.approve(("S1", changed, cr.sha256(self.log.read_bytes())))
        real = pd.read_csv
        with mock.patch.object(b.pd, "read_csv", side_effect=real) as read:
            with self.assertRaises(b.BuildError) as caught:
                self.build()
        self.assertIn("S1: sha256 differs", str(caught.exception))
        self.assertEqual(read.call_count, 2)  # the source's header and columns only; the log was never parsed

    def test_refuses_bad_selected_logs(self):
        empty = self.put("synthetic_empty.csv", (LOG_HEADER + "\n").encode())
        bad = self.put("synthetic_badlog.csv", csv_bytes([("syn-3", "not a hash", "")], LOG_HEADER))
        folder = self.dir / "synthetic_folder.csv"
        folder.mkdir()
        cases = {"missing": [("S1", self.dir / "missing.csv", PRE)], "folder": [("S1", folder, PRE)],
                 "zero rows": [("S1", empty)], "invalid hash value": [("S1", bad)],
                 "duplicate id": [("S1", self.log), ("S1", bad)],
                 "duplicate path": [("S1", self.log), ("S2", self.dir / "SYNTHETIC_LOG.csv", PRE)],
                 "duplicate file hash": [("S1", self.log), ("S2", self.put("synthetic_twin.csv",
                                                                           self.log.read_bytes()))],
                 "uppercase approved hash": [("S1", self.log, cr.sha256(self.log.read_bytes()).upper())],
                 "empty list": []}
        for case, entries in cases.items():
            with self.subTest(case):
                self.approve(*entries)
                self.refuses(self.build)

    def test_redaction_logs_are_not_arguments(self):
        self.assertRaises(TypeError, b.build, self.sources, 1, "2000-01-01",
                          "synthetic-test", redaction_logs=[self.log])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            b.main(["--source", *self.arg(), "--redaction-log", str(self.log), "--version",
                    "1", "--date", "2000-01-01", "--decision", "synthetic-test",
                    "--output", str(self.out)])
        self.assertFalse(self.out.exists() or self.record.exists())

    def test_deterministic(self):
        first = self.build()
        copy = self.put("synthetic_copy.csv", self.src.read_bytes())
        self.assertEqual(first, self.build(self.use(("synthetic_a", copy, 3))))

    def test_output_has_no_text_or_label(self):
        raw = self.build()
        for _, text, label in ROWS:
            self.assertNotIn(text.encode(), raw)
            self.assertNotIn(label.encode(), raw)
        self.assertNotIn(b"sentiment", raw)

    def test_label_column_never_read(self):
        real = pd.read_csv
        with mock.patch.object(b.pd, "read_csv", side_effect=real) as read:
            self.build()
        for call in read.call_args_list:
            self.assertTrue(call.kwargs.get("nrows") == 0
                            or call.kwargs.get("usecols") in (["comment_id", "text"], [b.LOG_COLUMN]))
        garbage = csv_bytes([(i, t, "\x00not-a-label" * 3) for i, t, _ in ROWS])
        src = self.put("synthetic_garbage.csv", garbage)
        self.assertEqual(cr._parse(self.build(self.use(("synthetic_a", src, 3))), 1)["counts"]["records"], 3)

    def main(self, *sources, output=None):
        args = ["--version", "1", "--date", "2000-01-01", "--decision", "synthetic-test", "--output",
                str(output or self.out)]
        for s in sources or (self.arg(),):
            args += ["--source", *s]
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = b.main(args)
        return code, stdout.getvalue() + stderr.getvalue()

    def test_companion_content(self):
        other = self.put("sub/synthetic_b.csv", csv_bytes([("syn-1", "Synthetic good product.", "x")]))
        sha_a, sha_b = cr.sha256(self.src.read_bytes()), cr.sha256(other.read_bytes())
        self.use(("synthetic_a", self.src, 3), ("synthetic_b", other, 1, "recorded"))
        code, _ = self.main(["synthetic_b", str(other), "1", "recorded:" + sha_b.upper()], self.arg())
        self.assertEqual(code, 0)
        raw = self.record.read_bytes()
        c = json.loads(raw)
        self.assertEqual(raw, cr.canonical_bytes(c))
        self.assertEqual(set(c), {"format", "version", "created", "registry", "hash_counts", "sources",
                                  "redaction_logs", "builder", "runtime", "command"})
        registry = self.out.read_bytes()
        self.assertEqual(c["registry"], {"path": "data/consumed/consumed_registry_v1.json",
                                         "sha256": cr.sha256(registry), "counts": json.loads(registry)["counts"]})
        self.assertEqual((c["format"], c["version"], c["created"]),
                         ("centi-consumed-registry-build/1", 1, {"date": "2000-01-01", "decision": "synthetic-test"}))
        self.assertEqual(c["hash_counts"], {"from_source_text": 3, "from_redaction_logs": 1, "in_both": 0,
                                            "registry_text_sha256": 4})
        self.assertEqual(c["sources"], [
            {"name": "synthetic_a", "path": "synthetic_a.csv", "sha256": sha_a, "records": 3, "expected_records": 3,
             "expected_sha256": sha_a, "hash_check": "session"},
            {"name": "synthetic_b", "path": "sub/synthetic_b.csv", "sha256": sha_b, "records": 1,
             "expected_records": 1, "expected_sha256": sha_b, "hash_check": "recorded"}])
        self.assertEqual(c["redaction_logs"], [{"id": "S1", "path": "synthetic_log.csv",
                                                "sha256": cr.sha256(self.log.read_bytes())}])
        self.assertEqual(c["builder"], {"path": "scripts/build_consumed_registry.py",
                                        "sha256": cr.sha256(Path(b.__file__).read_bytes())})
        self.assertEqual(set(c["runtime"]), {"python", "pandas"})
        self.assertEqual(c["command"], ["--version", "1", "--date", "2000-01-01", "--decision", "synthetic-test",
                                        "--source", "synthetic_b", "sub/synthetic_b.csv", "1", "recorded:" + sha_b,
                                        "--source", "synthetic_a", "synthetic_a.csv", "3", "session:" + sha_a,
                                        "--output", "data/consumed/consumed_registry_v1.json"])
        # Repository-relative only, and no text, label, ID or record hash.
        for absolute in (str(self.dir), self.dir.as_posix(), str(b.Path.home()), "\\\\"):
            self.assertNotIn(absolute.encode(), raw)
        for i, text, label in ROWS:
            for value in (i.strip(), text, label):
                self.assertNotIn(value.encode(), raw)
        for h in json.loads(registry)["text_sha256"] + json.loads(registry)["match_sha256"]:
            self.assertNotIn(h.encode(), raw)

    def test_companion_deterministic(self):
        raw, evidence = self.build_with_evidence()
        again, evidence2 = self.build_with_evidence()
        self.assertEqual(b.companion(raw, evidence, 1, "2000-01-01", "synthetic-test"),
                         b.companion(again, evidence2, 1, "2000-01-01", "synthetic-test"))

    def test_companion_written_before_registry(self):
        real = open

        def failing(path, mode):
            if Path(path) == self.out:
                raise OSError("synthetic failure")
            return real(path, mode)
        with mock.patch.object(b, "open", failing, create=True):
            code, printed = self.main()
        self.assertEqual(code, 1)
        self.assertTrue(self.record.exists())  # left in place, never deleted silently
        self.assertFalse(self.out.exists())
        self.assertIn("docs/provenance/consumed_registry_v1.build.json was written but the registry was not", printed)
        self.assertIn("must not be committed or pinned", printed)

    def test_refuses_existing_output(self):
        for existing in (self.out, self.record):
            with self.subTest(existing.name):
                existing.write_bytes(b"existing")
                code, _ = self.main()
                self.assertEqual(code, 1)
                self.assertEqual(existing.read_bytes(), b"existing")
                self.assertEqual([p.name for p in (self.out, self.record) if p.exists()], [existing.name])
                existing.unlink()

    def test_refuses_wrong_output_or_missing_folder(self):
        raw = self.build()
        for output in (self.dir / "consumed_registry_v1.json", self.out.with_name("consumed_registry_v2.json")):
            self.refuses(b.write, raw, b"{}\n", output, 1)
        self.out.parent.rmdir()
        self.refuses(b.write, raw, b"{}\n", self.out, 1)
        self.assertFalse(self.out.parent.exists() or self.record.exists())

    def test_refuses_paths_outside_root(self):
        outside = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="centi_build_outside_")))
        src = outside / "synthetic_a.csv"
        src.write_bytes(self.src.read_bytes())
        sha = cr.sha256(src.read_bytes())
        self.refuses(self.build, [("synthetic_a", src, 3, "session", sha)])
        self.refuses(self.build, [("synthetic_a", self.dir / ".." / outside.name / "synthetic_a.csv", 3, "session",
                                   sha)])
        self.refuses(b.write, self.build(), b"{}\n", outside / "consumed_registry_v1.json", 1)
        log = outside / "synthetic_log.csv"
        log.write_bytes(self.log.read_bytes())
        sha = cr.sha256(log.read_bytes())
        for entry in (str(log), f"../{outside.name}/synthetic_log.csv", "sub\\..\\synthetic_log.csv"):
            with self.subTest(entry), mock.patch.object(b, "REDACTION_LOGS", (("S1", entry, sha),)):
                self.refuses(self.build)
        self.assertFalse(self.out.exists() or self.record.exists())

    def rebuild_paths(self):
        (self.dir / "data" / "consumed" / "rebuild").mkdir()
        folder = self.dir / "data" / "consumed" / "rebuild"
        return folder / "consumed_registry_v1.json", folder / "consumed_registry_v1.build.json"

    def rebuild_main(self, registry, record):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = b.main(["--version", "1", "--date", "2000-01-01", "--decision", "synthetic-test",
                           "--source", *self.arg(), "--output", str(registry), "--companion-output", str(record)])
        return code, stdout.getvalue() + stderr.getvalue()

    def test_default_outputs_unchanged(self):
        self.assertEqual(b.outputs(1), (self.dir / "data/consumed/consumed_registry_v1.json",
                                        self.dir / "docs/provenance/consumed_registry_v1.build.json"))
        self.assertEqual(b.destinations(1, self.out), (self.out, self.record))
        self.refuses(b.destinations, 1, self.dir / "data/consumed/rebuild.json")  # still needs --companion-output

    def test_reproducibility_build_is_byte_identical(self):
        self.assertEqual(self.main()[0], 0)
        original, original_record = self.out.read_bytes(), self.record.read_bytes()
        registry, record = self.rebuild_paths()
        code, printed = self.rebuild_main(registry, record)
        self.assertEqual(code, 0, printed)
        self.assertEqual(registry.read_bytes(), original)
        self.assertEqual(cr.sha256(registry.read_bytes()), cr.sha256(original))
        self.assertIn(f"registry file sha256: {cr.sha256(original)}", printed)
        self.assertEqual(cr._parse(registry.read_bytes(), 1)["version"], 1)
        self.assertNotIn(b"rebuild", registry.read_bytes())
        self.assertEqual((self.out.read_bytes(), self.record.read_bytes()), (original, original_record))
        c, first = json.loads(record.read_bytes()), json.loads(original_record)
        self.assertEqual(set(c), set(first))  # same companion schema; only its own paths differ
        self.assertEqual(c["registry"], {**first["registry"], "path": "data/consumed/rebuild/consumed_registry_v1.json"})
        self.assertEqual(c["command"], first["command"][:-1] + [
            "data/consumed/rebuild/consumed_registry_v1.json",
            "--companion-output", "data/consumed/rebuild/consumed_registry_v1.build.json"])

    def test_reproducibility_refuses_existing_outputs(self):
        registry, record = self.rebuild_paths()
        for existing, other in ((registry, record), (record, registry)):
            with self.subTest(existing.name):
                existing.write_bytes(b"existing")
                code, printed = self.rebuild_main(registry, record)
                self.assertEqual(code, 1)
                self.assertIn("already exists", printed)
                self.assertEqual(existing.read_bytes(), b"existing")
                self.assertFalse(other.exists())
                existing.unlink()

    def test_reproducibility_refuses_bad_destinations(self):
        registry, record = self.rebuild_paths()
        outside = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="centi_build_outside_")))
        for case, (reg, rec) in {
                "same file": (registry, registry),
                "same file, other case": (registry, registry.with_name("CONSUMED_REGISTRY_V1.JSON")),
                "same file via ..": (registry, registry.parent / ".." / "rebuild" / registry.name),
                "registry outside": (outside / "r.json", record),
                "companion outside": (registry, outside / "c.json"),
                "registry via ..": (self.dir / ".." / outside.name / "r.json", record),
                "missing folder": (registry.parent / "missing" / "r.json", record)}.items():
            with self.subTest(case):
                code, _ = self.rebuild_main(reg, rec)
                self.assertEqual(code, 1)
                self.assertEqual(sorted(p.name for p in registry.parent.iterdir()), [])
                self.assertEqual(list(outside.iterdir()), [])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            b.main(["--verify", "--version", "1", "--companion-output", str(record)])

    def test_refuses_bad_inputs(self):
        eval_set = self.put("eval_set.csv", self.src.read_bytes())
        split = self.put("synthetic_split_test.csv", self.src.read_bytes())
        split_col = self.put("synthetic_c.csv", csv_bytes([(i, t, "test") for i, t, _ in ROWS],
                                                          "comment_id,text,split"))
        no_text = self.put("synthetic_d.csv", csv_bytes([(i, l) for i, _, l in ROWS], "comment_id,sentiment"))
        empty_id = self.put("synthetic_e.csv", csv_bytes([("  ", "Synthetic text.", "positive")]))
        empty_text = self.put("synthetic_f.csv", csv_bytes([("syn-9", " ​ ", "positive")]))
        for path, count in ((eval_set, 3), (split, 3), (split_col, 3), (no_text, 3), (empty_id, 1),
                            (empty_text, 1), (self.src, 4), (self.dir / "missing.csv", 3)):
            with self.subTest(path=path.name):
                sha = cr.sha256(path.read_bytes()) if path.is_file() else "0" * 64
                self.refuses(self.build, self.use(("synthetic_a", path, count, "session", sha)))
        with self.subTest("sha mismatch"):
            self.refuses(self.build, self.use(("synthetic_a", self.src, 3, "session", "0" * 64)))
            self.build(self.use(("synthetic_a", self.src, 3)))
        for kw in ({"version": 0}, {"created": "2000-1-1"}, {"decision": "has space"}):
            with self.subTest(kw=kw):
                self.refuses(self.build, **kw)

    def test_cli_prints_counts_and_hash_only(self):
        out = self.out
        (code, first), (again, second) = self.main(), self.main()
        self.assertEqual((code, again), (0, 1))
        printed = first + second
        self.assertIn(cr.sha256(out.read_bytes()), printed)
        self.assertIn("companion build record: docs/provenance/consumed_registry_v1.build.json", printed)
        self.assertIn("from source text: 3; from redaction logs: 1; in both: 0; registry: 4", printed)
        for i, text, label in ROWS:
            self.assertNotIn(text, printed)
            self.assertNotIn(i.strip(), printed)
        for h in cr._parse(out.read_bytes(), 1)["text_sha256"]:
            self.assertNotIn(h, printed)

    def test_does_not_need_active_registry(self):
        with mock.patch.object(cr, "PINS", ()):
            cr._parse(self.build(), 1)

    # The fixed source table (owner decisions A-D, 6a-6c, 2026-11-25).
    def test_committed_source_table(self):
        # Checked without touching any file: shape and partitions only, against the owner's decisions.
        t = COMMITTED_SOURCES
        ids = [s[0] for s in t]
        expected_ids = ({f"B{n}" for n in (1, 2, 3, 4, 5, 7, 8, 9, 10, 12)} | {f"C{n}" for n in range(1, 6)}
                        | {f"I{n:02d}" for n in range(1, 31)} | {"N3"})
        self.assertEqual((len(t), len(set(ids)), set(ids)), (46, 46, expected_ids))
        self.assertNotIn("B6", ids)
        self.assertFalse(any(s[1].endswith("eval_set.csv") for s in t))
        self.assertEqual({s[0] for s in t if s[2] is None}, {"B3", "B4", "B5", "B7", "B9", "B12", "C4", "C5"})
        self.assertTrue(all(s[2] is None or (type(s[2]) is int and s[2] >= 1) for s in t))
        recorded = {s[0] for s in t if s[3] == "recorded"}
        self.assertEqual(recorded, {"B1", "B2", "B3", "B4", "B5", "B7", "B8", "B9", "B10", "C1", "C2", "C3", "C4",
                                    "C5", "B12", "I23", "N3", "I28", "I29", "I30"})
        self.assertEqual({s[0] for s in t if s[3] == "session"}, expected_ids - recorded)
        self.assertEqual((len(recorded), len(expected_ids - recorded)), (20, 26))
        self.assertEqual(t[0], ("B1", "data/datasets/centi_v1_en_canonical_01.csv", 1094, "recorded",
                                "3d6dbf96f770bb148ceac590dd15b0858b41836eb072e003e333b6b6eeb34205"))
        with mock.patch.object(b, "SOURCES", t):
            self.assertEqual(len(b._approved_sources()), 46)  # valid, unique IDs, paths and hashes

    def test_refuses_bad_source_table(self):
        sha = cr.sha256(self.src.read_bytes())
        good = ("synthetic_a", "synthetic_a.csv", 3, "session", sha)
        other = ("synthetic_b", "synthetic_b.csv", 1, "recorded", "b" * 64)
        cases = {"empty": (), "not a tuple": [good], "short entry": (good[:4],),
                 "bad id": (("has space",) + good[1:],), "zero count": (good[:2] + (0,) + good[3:],),
                 "count as text": (good[:2] + ("3",) + good[3:],), "bool count": (good[:2] + (True,) + good[3:],),
                 "bad kind": (good[:3] + ("baseline",) + good[4:],), "short hash": (good[:4] + ("0" * 63,),),
                 "uppercase hash": (good[:4] + (sha.upper(),),),
                 "absolute path": ((good[0], str(self.src)) + good[2:],),
                 "backslash path": ((good[0], "sub\\..\\synthetic_a.csv") + good[2:],),
                 "eval_set": ((good[0], "eval_set.csv") + good[2:],),
                 "duplicate id": (good, ("synthetic_a",) + other[1:]),
                 "duplicate path": (good, (other[0], "SYNTHETIC_A.csv") + other[2:]),
                 "duplicate hash": (good, other[:4] + (sha,))}
        for case, table in cases.items():
            with self.subTest(case), mock.patch.object(b, "SOURCES", table):
                with self.assertRaises(b.BuildError) as caught:
                    self.build()
                self.assertIn("approved source table", str(caught.exception))

    def test_source_inventory_enforced(self):
        other = self.put("synthetic_b.csv", csv_bytes([("syn-1", "Synthetic good product.", "x")]))
        a, o = self.use(("synthetic_a", self.src, 3), ("synthetic_b", other, 1, "recorded"))
        cases = {"missing": ([a], "missing from the approved table: synthetic_b"),
                 "none": ([], "at least one source"),
                 "duplicate": ([a, a, o], "must be unique"),
                 "unexpected": ([a, o, ("synthetic_c", self.src, 3, "session", a[4])],
                                "not in the approved table: synthetic_c"),
                 "paths swapped": ([(a[0], o[1], *a[2:]), (o[0], a[1], *o[2:])], "path differs"),
                 "wrong count": ([(*a[:2], 4, *a[3:]), o], "expected count differs"),
                 "unknown for a known count": ([(*a[:2], None, *a[3:]), o], "expected count differs"),
                 "wrong hash label": ([(*a[:3], "recorded", a[4]), o], "hash label or value differs"),
                 "wrong hash value": ([(*a[:4], "0" * 64), o], "hash label or value differs"),
                 "other source's hash": ([(*a[:4], o[4]), o], "hash label or value differs")}
        real = pd.read_csv
        for case, (sources, fragment) in cases.items():
            with self.subTest(case), mock.patch.object(b.pd, "read_csv", side_effect=real) as read:
                with self.assertRaises(b.BuildError) as caught:
                    self.build(sources)
                self.assertIn(fragment, str(caught.exception))
                self.assertEqual(read.call_count, 0)  # refused before any file was parsed
        self.assertEqual(cr._parse(self.build([o, a]), 1)["counts"]["records"], 4)  # the complete table, any order

    def test_unknown_expected_count(self):
        self.use(("synthetic_a", self.src, None))
        sha = cr.sha256(self.src.read_bytes())
        code, _ = self.main(["synthetic_a", str(self.src), "unknown", "session:" + sha])
        self.assertEqual(code, 0)
        c = json.loads(self.record.read_bytes())
        self.assertEqual(c["sources"], [{"name": "synthetic_a", "path": "synthetic_a.csv", "sha256": sha,
                                         "records": 3, "expected_records": None, "expected_sha256": sha,
                                         "hash_check": "session"}])
        self.assertEqual(c["command"][6:11], ["--source", "synthetic_a", "synthetic_a.csv", "unknown",
                                              "session:" + sha])
        self.assertEqual(cr._parse(self.out.read_bytes(), 1)["sources"][0]["records"], 3)  # observed, in the registry
        self.refuses(self.build, [("synthetic_a", self.src, 3, "session", sha)])  # a count is never assumed
        empty = self.put("synthetic_empty_source.csv", csv_bytes([]))
        for count in (None, 1):
            with self.subTest(count=count):
                with self.assertRaises(b.BuildError) as caught:
                    self.build(self.use(("synthetic_a", empty, count)))
                self.assertIn("has no records", str(caught.exception))

    def test_hash_mismatch_names_the_kind(self):
        real = pd.read_csv
        for kind, wording in (("recorded", "recorded hash"), ("session", "session-only hash")):
            with self.subTest(kind):
                sources = self.use(("synthetic_a", self.src, 3, kind, "0" * 64))
                with mock.patch.object(b.pd, "read_csv", side_effect=real) as read:
                    with self.assertRaises(b.BuildError) as caught:
                        self.build(sources)
                self.assertIn(f"synthetic_a: sha256 differs from the {wording}", str(caught.exception))
                self.assertEqual(read.call_count, 0)  # checked before parsing
                code, printed = self.main(["synthetic_a", str(self.src), "3", f"{kind}:{'0' * 64}"])
                self.assertEqual(code, 1)
                self.assertIn(f"differs from the {wording}", printed)
                self.assertFalse(self.out.exists() or self.record.exists())
                self.assertEqual(b.SOURCES[0][4], "0" * 64)  # never refreshed or replaced

    def test_source_arguments(self):
        sha = "ab" * 32
        self.assertEqual(b._source(["X1", "p.csv", "unknown", "session:" + sha]),
                         ("X1", Path("p.csv"), None, "session", sha))
        self.assertEqual(b._source(["X1", "p.csv", "12", "recorded:" + sha.upper()])[2:], (12, "recorded", sha))
        bad = {"no hash": ["X1", "p.csv", "3"], "extra value": ["X1", "p.csv", "3", "session:" + sha, "x"],
               "unlabelled hash": ["X1", "p.csv", "3", sha], "unknown label": ["X1", "p.csv", "3", "sha256:" + sha],
               "label case": ["X1", "p.csv", "3", "Session:" + sha], "label only": ["X1", "p.csv", "3", "session:"],
               "short hash": ["X1", "p.csv", "3", "session:" + sha[:-1]],
               "not hex": ["X1", "p.csv", "3", "session:" + "g" * 64]}
        for records in ("0", "-1", "3.0", "", " 3", "+3", "Unknown", "٣", "none"):
            bad[f"records {records!r}"] = ["X1", "p.csv", records, "session:" + sha]
        for case, values in bad.items():
            with self.subTest(case):
                self.refuses(b._source, values)
        code, printed = self.main(["synthetic_a", str(self.src), "3", cr.sha256(self.src.read_bytes())])
        self.assertEqual(code, 1)
        self.assertIn("REFUSED: --source hash must be 'recorded:' or 'session:'", printed)
        self.assertFalse(self.out.exists() or self.record.exists())

    # --verify: read-only check before pinning. git is always mocked; the real repository is never queried.
    def built(self, *sources):
        self.assertEqual(self.main(*sources)[0], 0)
        self.git = self.enterContext(mock.patch.object(b.subprocess, "run",
                                                       return_value=subprocess.CompletedProcess([], 0)))

    def snapshot(self):
        return {p: p.read_bytes() if p.is_file() else None for p in self.dir.rglob("*")}

    def verify_main(self, *extra):
        before, pins = self.snapshot(), object()
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.object(cr, "PINS", pins), contextlib.redirect_stdout(stdout), \
                contextlib.redirect_stderr(stderr):
            code = b.main(["--verify", "--version", "1", *extra])
            self.assertIs(cr.PINS, pins)
        self.assertEqual(self.snapshot(), before)  # nothing created, changed or deleted
        return code, stdout.getvalue(), stderr.getvalue()

    def not_ready(self, fragment):
        code, out, err = self.verify_main()
        self.assertEqual((code, out), (1, ""))
        self.assertTrue(err.startswith("NOT READY FOR PINNING: "), err)
        self.assertIn(fragment, err)
        if self.out.exists():
            r = json.loads(self.out.read_bytes())
            for h in r["text_sha256"] + r["match_sha256"] + r["ids"]:
                self.assertNotIn(h, err)

    def tamper(self, change):
        c = json.loads(self.record.read_bytes())
        change(c)
        self.record.write_bytes(cr.canonical_bytes(c))

    def test_verify_ready(self):
        other = self.put("sub/synthetic_b.csv", csv_bytes([("syn-1", "Synthetic good product.", "x")]))
        self.use(("synthetic_a", self.src, 3), ("synthetic_b", other, 1, "recorded"))
        self.built(["synthetic_b", str(other), "1", "recorded:" + cr.sha256(other.read_bytes())], self.arg())
        self.log.unlink()  # redaction logs are never re-read
        code, out, err = self.verify_main()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, f"READY FOR PINNING: registry v1 sha256 {cr.sha256(self.out.read_bytes())} "
                              "(companion docs/provenance/consumed_registry_v1.build.json)\n")
        self.assertEqual(b.verify(1), cr.sha256(self.out.read_bytes()))
        repo = str(Path(b.__file__).resolve().parents[1])
        self.assertNotEqual(Path(repo), self.dir)
        self.assertEqual([c.args[0] for c in self.git.call_args_list[:2]], [
            ["git", "-C", repo, "ls-files", "--error-unmatch", "--", b.BUILDER],
            ["git", "-C", repo, "diff", "--quiet", "HEAD", "--", b.BUILDER]])

    def test_verify_cli_arguments(self):
        self.built()
        for extra in (["--date", "2000-01-01"], ["--output", str(self.out)], ["--source", "a", "b", "1"],
                      ["--decision", "synthetic-test"]):
            with self.subTest(extra), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.verify_main(*extra)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            b.main(["--verify"])
        self.refuses(b.verify, 0)

    def test_verify_missing_files(self):
        self.built()
        for path, fragment in ((self.record, "companion docs/provenance/consumed_registry_v1.build.json is missing"),
                               (self.out, "registry data/consumed/consumed_registry_v1.json is missing")):
            with self.subTest(path.name):
                data = path.read_bytes()
                path.unlink()
                self.not_ready(fragment)
                path.write_bytes(data)

    def test_verify_registry_changed(self):
        self.built()
        self.out.write_bytes(self.out.read_bytes() + b" ")
        self.not_ready("registry file's sha256 differs")

    def test_verify_companion_tampered(self):
        self.built()
        good = self.record.read_bytes()
        cases = {
            "extra field": (lambda c: c.update(extra=1), "fields differ"),
            "missing field": (lambda c: c.pop("runtime"), "fields differ"),
            "extra nested field": (lambda c: c["registry"].update(extra=1), "fields differ"),
            "missing source field": (lambda c: c["sources"][0].pop("expected_sha256"), "fields differ"),
            "missing hash_check": (lambda c: c["sources"][0].pop("hash_check"), "fields differ"),
            "missing expected_records": (lambda c: c["sources"][0].pop("expected_records"), "fields differ"),
            "wrong format": (lambda c: c.update(format="centi-consumed-registry-build/2"), "format or version"),
            "wrong version": (lambda c: c.update(version=2), "format or version"),
            "registry path": (lambda c: c["registry"].update(path="data/consumed/other.json"), "registry path"),
            "registry hash": (lambda c: c["registry"].update(sha256="0" * 64), "sha256 differs"),
            "counts": (lambda c: c["registry"]["counts"].update(ids=2), "counts or created"),
            "created": (lambda c: c["created"].update(decision="other"), "counts or created"),
            "source records": (lambda c: c["sources"][0].update(records=4), "sources differ"),
            "source hash": (lambda c: c["sources"][0].update(sha256="0" * 64), "sources differ"),
            "hash_counts identity": (lambda c: c["hash_counts"].update(in_both=1), "hash_counts"),
            "hash_counts negative": (lambda c: c["hash_counts"].update(in_both=-1, from_source_text=2),
                                     "hash_counts"),
            "absolute path": (lambda c: c["sources"][0].update(path=str(self.src)), "repository-relative"),
            "backslash path": (lambda c: c["sources"][0].update(path="sub\\synthetic_a.csv"), "repository-relative"),
            "dotdot path": (lambda c: c["sources"][0].update(path="../synthetic_a.csv"), "repository-relative"),
            "command": (lambda c: c["command"].__setitem__(1, "2"), "command differs"),
            "command source": (lambda c: c["command"].__setitem__(7, "synthetic_x"), "command differs"),
            "builder hash": (lambda c: c["builder"].update(sha256="0" * 64), "builder hash differs"),
            "runtime": (lambda c: c["runtime"].update(pandas=""), "runtime"),
        }
        for case, (change, fragment) in cases.items():
            with self.subTest(case):
                self.tamper(change)
                self.not_ready(fragment)
                self.record.write_bytes(good)
        with self.subTest("non-canonical bytes"):
            self.record.write_bytes(json.dumps(json.loads(good), indent=1).encode())
            self.not_ready("not canonical")
            self.record.write_bytes(good + b"\n")
            self.not_ready("not canonical")
        self.record.write_bytes(good)
        self.assertEqual(self.verify_main()[0], 0)

    def test_verify_source_table(self):
        self.built()
        good = self.record.read_bytes()

        def field(**kw):  # a consistent change: the recorded command is rebuilt so only the table check can catch it
            def change(c):
                c["sources"][0].update(**kw)
                c["command"] = b._command(1, "2000-01-01", "synthetic-test", c["sources"])
            return change
        for case, change in {"count made unknown": field(expected_records=None),
                             "count changed": field(expected_records=4),
                             "session relabelled recorded": field(hash_check="recorded"),
                             "expected hash changed": field(expected_sha256="0" * 64)}.items():
            with self.subTest(case):
                self.tamper(change)
                self.not_ready("sources differ from the approved source table")
                self.record.write_bytes(good)
        other = self.put("synthetic_b.csv", csv_bytes([("syn-1", "Synthetic good product.", "x")]))
        for case, entries in {"table count changed after the build": [("synthetic_a", self.src, None)],
                              "table hash kind changed": [("synthetic_a", self.src, 3, "recorded")],
                              "source added to the table": [("synthetic_a", self.src, 3), ("synthetic_b", other, 1)]
                              }.items():
            with self.subTest(case):
                self.use(*entries)
                self.not_ready("sources differ from the approved source table")
        self.use(("synthetic_a", self.src, 3))
        self.assertEqual(self.verify_main()[0], 0)

    def test_verify_log_selection(self):
        log2 = self.put("synthetic_log2.csv", csv_bytes([("syn-1", cr.sha256(b"Other synthetic."), "")], LOG_HEADER))
        self.approve(("S1", self.log), ("S2", log2))
        self.built()
        good = self.record.read_bytes()
        cases = {"extra": lambda logs: logs.append({**logs[0], "id": "S3"}), "missing": lambda logs: logs.pop(),
                 "changed hash": lambda logs: logs[0].update(sha256="0" * 64),
                 "changed path": lambda logs: logs[0].update(path="other.csv"), "reordered": lambda logs: logs.reverse()}
        for case, change in cases.items():
            with self.subTest(case):
                self.tamper(lambda c: change(c["redaction_logs"]))
                self.not_ready("redaction logs differ from the approved selection")
                self.record.write_bytes(good)
        with self.subTest("approved list changed after the build"):
            self.approve(("S1", self.log))
            self.not_ready("redaction logs differ from the approved selection")

    def test_verify_git(self):
        self.built()
        for case, kw in (("uncommitted", {"return_value": subprocess.CompletedProcess([], 1)}),
                         ("missing git", {"side_effect": FileNotFoundError()}),
                         ("timeout", {"side_effect": subprocess.TimeoutExpired("git", 60)})):
            with self.subTest(case), mock.patch.object(b.subprocess, "run", **kw):
                self.not_ready("untracked or has uncommitted changes, or git is unavailable")

    # Approved historical builders: synthetic commits and blobs, fake git only.
    COMMIT, BLOB = "0123456789abcdef" * 2 + "01234567", b"synthetic historical builder\n"

    def history(self, commit=COMMIT, blob=BLOB, fail=None, resolved=None, dirty=False, stack=None):
        """Fake git; fail maps a subcommand to 'error', 'timeout' or 'missing'. Returns the list of calls."""
        calls = []

        def run(args, **kw):
            calls.append(args)
            sub = args[args.index("-C") + 2]
            how = (fail or {}).get(sub)
            if how == "timeout":
                raise subprocess.TimeoutExpired("git", 60)
            if how == "missing":
                raise FileNotFoundError()
            out = {"rev-parse": ((resolved or commit) + "\n").encode(), "cat-file": blob}.get(sub, b"")
            return subprocess.CompletedProcess(args, 1 if how == "error" or (dirty and sub == "diff") else 0, out, b"")
        (stack.enter_context if stack else self.enterContext)(mock.patch.object(b.subprocess, "run", side_effect=run))
        return calls

    def historical(self, accepted=((COMMIT, None),), recorded=None, stack=None):
        """Allow `accepted` (None hash = the synthetic blob's) and record `recorded` as the companion's builder."""
        accepted = tuple((c, h or cr.sha256(self.BLOB)) for c, h in accepted)
        (stack.enter_context if stack else self.enterContext)(mock.patch.object(b, "ACCEPTED_BUILDERS", accepted))
        self.tamper(lambda c: c["builder"].update(sha256=recorded or cr.sha256(self.BLOB)))

    def test_verify_shipped_allowlist(self):
        self.assertEqual(b.ACCEPTED_BUILDERS, (("4473f84bcde7c73b7766cf17136ed5b30db47f69",
                                                "42ba2399cdc197c6220dcf7fba9fa52eb803c4653b464c52985d0599a2579a2d"),))

    def test_verify_current_builder_never_queries_history(self):
        self.built()
        calls = self.history()
        self.assertEqual(self.verify_main()[0], 0)
        self.assertFalse(any("--no-replace-objects" in c for c in calls))

    def test_verify_historical_builder(self):
        self.built()
        self.historical()
        calls = self.history()
        self.assertEqual(self.verify_main()[0], 0)
        repo = str(Path(b.__file__).resolve().parents[1])
        git = ["git", "--no-replace-objects", "-C", repo]
        self.assertEqual(calls, [
            [*git, "rev-parse", "--verify", "--end-of-options", self.COMMIT + "^{commit}"],
            [*git, "merge-base", "--is-ancestor", "--end-of-options", self.COMMIT, "HEAD"],
            [*git, "cat-file", "blob", "--end-of-options", self.COMMIT + ":scripts/build_consumed_registry.py"],
            ["git", "-C", repo, "ls-files", "--error-unmatch", "--", b.BUILDER],
            ["git", "-C", repo, "diff", "--quiet", "HEAD", "--", b.BUILDER]])

    def test_verify_original_v1_builder(self):
        self.built()
        commit, v1 = b.ACCEPTED_BUILDERS[0]
        self.tamper(lambda c: c["builder"].update(sha256=v1))
        self.history(commit=commit)
        real = cr.sha256  # the real v1 blob is never read: only the fake blob is given the approved hash
        with mock.patch.object(cr, "sha256", side_effect=lambda d: v1 if d is self.BLOB else real(d)):
            self.assertEqual(self.verify_main()[0], 0)
        self.history(commit=commit)
        self.not_ready("builder hash differs")  # the fake blob's real hash is not the approved one

    def test_verify_historical_builder_fails_closed(self):
        self.built()
        good = self.record.read_bytes()
        other = cr.sha256(b"unlisted builder")
        cases = {  # case: (allowlist and companion, fake git, whether git history is queried at all)
            "not an ancestor": ({}, {"fail": {"merge-base": "error"}}, True),
            "missing commit": ({}, {"fail": {"rev-parse": "error"}}, True),
            "rev-parse resolves elsewhere": ({}, {"resolved": "f" * 40}, True),
            "cat-file fails": ({}, {"fail": {"cat-file": "error"}}, True),
            "timeout": ({}, {"fail": {"rev-parse": "timeout"}}, True),
            "git missing": ({}, {"fail": {"cat-file": "missing"}}, True),
            "blob hash mismatch": ({}, {"blob": b"a different builder\n"}, True),
            "hash not allowlisted": ({"recorded": other}, {}, False),
            "short commit": ({"accepted": ((self.COMMIT[:7], None),)}, {"commit": self.COMMIT[:7]}, False),
            "upper-case commit": ({"accepted": ((self.COMMIT.upper(), None),)}, {}, False),
            "non-string commit": ({"accepted": ((None, None),)}, {}, False),
            "malformed hash": ({"accepted": ((self.COMMIT, "abc"),), "recorded": "abc"}, {}, False),
            "one malformed entry": ({"accepted": ((self.COMMIT, None), ("0" * 39, None))}, {}, False),
        }
        for case, (setup, git, queried) in cases.items():
            with self.subTest(case), contextlib.ExitStack() as stack:
                self.historical(**setup, stack=stack)
                calls = self.history(**git, stack=stack)
                self.not_ready("builder hash differs")
                self.assertEqual(any("--no-replace-objects" in c for c in calls), queried)
                self.record.write_bytes(good)

    def test_verify_historical_builder_bypasses_nothing(self):
        self.built()
        self.historical()
        self.history(dirty=True)
        self.not_ready("untracked or has uncommitted changes")  # the current builder must still be committed
        self.history()
        matched = self.record.read_bytes()
        for case, (change, fragment) in {
                "builder path": (lambda c: c["builder"].update(path="scripts/other.py"), "builder hash differs"),
                "registry hash": (lambda c: c["registry"].update(sha256="0" * 64), "sha256 differs"),
                "runtime": (lambda c: c["runtime"].update(pandas=""), "runtime"),
                "command": (lambda c: c["command"].__setitem__(1, "2"), "command differs")}.items():
            with self.subTest(case):
                self.tamper(change)
                self.not_ready(fragment)
                self.record.write_bytes(matched)
        self.assertEqual(self.verify_main()[0], 0)


if __name__ == "__main__":
    unittest.main()
