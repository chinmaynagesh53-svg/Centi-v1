"""M13 EXPERIMENT: stratified 5-fold cross-validation of TF-IDF + LogReg and XLM-RoBERTa on the canonical
eligible English records of one dataset manifest (dataset_review_22.json: 101 records).

EXPERIMENTAL ONLY. This is not a protected evaluation: no evaluation set is frozen, the readiness audit
says NOT READY, and nothing here can establish production readiness or select a model. The official
path (eval_set.py freeze -> eval_pipeline.py) and its thresholds are untouched and still refuse.

RETIRED: every stage refuses before reading, fitting, scoring or writing. The rest describes what it did.

Safeguards: the dataset manifest must still match every file and record (dataset_manifest.verify) with no
provenance problems; the pool is export_canonical() unchanged (two annotators, approved, every check
passed), English only, and must hold exactly EXPECTED_RECORDS records. The recorded run used a format 1
manifest, which is historical and refused here. Every fold is checked
with find_leakage (comment_id and normalised text) and each model is fitted on its training fold only.
No model, checkpoint or training_provenance.json is written, so eval_pipeline.py can never evaluate
these runs.

Metrics, all on the pooled out-of-fold predictions (every record scored once by a model that never saw it)
unless stated: macro F1 (primary), per-class precision/recall/F1, confusion matrix, balanced accuracy,
log loss, multiclass Brier, one-vs-rest PR-AUC, reliability bins with ECE, risk-coverage with AURC, and
per-fold macro F1 with its spread. Definitions are in METRIC_DEFINITIONS and in every report. Scores are
the models' raw outputs: nothing is calibrated, thresholded or tuned, and undefined or thin metrics are
reported as such (null plus a reason), never as 0. Outputs: IDs, counts and metrics only, never comment text. Exit: 0 ok, 1 refused, 2 unreadable.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import platform
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import average_precision_score
from sklearn.model_selection import StratifiedKFold

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.models import tfidf_baseline as tf, xlm_roberta as xr  # noqa: E402
from backend.app.services.annotation import DATA_USE_NOTICE  # noqa: E402
from backend.app.services.evaluation import MIN_EVAL_PER_LABEL, evaluate_predictions, find_leakage  # noqa: E402
from scripts import dataset_manifest as dm, eval_set as es  # noqa: E402
from scripts.evaluate_baseline import _metrics_md, _round  # noqa: E402
from scripts.run_experiment_m9 import wilson  # noqa: E402
from scripts.validate_dataset import SENTIMENT_LABELS, DatasetReadError  # noqa: E402

OUTPUT_ROOT = ROOT / "artifacts" / "experiments"
DEFAULT_DATASET = ROOT / "data" / "manifests" / "dataset_review_22.json"
LANGUAGES = ["en"]
EXPECTED_RECORDS = 101  # the eligible English pool of dataset_review_22; anything else is refused
N_FOLDS = 5  # mixed has 12 records: 5 folds is the most that keeps 2-3 mixed in every test fold
TFIDF_SEEDS = [42, 1, 2]  # fold-assignment seeds (LogReg itself is deterministic)
XLMR_SEEDS = [42]  # fold seed and training seed; one run because each fit takes ~10-15 min on CPU
FORMAT = "centi-experiment-m13/1"
NOTICE = ("EXPERIMENTAL - NOT A PROTECTED EVALUATION. No frozen evaluation set was used, the readiness audit "
          "is not passed, and these results cannot establish production readiness or support model selection.")


CV_RETIRED = ("The M13 cross-validation path is retired because consumed evaluation records cannot be reliably "
              "excluded. Do not use it for training or evaluation.")


class Refused(Exception):
    """The experiment did not run; the message says why."""


def load(dataset: Path) -> dict:
    """Verify the dataset manifest, then return the eligible English pool and its disclosures. Raises Refused."""
    raise Refused(CV_RETIRED)
    try:
        ds = json.loads(Path(dataset).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise Refused(f"dataset manifest unreadable: {dataset}: {exc}") from None
    if not isinstance(ds, dict) or ds.get("format") != dm.FORMAT:
        raise Refused(f"{dataset} is not a dataset manifest")
    try:
        problems = dm.verify(ds)
        working = Path(next(f["path"] for f in ds["files"] if f["role"] == "working"))
        provenance = ds["provenance_problems"]
    except (KeyError, TypeError, StopIteration):
        raise Refused(f"dataset manifest is incomplete or corrupted: {dataset}") from None
    if problems:
        raise Refused("the dataset changed since its manifest: " + "; ".join(problems))
    if provenance:
        raise Refused(f"dataset provenance is insufficient: {provenance}")
    work = dm._working(working)
    pool = es.eligible_pool(work, include_single=False)  # canonical: never single-reviewed records
    pool = (pool[pool["language"].isin(LANGUAGES)].sort_values("comment_id").reset_index(drop=True))
    if len(pool) != EXPECTED_RECORDS:
        raise Refused(f"{len(pool)} eligible {LANGUAGES} records, expected exactly {EXPECTED_RECORDS}; "
                      "the data is not the one this experiment was designed for")
    preview = es.preview(work, False, LANGUAGES)  # the readiness audit freeze would apply (read-only)
    keys = "\n".join(f"{i}:{dm.text_sha256(t)}" for i, t in zip(pool["comment_id"], pool["text"]))
    return {"pool": pool,
            "readiness": {"ready": preview["ready"], "blockers": preview["blockers"]},
            "dataset": {"manifest": str(dataset), "manifest_sha256": dm.file_sha256(Path(dataset)),
                        "version": ds.get("version"), "working_file": str(working),
                        "working_sha256": next(f["sha256"] for f in ds["files"] if f["role"] == "working"),
                        "pool_sha256": hashlib.sha256(keys.encode("utf-8")).hexdigest()}}


def folds(pool: pd.DataFrame, seed: int) -> pd.Series:
    """Fold number (0..N_FOLDS-1) per record, stratified by label; each record is in exactly one test fold."""
    raise Refused(CV_RETIRED)
    fold = pd.Series(-1, index=pool.index, name="fold")
    skf = StratifiedKFold(n_splits=N_FOLDS, shuffle=True, random_state=seed)
    for k, (_, test_idx) in enumerate(skf.split(pool, pool["sentiment"])):
        fold.iloc[test_idx] = k
    return fold


def fold_parts(pool: pd.DataFrame, fold: pd.Series, k: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(train, test) for fold k, refusing any ID or normalised-text overlap or a training label gap."""
    raise Refused(CV_RETIRED)
    split = fold.map(lambda f: "test" if f == k else "train")
    if leaks := find_leakage(pool, split):
        raise Refused(f"fold {k} leaks between train and test: " + "; ".join(leaks))
    train, test = pool[split == "train"], pool[split == "test"]
    if missing := [lb for lb in SENTIMENT_LABELS if lb not in set(train["sentiment"])]:
        raise Refused(f"fold {k} training part has no {missing} records")
    return train.reset_index(drop=True), test


def cross_validate(pool: pd.DataFrame, seed: int, fit) -> tuple[pd.DataFrame, list[dict]]:
    """Out-of-fold predictions (one per record) and per-fold metrics. fit(train_df) -> model with predict()."""
    raise Refused(CV_RETIRED)
    fold, preds, per_fold = folds(pool, seed), [], []
    for k in range(N_FOLDS):
        train, test = fold_parts(pool, fold, k)
        t0 = time.perf_counter()
        model = fit(train)
        train_s = time.perf_counter() - t0
        t0 = time.perf_counter()
        out_k = model.predict(test["text"].tolist())
        infer_s = time.perf_counter() - t0
        p = [x.label for x in out_k]
        proba = check_proba(pd.DataFrame([x.probabilities for x in out_k], index=test.index), k)
        about = getattr(model, "info", {}).get("training", {})
        del model
        gc.collect()  # XLM-R: free the fold's model before the next fit
        m = evaluate_predictions(test, p)["overall"]
        per_fold.append({"fold": k, "train_records": len(train), "test_records": len(test),
                         "test_mixed": int((test["sentiment"] == "mixed").sum()), "accuracy": m["accuracy"],
                         "macro_f1": m["macro_f1"], "train_seconds": train_s, "inference_seconds": infer_s,
                         **({"best_epoch": about["best_epoch"]} if "best_epoch" in about else {})})
        preds.append(test[["comment_id", "language", "sentiment"]].assign(
            fold=k, predicted=p, **{f"p_{lb}": proba[lb] for lb in SENTIMENT_LABELS}))
        print(f"seed {seed} fold {k}: {len(train)} train / {len(test)} test, macro F1 {m['macro_f1']}", flush=True)
    out = pd.concat(preds).sort_values("comment_id").reset_index(drop=True)
    if len(out) != len(pool) or not out["comment_id"].is_unique:  # every record scored exactly once
        raise Refused("out-of-fold predictions do not cover every record exactly once")
    return out, per_fold


def check_proba(proba: pd.DataFrame, k: int) -> pd.DataFrame:
    """The model's four class scores per record; refuse missing labels, NaN, values outside [0, 1] or rows not
    summing to 1 (a broken score would silently distort every probability metric)."""
    if sorted(proba.columns) != sorted(SENTIMENT_LABELS):
        raise Refused(f"fold {k}: model scores cover {sorted(proba.columns)}, not the four labels")
    v = proba[SENTIMENT_LABELS].to_numpy(dtype=float)
    if np.isnan(v).any() or (v < 0).any() or (v > 1).any() or (np.abs(v.sum(1) - 1) > 1e-4).any():
        raise Refused(f"fold {k}: model scores are not valid probability vectors")
    return proba[SENTIMENT_LABELS]


METRIC_DEFINITIONS = {
    "macro_f1": "PRIMARY comparison metric: unweighted mean of the four per-class F1 scores (undefined if any is).",
    "balanced_accuracy": "Mean of the four per-class recalls; undefined (null) if a class has no true records.",
    "log_loss": "Mean over records of -ln(score given to the true class); natural log; a true-class score below "
                "1e-15 is raised to 1e-15 so one confident error gives at most 34.5, not infinity. Uniform guessing (0.25 each) scores ln 4 = 1.386. Lower is better.",
    "brier": "Multiclass Brier: mean over records of sum over the 4 classes of (score_k - y_k)^2, y_k = 1 for the "
             "true class else 0. Range 0 (perfect) to 2; uniform guessing scores 0.75. Lower is better.",
    "pr_auc": "Per class, one-vs-rest average precision (scikit-learn average_precision_score) of that class's "
              "score. Defined only when the class has at least one true and one other record. Chance level is "
              "the class prevalence, shown beside it.",
    "reliability": "Top-label confidence (highest of the four scores) in 10 equal-width bins [0,0.1), ..., "
                   "[0.9,1.0]; per bin: records, mean confidence, accuracy, gap (accuracy - confidence).",
    "ece": "Expected Calibration Error = sum over non-empty bins of (bin records / all records) * |accuracy - mean "
           "confidence|. Limitations: depends on the binning; only describes the top label; biased upward and "
           "very noisy with few records per bin; a low ECE on 101 records is not evidence of calibration.",
    "risk_coverage": "Records sorted by top-label confidence (ties by comment_id); at each coverage the most "
                     "confident share is kept and risk = error rate among them. AURC = mean risk over every "
                     "coverage from 1 record to all. Descriptive only: no threshold is chosen from it.",
}
N_BINS = 10
LOG_LOSS_FLOOR = 1e-15  # a true-class score of 0 counts as 1e-15 (loss 34.5) instead of infinity
SPARSE_BIN = 10  # fewer records than this in a bin: its accuracy is marked unreliable
COVERAGES = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]


def probability_metrics(preds: pd.DataFrame) -> dict:
    """Log loss, Brier, one-vs-rest PR-AUC, reliability bins with ECE, and risk-coverage, from stored scores.
    Nothing is fitted, calibrated or thresholded here."""
    y = preds["sentiment"].to_numpy()
    p = preds[[f"p_{lb}" for lb in SENTIMENT_LABELS]].to_numpy(dtype=float)
    onehot = (y[:, None] == np.array(SENTIMENT_LABELS)).astype(float)
    n = len(y)
    pr_auc = {}
    for j, lb in enumerate(SENTIMENT_LABELS):
        pos = int(onehot[:, j].sum())
        entry = {"positives": pos, "prevalence": pos / n if n else None}
        if pos in (0, n):
            pr_auc[lb] = entry | {"value": None, "status": "undefined: needs at least one true and one other record"}
        else:
            pr_auc[lb] = entry | {"value": float(average_precision_score(onehot[:, j], p[:, j])),
                                  "status": f"unreliable: {pos} true records (< {MIN_EVAL_PER_LABEL})"
                                  if pos < MIN_EVAL_PER_LABEL else "ok"}
    conf = p.max(1)
    correct = preds["predicted"].to_numpy() == y
    which = np.digitize(conf, np.linspace(0, 1, N_BINS + 1)[1:-1])  # bin i = [i/10, (i+1)/10); 1.0 in the last
    bins, ece = [], 0.0
    for i in range(N_BINS):
        m = which == i
        k = int(m.sum())
        b = {"bin": [i / N_BINS, (i + 1) / N_BINS], "records": k, "mean_confidence": None, "accuracy": None,
             "gap": None, "status": "empty"}
        if k:
            acc, c = float(correct[m].mean()), float(conf[m].mean())
            b |= {"mean_confidence": c, "accuracy": acc, "gap": acc - c,
                  "status": f"unreliable: {k} records (< {SPARSE_BIN})" if k < SPARSE_BIN else "ok"}
            ece += k / n * abs(acc - c)
        bins.append(b)
    order = np.lexsort((preds["comment_id"].to_numpy(), -conf))  # most confident first, ties by comment_id
    risk = np.cumsum(~correct[order]) / np.arange(1, n + 1)
    curve = []
    for cov in COVERAGES:
        kept = max(1, math.ceil(cov * n))
        curve.append({"coverage": cov, "records_kept": kept, "lowest_kept_confidence": float(conf[order][kept - 1]),
                      "risk": float(risk[kept - 1])})
    # computed directly: sklearn's log_loss assumes alphabetically ordered columns, ours follow SENTIMENT_LABELS
    true_score = np.clip((p * onehot).sum(1), LOG_LOSS_FLOOR, 1.0)
    return {"log_loss": float(-np.log(true_score).mean()),
            "brier": float(((p - onehot) ** 2).sum(1).mean()),
            "uniform_baselines": {"log_loss": math.log(4), "brier": 0.75},
            "pr_auc_one_vs_rest": pr_auc,
            "reliability": {"bins": bins, "ece": ece, "records": n},
            "risk_coverage": {"curve": curve, "aurc": float(risk.mean()), "error_rate_at_full_coverage": float(risk[-1])}}


def balanced_accuracy(overall: dict) -> dict:
    recalls = {lb: c["recall"] for lb, c in overall["per_class"].items()}
    if None in recalls.values():
        return {"value": None, "status": "undefined: a class has no true records"}
    return {"value": sum(recalls.values()) / len(recalls), "status": "ok"}


def reliability_flags(pooled: dict, prob: dict) -> list[str]:
    """Every metric too thin to trust, named explicitly (never silently zeroed)."""
    o = pooled["overall"]
    flags = [f"'{lb}' has {c['support']} true records (< {MIN_EVAL_PER_LABEL}): its precision, recall, F1, recall "
             "interval and PR-AUC are unreliable" for lb, c in o["per_class"].items() if c["support"] < MIN_EVAL_PER_LABEL]
    flags += [f"undefined: {u}" for u in o["undefined"]]
    flags += [f"PR-AUC {lb}: {e['status']}" for lb, e in prob["pr_auc_one_vs_rest"].items() if e["value"] is None]
    sparse = [b["bin"] for b in prob["reliability"]["bins"] if b["status"].startswith("unreliable")]
    if sparse:
        flags.append(f"{len(sparse)} reliability bin(s) hold fewer than {SPARSE_BIN} records; their accuracy and the "
                     "ECE are unreliable")
    flags.append(f"pooled scores come from {N_FOLDS} different fold models; pooled calibration and risk-coverage mix "
                 "their confidence scales")
    return flags


def summarise(preds: pd.DataFrame, per_fold: list[dict]) -> dict:
    """Pooled out-of-fold metrics, fold spread, probability and confidence metrics, 95% Wilson intervals."""
    raise Refused(CV_RETIRED)
    pooled = evaluate_predictions(preds, preds["predicted"].tolist())
    o = pooled["overall"]
    prob = probability_metrics(preds)
    f1s = [f["macro_f1"] for f in per_fold if f["macro_f1"] is not None]
    return {"pooled_out_of_fold": pooled,
            "balanced_accuracy": balanced_accuracy(o),
            "probability": prob,
            "reliability_flags": reliability_flags(pooled, prob),
            "per_fold": per_fold,
            "fold_macro_f1": {"mean": statistics.mean(f1s) if f1s else None,
                              "stdev": statistics.stdev(f1s) if len(f1s) > 1 else None,
                              "min": min(f1s, default=None), "max": max(f1s, default=None),
                              "undefined_folds": len(per_fold) - len(f1s)},
            "wilson_95": {"accuracy": wilson(round(o["accuracy"] * o["records"]), o["records"]),
                          "recall": {lb: wilson(round((c["recall"] or 0) * c["support"]), c["support"])
                                     for lb, c in o["per_class"].items()}}}


def mixed_note(pool: pd.DataFrame) -> str:
    n = int((pool["sentiment"] == "mixed").sum())
    return (f"The mixed class has only {n} records, about {n / N_FOLDS:.1f} per test fold. One mixed record moves "
            f"pooled mixed recall by {100 / n:.1f} points" if n else "The mixed class has no records") + (
            "; mixed precision, recall, F1 and PR-AUC here are close to anecdotal and their 95% intervals are very "
            "wide. Macro F1 and balanced accuracy give mixed a quarter of their weight, so a single mixed record "
            "moves them noticeably too. Overall four-class metrics say nothing about mixed-sentiment breakdown "
            "quality, which is evaluated separately.")


CONFIDENCE_NOTE = ("Confidence scores are the models' raw outputs (TF-IDF: LogisticRegression predict_proba; XLM-R: "
                   "softmax). They are NOT shown to be calibrated probabilities: nothing was calibrated, and the "
                   "reliability and ECE figures only describe them on this small data. No calibration, threshold, "
                   "abstention rule or hyperparameter was fitted or chosen using any test fold.")


def disclosures(info: dict) -> dict:
    return {"notice": NOTICE, "readiness": "READY" if info["readiness"]["ready"] else "NOT READY",
            "readiness_blockers": info["readiness"]["blockers"],
            "data_use_notice": DATA_USE_NOTICE, "mixed_uncertainty": mixed_note(info["pool"]),
            "confidence_scores": CONFIDENCE_NOTE,
            "not_for": ["production readiness", "model selection", "tuning settings for the official pipeline",
                        "comparison with a future frozen evaluation set (likely drawn from these same records)"]}


def check_out(out: Path) -> Path:
    """A folder named m13_* directly under artifacts/experiments/; never evaluations or trained_models."""
    try:
        resolved, root = Path(out).resolve(), OUTPUT_ROOT.resolve()
    except (OSError, RuntimeError, ValueError):
        raise Refused(f"output path cannot be resolved safely: {out}") from None
    if resolved.parent != root or not resolved.name.startswith("m13_"):
        raise Refused(f"output must be a folder named m13_* directly under {OUTPUT_ROOT}")
    if resolved.exists() and not resolved.is_dir():
        raise Refused(f"output exists and is not a folder: {out}")
    return resolved


def write_all(out: Path, files: dict[str, str]) -> None:
    """Create every file exclusively; refuse before writing anything if one already exists."""
    raise Refused(CV_RETIRED)
    if existing := [n for n in files if (out / n).exists()]:
        raise Refused(f"already exists, nothing written: {existing}; use a new m13_* folder")
    out.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        with open(out / name, "x", encoding="utf-8", newline="") as f:  # "x": never overwrite
            f.write(content)


def _json(obj) -> str:
    return json.dumps(_round(obj), indent=2, ensure_ascii=False) + "\n"


def _fit_tfidf(train: pd.DataFrame):
    raise Refused(CV_RETIRED)
    return tf.TfidfBaseline.train(train)


def _fit_xlmr(seed: int):
    raise Refused(CV_RETIRED)
    def fit(train: pd.DataFrame):
        try:
            return xr.XlmRoberta.train(train, dict(xr.CONFIG, seed=seed))
        except (ValueError, OSError) as exc:  # memory refusal, or base model missing from the local cache
            raise Refused(f"XLM-R not trained: {exc}") from None
    return fit


def run_model(name: str, dataset: Path, out: Path) -> list[str]:
    raise Refused(CV_RETIRED)
    seeds, fitter = (TFIDF_SEEDS, lambda s: _fit_tfidf) if name == "tfidf" else (XLMR_SEEDS, _fit_xlmr)
    out = check_out(out)
    targets = [f"{p}_{name}_seed{s}.{e}" for s in seeds for p, e in (("predictions", "csv"), ("result", "json"))]
    if existing := [t for t in targets if (out / t).exists()]:  # before a long run, not after
        raise Refused(f"already exists, nothing written: {existing}; use a new m13_* folder")
    info = load(dataset)
    files = {}
    for s in seeds:
        t0 = time.perf_counter()
        preds, per_fold = cross_validate(info["pool"], s, fitter(s))
        result = {"format": FORMAT, "model": name, "seed": s, "n_folds": N_FOLDS, "created_utc": _now(),
                  "disclosures": disclosures(info), "dataset": info["dataset"],
                  "config": dict(xr.CONFIG, seed=s) if name == "xlmr" else "TfidfBaseline defaults (build_pipeline)",
                  "fold_assignment": dict(zip(preds["comment_id"], preds["fold"].astype(int).tolist())),
                  "total_seconds": time.perf_counter() - t0, **summarise(preds, per_fold)}
        files[f"predictions_{name}_seed{s}.csv"] = preds.to_csv(index=False, lineterminator="\n")
        files[f"result_{name}_seed{s}.json"] = _json(result)
    write_all(out, files)
    return list(files)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def report(dataset: Path, out: Path) -> dict:
    """Combine the stage results, refusing any made from different data or different folds."""
    raise Refused(CV_RETIRED)
    out = check_out(out)
    info = load(dataset)
    results = {}
    for name, seeds in (("tfidf", TFIDF_SEEDS), ("xlmr", XLMR_SEEDS)):
        for s in seeds:
            p = out / f"result_{name}_seed{s}.json"
            if not p.is_file():
                results[f"{name}_seed{s}"] = {"status": "not_run"}
                continue
            r = json.loads(p.read_text(encoding="utf-8"))
            same = all(r.get("dataset", {}).get(k) == info["dataset"][k] for k in ("manifest_sha256", "pool_sha256"))
            if r.get("format") != FORMAT or not same:
                raise Refused(f"{p.name} was made from different data or by another tool; rerun it in a new folder")
            if r["fold_assignment"] != dict(zip(info["pool"]["comment_id"], folds(info["pool"], s).tolist())):
                raise Refused(f"{p.name} folds do not match the seeded folds")
            results[f"{name}_seed{s}"] = {"status": "run", **{k: r[k] for k in (
                "pooled_out_of_fold", "balanced_accuracy", "probability", "reliability_flags", "per_fold",
                "fold_macro_f1", "wilson_95", "config", "total_seconds")}}
    if all(r["status"] == "not_run" for r in results.values()):
        raise Refused("no stage results found; run the tfidf and/or xlmr stage first")
    script = Path(__file__).resolve()
    rep = {"format": FORMAT, "created_utc": _now(), "disclosures": disclosures(info), "dataset": info["dataset"],
           "records": len(info["pool"]),
           "label_distribution": {lb: int((info["pool"]["sentiment"] == lb).sum()) for lb in SENTIMENT_LABELS},
           "design": {"cross_validation": f"StratifiedKFold(n_splits={N_FOLDS}, shuffle=True), by label",
                      "tfidf_fold_seeds": TFIDF_SEEDS, "xlmr_seeds": XLMR_SEEDS,
                      "same_folds": "tfidf_seed42 and xlmr_seed42 use identical folds",
                      "leakage_check": "find_leakage on every fold (comment_id and normalised text): passed",
                      "fitting": "each model fitted on its training fold only; XLM-R picks its epoch on a 15% "
                                 "slice of that training fold",
                      "saved_models": "none (no checkpoints, no training_provenance.json)",
                      "test_fold_use": "test folds are only scored: no calibration, threshold, abstention rule or "
                                       "hyperparameter is fitted or chosen from them",
                      "pooling": "all metrics except the per-fold table use the pooled out-of-fold predictions"},
           "metric_definitions": METRIC_DEFINITIONS,
           "results": results,
           "reproducibility": {"python": platform.python_version(), "sklearn": sklearn.__version__,
                               "script_sha256": dm.file_sha256(script)}}
    write_all(out, {"report.json": _json(rep), "evaluation_report.md": render(rep)})
    return rep


def _f(v) -> str:
    return "n/a" if v is None else f"{v:.3f}"


def _ci(ci) -> str:
    return "n/a" if not ci else f"{ci[0]:.2f}-{ci[1]:.2f}"


def render(r: dict) -> str:
    d = r["disclosures"]
    lines = [f"# M13 experiment: 5-fold cross-validation on {r['records']} eligible English records", "",
             f"**{d['notice']}**", "", f"**Readiness: {d['readiness']}.** Blockers from the readiness audit:", ""]
    lines += [f"- {b}" for b in d["readiness_blockers"]] or ["- none"]
    lines += ["", f"**{d['data_use_notice']}**", "",
              f"**Mixed class:** {d['mixed_uncertainty']}", "",
              f"**Confidence scores:** {d['confidence_scores']}", "",
              "Not to be used for: " + "; ".join(d["not_for"]) + ".", "",
              "## Data and design", "",
              f"- Dataset manifest `{r['dataset']['manifest']}` (version {r['dataset']['version']}), verified "
              f"unchanged; pool sha256 `{r['dataset']['pool_sha256'][:16]}...`",
              "- Labels: " + ", ".join(f"{k} {v}" for k, v in r["label_distribution"].items())]
    lines += [f"- {k.replace('_', ' ')}: {v}" for k, v in r["design"].items()]
    lines += ["", "## Summary (pooled out-of-fold predictions: every record scored once)", "",
              "Macro F1 is the primary comparison metric. n/a = undefined, never replaced by 0.", "",
              "| Run | Macro F1 | Fold macro F1 mean (sd, min-max) | Balanced acc. | Accuracy (95%) | Log loss | "
              "Brier | ECE | AURC | Mixed recall (95%) |", "|---|---|---|---|---|---|---|---|---|---|"]
    for name, m in r["results"].items():
        if m["status"] != "run":
            lines.append(f"| {name} | not run | | | | | | | | |")
            continue
        o, fm, w, pb = m["pooled_out_of_fold"]["overall"], m["fold_macro_f1"], m["wilson_95"], m["probability"]
        lines.append(f"| {name} | {_f(o['macro_f1'])} | {_f(fm['mean'])} ({_f(fm['stdev'])}, {_f(fm['min'])}-"
                     f"{_f(fm['max'])}) | {_f(m['balanced_accuracy']['value'])} | {_f(o['accuracy'])} "
                     f"({_ci(w['accuracy'])}) | {_f(pb['log_loss'])} | {_f(pb['brier'])} | "
                     f"{_f(pb['reliability']['ece'])} | {_f(pb['risk_coverage']['aurc'])} | "
                     f"{_f(o['per_class']['mixed']['recall'])} ({_ci(w['recall']['mixed'])}) |")
    lines += ["", "Uniform guessing scores log loss 1.386 and Brier 0.750."]
    for name, m in r["results"].items():
        if m["status"] != "run":
            continue
        pb = m["probability"]
        lines += ["", f"## {name}", "", "### Per fold", "",
                  "| Fold | Train | Test | Test mixed | Accuracy | Macro F1 | Train s |", "|---|---|---|---|---|---|---|"]
        lines += [f"| {f['fold']} | {f['train_records']} | {f['test_records']} | {f['test_mixed']} | "
                  f"{_f(f['accuracy'])} | {_f(f['macro_f1'])} | {f['train_seconds']:.1f} |" for f in m["per_fold"]]
        lines += ["", "### Pooled out-of-fold classification", ""] + _metrics_md(m["pooled_out_of_fold"])
        lines += ["", "### One-vs-rest PR-AUC", "", "| Class | PR-AUC | True records | Chance (prevalence) | Status |",
                  "|---|---|---|---|---|"]
        lines += [f"| {lb} | {_f(e['value'])} | {e['positives']} | {_f(e['prevalence'])} | {e['status']} |"
                  for lb, e in pb["pr_auc_one_vs_rest"].items()]
        lines += ["", f"### Reliability diagram (top-label confidence; ECE {_f(pb['reliability']['ece'])})", "",
                  "`#` = accuracy, `-` = mean confidence, 20 characters = 1.0. Points on the diagonal would mean "
                  "accuracy equals confidence; with this few records per bin that cannot be established.", "",
                  "| Bin | Records | Mean conf. | Accuracy | Gap | Diagram | Status |", "|---|---|---|---|---|---|---|"]
        for b in pb["reliability"]["bins"]:
            bar = "" if not b["records"] else (f"`{'#' * round(b['accuracy'] * 20):<20}`<br>"
                                               f"`{'-' * round(b['mean_confidence'] * 20):<20}`")
            lines.append(f"| {b['bin'][0]:.1f}-{b['bin'][1]:.1f} | {b['records']} | {_f(b['mean_confidence'])} | "
                         f"{_f(b['accuracy'])} | {_f(b['gap'])} | {bar} | {b['status']} |")
        rc = pb["risk_coverage"]
        lines += ["", f"### Selective prediction: risk-coverage (AURC {_f(rc['aurc'])}; descriptive, no threshold "
                  "chosen)", "", "| Coverage | Records kept | Lowest kept confidence | Risk (error rate) |",
                  "|---|---|---|---|"]
        lines += [f"| {c['coverage']:.0%} | {c['records_kept']} | {_f(c['lowest_kept_confidence'])} | {_f(c['risk'])} |"
                  for c in rc["curve"]]
        lines += ["", "### Unreliable or undefined", ""] + [f"- {x}" for x in m["reliability_flags"]]
    lines += ["", "## Metric definitions", ""] + [f"- **{k}**: {v}" for k, v in r["metric_definitions"].items()]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    print(f"REFUSED: {CV_RETIRED}", file=sys.stderr)  # before parsing, so --help shows the reason too
    return 1
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("stage", choices=["tfidf", "xlmr", "report"])
    ap.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    out = a.out if a.out.is_absolute() else ROOT / a.out
    print(NOTICE)
    try:
        if a.stage == "report":
            rep = report(a.dataset, out)
            print(f"report written: {rep['records']} records, readiness {rep['disclosures']['readiness']}")
        else:
            print("written: " + ", ".join(run_model(a.stage, a.dataset, out)))
    except Refused as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    except (DatasetReadError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
