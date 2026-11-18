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
- **`classify_csv.py` exit codes:**
  - `0`: at least one record was classified. This includes runs where some rows failed (invalid input or `prediction failed`); check `processing_error` in the summary.
  - `1`: the model could not be loaded, returned a different number of predictions than inputs, or the written output failed reconciliation.
  - `2`: input or file problem (missing, unreadable or malformed CSV, missing columns, output file already exists).
  - `3`: the output CSV and summary were written, but no record was classified (every row invalid, or every prediction failed), so automation does not report the run as a success.
- **Language handling:** only the `language` column is checked; the language is not detected from the text. Codes must be exactly `en`, `hi`, `es` or `ru` (`EN` or ` en` count as unsupported). Rows with an unsupported language are exported unclassified.
- **Uncertain results:** there is no uncertainty threshold, and none is invented. Every prediction keeps its label, and the model's probability is exported in `confidence` so low-confidence rows can be filtered. For the breakdown, `flagged` is the uncertain or rejected state.

### Verifying input/output reconciliation

After writing, `process_csv` reads the output file back and checks that its `comment_id` list equals the input records, in order. If not, it raises an error. The summary printed by `classify_csv.py` holds only counts:

- `rows` = number of input records = number of output rows
- `classified + invalid = rows`
- sum of `breakdown_status` counts = `classified`
- sum of `processing_error` counts = `invalid`

To check by hand: the output has the same number of data rows as the input, and its first columns are the input columns with unchanged values.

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
- **Fixed provenance**: `source_category` `Twitter/X`, `collection_method` `user-provided CSV import`, `permission_status` `granted`. `anonymized` is `no`, because nobody has checked the text for personal details yet (many comments contain @mentions).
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
- `split_dataset` and `evaluate_baseline.py` refuse data that fails validation.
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
- **Training readiness**: judged on exactly the records `export_annotations.py` would export (add `--include-single-reviewed` to count single-reviewed records, as the export flag does). It applies the existing safeguards unchanged: no unresolved cross-file duplicates, at least `MIN_TRAINING_ROWS` (400) records, the combined records pass the validator, `split_dataset` succeeds, and `assess_adequacy` passes. It also lists every label or language with fewer than about 200 eligible records, the number needed for 30 of them to fall in the 15% test part, and every language × label combination with no eligible record.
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

Both models have been trained and compared on real data, as **research only**. The historical results are under `artifacts/experiments/` (Git-ignored, never overwritten). [experiments.md](experiments.md) explains how to reproduce them.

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
- `scripts/eval_set.py`: freezes an evaluation set from canonically eligible records only, verifies it (including leakage against a training file), and evaluates predictions on it. `evaluate` requires the model's training CSV (`--train`), so leakage is always checked. It refuses to freeze while the readiness audit reports blockers, which is the case today.

## Evaluation pipeline (M14)

`scripts/eval_pipeline.py` (`check`, `train [--model-type tfidf|xlmr]`, `evaluate`) connects the dataset manifest, the frozen evaluation set and both models. XLM-R is in `backend/app/models/xlm_roberta.py`, which has the same interface as `TfidfBaseline` and hash-checks every saved file. Every command refuses unless:
- the dataset manifest matches its files and has no provenance problems;
- the frozen set is canonical, unchanged and still eligible.

`train` excludes every frozen member by ID and by normalised text, and records hashes-only provenance. `evaluate` refuses models without that provenance, models trained against another set, and models with leaked or changed files. It writes a run record with the model, set and dataset hashes, the counts and the metrics. Full procedure: [annotation_workflow.md](annotation_workflow.md), section 24.

The pipeline is tested with synthetic fixtures only. No canonical frozen set exists yet, so it refuses every real run and **no real evaluation has been performed**. Reviewing all 252 active records would still not allow a valid set: more data must be collected. The table of protected and legacy workflows, and the numbers behind that, are in section 24.

## Limitations

- **No model is ready for production.** The only real-data models are the M9–M11 research models above. They were trained on 196 single-annotator, non-approved records and tested on 30, so their figures are indicative only. The 16-row smoke file must not be used for training.
- `train_baseline.py` still trains on the whole file, and `evaluate_baseline.py` uses its own split. Neither is connected to the frozen evaluation set. Use `eval_pipeline.py` for frozen-set evaluations.
- The leakage check finds identical texts only (ignoring case, spacing and Unicode form), not near-duplicates or paraphrases.
- No production settings have been chosen. M11 compared a few TF-IDF settings on the validation part as research only.
- Saved models use joblib (pickle). Load them only from trusted local folders. A SHA-256 hash and a scikit-learn version check reject modified or incompatible files.
- Cells starting with `=`, `+`, `-` or `@` are exported as written (original text is preserved). Spreadsheet programs may treat them as formulas.
- The whole file is read into memory (50 MB limit).
