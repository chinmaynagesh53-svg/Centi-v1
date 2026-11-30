"""Browser interface checks without a JavaScript toolchain.

1. Static contract checks of backend/app/static against the API: ids, endpoints, error codes, statuses, limits, and
   rules for safe rendering (no HTML injection, no console logging, no external calls, CSP-compatible markup).
2. A live check, when Microsoft Edge is installed: headless Edge runs the real app.js against the real app with no
   model, and the rendered page must say no model is available and keep classification switched off.
"""

import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

from backend.app.api import app as api
from backend.app.models import loader
from backend.app.services.annotation import DATA_USE_NOTICE
from backend.app.services.ingestion import MAX_FILE_BYTES

STATIC = api.STATIC_DIR
HTML = (STATIC / "index.html").read_text(encoding="utf-8")
JS = (STATIC / "app.js").read_text(encoding="utf-8")
APP_SRC = Path(api.__file__).read_text(encoding="utf-8")


def js_object_keys(name: str) -> set[str]:
    body = re.search(rf"const {name} = \{{(.*?)\n\}};", JS, re.S).group(1)
    return set(re.findall(r"^\s*(\w+):", body, re.M))


class StaticContractTests(unittest.TestCase):
    def test_every_referenced_element_exists(self):
        ids = set(re.findall(r'\$\("([\w-]+)"\)', JS))
        ids |= {f"{prefix}-{label}" for prefix in ("sum", "prob") for label in api.LABELS}
        html_ids = set(re.findall(r'id="([\w-]+)"', HTML))
        self.assertTrue(ids)
        self.assertEqual(ids - html_ids, set())

    def test_safe_rendering_only(self):
        for unsafe in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function",
                       "console."):
            self.assertFalse(unsafe in JS, f"app.js uses {unsafe}")
        self.assertIn("textContent", JS)

    def test_markup_works_under_the_content_security_policy(self):
        self.assertNotRegex(HTML, r"<script(?![^>]*\bsrc=)")  # no inline script
        self.assertNotRegex(HTML, r"\son\w+=")  # no inline event handlers
        self.assertNotRegex(HTML, r"\sstyle=")  # no inline styles
        self.assertNotIn("<style", HTML)

    def test_no_external_calls(self):
        for text in (HTML, JS, (STATIC / "styles.css").read_text(encoding="utf-8")):
            self.assertNotRegex(text, r"https?://")
            self.assertNotRegex(text, r"(src|href)=\"//")

    def test_only_existing_endpoints_are_called(self):
        routes = set(re.findall(r'@app\.(?:get|post)\("([^"]+)"\)', APP_SRC))
        calls = {'"/api/model"': "/api/model", '"/api/classify"': "/api/classify",
                 '"/api/classify-text"': "/api/classify-text",
                 '"/rows?"': "/api/jobs/{job_id}/rows", '"/download"': "/api/jobs/{job_id}/download"}
        for snippet, route in calls.items():
            self.assertIn(snippet, JS)
            self.assertIn(route, routes)
        # nothing else under /api is called
        self.assertEqual(set(re.findall(r'"(/api/[\w/-]*)', JS))
                         - {"/api/model", "/api/classify", "/api/classify-text", "/api/jobs/"}, set())

    def test_every_api_error_code_has_a_message(self):
        codes = set(re.findall(r'(?:ApiError\(\d+|_error\(\d+), "(\w+)"', APP_SRC)) | {"not_found", "internal_error"}
        codes.discard("http_error")
        self.assertEqual(codes - js_object_keys("ERROR_TEXT"), set())
        self.assertIn("network", js_object_keys("ERROR_TEXT"))

    def test_every_model_status_is_explained(self):
        self.assertEqual(js_object_keys("STATUS_TEXT"),
                         {"ready", "research_only", "unavailable", "invalid", "not_production"})
        # only ready / research_only can switch classification on
        self.assertIn('state.canClassify = status.status === "ready" || status.status === "research_only"', JS)

    def test_every_loader_reason_code_is_explained(self):
        loader_src = Path(loader.__file__).read_text(encoding="utf-8")
        codes = set(re.findall(r'ModelUnavailable\("\w+", "(\w+)"', loader_src))
        codes |= set(re.findall(r'\("(provenance_\w+)"', loader_src))
        self.assertEqual(codes - js_object_keys("REASON_TEXT"), set())  # others fall back to the server message

    def test_limits_match_the_backend(self):
        self.assertIn(f"const MAX_BYTES = {MAX_FILE_BYTES // 2**20} * 1024 * 1024;", JS)
        self.assertIn(f"const MAX_TEXT_CHARS = {api.MAX_TEXT_CHARS};", JS)
        self.assertIn(f"up to {api.MAX_TEXT_CHARS:,} characters", HTML)  # visible limits
        self.assertIn(f"0 / {api.MAX_TEXT_CHARS:,} characters", HTML)
        self.assertIn(f"{api.MAX_ROWS:,} records", HTML)
        self.assertEqual(api.APP_LANGUAGES, ("en",))
        self.assertIn("Only English rows (<code>en</code>) are classified", HTML)
        page = int(re.search(r"const PAGE_SIZE = (\d+);", JS).group(1))
        self.assertLessEqual(page, api.MAX_PAGE)
        labels = re.search(r"const LABELS = \[(.*)\];", JS).group(1)
        self.assertEqual(re.findall(r'"(\w+)"', labels), list(api.LABELS))

    def test_honest_wording_and_states(self):
        for text in ("Classifying… One file at a time.", "Breakdown not available yet.",
                     "No records match this filter.", "NOT approved for production"):
            self.assertIn(text, JS + HTML)
        self.assertRegex(HTML, r'<button id="classify-button" type="submit" disabled>')  # off until model + file ok
        self.assertIn("state.busy = true", JS)  # repeated clicks are ignored while a request runs
        self.assertIn('accept=".csv,text/csv"', HTML)

    def test_data_use_notice_is_shown_from_the_server(self):
        # persistent footer (from /api/model) and next to the results (from /api/classify); never a copied string
        self.assertRegex(HTML, re.compile(r'<footer>.*<p id="data-use-notice" class="notice"></p>.*</footer>', re.S))
        self.assertIn('<p id="results-notice" class="notice"></p>', HTML)
        self.assertIn('$("data-use-notice").textContent = status.data_use_notice', JS)
        self.assertIn('$("results-notice").textContent = result.data_use_notice', JS)
        self.assertNotIn(DATA_USE_NOTICE[:40], HTML + JS)

    def test_single_text_request_matches_the_backend_contract(self):
        self.assertEqual(set(api.TextRequest.model_fields), {"text"})
        self.assertIn('api("/api/classify-text", { method: "POST",', JS)
        self.assertIn('headers: { "Content-Type": "application/json" }', JS)
        self.assertIn('body: JSON.stringify({ text: $("text-input").value })', JS)  # sent as typed, not trimmed
        self.assertIn('$("text-form").addEventListener("submit", classifyText)', JS)

    def test_single_text_result_shows_label_confidence_and_all_four_probabilities(self):
        for label in api.LABELS:
            self.assertIn(f'<dd id="prob-{label}"></dd>', HTML)
        self.assertIn('for (const l of LABELS) $("prob-" + l).textContent = percent(probabilities[l]);', JS)
        self.assertIn('$("text-confidence").textContent = percent(result.confidence)', JS)
        self.assertIn("const label = LABELS.includes(result.label) ? result.label", JS)  # unknown labels not shown
        self.assertIn('typeof p === "number"', JS)  # a missing probability shows "—", never NaN

    def test_character_limit_and_invalid_input(self):
        self.assertIn("[...$(\"text-input\").value].length", JS)  # code points, as the server's len()
        self.assertNotRegex(HTML, r'<textarea[^>]*maxlength')  # maxlength counts UTF-16 units, not code points
        self.assertIn("if (!$(\"text-input\").value.trim()) return ERROR_TEXT.empty_text;", JS)
        self.assertIn("if (textLength() > MAX_TEXT_CHARS) return ERROR_TEXT.text_too_long;", JS)
        self.assertIn('$("text-button").disabled = state.busy || !state.canClassify || checkText() !== "";', JS)
        self.assertRegex(HTML, r'<button id="text-button" type="submit" disabled>')  # off until model + text ok
        for code in ("empty_text", "text_too_long", "invalid_request", "prediction_failed"):
            self.assertIn(code, js_object_keys("ERROR_TEXT"))

    def test_busy_and_unavailable_responses(self):
        keys = js_object_keys("ERROR_TEXT")
        self.assertTrue({"busy", "model_unavailable", "network"} <= keys)
        self.assertIn("one at a time", re.search(r"busy: (.*)", JS).group(1))  # not worded for files only
        # the text request goes through api(), which maps server codes to ERROR_TEXT; one busy flag for both forms
        text_flow = JS[JS.index("async function classifyText"):JS.index("const percent")]
        self.assertIn("state.busy = true", text_flow)
        self.assertIn('setMessage("text-message", err.message, "error")', text_flow)
        self.assertIn("state.busy = false", text_flow)

    def test_research_only_notice_and_data_use_notice_for_single_text(self):
        banner = re.search(r'<p id="text-research" class="banner warn">([^<]*)</p>', HTML)
        self.assertIsNotNone(banner)  # visible by default inside the result
        self.assertIn("NOT approved for production", banner.group(1))
        self.assertIn('$("text-research").hidden = result.production === true;', JS)  # hidden only on explicit true
        self.assertIn('<p id="text-notice" class="notice"></p>', HTML)
        self.assertIn('$("text-notice").textContent = result.data_use_notice', JS)
        for claim in ("independently validated", "independently evaluated", "production-ready", "approved model"):
            self.assertNotIn(claim, (HTML + JS).lower())

    def test_evaluation_status_is_shown_from_the_server(self):
        # persistent in the model section and with every single-text result; never a copied string
        self.assertIn('<p id="model-evaluation" class="banner warn" hidden></p>', HTML)
        self.assertIn('<p id="text-evaluation" class="banner warn" hidden></p>', HTML)
        self.assertIn('showEvaluation("model-evaluation", status.evaluation_status);', JS)
        self.assertIn('showEvaluation("text-evaluation", result.evaluation_status);', JS)
        self.assertNotIn(api.EVALUATION_STATUS[:40], HTML + JS)

    def test_truncation_warning_only_when_true(self):
        self.assertRegex(HTML, r'<p id="text-truncated" class="banner warn" hidden></p>')
        self.assertIn('$("text-truncated").hidden = result.truncated !== true;', JS)  # false and null: hidden
        self.assertIn('$("text-truncated").textContent = result.truncated === true', JS)  # and no stale text

    def test_csv_workflow_is_kept(self):
        for snippet in ('$("upload-form").addEventListener("submit", classify)', '"/rows?"', '"/download"',
                        '$("sentiment-filter").addEventListener("change", changeFilter)',
                        '$("errors-only").addEventListener("change", changeFilter)', "function showDetail(row)",
                        '$("next-page")', '$("prev-page")', '$("download-button").addEventListener("click", download)'):
            self.assertIn(snippet, JS)
        self.assertIn("too_many_rows", js_object_keys("ERROR_TEXT"))
        self.assertIn('if (code === "too_many_rows" && serverMessage) return serverMessage;', JS)


def find_edge() -> str | None:
    for path in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                 r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"):
        if Path(path).is_file():
            return path
    return shutil.which("msedge")


@unittest.skipUnless(find_edge(), "Microsoft Edge not installed: live browser check skipped")
class LiveBrowserTests(unittest.TestCase):
    def test_page_reports_no_model_and_keeps_classification_off(self):
        import uvicorn

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        app = api.create_app("xlmr", Path(tmp.name) / "no_model", jobs_dir=Path(tmp.name) / "jobs")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 10)
        self.addCleanup(setattr, server, "should_exit", True)
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        dom = subprocess.run(
            [find_edge(), "--headless", "--disable-gpu", "--no-first-run", "--disable-extensions",
             f"--user-data-dir={Path(tmp.name) / 'edge'}", "--virtual-time-budget=5000", "--dump-dom",
             f"http://127.0.0.1:{port}/"], capture_output=True, text=True, encoding="utf-8", timeout=60).stdout
        self.assertIn("No model available: classification is switched off", dom)
        self.assertIn("The model folder does not exist", dom)
        self.assertIn("status-unavailable", dom)
        self.assertRegex(dom, r'<button id="classify-button" type="submit" disabled')
        self.assertRegex(dom, r'<button id="text-button" type="submit" disabled')
        self.assertIn("No model loaded.", dom)
        self.assertIn(DATA_USE_NOTICE, dom)  # shown even when no model is loaded


if __name__ == "__main__":
    unittest.main()
