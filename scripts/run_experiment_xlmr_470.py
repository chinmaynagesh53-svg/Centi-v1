"""EXPERIMENTAL XLM-RoBERTa (FacebookAI/xlm-roberta-base) four-class run on the 470 approved English records
of review_22_en_approved.csv + twx384_08_approved.csv. NOT production training, NOT model selection.

Usage (from D:\\Centi-v1):
    (check is RETIRED: it refuses before reading, see consumed_registry.HISTORICAL_RETIRED)
    (train is BLOCKED: it refuses before reading anything, see eval_pipeline.TRAINING_BLOCKED)

Isolation: writes only to artifacts/experiments/experimental_xlmr_470/ (refuses if it exists), never
writes training_provenance.json (so eval_pipeline.py cannot evaluate it), never reads data/evaluation/.
HISTORICAL: its inputs are consumed, so check and train refuse before reading. train() and the helpers stay
because run_xlmr_train_validate.py imports them.
Pool = export_canonical() per file exactly as annotation_readiness.build_report (approved, two annotators,
every check passed, single-reviewed excluded), English only, cross-file duplicate guard empty.
Split = official split_dataset(seed 42, 70/15/15): fit on train, epoch chosen on validation, test scored once.
The training loop mirrors XlmRoberta.train() and xlm_roberta.CONFIG; it exists only because that method
neither records losses nor accepts a separate validation set. Outputs IDs, counts and metrics, never text.
Exit: 0 ok, 1 refused.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.update(HF_HOME=str(ROOT / ".cache" / "huggingface"), HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                  TMP=str(ROOT / "logs"), TEMP=str(ROOT / "logs"))
sys.path.insert(0, str(ROOT))

import hashlib, json, math, platform, threading, time  # noqa: E401,E402
from datetime import datetime, timezone  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from backend.app.models import xlm_roberta as xr  # noqa: E402
from backend.app.services.annotation import DATA_USE_NOTICE  # noqa: E402
from backend.app.services.evaluation import (  # noqa: E402
    assess_adequacy, distributions, evaluate_predictions, find_leakage, split_dataset)
from scripts import consumed_registry as cr  # noqa: E402
from scripts.annotation_readiness import audit_annotation_file  # noqa: E402
from scripts.audit_cross_batch_duplicates import cross_batch_problems, find_cross_duplicates, load_batch  # noqa: E402
from scripts.eval_pipeline import TRAINING_BLOCKED  # noqa: E402
from scripts.validate_dataset import SENTIMENT_LABELS, load_dataset, validate  # noqa: E402

W = ROOT / "data" / "annotations" / "working"
INPUTS = [W / "review_22_en_approved.csv", W / "twx384_08_approved.csv"]
OUT = ROOT / "artifacts" / "experiments" / "experimental_xlmr_470"
EXPECTED = {"positive": 136, "negative": 139, "neutral": 107, "mixed": 88}
SEED = 42
CFG = dict(xr.CONFIG, seed=SEED, validation_fraction=None,
           validation_source="official split_dataset validation part (not a slice of train)")
# untouched-by-this-run files, hashed before and after (canonical inputs, pending TWX622 batch)
GUARDED = INPUTS + [W / "twx622_05_owner_risk_registered.csv", W / "twx622_04_adjudicated.csv"]
NOTICE = ("EXPERIMENTAL - NOT PRODUCTION APPROVED. Internal split of 470 records, no protected evaluation set, "
          "readiness audit NOT READY; results cannot support production readiness or model selection.")
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()  # noqa: E731


class Refused(Exception):
    pass


def require(ok, msg):
    if not ok:
        raise Refused(msg)


def build_pool() -> dict:
    """The eligible English pool, verified against EXPECTED, with hashes and disclosures. Raises Refused."""
    raise Refused(cr.HISTORICAL_RETIRED)
    hashes = {str(p.relative_to(ROOT)): sha(p) for p in INPUTS}
    pools, sources = [], {}
    for p in INPUTS:
        df = load_dataset(p)
        _, pool = audit_annotation_file(df, include_single=False)  # official: never single-reviewed
        require(len(pool) and (pool["language"] == "en").all(), f"{p.name}: eligible pool empty or not all English")
        rec = df.set_index("comment_id").loc[pool["comment_id"]]
        require((rec["review_status"] == "approved").all(), f"{p.name}: a pooled record is not approved")
        require((rec["uncertain"] != "yes").all(), f"{p.name}: a pooled record is uncertain")
        cats = rec["source_category"].str.casefold()
        require(not cats.str.contains("synthetic").any(), f"{p.name}: a pooled record is synthetic")
        sources[p.name] = {"records": len(pool), "source_category": {k: int(v) for k, v in rec["source_category"].value_counts().items()}}
        pools.append(pool)
    batches = {p.name: load_batch(p) for p in INPUTS}
    pairs, cross = find_cross_duplicates(batches), cross_batch_problems(batches)
    require(not pairs and not cross, f"cross-file duplicates/ID problems: {len(pairs)} pairs, {cross}")
    pool = pd.concat(pools, ignore_index=True).sort_values("comment_id").reset_index(drop=True)
    errors, _ = validate(pool)
    require(not errors, "combined pool fails validation: " + "; ".join(errors))
    counts = {lb: int((pool["sentiment"] == lb).sum()) for lb in SENTIMENT_LABELS}
    require(counts == EXPECTED and len(pool) == 470, f"pool {counts} (total {len(pool)}) != expected {EXPECTED}")
    require(not pool["comment_id"].str.startswith("TWX622").any(), "a TWX622 record is in the pool")
    keys = "\n".join(f"{i}:{hashlib.sha256(t.encode('utf-8')).hexdigest()}" for i, t in zip(pool["comment_id"], pool["text"]))
    return {"pool": pool, "hashes": hashes, "counts": counts,
            "sources": sources, "pool_sha256": hashlib.sha256(keys.encode()).hexdigest()}


def make_split(pool: pd.DataFrame) -> pd.Series:
    raise Refused(cr.HISTORICAL_RETIRED)
    split = split_dataset(pool, seed=SEED)
    require(not find_leakage(pool, split), "split leaks")
    return split


class Monitor(threading.Thread):
    """Samples CPU, RAM, page file, process memory and disk every `every` s into OUT/resource_usage.csv."""

    def __init__(self, path: Path, every: float = 20.0):
        super().__init__(daemon=True)
        import psutil
        self.ps, self.proc, self.path, self.every, self.stop, self.rows = psutil, psutil.Process(), path, every, threading.Event(), []
        self.f = open(path, "x", encoding="utf-8", newline="")
        self.f.write("utc,phase,cpu_percent,ram_available_gb,ram_used_percent,pagefile_used_gb,process_rss_gb,disk_free_gb\n")
        self.phase = "start"

    def sample(self):
        vm, sw = self.ps.virtual_memory(), self.ps.swap_memory()
        row = [_now(), self.phase, self.ps.cpu_percent(None), vm.available / 2**30, vm.percent, sw.used / 2**30,
               self.proc.memory_info().rss / 2**30, self.ps.disk_usage(str(ROOT)).free / 2**30]
        self.rows.append(row)
        self.f.write(",".join(x if isinstance(x, str) else f"{x:.2f}" for x in row) + "\n")
        self.f.flush()

    def run(self):
        while not self.stop.wait(self.every):
            self.sample()

    def summary(self) -> dict:
        a = np.array([r[2:] for r in self.rows], dtype=float)
        return {"samples": len(a), "interval_seconds": self.every, "cpu_percent_mean": a[:, 0].mean(),
                "cpu_percent_max": a[:, 0].max(), "ram_available_gb_min": a[:, 1].min(),
                "ram_used_percent_max": a[:, 2].max(), "pagefile_used_gb_max": a[:, 3].max(),
                "process_rss_gb_max": a[:, 4].max(), "disk_free_gb_min": a[:, 5].min()}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ce(probs: list[dict], y: list[str], weight: dict | None = None) -> float:
    """Mean cross-entropy from softmax scores (weighted mean if `weight`, as torch CrossEntropyLoss does)."""
    lp = np.array([-math.log(max(p[t], 1e-15)) for p, t in zip(probs, y)])
    w = np.array([weight[t] for t in y]) if weight else np.ones(len(y))
    return float((lp * w).sum() / w.sum())


def train(tr: pd.DataFrame, va: pd.DataFrame, log) -> tuple[xr.XlmRoberta, list[dict], dict]:
    """Same procedure as XlmRoberta.train(), with va as the validation set and losses recorded."""
    raise Refused(TRAINING_BLOCKED)
    import psutil
    import torch
    from transformers import get_linear_schedule_with_warmup

    mem = psutil.virtual_memory().available / 2**30 + psutil.swap_memory().free / 2**30
    require(mem >= xr.MIN_MEMORY_GB, f"only {mem:.1f} GB free RAM + page file (< {xr.MIN_MEMORY_GB}); not attempted")
    torch.manual_seed(SEED)
    tok, model, revision = xr.load_base()
    model.roberta.embeddings.word_embeddings.weight.requires_grad_(False)  # CONFIG freeze_word_embeddings
    self = xr.XlmRoberta(tok, model, {"config": CFG})
    y = torch.tensor([SENTIMENT_LABELS.index(s) for s in tr["sentiment"]])
    cw = len(y) / (4 * torch.bincount(y, minlength=4).float())  # "balanced" class weights, training part only
    loss_fn = torch.nn.CrossEntropyLoss(weight=cw)
    weight = dict(zip(SENTIMENT_LABELS, cw.tolist()))
    bs, epochs = CFG["batch_size"], CFG["epochs"]
    steps = math.ceil(len(tr) / bs) * epochs
    trainable = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(trainable, lr=CFG["learning_rate"], weight_decay=CFG["weight_decay"])
    sched = get_linear_schedule_with_warmup(opt, int(steps * CFG["warmup_ratio"]), steps)
    gen = torch.Generator().manual_seed(SEED)
    texts, frozen = tr["text"].tolist(), {n for n, p in model.named_parameters() if not p.requires_grad}
    vt, vy = va["text"].tolist(), va["sentiment"].tolist()
    history, best = [], None
    for epoch in range(1, epochs + 1):
        t0, losses = time.perf_counter(), []
        model.train()
        order = torch.randperm(len(texts), generator=gen).tolist()
        for i in range(0, len(order), bs):
            idx = order[i:i + bs]
            loss = loss_fn(model(**self._encode([texts[j] for j in idx])).logits, y[idx])
            loss.backward()
            torch.nn.utils.clip_grad_norm_(trainable, CFG["grad_clip_norm"])
            opt.step(), sched.step(), opt.zero_grad()
            losses.append((loss.item(), len(idx)))
        pv = self.predict(vt)
        m = evaluate_predictions(va, [p.label for p in pv])["overall"]
        h = {"epoch": epoch, "train_loss_weighted": sum(a * n for a, n in losses) / sum(n for _, n in losses),
             "validation_loss_weighted": ce([p.probabilities for p in pv], vy, weight),
             "validation_loss_unweighted": ce([p.probabilities for p in pv], vy),
             "validation_macro_f1": m["macro_f1"], "validation_accuracy": m["accuracy"],
             "seconds": time.perf_counter() - t0}
        history.append(h)
        log(json.dumps(h))
        f1 = m["macro_f1"] if m["macro_f1"] is not None else -1.0
        if best is None or f1 > best[1]:  # earliest epoch on ties
            best = (epoch, f1, {k: v.detach().clone() for k, v in model.state_dict().items() if k not in frozen})
    model.load_state_dict(best[2], strict=False)
    self.info = {"base_model": xr.BASE_MODEL, "base_model_revision": revision, "config": CFG,
                 "training": {"rows": len(tr), "validation_rows": len(va), "best_epoch": best[0], "history": history}}
    executed = {"optimizer_steps": steps, "warmup_steps": int(steps * CFG["warmup_ratio"]),
                "class_weights": weight, "torch_threads": torch.get_num_threads(), "best_epoch": best[0],
                "trainable_parameters": sum(p.numel() for p in trainable),
                "total_parameters": sum(p.numel() for p in model.parameters())}
    return self, history, executed


def scored(model, part: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    out = model.predict(part["text"].tolist())
    pred = part[["comment_id", "sentiment"]].assign(
        predicted=[p.label for p in out], confidence=[p.confidence for p in out],
        **{f"p_{lb}": [p.probabilities[lb] for p in out] for lb in SENTIMENT_LABELS})
    return pred, evaluate_predictions(part, pred["predicted"].tolist())


def overfit_signs(history, train_m, val_m, test_m, best) -> list[str]:
    s = []
    vl = [h["validation_loss_unweighted"] for h in history]
    if (lo := int(np.argmin(vl)) + 1) < len(history) and vl[-1] > min(vl) * 1.05:
        s.append(f"validation loss is lowest at epoch {lo} ({min(vl):.3f}) and ends at {vl[-1]:.3f}: rising after epoch {lo}")
    gap = train_m["macro_f1"] - test_m["macro_f1"]
    s.append(f"train macro F1 {train_m['macro_f1']:.3f} vs validation {val_m['macro_f1']:.3f} vs test "
             f"{test_m['macro_f1']:.3f} at the kept epoch {best} (train-test gap {gap:.3f})")
    if gap > 0.15:
        s.append("train-test gap above 0.15: the model fits the training part much better than unseen data")
    return s


def md_metrics(name: str, m: dict) -> list[str]:
    o = m["overall"]
    f = lambda v: "n/a" if v is None else f"{v:.3f}"  # noqa: E731
    lines = [f"### {name} ({o['records']} records)", "",
             f"Accuracy {f(o['accuracy'])} | Macro F1 {f(o['macro_f1'])} | Weighted F1 {f(o['weighted_f1'])} | "
             f"Macro precision {f(o['macro_precision'])} | Macro recall {f(o['macro_recall'])}", "",
             "| Class | Precision | Recall | F1 | Support | Predicted |", "|---|---|---|---|---|---|"]
    lines += [f"| {lb} | {f(c['precision'])} | {f(c['recall'])} | {f(c['f1'])} | {c['support']} | {c['predicted']} |"
              for lb, c in o["per_class"].items()]
    lines += ["", "Confusion matrix (rows = true, columns = predicted):", "",
              "| true \\ pred | " + " | ".join(SENTIMENT_LABELS) + " |", "|---" * 5 + "|"]
    lines += [f"| {lb} | " + " | ".join(str(v) for v in row) + " |"
              for lb, row in zip(SENTIMENT_LABELS, o["confusion_matrix"]["rows_true_columns_predicted"])]
    return lines + [""] + ([f"- undefined: {u}" for u in o["undefined"]] or [])


def run_train(info: dict, split: pd.Series) -> None:
    raise Refused(TRAINING_BLOCKED)
    import torch, transformers, sklearn, psutil  # noqa: E401
    require(not OUT.exists(), f"{OUT} already exists; nothing written (use a new folder)")
    require(not (ROOT / "data" / "evaluation").exists(), "data/evaluation exists; refusing to run beside a protected set")
    before = {str(p.relative_to(ROOT)): sha(p) for p in GUARDED}
    OUT.mkdir(parents=True)
    logf = open(OUT / "training_log.txt", "x", encoding="utf-8")

    def log(msg):
        line = f"{_now()} {msg}"
        print(line, flush=True)
        logf.write(line + "\n"), logf.flush()

    mon = Monitor(OUT / "resource_usage.csv")
    mon.sample(), mon.start()
    pool = info["pool"]
    tr, va, te = (pool[split == s].reset_index(drop=True) for s in ("train", "validation", "test"))
    log(f"{NOTICE}\nsplit train {len(tr)} / validation {len(va)} / test {len(te)}; config {json.dumps(CFG)}")
    mon.phase = "train"
    t0 = time.perf_counter()
    model, history, executed = train(tr, va, log)
    train_s = time.perf_counter() - t0
    log(f"training done in {train_s:.0f} s; best epoch {executed['best_epoch']}")
    mon.phase = "evaluate"
    t0 = time.perf_counter()
    test_pred, test_m = scored(model, te)  # the only time the test part is scored
    test_s = time.perf_counter() - t0
    val_pred, val_m = scored(model, va)
    train_pred, train_m = scored(model, tr)
    mon.phase = "save"
    model.save(OUT / "model", training_rows=len(tr))
    mon.stop.set(), mon.join(), mon.sample()
    after = {str(p.relative_to(ROOT)): sha(p) for p in GUARDED}
    require(before == after, f"a guarded file changed during the run: {[k for k in before if before[k] != after[k]]}")
    require(not (ROOT / "data" / "evaluation").exists(), "data/evaluation appeared during the run")
    require(not (OUT / "model" / "training_provenance.json").exists(), "provenance file present")
    reloaded = xr.XlmRoberta.load(OUT / "model")  # integrity check: reload reproduces the test predictions
    require([p.label for p in reloaded.predict(te["text"].tolist()[:16])] == test_pred["predicted"].tolist()[:16],
            "reloaded checkpoint does not reproduce its predictions")

    ov = {k: m["overall"] for k, m in (("train", train_m), ("validation", val_m), ("test", test_m))}
    signs = overfit_signs(history, ov["train"], ov["validation"], ov["test"], executed["best_epoch"])
    limitations = [
        f"Test has only {len(te)} records ({', '.join(f'{lb} {n}' for lb, n in distributions(pool, split)['test']['sentiment'].items())}); "
        "every per-class figure is below the 30-per-label minimum (MIN_EVAL_PER_LABEL) and is unreliable.",
        "One seed, one split: no variance estimate; another seed or split can move macro F1 by several points.",
        "No protected (frozen) evaluation set exists; the readiness audit is NOT READY (all four labels below 200).",
        "English only (V1 D8); nothing here says anything about Hindi, Spanish or Russian.",
        "Overall four-class metrics say nothing about mixed-sentiment breakdown quality.",
        "Records come from two batches (review_22, twx384_08); topic/source mix differs between them."]
    env = {"python": platform.python_version(), "platform": platform.platform(), "processor": platform.processor(),
           "logical_cpus": psutil.cpu_count(), "physical_cpus": psutil.cpu_count(logical=False),
           "ram_total_gb": psutil.virtual_memory().total / 2**30, "torch": torch.__version__,
           "transformers": transformers.__version__, "sklearn": sklearn.__version__, "numpy": np.__version__,
           "pandas": pd.__version__, "device": "cpu", "torch_threads": torch.get_num_threads()}
    disclosure = {"notice": NOTICE, "data_use_notice": DATA_USE_NOTICE,
                  "readiness": "NOT READY", "not_for": ["production use", "model selection", "deployment",
                                                         "claims of production-level performance"]}
    adequacy = assess_adequacy(pool, split, ["en"])
    files = {
        "split.csv": pool[["comment_id", "sentiment"]].assign(split=split.values).to_csv(index=False, lineterminator="\n"),
        "predictions_test.csv": test_pred.to_csv(index=False, lineterminator="\n"),
        "predictions_validation.csv": val_pred.to_csv(index=False, lineterminator="\n"),
        "training_config.json": _json({"base_model": xr.BASE_MODEL, "base_model_revision": model.info["base_model_revision"],
                                       "config": CFG, "executed": executed, "split": {"function": "split_dataset",
                                       "seed": SEED, "ratios": {"train": 0.70, "validation": 0.15, "test": 0.15},
                                       "distributions": distributions(pool, split), "leakage": "none (find_leakage)",
                                       "held_out_below_minimum": adequacy},
                                       "fixed_in_code": {"optimizer": "AdamW", "schedule": "linear warmup/decay",
                                       "loss": "CrossEntropyLoss with balanced class weights from the training part",
                                       "eval_batch_size": xr.EVAL_BATCH_SIZE, "padding": True, "truncation": True}}),
        "dataset_provenance.json": _json({"inputs_sha256": info["hashes"], "selection": "export_canonical per file "
                                          "(approved, two annotators, every check passed, single-reviewed excluded), "
                                          "language en, cross-file duplicate guard empty", "records": 470,
                                          "label_counts": info["counts"], "per_file": info["sources"],
                                          "pool_sha256_id_text": info["pool_sha256"], "excluded": [
                                          "TWX622 Group A (210 pending) and Group B (27 pending)", "single-reviewed",
                                          "rejected/uncertain/ineligible", "synthetic"],
                                          "guarded_files_sha256_before_and_after": after, **disclosure}),
        "metrics.json": _json({"disclosures": disclosure, "test": test_m, "validation_at_kept_epoch": val_m,
                               "train_at_kept_epoch": train_m, "history": history, "overfitting_signs": signs,
                               "limitations": limitations}),
        "experiment_metadata.json": _json({"experiment": "experimental_xlmr_470", "created_utc": _now(),
                                           "script": "scripts/run_experiment_xlmr_470.py",
                                           "script_sha256": sha(Path(__file__)), "environment": env,
                                           "training_seconds": train_s, "test_inference_seconds": test_s,
                                           "resources": mon.summary(), **disclosure}),
    }
    f = lambda v: f"{v:.3f}"  # noqa: E731
    report = [f"# EXPERIMENTAL — NOT PRODUCTION APPROVED: XLM-RoBERTa on 470 English records", "",
              f"**{NOTICE}**", "", f"**{DATA_USE_NOTICE}**", "",
              f"- Split (split_dataset seed {SEED}): train {len(tr)} / validation {len(va)} / test {len(te)}",
              f"- Kept epoch {executed['best_epoch']} of {CFG['epochs']} (best validation macro F1); training "
              f"{train_s / 60:.1f} min on CPU", "", "## Loss and validation per epoch", "",
              "| Epoch | Train loss (weighted) | Val loss (weighted) | Val loss | Val macro F1 | Val accuracy |",
              "|---|---|---|---|---|---|"]
    report += [f"| {h['epoch']} | {f(h['train_loss_weighted'])} | {f(h['validation_loss_weighted'])} | "
               f"{f(h['validation_loss_unweighted'])} | {f(h['validation_macro_f1'] or 0)} | {f(h['validation_accuracy'])} |"
               for h in history]
    report += ["", "## Results", ""] + md_metrics("Test (scored once)", test_m) + [""] + \
        md_metrics("Validation (used to pick the epoch, so optimistic)", val_m) + [""] + \
        md_metrics("Train (fit data, for overfitting only)", train_m)
    report += ["", "## Signs of overfitting", ""] + [f"- {x}" for x in signs]
    report += ["", "## Limitations", ""] + [f"- {x}" for x in limitations]
    report += ["", "## Held-out size below the official minimum", ""] + [f"- {x}" for x in adequacy]
    files["evaluation_report.md"] = "\n".join(report) + "\n"
    files["README.md"] = README.format(notice=NOTICE, data_use=DATA_USE_NOTICE)
    for name, content in files.items():
        with open(OUT / name, "x", encoding="utf-8", newline="") as fh:
            fh.write(content)
    log("written: " + ", ".join(files) + ", model/, training_log.txt, resource_usage.csv")
    logf.close()


README = """# experimental_xlmr_470 — EXPERIMENTAL, NOT PRODUCTION APPROVED

{notice}

{data_use}

Not a production model: never copy `model/` into `backend/trained_models/`. It has no
`training_provenance.json`, so `scripts/eval_pipeline.py` will not evaluate it.

## Reproduce (from D:\\Centi-v1, Git Bash)

```bash
export HF_HOME="D:\\\\Centi-v1\\\\.cache\\\\huggingface" HF_HUB_OFFLINE=1
.venv/Scripts/python.exe scripts/run_experiment_xlmr_470.py check
# the output folder must not exist: rename this one first or edit OUT in the script
.venv/Scripts/python.exe scripts/run_experiment_xlmr_470.py train
```

Inputs must match `dataset_provenance.json` (sha256). Same packages as `experiment_metadata.json`.
CPU kernels make XLM-R reruns differ by a few predictions even with the same seed.

## Files

- `model/` checkpoint (weights, tokenizer, metadata.json with sha256 of each file)
- `training_config.json` hyperparameters, executed settings, split distributions
- `dataset_provenance.json` input hashes, selection, exclusions, guarded-file hashes
- `training_log.txt`, `resource_usage.csv` per-epoch log and CPU/RAM/disk samples
- `metrics.json`, `evaluation_report.md` metrics, confusion matrices, overfitting, limitations
- `split.csv`, `predictions_test.csv`, `predictions_validation.csv` IDs, labels, scores (no text)
- `experiment_metadata.json` environment, durations, resource summary
"""


def _json(o) -> str:
    return json.dumps(o, indent=2, ensure_ascii=False, default=lambda v: v.item()) + "\n"  # numpy scalars


def main(argv=None) -> int:
    blocked = "train" in (sys.argv[1:] if argv is None else argv)
    print(f"REFUSED: {TRAINING_BLOCKED if blocked else cr.HISTORICAL_RETIRED}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
