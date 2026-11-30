"""Web API: model status, classification through the existing pipeline, jobs, retention, locking and errors.

Synthetic data only. The stand-in classifier below exists only in this test file and reaches the app only by
patching the loader; the app itself has no fallback model.
"""

import io
import json
import logging
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd
from fastapi.testclient import TestClient

from backend.app.api import app as api
from backend.app.models import loader
from backend.app.models.loader import ModelUnavailable, check_model
from backend.app.schemas.sentiment import OUTPUT_COLUMNS, Prediction
from backend.app.services.annotation import DATA_USE_NOTICE
from synthetic_data import training_frame

MULTI = training_frame(1)  # 16 invented rows, 4 per label, 4 languages
FRAME = MULTI.assign(language="en")  # the app accepts English only
LABEL_OF = dict(zip(FRAME["text"], FRAME["sentiment"]))
INFO = {"model_type": "tfidf", "model_name": "tfidf_logreg", "model_dir": "stand_in", "weights_sha256": "f" * 64,
        "metadata_sha256": "e" * 64, "training_rows": 16, "production": True,
        "provenance": {"sha256": "d" * 64, "created_utc": "2026-11-20T00:00:00+00:00"},
        "provenance_problem": None, "selection_note": loader.SELECTION_NOTE}
DAY = 24 * 60 * 60


class StandIn:
    """Test-only classifier: returns each synthetic row's own label."""

    def __init__(self, gate: threading.Event | None = None, started: threading.Event | None = None):
        self.gate, self.started, self.seen = gate, started, []

    def predict(self, texts):
        if self.started:
            self.started.set()
        if self.gate:
            self.gate.wait(10)
        self.seen.extend(texts)
        return [Prediction(label=LABEL_OF.get(t, "neutral"), confidence=0.75, probabilities={}) for t in texts]


PROBS = {"positive": 0.1, "negative": 0.2, "neutral": 0.3, "mixed": 0.4}
XLMR_INFO = dict(INFO, model_type="xlmr", model_name="xlm_roberta", max_length=128)


class FullStandIn(StandIn):
    """Test-only: every text is 'mixed', with all four probabilities. No tokenizer, like TF-IDF."""

    def predict(self, texts):
        super().predict(texts)
        return [Prediction(label="mixed", confidence=0.4, probabilities=PROBS) for _ in texts]


class TokenStandIn(FullStandIn):
    def truncates(self, text):  # stands in for XlmRoberta.truncates
        return len(text) > 10


class ShortClassifier(StandIn):
    def predict(self, texts):  # breaks the model contract: one prediction too few
        return super().predict(texts)[:-1]


def csv_bytes(frame=FRAME, extra: str = "") -> bytes:
    return (frame.to_csv(index=False) + extra).encode("utf-8")


class Clock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def __call__(self):
        return self.now


class ApiTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.jobs = Path(self._tmp.name) / "app_jobs"
        self.clock = Clock()

    def tearDown(self):
        self._tmp.cleanup()

    def make(self, classifier=None, info=INFO, research=False, error: ModelUnavailable | None = None):
        def fake_load(model_dir, model_type, research_flag=False):
            if error:
                raise error
            return classifier or StandIn(), dict(info, production=info["production"] and not research_flag)

        with mock.patch.object(api, "load_model", fake_load):
            app = api.create_app("tfidf", Path("stand_in"), research, jobs_dir=self.jobs, clock=self.clock)
        self.app = app
        return TestClient(app, base_url="http://127.0.0.1")

    def upload(self, client, content=None, name="comments.csv", text_column=None):
        data = {"text_column": text_column} if text_column is not None else {}
        return client.post("/api/classify", files={"file": (name, io.BytesIO(csv_bytes() if content is None
                                                                            else content), "text/csv")}, data=data)

    def job_dirs(self):
        return sorted(p for p in self.jobs.iterdir() if p.is_dir() and not p.name.startswith("."))

    def assert_error(self, response, status, code):
        self.assertEqual(response.status_code, status, response.text)
        body = response.json()
        self.assertEqual(body["error"], code)
        self.assertIsInstance(body["message"], str)
        for text in FRAME["text"]:  # no comment text in any error
            self.assertNotIn(text, body["message"])
        return body


class StatusTests(ApiTestCase):
    def test_health_says_nothing_about_the_model(self):
        client = TestClient(api.create_app("tfidf", Path(self._tmp.name) / "none", jobs_dir=self.jobs),
                            base_url="http://127.0.0.1")
        self.assertEqual(client.get("/api/health").json(), {"status": "ok"})

    def test_model_status_matches_check_model_when_unavailable(self):
        missing = Path(self._tmp.name) / "no_model"
        client = TestClient(api.create_app("xlmr", missing, jobs_dir=self.jobs), base_url="http://127.0.0.1")
        body = client.get("/api/model").json()
        self.assertEqual(body.pop("data_use_notice"), DATA_USE_NOTICE)
        self.assertEqual(body.pop("evaluation_status"), api.EVALUATION_STATUS)
        self.assertEqual(body, check_model(missing, "xlmr"))
        self.assertEqual((body["status"], body["reason"], body["model"]), ("unavailable", "model_dir_missing", None))

    def test_model_status_matches_check_model_when_ready_and_research(self):
        for research, status in ((False, "ready"), (True, "research_only")):
            fake = lambda d, t, r=False: (StandIn(), dict(INFO, production=not r))  # noqa: E731
            with mock.patch.object(loader, "load_model", fake):
                expected = check_model(Path("stand_in"), "tfidf", research)
            body = self.make(research=research).get("/api/model").json()
            self.assertEqual(body.pop("data_use_notice"), DATA_USE_NOTICE)
            self.assertEqual(body.pop("evaluation_status"), api.EVALUATION_STATUS)  # even for a "ready" model
            self.assertEqual(body["status"], status)
            self.assertEqual(body, expected)

    def test_each_unusable_status_refuses_classification(self):
        for status, reason in (("unavailable", "model_dir_missing"), ("invalid", "checkpoint_invalid"),
                               ("not_production", "provenance_missing")):
            client = self.make(error=ModelUnavailable(status, reason, "explained"))
            self.assertEqual(client.get("/api/model").json()["status"], status)
            body = self.assert_error(self.upload(client), 503, "model_unavailable")
            self.assertEqual((body["status"], body["reason"]), (status, reason))
            self.assertEqual(self.job_dirs(), [])

    def test_real_loader_without_checkpoint_refuses(self):
        client = TestClient(api.create_app("tfidf", Path(self._tmp.name) / "none", jobs_dir=self.jobs),
                            base_url="http://127.0.0.1")
        self.assert_error(self.upload(client), 503, "model_unavailable")

    def test_frontend_is_served_with_security_headers(self):
        response = self.make().get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Centi V1", response.text)
        self.assertIn("default-src 'self'", response.headers["content-security-policy"])
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")
        self.assertEqual(self.make().get("/app.js").status_code, 200)

    def test_favicon_request_is_not_an_error(self):
        self.assertEqual(self.make().get("/favicon.ico").status_code, 204)

    def test_unknown_api_path_uses_error_shape(self):
        self.assert_error(self.make().get("/api/nothing"), 404, "not_found")


class ClassifyTests(ApiTestCase):
    def test_success_summary_and_stored_files(self):
        classifier = StandIn()
        client = self.make(classifier)
        response = self.upload(client)
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertRegex(body["job_id"], r"^[0-9a-f]{32}$")
        summary = body["summary"]
        self.assertEqual((summary["rows"], summary["classified"], summary["invalid"]), (16, 16, 0))
        self.assertEqual(summary["overall_sentiment"], {"positive": 4, "negative": 4, "neutral": 4, "mixed": 4})
        self.assertEqual(summary["breakdown_status"], {"not_applicable": 12, "unavailable": 4})
        self.assertEqual(summary["processing_error"], {})
        self.assertIsNone(body["warning"])
        self.assertEqual(body["data_use_notice"], DATA_USE_NOTICE)
        self.assertTrue(body["production"])
        self.assertEqual(body["model"]["weights_sha256"], "f" * 64)
        self.assertEqual(len(classifier.seen), 16)
        [job] = self.job_dirs()
        self.assertEqual(sorted(p.name for p in job.iterdir()), ["job.json", "output.csv"])  # upload not kept

    def test_research_results_are_marked_not_production(self):
        body = self.upload(self.make(research=True)).json()
        self.assertFalse(body["production"])
        self.assertFalse(body["model"]["production"])

    def test_invalid_rows_and_duplicate_ids_are_kept(self):
        extra = "dup,first copy,en,positive\ndup,second copy,en,positive\nempty1,,en,neutral\nfr1,Bonjour,fr,neutral\n"
        client = self.make()
        body = self.upload(client, csv_bytes(extra=extra)).json()
        summary = body["summary"]
        self.assertEqual((summary["rows"], summary["classified"], summary["invalid"]), (20, 16, 4))
        self.assertEqual(summary["processing_error"],
                         {"duplicate comment_id": 2, "empty text": 1, "unsupported language": 1})
        rows = client.get(f"/api/jobs/{body['job_id']}/rows", params={"errors_only": "true"}).json()
        self.assertEqual(rows["total"], 4)
        self.assertEqual([r["comment_id"] for r in rows["rows"]], ["dup", "dup", "empty1", "fr1"])
        self.assertTrue(all(r["processing_error"] and not r["overall_sentiment"] for r in rows["rows"]))

    def test_nothing_classified_gives_warning(self):
        body = self.upload(self.make(), b"comment_id,text,language\na,hello,fr\nb,,en\n").json()
        self.assertEqual(body["summary"]["classified"], 0)
        self.assertIn("No record was classified", body["warning"])

    def test_custom_text_column_and_generated_ids(self):
        content = "body,language\nGreat screen on model 0,en\n".encode("utf-8")
        client = self.make()
        body = self.upload(client, content, text_column="body").json()
        row = client.get(f"/api/jobs/{body['job_id']}/rows").json()["rows"][0]
        self.assertEqual((row["comment_id"], row["text"], row["language"]), ("row_2", "Great screen on model 0", "en"))

    def test_not_csv(self):
        self.assert_error(self.upload(self.make(), name="comments.xlsx"), 415, "not_csv")
        self.assert_error(self.upload(self.make(), name="csv"), 415, "not_csv")

    def test_too_large_while_copying(self):
        client = self.make()
        with mock.patch.object(api, "MAX_FILE_BYTES", 100):
            self.assert_error(self.upload(client), 413, "too_large")
        self.assertEqual(self.job_dirs(), [])

    def test_too_large_by_content_length(self):
        client = self.make()
        with mock.patch.object(api, "MAX_FILE_BYTES", 100), mock.patch.object(api, "_UPLOAD_OVERHEAD", 0):
            self.assert_error(self.upload(client), 413, "too_large")

    def test_ingestion_errors(self):
        cases = {
            "malformed": b"comment_id,text,language\n1,a,en,x,y\n2,b,en,x,y\n",
            "missing_language": b"comment_id,text\n1,hello\n",
            "repeated": b"comment_id,text,text,language\n1,a,b,en\n",
            "empty_file": b"",
            "header_only": b"comment_id,text,language\n",
            "output_clash": b"comment_id,text,language,confidence\n1,a,en,0.5\n",
            "notice_clash": b"comment_id,text,language,data_use_notice\n1,a,en,x\n",
            "not_utf8": "comment_id,text,language\n1,café,en\n".encode("latin-1"),
        }
        client = self.make()
        for name, content in cases.items():
            with self.subTest(name):
                body = self.assert_error(self.upload(client, content), 400, "ingestion_error")
                self.assertNotIn(str(self.jobs), body["message"])  # no local paths
        self.assertIn("language", self.upload(client, cases["missing_language"]).json()["message"])
        self.assertEqual(self.job_dirs(), [])

    def test_output_failure_keeps_nothing_and_releases_lock(self):
        client = self.make(ShortClassifier())
        self.assert_error(self.upload(client), 500, "output_failed")
        self.assertEqual(self.job_dirs(), [])
        self.assert_error(self.upload(client), 500, "output_failed")  # not 409: the lock was released

    def test_lock_released_after_ingestion_error(self):
        client = self.make()
        self.assert_error(self.upload(client, b""), 400, "ingestion_error")
        self.assertEqual(self.upload(client).status_code, 200)

    def test_busy_while_another_job_runs(self):
        gate, started = threading.Event(), threading.Event()
        client = self.make(StandIn(gate, started))
        results = {}
        worker = threading.Thread(target=lambda: results.setdefault("first", self.upload(client)))
        worker.start()
        try:
            self.assertTrue(started.wait(10))
            self.assert_error(self.upload(client), 409, "busy")
            # the running job is protected from cleanup even after it would have expired
            self.clock.now += DAY + 1
            self.app.state.cleanup()
            self.assertEqual(len(self.job_dirs()), 1)
            self.clock.now -= DAY + 1
        finally:
            gate.set()
            worker.join(10)
        self.assertEqual(results["first"].status_code, 200)
        self.assertEqual(self.upload(client).status_code, 200)  # lock released

    def test_cross_site_post_and_foreign_host_are_refused(self):
        client = self.make()
        response = client.post("/api/classify", headers={"Origin": "http://evil.example"},
                               files={"file": ("a.csv", io.BytesIO(csv_bytes()), "text/csv")})
        self.assert_error(response, 403, "forbidden_origin")
        self.assertEqual(TestClient(self.app, base_url="http://evil.example").get("/api/health").status_code, 400)

    def test_logs_hold_no_comment_text(self):
        client = self.make()
        with self.assertLogs("centi.model", level="INFO") as logs:
            self.upload(client)
            self.upload(client, b"")
        joined = "\n".join(logs.output)
        self.assertIn("app_job_finished", joined)
        self.assertIn("app_job_failed", joined)
        for text in FRAME["text"]:
            self.assertNotIn(text, joined)
        self.assertNotIn("comments.csv", joined)


    def test_english_only_rows_other_languages_flagged_not_dropped(self):
        classifier = StandIn()
        client = self.make(classifier)
        body = self.upload(client, csv_bytes(MULTI)).json()
        english = int((MULTI["language"] == "en").sum())
        self.assertGreater(len(MULTI), english)
        summary = body["summary"]
        self.assertEqual((summary["rows"], summary["classified"], summary["invalid"]),
                         (len(MULTI), english, len(MULTI) - english))
        self.assertEqual(summary["processing_error"], {"unsupported language": len(MULTI) - english})
        self.assertEqual(len(classifier.seen), english)
        out = pd.read_csv(io.BytesIO(client.get(f"/api/jobs/{body['job_id']}/download").content), dtype=str,
                          keep_default_na=False, encoding="utf-8-sig")
        pd.testing.assert_frame_equal(out[list(MULTI.columns)], MULTI)  # original columns and values kept

    def test_row_limit_checked_before_classification(self):
        classifier = StandIn()
        client = self.make(classifier)
        with mock.patch.object(api, "MAX_ROWS", len(FRAME) - 1):
            body = self.assert_error(self.upload(client), 413, "too_many_rows")
        self.assertEqual(body["max_rows"], len(FRAME) - 1)
        self.assertEqual((classifier.seen, self.job_dirs()), ([], []))  # nothing classified, nothing kept
        with mock.patch.object(api, "MAX_ROWS", len(FRAME)):
            self.assertEqual(self.upload(client).status_code, 200)  # at the limit; the lock was released

    def test_default_limits(self):
        self.assertEqual((api.MAX_ROWS, api.MAX_TEXT_CHARS, api.APP_LANGUAGES), (5000, 5000, ("en",)))


class ClassifyTextTests(ApiTestCase):
    def post(self, client, payload=None, **kwargs):
        return client.post("/api/classify-text", json=payload, **kwargs)

    def test_prediction_with_all_probabilities_and_research_metadata(self):
        classifier = TokenStandIn()
        client = self.make(classifier, info=XLMR_INFO, research=True)
        response = self.post(client, {"text": "Great screen, poor battery"})
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual((body["label"], body["confidence"]), ("mixed", 0.4))
        self.assertEqual(list(body["probabilities"]), ["positive", "negative", "neutral", "mixed"])
        self.assertEqual(body["probabilities"], PROBS)
        self.assertEqual((body["truncated"], body["max_tokens"]), (True, 128))
        self.assertEqual((body["status"], body["production"], body["model"]["production"]),
                         ("research_only", False, False))
        self.assertEqual(body["model"]["weights_sha256"], "f" * 64)
        self.assertEqual(body["data_use_notice"], DATA_USE_NOTICE)
        self.assertEqual(body["evaluation_status"], api.EVALUATION_STATUS)
        self.assertIn("not meet its target", api.EVALUATION_STATUS)  # never worded as a passing model
        self.assertEqual(classifier.seen, ["Great screen, poor battery"])  # passed unchanged, exactly once
        self.assertFalse(self.post(client, {"text": "Short"}).json()["truncated"])
        self.assertEqual(self.job_dirs(), [])  # nothing stored

    def test_truncation_unknown_without_tokenizer(self):
        body = self.post(self.make(FullStandIn()), {"text": "Fine."}).json()
        self.assertIsNone(body["truncated"])
        self.assertEqual(body["status"], "ready")

    def test_invalid_inputs(self):
        classifier = FullStandIn()
        client = self.make(classifier)
        for name, payload in {"missing": {}, "number": {"text": 5}, "null": {"text": None},
                              "list": {"text": ["a"]}, "not_object": "Fine."}.items():
            with self.subTest(name):
                self.assert_error(self.post(client, payload), 400, "invalid_request")
        self.assert_error(client.post("/api/classify-text", content=b"{not json",
                                      headers={"Content-Type": "application/json"}), 400, "invalid_request")
        for blank in ("", "   ", "\n\t"):
            self.assert_error(self.post(client, {"text": blank}), 400, "empty_text")
        self.assertEqual(classifier.seen, [])

    def test_character_limit(self):
        client = self.make(FullStandIn())
        self.assertEqual(self.post(client, {"text": "a" * api.MAX_TEXT_CHARS}).status_code, 200)
        body = self.assert_error(self.post(client, {"text": "a" * (api.MAX_TEXT_CHARS + 1)}), 413, "text_too_long")
        self.assertEqual(body["max_chars"], api.MAX_TEXT_CHARS)
        self.assertNotIn("aaaa", body["message"])

    def test_unavailable_model(self):
        client = self.make(error=ModelUnavailable("not_production", "provenance_missing", "explained"))
        body = self.assert_error(self.post(client, {"text": "Fine."}), 503, "model_unavailable")
        self.assertEqual((body["status"], body["reason"]), ("not_production", "provenance_missing"))

    def test_busy_while_a_csv_runs_then_released(self):
        gate, started = threading.Event(), threading.Event()
        client = self.make(FullStandIn(gate, started))
        results = {}
        worker = threading.Thread(target=lambda: results.setdefault("csv", self.upload(client)))
        worker.start()
        try:
            self.assertTrue(started.wait(10))
            self.assert_error(self.post(client, {"text": "Fine."}), 409, "busy")
        finally:
            gate.set()
            worker.join(10)
        self.assertEqual(results["csv"].status_code, 200)
        self.assertEqual(self.post(client, {"text": "Fine."}).status_code, 200)

    def test_broken_model_contract_is_a_safe_500_and_releases_lock(self):
        client = self.make(StandIn())  # returns no probabilities
        body = self.assert_error(self.post(client, {"text": "Secret words"}), 500, "prediction_failed")
        self.assertNotIn("Secret", body["message"])
        self.assert_error(self.post(client, {"text": "Again"}), 500, "prediction_failed")  # not 409

    def test_cross_site_post_refused(self):
        client = self.make(FullStandIn())
        self.assert_error(self.post(client, {"text": "Fine."}, headers={"Origin": "http://evil.example"}),
                          403, "forbidden_origin")

    def test_text_is_never_logged(self):
        client = self.make(TokenStandIn())
        with self.assertLogs("centi.model", level="INFO") as logs:
            self.post(client, {"text": "Private remark 4711"})
            self.post(client, {"text": "Private remark 4711" * 300})  # also the too-long error path
        joined = "\n".join(logs.output)
        self.assertIn("app_text_classified", joined)
        self.assertNotIn("Private remark", joined)


class JobTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.client = self.make()
        extra = "bad1,,en,neutral\n"
        self.job_id = self.upload(self.client, csv_bytes(extra=extra)).json()["job_id"]

    def rows(self, **params):
        return self.client.get(f"/api/jobs/{self.job_id}/rows", params=params)

    def test_job_summary(self):
        body = self.client.get(f"/api/jobs/{self.job_id}").json()
        self.assertEqual(body["summary"]["rows"], 17)
        self.assertEqual(body["text_column"], "text")
        self.assertEqual(body["data_use_notice"], DATA_USE_NOTICE)

    def test_pagination(self):
        first = self.rows(offset=0, limit=5).json()
        self.assertEqual((first["total"], len(first["rows"])), (17, 5))
        self.assertEqual([r["row_number"] for r in first["rows"]], [1, 2, 3, 4, 5])
        last = self.rows(offset=15, limit=5).json()
        self.assertEqual([r["row_number"] for r in last["rows"]], [16, 17])
        self.assertEqual(self.rows(offset=100).json()["rows"], [])
        self.assertEqual(first["data_use_notice"], DATA_USE_NOTICE)  # once per page, not per row
        self.assertEqual(set(first["rows"][0]), {"row_number", "comment_id", "text", "language", *OUTPUT_COLUMNS})
        all_rows = self.rows(limit=200).json()["rows"]
        self.assertEqual([r["comment_id"] for r in all_rows], list(FRAME["comment_id"]) + ["bad1"])
        self.assertEqual([r["text"] for r in all_rows[:16]], list(FRAME["text"]))

    def test_invalid_paging_and_filters(self):
        for params in ({"limit": 0}, {"limit": 201}, {"offset": -1}, {"offset": "x"}, {"sentiment": "happy"},
                       {"errors_only": "maybe"}):
            with self.subTest(params):
                self.assert_error(self.rows(**params), 400, "invalid_request")

    def test_sentiment_filter(self):
        body = self.rows(sentiment="mixed").json()
        self.assertEqual(body["total"], 4)
        self.assertTrue(all(r["overall_sentiment"] == "mixed" and r["breakdown_status"] == "unavailable"
                            for r in body["rows"]))

    def test_errors_only_filter(self):
        body = self.rows(errors_only="true").json()
        self.assertEqual([(r["comment_id"], r["processing_error"]) for r in body["rows"]], [("bad1", "empty text")])

    def test_download_is_the_verified_output_byte_for_byte(self):
        response = self.client.get(f"/api/jobs/{self.job_id}/download")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, (self.jobs / self.job_id / "output.csv").read_bytes())
        self.assertTrue(response.content.startswith(b"\xef\xbb\xbf"))
        self.assertIn("attachment", response.headers["content-disposition"])
        downloaded = pd.read_csv(io.BytesIO(response.content), dtype=str, encoding="utf-8-sig")
        self.assertEqual(set(downloaded["data_use_notice"]), {DATA_USE_NOTICE})

    def test_unknown_and_traversal_job_ids(self):
        (self.jobs / "evil").mkdir()
        (self.jobs / "evil" / "output.csv").write_text("secret", encoding="utf-8")
        for job_id in ("0" * 32, "evil", self.job_id.upper(), "..", "%2e%2e", "..%2F..%2Fapp_jobs",
                       "..%5C" + self.job_id, "%2e%2e%2f" + self.job_id):
            for suffix in ("", "/rows", "/download"):
                with self.subTest(job_id=job_id, suffix=suffix):
                    response = self.client.get(f"/api/jobs/{job_id}{suffix}")
                    self.assertEqual(response.status_code, 404)
                    self.assertNotIn("secret", response.text)

    def test_expiry_after_24_hours(self):
        self.clock.now += DAY - 1
        self.assertEqual(self.rows().status_code, 200)
        self.clock.now += 1
        for suffix in ("", "/rows", "/download"):
            self.assert_error(self.client.get(f"/api/jobs/{self.job_id}{suffix}"), 404, "job_not_found")
        self.assertEqual(self.app.state.cleanup(), 1)
        self.assertEqual(self.job_dirs(), [])

    def test_cleanup_runs_on_classify_and_keeps_young_jobs(self):
        self.clock.now += DAY - 10
        young = self.upload(self.client).json()["job_id"]
        self.assertEqual(len(self.job_dirs()), 2)
        self.clock.now += 10
        self.upload(self.client)  # the first job expires now and is removed during this request
        names = [p.name for p in self.job_dirs()]
        self.assertNotIn(self.job_id, names)
        self.assertIn(young, names)


class StartupCleanupTests(ApiTestCase):
    def test_startup_removes_only_expired_job_folders(self):
        self.jobs.mkdir(parents=True)
        for name, age in (("a" * 32, DAY + 5), ("b" * 32, DAY - 5)):
            (self.jobs / name).mkdir()
            (self.jobs / name / "job.json").write_text(
                json.dumps({"created": self.clock.now - age, "state": "done"}), encoding="utf-8")
        (self.jobs / "not_a_job").mkdir()  # never touched: not a job ID
        self.make()
        self.assertEqual(sorted(p.name for p in self.jobs.iterdir()), ["b" * 32, "not_a_job"])

    def test_cleanup_failure_does_not_crash(self):
        self.jobs.mkdir(parents=True)
        (self.jobs / ("c" * 32)).mkdir()
        (self.jobs / ("c" * 32) / "job.json").write_text(json.dumps({"created": 0}), encoding="utf-8")
        with mock.patch.object(api.shutil, "rmtree", side_effect=PermissionError("locked")):
            client = self.make()
        self.assertEqual(client.get("/api/health").status_code, 200)
        self.assertTrue((self.jobs / ("c" * 32)).exists())  # retried on the next cleanup


if __name__ == "__main__":
    unittest.main()
