"""XLM-RoBERTa (FacebookAI/xlm-roberta-base) on the official split_v1_en_01: fit on the 764 train records, epoch
chosen on the 165 validation records. Protected test records are never loaded (eval_pipeline.official_split drops
them by comment_id before any text or label is read). NOT production training, NOT model selection.

BLOCKED: every call refuses before reading anything (eval_pipeline.TRAINING_BLOCKED). What it did:
OUT must not exist. Writes OUT/model/ (checkpoint + metadata.json), run_record.json, predictions_validation.csv
(IDs, labels, scores; no text), training_log.txt, resource_usage.csv. No training_provenance.json is written, so
`eval_pipeline.py evaluate` (the consumed protected set) cannot be run on it and the loader treats it as research-only.
Config: xlm_roberta.CONFIG unchanged (via run_experiment_xlmr_470.CFG: validation = the given validation part).
Exit: 0 ok, 1 refused.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import json, platform, time  # noqa: E401,E402

from scripts import eval_pipeline as ep  # noqa: E402
from scripts import run_experiment_xlmr_470 as x  # noqa: E402  (sets HF offline env and project-local TMP)

DATASET = ROOT / "data/manifests/dataset_v1_en_merged_01.json"
EVAL_MANIFEST = ROOT / "data/evaluation/eval_v1_en_01/manifest.json"
SPLIT = ROOT / "data/splits/split_v1_en_01.json"
GUARDED = [ROOT / "data/datasets/centi_v1_en_canonical_01.csv", DATASET, SPLIT, EVAL_MANIFEST]


def main(argv=None) -> int:
    print(f"REFUSED: {ep.TRAINING_BLOCKED}", file=sys.stderr)  # before parsing, so --help shows the reason too
    return 1
    import psutil, torch, transformers  # noqa: E401

    args = argv or sys.argv[1:]
    if len(args) != 1:
        print(__doc__, file=sys.stderr)
        return 1
    out = Path(args[0]).resolve()
    try:
        x.require(ROOT in out.parents and not out.exists(), f"{out} exists or is outside the project; nothing written")
        before = {str(p.relative_to(ROOT)): x.sha(p) for p in GUARDED}  # bytes only
        sp = ep.official_split(DATASET, EVAL_MANIFEST, SPLIT)
        (tr, tr_h), (va, va_h) = sp["train"], sp["validation"]
        x.require(not (set(tr["comment_id"]) | set(va["comment_id"])) & sp["test_ids"], "LEAKAGE: protected ID loaded")
        out.mkdir(parents=True)
        logf = open(out / "training_log.txt", "x", encoding="utf-8")

        def log(msg):
            line = f"{x._now()} {msg}"
            print(line, flush=True)
            logf.write(line + "\n"), logf.flush()

        mon = x.Monitor(out / "resource_usage.csv")
        mon.sample(), mon.start()
        log(f"train {len(tr)} / validation {len(va)}; protected test not loaded; config {json.dumps(x.CFG)}")
        mon.phase, t0 = "train", time.perf_counter()
        model, history, executed = x.train(tr, va, log)
        train_s = time.perf_counter() - t0
        mon.phase = "score"
        val_pred, val_m = x.scored(model, va)
        _, train_m = x.scored(model, tr)  # diagnostics on the fit data, for overfitting only
        mon.phase = "save"
        model.save(out / "model", training_rows=len(tr))
        mon.stop.set(), mon.join(), mon.sample()
        after = {str(p.relative_to(ROOT)): x.sha(p) for p in GUARDED}
        x.require(before == after, "a guarded data file changed during the run")
        reloaded = x.xr.XlmRoberta.load(out / "model")
        x.require([p.label for p in reloaded.predict(va["text"].tolist()[:16])] == val_pred["predicted"].tolist()[:16],
                  "reloaded checkpoint does not reproduce its predictions")
        meta = json.loads((out / "model/metadata.json").read_text(encoding="utf-8"))
        record = {
            "format": "centi-xlmr-train-validate/1", "created_utc": x._now(),
            "script": "scripts/run_xlmr_train_validate.py", "script_sha256": x.sha(Path(__file__)),
            "model": {"name": x.xr.MODEL_NAME, "base_model": x.xr.BASE_MODEL,
                      "base_model_revision": model.info["base_model_revision"], "config": x.CFG, "executed": executed,
                      "checkpoint_sha256": meta["sha256"], "checkpoint_files": meta["files"],
                      "fixed_in_code": {"optimizer": "AdamW", "schedule": "linear warmup/decay",
                                        "loss": "CrossEntropyLoss, balanced class weights from the train part",
                                        "tokenizer": "base model tokenizer, truncation + dynamic padding",
                                        "eval_batch_size": x.xr.EVAL_BATCH_SIZE}},
            "split": {"membership": sp["membership"], "counts": sp["counts"], "seed": sp["seed"]},
            "dataset": sp["dataset"],
            "data_use_notice": ep.DATA_USE_NOTICE,
            "training": ep._part_record(tr, tr_h, "train"),
            "validation": {**ep._part_record(va, va_h, "validation"),
                           "used_for": "epoch selection (best macro F1, earliest on ties) and validation metrics"},
            "protected_test": {"loaded": False, "scored": False,
                               "note": "dropped by comment_id in sm.load_rows; consumed set, never reused"},
            "history": history, "validation_metrics": val_m, "training_diagnostics": train_m["overall"],
            "training_seconds": train_s, "resources": mon.summary(),
            "environment": {"python": platform.python_version(), "platform": platform.platform(),
                            "logical_cpus": psutil.cpu_count(), "physical_cpus": psutil.cpu_count(logical=False),
                            "ram_total_gb": psutil.virtual_memory().total / 2**30, "device": "cpu",
                            "torch": torch.__version__, "transformers": transformers.__version__,
                            "torch_threads": torch.get_num_threads()},
            "guarded_files_sha256": after,
            "limitations": ["Validation chose the epoch, so validation metrics are optimistic.",
                            "One seed; CPU kernels make reruns differ by a few predictions."],
            "not_performed": ["protected test evaluation", "production provenance", "production selection",
                              "deployment"],
        }
        with open(out / "run_record.json", "x", encoding="utf-8") as fh:
            fh.write(x._json(record))
        with open(out / "predictions_validation.csv", "x", encoding="utf-8", newline="") as fh:
            fh.write(val_pred.to_csv(index=False, lineterminator="\n"))
        o = val_m["overall"]
        log(f"done: best epoch {executed['best_epoch']}, validation accuracy {o['accuracy']:.4f}, "
            f"macro F1 {o['macro_f1']:.4f}, {train_s / 60:.1f} min")
        logf.close()
    except (x.Refused, ep.Refused) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
