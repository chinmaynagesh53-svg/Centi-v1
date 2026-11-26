# Research experiments M9–M11: retired

**These experiments and their M12 artifact check are retired. Do not try to reproduce them: all four scripts
refuse every run before reading data or writing output.** For current work use `scripts/eval_pipeline.py`, as
described in [annotation_workflow.md](annotation_workflow.md). No fresh independent evaluation set exists yet, so
no independent evaluation is possible. The rest of this page records how the historical experiments worked.

M9, M10 and M11 are **immutable historical baselines**:
- `artifacts/experiments/m9_single_review_196/`
- `artifacts/experiments/m10_error_analysis/`
- `artifacts/experiments/m11_tfidf_investigation/`

Before retirement, every experiment script refused to write into these folders, even to add a new file. It
also refused to overwrite any existing output file.

All outputs stay under `artifacts/`, which git ignores. They contain IDs and aggregate numbers only, but the
trained models hold fragments of real comments, so keep them local.

## What each script needed before retirement

| Step | Script | Read | Trained | Time (4-thread CPU) |
|---|---|---|---|---|
| M9 | `scripts/run_experiment_m9.py` | source CSVs | TF-IDF, then XLM-R | about 25 min |
| M10 | `scripts/run_error_analysis_m10.py` | historical M9 | 3 × (TF-IDF + XLM-R) in `seeds` | about 70 min |
| M11 | `scripts/run_tfidf_investigation_m11.py` | historical M9 and M10 | TF-IDF only | about 2 min |
| M12 check | `scripts/check_model_artifacts.py` | historical M9, M10 and M11 | nothing | a few min |

Historical prerequisites (not setup instructions):
- `.venv` with the pinned packages: Python 3.14, scikit-learn 1.9.1, torch 2.15 (CPU) and transformers 5.23.
- Unchanged source files: `data/annotations/twitter_x_196_batch.csv` and the frozen
  `data/annotations/working/review_01_duplicates_resolved.csv` (never edited; see
  [annotation_workflow.md](annotation_workflow.md), section 20). The scripts guard them differently:
  - **M9** records both files' sha256 in `training_config.json` but does not compare hashes. Instead
    `build_dataset()` checks the content: 260 working rows with unique IDs, the 196 batch rows with text and
    language identical to the batch file, `label_1` by `reviewer_1` with no second review or adjudication, the
    8 rejected pilot duplicates, and that the combined data passes the validator.
  - **M10** does not hash the sources. It hashes every file in the historical M9 folder before and after its
    report and stops if any changed. Its `seeds` stage reruns M9's stages, so M9's content checks apply.
  - **M11** compares both files with the sha256 values in M9's `training_config.json`, at the start and again
    at the end. It also hashes the M9 and M10 folders before and after.
  - **M12 check** rebuilds the dataset through M9's `build_dataset()`, so it applies the same content checks.
    It hashes all three historical folders before and after, and each saved TF-IDF model is hash-checked when
    it loads.
- All of these checks raise `IntegrityError` explicitly, so they still run under `python -O`.
- `FacebookAI/xlm-roberta-base` at revision `e73636d4…` already in `.cache/huggingface`. The scripts run
  offline and never download it.
- At least 5 GB of free RAM plus page file before XLM-R training. Otherwise M9 records `not_trained` and stops.
- About 1.1 GB of disk per XLM-R run.

Historical order:
- M9's stages ran `tfidf`, then `xlmr`, then `report`. Each stage read the split manifest the first one
  wrote.
- M10 and M11 analysed the **historical** M9 and M10 folders. That is what the recorded results were computed
  from, so they could not be pointed at a reproduced M9.

What applied, before retirement, when comparing a reproduction with the historical results:
- **TF-IDF** is deterministic. Its predictions must match exactly; M11 and the M12 check both verify this.
- **XLM-R** is seeded, but CPU kernels and thread counts can change results slightly, so a retrained model
  can differ by a few predictions.
- **Saved XLM-R models** reproduce their saved predictions exactly when reloaded; the M12 check verifies this.
- **A reproduced M9, M10 or M11** will have a different `script_sha256` from the historical one. The scripts
  were changed in M12 to record settings more accurately. Later, their `assert` checks were replaced by
  explicit `require()` checks that `python -O` cannot disable. The training and analysis behaviour did not
  change.

## What the result files record

From M12 onwards, a new run records these settings. The historical files predate these fields.

| Field | File | Meaning |
|---|---|---|
| `config` | both result files | The settings the experiment chose, as before |
| `settings.configured` / `settings.defaulted` | `result_tfidf_logreg.json` | Pipeline parameters set in code vs left at the scikit-learn default. For example, `C=1.0` is a default, not a choice. |
| `executed` | both result files | What actually happened: vocabulary size, LR iterations and convergence, epochs run, total and warmup steps, torch threads, label order |
| `fixed_in_code` | `result_xlm_roberta.json` | Training details not in `config`: AdamW, gradient clipping at 1.0, evaluation batch size 16, padding and truncation |
| `seeds` | both result files | The split seed and, for XLM-R, the training seed. M10 sets them with `m9.SPLIT_SEED` and `m9.TRAIN_SEED`. |

### Known issue in the historical files (not edited)

The historical files record XLM-R's `learning_rate` as `0.0`. The value actually used was `3e-5`, as in
`XLMR_CFG` in `scripts/run_experiment_m9.py`. This affects:
- `m9_single_review_196/training_config.json`
- `m9_single_review_196/result_xlm_roberta.json`
- the M10 seed runs' `result_xlm_roberta.json` files

The cause was `_round()` in `scripts/evaluate_baseline.py`, which rounded every float to 4 decimals. It now
keeps 4 significant digits for values below 0.001. Values of 0.001 and above are formatted exactly as
before.
