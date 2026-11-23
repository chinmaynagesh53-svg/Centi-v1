"""W5 benchmark script: synthetic input, statistics, limits, refusals and output content.

No real model, tokenizer, data or subprocess: a fake loader, classifier and tokenizer stand in, and runs are
called in-process.
"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.tests.isolation import isolated
from scripts import benchmark_w5 as bw


def setUpModule():
    unittest.enterModuleContext(isolated())


class FakeTokenizer:
    """Specials <s> and </s>, then one token per 3-character chunk of every word (so trimming is not word-aligned)."""

    def __call__(self, text):
        ids = [len(w[i:i + 3]) for w in text.split() for i in range(0, len(w), 3)]
        return {"input_ids": [0] + ids + [2]}


class FakeModel:
    def __init__(self, tokenizer=True, max_length=128):
        self.tokenizer = FakeTokenizer() if tokenizer else None
        self.info = {"config": {"max_length": max_length}}
        self.seen = []

    def predict(self, texts):
        self.seen.extend(texts)
        return ["neutral"] * len(texts)


def fake_loader(model, sha="a" * 64):
    def load(directory, model_type, research=False):
        return model, {"model_type": model_type, "weights_sha256": sha, "model_dir": Path(directory).name,
                       "production": False}
    return load


def run_dict(**values):
    base = {"load_s": 1.0, "single_p95_ms": 10.0, "batch_1000_s": 10.0, "peak_memory_bytes": 10, "cuda_available":
            False, "input_sha256": "h", "weights_sha256": "w", "model": {}, "length_basis": "x", "input_texts": 1}
    return {**base, **values}


class SyntheticTextTests(unittest.TestCase):
    def test_exactly_128_tokens_distinct_and_deterministic(self):
        tok = FakeTokenizer()
        texts = bw.synthetic_texts(50, tok)
        self.assertEqual({len(tok(t)["input_ids"]) for t in texts}, {128})
        self.assertEqual(len(set(texts)), 50)
        self.assertEqual(texts, bw.synthetic_texts(50, tok))
        self.assertEqual(texts[0], texts[0].strip())

    def test_without_tokenizer_texts_are_128_words(self):
        texts = bw.synthetic_texts(10)
        self.assertEqual({len(t.split()) for t in texts}, {128})
        self.assertEqual(texts, bw.synthetic_texts(10))

    def test_text_too_short_is_refused(self):
        with self.assertRaises(bw.BenchmarkError):
            bw._fit("too short", lambda t: len(t.split()) + 2, 128)


class StatisticsTests(unittest.TestCase):
    def test_p95_nearest_rank(self):
        self.assertEqual(bw.p95(list(range(1, 101))), 95)
        self.assertEqual(bw.p95(list(range(20, 0, -1))), 19)
        self.assertEqual(bw.p95([7.0] * 3), 7.0)

    def test_median_and_worst(self):
        runs = [run_dict(load_s=v) for v in (3.0, 1.0, 2.0)]
        s = bw.summarise(runs, 5)["load_s"]
        self.assertEqual((s["median"], s["worst"]), (2.0, 3.0))
        self.assertEqual(bw.summarise(runs, 5)["model_files_bytes"]["worst"], 5)

    def test_pass_at_exact_limits_fail_above(self):
        at = {m: lim for m, (lim, _) in bw.LIMITS.items() if m != "model_files_bytes"}
        s = bw.summarise([run_dict(**at)] * 3, 1.5 * 10**9)
        self.assertTrue(all(v["median_passes"] and v["worst_passes"] for v in s.values()))
        above = {m: v * 1.001 for m, v in at.items()}
        s = bw.summarise([run_dict(**at), run_dict(**at), run_dict(**above)], 1.5 * 10**9 + 1)
        for measure in at:
            self.assertTrue(s[measure]["median_passes"])
            self.assertFalse(s[measure]["worst_passes"])
        self.assertFalse(s["model_files_bytes"]["median_passes"])
        self.assertEqual(bw.LIMITS["single_p95_ms"][0], 500.0)
        self.assertEqual(bw.LIMITS["batch_1000_s"][0], 300.0)
        self.assertEqual(bw.LIMITS["load_s"][0], 60.0)
        self.assertEqual(bw.LIMITS["peak_memory_bytes"][0], 2.5e9)


class RunAndReportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.model_dir = self.tmp / "model"
        self.model_dir.mkdir()
        (self.model_dir / "weights.bin").write_bytes(b"x" * 1000)
        (self.model_dir / "metadata.json").write_bytes(b"y" * 24)
        self.out = self.tmp / "w5.json"

    def runner(self, model):
        return lambda d, t, r, n: bw.run_once(d, t, r, n, load=fake_loader(model))

    def test_run_once_uses_128_token_input_and_batch_of_1000(self):
        model = FakeModel()
        run = bw.run_once(self.model_dir, "xlmr", True, 30, load=fake_loader(model))
        self.assertEqual(len(model.seen), bw.WARMUP + 30 + 1000)
        self.assertEqual({len(model.tokenizer(t)["input_ids"]) for t in model.seen}, {128})
        self.assertEqual((run["single_count"], run["batch_count"]), (30, 1000))
        self.assertGreaterEqual(run["single_p95_ms"], run["single_median_ms"])

    def test_run_once_refuses_other_max_length(self):
        with self.assertRaises(bw.BenchmarkError):
            bw.run_once(self.model_dir, "xlmr", True, 30, load=fake_loader(FakeModel(max_length=256)))

    def test_report_has_both_statistics_no_verdict_and_no_text(self):
        model = FakeModel()
        report = bw.benchmark(self.model_dir, "xlmr", self.out, True, 30, runner=self.runner(model))
        written = self.out.read_text(encoding="utf-8")
        self.assertEqual(json.loads(written), report)
        self.assertEqual(len(report["runs"]), 3)
        self.assertEqual(report["model_files_bytes"], 1024)
        self.assertEqual(set(report["summary"]), set(bw.LIMITS))
        for s in report["summary"].values():
            self.assertIn("median_passes", s)
            self.assertIn("worst_passes", s)
        self.assertFalse([k for k in report if "verdict" in k or "pass" in k])  # no single overall result
        self.assertIn("synthetic", report["synthetic_input"]["note"].lower())
        self.assertEqual(report["synthetic_input"]["sha256"], bw.texts_sha256(bw.synthetic_texts(
            1000, FakeTokenizer())))
        for text in set(model.seen):
            self.assertNotIn(text[:40], written)
        self.assertNotIn("support team", written)  # a word-list phrase never appears outside the texts

    def test_tfidf_without_tokenizer(self):
        report = bw.benchmark(self.model_dir, "tfidf", self.out, False, 30, runner=self.runner(FakeModel(False)))
        self.assertEqual(report["synthetic_input"]["length_basis"], "whitespace words")

    def test_refuses_existing_output(self):
        self.out.write_text("keep", encoding="utf-8")
        with self.assertRaises(bw.BenchmarkError):
            bw.benchmark(self.model_dir, "xlmr", self.out, runner=self.runner(FakeModel()))
        self.assertEqual(self.out.read_text(encoding="utf-8"), "keep")

    def test_refuses_missing_model_dir(self):
        with self.assertRaises(bw.BenchmarkError):
            bw.benchmark(self.tmp / "absent", "xlmr", self.out, runner=self.runner(FakeModel()))
        self.assertFalse(self.out.exists())

    def test_refuses_output_in_model_dir_and_data_paths(self):
        with self.assertRaises(bw.BenchmarkError):
            bw.check_paths(self.model_dir, self.model_dir / "w5.json")
        with self.assertRaises(bw.BenchmarkError):
            bw.check_paths(bw.ROOT / "data" / "anything", self.out)

    def test_refuses_runs_that_differ(self):
        runs = iter([run_dict(), run_dict(), run_dict(input_sha256="other")])
        with self.assertRaises(bw.BenchmarkError):
            bw.benchmark(self.model_dir, "xlmr", self.out, runner=lambda *a: next(runs))
        self.assertFalse(self.out.exists())

    def test_main_refuses_missing_model_dir(self):
        with mock.patch.dict(os.environ):  # main() sets CPU-only variables
            code = bw.main(["--model-type", "xlmr", "--model-dir", str(self.tmp / "absent"), "--output", str(self.out)])
        self.assertEqual(code, 1)

    def test_child_run_refuses_missing_model_dir(self):
        with mock.patch.dict(os.environ):  # the real loader refuses before any model file is read
            code = bw.main(["_run", "--model-type", "xlmr", "--model-dir", str(self.tmp / "absent")])
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
