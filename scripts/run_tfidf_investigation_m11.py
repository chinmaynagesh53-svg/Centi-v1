"""RETIRED M11: TF-IDF investigation over the M9/M10 runs. The command line, main() and every step that reads,
fits, scores or writes refuse. make() stays: it only builds an unfitted pipeline.
"""
import argparse
import hashlib
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.pipeline import FeatureUnion, Pipeline  # noqa: E402

from backend.app.models.tfidf_baseline import TfidfBaseline, build_pipeline, preprocess  # noqa: E402
from backend.app.services.evaluation import evaluate_predictions, find_leakage, split_dataset  # noqa: E402
from scripts import run_error_analysis_m10 as m10  # noqa: E402
from scripts import run_experiment_m9 as m9  # noqa: E402
from scripts.validate_dataset import SENTIMENT_LABELS  # noqa: E402

M9, M10 = m10.M9, ROOT / "artifacts" / "experiments" / "m10_error_analysis"
RUNS = [("M9", 42, 42, M9)] + [(f"split{s}_train{t}", s, t, M10 / "seed_runs" / f"split{s}_train{t}")
                               for s, t in m10.SEED_RUNS]
SPLIT_SEEDS = [42, 1, 2]
XLMR_RUN_FOR_SPLIT = {42: "M9", 1: "split1_train1", 2: "split2_train2"}  # one XLM-R run per distinct split
LANGS = ["en", "es", "ru", "hi"]
WORD = re.compile(r"(?u)\b\w\w+\b")  # scikit-learn's default word token pattern

# Rough lexical cues, used only to group records; they are not labels and not exhaustive.
MARKERS = {
    "negation": re.compile(r"\b(not|no|never|nothing|nobody|none|nor|cannot|cant|dont|doesnt|isnt|wasnt|wont"
                           r"|didnt|aint)\b|n[’']t\b|\b(nunca|nada|nadie|tampoco|jamás|ni)\b|\b(не|нет|ни|никогда"
                           r"|ничего)\b|नहीं|मत"),
    "contrast": re.compile(r"\b(but|however|though|although|yet|pero|aunque|sino|но|однако|хотя|зато)\b"
                           r"|लेकिन|मगर|sin embargo"),
    "elongation": re.compile(r"(\w)\1{2,}"),
    "repeated_punctuation": re.compile(r"[!?]{2,}|\.{3,}|…"),
    "url": re.compile(r"https?://|www\."),
    "mention": re.compile(r"(?<!\w)@\w"),
    "hashtag": re.compile(r"(?<!\w)#\w"),
}
ALL_CAPS = re.compile(r"\b[A-Z]{3,}\b")  # checked on raw text: casefolding removes this signal


def has_emoji(t: str) -> bool:
    return any(unicodedata.category(c) == "So" or ord(c) >= 0x1F000 for c in t)


def markers(raw: str) -> dict:
    t = preprocess(raw)
    out = {f"has_{k}": bool(rx.search(t)) for k, rx in MARKERS.items()}
    out["has_emoji"], out["has_all_caps_word"] = has_emoji(raw), bool(ALL_CAPS.search(raw))
    return out


def stream_hashes(base: Path) -> dict:
    raise m9.EvaluationRefused(m9.RETIRED)
    out = {}
    for p in sorted(base.rglob("*")):
        if p.is_file():
            with open(p, "rb") as f:
                out[str(p.relative_to(base)).replace("\\", "/")] = hashlib.file_digest(f, "sha256").hexdigest()
    return out


def read(p: Path) -> pd.DataFrame:
    raise m9.EvaluationRefused(m9.RETIRED)
    return pd.read_csv(p, dtype=str, keep_default_na=False)


# ---------------------------------------------------------------- verification of existing experiments

def verify_runs(df: pd.DataFrame) -> tuple[dict, dict]:
    """Check every run's manifests and predictions against the dataset and its seeded split.

    Returns (split per split seed, verification facts)."""
    raise m9.EvaluationRefused(m9.RETIRED)
    facts, splits = {}, {}
    cfg = json.loads((M9 / "training_config.json").read_text(encoding="utf-8"))
    for rel, h in cfg["reproducibility"]["source_sha256"].items():
        m9.require(m9.sha256(ROOT / rel) == h, f"source changed since M9: {rel}")
    m9_manifest = read(M9 / "dataset_manifest.csv")
    for name, s, _t, d in RUNS:
        m9.require(read(d / "dataset_manifest.csv").equals(m9_manifest), f"{name}: dataset manifest differs from M9")
        saved = read(d / "split_manifest.csv").set_index("comment_id")
        split = saved.loc[df["comment_id"], "split"].set_axis(df.index)
        m9.require(len(saved) == len(df) and (split == split_dataset(df, seed=s)).all(), f"{name}: split mismatch")
        m9.require(not find_leakage(df, split), 'not find_leakage(df, split)')
        splits[s] = split
        for k in m10.MODELS:
            p = read(d / f"predictions_{k}.csv").set_index("comment_id")
            ids = set(df.loc[split.isin(["validation", "test"]), "comment_id"])
            m9.require(set(p.index) == ids and p.index.is_unique, f"{name}/{k}: prediction IDs != val+test IDs")
            gold = df.set_index("comment_id").loc[p.index]
            m9.require((p["sentiment"] == gold["sentiment"]).all() and (p["language"] == gold["language"]).all(), '(p["sentiment"] == gold["sentiment"]).all() and (p["language"] == gold["language"]).all()')
            m9.require((p["split"] == split.set_axis(df["comment_id"]).loc[p.index]).all(), '(p["split"] == split.set_axis(df["comment_id"]).loc[p.index]).all()')
            m9.require(p["predicted"].isin(SENTIMENT_LABELS).all(), 'p["predicted"].isin(SENTIMENT_LABELS).all()')
        facts[name] = "dataset manifest = M9; split = split_dataset(seed); no leakage; predictions cover " \
                      "exactly validation+test with matching gold labels and languages (both models)"
    return splits, facts


def parts(df, split):
    return {n: df[split == n] for n in ("train", "validation", "test")}


def check_baseline_reproduces(df, splits) -> dict:
    """Retrain the unchanged baseline per split; predictions must equal the saved ones (deterministic).
    Also reload the saved M9 model: inference through the stored pipeline must give the same labels."""
    raise m9.EvaluationRefused(m9.RETIRED)
    out = {}
    for name, s, _t, d in RUNS:
        pr = parts(df, splits[s])
        a = TfidfBaseline.train(pr["train"])
        b = TfidfBaseline.train(pr["train"])
        m9.require(np.array_equal(a.pipeline["clf"].coef_, b.pipeline["clf"].coef_), "baseline fit is not deterministic")
        saved = read(d / "predictions_tfidf_logreg.csv").set_index("comment_id")
        for n in ("validation", "test"):
            got = [x.label for x in a.predict(pr[n]["text"].tolist())]
            m9.require(got == saved.loc[pr[n]["comment_id"], "predicted"].tolist(), f"{name}: retrained {n} differs")
        out[name] = "retrained twice: identical coefficients; validation+test predictions identical to saved file"
    loaded = TfidfBaseline.load(M9 / "tfidf_logreg")
    test = parts(df, splits[42])["test"]
    saved = read(M9 / "predictions_tfidf_logreg.csv").set_index("comment_id")
    m9.require([x.label for x in loaded.predict(test["text"].tolist())] == saved.loc[test["comment_id"], "predicted"].tolist(), '[x.label for x in loaded.predict(test["text"].tolist())] == saved.loc[test["comment_id"], "predicted"].tolist()')
    out["M9 saved model"] = "loaded from disk (hash-checked); test predictions identical to saved file"
    return out


# ---------------------------------------------------------------- English diagnostics

def diagnostics(df, split) -> tuple[pd.DataFrame, dict, Pipeline]:
    """Per-record and per-language statistics of the baseline representation for one split."""
    raise m9.EvaluationRefused(m9.RETIRED)
    pr = parts(df, split)
    pipe = build_pipeline().fit(pr["train"]["text"].tolist(), pr["train"]["sentiment"].tolist())
    vec, clf = pipe["tfidf"], pipe["clf"]
    vocab, analyzer = vec.vocabulary_, vec.build_analyzer()
    train_words = {w for t in pr["train"]["text"] for w in WORD.findall(preprocess(t))}
    xtr = vec.transform(pr["train"]["text"])
    ytr = pr["train"]["sentiment"].to_numpy()
    rows = []
    for n in ("train", "test"):
        part = pr[n]
        x = vec.transform(part["text"])
        proba = pipe.predict_proba(part["text"].tolist())
        sims = (x @ xtr.T).toarray()
        for i, (_, r) in enumerate(part.iterrows()):
            grams = set(analyzer(r["text"]))
            words = WORD.findall(preprocess(r["text"]))
            if n == "train":
                sims[i, i] = -1  # nearest *other* training record
            nn = int(sims[i].argmax())
            rows.append({"part": n, "comment_id": r["comment_id"], "language": r["language"],
                         "sentiment": r["sentiment"], "tfidf_pred": clf.classes_[proba[i].argmax()],
                         "tfidf_confidence": round(float(proba[i].max()), 4),
                         "word_tokens": len(words),
                         "word_oov_rate": round(sum(w not in train_words for w in words) / len(words), 4)
                         if words else None,
                         "char_ngram_coverage": round(sum(g in vocab for g in grams) / len(grams), 4),
                         "active_features": int(x[i].nnz),
                         "nearest_train_similarity": round(float(sims[i, nn]), 4),
                         "nearest_train_label_matches": bool(ytr[nn] == r["sentiment"]),
                         **markers(r["text"])})
    rec = pd.DataFrame(rows)

    xb = (xtr > 0).astype(int)
    lang_feats = {lang: set(np.flatnonzero(np.asarray(xb[(pr["train"]["language"] == lang).to_numpy()].sum(0))))
                  for lang in LANGS}
    model = {"vocabulary_size": len(vocab), "train_records": len(pr["train"]),
             "features_per_train_language": {k: len(v) for k, v in lang_feats.items()},
             "features_only_in_one_language": {k: len(v - set().union(*(lang_feats[o] for o in LANGS if o != k)))
                                               for k, v in lang_feats.items()},
             "features_seen_in_only_one_train_record": int((np.asarray(xb.sum(0)).ravel() == 1).sum()),
             "lr_iterations": int(clf.n_iter_[0]), "lr_max_iter": clf.max_iter,
             "lr_coef_l2_norm": round(float(np.linalg.norm(clf.coef_)), 4)}
    return rec, model, pipe


def language_table(rec: pd.DataFrame, majority: dict) -> list[dict]:
    out = []
    for part in ("train", "test"):
        for lang in LANGS:
            s = rec[(rec["part"] == part) & (rec["language"] == lang)]
            if s.empty:
                continue
            out.append({"part": part, "language": lang, "records": len(s),
                        "class_counts": {c: int((s["sentiment"] == c).sum()) for c in SENTIMENT_LABELS},
                        "tfidf_accuracy": round(float((s["tfidf_pred"] == s["sentiment"]).mean()), 4),
                        "language_majority_label": majority.get(lang),
                        "language_majority_accuracy": round(float((s["sentiment"] == majority.get(lang)).mean()), 4),
                        "tfidf_pred_equals_language_majority": round(float((s["tfidf_pred"] == majority.get(lang)).mean()), 4),
                        "mean_confidence": round(float(s["tfidf_confidence"].mean()), 4),
                        "mean_word_tokens": round(float(s["word_tokens"].mean()), 1),
                        "mean_word_oov_rate": round(float(s["word_oov_rate"].dropna().mean()), 4),
                        "mean_char_ngram_coverage": round(float(s["char_ngram_coverage"].mean()), 4),
                        "mean_active_features": round(float(s["active_features"].mean()), 1),
                        "mean_nearest_train_similarity": round(float(s["nearest_train_similarity"].mean()), 4),
                        "nearest_train_label_match_rate": round(float(s["nearest_train_label_matches"].mean()), 4)})
    return out


# ---------------------------------------------------------------- controlled validation-only experiments

# Declared before any result was seen. "baseline" is build_pipeline() itself.
CONFIGS = {
    "baseline": {"char": (2, 5), "C": 1.0},
    "char25_C10": {"char": (2, 5), "C": 10.0},
    "char25_C100": {"char": (2, 5), "C": 100.0},
    "char25_mindf2_C10": {"char": (2, 5), "min_df": 2, "C": 10.0},
    "char14_C10": {"char": (1, 4), "C": 10.0},
    "word12_C10": {"word": (1, 2), "C": 10.0},
    "char25_word12_C10": {"char": (2, 5), "word": (1, 2), "C": 10.0},
}
SELECTION_RULE = ("highest mean validation macro F1 over the three distinct splits (seeds 42, 1, 2); "
                  "ties go to the earlier (simpler) entry, so the baseline wins ties")


def make(name: str) -> Pipeline:
    if name == "baseline":
        return build_pipeline()
    c = CONFIGS[name]
    feats = []
    for kind, analyzer in (("char", "char_wb"), ("word", "word")):
        if kind in c:
            feats.append((kind, TfidfVectorizer(preprocessor=preprocess, analyzer=analyzer, ngram_range=c[kind],
                                                sublinear_tf=True, min_df=c.get("min_df", 1))))
    vec = feats[0][1] if len(feats) == 1 else FeatureUnion(feats)
    return Pipeline([("tfidf", vec), ("clf", LogisticRegression(C=c["C"], max_iter=5000, class_weight="balanced"))])


def scores(part: pd.DataFrame, pred: list[str]) -> dict:
    raise m9.EvaluationRefused(m9.RETIRED)
    ev = evaluate_predictions(part, pred)
    en = ev["per_language"]["en"]
    return {"accuracy": ev["overall"]["accuracy"], "macro_f1": ev["overall"]["macro_f1"],
            "en_records": en["records"] if en else 0, "en_accuracy": en["accuracy"] if en else None,
            "en_macro_f1": en["macro_f1"] if en else None}


def run_validation_experiments(df, splits, out: Path) -> dict:
    raise m9.EvaluationRefused(m9.RETIRED)
    exp = out / "validation_experiments"
    exp.mkdir()
    m9.write_json(exp / "configs.json", {"configs": {k: {kk: list(vv) if isinstance(vv, tuple) else vv
                                                         for kk, vv in v.items()} for k, v in CONFIGS.items()},
                                         "shared": "preprocess() from tfidf_baseline, sublinear_tf, "
                                                   "class_weight=balanced; baseline = build_pipeline() "
                                                   "(max_iter=1000); all other configs max_iter=5000",
                                         "settings": {k: m9.sklearn_settings(make(k)) for k in CONFIGS},
                                         "selection_rule": SELECTION_RULE})
    rows, fitted = [], {}
    for name in CONFIGS:
        for s in SPLIT_SEEDS:
            pr = parts(df, splits[s])
            pipe = make(name).fit(pr["train"]["text"].tolist(), pr["train"]["sentiment"].tolist())
            fitted[name, s] = pipe
            v = scores(pr["validation"], pipe.predict(pr["validation"]["text"].tolist()).tolist())
            rows.append({"config": name, "split_seed": s, **{f"val_{k}": v[k] for k in v}})
    val = pd.DataFrame(rows)
    val.to_csv(exp / "validation_results.csv", index=False, mode="x")
    mean = val.groupby("config", sort=False)["val_macro_f1"].mean()
    best = max(CONFIGS, key=lambda k: (round(mean[k], 6), -list(CONFIGS).index(k)))
    m9.write_json(exp / "selection.json", {"selected": best, "rule": SELECTION_RULE,
                                           "mean_validation_macro_f1": mean.round(4).to_dict(),
                                           "decided_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                           "test_data_used_for_selection": False})
    # Only now: one test evaluation for the baseline and the validation-selected configuration.
    test_rows, preds = [], []
    for name in dict.fromkeys(["baseline", best]):
        for s in SPLIT_SEEDS:
            test = parts(df, splits[s])["test"]
            p = fitted[name, s].predict(test["text"].tolist()).tolist()
            test_rows.append({"config": name, "split_seed": s, **{f"test_{k}": v for k, v in scores(test, p).items()}})
            preds.append(test[["comment_id", "language", "sentiment"]].assign(config=name, split_seed=s, predicted=p))
            if name == best and best != "baseline":
                TfidfBaseline(fitted[name, s]).save(exp / "models" / f"split{s}_{name}",
                                                    training_rows=int((splits[s] == "train").sum()))
    pd.DataFrame(test_rows).to_csv(exp / "test_check.csv", index=False, mode="x")
    pd.concat(preds).to_csv(exp / "test_predictions.csv", index=False, mode="x")
    return {"validation": val, "mean_val_macro_f1": mean, "selected": best, "test": pd.DataFrame(test_rows)}


# ---------------------------------------------------------------- XLM-R reliability over the four runs

def run_rows(df) -> pd.DataFrame:
    raise m9.EvaluationRefused(m9.RETIRED)
    rows = []
    for name, s, t, d in RUNS:
        for k in m10.MODELS:
            p = read(d / f"predictions_{k}.csv")
            p = p[p["split"] == "test"]
            ev = evaluate_predictions(p, p["predicted"].tolist())
            row = {"run": name, "split_seed": s, "train_seed": t, "model": k, "config": "M9 config",
                   "test_records": len(p), "accuracy": ev["overall"]["accuracy"], "macro_f1": ev["overall"]["macro_f1"]}
            for lang in ("en", "es", "ru"):
                pl = ev["per_language"][lang]
                row[f"{lang}_records"] = pl["records"] if pl else 0
                row[f"{lang}_accuracy"] = pl["accuracy"] if pl else None
                row[f"{lang}_macro_f1"] = pl["macro_f1"] if pl else None
            for c in SENTIMENT_LABELS:
                row[f"f1_{c}"] = ev["overall"]["per_class"][c]["f1"]
            rows.append(row)
    return pd.DataFrame(rows)


def spread(series: pd.Series) -> dict:
    s = series.dropna().astype(float)
    return {"runs": len(s), "mean": round(s.mean(), 4), "sd": round(s.std(ddof=1), 4) if len(s) > 1 else None,
            "min": round(s.min(), 4), "max": round(s.max(), 4)}


# ---------------------------------------------------------------- report

def md_table(rows: list[dict], cols: list[str]) -> str:
    fmt = lambda v: "n/a" if v is None or (isinstance(v, float) and np.isnan(v)) else (  # noqa: E731
        f"{v:.2f}" if isinstance(v, float) else str(v))
    return "\n".join(["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)] +
                     ["| " + " | ".join(fmt(r.get(c)) for c in cols) + " |" for r in rows])


def main() -> None:
    raise m9.EvaluationRefused(m9.RETIRED)
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    out = ap.parse_args().out.resolve()
    m9.require(out.is_relative_to(ROOT / "artifacts"), "output must be under artifacts/")
    m9.refuse_historical(out)
    if out.exists():
        sys.exit(f"ERROR: {out} already exists; choose a new folder")
    before = {"m9": stream_hashes(M9), "m10": stream_hashes(M10)}

    df, _ = m9.build_dataset()  # re-asserts every M9 selection rule against the unchanged sources
    splits, verified = verify_runs(df)
    reproduced = check_baseline_reproduces(df, splits)
    out.mkdir(parents=True)

    # English diagnostics on each distinct split; per-record table for English test records.
    xlmr = {s: read(dict((r[0], r[3]) for r in RUNS)[XLMR_RUN_FOR_SPLIT[s]] / "predictions_xlm_roberta.csv")
            .set_index("comment_id")["predicted"] for s in SPLIT_SEEDS}
    lang_tables, model_stats, en_rows, cms = {}, {}, [], {}
    for s in SPLIT_SEEDS:
        rec, ms, _pipe = diagnostics(df, splits[s])
        tr = rec[rec["part"] == "train"]
        majority = tr.groupby("language")["sentiment"].agg(lambda x: x.value_counts().idxmax()).to_dict()
        lang_tables[s], model_stats[s] = language_table(rec, majority), ms
        en = rec[(rec["part"] == "test") & (rec["language"] == "en")].copy()
        en.insert(0, "split_seed", s)
        en["xlmr_run"] = XLMR_RUN_FOR_SPLIT[s]
        en["xlmr_pred"] = xlmr[s].loc[en["comment_id"]].values
        en["tfidf_correct"] = en["tfidf_pred"] == en["sentiment"]
        en["xlmr_correct"] = en["xlmr_pred"] == en["sentiment"]
        en["outcome"] = m10.outcome(en.rename(columns={"tfidf_pred": "tfidf_logreg", "xlmr_pred": "xlm_roberta"}))
        en["tfidf_error_type"] = np.where(en["tfidf_correct"], "", en["sentiment"] + "->" + en["tfidf_pred"])
        en_rows.append(en.drop(columns="part"))
        cms[s] = {m: evaluate_predictions(en.assign(language="en"), en[c].tolist())["overall"]["confusion_matrix"]
                  ["rows_true_columns_predicted"] for m, c in (("tfidf_logreg", "tfidf_pred"), ("xlm_roberta", "xlmr_pred"))}
    en_all = pd.concat(en_rows, ignore_index=True)
    en_all.to_csv(out / "english_error_summary.csv", index=False, mode="x")

    marker_cols = [c for c in en_all.columns if c.startswith("has_")]
    marker_rows = []
    for c in marker_cols:
        for val in (True, False):
            s = en_all[en_all[c] == val]
            marker_rows.append({"marker": c, "present": val, "records": len(s),
                                "tfidf_accuracy": round(float(s["tfidf_correct"].mean()), 4) if len(s) else None,
                                "xlmr_accuracy": round(float(s["xlmr_correct"].mean()), 4) if len(s) else None})
    err = en_all.loc[~en_all["tfidf_correct"], "tfidf_error_type"].value_counts().to_dict()
    cm_pooled = {m: np.sum([cms[s][m] for s in SPLIT_SEEDS], axis=0).tolist() for m in ("tfidf_logreg", "xlm_roberta")}
    pred_dist = {m: en_all[c].value_counts().reindex(SENTIMENT_LABELS, fill_value=0).to_dict()
                 for m, c in (("tfidf_logreg", "tfidf_pred"), ("xlm_roberta", "xlmr_pred"))}
    corr = en_all[["tfidf_correct", "char_ngram_coverage", "word_oov_rate", "nearest_train_similarity",
                   "tfidf_confidence", "word_tokens"]].groupby("tfidf_correct").mean().round(4)

    exp = run_validation_experiments(df, splits, out)
    runs = run_rows(df)
    sel = exp["test"][exp["test"]["config"] == exp["selected"]]
    for _, r in sel.iterrows():
        if exp["selected"] == "baseline":
            break
        runs.loc[len(runs)] = {"run": f"validation-selected TF-IDF, split {r['split_seed']}", "split_seed": r["split_seed"],
                               "train_seed": None, "model": "tfidf_logreg", "config": exp["selected"],
                               "test_records": None, "accuracy": r["test_accuracy"], "macro_f1": r["test_macro_f1"],
                               "en_records": r["test_en_records"], "en_accuracy": r["test_en_accuracy"],
                               "en_macro_f1": r["test_en_macro_f1"]}
    runs.round(4).to_csv(out / "experiment_comparison.csv", index=False, mode="x")

    base = runs[runs["config"] == "M9 config"]
    x, t = base[base["model"] == "xlm_roberta"].set_index("run"), base[base["model"] == "tfidf_logreg"].set_index("run")
    gap = pd.DataFrame({"macro_f1_gap": x["macro_f1"] - t["macro_f1"], "en_accuracy_gap": x["en_accuracy"] - t["en_accuracy"],
                        "es_accuracy_gap": x["es_accuracy"] - t["es_accuracy"], "ru_accuracy_gap": x["ru_accuracy"] - t["ru_accuracy"]})
    reliability = {
        "runs": list(x.index),
        "note": "two runs share split seed 42 (same test records); the four runs are not independent samples",
        "xlm_roberta": {m: spread(x[m]) for m in ("accuracy", "macro_f1", "en_accuracy", "es_accuracy", "ru_accuracy",
                                                   *[f"f1_{c}" for c in SENTIMENT_LABELS])},
        "tfidf_logreg": {m: spread(t[m]) for m in ("accuracy", "macro_f1", "en_accuracy", "es_accuracy", "ru_accuracy",
                                                    *[f"f1_{c}" for c in SENTIMENT_LABELS])},
        "gap_per_run": gap.round(4).reset_index().to_dict("records"),
        "xlmr_ahead_macro_f1_runs": int((gap["macro_f1_gap"] > 0).sum()),
        "xlmr_ahead_en_accuracy_runs": int((gap["en_accuracy_gap"] > 0).sum()),
        "mcnemar_from_m10": read(M10 / "seed_runs_summary.csv")[["run", "xlmr_only_correct", "tfidf_only_correct",
                                                                 "mcnemar_p"]].to_dict("records"),
    }

    m9cfg = json.loads((M9 / "training_config.json").read_text(encoding="utf-8"))
    ms42 = model_stats[42]
    review = {
        "pipeline": "backend/app/models/tfidf_baseline.py build_pipeline()",
        "settings": {
            "preprocess": {"value": "NFC normalise, collapse whitespace, casefold",
                           "observation": "removes capitalisation (ALL-CAPS emphasis is lost); keeps punctuation, "
                                          "emoji, URLs, @mentions and #hashtags as characters"},
            "analyzer": {"value": "char_wb", "observation": "character n-grams inside word boundaries: robust to "
                         "spelling variants and scripts, but an n-gram never spans two words, so phrases such as a "
                         "negation followed by the word it negates are not represented as a unit"},
            "ngram_range": {"value": [2, 5], "observation": "no single characters, no whole words longer than 5 "
                            "characters as one feature"},
            "min_df": {"value": 1, "observation": f"{ms42['features_seen_in_only_one_train_record']} of "
                       f"{ms42['vocabulary_size']} features (split 42) occur in exactly one training record"},
            "max_df": {"value": 1.0, "observation": "no frequent-feature cut-off; IDF down-weights them"},
            "max_features": {"value": None, "observation": "no cap; vocabulary ~"
                             f"{ms42['vocabulary_size']} features for {ms42['train_records']} training records"},
            "sublinear_tf": {"value": True, "observation": "fine for short texts"},
            "norm": {"value": "l2", "observation": "default"},
            "logistic_regression": {"value": {"C": 1.0, "penalty": "l2", "class_weight": "balanced",
                                              "max_iter": 1000, "solver": "lbfgs"},
                                    "observation": f"converged in {ms42['lr_iterations']} iterations; with C=1 on "
                                    "L2-normalised features and ~136 records the model is strongly regularised: "
                                    "see mean confidence in the language table"},
            "single_model_for_all_languages": {"value": True, "observation": "character n-grams identify the "
                                               "language almost perfectly, so the model can learn language-specific "
                                               "label priors (e.g. Spanish is mostly negative) instead of sentiment"},
        },
        "train_inference_consistency": "preprocess() is stored inside the pipeline; the saved M9 model reloads "
                                       "(hash-checked) and reproduces its saved test predictions exactly",
        "feature_statistics_per_split": model_stats,
        "reporting_issue_found": {"file": "artifacts/experiments/m9_single_review_196/training_config.json",
                                  "issue": f"xlm_roberta.learning_rate is recorded as "
                                           f"{m9cfg['xlm_roberta']['learning_rate']}; the code used "
                                           f"{m9.XLMR_CFG['learning_rate']}. _round() in scripts/evaluate_baseline.py "
                                           "rounds every float to 4 decimals. The M9 file was not changed."},
        "word_tokenizer_note": "the word analyser's default token pattern splits Devanagari words at vowel signs "
                               "(Python's \\w does not match them); irrelevant here (no Hindi test records) but "
                               "a weakness of any word-level variant",
    }
    m9.write_json(out / "tfidf_configuration_review.json", review)

    after = {"m9": stream_hashes(M9), "m10": stream_hashes(M10)}
    m9.require(after == before, "M9 or M10 artifacts changed during M11")
    cfg_sources = m9cfg["reproducibility"]["source_sha256"]
    for rel, h in cfg_sources.items():
        m9.require(m9.sha256(ROOT / rel) == h, 'm9.sha256(ROOT / rel) == h')
    validation = {"m9_files_unchanged": len(after["m9"]), "m10_files_unchanged": len(after["m10"]),
                  "source_files_unchanged": {k: v[:16] for k, v in cfg_sources.items()},
                  "runs_verified": verified, "baseline_reproduced": reproduced,
                  "command": "python scripts/run_tfidf_investigation_m11.py artifacts/experiments/m11_tfidf_investigation",
                  "script_sha256": m9.sha256(Path(__file__)), "versions": m9._ml_versions(),
                  "finished": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    results = {"language_tables": lang_tables, "english_markers": marker_rows, "english_tfidf_error_types": err,
               "english_confusion_pooled": cm_pooled, "english_confusion_per_split": cms,
               "english_prediction_distribution": pred_dist,
               "english_correct_vs_wrong_means": corr.reset_index().to_dict("records"),
               "validation_experiments": {"mean_val_macro_f1": exp["mean_val_macro_f1"].round(4).to_dict(),
                                          "selected": exp["selected"],
                                          "test_check": exp["test"].round(4).to_dict("records")},
               "xlmr_reliability": reliability}
    check_claims(results, exp, en_all)
    m9.write_json(out / "reproducibility_and_validation.json", validation)
    m9.write_json(out / "investigation_results.json", results)
    m9.write_new(out / "investigation_report.md", render(results, review, validation, exp))
    print("done:", out)


def render(r, review, v, exp) -> str:
    L = []
    lt = r["language_tables"][42]
    L += ["# M11: TF-IDF English performance and model reliability", "",
          f"Generated {v['finished']} by `scripts/run_tfidf_investigation_m11.py`. IDs and aggregate numbers only; "
          "no comment text. Single annotator, 196 records; every number below is from small samples.", "",
          "## Conclusions", "", *CONCLUSIONS, "",
          "## 1. Checks on the existing experiments", "",
          f"- M9 ({v['m9_files_unchanged']} files) and M10 ({v['m10_files_unchanged']} files) hashes identical "
          "before and after this run; source files match the M9 hashes.",
          *[f"- {k}: {s}" for k, s in v["runs_verified"].items()],
          *[f"- TF-IDF {k}: {s}" for k, s in v["baseline_reproduced"].items()], "",
          "## 2. Why English is hard for the baseline (M9 split, seed 42)", "",
          "Language majority = most common training label for that language; it is what a model that only "
          "recognised the language would predict.", "",
          md_table([{**x, **{f"n_{c}": x["class_counts"][c] for c in SENTIMENT_LABELS}} for x in lt],
                   ["part", "language", "records", "n_positive", "n_negative", "n_neutral", "n_mixed",
                    "tfidf_accuracy", "language_majority_label", "language_majority_accuracy",
                    "tfidf_pred_equals_language_majority", "mean_confidence", "mean_word_oov_rate",
                    "mean_char_ngram_coverage", "mean_nearest_train_similarity", "nearest_train_label_match_rate"]),
          "", "Test rows for the other two splits:", "",
          md_table([x | {"split_seed": s} for s in (1, 2) for x in r["language_tables"][s] if x["part"] == "test"],
                   ["split_seed", "language", "records", "tfidf_accuracy", "language_majority_label",
                    "language_majority_accuracy", "tfidf_pred_equals_language_majority", "mean_confidence",
                    "mean_word_oov_rate", "mean_char_ngram_coverage", "nearest_train_label_match_rate"]),
          "", "### English test records, pooled over the three distinct splits", "",
          f"Prediction counts (positive/negative/neutral/mixed order): {r['english_prediction_distribution']}", "",
          f"TF-IDF error types (true->predicted): {r['english_tfidf_error_types']}", "",
          "Pooled confusion matrices (rows = true, columns = predicted, order " + ", ".join(SENTIMENT_LABELS) + "):", "",
          f"- TF-IDF: {r['english_confusion_pooled']['tfidf_logreg']}",
          f"- XLM-R: {r['english_confusion_pooled']['xlm_roberta']}", "",
          "Means for records TF-IDF got right vs wrong:", "",
          md_table(r["english_correct_vs_wrong_means"], ["tfidf_correct", "char_ngram_coverage", "word_oov_rate",
                                                         "nearest_train_similarity", "tfidf_confidence", "word_tokens"]),
          "", "Lexical cues (rough regex flags, descriptive only, not significance-tested):", "",
          md_table(r["english_markers"], ["marker", "present", "records", "tfidf_accuracy", "xlmr_accuracy"]), "",
          "## 3. TF-IDF configuration review", "",
          *[f"- **{k}** = `{s['value']}`: {s['observation']}" for k, s in review["settings"].items()],
          f"- **Training/inference consistency**: {review['train_inference_consistency']}",
          f"- **Reporting issue**: {review['reporting_issue_found']['issue']}", "",
          "## 4. Controlled TF-IDF experiments (selection on validation only)", "",
          f"Rule: {SELECTION_RULE}. Configurations were declared before running. Selected: "
          f"**{exp['selected']}**.", "",
          md_table([{"config": k, "mean_val_macro_f1": round(float(m), 4), "val_en_accuracy_mean":
                     round(float(exp["validation"].loc[exp["validation"]["config"] == k, "val_en_accuracy"].mean()), 4)}
                    for k, m in exp["mean_val_macro_f1"].items()], ["config", "mean_val_macro_f1", "val_en_accuracy_mean"]),
          "", "Test check, run once after selection (baseline vs selected):", "",
          md_table(r["validation_experiments"]["test_check"], ["config", "split_seed", "test_accuracy", "test_macro_f1",
                                                               "test_en_records", "test_en_accuracy", "test_en_macro_f1"]),
          "", "## 5. XLM-RoBERTa reliability over the four existing runs", "",
          r["xlmr_reliability"]["note"] + ".", "",
          md_table(r["xlmr_reliability"]["gap_per_run"], ["run", "macro_f1_gap", "en_accuracy_gap", "es_accuracy_gap",
                                                          "ru_accuracy_gap"]), "",
          md_table([{"metric": m, **{f"xlmr_{k}": s[k] for k in ("mean", "sd", "min", "max")},
                     **{f"tfidf_{k}": r["xlmr_reliability"]["tfidf_logreg"][m][k] for k in ("mean", "min", "max")}}
                    for m, s in r["xlmr_reliability"]["xlm_roberta"].items()],
                   ["metric", "xlmr_mean", "xlmr_sd", "xlmr_min", "xlmr_max", "tfidf_mean", "tfidf_min", "tfidf_max"]),
          "", "McNemar results from M10 (uncorrected):", "",
          md_table(r["xlmr_reliability"]["mcnemar_from_m10"], ["run", "xlmr_only_correct", "tfidf_only_correct", "mcnemar_p"]),
          "", "## Limitations", "", *LIMITATIONS, "",
          "## Files", "",
          "- `english_error_summary.csv`: one row per English test record per distinct split (IDs, labels, "
          "predictions, numeric features, regex flags; no text)",
          "- `experiment_comparison.csv`: every run x model, plus the validation-selected TF-IDF",
          "- `tfidf_configuration_review.json`, `investigation_results.json`, `reproducibility_and_validation.json`",
          "- `validation_experiments/`: configs, validation results, selection (written before the test check), "
          "test check and test predictions (IDs only)" + (", selected models" if exp["selected"] != "baseline" else ""), ""]
    return "\n".join(L)


def check_claims(r: dict, exp: dict, en_all: pd.DataFrame) -> None:
    """The prose below quotes numbers; fail rather than publish prose the data no longer supports."""
    lt = {s: {x["language"]: x for x in r["language_tables"][s] if x["part"] == "test"} for s in SPLIT_SEEDS}
    tr = {x["language"]: x["class_counts"] for x in r["language_tables"][42] if x["part"] == "train"}
    m9.require(tr["en"] == {"positive": 19, "negative": 13, "neutral": 17, "mixed": 8}, 'tr["en"] == {"positive": 19, "negative": 13, "neutral": 17, "mixed": 8}')
    m9.require(all(0.73 <= round(lt[s]["es"]["tfidf_pred_equals_language_majority"], 2) <= 0.80 for s in SPLIT_SEEDS), 'all(0.73 <= round(lt[s]["es"]["tfidf_pred_equals_language_majority"], 2) <= 0.80 for s in SPLIT_SEEDS)')
    m9.require(all(lt[s]["ru"]["tfidf_pred_equals_language_majority"] >= 0.83 for s in SPLIT_SEEDS), 'all(lt[s]["ru"]["tfidf_pred_equals_language_majority"] >= 0.83 for s in SPLIT_SEEDS)')
    m9.require([round(lt[s]["en"]["tfidf_accuracy"], 2) for s in SPLIT_SEEDS] == [0.36, 0.69, 0.54], '[round(lt[s]["en"]["tfidf_accuracy"], 2) for s in SPLIT_SEEDS] == [0.36, 0.69, 0.54]')
    m9.require((len(en_all), int(en_all["tfidf_correct"].sum()), int(en_all["xlmr_correct"].sum())) == (40, 21, 34), '(len(en_all), int(en_all["tfidf_correct"].sum()), int(en_all["xlmr_correct"].sum())) == (40, 21, 34)')
    err = r["english_tfidf_error_types"]
    m9.require(err.get("positive->neutral", 0) + err.get("neutral->positive", 0) == 14 and sum(err.values()) == 19, 'err.get("positive->neutral", 0) + err.get("neutral->positive", 0) == 14 and sum(err.values()) == 19')
    m9.require(all(lt[s]["en"]["mean_char_ngram_coverage"] > lt[s]["ru"]["mean_char_ngram_coverage"] for s in SPLIT_SEEDS), 'all(lt[s]["en"]["mean_char_ngram_coverage"] > lt[s]["ru"]["mean_char_ngram_coverage"] for s in SPLIT_SEEDS)')
    m9.require(all(lt[s]["en"]["mean_confidence"] <= 0.35 for s in SPLIT_SEEDS), 'all(lt[s]["en"]["mean_confidence"] <= 0.35 for s in SPLIT_SEEDS)')
    m9.require(exp["selected"] == "char25_C10", 'exp["selected"] == "char25_C10"')
    t = exp["test"].groupby("config")[["test_macro_f1", "test_en_accuracy"]].mean().round(2)
    m9.require(t.loc["baseline"].tolist() == [0.59, 0.53] and t.loc["char25_C10"].tolist() == [0.62, 0.58], 't.loc["baseline"].tolist() == [0.59, 0.53] and t.loc["char25_C10"].tolist() == [0.62, 0.58]')
    better = exp["test"].pivot(index="split_seed", columns="config", values="test_macro_f1")
    m9.require(int((better["char25_C10"] > better["baseline"]).sum()) == 2, 'int((better["char25_C10"] > better["baseline"]).sum()) == 2')
    rel = r["xlmr_reliability"]
    m9.require(rel["xlmr_ahead_macro_f1_runs"] == 4 and rel["xlmr_ahead_en_accuracy_runs"] == 4, 'rel["xlmr_ahead_macro_f1_runs"] == 4 and rel["xlmr_ahead_en_accuracy_runs"] == 4')
    m9.require(rel["xlm_roberta"]["f1_mixed"]["min"] == 0.4 and rel["xlm_roberta"]["macro_f1"]["min"] == 0.758, 'rel["xlm_roberta"]["f1_mixed"]["min"] == 0.4 and rel["xlm_roberta"]["macro_f1"]["min"] == 0.758')


CONCLUSIONS = [
    "**1. Why TF-IDF struggles with English.** English is the only language whose training labels are spread "
    "across all four classes (M9 split: 19 positive, 13 negative, 17 neutral, 8 mixed). Spanish is mostly negative "
    "and Russian mostly neutral, and the character n-grams identify the language easily. On test records, 73-80% of "
    "the baseline's Spanish predictions and 83% of its Russian predictions are simply that language's most common "
    "label. That shortcut scores reasonably on Spanish and is useless on English, so English shows how little "
    "sentiment the model actually learned: English accuracy 0.36, 0.69 and 0.54 on the three splits (21 of 40 "
    "pooled; XLM-R 34 of 40). 14 of its 19 English errors are positive and neutral confused with each other, in "
    "both directions, and its average confidence on English test records is 0.32-0.35, barely above a four-way "
    "guess (0.25).",
    "",
    "Ruled out by the data: unseen vocabulary (English character-n-gram coverage is higher than Russian's, and "
    "records the model got right and wrong have the same coverage, out-of-vocabulary rate and similarity to the "
    "training data); negation and contrast words (the English records containing them were mostly classified "
    "correctly). Plausible but unproven: about two-thirds of the ~20,000 features occur in a single training "
    "record, and character n-grams never span two words, so 57 English training records give the model mainly "
    "topic and style fragments, not sentiment phrases. No English test record contained emoji, URLs or elongated "
    "spellings, so those were not a factor here.",
    "",
    "**2. Can the baseline be improved?** Only slightly, and not reliably. Seven configurations were declared "
    "before running and chosen on validation data only. Validation picked weaker regularisation (C=10, everything "
    "else unchanged). On the single test check afterwards, mean macro F1 rose from 0.59 to 0.62 and English "
    "accuracy from 0.53 to 0.58, but it was better on 2 splits and worse on 1. That is within the noise of 30-record "
    "test sets. Word n-grams did not help on validation. The original baseline was not replaced.",
    "",
    "**3. Is XLM-RoBERTa still the leading candidate?** Yes, as the leading *experimental* candidate. It had the "
    "higher macro F1 and the higher English accuracy in all 4 runs, with a gap of 0.13-0.32 macro F1 and 0.23-0.43 "
    "English accuracy. The gap is smaller on the new splits than on the M9 split, and its own macro F1 ranges "
    "0.76-0.86. Mixed is the hardest class for both models (XLM-R mixed F1 0.40-0.86, from only 3 mixed test "
    "records per split). Russian results swing widely (6 test records per split). The evidence does not support "
    "choosing a production model.",
    "",
    "**4. Next highest-value step.** More labelled data, not more tuning: a larger fixed test set (about 100 or "
    "more per language) with real numbers of mixed and Hindi records, labelled to the existing guide. Until then, "
    "keep comparing over several splits. A cheap follow-up that needs no new labels: stop _round() from writing the XLM-R "
    "learning rate as 0.0 in experiment configs (see section 3).",
]
LIMITATIONS = [
    "- One annotator, 196 records, no adjudication: label noise is unmeasured, and positive vs neutral is the "
    "kind of boundary where annotators disagree.",
    "- English pooled results reuse records across splits (a record can be in more than one test set), so the 40 "
    "pooled rows are not 40 independent records.",
    "- Validation sets have about 10 English records per split; choosing between 7 configurations on them is "
    "itself noisy. The C=10 result could easily fail to repeat.",
    "- The lexical cue flags are rough regular expressions, and none of the per-cue or per-class differences was "
    "significance-tested.",
    "- Two of the four XLM-R runs share the same test records; the run-to-run spread is a rough guide, not a "
    "confidence interval.",
    "- No transformer was retrained: the four existing runs were judged sufficient, and memory headroom in M10 was "
    "tight.",
    "- The saved validation-selected TF-IDF models contain character n-grams from training comments, like the M9 "
    "model; keep them local.",
]

if __name__ == "__main__":
    sys.exit(f"ERROR: {m9.RETIRED}")  # before argument parsing, so --help shows the reason too
