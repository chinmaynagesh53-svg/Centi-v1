"""M12: read-only reliability check of the saved M9/M10/M11 models. No training, no downloads.

Usage: python scripts/check_model_artifacts.py artifacts/experiments/m12_artifact_checks

For every saved model: load it, check label order and probability-column mapping, re-predict the saved
validation/test records and compare with the saved prediction file, and probe bad inputs.
Writes one JSON file of IDs and counts (never comment text). Model folders are hashed before and after.
"""
import argparse
import gc
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")  # never download
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from backend.app.models.tfidf_baseline import TfidfBaseline  # noqa: E402
from backend.app.schemas.sentiment import Prediction  # noqa: E402
from scripts import run_experiment_m9 as m9  # noqa: E402
from scripts import run_tfidf_investigation_m11 as m11  # noqa: E402
from scripts.validate_dataset import SENTIMENT_LABELS  # noqa: E402

EXP = ROOT / "artifacts" / "experiments"
PRED_COLUMNS = ["comment_id", "language", "sentiment", "split", "predicted"]
BAD_INPUTS = {"empty list": [], "empty string": [""], "whitespace": ["   "], "None": [None], "int": [3],
              "float NaN": [float("nan")], "bare string": "abc"}


def read(p: Path) -> pd.DataFrame:
    return pd.read_csv(p, dtype=str, keep_default_na=False)


def probe(predict) -> dict:
    out = {}
    for name, value in BAD_INPUTS.items():
        try:
            res = predict(value)
            out[name] = f"accepted: {len(res)} prediction(s)"
        except Exception as e:  # noqa: BLE001 - the exception type is the result being recorded
            out[name] = f"rejected: {type(e).__name__}"
    return out


def check_tfidf(folder: Path, texts: pd.Series, saved: pd.Series) -> dict:
    model = TfidfBaseline.load(folder)  # verifies hash, sklearn version and the four classes
    preds = model.predict(texts.tolist())
    for p in preds:
        m9.require(isinstance(p, Prediction) and set(p.probabilities) == set(SENTIMENT_LABELS), 'isinstance(p, Prediction) and set(p.probabilities) == set(SENTIMENT_LABELS)')
        m9.require(abs(sum(p.probabilities.values()) - 1) < 1e-6, 'abs(sum(p.probabilities.values()) - 1) < 1e-6')
        m9.require(p.label == max(p.probabilities, key=p.probabilities.get) and p.confidence == p.probabilities[p.label], 'p.label == max(p.probabilities, key=p.probabilities.get) and p.confidence == p.probabilities[p.label]')
    # Column mapping: probabilities must follow pipeline.classes_ order, not SENTIMENT_LABELS order.
    raw = model.pipeline.predict_proba(texts.tolist()[:1])[0]
    m9.require(all(preds[0].probabilities[c] == raw[i] for i, c in enumerate(model.pipeline.classes_)), 'all(preds[0].probabilities[c] == raw[i] for i, c in enumerate(model.pipeline.classes_))')
    got = [p.label for p in preds]
    mismatch = [i for i, g, s in zip(texts.index, got, saved) if g != s]
    return {"loaded": True, "classes_order": list(model.pipeline.classes_), "records": len(got),
            "matches_saved": len(got) - len(mismatch), "mismatched_ids": mismatch,
            "schema": "Prediction(label, confidence, probabilities) ok; probabilities sum to 1; label = argmax",
            "bad_inputs": probe(model.predict)}


def check_xlmr(folder: Path, texts: pd.Series, saved: pd.Series) -> dict:
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(folder)
    model = AutoModelForSequenceClassification.from_pretrained(folder).eval()
    id2label = {int(k): v for k, v in model.config.id2label.items()}
    order_ok = id2label == dict(enumerate(SENTIMENT_LABELS)) and model.config.label2id == {
        lab: i for i, lab in enumerate(SENTIMENT_LABELS)}

    @torch.no_grad()
    def predict(batch):  # the M9 inference procedure: same max_length, padding and batch size
        if isinstance(batch, str):
            batch = [batch]
        probs = []
        for i in range(0, len(batch), m9.EVAL_BATCH_SIZE):
            enc = tok(batch[i:i + m9.EVAL_BATCH_SIZE], truncation=True, max_length=m9.XLMR_CFG["max_length"],
                      padding=True, return_tensors="pt")
            probs.append(torch.softmax(model(**enc).logits, -1).numpy())
        return np.concatenate(probs) if probs else np.zeros((0, 4))

    probs = predict(texts.tolist())
    m9.require(probs.shape == (len(texts), 4) and np.allclose(probs.sum(1), 1, atol=1e-5), 'probs.shape == (len(texts), 4) and np.allclose(probs.sum(1), 1, atol=1e-5)')
    got = [id2label[int(j)] for j in probs.argmax(1)]
    mismatch = [i for i, g, s in zip(texts.index, got, saved) if g != s]
    result = {"loaded": True, "id2label_matches_SENTIMENT_LABELS": order_ok, "id2label": id2label,
              "records": len(got), "matches_saved": len(got) - len(mismatch), "mismatched_ids": mismatch,
              "probabilities": "softmax over 4 logits; columns mapped by config.id2label; rows sum to 1",
              "bad_inputs": probe(predict)}
    del model, tok
    gc.collect()
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    out = ap.parse_args().out
    out = (out if out.is_absolute() else ROOT / out).resolve()
    m9.require(out.is_relative_to(ROOT / "artifacts"), "output must be under artifacts/")
    m9.refuse_historical(out)
    if out.exists():
        sys.exit(f"ERROR: {out} already exists; choose a new folder")
    before = {d.name: m11.stream_hashes(d) for d in m9.HISTORICAL}

    df, _ = m9.build_dataset()
    text = df.set_index("comment_id")["text"]
    results = {}
    for name, _s, _t, d in m11.RUNS:
        for kind in ("tfidf_logreg", "xlm_roberta"):
            p = read(d / f"predictions_{kind}.csv")
            m9.require(list(p.columns) == PRED_COLUMNS and p["predicted"].isin(SENTIMENT_LABELS).all(), 'list(p.columns) == PRED_COLUMNS and p["predicted"].isin(SENTIMENT_LABELS).all()')
            texts = text.loc[p["comment_id"]]
            check = check_tfidf if kind == "tfidf_logreg" else check_xlmr
            print(f"checking {name}/{kind}", flush=True)
            results[f"{name}/{kind}"] = {"folder": str((d / kind).relative_to(ROOT)).replace("\\", "/"),
                                         "prediction_file_schema": "ok", **check(d / kind, texts, p["predicted"])}
    sel = read(EXP / "m11_tfidf_investigation" / "validation_experiments" / "test_predictions.csv")
    for s in m11.SPLIT_SEEDS:
        p = sel[(sel["config"] == "char25_C10") & (sel["split_seed"] == str(s))]
        d = EXP / "m11_tfidf_investigation" / "validation_experiments" / "models" / f"split{s}_char25_C10"
        results[f"M11 char25_C10 split{s}"] = {"folder": str(d.relative_to(ROOT)).replace("\\", "/"),
                                               **check_tfidf(d, text.loc[p["comment_id"]], p["predicted"])}

    after = {d.name: m11.stream_hashes(d) for d in m9.HISTORICAL}
    m9.require(after == before, "historical artifacts changed during the check")
    summary = {"models_checked": len(results),
               "all_loaded": all(r["loaded"] for r in results.values()),
               "all_predictions_match_saved": all(not r["mismatched_ids"] for r in results.values()),
               "historical_files_unchanged": {k: len(v) for k, v in after.items()},
               "finished": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    out.mkdir(parents=True)
    m9.write_json(out / "artifact_checks.json", {"summary": summary, "models": results})
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
