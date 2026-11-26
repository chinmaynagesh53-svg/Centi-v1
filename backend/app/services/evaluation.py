"""Reproducible train/validation/test splitting and four-class evaluation metrics.

Nothing here reads or prints comment text, so its outputs are safe to put in reports.
"""

from __future__ import annotations

import math
from itertools import combinations

import numpy as np
import pandas as pd

from scripts.validate_dataset import (
    SENTIMENT_LABELS, SUPPORTED_LANGUAGES, normalise_for_duplicates, validate,
)

SPLITS = ["train", "validation", "test"]
DEFAULT_RATIOS = {"train": 0.70, "validation": 0.15, "test": 0.15}
DEFAULT_SEED = 42
# Heuristics, not guarantees: with fewer held-out records than this, metrics are too
# noisy to support any conclusion, so the report is marked as a pipeline test only.
MIN_EVAL_PER_LABEL = 30      # per label, in validation and in test
MIN_EVAL_PER_LANGUAGE = 30   # per language, in test


class SplitError(ValueError):
    """A reliable split cannot be produced from this dataset."""


def _normalised_text(df: pd.DataFrame) -> pd.Series:
    # Same key as the validator's duplicate check (NFC + whitespace + casefold), which matches
    # what the model's preprocess sees, so equivalent texts cannot leak across splits.
    return normalise_for_duplicates(df["text"])


def split_dataset(df: pd.DataFrame, seed: int = DEFAULT_SEED,
                  ratios: dict[str, float] = DEFAULT_RATIOS) -> pd.Series:
    """Assign every record to train/validation/test, stratified by sentiment label.

    Returns a Series named "split", aligned to df.index. Records inside each label are
    ordered by comment_id before the seeded shuffle, so the same file and seed give the
    same split even if the rows are reordered. Raises SplitError rather than produce a
    split in which any label is missing from any part.
    """
    if (set(ratios) != set(SPLITS) or any(not 0 < r < 1 for r in ratios.values())
            or abs(sum(ratios.values()) - 1) > 1e-9):
        raise SplitError(f"Ratios must give {SPLITS} each a share between 0 and 1, summing to 1")
    if not df.index.is_unique:
        raise SplitError("Dataset index must be unique")
    errors, _ = validate(df)
    if errors:
        raise SplitError("Dataset failed validation: " + "; ".join(errors))

    rng = np.random.default_rng(seed)
    split = pd.Series("", index=df.index, name="split", dtype=object)
    problems = []
    for label in SENTIMENT_LABELS:
        group = df[df["sentiment"] == label].sort_values("comment_id")
        n = len(group)
        n_val = int(n * ratios["validation"] + 0.5)
        n_test = int(n * ratios["test"] + 0.5)
        if min(n - n_val - n_test, n_val, n_test) < 1:
            problems.append(f"'{label}' has {n} record(s); train, validation and test each need at least one")
            continue
        # Spread each language evenly through the label's shuffled order (proportional
        # allocation), so every split gets about its share of each language. Unlike strict
        # label x language stratification, this never fails when a language is rare.
        shuffled = group.iloc[rng.permutation(n)]
        by_lang = shuffled.groupby("language")
        position = (by_lang.cumcount() + rng.random(n)) / by_lang["language"].transform("size")
        order = position.sort_values(kind="stable").index
        split[order[:n_test]] = "test"
        split[order[n_test:n_test + n_val]] = "validation"
        split[order[n_test + n_val:]] = "train"
    if problems:
        raise SplitError("Cannot produce a stratified split: " + "; ".join(problems))

    leaks = find_leakage(df, split)
    if leaks:  # cannot happen after validation passed; kept as a last safeguard
        raise SplitError("Split leaks records between parts: " + "; ".join(leaks))
    return split


def find_leakage(df: pd.DataFrame, split: pd.Series) -> list[str]:
    """Problems with a split: unassigned records, or a comment_id / text in two parts."""
    problems = []
    unassigned = int((~split.isin(SPLITS)).sum())
    if unassigned:
        problems.append(f"{unassigned} record(s) not assigned to a split")
    norm = _normalised_text(df)
    for a, b in combinations(SPLITS, 2):
        shared_ids = set(df.loc[split == a, "comment_id"]) & set(df.loc[split == b, "comment_id"])
        if shared_ids:
            problems.append(f"comment_id(s) in both {a} and {b}: {sorted(shared_ids)[:10]}")
        shared_text = set(norm[split == a]) & set(norm[split == b])
        if shared_text:
            problems.append(f"{len(shared_text)} identical text(s) (ignoring case/whitespace) in both {a} and {b}")
    return problems


def distributions(df: pd.DataFrame, split: pd.Series) -> dict:
    """Record, label and language counts per split (zero counts included, never hidden)."""
    out = {}
    for name in SPLITS:
        part = df[split == name]
        out[name] = {
            "rows": len(part),
            "sentiment": {label: int((part["sentiment"] == label).sum()) for label in SENTIMENT_LABELS},
            "language": {lang: int((part["language"] == lang).sum()) for lang in SUPPORTED_LANGUAGES},
        }
    return out


def assess_adequacy(df: pd.DataFrame, split: pd.Series, languages=SUPPORTED_LANGUAGES) -> list[str]:
    """Reasons the held-out data is too small for a meaningful evaluation of `languages` (empty = adequate)."""
    reasons = []
    for name in ("validation", "test"):
        part = df[split == name]
        for label in SENTIMENT_LABELS:
            n = int((part["sentiment"] == label).sum())
            if n < MIN_EVAL_PER_LABEL:
                reasons.append(f"{name} has {n} '{label}' record(s) (< {MIN_EVAL_PER_LABEL})")
    test = df[split == "test"]
    for lang in languages:
        lang_part = test[test["language"] == lang]
        if len(lang_part) < MIN_EVAL_PER_LANGUAGE:
            reasons.append(f"test has {len(lang_part)} '{lang}' record(s) (< {MIN_EVAL_PER_LANGUAGE})")
        missing = [label for label in SENTIMENT_LABELS if label not in set(lang_part["sentiment"])]
        if missing:
            reasons.append(f"test has no '{lang}' record(s) for label(s): {missing}")
    return reasons


def compute_metrics(y_true: list[str], y_pred: list[str]) -> dict:
    """Accuracy, per-class precision/recall/F1, macro/weighted F1 and confusion matrix.

    Undefined values are None (null in JSON), never silently 0, and each is explained in
    "undefined". F1 = 2TP / (2TP + FP + FN), so it is undefined only when a label is both
    absent from the truth and never predicted; macro F1 is then undefined too.
    """
    if len(y_true) != len(y_pred):
        raise ValueError(f"{len(y_true)} true labels but {len(y_pred)} predictions")
    index = {label: i for i, label in enumerate(SENTIMENT_LABELS)}
    cm = np.zeros((len(SENTIMENT_LABELS), len(SENTIMENT_LABELS)), dtype=int)
    for t, p in zip(y_true, y_pred):
        if t not in index or p not in index:
            raise ValueError(f"Unknown label in ({t!r}, {p!r}); allowed: {SENTIMENT_LABELS}")
        cm[index[t], index[p]] += 1

    n = int(cm.sum())
    per_class, undefined = {}, []
    for i, label in enumerate(SENTIMENT_LABELS):
        tp, support, predicted = int(cm[i, i]), int(cm[i, :].sum()), int(cm[:, i].sum())
        fp, fn = predicted - tp, support - tp
        precision = tp / predicted if predicted else None
        recall = tp / support if support else None
        f1 = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else None
        if precision is None:
            undefined.append(f"{label}: precision undefined (never predicted)")
        if recall is None:
            undefined.append(f"{label}: recall undefined (no true records)")
        if f1 is None:
            undefined.append(f"{label}: F1 undefined (absent and never predicted)")
        per_class[label] = {"precision": precision, "recall": recall, "f1": f1,
                            "support": support, "predicted": predicted}

    def macro(key):  # undefined if any class's value is undefined, never averaged over a silent 0
        values = [c[key] for c in per_class.values()]
        return None if None in values else sum(values) / len(values)

    return {
        "records": n,
        "accuracy": float(np.trace(cm)) / n if n else None,
        "macro_precision": macro("precision"),
        "macro_recall": macro("recall"),
        "macro_f1": macro("f1"),
        "weighted_f1": (sum(c["f1"] * c["support"] for c in per_class.values() if c["support"]) / n
                        if n else None),
        "per_class": per_class,
        "confusion_matrix": {"labels": SENTIMENT_LABELS, "rows_true_columns_predicted": cm.tolist()},
        "undefined": undefined,
    }


def evaluate_predictions(df: pd.DataFrame, y_pred: list[str]) -> dict:
    """Overall, mixed-class and per-language metrics for one evaluated split."""
    if len(df) != len(y_pred):
        raise ValueError(f"{len(df)} records but {len(y_pred)} predictions")
    y_pred = pd.Series(list(y_pred), index=df.index)
    overall = compute_metrics(df["sentiment"].tolist(), y_pred.tolist())
    per_language = {}
    for lang in SUPPORTED_LANGUAGES:
        mask = df["language"] == lang
        # A language with no records gets None, so its absence is visible rather than skipped.
        per_language[lang] = (compute_metrics(df.loc[mask, "sentiment"].tolist(), y_pred[mask].tolist())
                              if mask.any() else None)
    return {"overall": overall, "mixed": overall["per_class"]["mixed"], "per_language": per_language}


# --- Pre-registered evaluation metrics (P12; v1_en_p5_readiness_decisions.md §1, protocol §7-8) ---
# New functions only: compute_metrics and the train-validate path above are unchanged.
# Nothing here fits a calibrator or applies a threshold.

WILSON_Z = 1.96
# Binding point-estimate rules W1-W3, compared with >= exactly. W5 (CPU limits) is measured elsewhere.
W1_MIN_ACCURACY = 0.90
W2_MIN_RECALL = 0.85
W3_MIN_MIXED_RECALL = 0.85
W3_MIN_MIXED_PRECISION = 0.80
CALIBRATION_BINS = 10
LOG_LOSS_FLOOR = 1e-15  # same as run_experiment_m13: a true-class score of 0 costs 34.5, not infinity
PROBA_SUM_TOLERANCE = 1e-4  # same as run_experiment_m13.check_proba


def wilson_interval(k: int, n: int, z: float = WILSON_Z) -> list[float] | None:
    """Wilson score interval [low, high] for k successes in n trials; None when n == 0 (nothing to estimate).

    Same formula as scripts/run_experiment_m9.wilson, clamped to [0, 1]. Descriptive only, never a pass/fail rule (O1).
    """
    if not 0 <= k <= n:
        raise ValueError(f"Wilson interval needs 0 <= k <= n, got k={k}, n={n}")
    if not n:
        return None
    p = k / n
    centre, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    # clamped: rounding can give -2e-17 for k == 0 or 1 + 1e-16 for k == n
    return [max(0.0, (centre - half) / (1 + z * z / n)), min(1.0, (centre + half) / (1 + z * z / n))]


def wilson_intervals(metrics: dict) -> dict:
    """Wilson 95% intervals for accuracy and each class's recall and precision, from compute_metrics output."""
    cm = np.array(metrics["confusion_matrix"]["rows_true_columns_predicted"])
    per_class = {}
    for i, label in enumerate(SENTIMENT_LABELS):
        tp = int(cm[i, i])
        per_class[label] = {"recall": wilson_interval(tp, int(cm[i, :].sum())),
                            "precision": wilson_interval(tp, int(cm[:, i].sum()))}
    return {"z": WILSON_Z, "accuracy": wilson_interval(int(np.trace(cm)), int(cm.sum())), "per_class": per_class}


def _rule(measured, threshold: float) -> dict:
    # An undefined value (None) cannot meet a rule, so it fails rather than being skipped.
    return {"measured": measured, "threshold": threshold, "passed": measured is not None and measured >= threshold}


def preregistered_rule_verdicts(metrics: dict) -> dict:
    """Pass/fail for binding rules W1-W3 on compute_metrics output, each with measured value and threshold.

    "missed" names every failed rule (and, inside it, every failed check). W5 is not computed here.
    """
    pc = metrics["per_class"]
    checks = {
        "W1": {"accuracy": _rule(metrics["accuracy"], W1_MIN_ACCURACY)},
        "W2": {f"{label}_recall": _rule(pc[label]["recall"], W2_MIN_RECALL) for label in SENTIMENT_LABELS},
        "W3": {"mixed_recall": _rule(pc["mixed"]["recall"], W3_MIN_MIXED_RECALL),
               "mixed_precision": _rule(pc["mixed"]["precision"], W3_MIN_MIXED_PRECISION)},
    }
    rules = {name: {"passed": all(c["passed"] for c in cs.values()), "checks": cs} for name, cs in checks.items()}
    missed = [f"{name} ({', '.join(k for k, c in r['checks'].items() if not c['passed'])})"
              for name, r in rules.items() if not r["passed"]]
    return {"rules": rules, "passed": not missed, "missed": missed,
            "note": "Point estimates compared with >=. W5 (CPU limits) is not computed here."}


def check_probabilities(proba) -> np.ndarray:
    """Return proba as an (n, 4) float array in SENTIMENT_LABELS column order; ValueError unless every row is a
    valid probability vector (no NaN/inf, each value in [0, 1], row sum within 1e-4 of 1)."""
    p = np.asarray(proba, dtype=float)
    if p.ndim != 2 or p.shape[1] != len(SENTIMENT_LABELS):
        raise ValueError(f"Probabilities must have shape (n, {len(SENTIMENT_LABELS)}) in order {SENTIMENT_LABELS}, "
                         f"got {p.shape}")
    if not np.isfinite(p).all() or (p < 0).any() or (p > 1).any() or (np.abs(p.sum(1) - 1) > PROBA_SUM_TOLERANCE).any():
        raise ValueError("Probabilities are not valid probability vectors (NaN/inf, outside [0, 1] or rows not summing to 1)")
    return p


def calibration_metrics(y_true: list[str], proba) -> dict:
    """Descriptive calibration (P-a, never a pass rule): ECE over 10 equal-width bins of the top-class score,
    multiclass log loss (natural log, true-class score floored at 1e-15), multiclass Brier (sum over classes),
    and the reliability table, which is also the "accuracy by confidence band" view.

    Bins follow run_experiment_m13: [i/10, (i+1)/10), with a score of exactly 1.0 in the last bin. A record is
    correct when its top-scoring class (first in label order on ties) is the true label.
    """
    p = check_probabilities(proba)
    if len(y_true) != len(p):
        raise ValueError(f"{len(y_true)} true labels but {len(p)} probability rows")
    index = {label: i for i, label in enumerate(SENTIMENT_LABELS)}
    if any(t not in index for t in y_true):
        raise ValueError(f"Unknown true label; allowed: {SENTIMENT_LABELS}")
    n = len(p)
    if not n:
        raise ValueError("No records: calibration metrics are undefined")
    y = np.array([index[t] for t in y_true])
    onehot = np.eye(len(SENTIMENT_LABELS))[y]
    conf = p.max(1)
    correct = p.argmax(1) == y
    # Exact edges i/10 (np.linspace gives 0.30000000000000004, which would put a score of 0.3 in the bin below).
    which = np.digitize(conf, np.arange(1, CALIBRATION_BINS) / CALIBRATION_BINS)
    bins, ece = [], 0.0
    for i in range(CALIBRATION_BINS):
        m = which == i
        k = int(m.sum())
        b = {"bin": [i / CALIBRATION_BINS, (i + 1) / CALIBRATION_BINS], "records": k,
             "mean_confidence": None, "accuracy": None}
        if k:
            acc, c = float(correct[m].mean()), float(conf[m].mean())
            b |= {"mean_confidence": c, "accuracy": acc}
            ece += k / n * abs(acc - c)
        bins.append(b)
    true_score = np.clip(p[np.arange(n), y], LOG_LOSS_FLOOR, 1.0)
    return {"records": n, "ece": ece, "log_loss": float(-np.log(true_score).mean()),
            "brier": float(((p - onehot) ** 2).sum(1).mean()), "reliability": bins,
            "note": "Descriptive only; scores are uncalibrated model scores. No calibrator, no threshold."}


def per_source_counts(source_ids: list[str], y_true: list[str]) -> dict:
    """Record counts per source_decision_record_id and per source x true label (all four labels, zeros shown)."""
    if len(source_ids) != len(y_true):
        raise ValueError(f"{len(source_ids)} source IDs but {len(y_true)} true labels")
    if any(not isinstance(s, str) or not s.strip() for s in source_ids):
        raise ValueError("Every record needs a non-empty source_decision_record_id")
    if any(t not in SENTIMENT_LABELS for t in y_true):
        raise ValueError(f"Unknown true label; allowed: {SENTIMENT_LABELS}")
    out = {}
    for s in sorted(set(source_ids)):
        labels = [t for sid, t in zip(source_ids, y_true) if sid == s]
        out[s] = {"records": len(labels), "sentiment": {lb: labels.count(lb) for lb in SENTIMENT_LABELS}}
    return {"records": len(source_ids), "per_source": out}
