"""Phase 2 registry builder. SYNTHETIC records only, every file under the isolated temp dir."""

import contextlib
import io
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


def csv_bytes(rows, header="comment_id,text,sentiment"):
    out = io.StringIO()
    pd.DataFrame(rows, columns=header.split(",")).to_csv(out, index=False)
    return out.getvalue().encode("utf-8")


class BuilderTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="centi_build_test_")))
        self.src = self.put("synthetic_a.csv", csv_bytes(ROWS))

    def put(self, name, data):
        (self.dir / name).write_bytes(data)
        return self.dir / name

    def build(self, sources=None, **kw):
        args = {"version": 1, "created": "2000-01-01", "decision": "synthetic-test", **kw}
        return b.build(sources or [("synthetic_a", self.src, 3, None)], **args)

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
        out = self.dir / "consumed_registry_v1.json"
        b.write(raw, out, 1)
        with mock.patch.object(cr, "REGISTRY_DIR", self.dir), mock.patch.object(cr, "PINS", ((1, cr.sha256(raw)),)):
            with self.assertRaises(cr.ConsumedGuardError) as caught:
                cr.require_clean(texts=["SYNTHETIC  good product."])
            self.assertEqual(caught.exception.code, "consumed_match")
            cr.require_clean(ids=["fresh-1"], texts=["A fresh synthetic sentence."])

    def test_two_sources_and_redaction_log(self):
        other = self.put("synthetic_b.csv", csv_bytes([("syn-1", "Synthetic good product.", "x")]))
        pre = cr.sha256(b"Synthetic pre-redaction text.")
        log = self.put("synthetic_log.csv", csv_bytes([("syn-3", pre, "")],
                                                      "comment_id,original_text_sha256,new_text_sha256"))
        r = cr._parse(self.build([("synthetic_a", self.src, 3, None), ("synthetic_b", other, 1, None)],
                                 redaction_logs=[log]), 1)
        self.assertEqual(r["counts"]["records"], 4)
        self.assertEqual(r["counts"]["ids"], 3)
        self.assertIn(pre, r["text_sha256"])
        bad = self.put("synthetic_badlog.csv", csv_bytes([("syn-3", "not a hash", "")],
                                                         "comment_id,original_text_sha256,new_text_sha256"))
        self.refuses(self.build, redaction_logs=[bad])

    def test_deterministic(self):
        copy = self.put("synthetic_copy.csv", self.src.read_bytes())
        self.assertEqual(self.build(), self.build([("synthetic_a", copy, 3, None)]))

    def test_output_has_no_text_or_label(self):
        raw = self.build()
        for _, text, label in ROWS:
            self.assertNotIn(text.encode(), raw)
            self.assertNotIn(label.encode(), raw)
        self.assertNotIn(b"sentiment", raw)

    def test_label_column_never_read(self):
        garbage = csv_bytes([(i, t, "\x00not-a-label" * 3) for i, t, _ in ROWS])
        src = self.put("synthetic_garbage.csv", garbage)
        self.assertEqual(cr._parse(self.build([("synthetic_a", src, 3, None)]), 1)["counts"]["records"], 3)
        real = pd.read_csv
        with mock.patch.object(b.pd, "read_csv", side_effect=real) as read:
            self.build()
        for call in read.call_args_list:
            self.assertTrue(call.kwargs.get("nrows") == 0 or call.kwargs.get("usecols") == ["comment_id", "text"])

    def test_refuses_overwrite(self):
        out = self.dir / "consumed_registry_v1.json"
        out.write_bytes(b"existing")
        self.refuses(b.write, self.build(), out, 1)
        self.assertEqual(out.read_bytes(), b"existing")
        self.refuses(b.write, self.build(), self.dir / "other_name.json", 1)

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
                self.refuses(self.build, [("synthetic_a", path, count, None)])
        with self.subTest("sha mismatch"):
            self.refuses(self.build, [("synthetic_a", self.src, 3, "0" * 64)])
            self.build([("synthetic_a", self.src, 3, cr.sha256(self.src.read_bytes()))])
        for kw in ({"version": 0}, {"created": "2000-1-1"}, {"decision": "has space"}):
            with self.subTest(kw=kw):
                self.refuses(self.build, **kw)

    def test_cli_prints_counts_and_hash_only(self):
        out = self.dir / "consumed_registry_v1.json"
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = b.main(["--source", "synthetic_a", str(self.src), "3", "--version", "1", "--date", "2000-01-01",
                           "--decision", "synthetic-test", "--output", str(out)])
            again = b.main(["--source", "synthetic_a", str(self.src), "3", "--version", "1", "--date",
                            "2000-01-01", "--decision", "synthetic-test", "--output", str(out)])
        self.assertEqual((code, again), (0, 1))
        printed = stdout.getvalue() + stderr.getvalue()
        self.assertIn(cr.sha256(out.read_bytes()), printed)
        for i, text, label in ROWS:
            self.assertNotIn(text, printed)
            self.assertNotIn(i.strip(), printed)
        for h in cr._parse(out.read_bytes(), 1)["text_sha256"]:
            self.assertNotIn(h, printed)

    def test_does_not_need_active_registry(self):
        with mock.patch.object(cr, "PINS", ()):
            cr._parse(self.build(), 1)


if __name__ == "__main__":
    unittest.main()
