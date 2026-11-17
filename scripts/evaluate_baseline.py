"""Train the TF-IDF + Logistic Regression baseline on a training split and evaluate it.

Usage:
    python scripts/evaluate_baseline.py path/to/labelled.csv artifacts/evaluations/tfidf_logreg_run1

Splits the dataset 70/15/15 (stratified by label, seeded), trains on the training split only,
reports validation metrics and the final held-out test metrics. The output folder must not
exist yet; it receives evaluation.json, evaluation.md, split_assignments.csv and model/.
Reports contain counts and metrics only, never comment text.

Exit codes: 0 = report written, 1 = refused (data invalid, too small, cannot split, folder exists),
2 = the file could not be read.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.models.tfidf_baseline import MODEL_NAME, TfidfBaseline  # noqa: E402
from backend.app.services.evaluation import (  # noqa: E402
    DEFAULT_RATIOS, DEFAULT_SEED, MIN_EVAL_PER_LABEL, MIN_EVAL_PER_LANGUAGE, SPLITS,
    SplitError, assess_adequacy, distributions, evaluate_predictions, split_dataset,
)
from scripts.validate_dataset import (  # noqa: E402
    MIN_TRAINING_ROWS, SENTIMENT_LABELS, SUPPORTED_LANGUAGES, DatasetReadError, load_dataset, validate,
)

SMOKE_FILE = ROOT / "data" / "samples" / "smoke_test.csv"
PIPELINE_TEST = "pipeline_test_only"
ADEQUATE = "meets_minimum_size_heuristics"
LIMITATIONS = [
    "No hyperparameters were tuned; validation metrics are reported for later configuration decisions.",
    "The test split was used once, for the final evaluation only.",
    "Leakage checks cover identical comment IDs and identical text (ignoring case/whitespace), "
    "not near-duplicates or paraphrases.",
    "Splits are stratified by sentiment; within each label, languages are spread proportionally "
    "across splits (approximately, not exactly).",
    "Metrics describe this dataset only; they do not prove performance on other data.",
    "Overall four-class metrics say nothing about mixed-sentiment breakdown quality.",
]


class EvaluationRefused(Exception):
    """The evaluation was not run; the message explains why."""


def _round(value):
    """4 decimals for report numbers; tiny non-zero floats (e.g. a 3e-5 learning rate) keep 4 significant
    digits instead of collapsing to 0.0. Values >= 0.001 are formatted exactly as before."""
    if isinstance(value, float):
        if value == 0 or abs(value) >= 1e-3 or value != value:  # value != value: NaN
            return round(value, 4)
        return float(f"{value:.4g}")
    if isinstance(value, dict):
        return {k: _round(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):  # tuples become lists, as they do in JSON
        return [_round(v) for v in value]
    return value


def run_evaluation(csv_path: Path, output_dir: Path, seed: int = DEFAULT_SEED,
                   allow_small: bool = False) -> dict:
    """Run split -> train -> evaluate -> write reports. Returns the JSON report."""
    csv_path, output_dir = Path(csv_path), Path(output_dir)
    if csv_path.resolve() == SMOKE_FILE.resolve():
        raise EvaluationRefused("data/samples/smoke_test.csv is a smoke-test file and is never used for "
                                "training or evaluation")
    if output_dir.exists():
        raise EvaluationRefused(f"Output folder already exists: {output_dir}; choose a new one")
    started = time.perf_counter()

    df = load_dataset(csv_path)  # DatasetReadError propagates
    errors, validation_warnings = validate(df)
    if errors:
        raise EvaluationRefused("Dataset failed validation: " + "; ".join(errors))
    if len(df) < MIN_TRAINING_ROWS and not allow_small:
        raise EvaluationRefused(f"Only {len(df)} rows (< {MIN_TRAINING_ROWS}); this looks like a smoke-test "
                                "set. Use --allow-small only to test the pipeline.")
    try:
        split = split_dataset(df, seed=seed)
    except SplitError as exc:
        raise EvaluationRefused(str(exc)) from None

    status_reasons = assess_adequacy(df, split)
    if len(df) < MIN_TRAINING_ROWS:
        status_reasons.insert(0, f"only {len(df)} rows (< {MIN_TRAINING_ROWS}); run with --allow-small")
    status = PIPELINE_TEST if status_reasons else ADEQUATE

    parts = {name: df[split == name] for name in SPLITS}
    t0 = time.perf_counter()
    model = TfidfBaseline.train(parts["train"])
    timing = {"train": time.perf_counter() - t0}
    results = {}
    for name in ("validation", "test"):
        t0 = time.perf_counter()
        predictions = [p.label for p in model.predict(parts[name]["text"].tolist())]
        timing[f"predict_{name}"] = time.perf_counter() - t0
        results[name] = evaluate_predictions(parts[name], predictions)

    params = model.pipeline.get_params()
    report = {
        "report_version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": status,
        "status_reasons": status_reasons,
        "dataset": {
            "file": str(csv_path),
            "sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
            "rows": len(df),
            "validation": {"passed": True, "warnings": validation_warnings},
        },
        "split": {
            "seed": seed,
            "ratios": DEFAULT_RATIOS,
            "method": "stratified by sentiment label, languages spread proportionally within each label; "
                      "records ordered by comment_id, then shuffled with the seed",
            "leakage_check": "passed: no comment_id or identical text appears in two splits",
            "distributions": distributions(df, split),
        },
        "model": {
            "name": MODEL_NAME,
            "trained_on": "train split only",
            "config": {k: params[k] for k in ("tfidf__analyzer", "tfidf__ngram_range", "tfidf__sublinear_tf",
                                              "clf__C", "clf__class_weight", "clf__max_iter")},
            "artifact": "model/",
        },
        "validation_metrics": {"role": "validation (for configuration decisions; not the final result)",
                               **results["validation"]},
        "test_metrics": {"role": "final held-out test evaluation", **results["test"]},
        "thresholds": {"note": "rules of thumb, not statistical standards", "min_rows": MIN_TRAINING_ROWS,
                       "min_eval_per_label": MIN_EVAL_PER_LABEL, "min_eval_per_language": MIN_EVAL_PER_LANGUAGE},
        "limitations": LIMITATIONS,
    }

    timing["total"] = time.perf_counter() - started
    report["timing_seconds"] = timing
    report = _round(report)
    markdown = render_markdown(report)

    # Write into a hidden staging folder and rename it at the end, so a failed run never
    # leaves a folder that looks like a complete evaluation.
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = output_dir.parent / f".{output_dir.name}.incomplete-{os.getpid()}"
    staging.mkdir()
    try:
        model.save(staging / "model", training_rows=len(parts["train"]))
        df[["comment_id", "language", "sentiment"]].assign(split=split).to_csv(
            staging / "split_assignments.csv", index=False, encoding="utf-8")
        with open(staging / "evaluation.json", "x", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        with open(staging / "evaluation.md", "x", encoding="utf-8") as f:
            f.write(markdown)
        staging.rename(output_dir)  # fails instead of overwriting if output_dir appeared meanwhile
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)  # only the staging folder this run created
        raise
    return report


def _fmt(value) -> str:
    return "undefined" if value is None else f"{value:.4f}" if isinstance(value, float) else str(value)


def _metrics_md(m: dict) -> list[str]:
    o = m["overall"]
    lines = [f"Records: {o['records']} · Accuracy: {_fmt(o['accuracy'])} · Macro F1: {_fmt(o['macro_f1'])} "
             f"· Weighted F1: {_fmt(o['weighted_f1'])}", "",
             "| Label | Precision | Recall | F1 | Support | Predicted |", "|---|---|---|---|---|---|"]
    for label, c in o["per_class"].items():
        lines.append(f"| {label} | {_fmt(c['precision'])} | {_fmt(c['recall'])} | {_fmt(c['f1'])} "
                     f"| {c['support']} | {c['predicted']} |")
    cm = o["confusion_matrix"]
    lines += ["", "Confusion matrix (rows = true label, columns = predicted label):", "",
              "| true \\ predicted | " + " | ".join(cm["labels"]) + " |", "|---" * (len(cm["labels"]) + 1) + "|"]
    for label, row in zip(cm["labels"], cm["rows_true_columns_predicted"]):
        lines.append(f"| {label} | " + " | ".join(str(v) for v in row) + " |")
    mixed = m["mixed"]
    lines += ["", f"Mixed class: precision {_fmt(mixed['precision'])}, recall {_fmt(mixed['recall'])}, "
              f"F1 {_fmt(mixed['f1'])} (support {mixed['support']})", "",
              "Per language:", "", "| Language | Records | Accuracy | Macro F1 | Mixed F1 |", "|---|---|---|---|---|"]
    for lang, lm in m["per_language"].items():
        if lm is None:
            lines.append(f"| {lang} | 0 | no records | no records | no records |")
        else:
            lines.append(f"| {lang} | {lm['records']} | {_fmt(lm['accuracy'])} | {_fmt(lm['macro_f1'])} "
                         f"| {_fmt(lm['per_class']['mixed']['f1'])} |")
    undefined = o["undefined"] + [f"{lang}: {u}" for lang, lm in m["per_language"].items() if lm
                                  for u in lm["undefined"]]
    if undefined:
        lines += ["", "Undefined metrics:", ""] + [f"- {u}" for u in undefined]
    return lines


def render_markdown(r: dict) -> str:
    banner = ("**PIPELINE TEST ONLY: these numbers are not a meaningful evaluation.**"
              if r["status"] == PIPELINE_TEST else
              "Held-out data meets the minimum size heuristics. Judge the results against the limitations below.")
    d = r["split"]["distributions"]
    lines = [f"# Evaluation report: {r['model']['name']}", "", banner, ""]
    if r["status_reasons"]:
        lines += ["Reasons:", ""] + [f"- {x}" for x in r["status_reasons"]] + [""]
    lines += [
        "## Dataset", "",
        f"- File: `{r['dataset']['file']}` (SHA-256 `{r['dataset']['sha256'][:16]}…`)",
        f"- Rows: {r['dataset']['rows']}",
        f"- Validation: passed with {len(r['dataset']['validation']['warnings'])} warning(s)",
    ] + [f"  - {w}" for w in r["dataset"]["validation"]["warnings"]] + [
        "", "## Split", "",
        f"- Seed: {r['split']['seed']}; ratios: " + ", ".join(f"{k} {v:.0%}" for k, v in r["split"]["ratios"].items()),
        f"- Method: {r['split']['method']}",
        f"- Leakage check: {r['split']['leakage_check']}", "",
        "| Split | Rows | " + " | ".join(SENTIMENT_LABELS + SUPPORTED_LANGUAGES) + " |",
        "|---" * (2 + len(SENTIMENT_LABELS) + len(SUPPORTED_LANGUAGES)) + "|",
    ]
    for name, dist in d.items():
        counts = list(dist["sentiment"].values()) + list(dist["language"].values())
        lines.append(f"| {name} | {dist['rows']} | " + " | ".join(str(c) for c in counts) + " |")
    lines += ["", "## Model", "", f"- {r['model']['name']}, trained on the {r['model']['trained_on']}",
              f"- Configuration: `{json.dumps(r['model']['config'])}`", f"- Saved in `{r['model']['artifact']}`",
              "", "## Validation metrics (not the final result)", ""]
    lines += _metrics_md(r["validation_metrics"])
    lines += ["", "## Final held-out test evaluation", ""]
    lines += _metrics_md(r["test_metrics"])
    lines += ["", "## Timing (seconds)", ""] + [f"- {k}: {v}" for k, v in r["timing_seconds"].items()]
    lines += ["", "## Limitations", ""] + [f"- {x}" for x in r["limitations"]]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Train on a training split and evaluate the TF-IDF baseline.")
    parser.add_argument("csv_path", type=Path, help="labelled CSV: comment_id,text,language,sentiment")
    parser.add_argument("output_dir", type=Path, help="new folder for the reports and model (must not exist)")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help=f"split seed (default {DEFAULT_SEED})")
    parser.add_argument("--allow-small", action="store_true",
                        help=f"run with fewer than {MIN_TRAINING_ROWS} rows (pipeline testing only)")
    args = parser.parse_args(argv)
    try:
        report = run_evaluation(args.csv_path, args.output_dir, seed=args.seed, allow_small=args.allow_small)
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except (EvaluationRefused, ValueError, FileExistsError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    test = report["test_metrics"]["overall"]
    print(f"Status: {report['status']}")
    print(f"Test accuracy {_fmt(test['accuracy'])}, macro F1 {_fmt(test['macro_f1'])} "
          f"on {test['records']} held-out records")
    print(f"Reports written to {args.output_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
