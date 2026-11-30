# Centi V1

Centi V1 is a multilingual sentiment classification system that classifies comments into four overall sentiment categories.

## Sentiment Categories

- Positive
- Negative
- Neutral
- Mixed

A mixed label represents a comment containing meaningful positive and negative opinions.

## Initial Project Scope

The initial version focuses on:

1. CSV file ingestion.
2. One overall sentiment classification per comment.
3. Four-class sentiment prediction.
4. CSV export of classified results.
5. Model training and evaluation.

## Model Comparison

Two approaches will be evaluated:

### Model 1: Traditional Machine Learning
- TF-IDF text vectorization
- Logistic Regression classifier

### Model 2: Transformer-based Deep Learning
- XLM-RoBERTa
- Four-class classification head
- Fine-tuning for sentiment classification

Both models will be evaluated using the same labelled dataset and held-out test split.

## Initial Language Scope

- English
- Hindi
- Spanish
- Russian

Performance will be evaluated separately across languages. **The web application currently supports English only;** Hindi, Spanish and Russian remain in the project scope.

## Technology Stack

- Python
- Pandas
- Scikit-learn
- PyTorch
- Hugging Face Transformers

## Web Application

A local web interface (classify one comment, or upload a CSV, view results and download the classified CSV) runs on this computer only. It currently runs the XLM-RoBERTa epoch 8 candidate in research mode:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-app.txt
.venv\Scripts\python.exe scripts\serve_app.py --model-type xlmr --model-dir artifacts\evaluations\xlmr_tv_v1_en_01\model --research
```

`--research` is required because this candidate has no production provenance; every result is marked research only (not production). No production model is installed (see Project Status). Then open http://127.0.0.1:8000. See [docs/app_user_guide.md](docs/app_user_guide.md).

The application is English-only: CSV rows whose `language` column is not `en` are kept and marked `unsupported language`, but not classified. The declared language is trusted: Centi V1 does no automatic language detection, single comments are not language-checked, and a mixed-language comment declared as English may be processed. Automatic language detection may be considered in a future version. Limits: one comment up to 5,000 characters; a CSV file up to 50 MB and 5,000 records; one classification at a time.

## Project Status

In development. **No production model is installed or selected**: `backend/trained_models/` is empty, so without a model folder the web application reports the model as unavailable and keeps classification switched off. Started with `--research` on the XLM-RoBERTa candidate below, it classifies, and every result is marked research only.

- English TF-IDF + Logistic Regression candidate `tfidf_logreg_tv_v1_en_01`: loads as `ready` (valid production provenance), but its validation accuracy of 0.8303 misses the 0.90 validation-accuracy target. Separately, its one protected-test evaluation scored 0.8364; that test set is now consumed. Not installed.
- English XLM-RoBERTa candidate `xlmr_tv_v1_en_01` (epoch 8): loads only as `research_only` (no production provenance). Its validation accuracy of 0.9152 meets the 0.90 target, but it is optimistic: the same validation set selected epoch 8, so it is not an independent estimate. Its independent P5 evaluation (2026-11-29) did not meet its target, so it is not independently validated or selected; the web application serves it only as a provisional candidate and says so on every page and single-comment result. Not installed.
- The mixed-sentiment breakdown extractor is not built (the app reports the breakdown as unavailable), and Supabase is not connected. Both are out of scope for now.
- The web application is localhost-only, with no login and no database.
- The registry guard and builder are implemented and pass synthetic tests. Registry v1 was built and verified by the owner, then pinned and activated on owner authorization (2026-11-25). Training stays blocked.
- Every classification output (API responses, the page, the classified CSV's `data_use_notice` column and the command-line summary) carries the data-use notice: for project data collected so far, permission was not obtained; it is used under the project owner's accepted risk for non-commercial education. Do not redistribute the data or models trained on it.

## Privacy

Real customer data must not be sent to external model providers. Dataset files, model weights, credentials and local environments are excluded from the Git repository.
