# Centi V1 — Backend (Milestone 2)

Workflow: **CSV input → validation → overall classification → mixed breakdown (only for `mixed`) → classified CSV export.** Everything runs locally. No external APIs.

## Layout

| Path | Responsibility |
|---|---|
| `backend/app/schemas/sentiment.py` | Label sets, `Prediction`, `BreakdownPortion`, `BreakdownResult`, export column list |
| `backend/app/models/base.py` | `SentimentClassifier` interface (`predict(texts) -> list[Prediction]`) |
| `backend/app/models/tfidf_baseline.py` | Model A: TF-IDF (character n-grams) + Logistic Regression: train, predict, save, load |
| `backend/app/services/ingestion.py` | Load input CSV, check each row, assign IDs when absent |
| `backend/app/services/mixed_breakdown.py` | Breakdown interface and strict validation of extracted portions |
| `backend/app/services/csv_pipeline.py` | Runs the workflow end to end, and exports |
| `scripts/train_baseline.py` | Command line: train and save the baseline |
| `scripts/classify_csv.py` | Command line: classify a CSV with a saved model |

The services work without an HTTP server. `backend/app/api/` is still empty: FastAPI is not installed, and adding it needs approval.

## Commands (run from `D:\Centi-v1`)

```text
# 1. Validate a labelled dataset
.venv\Scripts\python.exe scripts\validate_dataset.py path\to\labelled.csv

# 2. Train the baseline (refuses < 400 rows unless --allow-small, which is for pipeline testing only)
.venv\Scripts\python.exe scripts\train_baseline.py path\to\labelled.csv backend\trained_models\tfidf_logreg_v1

# 3. Classify a CSV
.venv\Scripts\python.exe scripts\classify_csv.py input.csv output.csv --model-dir backend\trained_models\tfidf_logreg_v1

# Tests
.venv\Scripts\python.exe -m unittest discover backend/tests
```

## Input CSV

- Required columns: `text` (or another name given with `--text-column`) and `language` (`en`, `hi`, `es`, `ru`).
- `comment_id` is optional. If the column is missing, IDs `row_<CSV line number>` are assigned. They stay the same for the same file.
- Other columns (for example `sentiment`) are kept unchanged.
- Whole-file errors stop processing: not `.csv`, over 50 MB, missing, empty, not UTF-8, malformed, missing required columns, or the input already has an output column name.
- Row errors never drop the row. Possible row errors: missing or duplicate `comment_id`, empty text, missing or unsupported language. Such a row is exported with `processing_error` set and no prediction.

## Output CSV schema

The output contains all original columns, in their original order and with their values unchanged. The columns below follow them. The file is UTF-8 with a BOM, so Excel shows Hindi and Russian correctly. Existing files are never overwritten.

| Column | Content |
|---|---|
| `overall_sentiment` | `positive` / `negative` / `neutral` / `mixed`. Empty for invalid rows. |
| `confidence` | Model probability of the chosen label (4 decimals). |
| `breakdown_status` | `not_applicable` (not mixed), `ok`, `unavailable` (no extractor configured), `flagged` (extraction rejected). |
| `sentiment_breakdown` | JSON list `[{"text": "...", "sentiment": "positive"}, ...]`, only when status is `ok`. Otherwise empty. |
| `breakdown_note` | Why a breakdown is unavailable or flagged. |
| `processing_error` | Why a row was not classified. Empty for valid rows. |

## Mixed breakdown: current status

Only the **interface and its checks are implemented**. There is **no local extractor yet**, so every mixed comment is exported with `breakdown_status = unavailable` and an empty breakdown. Nothing is guessed or produced by sentence splitting.

When an extractor is plugged in, any object with `extract(text) -> [{"text", "sentiment"}, ...]` works. The checks require all of the following, otherwise the result is `flagged` and no portions are exported:

- each portion is exact text from the original comment
- portions appear in order and do not overlap
- labels are only `positive`, `negative` or `neutral`
- at least one positive and one negative portion

A real extractor needs a span-annotated dataset: mixed comments with exact positive, negative and neutral spans in all four languages. It also needs a local span-tagging model, for example token classification on XLM-RoBERTa.

## Limitations

- No trained model exists. The repository has only the 16-row smoke file, and that file must not be used for training. No accuracy figures exist.
- Training uses the whole file. Held-out splits, evaluation reports and the XLM-RoBERTa comparison are still to do.
- Saved models use joblib (pickle). Load them only from trusted local folders. A SHA-256 hash and a scikit-learn version check reject modified or incompatible files.
- Cells starting with `=`, `+`, `-` or `@` are exported as written (original text is preserved). Spreadsheet programs may treat them as formulas.
- The whole file is read into memory (50 MB limit).
