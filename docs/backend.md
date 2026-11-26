# Centi V1 — Backend (Milestone 2)

> **Consumed-record guard (activated: registry v1 pinned, 2026-11-25).** Dataset preparation, export, readiness, manifests, freezing, verification and evaluation check every input against the pinned [consumed-record registry](decisions/consumed_registry.md). A match refuses the whole input, with no override. Training stays blocked, and no independent fresh evaluation set exists. Ordinary CSV classification is unaffected.

Workflow: **CSV input → validation → overall classification → mixed breakdown (only for `mixed`) → classified CSV export.** Everything runs locally. No external APIs.

## Layout

| Path | Responsibility |
|---|---|
| `backend/app/schemas/sentiment.py` | Label sets, `Prediction`, `BreakdownPortion`, `BreakdownResult`, export column list |
| `backend/app/models/base.py` | `SentimentClassifier` interface (`predict(texts) -> list[Prediction]`) |
| `backend/app/models/loader.py` | Loads the one model a run uses: explicit type, readiness states, production-provenance check, identity for the summary, structured log events |
| `backend/app/models/xlm_roberta.py` | Model B: XLM-RoBERTa: train, predict, save, load (hash, version, `max_length` and complete-weights checks) |
| `backend/app/models/tfidf_baseline.py` | Model A: TF-IDF (character n-grams) + Logistic Regression: train, predict, save, load. Also `TfidfLinearSvm` (same features, Linear SVM, labels only; a `train-validate` candidate, not servable) |
| `backend/app/services/ingestion.py` | Load input CSV, check each row, assign IDs when absent |
| `backend/app/services/mixed_breakdown.py` | Breakdown interface and strict validation of extracted portions |
| `backend/app/services/csv_pipeline.py` | Runs the workflow end to end, and exports |
| `backend/app/services/evaluation.py` | Train/validation/test split, leakage check, metrics, data-size check |
| `scripts/train_baseline.py` | **Blocked**: refuses to run until consumed evaluation records can be reliably excluded |
| `scripts/evaluate_baseline.py` | **Retired**: refuses to run. Kept for the report helpers other scripts import; use `eval_pipeline.py` |
| `scripts/classify_csv.py` | Command line: classify a CSV with a saved model, or check model readiness (`--check-model`) |
| `backend/app/services/annotation.py` | Annotation working file: review states, quality checks, progress counts, canonical export |
| `scripts/annotation_progress.py` | Command line: annotation progress report (counts only, no text) |
| `scripts/export_annotations.py` | Command line: export approved annotations that pass every check to `comment_id,text,language,sentiment` (see [Annotation eligibility and schema 2](#annotation-eligibility-and-schema-2)) |
| `docs/templates/annotation_template_v2.csv` | Header-only annotation template, schema 2 (see [annotation_workflow.md](annotation_workflow.md)) |
| `backend/app/api/app.py` | Local web application: HTTP endpoints over the services above, job folders, 24-hour retention, one-job lock (see [Web application](#web-application-local-api)) |
| `backend/app/static/` | Browser interface: `index.html`, `app.js`, `styles.css` (plain files, no build step) |
| `scripts/serve_app.py` | Command line: start the web application on `127.0.0.1` |

The services work without an HTTP server; the web application is a thin layer over them. Its dependencies are in `requirements-app.txt`, separate from `requirements-ml.txt`. The owner's guide is [app_user_guide.md](app_user_guide.md).

## Commands (run from `D:\Centi-v1`)

```text
# 1. Validate a labelled dataset
.venv\Scripts\python.exe scripts\validate_dataset.py path\to\labelled.csv

# 2. Training is temporarily blocked: consumed evaluation records cannot yet be reliably excluded, so there is no
#    training command to run. train_baseline.py and eval_pipeline.py train / train-validate refuse.

# 2b. Evaluation uses eval_pipeline.py only (evaluate_baseline.py is retired). It needs a fresh frozen set; none exists yet.
#     Check the inputs first. The evaluate step (for an existing model; training is blocked) is in annotation_workflow.md, "How a set becomes eligible, and the order of steps".
.venv\Scripts\python.exe scripts\eval_pipeline.py check --dataset data\manifests\DATASET.json --eval-set data\evaluation\EVAL\manifest.json

# 3. Check a model, then classify a CSV (see "Model loading and readiness")
.venv\Scripts\python.exe scripts\classify_csv.py --check-model --model-type xlmr --model-dir backend\trained_models\xlmr_v1
.venv\Scripts\python.exe scripts\classify_csv.py input.csv output.csv --model-type xlmr --model-dir backend\trained_models\xlmr_v1
# An existing model from train_baseline.py has no training provenance, so it runs only as research:
.venv\Scripts\python.exe scripts\classify_csv.py input.csv output.csv --model-type tfidf --model-dir backend\trained_models\tfidf_logreg_v1 --research

# Tests
.venv\Scripts\python.exe -m unittest discover backend/tests
```

## Input CSV

- Required columns: `text` (or another name given with `--text-column`) and `language` (`en`, `hi`, `es`, `ru`).
- `comment_id` is optional. If the column is missing, IDs `row_<n>` are assigned by record position: the first record is `row_2`, the same numbering the validator uses. It matches the file's line number only when there are no blank lines or multi-line comments. IDs stay the same for the same file.
- Other columns (for example `sentiment`) are kept unchanged.
- Whole-file errors stop processing: not `.csv`, over 50 MB, missing, empty, not UTF-8, malformed, a repeated column name, missing required columns, or the input already has an output column name.
- Row errors never drop the row. Possible row errors: missing or duplicate `comment_id` (IDs that differ only by surrounding spaces count as duplicates), empty text, and missing or unsupported language. Such a row is exported with `processing_error` set and no prediction.
- Completely blank lines are not records, so they are skipped.

## Processing outcomes

Every input record appears exactly once in the output, in the same order. Each record has one of these outcomes:

| Outcome | `overall_sentiment` | `breakdown_status` | `processing_error` |
|---|---|---|---|
| Classified (not mixed) | label | `not_applicable` | empty |
| Classified as mixed, with breakdown | `mixed` | `ok` | empty |
| Classified as mixed, breakdown unavailable | `mixed` | `unavailable` | empty |
| Classified as mixed, breakdown failed or rejected | `mixed` | `flagged` (reason in `breakdown_note`) | empty |
| Unsupported or missing language | empty | empty | `unsupported language` / `missing language` |
| Invalid input | empty | empty | `empty text`, `missing comment_id`, `duplicate comment_id` |
| Model prediction failed | empty | empty | `prediction failed (<error type>)` |

- **Primary sentiment and breakdown are separate.** A breakdown failure never removes or changes the overall label. It only sets `flagged` and a note.
- **Failures are never turned into a label.** A failed row keeps `overall_sentiment` empty; it is never set to `neutral`. Only the exception type is recorded, because a model's error message may quote the comment.
- **One bad row does not stop the others.** If the model fails on the batch, each valid row is retried once on its own. Only that row's failure is recorded.
- **What stops the whole run:** whole-file errors (see above), a model that returns a different number of predictions than inputs (rows could no longer be matched to results), and an output file that fails reconciliation. An output file that fails reconciliation is left on disk but must not be used.
- **Data-use notice:** every output row has a `data_use_notice` column holding `DATA_USE_NOTICE` (from `backend/app/services/annotation.py`), and the `classify_csv.py` summary has a `data_use_notice` field. It is a disclosure only; nothing validates or branches on it. An input that already has a `data_use_notice` column is refused like any other output-column clash.
- **`classify_csv.py` exit codes:**
  - `0`: at least one record was classified. This includes runs where some rows failed (invalid input or `prediction failed`); check `processing_error` in the summary.
  - `1`: the model is unavailable, invalid or not production (no output file is written), returned a different number of predictions than inputs, or the written output failed reconciliation.
  - `2`: input or file problem (missing, unreadable or malformed CSV, missing columns, output file already exists).
  - `3`: the output CSV and summary were written, but no record was classified (every row invalid, or every prediction failed), so automation does not report the run as a success.
- **Language handling:** only the `language` column is checked; the language is not detected from the text. Codes must be exactly `en`, `hi`, `es` or `ru` (`EN` or ` en` count as unsupported). Rows with an unsupported language are exported unclassified.
- **Uncertain results:** there is no uncertainty threshold, and none is invented. Every prediction keeps its label, and the model's probability is exported in `confidence` so low-confidence rows can be filtered. For the breakdown, `flagged` is the uncertain or rejected state.

### Verifying input/output reconciliation

After writing, `process_csv` reads the output file back and checks that its `comment_id` list equals the input records, in order. If not, it raises an error. The summary printed by `classify_csv.py` holds counts only, plus the `model` identity object described in [Model loading and readiness](#model-loading-and-readiness):

- `rows` = number of input records = number of output rows
- `classified + invalid = rows`
- sum of `breakdown_status` counts = `classified`
- sum of `processing_error` counts = `invalid`

To check by hand: the output has the same number of data rows as the input, and its first columns are the input columns with unchanged values.

## Model loading and readiness

`classify_csv.py` uses exactly one model, named by `--model-type` (`tfidf` or `xlmr`, required) and `--model-dir`. `backend/app/models/loader.py` loads it:

- **Explicit type.** The folder's `metadata.json` must name the requested type. Otherwise the run is refused (`model_type_mismatch`). Nothing is detected, substituted or tried instead.
- **Checkpoint checks** are done by the model's own `load()`:
  - every file matches its recorded SHA-256, with no extra or missing files (XLM-R);
  - the model predicts exactly the four labels;
  - the library versions match the ones recorded at saving (scikit-learn for TF-IDF; PyTorch and Transformers for XLM-R).

  XLM-R loads only local files and refuses a checkpoint whose weights are incomplete, because transformers would fill those weights with random values. It uses the `max_length` saved in the checkpoint's metadata. The base-model loader `load_base()` (random classification head) is used only for training, never for classification.
- **Production provenance.** A production run needs a valid `training_provenance.json` (written by `eval_pipeline.py train`, which is now blocked; format `centi-training-run/1`) in the model folder. It must:
  - name this model type and this exact checkpoint (`model_sha256` = the weights hash in `metadata.json`; for XLM-R also the same base model and training config);
  - identify the training run (`created_utc`; the summary also gives the provenance file's SHA-256, which `eval_pipeline.py evaluate` records as `training_provenance_sha256`);
  - identify the dataset manifest and working file (SHA-256);
  - identify a canonical frozen evaluation set (`split_id`, manifest and CSV SHA-256);
  - record the training/evaluation separation: training rows, one unique ID and one text hash per row, and the counts of frozen members excluded. The rows must equal `training_rows` in `metadata.json`.

  Serving does not re-read the frozen evaluation set (a protected artifact), so it cannot repeat the leakage check. That check runs at training time and again in `eval_pipeline.py evaluate`.
- **`--research`** loads a checkpoint without valid production provenance (for example one from `train_baseline.py`). It is never the default. All file, label and version checks still apply. The summary then says `"production": false` with a research note.
- **`production: true` is not a selection.** It only means the provenance check passed. Choosing the production model is a separate owner decision, and every summary says so in `selection_note`.

**States** (`--check-model` prints them as JSON and classifies nothing):

| Status | Meaning | Exit code |
|---|---|---|
| `ready` | Checks and production provenance passed | 0 |
| `research_only` | Loaded with `--research`; not production | 0 |
| `unavailable` | `model_dir_missing`, `metadata_missing` | 1 |
| `invalid` | `unknown_model_type`, `metadata_unreadable`, `model_type_mismatch`, `files_mismatch`, `hash_mismatch`, `library_version_mismatch`, `config_invalid`, `weights_incomplete`, `labels_mismatch`, `checkpoint_invalid` (TF-IDF load refusal, including a scikit-learn version mismatch), `load_failed` | 1 |
| `not_production` | `provenance_missing`, `provenance_unreadable`, `provenance_invalid`, `provenance_mismatch` | 1 |

If the model cannot be loaded, classification stops before reading the input, and **no output file is written**.

**Run summary.** The classification summary gains a `model` object holding:
- the type and name, and the folder name;
- `weights_sha256` and `metadata_sha256`;
- the training rows and library versions;
- for XLM-R: the base model revision and `max_length`;
- `production`;
- `provenance`: its SHA-256, `created_utc`, the dataset manifest SHA-256, and the evaluation set `split_id` and manifest SHA-256;
- `selection_note`.

**Logs.** One JSON line per event on stderr (logger `centi.model`); stdout stays the summary:
- `model_loaded`: type, weights hash, `production`, provenance hash;
- `model_unavailable`: type, status, reason code;
- `run_finished`: exit code, type, weights hash, `production`, duration, and row counts.

Logs never contain comment text, comment IDs, exception messages or file contents.

## Web application (local API)

`scripts/serve_app.py` starts a FastAPI app with uvicorn on **`127.0.0.1` only** (there is no option for other addresses). It reuses `load_model`, `process_csv`, `ingest_csv` (through `process_csv`), `log_event` and `OUTPUT_COLUMNS` unchanged. It adds only three app-level input rules, all approved for the local research-only V1 app:

- **English only.** Around its own `ingest_csv`/`process_csv` calls the app narrows `ingestion.ACCEPTED_LANGUAGES` (a context variable) to `("en",)`. Rows in any other language keep the existing row-level `processing_error` `unsupported language`; they are kept in the output, never dropped or classified. `classify_csv.py`, the dataset validator and every training or evaluation script keep all four supported languages. The declared `language` value is trusted (owner decision, Option 2): V1 does no automatic language detection, `/api/classify-text` does no language check, and a mixed-language comment declared as `en` may be processed. Automatic language detection may be considered in a future version.
- **At most 5,000 records per CSV** (`MAX_ROWS`). The app counts records with `ingest_csv` before `process_csv` starts, so an over-limit file is refused before any inference. Classification stays synchronous: the request returns only when the whole file is done. Roughly 18 minutes at the limit is an estimate derived from a code comment (about 0.22 s a record on the W5 laptop), not a measured CSV run; batching, text length and the second parse can change the actual time.
- **Single comments** (`POST /api/classify-text`) of at most 5,000 characters (`MAX_TEXT_CHARS`, counted as Unicode code points), classified with the same loaded model.

```text
.venv\Scripts\python.exe -m pip install -r requirements-app.txt
.venv\Scripts\python.exe scripts\serve_app.py --model-type xlmr --model-dir backend\trained_models\xlmr_v1 [--research] [--port 8000]
```

The approved research-only setup serves the XLM-R epoch 8 candidate from its evaluation folder. It has no production provenance, so `--research` is required:

```text
.venv\Scripts\python.exe scripts\serve_app.py --model-type xlmr --model-dir artifacts\evaluations\xlmr_tv_v1_en_01\model --research
```

**Model.** Loaded once at startup with `load_model`. `/api/model` returns the same record `check_model()` would (`status`, `reason`, `message`, `production`, `model`), built from that single load, plus `data_use_notice`. The app starts whatever the status. Classification is allowed only when the status is `ready`, or `research_only` when the owner started the server with `--research`; every research result says `"production": false`. There is no fallback model, no download and no switching per upload.

**Endpoints.** Every error body is `{"error": "<code>", "message": "<text>"}`. Messages never contain comment text or file names.

| Method and path | Request | Success |
|---|---|---|
| `GET /api/health` | — | `{"status": "ok"}`: the HTTP app is running. Says nothing about the model. |
| `GET /api/model` | — | The `check_model()` record above, plus `data_use_notice`. |
| `POST /api/classify` | multipart: `file` (required `.csv`), `text_column` (optional, default `text`) | `job_id`, `summary` (exactly the `process_csv` summary: `rows`, `classified`, `invalid`, `overall_sentiment`, `breakdown_status`, `processing_error` counts), `model` (identity), `production`, `expires_utc`, `warning` (set when no record was classified, else `null`), `data_use_notice` |
| `POST /api/classify-text` | JSON `{"text": "<comment>"}`: a string, not blank, at most 5,000 characters | `label` (one of the four), `confidence`, `probabilities` (all four labels, in the order positive, negative, neutral, mixed), `truncated` (`true` when the model read only the first `max_tokens` tokens; `null` for a model without a tokenizer, such as TF-IDF), `max_tokens` (the checkpoint's `max_length`, 128 for XLM-R; `null` otherwise), `status` (`ready` or `research_only`), `production`, `model` (identity, including `research_note` when loaded with `--research`), `data_use_notice`. Nothing is stored. |
| `GET /api/jobs/{job_id}` | — | `summary`, `text_column`, `model` (type, name, weights hash), `production`, `expires_utc`, `data_use_notice` |
| `GET /api/jobs/{job_id}/rows` | `offset` (≥ 0, default 0), `limit` (1–200, default 50), `sentiment` (one of the four labels, optional), `errors_only` (`true`/`false`) | `total` (after filtering), `offset`, `limit`, `text_column`, `rows`: `row_number`, `comment_id`, `text`, `language` and the six output columns. Invalid rows are always included unless filtered by `sentiment`. `data_use_notice` once per page (not per row). |
| `GET /api/jobs/{job_id}/download` | — | The pipeline's verified output CSV, byte for byte (UTF-8 with BOM) |

| HTTP | Error code | When |
|---|---|---|
| 503 | `model_unavailable` | No usable model; the body also has the model `status` and `reason` |
| 415 | `not_csv` | The file name does not end in `.csv` |
| 413 | `too_large` | The CSV file is over 50 MB (`MAX_FILE_BYTES`), checked exactly while copying. Separately, a coarse `Content-Length` check at about 51 MB (50 MB plus 1 MB for the multipart wrapper) applies to every POST, including `classify-text`, and answers with the same file-oriented `too_large` message |
| 413 | `too_many_rows` | CSV has more than 5,000 records; the body also has `max_rows`. Checked before any inference; the job folder is deleted |
| 400 | `ingestion_error` | Any whole-file error from `ingest_csv` (empty, not UTF-8, malformed, repeated or missing columns, output-column clash, no records) |
| 400 | `invalid_request` | Bad or missing parameter (names only, never values); for `classify-text` also a body that is not JSON, not an object, or whose `text` is missing or not a string |
| 400 | `empty_text` | `classify-text`: `text` is empty or only whitespace |
| 413 | `text_too_long` | `classify-text`: more than 5,000 characters; the body also has `max_chars` |
| 409 | `busy` | Another classification is running (CSV and single comments share one lock) |
| 500 | `output_failed` | The model broke its contract, the output failed reconciliation, or a disk error. The job folder is deleted: no unverified output is kept |
| 500 | `prediction_failed` | `classify-text`: the model raised an error or broke its contract (for example, not exactly one prediction, or a label missing from `probabilities`). Nothing is stored; the message names the error type only |
| 404 | `job_not_found` | Unknown, malformed or expired job ID |
| 403 | `forbidden_origin` | A POST from another site's page |
| 500 | `internal_error` | Anything unexpected (no stack trace is returned) |

**Jobs and retention.** Each classification gets its own folder `artifacts/app_jobs/<job_id>/` (Git-ignored), where `job_id` is 32 random hex characters. Paths are built only from IDs that match exactly that shape, so a request can never reach another folder. The upload is copied in as `input.csv` and **deleted as soon as classification ends**; the folder keeps only `output.csv` (the verified pipeline output) and `job.json` (creation time, summary, text column, model identity). Jobs **expire 24 hours after creation**: from then on every job endpoint answers 404, and the folder is deleted at the next cleanup. Cleanup runs when the app starts and before every classification. It never deletes a job that is being classified, paged or downloaded, never touches folders whose names are not job IDs, and a folder it cannot delete (for example, open in Excel) is logged and retried next time. Uploads over 1 MB are spooled while receiving to `artifacts/app_jobs/.upload_tmp/` (temporary files Windows deletes when closed), not to the user's TEMP folder.

**One job at a time.** A non-blocking lock covers each classification, CSV or single comment, and is released in a `finally` block, so an error can never leave the app locked. A single comment sent while a CSV is running gets `409 busy`. The truncation check for single comments also runs under the lock, because a tokenizer is not safe to share between threads.

**Local-only boundary.** Bound to `127.0.0.1`; requests whose `Host` is not `127.0.0.1` or `localhost` are refused (protects against DNS-rebinding pages); POSTs carrying another site's `Origin` are refused. Responses carry `Content-Security-Policy: default-src 'self'; object-src 'none'; frame-ancestors 'none'` and `X-Content-Type-Options: nosniff`, with exceptions listed under Limitations. The page loads nothing from the internet and calls only `/api`. It shows the server's `data_use_notice` in a persistent footer and next to the results. There is no login: anyone using this Windows account on this computer can open it. No database or Supabase is used.

**Logs** (logger `centi.model`, JSON lines on stderr) add `app_job_finished` (type, weights hash, `production`, duration, row counts), `app_job_failed` (error code, duration), `app_text_classified` (type, weights hash, `production`, duration: never the text, its length or its label), `app_text_failed` (exception type), `app_jobs_cleaned` (removed and failed counts) and `app_error` (exception type). Uvicorn's access log shows request paths, which hold job IDs and filter values only.

**Tests.**

```text
.venv\Scripts\python.exe -m unittest discover backend/tests -p test_api.py
.venv\Scripts\python.exe -m unittest discover backend/tests -p test_frontend.py
```

`test_api.py` uses synthetic rows and a stand-in classifier defined only in the test file, injected by patching the loader. `test_frontend.py` checks the static files against the API (ids, endpoints, error codes, statuses, safe rendering, no external calls, CSP-compatible markup) and, when Microsoft Edge is installed, runs the real page in headless Edge against an app with no model.

## Output CSV schema

The output contains all original columns, in their original order and with their values unchanged. The columns below follow them. The file is UTF-8 with a BOM, so Excel shows Hindi and Russian correctly. Existing files are never overwritten.

| Column | Content |
|---|---|
| `overall_sentiment` | `positive` / `negative` / `neutral` / `mixed`. Empty for invalid rows. |
| `confidence` | Model probability of the chosen label (4 decimals). |
| `breakdown_status` | `not_applicable` (not mixed), `ok`, `unavailable` (no extractor configured), `flagged` (extraction rejected). |
| `sentiment_breakdown` | JSON list `[{"text": "...", "sentiment": "positive"}, ...]`, only when status is `ok`. Otherwise empty. |
| `breakdown_note` | Why a breakdown is unavailable or flagged. |
| `processing_error` | Why a row was not classified: an input problem, or `prediction failed (<error type>)`. Empty for classified rows. |
| `data_use_notice` | The data-use notice (`DATA_USE_NOTICE`), on every row, including invalid ones. A column, because a CSV comment line would break readers. |

## Mixed breakdown: current status

Only the **interface and its checks are implemented**. There is **no local extractor yet**, so every mixed comment is exported with `breakdown_status = unavailable` and an empty breakdown. Nothing is guessed or produced by sentence splitting.

When an extractor is plugged in, any object with `extract(text) -> [{"text", "sentiment"}, ...]` works. The checks require all of the following, otherwise the result is `flagged` and no portions are exported:

- each portion is exact text from the original comment
- portions appear in order and do not overlap
- labels are only `positive`, `negative` or `neutral`
- at least one positive and one negative portion

A real extractor needs a span-annotated dataset: mixed comments with exact positive, negative and neutral spans in all four languages. It also needs a local span-tagging model, for example token classification on XLM-RoBERTa.

## Evaluation (Milestone 3)

**`scripts/evaluate_baseline.py` is retired (2026-11-22).** It cannot protect held-out data, so it refuses every call before reading or writing anything. Use `eval_pipeline.py` instead. The rest of this section is not a procedure: it explains the reports the retired script wrote earlier, and the split and metric rules that other tools share.

### What it did before retirement

1. Reads the labelled CSV and runs the dataset validator. Any validation error stops it.
2. Refuses files under 400 rows (unless `--allow-small`) and always refuses `data/samples/smoke_test.csv`.
3. Splits the records into three parts:
   - **train (70%)**: the model learns from these.
   - **validation (15%)**: used to compare settings later. No settings are tuned yet.
   - **test (15%)**: kept untouched and used once, for the final result.
4. Trains the model on the training part only.
5. Scores the validation and test parts, then writes the reports.

### How splitting works

- Each label is split separately, so each part keeps roughly the same label mix as the full file. This is "stratified by sentiment".
- The seed (`--seed`, default 42) controls the shuffle. The same file with the same seed always gives the same split, even if the rows are reordered.
- Inside each label, the languages are spread evenly over the three parts, so each part gets about its fair share of every language. Without this, one language could end up with far fewer test comments than another, and the per-language scores would be unreliable. A rare language never stops the split; each part's language counts are reported.
- If any label is too rare to appear in every part (fewer than 4 records), the run stops and names the label. No split is forced.
- Every record lands in exactly one part, and none is dropped. A leakage check confirms that no comment ID and no identical text appears in two parts. "Identical" ignores case, spacing and invisible differences in how accented or Hindi characters are stored. Comments that differ by even one word or punctuation mark count as different. Paraphrases are not detected.
- `split_assignments.csv` records which part each `comment_id` went to, so every result can be traced.

### Output folder

The output folder must not exist yet. Nothing is overwritten. Files are first written to a hidden staging folder, which is renamed only after every file is written. A failed run therefore leaves no half-finished folder. The output folder contains:

| File | Content |
|---|---|
| `evaluation.md` | Readable report |
| `evaluation.json` | The same report for programs |
| `split_assignments.csv` | `comment_id, language, sentiment, split` |
| `model/` | The model trained on the training part, saved in the same format as `train_baseline.py` |

The reports contain counts and scores only, never comment text. Keep output folders under `artifacts/`, which Git ignores.

### Reading the metrics

- **Accuracy**: the share of comments labelled correctly. It can look good even when a small class such as `mixed` is mostly wrong.
- **Precision** (per label): of the comments the model *called* `mixed`, how many really were mixed.
- **Recall** (per label): of the comments that really *were* `mixed`, how many the model found.
- **F1**: one number that combines precision and recall (1 is perfect, 0 is useless).
- **Macro F1**: the average F1 of the four labels, each counted equally. This is the main number for comparing models, because it does not hide a weak label.
- **Weighted F1**: like macro F1, but bigger labels count more.
- **Confusion matrix**: rows are the true labels and columns are the predicted labels. Numbers off the diagonal are mistakes, and show which labels get confused with which.
- **Per language**: the same scores for `en`, `hi`, `es` and `ru` separately. Do not assume all four languages score the same.
- **"undefined"**: a score that cannot be calculated, for example the precision of a label the model never predicted. It is shown as `undefined` (`null` in JSON), never as a hidden 0. Macro F1 becomes undefined when any label's F1 is.
- Only the **"Final held-out test evaluation"** section is the result. Validation numbers are for comparing settings.

### Smoke test or meaningful evaluation?

The first line of every report gives its status:

- **`pipeline_test_only`**: the numbers only prove that the pipeline runs. Do not quote them as accuracy. A report gets this status if any of these is true:
  - the file has fewer than 400 rows
  - validation or test has fewer than **30 records of any label**
  - test has fewer than **30 records of any language**
  - test has a language with no records of some label

  The reasons are listed in the report.
- **`meets_minimum_size_heuristics`**: the held-out parts pass the size checks above. The status checks size only, not label quality, class balance or how varied the comments are.

These numbers (400 rows, 30 per label, 30 per language) are **rules of thumb chosen for this project, not scientific standards**. Passing them does not prove the results are reliable. 400 rows is set in `scripts/validate_dataset.py`. The two 30s are set at the top of `backend/app/services/evaluation.py`.

### Data needed for a meaningful evaluation

About **200 or more genuine labelled comments per label** (so 15% gives at least 30 in test), and enough per language that each language has at least 30 test comments. Exactly 50 per label per language (800 rows) sits right on the limit: rounding usually leaves one language with 28 or 29 test comments. Aim for roughly **60 or more per label in each of the four languages, about 1,000 rows**, including genuine `mixed` comments in every language. Comments must be real, varied and labelled with [dataset_labeling_guide.md](dataset_labeling_guide.md), not generated from templates. Template-made data scores unrealistically high because test sentences nearly copy training sentences. The collection and review process is in [annotation_workflow.md](annotation_workflow.md).

## Importing the Twitter/X pilot reviews

`scripts/import_twitter_reviews.py` converts the Twitter/X review spreadsheet export (columns `#`, `Language`, `Review (original text)`, `Product / service`, `Sentiment`, `Posted by`, `Link`) into the canonical `comment_id,text,language,sentiment` CSV.

```powershell
.\.venv\Scripts\python.exe scripts\import_twitter_reviews.py "SOURCE.csv" data\datasets\twitter_x_reviews_pilot.csv
```

- **Arguments**: the source CSV (only read, never changed) and a new output file under `data/` (not `data/samples/`). The output folder is created if needed.
- **Mapping**: `#` 1, 2, … becomes `TWX-001`, `TWX-002`, …. Review text is copied exactly. Language `English`/`Spanish`/`Hindi`/`Russian` becomes `en`/`es`/`hi`/`ru`; sentiment `Positive`/`Negative`/`Neutral`/`Mixed` becomes lowercase. Case and surrounding spaces are ignored. `Product / service`, `Posted by` and `Link` are left out, so handles and links stay only in the source.
- **Validation**: the whole file is refused, and nothing written, if a column is missing, a row has the wrong number of fields, `#` is not a positive whole number or repeats, a language or sentiment is missing or unsupported, a review is empty, or `validate_dataset.py` finds an error (such as duplicate text). Labels are never guessed. Coverage gaps (for example no `neutral` or no `ru`) are printed as warnings.
- **Overwrite protection**: an existing output file is never replaced. The file is written to a temporary name, read back and validated, then linked into place in one step.
- **Output**: counts, language and sentiment distributions and warnings only, never review text. Exit codes: 0 imported, 1 refused, 2 source unreadable.

The current import is **64 rows (en 22, es 21, hi 21; negative 51, positive 11, mixed 2; no neutral, no Russian)**. It is a pilot for checking data flow and labels. It is far too small and unbalanced for meaningful model training or evaluation.

## Importing the Twitter/X 196-comment batch (pending review)

`scripts/import_twitter_batch.py` converts the second Twitter/X export (columns `#`, `Language`, `Sentiment`, `Comment (original text)`, `Posted by`, `Date`, `Link`) into a **new annotation working file** with the template's columns and order ([annotation_workflow.md](annotation_workflow.md), section 3). It does not touch the pilot or `annotations.csv`.

```powershell
.\.venv\Scripts\python.exe scripts\import_twitter_batch.py "SOURCE.csv" data\annotations\twitter_x_196_batch.csv
```

- **Mapping**: `#` 1, 2, … becomes `TWX196-001`, … (cannot collide with the pilot's `TWX-001`…`TWX-064`). Text is copied exactly. Language `English`/`Hindi`/`Spanish`/`Russian` becomes `en`/`hi`/`es`/`ru`, ignoring case and surrounding spaces. `Date` (strict `YYYY-MM-DD`, not in the future) becomes `collection_date`. A post link becomes `source_reference` as `https://x.com/i/status/<id>`. Removing the username does not make it anonymous: the link still opens the author's public post and profile, and leads back to the unredacted text, so these files must stay local and git-ignored, and `privacy_review.py` blanks `source_reference` in every working file it creates (the frozen earlier files keep it, found by `comment_id`). A missing or non-post link leaves it blank. `Posted by` is dropped.
- **Fixed provenance**: `source_category` `Twitter/X`, `collection_method` `user-provided CSV import`. `anonymized` is `no`, because nobody has checked the text for personal details yet (many comments contain @mentions). No permission value is written. The historical batch file holds a constant `granted` from the earlier importer; no evidence supports it and it is not permission.
- **What the text is (owner-confirmed 2026-11-18, not independently verified)**: all 196 records are one kind of comment. Each started as a real Twitter/X comment, which was then changed into a prepared version for privacy reasons before it was exported. The batch does not mix untouched originals with separately sourced comments. The export's `Comment (original text)` column, and "copied exactly" above, therefore mean the prepared text as exported, not the text of the public post. Nobody has checked this against the posts, and what was changed was not recorded. The later privacy review (`privacy_review.py`) is a second, separate step on top of it.
- **Pending review**: every record has `review_status` `pending`, and the annotator, label and adjudication columns are empty. The source's `Sentiment` (any of the four labels) is kept only in `notes`, for example `source #12; source-provided sentiment (unverified, not an annotation): negative`. It is not an annotation. Records can only reach training through the normal two-annotator review and adjudication.
- **Validation**: the whole file is refused, and nothing written, if a column is missing, a row has the wrong number of fields, `#` is invalid or repeats, a language, sentiment, text or date is missing or invalid, or the annotation workflow's own checks find a problem (such as duplicate text after case, spacing and Unicode normalisation).
- **Safeguards**: the output must not already exist and must be under `data/` (not `data/samples/`). The file is published with the same atomic write, read-back and validation as `export_annotations.py`; on any failure no output or temporary file is left. Console output is counts only, with no text, usernames or links. Exit codes: 0 imported, 1 refused, 2 source unreadable.

The current import is **196 records (en 81, es 68, ru 44, hi 3; source labels negative 70, neutral 61, positive 43, mixed 22)**, all pending. Eight of them match pilot comments after case and spacing are ignored (one exactly). See the next section.

## Duplicates across batches (pilot vs 196 batch)

`scripts/audit_cross_batch_duplicates.py` finds the same comment in two or more files before they are combined. It only reads the files. Both originals stay unchanged, and nothing is rejected, approved or deleted automatically.

```powershell
.\.venv\Scripts\python.exe scripts\audit_cross_batch_duplicates.py data\datasets\twitter_x_reviews_pilot.csv data\annotations\twitter_x_196_batch.csv
```

- **Inputs**: each file must be a canonical dataset (`comment_id,text,language,sentiment`) or an annotation working file (the template's columns), with exactly those columns. A missing, unreadable or malformed file, unexpected columns, or no records gives exit code 2.
- **Normalisation**: the same key as the validator's duplicate check: Unicode NFC, all whitespace collapsed to single spaces (including leading, trailing and line breaks), then case folded. Nothing fuzzier: punctuation, emoji and paraphrases still count as different. The stored text is never changed.
- **Exact vs normalised**: `exact` means the two texts are identical character for character. `normalised` means they differ only in case, spacing or Unicode form. Both are the same comment for training purposes and both block.
- **Conflicts**: each pair is marked `language same/different` and `label same/different/unavailable`. The label is the canonical `sentiment`, or an annotation file's `adjudicated_label`. It is `unavailable` until the batch record has been reviewed. The batch's unverified source sentiment in `notes` is not used.
- **Output and exit codes**: counts and comment ID pairs only, never text, usernames or links. 0 = no unresolved candidates, 1 = unresolved candidates or a comment ID present in both files (do not combine yet).

**Current result (2026-11-16)**: 8 candidates, 1 exact and 7 normalised, all unresolved: `TWX-001`↔`TWX196-033`, `TWX-004`↔`TWX196-035`, `TWX-032`↔`TWX196-094`, `TWX-033`↔`TWX196-110`, `TWX-034`↔`TWX196-113`, `TWX-035`↔`TWX196-122`, `TWX-038`↔`TWX196-086` (exact), `TWX-063`↔`TWX196-152`. The pairs have no language conflicts and no shared IDs. Labels can't be compared until the batch is reviewed. A separate check found the batch's unverified source labels agree with the pilot for all 8.

**How to resolve a candidate**: a reviewer decides which copy to keep. Then, in the annotation working file, that reviewer sets the other copy's `review_status` to `rejected` and records why in `notes`, for example `duplicate of TWX-001 in the pilot`. Rejected records are never exported, and the audit then reports the pair as `resolved`. The pilot is a canonical file with no review status, so to drop a pilot copy instead, leave it out when the combined set is built. Never edit the original files.

**How training and evaluation are protected**: a pair can only cause leakage once both copies sit in one file, and every place that uses a single dataset already refuses that:
- `validate_dataset.py` fails on duplicate text, using the same normalisation.
- `split_dataset` refuses data that fails validation.
- `TfidfBaseline.train`, which `train_baseline.py` uses, refuses it too.
- `export_annotations.py` validates what it writes.
- In a combined annotation working file, `assess` flags both copies, which blocks their approval.

No step builds a combined dataset yet. Whatever builds one in future (a script, notebook or manual merge) must:
1. Run this audit, or call `cross_batch_problems()` from the script, on every source file first.
2. Stop unless the audit returns 0, or the function returns an empty list.
3. Run `validate_dataset.py` on the combined file before any training or evaluation.

## Annotation quality and training readiness

`scripts/annotation_readiness.py` reports, for each file, the review state and whether the files together can support a meaningful experiment. It only reads the files and never labels, approves or rejects anything.

```powershell
.\.venv\Scripts\python.exe scripts\annotation_readiness.py data\annotations\twitter_x_196_batch.csv data\datasets\twitter_x_reviews_pilot.csv
```

- **Per file**: records, languages, status counts (pending, annotated, approved, single-reviewed, blocked, rejected, uncertain), **reviewed** label counts, annotator disagreements, records needing adjudication, missing explanations in `notes`, every problem type with its IDs, and records eligible or ineligible for canonical export. It reuses `assess()`/`progress()`, so the rules are exactly those of the annotation workflow.
- **Reviewed vs unverified labels**: a label counts as reviewed only on an approved, valid record in an annotation working file. A canonical file such as the pilot has no review metadata, so its `sentiment` is listed separately as *unverified*, and none of its records are eligible. Source labels in `notes` are never read.
- **Across files**: the duplicate candidates from `audit_cross_batch_duplicates.py`.
- **Training readiness**: judged on exactly the records `export_annotations.py` would export, so only approved records that pass every check count (add `--include-single-reviewed` to count single-reviewed records, as the export flag does). It applies the existing safeguards unchanged: no unresolved cross-file duplicates, at least `MIN_TRAINING_ROWS` (400) records, the combined records pass the validator, `split_dataset` succeeds, and `assess_adequacy` passes. It also lists every label or language with fewer than about 200 eligible records, the number needed for 30 of them to fall in the 15% test part, and every language × label combination with no eligible record.
- **Language scope (decision D8, [d8_v1_english_only_readiness.md](decisions/d8_v1_english_only_readiness.md))**: the default `--policy v1` judges readiness on the eligible **English** records only. Eligible records in other languages are reported as outside scope and never counted toward any minimum. `--policy multilingual` keeps the original M18 requirement for the future release: all four languages, 200 each. All thresholds are the same under both policies.
- **Output and exit codes**: counts, IDs and problem descriptions only. 0 = ready, 1 = not ready (blockers listed), 2 = unreadable file or unexpected columns.

**Current result (2026-11-16): NOT READY.**
- 196 batch: all 196 pending; 0 annotated, 0 approved, 0 rejected, 0 uncertain. Reviewed labels: none.
- Pilot: 64 records with unverified labels only (negative 51, positive 11, mixed 2, neutral 0); 0 eligible.
- Eligible for training: 0, so no stratified split is possible and all 16 language × label combinations are empty.
- Language coverage, both files together (the 8 duplicate pairs counted twice): en 103, es 89, ru 44, hi 24. Every language is below about 200, so **no language can support a meaningful per-language evaluation even if every collected record were approved**. Hindi is the weakest: 3 records in the batch, 24 in total, which is far too few for any meaningful Hindi evaluation. The pilot has no Russian and no neutral records.
- Blockers, in the order to tackle them:
  1. Resolve the 8 duplicate pairs (previous section).
  2. Check the batch for personal details: `anonymized` is `no` on every record, and the workflow blocks approval until that is checked and changed.
  3. Two independent annotators review and adjudicate the records ([annotation_workflow.md](annotation_workflow.md), section 17).
  4. To use pilot records for training, they need the same review in an annotation working file; their current labels do not count.
  5. Collect more reviewed records, especially Hindi, Russian, neutral and mixed, until the readiness audit stops listing them. No fixed total and no artificial balancing are required; the audit only reports what is short.

The evaluation pipeline needs no correction for this: it already refuses small, invalid or duplicate-containing data and marks under-sized held-out data as `pipeline_test_only`.

## Single-annotator review worksheet

`scripts/review_worksheet.py` supports review by one person (see [annotation_workflow.md](annotation_workflow.md), section 18).

- `create WORKSHEET FILE...`: builds a new worksheet under `data/` (Git-ignored), refusing to overwrite. Reuses `publish_csv`/`location_problem` from the export. It holds the ID, language, original text (copied exactly), a duplicate warning on every copy of an unresolved duplicate (within or across files), and blank `my_label`, `uncertain`, `review_notes` columns. Source labels (`sentiment`, or the importer's note in `notes`) and other metadata are left out. Rejected records are left out.
- `compare WORKSHEET FILE...`: read-only. Refuses (exit 1) until every row has a valid `my_label` or `uncertain=yes`, and if any worksheet text differs from the original. Then prints agreement counts and each disagreement as `ID: yours X, source Y`. Never prints text.

- `transfer WORKSHEET FILE... --annotator ID [--write OUTPUT]`: a dry run unless `--write` is given. Refuses the whole transfer (exit 1, nothing written) on any unreviewed or invalid row (`uncertain` must be exactly `yes` or `no`; `no` needs one of the four labels, `yes` needs an empty label), unknown `source_file`, missing/ambiguous/rejected ID, language or text mismatch, edited `duplicate_warning`, a source record that already has review data, or notes that would already contain `adjudication:`. Only the adjudicator writes that marker, in the working file. `assess()` accepts an overruled or disputed final label only when `notes` has an `adjudication: <reason>` part, so the text a transfer writes can never count as the explanation. Values are checked as written, never stripped or corrected. With `--write` it creates a new file in the annotation template's columns through `publish_csv` (new file under `data/` only, atomic, read back and compared, temp file removed). Each record is copied from its source with only `annotator_1`, `label_1`, `uncertain` and `notes` (origin file, duplicate warning, review note) filled in. Canonical sources (the pilot) have no provenance, so those columns stay blank, which blocks approval. It calls `assess()` on the result and refuses if anything would count as approved.

No command approves, rejects, adjudicates or resolves duplicates. Approval stays manual as `approved_single_review`, with every rule in `assess()` unchanged and those records still excluded from the default export. In the transferred file both copies of a duplicate pair are flagged by `assess()` until one is rejected by hand.

## Research experiments (M9–M12)

Both models have been trained and compared on real data, as **research only**. The historical results are under `artifacts/experiments/` (Git-ignored, never overwritten). [experiments.md](experiments.md) records how they were produced. **The four scripts below are retired and refuse every run**; the descriptions say what they did. Use `eval_pipeline.py` for current work. No fresh independent evaluation set exists yet.

- **M9** (`scripts/run_experiment_m9.py`): TF-IDF + Logistic Regression and XLM-RoBERTa (`FacebookAI/xlm-roberta-base`), trained on the 196 batch records with the project owner's single-annotator `label_1`. Both used the same seeded 70/15/15 split, so the test set has 30 records. None of these records is approved, adjudicated or privacy-reviewed.
- **M10** (`scripts/run_error_analysis_m10.py`): paired error analysis (McNemar) of the M9 models, plus three repeated-seed runs.
- **M11** (`scripts/run_tfidf_investigation_m11.py`): TF-IDF diagnostics and a few settings compared on the validation part.
- **M12** (`scripts/check_model_artifacts.py`): read-only check that every saved model reloads and reproduces its saved predictions.

**No production model has been selected.** The data is single-annotator, the test sets are 30 records, and Hindi has no test records, so these results cannot support model selection.

## Evaluation, privacy and dataset-integrity tools (M13)

The procedures, with commands, are in [annotation_workflow.md](annotation_workflow.md), sections 19–24. The frozen input file and the required order of the steps are in section 20.

- `scripts/check_provenance.py`: every working record still traces to its unchanged source record. `--redaction-log` accepts logged redactions.
- `scripts/privacy_review.py`: validates a person's explicit privacy decisions and applies them to a **new** working file, with a log of hashes only. Nothing is inferred or redacted automatically.
- `scripts/second_review.py`: a blind worksheet for a second annotator, built only from privacy-cleared records. It transfers that annotator's labels into a new file and reports agreement, without resolving disagreements.
- `scripts/dataset_manifest.py`: review-stage counts and collection gaps (`status`), plus versioned dataset snapshots (`snapshot`, `verify`).
- `scripts/eval_set.py`: freezes an evaluation set from canonically eligible records only (independently verified, schema 2) and verifies it, including leakage against a training file. It refuses a whole input holding any consumed record, and refuses everything if the pinned [consumed-record registry](decisions/consumed_registry.md) is missing or does not match its pin. Its `evaluate` and `evaluation_report()` are retired: external predictions are never scored, because the model's training data cannot be verified. It also refuses to freeze while the readiness audit reports blockers.

## Evaluation pipeline (M14)

**Training is temporarily blocked because consumed evaluation records cannot yet be reliably excluded. Resolve the consumed-set safeguard before training.** `train` and `train-validate` refuse before reading anything. `check`, `evaluate` and `compare` are unchanged.

`scripts/eval_pipeline.py` (`check`, `train [--model-type tfidf|xlmr]`, `train-validate --candidate ...` (see "Controlled train/validation mode" below), `evaluate`, `compare`) connects the dataset manifest, the frozen evaluation set and both models. XLM-R is in `backend/app/models/xlm_roberta.py`, which has the same interface as `TfidfBaseline` and hash-checks every saved file. Every command refuses unless:
- the dataset manifest matches its files and has no provenance problems;
- the frozen set is canonical, unchanged and still eligible.

`train` excludes every frozen member by ID and by normalised text, and records hashes-only provenance. `evaluate` refuses models without that provenance, models trained against another set, and models with leaked or changed files. It writes a run record with the model, set and dataset hashes, the counts and the metrics. Full procedure: [annotation_workflow.md](annotation_workflow.md), section 24.

The pipeline is tested with synthetic fixtures only. No canonical frozen set exists yet, so it refuses every real run and **no real evaluation has been performed**. Reviewing all 252 active records would still not allow a valid set: more data must be collected. The table of protected and legacy workflows, and the numbers behind that, are in section 24.

### ML environment setup

`requirements-ml.txt` pins the direct dependencies of both models and the evaluation pipeline to the versions in the current `.venv`.
- **Python:** 3.14.7.
- **PyTorch:** CPU only (`torch==2.15.0+cpu`), installed from the PyTorch CPU index named in the file. Do not install a CUDA build.
- **Base model:** `FacebookAI/xlm-roberta-base` at revision `e73636d4f797dec63c3081bb6ed5c7b0bb3f2089`, cached in `.cache/huggingface` (about 1.1 GB). `load_base()` reads only that local cache and never downloads. Each trained model records the revision it used.
- **Memory:** XLM-R training refuses to start with less than **5 GB of free RAM plus page file** (`MIN_MEMORY_GB` in `xlm_roberta.py`). Training runs on CPU and is slow.

Fresh setup, run from `D:\Centi-v1`:

Set `HF_HOME` the same way in every session that trains or loads XLM-R, or the cache will not be found.

```powershell
py -3.14 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-ml.txt
$env:HF_HOME = "D:\Centi-v1\.cache\huggingface"
# One-time base model download, only if the cache is missing (needs internet):
.venv\Scripts\python.exe -c "from huggingface_hub import snapshot_download; snapshot_download('FacebookAI/xlm-roberta-base', revision='e73636d4f797dec63c3081bb6ed5c7b0bb3f2089', allow_patterns=['config.json','sentencepiece.bpe.model','tokenizer.json','tokenizer_config.json','model.safetensors'])"
```

## English-first evaluation preparation (M21.1)

This is infrastructure only: **no real set has been frozen, no model trained on real data, nothing evaluated.** (Status when M21.1 was written. A set was later frozen and consumed.)

- **Language scope.** `eval_set.py preview|freeze --language en` uses only English records. Eligibility is still `export_canonical()` unchanged (independently verified); the filter only narrows that pool. Readiness minimums (`NEEDED_PER_LABEL`, `NEEDED_PER_LANGUAGE`, held-out adequacy) are then checked for English only. Without `--language`, all four languages are required, as before.
- **Preview before freezing.** `eval_set.py preview WORKING.csv --language en` is read-only and prints counts only: the eligible pool, and, when ready, the evaluation set and training pool by label and by language/label, with the seed (42) and the blockers.
- **Frozen manifest.** It records `selection.languages`, the seed, and the evaluation-set and training-pool distributions. A set frozen before this change has no `languages` key and is treated as all four.
- **Training scope (blocked; describes the code before the block).** `eval_pipeline.py train` trained only on the frozen set's languages, minus every member by ID and by normalised text, and records `training.languages`.
- **Duplicates.** Records whose ID or normalised text is duplicated are not approved, so neither copy is ever selected. Leakage checks cover identical IDs and normalised text, not paraphrases.
- **Metrics.** Each run has accuracy, macro precision, macro recall and macro F1 (the primary metric), plus per-class precision, recall, F1 and support, and the confusion matrix. A macro value is `null` when any class's value is undefined, never averaged over a silent 0.
- **Warnings.** These cover a missing label ("do not compare models on this set"), labels or languages below 30 records, and empty language/label cells. They cover the set's languages only. `metrics_reliable` is false whenever there is a warning.
- **Run record.** `evaluation.json` adds `eval_set.split_id` (folder@manifest-hash), `eval_set.languages`, `seed`, `evaluation_date`, `primary_metric` and `metrics_reliable`, alongside the existing model name, config, hashes, dataset reference, counts, metrics and limitations.
- **Comparison.** `eval_pipeline.py compare --dataset DS.json --eval-set EVAL/manifest.json --runs RUN1 RUN2 ...` is read-only and prints JSON. It refuses runs on a different frozen set or dataset manifest, fewer than two runs, and the same run listed twice. Runs are listed in the order given, never ranked, and **no model is selected**: selection also weighs speed, size and reliability, and is a separate decision.

## Controlled train/validation mode (`train-validate`)

**Training is temporarily blocked because consumed evaluation records cannot yet be reliably excluded. Resolve the consumed-set safeguard before training.** This section describes how the mode worked and how `evaluate` checks its earlier runs. It is not a procedure.

**No production model is selected and nothing is deployed.** The first authorised real runs, the validation comparison and the one protected evaluation of the validation-selected candidate are recorded in `logs/v1_en_baseline_run_01.md`.

`eval_pipeline.py train` fits on the whole training pool, including the official validation part, and reports no validation metrics. `train-validate` fits on the official **train** part only. It uses the official **validation** part only to score and compare a fixed list of settings, and it never opens the protected **test** records.

**Candidates.** Both use the same TF-IDF features from `build_pipeline()`: character n-grams 2–5 (`char_wb`), sublinear TF and the shared preprocessing. TF-IDF settings are not searched.

| `--candidate` | Classifier | Fixed settings tried (`GRIDS` in `eval_pipeline.py`) |
|---|---|---|
| `tfidf_logreg` | `LogisticRegression(max_iter=1000, class_weight="balanced")`, the unchanged baseline | `C` = 0.25, 1.0, 4.0 |
| `tfidf_linearsvm` | `LinearSVC(class_weight="balanced", max_iter=10000, random_state=42)` | `C` = 0.1, 0.3, 1.0 |

`C=1.0` is each classifier's default setting. The grids are part of the code: no command-line option changes them, and changing them is a reviewed code change made before a run, never after looking at results.

**The Linear SVM has no probabilities.** `TfidfLinearSvm.predict()` refuses; `predict_labels()` returns labels only. Its provenance records `probability_outputs: false`. Only label metrics are computed for both candidates (accuracy, precision, recall, F1, confusion matrix); no log loss, ROC AUC or calibration is reported. The SVM is not registered in the production loader (`loader.MODEL_TYPES`), so it cannot be served.

**Running a job.** Not possible while training is blocked: `train-validate` refuses before reading anything, so there is no command to run.

**The split membership artifact.** Membership comes from a frozen, read-only file of IDs and hashes, `data/splits/split_v1_en_01.json`, made by `scripts/split_membership.py derive`. It holds:
- the train (764), validation (165) and test (165) `comment_id`s;
- the seed and ratios;
- the hashes of the canonical CSV, the dataset manifest, the frozen manifest and `eval_set.csv`;
- a schema version, an artifact ID, a timestamp, and a SHA-256 of its own content.

It holds no text, labels or personal information. `derive` is the only code that reads protected labels. It ran once, under the owner's authorisation (see `logs/v1_en_split_membership_01.md`). It reproduced the existing split and created no new one: it recomputed `split_dataset()` on both the canonical CSV and the working file's eligible pool, and required both results to agree and the test part to equal the frozen members exactly. `split_membership.py verify FILE` re-checks the trusted file hash, the schema, the integrity hash and the pinned hashes without reading any dataset row.

**Trusted artifacts only.** `split_membership.TRUSTED` pins, in reviewed source code, the file SHA-256 of every accepted artifact and its artifact ID (today only `split_v1_en_01`, `69045dc2…6cf5`). `load()` hashes the file's bytes and refuses any unpinned hash *before parsing*, then parses those same bytes. An edited artifact, even one whose content hash was recomputed, or a regenerated one has a different file hash and is refused. Accepting a new artifact is a reviewed code change.

**How the official split is enforced.** Before anything is fitted, the run refuses (exit 1, nothing written) unless all of these hold:
- the artifact's file hash is pinned in `split_membership.TRUSTED`, it passes its schema check, has no extra fields, and its content hash matches;
- the canonical CSV, the dataset manifest and the frozen manifest have the SHA-256 values the artifact pins. These are hashed only: the frozen manifest, which holds member labels, is never parsed, and `eval_set.csv` is neither opened nor hashed;
- the dataset manifest pins this frozen manifest and this canonical CSV, and reports no provenance problems;
- every canonical record is in exactly one part, and the loaded train and validation IDs equal the artifact's;
- train, validation and test share no `comment_id`, and train and validation share no normalised text. Disjointness by normalised text from the protected texts was checked at derivation time; the pinned canonical hash keeps it true.

There is no fallback split: any mismatch refuses.

**Bounded comparison.** Each setting is fitted on the train part, then scored on the validation part. The run keeps the setting with the highest validation macro F1; on a tie, the earliest setting in the grid wins. Every attempt is recorded with:
- its validation metrics: overall, mixed class and per language;
- separately, a labelled *training diagnostic* (accuracy and macro F1 on the records the model was fitted on), which is not validation performance.

The validation part is never fitted on. Validation metrics are optimistic, because the same records chose the setting, and they are not a protected test result.

**Provenance.** `training_provenance.json` sits next to `model.joblib` and `metadata.json` in the output folder. Its format, `centi-training-run/1` with `mode: "train-validate"`, is the same format `train` writes, so the separately authorised `evaluate` and the production loader's provenance check accept it unchanged. It holds:
- `run_id`, `created_utc` and `command`;
- `model`: candidate and name, the full vectorizer and classifier settings, the chosen setting, `probability_outputs`, `model_sha256` (hash of `model.joblib`), and `vectorizer_fingerprint_sha256` (hash of the fitted vectorizer's settings, vocabulary and IDF weights, which live inside `model.joblib`);
- `dataset`: the manifest hash, the canonical CSV path and hash, the working-file hash as the manifest pins it, and every pinned file with its hash;
- `eval_set`: identity metadata only, taken from the artifact. The frozen manifest is hashed, not parsed;
- `split`: the artifact's ID, `membership_artifact` (path, file SHA-256, artifact ID, schema version, content SHA-256), seed, ratios, languages, counts and the checks it passed;
- `training` and `validation`: rows, IDs, normalised-text hashes, label and language counts;
- `protected_test`: split ID and count only, plus six flags that must be `false`: `eval_set_csv_opened`, `eval_manifest_parsed`, `protected_text_loaded`, `protected_labels_loaded`, `test_rows_given_to_any_model` and `test_metrics_computed`;
- `search`: the grid, every attempt, the chosen index and the rule;
- `validation_metrics`, `environment` (Python, OS, CPU, RAM, package versions), `metric_limitations`, `data_use_notice` (not validated) and `not_performed`.

Before the output folder is published, the record is validated against the saved files. That reloads the model and checks its hash, the vectorizer fingerprint, the counts, that the parts don't overlap, the protected-test flags and the grid. If any check fails, nothing is written.

**`official_split()` is retired.** It refuses before reading, because every record of the split is consumed.

**Protected test isolation (as it was before retirement).** `official_split()` reads the canonical CSV with `split_membership.load_rows()`, which decodes the file into one buffer and then finds records by index scanning (RFC 4180 quoting). For each record only the `comment_id` is extracted. A protected record is skipped by moving the index past it: its text and label are never extracted as field values, stored, validated, hashed or returned. Only kept records are parsed by `csv.reader`. *Limit:* the protected rows' raw characters are in that file buffer, as with any reader of a shared file; the scanner passes over them to find quotes and line ends. The working file is not read. No test metric is computed, and nothing is tuned or selected on test data. Before retirement, tests (`backend/tests/test_train_validate.py` and `backend/tests/test_split_membership.py`, synthetic fixtures only) checked that:
- the vectorizer and classifier see exactly the train part, and scoring sees only the train and validation parts;
- the only frame built from the canonical CSV holds train and validation IDs;
- `eval_set.csv` is never opened or hashed, and the frozen manifest is hashed but never parsed;
- `split_dataset()`, `pandas.read_csv`, `eval_set.verify()`, `eligible_pool()`, the working-file loader and `evaluation_report()` are never called.

*Limitation.* Disjointness from protected texts by normalised text is checked at derivation and again by `evaluate` (for both the training and validation parts of a `train-validate` run), not inside `train-validate`.

**Protected evaluation boundary.** `evaluate` on a `train-validate` run additionally refuses unless no validation ID or normalised text is a frozen member, the saved provenance re-validates against the model, and the run's split artifact is trusted, unchanged and its test part equals the frozen members exactly.
- *Blocked:* new `train-validate` runs.
- *Permitted (each run authorised):* side-by-side reading of existing validation metrics, and one protected evaluation of a candidate selected on validation results.
- *Not permitted:* choosing a model, threshold or setting from test results, retraining after seeing them, or declaring a production model or deploying one. Each of these needs its own authorisation.

**The protected set `eval_v1_en_01` is consumed** (one evaluation of `tfidf_logreg`, 2026-11-21). It is never used again for tuning, selection, calibration or comparisons. The owner target is **validation accuracy ≥ 0.90** ([v1_en_acceptance_target.md](decisions/v1_en_acceptance_target.md)); a validation result is a development result, and confirming one independently needs a fresh evaluation set.

### Validation-only improvement tools

**Training is temporarily blocked because consumed evaluation records cannot yet be reliably excluded. Resolve the consumed-set safeguard before training.** `run_xlmr_train_validate.py`, the `experiments` and `calibrate` modes below, and `run_experiment_xlmr_470.py train` refuse before reading anything. `analyse`, `verify_backend_inference.py` and `run_experiment_xlmr_470.py check` are retired and refuse before reading: their records are consumed.

Historical description (none of these tools runs now). All read the official train and validation parts through `official_split()` (protected rows dropped by ID), refuse an existing output folder, and write IDs, labels, scores and aggregates only.
- `scripts/run_xlmr_train_validate.py` (**blocked**): XLM-R with `xlm_roberta.CONFIG` unchanged; epoch chosen on validation macro F1. Writes `model/`, `run_record.json`, `predictions_validation.csv`. No `training_provenance.json`, so `evaluate` refuses it and the loader treats it as research-only.
- `scripts/v1_en_improvement.py`, `experiments` mode (**blocked**): the fixed, pre-registered TF-IDF set (`EXPERIMENTS`; see `logs/v1_en_improvement_run_01.md`). No models are saved.
- `v1_en_improvement.py` analyse (**retired**) was an error analysis of `predictions_validation.csv` files by confusion pair and heuristic category (negation, contrast, length, emoji, irony markers). Categories are proxies; they never judge a human label.
- `scripts/v1_en_improvement.py`, `calibrate` mode (**blocked**): probability reliability of a saved `tfidf_logreg` (log loss, Brier, ECE, reliability table, confidence bands). Temperature scaling is fitted on 5-fold out-of-fold train probabilities; a sigmoid `CalibratedClassifierCV` is fitted on train. Both are scored on validation; the original model is not changed.
- `verify_backend_inference.py` (**retired**) was a technical check of loading, provenance, the prediction contract, invalid input, repeatability, latency, memory and `/api/classify` (invented fixture rows only). It registers nothing.

## Annotation eligibility and schema 2

Decision: [permission_workflow_removal.md](decisions/permission_workflow_removal.md) (2026-11-22). The earlier per-record gate is described in the [superseded decision](decisions/permission_owner_accepted_risk.md).

- **Schema.** `centi-annotation/2` is exactly the 17 columns of `ANNOTATION_COLUMNS`. `assess()` refuses any other column.
- **Eligibility.** A record is eligible when it is independently verified: `approved` by two independent annotators and passing every `assess()` check (privacy, provenance, duplicates, adjudication). `export_canonical()` is the single selection point for export, readiness, freeze and training. `independent_review.py promote` therefore makes the records it promotes eligible.
- **Disclosure.** `DATA_USE_NOTICE` is printed or recorded by export, readiness, manifests, freeze, train, evaluate and compare, and by every classification output (API, page, CSV column, `classify_csv.py` summary). For project data collected so far: *permission not obtained; used under the project owner's accepted risk for non-commercial education*. It is kept apart from `warnings`, so it does not change `metrics_reliable`, and nothing validates or branches on it.
- **Withdrawal.** Set `review_status` to `rejected` in a new numbered copy.

| Historical input | What the active tools do |
|---|---|
| Schema 1 annotation file | Read only by the duplicate screens (audit and fresh-batch references), the provenance trace and worksheet `compare`. Every other annotation tool refuses it |
| Format 1 dataset manifest | Not usable. Once the registry is activated, `verify` gives an integrity check of its listed files only, and `snapshot --previous` accepts it only if it holds no consumed record. `official_split()` is retired |
| Format 1 frozen set | `verify`, `evaluate`, `train`, `check` and `compare` refuse it |
| Consumed record | Refuses the whole input at preparation, export, readiness, snapshot, freeze, verify, evaluate and compare, by ID, exact text or normalized text. All of these refuse if the pinned [consumed-record registry](decisions/consumed_registry.md) is missing or does not match its pin |

## Fresh-evaluation tooling (P11, P12; written and tested on synthetic data only, 2026-11-23)

None of these has been run on real data or a real model. The scoring route that will use them is a **proposed** design, not built: [v1_en_scoring_route_design.md](evaluation/v1_en_scoring_route_design.md).

- **Registry builder (`scripts/build_consumed_registry.py`).** The one-time, local-only Phase 2 builder of the consumed-record registry. The owner runs it outside any AI session; registry v1 was built, verified, pinned and activated on owner authorization (2026-11-25). Its sources are fixed in its `SOURCES` table: the 46 approved inventory sources (inventory ID, path, expected count or `unknown`, and a hash labelled `recorded` or `session`; `eval_set.csv`, B6, is covered through B1). All 46 are required. A missing, repeated or unexpected ID, or a path, count, label or hash that differs from the table, is refused before any file is read, and an unlabelled hash is refused. Each source's hash is checked before parsing, and a mismatch names its kind (a session-only hash is never a historical baseline). An unknown expected count stays `null` in the companion, beside the observed `records`; a source with no rows is always refused. It reads only `comment_id` and `text` from each listed source, and only `original_text_sha256` from the owner-approved redaction logs in its fixed `REDACTION_LOGS` list (P1, P2, P4; not a command-line option). It checks each log's raw-byte SHA-256 against its approved value before parsing it, and refuses a missing, mismatched or empty log and a list that repeats an ID, path or hash. It refuses `eval_set.csv`, files or columns named like a split, missing columns, empty IDs or text, and a record count or SHA-256 that differs from the expected one. The output must be `data/consumed/consumed_registry_v<N>.json`, whose bytes are exactly `consumed_registry.canonical_bytes()` and which the guard's own parser accepts. It first writes the companion build record `docs/provenance/consumed_registry_v<N>.build.json` (counts, repository-relative paths and file hashes only; the only build file committed), then the registry. It refuses if either file exists or either folder is missing; it never overwrites or deletes a file, never creates a folder and never edits `PINS`. If the registry write fails, the incomplete companion is left in place with a message; it must not be committed or pinned. It prints only counts, the separate hash counts (from source text, from redaction logs, in both), the registry's SHA-256 and the companion's path. The same inputs, date and decision name give a byte-identical file. Usage: `python scripts/build_consumed_registry.py --version N --date YYYY-MM-DD --decision NAME --source ID PATH RECORDS|unknown recorded:SHA256|session:SHA256 [--source ..., one for each of the 46] --output data/consumed/consumed_registry_vN.json`. Reproducibility rebuild (Phase 2 step 5): the same command with `--output NEW_REGISTRY_PATH --companion-output NEW_COMPANION_PATH`; both must be inside the repository, different, fresh and in folders that already exist. The paths go only into that rebuild's companion, never the registry, so identical inputs give a byte-identical registry; `--verify` still reads only the default paths. Refusals print `REFUSED: <reason>` and exit 1. Before pinning, `python scripts/build_consumed_registry.py --verify --version N` checks the companion against the registry, the approved log list, the `SOURCES` table and the committed, unchanged builder, read-only. The companion's builder hash must equal the current builder's or an entry in the fixed `ACCEPTED_BUILDERS` list (commit `4473f84`, the v1 builder), which Git must confirm as an ancestor of `HEAD` holding that exact builder blob; any Git failure means not ready. It prints `READY FOR PINNING` (exit 0) or `NOT READY FOR PINNING: <reason>` (exit 1). See [consumed_registry.md](decisions/consumed_registry.md), Phase 2 step 5a.
- **Pre-registered evaluation metrics (`backend/app/services/evaluation.py`).** New functions for the future pre-registered evaluation path; `compute_metrics` and the train-validate output are unchanged.
  - `preregistered_rule_verdicts` checks W1 (accuracy ≥ 0.90), W2 (recall ≥ 0.85 for every class) and W3 (mixed recall ≥ 0.85 and mixed precision ≥ 0.80) on point estimates. It names every missed rule, and an undefined value counts as a miss. W5 is measured separately.
  - `wilson_intervals` gives Wilson 95% intervals for accuracy and per-class recall and precision. They are descriptive only.
  - `calibration_metrics` gives ECE (10 equal-width bins of the top-class score, `[i/10, (i+1)/10)` with 1.0 in the last bin), multiclass log loss, multiclass Brier and the reliability table, which also serves as accuracy by confidence band. These are descriptive only: scores are uncalibrated model scores, with no calibrator or threshold. Input must be n × 4 in the order positive, negative, neutral, mixed, with each row summing to 1.
  - `per_source_counts` gives record counts per `source_decision_record_id`, and per source and label.
- **W5 CPU benchmark (`scripts/benchmark_w5.py`).** Measures one saved model against the W5 limits: single-comment p95 ≤ 500 ms, 1,000-comment batch ≤ 300 s, load ≤ 60 s, peak memory ≤ 2.5 GB, model files ≤ 1.5 GB (1 GB = 10^9 bytes).
  - It does 3 runs, CPU only, each in a fresh process, and loads the model through `loader.load_model` (`--research` for a checkpoint without production provenance).
  - Input is synthetic English text cut to exactly 128 tokens with the model's own tokenizer (TF-IDF: 128 words). It reads no project data, and the report holds only a hash of the input.
  - For every measure it reports each run, the median and the worst run, each with pass or fail. There is no overall verdict, because the pre-registration file decides which statistic counts.
  - It refuses an existing output file, a missing or invalid model folder, any path under `data/`, and output inside the model folder.
  - Usage: `python scripts/benchmark_w5.py --model-type xlmr --model-dir DIR --output OUT.json [--research]`.

## Limitations

- **The consumed-record guard covers this repository's workflows only.** Direct scikit-learn, PyTorch, pandas or metric calls cannot be controlled, and training provenance cannot reveal records it omits.

- **No production model is installed or selected.** `backend/trained_models/` is empty. The TF-IDF candidate `tfidf_logreg_tv_v1_en_01` loads as `ready` (valid production provenance) but its validation accuracy of 0.8303 misses the 0.90 validation-accuracy target; separately, its one protected-test evaluation scored 0.8364, and that test set is now consumed. The XLM-R candidate `xlmr_tv_v1_en_01` (epoch 8) has no production provenance, so it loads only as `research_only`; its validation accuracy of 0.9152 meets the 0.90 target but is optimistic, because the same validation set selected epoch 8. Neither is installed. The M9–M11 research models above are older research-only models. They were trained on 196 single-annotator, non-approved records and tested on 30, so their figures are indicative only. The 16-row smoke file must not be used for training.
- `train_baseline.py` is blocked; it trained on the whole file and was not connected to the frozen evaluation set. `evaluate_baseline.py` is retired and refuses to run. Use `eval_pipeline.py` for frozen-set evaluations.
- The leakage check finds identical texts only (ignoring case, spacing and Unicode form), not near-duplicates or paraphrases.
- No production settings have been chosen. M11 compared a few TF-IDF settings on the validation part as research only.
- Saved models use joblib (pickle). Load them only from trusted local folders. A SHA-256 hash and a scikit-learn version check reject modified or incompatible files.
- Cells starting with `=`, `+`, `-` or `@` are exported as written (original text is preserved). Spreadsheet programs may treat them as formulas.
- The whole file is read into memory (50 MB limit).
- **Web app: `/api/classify-text` has no request-body size cap of its own.** Only the shared `Content-Length` check (about 51 MB) applies; a request without a `Content-Length` header (chunked) is not covered by that early check, and the body is read and parsed before the 5,000-character check. The app listens on `127.0.0.1` only, so only a process or page on this computer could send such a request. Because the application is intended for loopback-only use, the practical concern is excessive memory use from a large request body.
- **Web app: CSV processing is synchronous and holds the one classification lock.** While a file runs, every other classification request (a single comment or a second file) gets `409 busy`. Roughly 18 minutes for a 5,000-record file is an estimate derived from a code comment, not a measurement. What happens to a running job when the browser stops waiting is not established.
- **Web app: some error responses lack the security headers.** Confirmed in the code: the guard's early `403 forbidden_origin` and `413 too_large` responses omit `Content-Security-Policy` and `X-Content-Type-Options`. The generic `500 internal_error` also omits them, because Starlette serves that handler outside the app's middleware; this is derived from the framework's design and has not been verified at runtime. These bodies are JSON only.
