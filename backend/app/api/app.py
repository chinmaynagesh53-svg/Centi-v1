"""Centi V1 local web application: a thin HTTP layer over the existing CSV pipeline and model loader.

The model is loaded once, when the app is created. Nothing here classifies, validates rows or writes CSV itself:
`process_csv` does all of that (the app only narrows accepted languages to English and caps the record count first).
Single comments go through the same loaded classifier and are never stored. This module only stores uploads in
per-job folders, enforces one classification at a time and the 24-hour retention, and turns the pipeline's errors
into stable HTTP error codes.
Logs carry counts, codes and hashes only, never comment text or file names.
"""

from __future__ import annotations

import json
import re
import secrets
import shutil
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd
from fastapi import FastAPI, File, Form, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StrictStr
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.app.models.loader import ModelUnavailable, load_model, log_event
from backend.app.schemas.sentiment import OUTPUT_COLUMNS
from backend.app.services.annotation import DATA_USE_NOTICE
from backend.app.services.csv_pipeline import process_csv
from backend.app.services.ingestion import ACCEPTED_LANGUAGES, MAX_FILE_BYTES, IngestionError, ingest_csv

ROOT = Path(__file__).resolve().parents[3]
JOBS_DIR = ROOT / "artifacts" / "app_jobs"
STATIC_DIR = Path(__file__).resolve().parents[1] / "static"
RETENTION_SECONDS = 24 * 60 * 60
LABELS = ("positive", "negative", "neutral", "mixed")
MAX_PAGE = 200
_JOB_ID = re.compile(r"[0-9a-f]{32}")  # the only accepted shape: no path separators, dots or names can get through
_JOB_FILE, _OUTPUT, _INPUT = "job.json", "output.csv", "input.csv"
_UPLOAD_OVERHEAD = 1024 * 1024  # multipart boundaries and the text_column field
APP_LANGUAGES = ("en",)  # V1 app inputs are English only; other rows get the row-level "unsupported language"
MAX_ROWS = 5000  # CSV records per upload; classification is synchronous (~0.22 s a record on the W5 laptop)
MAX_TEXT_CHARS = 5000  # single-text input, in characters (Unicode code points)
# True whichever model is served: none has passed independent evaluation or been selected.
EVALUATION_STATUS = ("Provisional candidate only: no model is independently validated or selected. The XLM-R "
                     "epoch 8 candidate's independent P5 evaluation (2026-11-29) did not meet its target.")


class TextRequest(BaseModel):
    text: StrictStr  # a number, list or null is refused, never converted


class ApiError(Exception):
    def __init__(self, http_status: int, code: str, message: str, **extra):
        super().__init__(message)
        self.http_status, self.code, self.extra = http_status, code, extra


def _error(http_status: int, code: str, message: str, **extra) -> JSONResponse:
    return JSONResponse({"error": code, "message": message, **extra}, status_code=http_status)


def create_app(model_type: str, model_dir: Path, research: bool = False, jobs_dir: Path = JOBS_DIR,
               clock=time.time, allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost")) -> FastAPI:
    """Load the model once and build the app. It starts even when no model can be used, and then refuses to
    classify. `research=True` must be the owner's explicit choice (serve_app.py --research)."""
    # Same status record as check_model(), built from a single load (check_model would load the weights again).
    try:
        classifier, info = load_model(model_dir, model_type, research)
        model_status = {"status": "ready" if info["production"] else "research_only",
                        "reason": info["provenance_problem"], "message": "", "production": info["production"],
                        "model": info}
    except ModelUnavailable as exc:
        classifier = None
        model_status = {"status": exc.status, "reason": exc.reason, "message": str(exc), "production": False,
                        "model": None}

    jobs_dir = Path(jobs_dir)
    jobs_dir.mkdir(parents=True, exist_ok=True)
    classify_lock = threading.Lock()  # one classification at a time
    state_lock = threading.Lock()  # guards `active` against cleanup
    active: set[str] = set()  # jobs being written, read or downloaded: cleanup never deletes these

    def created_at(job_dir: Path) -> float:
        try:
            return float(json.loads((job_dir / _JOB_FILE).read_text(encoding="utf-8"))["created"])
        except (OSError, ValueError, KeyError, TypeError):
            return job_dir.stat().st_mtime  # unreadable record: fall back to the folder's own time

    def expired(job_dir: Path) -> bool:
        return clock() >= created_at(job_dir) + RETENTION_SECONDS

    def cleanup() -> int:
        """Delete jobs 24 h after creation. Failures are logged and retried on the next run; the API keeps going."""
        removed = failed = 0
        with state_lock:
            for job_dir in jobs_dir.iterdir():
                if not (job_dir.is_dir() and _JOB_ID.fullmatch(job_dir.name)) or job_dir.name in active:
                    continue
                try:
                    if expired(job_dir):
                        shutil.rmtree(job_dir)
                        removed += 1
                except OSError:
                    failed += 1
        if removed or failed:
            log_event("app_jobs_cleaned", removed=removed, failed=failed)
        return removed

    def open_job(job_id: str) -> tuple[Path, dict]:
        """A finished, unexpired job, or 404. Never builds a path from anything but a validated random ID."""
        if not _JOB_ID.fullmatch(job_id):
            raise ApiError(404, "job_not_found", "No such job. Results are kept for 24 hours.")
        job_dir = jobs_dir / job_id
        try:
            record = json.loads((job_dir / _JOB_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise ApiError(404, "job_not_found", "No such job. Results are kept for 24 hours.") from None
        if record.get("state") != "done" or expired(job_dir) or not (job_dir / _OUTPUT).is_file():
            raise ApiError(404, "job_not_found", "No such job. Results are kept for 24 hours.")
        return job_dir, record

    class _Using:
        """Marks a job active while it is read, so cleanup cannot delete it underneath."""

        def __init__(self, job_id: str):
            self.job_id = job_id

        def __enter__(self):
            with state_lock:
                active.add(self.job_id)
            try:
                return open_job(self.job_id)
            except BaseException:  # __exit__ does not run when __enter__ fails
                self.__exit__()
                raise

        def __exit__(self, *exc):
            with state_lock:
                active.discard(self.job_id)

    app = FastAPI(title="Centi V1", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(allowed_hosts))  # blocks DNS-rebinding pages
    app.state.cleanup = cleanup  # exposed for tests

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.method == "POST":
            origin = request.headers.get("origin")
            if origin and urlsplit(origin).netloc != request.headers.get("host"):  # another site's form post
                return _error(403, "forbidden_origin", "Requests must come from the Centi page itself.")
            length = request.headers.get("content-length")
            if length and length.isdigit() and int(length) > MAX_FILE_BYTES + _UPLOAD_OVERHEAD:
                return _error(413, "too_large", f"The file is larger than {MAX_FILE_BYTES // 2**20} MB.")
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "default-src 'self'; object-src 'none'; frame-ancestors 'none'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(ApiError)
    async def api_error(request, exc: ApiError):
        return _error(exc.http_status, exc.code, str(exc), **exc.extra)

    @app.exception_handler(RequestValidationError)
    async def bad_request(request, exc: RequestValidationError):
        fields = sorted({".".join(str(p) for p in e["loc"][1:]) for e in exc.errors()})  # names only, never values
        return _error(400, "invalid_request", f"Invalid or missing parameter(s): {', '.join(fields)}")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request, exc: StarletteHTTPException):
        code = "not_found" if exc.status_code == 404 else "http_error"
        return _error(exc.status_code, code, "Not found." if exc.status_code == 404 else "Request failed.")

    @app.exception_handler(Exception)
    async def unexpected(request, exc: Exception):  # no stack trace or message reaches the browser or the log
        log_event("app_error", error_type=type(exc).__name__)
        return _error(500, "internal_error", "Unexpected server error. Nothing was saved.")

    @app.get("/api/health")
    def health():
        return {"status": "ok"}  # the HTTP app is up; says nothing about the model (see /api/model)

    @app.get("/favicon.ico")
    def favicon():
        return Response(status_code=204)  # browsers ask for it unprompted; no icon, and no 404 in the console

    @app.get("/api/model")
    def model():
        return {**model_status, "evaluation_status": EVALUATION_STATUS, "data_use_notice": DATA_USE_NOTICE}  # the model is trained on project data

    def require_model():
        if classifier is None:
            raise ApiError(503, "model_unavailable", model_status["message"] or "No model is available.",
                           status=model_status["status"], reason=model_status["reason"])

    @app.post("/api/classify-text")
    def classify_text(body: TextRequest):
        """One comment, never stored or logged. Shares the CSV lock: one classification at a time."""
        require_model()
        text = body.text
        if not text.strip():
            raise ApiError(400, "empty_text", "Enter a comment to analyse.")
        if len(text) > MAX_TEXT_CHARS:
            raise ApiError(413, "text_too_long", f"The comment is longer than {MAX_TEXT_CHARS:,} characters.",
                           max_chars=MAX_TEXT_CHARS)
        if not classify_lock.acquire(blocking=False):
            raise ApiError(409, "busy", "Another classification is running. Try again when it has finished.")
        start = time.monotonic()
        try:
            [prediction] = classifier.predict([text])
            probabilities = {label: prediction.probabilities[label] for label in LABELS}  # all four, fixed order
            truncates = getattr(classifier, "truncates", None)  # XLM-R only; under the lock (tokenizer state)
            truncated = truncates(text) if truncates else None
        except Exception as exc:  # noqa: BLE001 - broken model contract; the message never holds the text
            error = type(exc).__name__
            log_event("app_text_failed", error_type=error)
            raise ApiError(500, "prediction_failed",
                           f"The model could not classify this comment ({error}). Nothing was saved.") from None
        finally:
            classify_lock.release()
        log_event("app_text_classified", model_type=info["model_type"], weights_sha256=info["weights_sha256"],
                  production=info["production"], duration_seconds=round(time.monotonic() - start, 3))
        return {"label": prediction.label, "confidence": prediction.confidence, "probabilities": probabilities,
                "truncated": truncated, "max_tokens": info.get("max_length"), "status": model_status["status"],
                "production": info["production"], "model": info, "evaluation_status": EVALUATION_STATUS,
                "data_use_notice": DATA_USE_NOTICE}

    @app.post("/api/classify")
    def classify(file: UploadFile = File(...), text_column: str = Form("text")):
        require_model()
        if not (file.filename or "").lower().endswith(".csv"):
            raise ApiError(415, "not_csv", "Only .csv files are accepted.")
        text_column = text_column.strip() or "text"
        if not classify_lock.acquire(blocking=False):
            raise ApiError(409, "busy", "Another file is being classified. Try again when it has finished.")
        job_id, start = secrets.token_hex(16), time.monotonic()
        job_dir = jobs_dir / job_id
        try:
            cleanup()
            with state_lock:
                active.add(job_id)
            job_dir.mkdir()
            created = clock()
            record = {"created": created, "state": "processing"}
            (job_dir / _JOB_FILE).write_text(json.dumps(record), encoding="utf-8")
            try:
                summary = _run(job_dir, file, text_column)
            except ApiError as exc:
                log_event("app_job_failed", error=exc.code, duration_seconds=round(time.monotonic() - start, 3))
                shutil.rmtree(job_dir, ignore_errors=True)  # no partial or unverified output is kept
                raise
            record.update(state="done", text_column=text_column, summary=summary,
                          model={k: info.get(k) for k in ("model_type", "model_name", "weights_sha256")},
                          production=info["production"])
            (job_dir / _JOB_FILE).write_text(json.dumps(record), encoding="utf-8")
            log_event("app_job_finished", model_type=info["model_type"], weights_sha256=info["weights_sha256"],
                      production=info["production"], duration_seconds=round(time.monotonic() - start, 3),
                      **{k: summary[k] for k in ("rows", "classified", "invalid")})
            response = {"job_id": job_id, "summary": summary, "model": info, "production": info["production"],
                        "expires_utc": _utc(created + RETENTION_SECONDS), "warning": None,
                        "data_use_notice": DATA_USE_NOTICE}
            if summary["classified"] == 0:
                response["warning"] = "No record was classified. See processing_error in the results."
            return response
        finally:
            with state_lock:
                active.discard(job_id)
            classify_lock.release()

    def _run(job_dir: Path, upload: UploadFile, text_column: str) -> dict:
        input_path = job_dir / _INPUT
        try:
            size = 0
            with input_path.open("xb") as out:  # copied in chunks: the size limit holds without a Content-Length
                while chunk := upload.file.read(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_FILE_BYTES:
                        raise ApiError(413, "too_large", f"The file is larger than {MAX_FILE_BYTES // 2**20} MB.")
                    out.write(chunk)
            token = ACCEPTED_LANGUAGES.set(APP_LANGUAGES)
            try:
                records = len(ingest_csv(input_path, text_column=text_column))  # parsed twice; cheap next to inference
                if records > MAX_ROWS:
                    raise ApiError(413, "too_many_rows", f"The file has {records:,} records; the limit is "
                                   f"{MAX_ROWS:,}. Split it into smaller files.", max_rows=MAX_ROWS)
                return process_csv(input_path, job_dir / _OUTPUT, classifier, text_column=text_column)
            finally:
                ACCEPTED_LANGUAGES.reset(token)
        except IngestionError as exc:  # whole-file problems; messages hold paths and positions, never cell text
            raise ApiError(400, "ingestion_error", str(exc).replace(str(input_path), "the uploaded file")) from None
        except ApiError:
            raise
        except Exception as exc:  # noqa: BLE001 - model contract broken, reconciliation failed, disk error
            raise ApiError(500, "output_failed",
                           f"Classification could not produce a verified output ({type(exc).__name__}). "
                           "Nothing was saved.") from None
        finally:
            input_path.unlink(missing_ok=True)  # only the verified output is kept

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str):
        with _Using(job_id) as (_, record):
            return {"job_id": job_id, "summary": record["summary"], "text_column": record["text_column"],
                    "model": record["model"], "production": record["production"],
                    "expires_utc": _utc(record["created"] + RETENTION_SECONDS), "data_use_notice": DATA_USE_NOTICE}

    @app.get("/api/jobs/{job_id}/rows")
    def rows(job_id: str, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=MAX_PAGE),
             sentiment: str | None = None, errors_only: bool = False):
        if sentiment is not None and sentiment not in LABELS:
            raise ApiError(400, "invalid_request", f"sentiment must be one of {', '.join(LABELS)}.")
        with _Using(job_id) as (job_dir, record):
            # shortcut: re-reads the output per page; keep a parsed copy in memory if paging large files is slow
            df = pd.read_csv(job_dir / _OUTPUT, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        if sentiment:
            df = df[df["overall_sentiment"] == sentiment]
        if errors_only:
            df = df[df["processing_error"] != ""]
        text_column = record["text_column"]
        page = df.iloc[offset:offset + limit]
        return {"job_id": job_id, "total": len(df), "offset": offset, "limit": limit, "text_column": text_column,
                "rows": [{"row_number": int(i) + 1, "comment_id": r["comment_id"],  # position in the output file
                          "text": r[text_column], "language": r["language"], **{c: r[c] for c in OUTPUT_COLUMNS}}
                         for i, r in page.iterrows()],
                "data_use_notice": DATA_USE_NOTICE}

    @app.get("/api/jobs/{job_id}/download")
    def download(job_id: str):
        with _Using(job_id) as (job_dir, _):
            # shortcut: whole file in memory (at most ~50 MB) so cleanup can never race a stream; stream if larger
            content = (job_dir / _OUTPUT).read_bytes()  # the verified pipeline output, byte for byte
        return Response(content, media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="centi_classified_{job_id[:8]}.csv"'})

    cleanup()  # expired jobs from earlier runs
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app


def _utc(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec="seconds")
