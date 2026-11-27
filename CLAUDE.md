# Centi V1 — Claude Code Project Instructions

## 1. Project Overview

Centi V1 is a multilingual sentiment-classification system designed to classify comments from uploaded CSV files.

The initial workflow is:

**CSV Upload → Sentiment Classification → Mixed Sentiment Breakdown (when applicable) → Classified CSV Export**

The primary objective is to build a reliable, accurate, reproducible sentiment-classification system.

Prioritize correctness, data integrity, model evaluation, and maintainability over unnecessary features.

## 2. Core Classification Requirements

Centi V1 must classify each complete comment into exactly one of four mutually exclusive sentiment categories:

- `positive`
- `negative`
- `neutral`
- `mixed`

### Sentiment definitions

**Positive**
- The comment expresses a favourable opinion, satisfaction, appreciation, or positive experience.

**Negative**
- The comment expresses an unfavourable opinion, dissatisfaction, criticism, or negative experience.

**Neutral**
- The comment is primarily factual, informational, or does not express a meaningful positive or negative opinion.

**Mixed**
- The same comment contains meaningful positive and negative opinions.

A comment must receive one overall sentiment classification. Never split one original comment into multiple comment records.

## 3. Mixed Sentiment Breakdown — Required Feature

Whenever the overall classifier outputs `mixed`, Centi must perform an additional breakdown of that comment.

The purpose is to identify the exact positive and negative portions of the original comment and assign a sentiment label to each extracted portion.

### Expected behaviour

1. First classify the entire comment.
2. If its overall sentiment is `mixed`, trigger the mixed-sentiment breakdown.
3. Extract the original positive and negative statements or text spans.
4. Assign an individual sentiment label to each extracted portion.
5. Include neutral portions only when a genuinely neutral statement is present.
6. If the overall sentiment is not `mixed`, do not run the breakdown.

### Example

Original comment:

"The product quality is excellent, but delivery was extremely late."

Expected structured result:

```json
{
  "overall_sentiment": "mixed",
  "sentiment_breakdown": [
    {
      "text": "The product quality is excellent",
      "sentiment": "positive"
    },
    {
      "text": "delivery was extremely late",
      "sentiment": "negative"
    }
  ]
}
```

### Additional example

Original comment:

"The product looks beautiful, delivery was delayed, and the package arrived yesterday."

Expected breakdown:

- "The product looks beautiful" — `positive`
- "delivery was delayed" — `negative`
- "the package arrived yesterday" — `neutral`

### Strict rules

- Preserve the complete original comment exactly as provided.
- Extract actual text from the original comment. Do not rewrite, summarize, or invent statements.
- Every extracted portion must have its own sentiment label.
- Use only `positive`, `negative`, and `neutral` for individual portions.
- Include neutral portions only when applicable.
- Do not force a neutral portion into every breakdown.
- Do not create separate comment records for extracted portions.
- Do not run this breakdown for comments classified as `positive`, `negative`, or `neutral`.
- If the extraction is uncertain, incomplete, or ambiguous, flag the result rather than inventing text or sentiment.
- Preserve the original comment ID so every extracted portion can be traced to its source.

### Important architectural distinction

Overall sentiment classification and mixed-sentiment breakdown are two separate operations.

The four-class overall sentiment classifier remains unchanged.

The mixed breakdown is an additional processing capability triggered only by an overall `mixed` prediction.

Evaluate the breakdown separately for extraction accuracy, sentiment-label accuracy, and coverage.

Do not silently treat the breakdown as another overall classification category.

## 4. Supported Languages

Initial language support:

- English (`en`)
- Hindi (`hi`)
- Spanish (`es`)
- Russian (`ru`)

Preserve the original language and text.

Evaluate classification performance separately for each language. Do not assume equal performance across languages.

The mixed-sentiment breakdown must also preserve the original language and extract text without translating it.

## 5. Model Comparison — Mandatory

Centi V1 must compare two approaches for overall four-class sentiment classification.

### Model A: TF-IDF + Logistic Regression

Use:
- TF-IDF text vectorization.
- Logistic Regression.
- Four-class classification.

### Model B: XLM-RoBERTa

Base model:

`FacebookAI/xlm-roberta-base`

Use:
- XLM-RoBERTa.
- A four-class classification head.
- Fine-tuning on the labelled dataset.

### Fair comparison requirements

Both models must:

- Use the same labelled dataset.
- Use the same training and held-out test split.
- Follow consistent evaluation procedures.
- Predict the same four overall sentiment labels.

Compare:

- Accuracy.
- Per-class precision.
- Per-class recall.
- Per-class F1-score.
- Macro F1-score.
- Confusion matrices.
- Mixed-class performance.
- Per-language performance.
- Inference speed.
- Model size and resource usage.
- Operational reliability.

Do not select a model based on accuracy alone.

Keep both trained model artifacts and their evaluation reports for reproducibility.

Production inference must use one selected overall sentiment model, not both models simultaneously.

Do not automatically switch models for individual comments or CSV uploads.

### Mixed breakdown evaluation

Evaluate the mixed-sentiment breakdown separately from the four-class model comparison.

Measure:
- Correct extraction of positive portions.
- Correct extraction of negative portions.
- Correct extraction of neutral portions when present.
- Extraction completeness.
- Incorrect or invented text.
- Individual portion sentiment-label accuracy.

Do not claim that overall classification metrics prove that mixed breakdown is accurate.

## 6. Dataset Requirements

The canonical dataset CSV schema is:

`comment_id,text,language,sentiment`

Requirements:

- Every comment must have a unique ID.
- Text must not be empty.
- Language must use supported language codes.
- Sentiment must use one of the four permitted labels.
- Preserve original comment text.
- Avoid duplicate records.
- Ensure adequate representation of all four sentiment categories.
- Include multilingual examples.
- Include genuine mixed-sentiment examples.

The dataset must include mixed comments with:
- Positive and negative portions.
- Positive, negative, and neutral portions where applicable.
- Different sentence structures and writing styles.
- Different supported languages.

Create and maintain a dataset-labeling guide to ensure consistent annotations.

Do not use a tiny smoke-test dataset as a training or evaluation dataset.

## 7. Dataset Validation

Provide a dataset validation script that checks:

- Required columns.
- Missing values.
- Empty comments.
- Invalid language codes.
- Invalid sentiment labels.
- Duplicate IDs.
- Duplicate text.
- Class distribution.
- Language distribution.

Report potential class imbalance before model training.

## 8. Project Architecture

Follow the existing project directory structure. Do not recreate or unnecessarily reorganize it.

```text
D:\Centi-v1\
├── .cache\
├── .venv\
├── artifacts\
├── backend\
│   ├── app\
│   │   ├── api\
│   │   ├── models\
│   │   ├── schemas\
│   │   └── services\
│   ├── tests\
│   └── trained_models\
├── data\
│   └── samples\
├── docs\
├── logs\
├── models\
├── scripts\
├── .gitignore
├── CLAUDE.md
└── README.md
```

Keep responsibilities separated:

- `api`: API endpoints and request handling.
- `models`: model loading and prediction interfaces.
- `schemas`: validation and structured data definitions.
- `services`: classification, mixed breakdown, CSV processing, and related business logic.
- `tests`: automated tests.
- `trained_models`: production-ready trained model artifacts.
- `data`: datasets and samples.
- `docs`: documentation and evaluation reports.
- `scripts`: validation, training, evaluation, and utility scripts.
- `artifacts`: generated reports and outputs.

Do not move or rename existing directories without a clear technical reason and approval.

## 9. CSV Processing Requirements

The initial user workflow is CSV-based.

The system must:

1. Accept a CSV file.
2. Validate its structure and content.
3. Identify the comment-text column.
4. Preserve original records and fields.
5. Classify every valid comment exactly once.
6. Trigger mixed breakdown only for overall `mixed` predictions.
7. Preserve the association between extracted portions and the original comment.
8. Export the classified results.

The output must retain the original comment and include its overall sentiment.

For mixed comments, also include the structured breakdown.

Do not create multiple overall sentiment records for one comment.

Handle malformed rows and processing errors safely and transparently.

## 10. Privacy and Security

Privacy is a strict project requirement.

- Real customer data must never be sent to OpenRouter or external model providers.
- Only synthetic/demo text may be sent to OpenRouter, and only when explicitly approved.
- Prefer local model inference.
- Never expose API keys, passwords, tokens, or environment variables.
- Never commit real customer datasets, secrets, model weights, caches, or virtual environments.
- Validate CSV input.
- Handle errors without exposing sensitive data in logs.
- Data use: data-use permission is not a workflow feature. No permission status, verification, approval or eligibility check is required, and none is a prerequisite for any work on this project or for any dataset (see dataset eligibility below). Do not add a permission field or a substitute for one. This grants no permission: for project data collected so far, permission was not obtained, and it is used under the project owner's accepted risk for non-commercial education. Disclose this in every output that uses that data, never describe the data as permitted, and do not redistribute it or models trained on it. Privacy, provenance, duplicate, two-annotator and evaluation safeguards are unchanged. See `docs/decisions/permission_workflow_removal.md`.
- Dataset eligibility (all datasets, training and evaluation, existing and future; project-wide policy of 2026-11-27): dataset permission, licence verification, copyright clearance and redistribution permission are not eligibility requirements. Unresolved questions about them never block acquisition, screening, staging, annotation, evaluation or project completion, and no owner assessment or approval of them is required. A source's usage terms may be recorded in its source decision record as provenance where known; this is optional, never an assessment or gate, and never a claim of permission. None of this claims that any dataset is legally cleared, licensed or redistributable; the disclosure and the no-redistribution rule above still apply. The per-record `source_decision_record_id` is a provenance link, not a permission field or a substitute for one. Outputs built on an evaluation source keep the line "Usage terms recorded in <source record ID>; this is not a claim of permission." where the tools print it. Provenance, integrity, duplicate, language, date, privacy, AI-exposure, annotation and evaluation safeguards are unchanged. See `docs/decisions/dataset_permission_not_eligibility_gate.md`, which supersedes the usage-terms exception in `docs/decisions/v1_en_evaluation_sources_revision.md`.

If the current implementation cannot safely process real data locally, refuse the operation rather than sending the data externally.

## 11. Supabase Integration

An existing Supabase project and schema are available.

Reuse the existing database where appropriate. Do not create duplicate tables unnecessarily.

Existing relevant tables include:

- `ingestion_jobs`
- `social_items`
- `analysis_runs`
- `model_versions`
- `analysis_run_models`

Before modifying or connecting to the database:

- Inspect the existing schema.
- Inspect relevant RLS policies.
- Understand the existing relationships.
- Check whether the required functionality is already supported.

Do not execute database writes, migrations, schema changes, or rollbacks without explicit user approval.

Do not modify the old Supabase project directory.

## 12. Development Rules

- Work only inside `D:\Centi-v1`.
- Inspect existing files before editing them.
- Do not overwrite existing work without checking its purpose.
- Prefer small, coherent, production-quality implementations.
- Use real executable code, not pseudocode.
- Validate inputs and outputs.
- Add automated tests for important functionality.
- Keep the implementation modular and maintainable.
- Explain technical decisions in clear, nontechnical language.
- Do not introduce unrelated features.
- Do not install unnecessary dependencies.
- Do not perform destructive operations without explicit approval.

### Testing expectations

Test at least:

- All four overall sentiment labels.
- Mixed comments with positive and negative portions.
- Mixed comments with positive, negative, and neutral portions.
- Mixed comments without neutral portions.
- Comments with multiple positive or negative portions.
- Ambiguous mixed comments.
- Non-mixed comments to confirm that breakdown is not triggered.
- Multilingual mixed comments.
- Preservation of the original text and comment ID.
- CSV export correctness.

## 13. Explicitly Out of Scope for Initial V1

Do not independently add:

- Aspect-level sentiment analysis for all comments.
- Sentence-level sentiment extraction for non-mixed comments.
- Emotion detection.
- Topic extraction or clustering.
- Semantic search.
- AI agents or orchestration.
- Forecasting.
- Automated recommendations.
- Unrelated dashboard features.

The only additional text-level breakdown approved for V1 is the mixed-sentiment breakdown described in Section 3.

Do not expand the scope without discussing it with the user first.

## 14. Git and Change Management

- Do not commit or push changes without explicit approval.
- Do not delete existing branches, tags, backups, or Git history.
- Do not reset or rewrite Git history.
- Do not perform destructive Git operations.
- Keep changes limited to the approved task.

## 15. Mandatory Context Management — `/compact`

After completing every user-provided implementation prompt:

1. Finish the requested work.
2. Run the relevant tests and validations.
3. Report what was implemented.
4. List the files created or modified.
5. Report test results and any remaining issues.
6. Clearly mention anything that requires user approval.
7. Execute the Claude Code slash command:

`/compact`

This is a mandatory Claude Code context-management step after every completed user prompt.

Do not execute `/compact` before the requested work, tests, and final report are complete.

`/compact` is a Claude Code slash command, not a PowerShell command.

## 16. Primary Development Priority

Centi V1 must prioritize:

1. Reliable four-class overall sentiment classification.
2. Fair comparison of TF-IDF + Logistic Regression and XLM-RoBERTa.
3. Accurate mixed-sentiment breakdown when the overall label is `mixed`.
4. Multilingual performance evaluation.
5. Reliable CSV processing and export.
6. Privacy, data integrity, and reproducibility.

Build only what is required to achieve these objectives reliably.
