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
| `backend/app/services/evaluation.py` | Train/validation/test split, leakage check, metrics, data-size check |
| `scripts/train_baseline.py` | Command line: train and save the baseline |
| `scripts/evaluate_baseline.py` | Command line: split, train on the training part, evaluate, write reports |
| `scripts/classify_csv.py` | Command line: classify a CSV with a saved model |
| `backend/app/services/annotation.py` | Annotation working file: review states, quality checks, progress counts, canonical export |
| `scripts/annotation_progress.py` | Command line: annotation progress report (counts only, no text) |
| `scripts/export_annotations.py` | Command line: export approved annotations to `comment_id,text,language,sentiment` |
| `docs/templates/annotation_template.csv` | Header-only annotation template (see [annotation_workflow.md](annotation_workflow.md)) |

The services work without an HTTP server. `backend/app/api/` is still empty: FastAPI is not installed, and adding it needs approval.

## Commands (run from `D:\Centi-v1`)

```text
# 1. Validate a labelled dataset
.venv\Scripts\python.exe scripts\validate_dataset.py path\to\labelled.csv

# 2. Train the baseline (refuses < 400 rows unless --allow-small, which is for pipeline testing only)
.venv\Scripts\python.exe scripts\train_baseline.py path\to\labelled.csv backend\trained_models\tfidf_logreg_v1

# 2b. Evaluate the baseline (split, train on 70%, test on held-out 15%); the output folder must be new
.venv\Scripts\python.exe scripts\evaluate_baseline.py path\to\labelled.csv artifacts\evaluations\tfidf_logreg_run1 --seed 42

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

## Evaluation (Milestone 3)

`scripts/evaluate_baseline.py` answers one question: how well does the baseline label comments it has never seen?

### What it does, step by step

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

## Limitations

- No real model has been trained or evaluated. The repository has only the 16-row smoke file, and that file must not be used for training. No accuracy figures exist. The evaluation pipeline has only been tested on synthetic, template-made data.
- `train_baseline.py` still trains on the whole file. Use `evaluate_baseline.py` for anything you want to measure. The XLM-RoBERTa comparison is still to do.
- The leakage check finds identical texts only (ignoring case, spacing and Unicode form), not near-duplicates or paraphrases.
- No settings are tuned on the validation part yet.
- Saved models use joblib (pickle). Load them only from trusted local folders. A SHA-256 hash and a scikit-learn version check reject modified or incompatible files.
- Cells starting with `=`, `+`, `-` or `@` are exported as written (original text is preserved). Spreadsheet programs may treat them as formulas.
- The whole file is read into memory (50 MB limit).
