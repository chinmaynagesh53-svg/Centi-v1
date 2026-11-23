"""RETIRED M9 research experiment. The command line, main() and every stage refuse before reading or writing.
It trained TF-IDF + LogReg and XLM-RoBERTa on the 196 single-annotator Twitter/X batch records.
The module stays because other code imports its pure helpers, such as wilson().

Historical data: the TWX196- rows of the duplicates-resolved working file, label = label_1 (the user's own,
single-annotator label). Pilot rows are excluded (8 rejected duplicates; 56 lack provenance).
Console output and reports contain IDs, counts and metrics only, never comment text.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import os
import platform
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import sklearn  # noqa: E402

from backend.app.models.tfidf_baseline import TfidfBaseline  # noqa: E402
from backend.app.services.evaluation import (  # noqa: E402
    DEFAULT_RATIOS, DEFAULT_SEED, SPLITS, assess_adequacy, distributions, evaluate_predictions, find_leakage,
    split_dataset,
)
from scripts.evaluate_baseline import EvaluationRefused, _metrics_md, _round  # noqa: E402
from scripts.validate_dataset import SENTIMENT_LABELS, SUPPORTED_LANGUAGES, validate  # noqa: E402

ANN = ROOT / "data" / "annotations"
WORK = ANN / "working" / "review_01_duplicates_resolved.csv"
BATCH = ANN / "twitter_x_196_batch.csv"
KEPT_BATCH_COPIES = [f"TWX196-{n}" for n in ("033", "035", "086", "094", "110", "113", "122", "152")]
REJECTED_PILOTS = [f"TWX-{n}" for n in ("001", "004", "032", "033", "034", "035", "038", "063")]
PILOT_PROVENANCE = ["source_category", "collection_date", "permission_status", "anonymized", "collection_method"]

XLMR_ID = "FacebookAI/xlm-roberta-base"
XLMR_CFG = {"max_length": 128, "batch_size": 8, "epochs": 10, "learning_rate": 3e-5, "weight_decay": 0.01,
            "warmup_ratio": 0.1, "freeze_word_embeddings": True, "class_weighted_loss": "balanced",
            "checkpoint_selection": "best validation macro F1 (earliest epoch on ties)",
            "time_budget_minutes": 120}
MIN_MEMORY_GB = 5.0  # free RAM + free page file needed before loading XLM-R for training
# Settings fixed in code (not in XLMR_CFG); recorded in result_xlm_roberta.json under "fixed_in_code".
GRAD_CLIP_NORM = 1.0
EVAL_BATCH_SIZE = 16
# The split seed and the XLM-R training seed. M10 sets these for its repeated-seed runs.
SPLIT_SEED = DEFAULT_SEED
TRAIN_SEED = DEFAULT_SEED
# Finished experiments: never write into them (not even new files). Reproduce into a new folder.
HISTORICAL = [ROOT / "artifacts" / "experiments" / n
              for n in ("m9_single_review_196", "m10_error_analysis", "m11_tfidf_investigation")]


RETIRED = ("The M9-M11 experiments and their artifact checker are retired. Use eval_pipeline.py for current work; "
           "no fresh independent evaluation set exists yet.")


class IntegrityError(AssertionError):
    """A safeguard failed. Same type as the former asserts, but raised explicitly so python -O keeps it."""


def require(condition, message: str) -> None:
    """Integrity, immutability and output-safety checks; never use a bare assert for these (-O strips it)."""
    if not condition:
        raise IntegrityError(message)


def refuse_historical(out: Path) -> None:
    out = Path(out).resolve()
    for h in HISTORICAL:
        if out.is_relative_to(h.resolve()):
            sys.exit(f"ERROR: {h.name} is an immutable historical baseline; write to a new folder")


def seeds() -> dict:
    return {"split_seed": SPLIT_SEED, "train_seed": TRAIN_SEED}


def sklearn_settings(pipeline) -> dict:
    """Primitive pipeline parameters, split into those set in code and those left at the library default."""
    configured, defaulted = {}, {}
    steps = [(f"{s}__{n}", e) for s, u in pipeline.steps for n, e in getattr(u, "transformer_list", [(None, u)])]
    for step, est in ((s.removesuffix("__None"), e) for s, e in steps):
        default = type(est)().get_params()
        for k, v in est.get_params(deep=False).items():
            if callable(v):  # e.g. the preprocess function
                v = f"{v.__module__}.{v.__qualname__}"
            elif not (v is None or isinstance(v, (bool, int, float, str, tuple, list))):
                continue
            (configured if v != default.get(k) else defaulted)[f"{step}__{k}"] = v
    return {"configured": configured, "defaulted": defaulted}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_new(path: Path, content: str) -> None:
    with open(path, "x", encoding="utf-8", newline="") as f:  # "x": never overwrite
        f.write(content)


def write_json(path: Path, obj) -> None:
    write_new(path, json.dumps(_round(obj), indent=2, ensure_ascii=False) + "\n")


def dir_mb(path: Path) -> float:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) / 2**20


def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    """95% Wilson interval for a proportion such as accuracy; shows how noisy a tiny test set is."""
    if not n:
        return None
    p = k / n
    centre, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [(centre - half) / (1 + z * z / n), (centre + half) / (1 + z * z / n)]


def build_dataset() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (dataset, manifest). Source files are only read. Asserts every selection rule."""
    raise EvaluationRefused(RETIRED)
    read = lambda p: pd.read_csv(p, dtype=str, keep_default_na=False)  # noqa: E731
    work, batch = read(WORK), read(BATCH)
    require(work["comment_id"].is_unique and len(work) == 260, 'work["comment_id"].is_unique and len(work) == 260')
    is_batch = work["comment_id"].str.startswith("TWX196-")
    rows = work[is_batch]
    require(len(rows) == 196 and set(rows["comment_id"]) == set(batch["comment_id"]), 'len(rows) == 196 and set(rows["comment_id"]) == set(batch["comment_id"])')
    src = batch.set_index("comment_id").loc[rows["comment_id"]]
    require((rows["text"].values == src["text"].values).all(), "text differs from batch source")
    require((rows["language"].values == src["language"].values).all(), "language differs from batch source")
    require((rows["annotator_1"] == "reviewer_1").all() and rows["label_1"].isin(SENTIMENT_LABELS).all(), '(rows["annotator_1"] == "reviewer_1").all() and rows["label_1"].isin(SENTIMENT_LABELS).all()')
    require((rows[["annotator_2", "label_2", "adjudicator", "adjudicated_label"]] == "").all().all(), '(rows[["annotator_2", "label_2", "adjudicator", "adjudicated_label"]] == "").all().all()')
    require(set(KEPT_BATCH_COPIES) <= set(rows["comment_id"]), 'set(KEPT_BATCH_COPIES) <= set(rows["comment_id"])')
    require(set(work.loc[work["review_status"] == "rejected", "comment_id"]) == set(REJECTED_PILOTS), 'set(work.loc[work["review_status"] == "rejected", "comment_id"]) == set(REJECTED_PILOTS)')

    df = pd.DataFrame({"comment_id": rows["comment_id"], "text": rows["text"], "language": rows["language"],
                       "sentiment": rows["label_1"]}).sort_values("comment_id").reset_index(drop=True)
    errors, _ = validate(df)  # includes duplicate-ID and duplicate-text checks
    require(not errors, errors)

    pilots = work[~is_batch]
    require(pilots["comment_id"].str.startswith("TWX-").all() and len(pilots) == 64, 'pilots["comment_id"].str.startswith("TWX-").all() and len(pilots) == 64')
    reasons = {}
    for _, r in pilots.iterrows():
        if r["comment_id"] in REJECTED_PILOTS:
            reasons[r["comment_id"]] = "rejected pilot duplicate (batch copy kept instead)"
        else:
            missing = [c for c in PILOT_PROVENANCE if not r[c]]
            require(missing, r["comment_id"])  # every remaining pilot lacks provenance today
            reasons[r["comment_id"]] = "pilot record without provenance: missing " + ", ".join(missing)
    included = df.assign(included="yes", exclusion_reason="", source_file=str(BATCH.relative_to(ROOT)),
                         label_source="label_1 (reviewer_1, single annotator, not adjudicated)",
                         working_file=str(WORK.relative_to(ROOT)),
                         text_sha256=df["text"].map(lambda t: hashlib.sha256(t.encode("utf-8")).hexdigest()))
    excluded = pd.DataFrame({"comment_id": list(reasons), "included": "no", "exclusion_reason": list(reasons.values()),
                             "language": pilots.set_index("comment_id").loc[list(reasons), "language"].values,
                             "source_file": "pilot (no source file recorded)", "working_file": str(WORK.relative_to(ROOT))})
    manifest = pd.concat([included.drop(columns="text"), excluded], ignore_index=True).fillna("")
    manifest = manifest[["comment_id", "included", "exclusion_reason", "language", "sentiment", "label_source",
                         "source_file", "working_file", "text_sha256"]]
    return df, manifest


def load_split(out: Path, df: pd.DataFrame) -> pd.Series:
    """Re-read the saved split and check it still matches the data and the seeded split."""
    raise EvaluationRefused(RETIRED)
    saved = pd.read_csv(out / "split_manifest.csv", dtype=str, keep_default_na=False).set_index("comment_id")
    split = saved.loc[df["comment_id"], "split"].set_axis(df.index)
    require(len(saved) == len(df) and (split == split_dataset(df, seed=SPLIT_SEED)).all(), 'len(saved) == len(df) and (split == split_dataset(df, seed=SPLIT_SEED)).all()')
    require(not find_leakage(df, split), 'not find_leakage(df, split)')
    return split


def stage_tfidf(out: Path) -> None:
    raise EvaluationRefused(RETIRED)
    if out.exists():
        sys.exit(f"ERROR: {out} already exists; choose a new folder")
    df, manifest = build_dataset()
    split = split_dataset(df, seed=SPLIT_SEED)
    out.mkdir(parents=True)
    manifest.to_csv(out / "dataset_manifest.csv", index=False, encoding="utf-8", mode="x")
    df[["comment_id", "language", "sentiment"]].assign(split=split).to_csv(
        out / "split_manifest.csv", index=False, encoding="utf-8", mode="x")
    split = load_split(out, df)
    parts = {s: df[split == s] for s in SPLITS}

    t0 = time.perf_counter()
    model = TfidfBaseline.train(parts["train"])
    train_s = time.perf_counter() - t0
    results, preds = {}, []
    for name in ("validation", "test"):
        t0 = time.perf_counter()
        p = [x.label for x in model.predict(parts[name]["text"].tolist())]
        results[name] = {"inference_seconds": time.perf_counter() - t0, **evaluate_predictions(parts[name], p)}
        preds.append(parts[name][["comment_id", "language", "sentiment"]].assign(split=name, predicted=p))
    model.save(out / "tfidf_logreg", training_rows=len(parts["train"]))
    pd.concat(preds).to_csv(out / "predictions_tfidf_logreg.csv", index=False, encoding="utf-8", mode="x")
    params = model.pipeline.get_params()
    write_json(out / "result_tfidf_logreg.json", {
        "model": "tfidf_logreg", "status": "trained",
        "config": {k: params[k] for k in ("tfidf__analyzer", "tfidf__ngram_range", "tfidf__sublinear_tf",
                                          "clf__C", "clf__class_weight", "clf__max_iter")},
        "settings": sklearn_settings(model.pipeline), "seeds": {"split_seed": SPLIT_SEED},
        "executed": {"vocabulary_size": len(model.pipeline["tfidf"].vocabulary_),
                     "lr_iterations": int(model.pipeline["clf"].n_iter_.max()),
                     "lr_converged": bool(model.pipeline["clf"].n_iter_.max() < model.pipeline["clf"].max_iter),
                     "classes_order": list(model.pipeline.classes_)},
        "train_seconds": train_s, "artifact": "tfidf_logreg/", "artifact_mb": dir_mb(out / "tfidf_logreg"),
        "validation": results["validation"], "test": results["test"]})
    print(f"tfidf: {len(df)} records used, {int((manifest['included'] == 'no').sum())} excluded; "
          f"test accuracy {results['test']['overall']['accuracy']:.4f}, "
          f"macro F1 {results['test']['overall']['macro_f1']}")


def stage_xlmr(out: Path) -> None:
    raise EvaluationRefused(RETIRED)
    import psutil
    import torch
    from huggingface_hub import snapshot_download
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

    if (out / "result_xlm_roberta.json").exists():
        sys.exit("ERROR: XLM-R result already exists")
    df, _ = build_dataset()
    split = load_split(out, df)
    parts = {s: df[split == s] for s in SPLITS}
    mem = psutil.virtual_memory().available / 2**30 + psutil.swap_memory().free / 2**30
    if mem < MIN_MEMORY_GB:
        write_json(out / "result_xlm_roberta.json", {
            "model": "xlm_roberta", "status": "not_trained",
            "reason": f"only {mem:.1f} GB free RAM + page file (< {MIN_MEMORY_GB} GB needed); not attempted"})
        print("xlmr: not trained, insufficient memory")
        return

    torch.manual_seed(TRAIN_SEED)
    np.random.seed(TRAIN_SEED)
    torch.set_num_threads(os.cpu_count() or 1)
    # Downloaded beforehand with these patterns; local_files_only keeps this stage offline.
    local = snapshot_download(XLMR_ID, local_files_only=True, allow_patterns=[
        "config.json", "sentencepiece.bpe.model", "tokenizer.json", "tokenizer_config.json", "model.safetensors"])
    labels = SENTIMENT_LABELS
    tok = AutoTokenizer.from_pretrained(local)
    model = AutoModelForSequenceClassification.from_pretrained(
        local, num_labels=4, id2label=dict(enumerate(labels)), label2id={l: i for i, l in enumerate(labels)})
    if XLMR_CFG["freeze_word_embeddings"]:  # 192M of 278M parameters; freezing keeps optimiser memory ~2 GB lower
        model.roberta.embeddings.word_embeddings.weight.requires_grad_(False)
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())

    def encode(texts):
        return tok(texts, truncation=True, max_length=XLMR_CFG["max_length"], padding=True, return_tensors="pt")

    lengths = [len(tok(t)["input_ids"]) for t in df["text"]]
    truncated = int(sum(n > XLMR_CFG["max_length"] for n in lengths))

    @torch.no_grad()
    def predict(texts):
        model.eval()
        out_labels = []
        for i in range(0, len(texts), EVAL_BATCH_SIZE):
            out_labels += [labels[j] for j in model(**encode(texts[i:i + EVAL_BATCH_SIZE])).logits.argmax(-1).tolist()]
        return out_labels

    train = parts["train"]
    y = torch.tensor([labels.index(s) for s in train["sentiment"]])
    counts = torch.bincount(y, minlength=4).float()
    loss_fn = torch.nn.CrossEntropyLoss(weight=len(y) / (4 * counts))  # same idea as class_weight="balanced"
    bs, epochs = XLMR_CFG["batch_size"], XLMR_CFG["epochs"]
    steps = math.ceil(len(train) / bs) * epochs
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],
                            lr=XLMR_CFG["learning_rate"], weight_decay=XLMR_CFG["weight_decay"])
    sched = get_linear_schedule_with_warmup(opt, int(steps * XLMR_CFG["warmup_ratio"]), steps)
    gen = torch.Generator().manual_seed(TRAIN_SEED)
    texts = train["text"].tolist()

    staging = out / f".xlm_roberta.incomplete-{os.getpid()}"
    staging.mkdir()
    history, best, stopped = [], None, None
    t_start = time.perf_counter()
    for epoch in range(1, epochs + 1):
        t0 = time.perf_counter()
        model.train()
        order = torch.randperm(len(texts), generator=gen).tolist()
        total_loss = 0.0
        for i in range(0, len(order), bs):
            idx = order[i:i + bs]
            loss = loss_fn(model(**encode([texts[j] for j in idx])).logits, y[idx])
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), GRAD_CLIP_NORM)
            opt.step(), sched.step(), opt.zero_grad()
            total_loss += loss.item() * len(idx)
        val = evaluate_predictions(parts["validation"], predict(parts["validation"]["text"].tolist()))["overall"]
        epoch_s = time.perf_counter() - t0
        history.append({"epoch": epoch, "train_loss": total_loss / len(texts), "seconds": epoch_s,
                        "validation_accuracy": val["accuracy"], "validation_macro_f1": val["macro_f1"]})
        print(f"xlmr epoch {epoch}: {epoch_s:.0f}s, val macro F1 {val['macro_f1']}, "
              f"RAM free {psutil.virtual_memory().available / 2**30:.1f} GB", flush=True)
        score = val["macro_f1"] if val["macro_f1"] is not None else -1.0
        if best is None or score > best[1]:
            best = (epoch, score)
            model.save_pretrained(staging)  # overwrites only this run's own staging folder
        elapsed_min = (time.perf_counter() - t_start) / 60
        if epoch < epochs and elapsed_min + epoch_s / 60 > XLMR_CFG["time_budget_minutes"]:
            stopped = f"stopped after epoch {epoch}: next epoch would exceed the time budget"
            break
    train_s = time.perf_counter() - t_start

    del model, opt, sched
    gc.collect()
    model = AutoModelForSequenceClassification.from_pretrained(staging)
    tok.save_pretrained(staging)
    results, preds = {}, []
    for name in ("validation", "test"):
        t0 = time.perf_counter()
        p = predict(parts[name]["text"].tolist())
        results[name] = {"inference_seconds": time.perf_counter() - t0, **evaluate_predictions(parts[name], p)}
        preds.append(parts[name][["comment_id", "language", "sentiment"]].assign(split=name, predicted=p))
    staging.rename(out / "xlm_roberta")
    pd.concat(preds).to_csv(out / "predictions_xlm_roberta.csv", index=False, encoding="utf-8", mode="x")
    write_json(out / "result_xlm_roberta.json", {
        "model": "xlm_roberta", "status": "trained", "base_model": XLMR_ID,
        "base_model_revision": Path(local).name, "config": XLMR_CFG, "seeds": seeds(),
        "fixed_in_code": {"optimizer": "torch.optim.AdamW (default betas/eps)", "grad_clip_norm": GRAD_CLIP_NORM,
                          "scheduler": "linear warmup then linear decay", "eval_batch_size": EVAL_BATCH_SIZE,
                          "padding": "longest in batch", "truncation": True, "train_shuffle": "torch.randperm, seeded"},
        "executed": {"epochs_run": len(history), "total_steps": steps,
                     "warmup_steps": int(steps * XLMR_CFG["warmup_ratio"]), "torch_threads": torch.get_num_threads(),
                     "label_order": labels},
        "parameters": {"total": total, "trainable": trainable},
        "token_lengths": {"max": max(lengths), "median": float(np.median(lengths)), "truncated_records": truncated},
        "best_epoch": best[0], "early_stop": stopped, "history": history, "train_seconds": train_s,
        "artifact": "xlm_roberta/", "artifact_mb": dir_mb(out / "xlm_roberta"),
        "validation": results["validation"], "test": results["test"]})
    print(f"xlmr: best epoch {best[0]}, test accuracy {results['test']['overall']['accuracy']:.4f}, "
          f"macro F1 {results['test']['overall']['macro_f1']}")


LIMITATIONS = [
    "All 196 labels come from one annotator (reviewer_1, the project owner). No record was labelled by a second "
    "person or adjudicated, and none is approved under the annotation workflow (all remain `pending`). "
    "Label noise cannot be measured.",
    "The test split has 30 records (3 mixed, 0 Hindi). One record changes accuracy by 3.3 points; see the 95% "
    "intervals. Differences between the two models of this size are not evidence that one is better.",
    "Hindi has 3 records in total (all in training). No Hindi performance can be claimed. Russian has 6 test "
    "records and Spanish 10; per-language numbers are indicative only.",
    "The mixed class has 21 records (3 validation, 3 test). Mixed-class metrics are not meaningful.",
    "The dataset is below the project's 400-record heuristic; the canonical evaluation script would refuse it "
    "without --allow-small.",
    "All records are from one source (Twitter/X), collected by one person; results may not transfer to other sources.",
    "Records are marked anonymized=no and the privacy review is not done. Both trained models may retain personal "
    "details from the text (TF-IDF stores character n-grams; the transformer may memorise). Keep this folder "
    "local; do not deploy or share the models.",
    "XLM-RoBERTa was fine-tuned with its 192M-parameter word-embedding matrix frozen (to fit CPU memory); "
    "the encoder layers and the classification head were trained. No hyperparameter search was run for either model.",
    "Overall four-class metrics say nothing about mixed-sentiment breakdown quality.",
    "Leakage checks cover identical IDs and identical text (ignoring case/whitespace), not near-duplicates.",
]


def stage_report(out: Path) -> None:
    raise EvaluationRefused(RETIRED)
    df, manifest = build_dataset()
    split = load_split(out, df)
    models = {}
    for name in ("tfidf_logreg", "xlm_roberta"):
        p = out / f"result_{name}.json"
        models[name] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"status": "not_run"}
    for m in models.values():
        if m["status"] == "trained":
            o = m["test"]["overall"]
            m["test_accuracy_95ci"] = wilson(round(o["accuracy"] * o["records"]), o["records"])
    warnings = assess_adequacy(df, split)
    excluded = manifest[manifest["included"] == "no"]
    metrics = {
        "experiment": "M9 research experiment (single-annotator, not approved data)",
        "suitability": "research only; not suitable for production or for model selection",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "records": {"used": len(df), "excluded": len(excluded),
                    "excluded_by_reason": {"rejected pilot duplicate": int(excluded["exclusion_reason"].str.startswith("rejected").sum()),
                                           "pilot without provenance": int(excluded["exclusion_reason"].str.startswith("pilot").sum())},
                    "kept_batch_duplicate_copies": KEPT_BATCH_COPIES},
        "annotation": {"annotators": 1, "label_column": "label_1", "adjudicated": 0, "approved": 0,
                       "review_status": "pending (all)", "independent_verification": "none"},
        "privacy": {"anonymized": "no (all 196)", "privacy_review": "not done",
                    "processing": "local CPU only; no text sent to any external service"},
        "split": {"seed": SPLIT_SEED, "train_seed": TRAIN_SEED, "ratios": DEFAULT_RATIOS, "function": "backend.app.services.evaluation.split_dataset",
                  "distributions": distributions(df, split), "leakage_check": "passed"},
        "insufficient_data_warnings": warnings,
        "models": models,
        "reproducibility": {
            "python": platform.python_version(), "platform": platform.platform(), "cpu_threads": os.cpu_count(),
            "sklearn": sklearn.__version__, **_ml_versions(),
            "source_sha256": {str(BATCH.relative_to(ROOT)): sha256(BATCH), str(WORK.relative_to(ROOT)): sha256(WORK)},
            "script": str(Path(__file__).relative_to(ROOT)), "script_sha256": sha256(Path(__file__)),
            "commands": [f"python scripts/run_experiment_m9.py {s} {out.relative_to(ROOT).as_posix()}"
                         for s in ("tfidf", "xlmr", "report")]},
        "limitations": LIMITATIONS,
    }
    write_json(out / "metrics.json", metrics)
    write_json(out / "training_config.json", {k: metrics[k] for k in ("split", "reproducibility")} | {
        "tfidf_logreg": models["tfidf_logreg"].get("config"), "xlm_roberta": models["xlm_roberta"].get("config"),
        "xlm_roberta_base": XLMR_ID, "xlm_roberta_revision": models["xlm_roberta"].get("base_model_revision")})
    write_new(out / "evaluation_report.md", render(json.loads((out / "metrics.json").read_text(encoding="utf-8"))))
    print(f"report written: {len(df)} used, {len(excluded)} excluded, {len(warnings)} data warnings")


def _ml_versions() -> dict:
    try:
        import torch
        import transformers
        return {"torch": torch.__version__, "transformers": transformers.__version__}
    except ImportError:
        return {}


def _ci(m: dict) -> str:
    ci = m.get("test_accuracy_95ci")
    return f"{ci[0]:.2f}–{ci[1]:.2f}" if ci else "n/a"


def render(r: dict) -> str:
    rec, d = r["records"], r["split"]["distributions"]
    lines = ["# M9 experiment: TF-IDF + LogReg vs XLM-RoBERTa on 196 single-annotator records", "",
             "**RESEARCH ONLY.** The labels come from one annotator and have not been approved, adjudicated or "
             "privacy-reviewed. The test split has 30 records. These numbers cannot support model selection "
             "or production use.", "",
             "## Data", "",
             f"- Records used: **{rec['used']}** (Twitter/X batch, `TWX196-001`…`TWX196-196`), including the 8 "
             "batch copies kept when pilot duplicates were resolved: " + ", ".join(rec["kept_batch_duplicate_copies"]),
             f"- Records excluded: **{rec['excluded']}**: " + "; ".join(f"{v} {k}" for k, v in rec["excluded_by_reason"].items()),
             "- Pilot records lack source, collection date, permission, anonymisation and collection-method "
             "metadata, so they cannot be used without inventing it. No duplicate comment is counted twice.",
             "- Labels: `label_1` from a single annotator (reviewer_1). No second annotator, no adjudication; all "
             "records are still `pending`. **Not independently verified.**",
             "- Privacy: all records `anonymized=no`; processed locally only. See `dataset_manifest.csv` for every ID, "
             "source file and exclusion reason (no text).", "",
             f"## Split (seed {r['split']['seed']}, 70/15/15, stratified by label)", "",
             "| Split | Rows | " + " | ".join(SENTIMENT_LABELS + SUPPORTED_LANGUAGES) + " |",
             "|---" * (2 + len(SENTIMENT_LABELS) + len(SUPPORTED_LANGUAGES)) + "|"]
    for name, dist in d.items():
        lines.append(f"| {name} | {dist['rows']} | " + " | ".join(
            str(c) for c in list(dist["sentiment"].values()) + list(dist["language"].values())) + " |")
    lines += ["", "Both models use exactly this split (`split_manifest.csv`). Training-set scores are not reported.", "",
              "## Summary (held-out test, 30 records)", "",
              "| Model | Status | Accuracy | 95% interval | Macro F1 | Train time (s) | Test inference (s) | Artifact (MB) |",
              "|---|---|---|---|---|---|---|---|"]
    for name, m in r["models"].items():
        if m["status"] != "trained":
            lines.append(f"| {name} | {m['status']}: {m.get('reason', '')} | | | | | | |")
            continue
        o = m["test"]["overall"]
        lines.append(f"| {name} | trained | {o['accuracy']:.4f} | {_ci(m)} | {o['macro_f1']} | {m['train_seconds']:.1f} "
                     f"| {m['test']['inference_seconds']:.3f} | {m['artifact_mb']:.1f} |")
    for name, m in r["models"].items():
        if m["status"] != "trained":
            continue
        lines += ["", f"## {name}", "", f"Configuration: `{json.dumps(m['config'])}`", ""]
        if name == "xlm_roberta":
            lines += [f"Parameters: {m['parameters']['trainable']:,} trainable of {m['parameters']['total']:,}. "
                      f"Best epoch {m['best_epoch']} (by validation macro F1). Early stop: {m['early_stop'] or 'no'}. "
                      f"Records over {m['config']['max_length']} tokens (truncated): {m['token_lengths']['truncated_records']}.", "",
                      "| Epoch | Train loss | Val accuracy | Val macro F1 | Seconds |", "|---|---|---|---|---|"]
            lines += [f"| {h['epoch']} | {h['train_loss']:.4f} | {h['validation_accuracy']:.4f} | "
                      f"{h['validation_macro_f1']} | {h['seconds']:.0f} |" for h in m["history"]] + [""]
        lines += ["### Validation (used for checkpoint selection; not the final result)", ""] + _metrics_md(m["validation"])
        lines += ["", "### Held-out test", ""] + _metrics_md(m["test"])
    lines += ["", "## Insufficient-data warnings", ""] + [f"- {w}" for w in r["insufficient_data_warnings"]]
    lines += ["", "## Limitations", ""] + [f"- {x}" for x in r["limitations"]]
    rp = r["reproducibility"]
    lines += ["", "## Reproducibility", "", "Commands:", ""] + [f"    {c}" for c in rp["commands"]] + [
        "", f"- Script `{rp['script']}` sha256 `{rp['script_sha256'][:16]}…`",
        f"- Python {rp['python']}, scikit-learn {rp['sklearn']}, torch {rp.get('torch')}, "
        f"transformers {rp.get('transformers')}, {rp['cpu_threads']} CPU threads, {rp['platform']}"] + [
        f"- Source `{k}` sha256 `{v[:16]}…`" for k, v in rp["source_sha256"].items()]
    return "\n".join(lines) + "\n"


def main() -> None:
    raise EvaluationRefused(RETIRED)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("stage", choices=["tfidf", "xlmr", "report"])
    ap.add_argument("output_dir", type=Path)
    a = ap.parse_args()
    out = a.output_dir if a.output_dir.is_absolute() else ROOT / a.output_dir
    require(out.resolve().is_relative_to((ROOT / "artifacts").resolve()), "output must be under artifacts/ (gitignored)")
    refuse_historical(out)
    {"tfidf": stage_tfidf, "xlmr": stage_xlmr, "report": stage_report}[a.stage](out)


if __name__ == "__main__":
    sys.exit(f"ERROR: {RETIRED}")  # before argument parsing, so --help shows the reason too
