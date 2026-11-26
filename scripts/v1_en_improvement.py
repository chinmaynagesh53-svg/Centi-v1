"""Centi V1 English improvement work on split_v1_en_01. HISTORICAL: every command refuses before reading.

experiments and calibrate are BLOCKED (eval_pipeline.TRAINING_BLOCKED). analyse, which read the consumed
validation part, is RETIRED (consumed_registry.HISTORICAL_RETIRED). The pure metric helpers remain.
Exit: 1 refused.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import joblib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.optimize import minimize_scalar  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.calibration import CalibratedClassifierCV  # noqa: E402
from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.model_selection import StratifiedKFold, cross_val_predict  # noqa: E402
from sklearn.pipeline import FeatureUnion, Pipeline  # noqa: E402
from sklearn.svm import LinearSVC  # noqa: E402

from backend.app.models import tfidf_baseline as tf  # noqa: E402
from backend.app.services.evaluation import evaluate_predictions  # noqa: E402
from scripts import consumed_registry as cr, eval_pipeline as ep  # noqa: E402
from scripts.validate_dataset import SENTIMENT_LABELS as LABELS  # noqa: E402

DATASET = ROOT / "data/manifests/dataset_v1_en_merged_01.json"
EVAL_MANIFEST = ROOT / "data/evaluation/eval_v1_en_01/manifest.json"
SPLIT = ROOT / "data/splits/split_v1_en_01.json"
SEED = 42
SVM_BASELINE = ROOT / "artifacts/evaluations/tfidf_linearsvm_tv_v1_en_01"


def _char():
    return TfidfVectorizer(preprocessor=tf.preprocess, analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)


def _word():
    return TfidfVectorizer(preprocessor=tf.preprocess, analyzer="word", ngram_range=(1, 2), sublinear_tf=True)


def _union():
    return FeatureUnion([("char", _char()), ("word", _word())])


def _lr(c, weight="balanced"):
    return LogisticRegression(C=c, max_iter=1000, class_weight=weight)


def _svm(c):
    return LinearSVC(C=c, class_weight="balanced", max_iter=10000, random_state=SEED)


# The pre-registered set, in ranking tie-break order (logs/v1_en_improvement_run_01.md). Never extended after results.
EXPERIMENTS = ([(f"E1_char_lr_C{c}", _char, lambda c=c: _lr(c)) for c in (8, 16, 32)]
               + [(f"E2_word_lr_C{c}", _word, lambda c=c: _lr(c)) for c in (1, 4, 16)]
               + [(f"E3_charword_lr_C{c}", _union, lambda c=c: _lr(c)) for c in (4, 16)]
               + [("E4_char_lr_unweighted_C4", _char, lambda: _lr(4, None))]
               + [(f"E5_charword_svm_C{c}", _union, lambda c=c: _svm(c)) for c in (0.1, 0.3)])

NEGATION = re.compile(r"\b(not|no|never|nothing|nobody|none|neither|nor|without|cannot)\b|n't\b", re.I)
CONTRAST = re.compile(r"\b(but|however|although|though|yet|whereas|while|except|despite)\b", re.I)
IRONY = re.compile(r"(/s\b|\byeah right\b|\bsure+\b|\blol\b|\blmao\b|\bwow\b|🙄|😂|🤣|😏)", re.I)
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def categories(text: str) -> list[str]:
    """Heuristic, overlapping error categories (proxies, not judgements of the label)."""
    words = len(text.split())
    cats = ["short (<=5 words)" if words <= 5 else "long (>=40 words)" if words >= 40 else "medium"]
    if NEGATION.search(text):
        cats.append("negation")
    if CONTRAST.search(text):
        cats.append("contrast / multi-aspect")
    if IRONY.search(text):
        cats.append("possible irony marker")
    if EMOJI.search(text):
        cats.append("emoji")
    if re.search(r"[^\x00-\x7F]", EMOJI.sub("", text)):
        cats.append("non-ASCII letters (code-mixing proxy)")
    return cats


def ece(conf: np.ndarray, correct: np.ndarray, bins: int = 10) -> tuple[float, list[dict]]:
    """Expected calibration error over equal-width confidence bins, and the reliability table."""
    edges, total, table = np.linspace(0, 1, bins + 1), 0.0, []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (conf > lo) & (conf <= hi) if lo > 0 else (conf >= lo) & (conf <= hi)
        if m.any():
            gap = abs(correct[m].mean() - conf[m].mean())
            total += m.mean() * gap
            table.append({"bin": f"{lo:.1f}-{hi:.1f}", "n": int(m.sum()), "mean_confidence": float(conf[m].mean()),
                          "accuracy": float(correct[m].mean())})
    return float(total), table


def prob_metrics(p: np.ndarray, y: np.ndarray) -> dict:
    """p: (n, 4) probabilities in LABELS order; y: (n,) true indices."""
    onehot = np.eye(p.shape[1])[y]
    conf, pred = p.max(1), p.argmax(1)
    correct = (pred == y).astype(float)
    e, table = ece(conf, correct)
    bands = []
    for lo, hi in ((0, 0.5), (0.5, 0.7), (0.7, 0.9), (0.9, 1.01)):
        m = (conf >= lo) & (conf < hi)
        bands.append({"band": f"[{lo}, {min(hi, 1.0)}{']' if hi > 1 else ')'}", "n": int(m.sum()),
                      "share": float(m.mean()), "accuracy": float(correct[m].mean()) if m.any() else None})
    return {"accuracy": float(correct.mean()), "log_loss": float(-np.log(np.clip(p[np.arange(len(y)), y], 1e-15, 1)).mean()),
            "brier": float(((p - onehot) ** 2).sum(1).mean()), "ece_10_bins": e, "reliability": table,
            "confidence_bands": bands, "mean_confidence": float(conf.mean()),
            "mean_confidence_correct": float(conf[correct == 1].mean()) if correct.any() else None,
            "mean_confidence_wrong": float(conf[correct == 0].mean()) if (correct == 0).any() else None}


def fit_temperature(p: np.ndarray, y: np.ndarray) -> float:
    """Temperature T minimising NLL of softmax(log p / T); argmax (and accuracy) is unchanged for any T > 0."""
    logp = np.log(np.clip(p, 1e-15, 1))

    def nll(t):
        z = logp / t
        z = z - z.max(1, keepdims=True)
        return -(z[np.arange(len(y)), y] - np.log(np.exp(z).sum(1))).mean()
    return float(minimize_scalar(nll, bounds=(0.05, 20), method="bounded").x)


def apply_temperature(p: np.ndarray, t: float) -> np.ndarray:
    z = np.log(np.clip(p, 1e-15, 1)) / t
    z = np.exp(z - z.max(1, keepdims=True))
    return z / z.sum(1, keepdims=True)


def _r(v):
    return round(v, 4) if isinstance(v, float) else v


def _summary(m: dict) -> dict:
    o = m["overall"]
    return {k: _r(o[k]) for k in ("accuracy", "macro_f1", "weighted_f1", "macro_precision", "macro_recall")} | {
        "per_class": {lb: {k: _r(c[k]) for k in ("precision", "recall", "f1", "support", "predicted")}
                      for lb, c in o["per_class"].items()},
        "confusion_matrix": o["confusion_matrix"]["rows_true_columns_predicted"]}


def _write(out: Path, name: str, content) -> None:
    with open(out / name, "x", encoding="utf-8", newline="") as fh:
        fh.write(content if isinstance(content, str) else json.dumps(content, indent=2, default=float) + "\n")


def _parts():
    raise ep.Refused(cr.HISTORICAL_RETIRED)
    sp = ep.official_split(DATASET, EVAL_MANIFEST, SPLIT)
    return sp["train"][0], sp["validation"][0], sp


def run_experiments(out: Path) -> None:
    raise ep.Refused(ep.TRAINING_BLOCKED)
    tr, va, sp = _parts()
    results, preds = [], va[["comment_id", "sentiment"]].copy()
    for name, feats, clf in EXPERIMENTS:
        t0 = time.perf_counter()
        pipe = Pipeline([("features", feats()), ("clf", clf())]).fit(tr["text"].tolist(), tr["sentiment"].tolist())
        fit_s = time.perf_counter() - t0
        pv = pipe.predict(va["text"].tolist())
        diag = evaluate_predictions(tr, pipe.predict(tr["text"].tolist()).tolist())["overall"]
        preds[name] = pv
        results.append({"id": name, "fit_seconds": round(fit_s, 2), "validation": _summary(evaluate_predictions(va, pv.tolist())),
                        "training_diagnostics": {"accuracy": _r(diag["accuracy"]), "macro_f1": _r(diag["macro_f1"])},
                        "features": str(pipe.named_steps["features"]), "classifier": str(pipe.named_steps["clf"])})
        print(f"{name}: validation accuracy {results[-1]['validation']['accuracy']} macro F1 "
              f"{results[-1]['validation']['macro_f1']} (train acc {results[-1]['training_diagnostics']['accuracy']})")
    svm = tf.TfidfLinearSvm.load(SVM_BASELINE)  # the saved Stage 2 baseline, for the error analysis only
    preds["baseline_tfidf_linearsvm"] = svm.predict_labels(va["text"].tolist())
    out.mkdir(parents=True)
    _write(out, "experiments.json", {"split": sp["membership"], "train_rows": len(tr), "validation_rows": len(va),
                                     "protected_test_loaded": False, "seed": SEED, "results": results,
                                     "data_use_notice": ep.DATA_USE_NOTICE})
    _write(out, "predictions_validation.csv", preds.to_csv(index=False, lineterminator="\n"))


def run_analyse(out: Path, runs: list[Path]) -> None:
    raise ep.Refused(cr.HISTORICAL_RETIRED)
    _, va, _ = _parts()
    cats = {cid: categories(t) for cid, t in zip(va["comment_id"], va["text"])}
    truth = dict(zip(va["comment_id"], va["sentiment"]))
    allcats = sorted({c for cs in cats.values() for c in cs})
    report, wrong_sets = {"validation_rows": len(va), "category_sizes": {c: sum(c in cs for cs in cats.values())
                                                                         for c in allcats}, "models": {}}, {}
    for run in runs:
        df = pd.read_csv(run / "predictions_validation.csv", dtype=str, keep_default_na=False)
        cols = [c for c in df.columns if c not in ("comment_id", "sentiment") and not c.startswith(("p_", "confidence"))]
        for col in cols:
            name = f"{run.name}:{col}"
            if set(df["comment_id"]) != set(truth) or (df.set_index("comment_id")["sentiment"] != pd.Series(truth)).any():
                raise ep.Refused(f"{name}: IDs or labels differ from the validation part")
            wrong = df[df[col] != df["sentiment"]]
            wrong_sets[name] = set(wrong["comment_id"])
            pairs = wrong.groupby(["sentiment", col]).size().sort_values(ascending=False)
            by_cat = {}
            for c in allcats:
                ids = [i for i in truth if c in cats[i]]
                errs = [i for i in ids if i in wrong_sets[name]]
                by_cat[c] = {"n": len(ids), "errors": len(errs), "error_rate": _r(len(errs) / len(ids)) if ids else None}
            entry = {"errors": len(wrong), "error_rate": _r(len(wrong) / len(df)),
                     "confusions_true_to_pred": {f"{a}->{b}": int(n) for (a, b), n in pairs.items()},
                     "by_category": by_cat, "wrong_ids": sorted(wrong_sets[name])}
            if "confidence" in df.columns:
                conf = df["confidence"].astype(float)
                ok = df[col] == df["sentiment"]
                entry["confidence"] = {"mean_correct": _r(float(conf[ok].mean())), "mean_wrong": _r(float(conf[~ok].mean())),
                                       "errors_below_0.6": int(((~ok) & (conf < 0.6)).sum()),
                                       "all_below_0.6": int((conf < 0.6).sum())}
            report["models"][name] = entry
    common = set.intersection(*wrong_sets.values()) if wrong_sets else set()
    report["wrong_in_every_model"] = {"n": len(common), "ids": sorted(common),
                                      "true_labels": pd.Series([truth[i] for i in common]).value_counts().to_dict()}
    report["notes"] = ["Categories are regex proxies; they overlap and do not judge whether a human label is right.",
                       "Sarcasm cannot be detected reliably by pattern; 'possible irony marker' is a weak proxy.",
                       "Error rates in small categories (n < 20) are unstable."]
    out.mkdir(parents=True)
    _write(out, "error_analysis.json", report)


def run_calibrate(out: Path, model_dir: Path) -> None:
    raise ep.Refused(ep.TRAINING_BLOCKED)
    tr, va, sp = _parts()
    model = tf.TfidfBaseline.load(model_dir)  # hash, labels and sklearn version checked; never modified
    classes = list(model.pipeline.classes_)
    order = [classes.index(lb) for lb in LABELS]
    ytr = np.array([LABELS.index(s) for s in tr["sentiment"]])
    yva = np.array([LABELS.index(s) for s in va["sentiment"]])
    p_va = model.pipeline.predict_proba(va["text"].tolist())[:, order]
    folds = StratifiedKFold(5, shuffle=True, random_state=SEED)
    oof = cross_val_predict(clone(model.pipeline), tr["text"].tolist(), tr["sentiment"].tolist(), cv=folds,
                            method="predict_proba")[:, order]  # clone sorts classes the same way
    t = fit_temperature(oof, ytr)
    sig = CalibratedClassifierCV(clone(model.pipeline), method="sigmoid", cv=folds).fit(
        tr["text"].tolist(), tr["sentiment"].tolist())
    p_sig = sig.predict_proba(va["text"].tolist())[:, [list(sig.classes_).index(lb) for lb in LABELS]]
    report = {"model_dir": str(model_dir), "model_sha256": tf._sha256(model_dir / tf.MODEL_FILE),
              "split": sp["membership"], "protected_test_loaded": False,
              "fitted_on": "train part only (5-fold StratifiedKFold, seed 42); scored on validation only",
              "temperature": t, "train_oof_uncalibrated": prob_metrics(oof, ytr),
              "validation": {"uncalibrated": prob_metrics(p_va, yva),
                             "temperature_scaled": prob_metrics(apply_temperature(p_va, t), yva),
                             "sigmoid_cv5_ensemble": prob_metrics(p_sig, yva)},
              "notes": ["Temperature scaling keeps the original model and its predictions (argmax unchanged).",
                        "The sigmoid calibrator is a 5-model ensemble refitted on folds of train; its labels can "
                        "differ from the original model's, so its accuracy is reported separately.",
                        "class_weight='balanced' shifts probabilities toward smaller classes by design.",
                        "165 validation records: ECE and band accuracies have wide uncertainty."]}
    out.mkdir(parents=True)
    _write(out, "calibration.json", report)
    _write(out, "temperature.json", {"model_sha256": report["model_sha256"], "temperature": t,
                                     "apply": "softmax(log(p) / T) over the four class probabilities"})
    joblib.dump(sig, out / "sigmoid_cv5_calibrated.joblib")
    conf = pd.DataFrame({"comment_id": va["comment_id"], "sentiment": va["sentiment"],
                         "predicted": [LABELS[i] for i in p_va.argmax(1)], "confidence": p_va.max(1),
                         "confidence_temperature": apply_temperature(p_va, t).max(1)})
    _write(out, "predictions_validation.csv", conf.to_csv(index=False, lineterminator="\n"))


def main(argv=None) -> int:
    given = sys.argv[1:] if argv is None else list(argv)
    blocked = "experiments" in given or "calibrate" in given
    print(f"REFUSED: {ep.TRAINING_BLOCKED if blocked else cr.HISTORICAL_RETIRED}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
