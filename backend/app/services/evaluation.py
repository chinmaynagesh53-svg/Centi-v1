"""Reproducible train/validation/test splitting and four-class evaluation metrics.

Nothing here reads or prints comment text, so its outputs are safe to put in reports.
"""

from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd

from scripts.validate_dataset import SENTIMENT_LABELS, SUPPORTED_LANGUAGES, validate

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
    # Validator's duplicate-text normalisation plus NFC, which the model's preprocess also
    # applies: texts differing only in Unicode form (e.g. composed vs decomposed accents or
    # Devanagari) look identical to the model, so they would leak across splits.
    return df["text"].str.normalize("NFC").str.split().str.join(" ").str.casefold()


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


def assess_adequacy(df: pd.DataFrame, split: pd.Series) -> list[str]:
    """Reasons the held-out data is too small for a meaningful evaluation (empty = adequate)."""
    reasons = []
    for name in ("validation", "test"):
        part = df[split == name]
        for label in SENTIMENT_LABELS:
            n = int((part["sentiment"] == label).sum())
            if n < MIN_EVAL_PER_LABEL:
                reasons.append(f"{name} has {n} '{label}' record(s) (< {MIN_EVAL_PER_LABEL})")
    test = df[split == "test"]
    for lang in SUPPORTED_LANGUAGES:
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

    f1s = [c["f1"] for c in per_class.values()]
    return {
        "records": n,
        "accuracy": float(np.trace(cm)) / n if n else None,
        "macro_f1": None if None in f1s else sum(f1s) / len(f1s),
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
