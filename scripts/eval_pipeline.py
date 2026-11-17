"""Frozen-set evaluation pipeline: check the inputs, train without evaluation records, evaluate with provenance.

Usage:
    # Pipeline readiness: are the dataset manifest, its provenance and the frozen set all valid? (read-only)
    python scripts/eval_pipeline.py check --dataset data/manifests/DATASET.json \
        --eval-set data/evaluation/eval_v1/manifest.json

    # Train TF-IDF + LR (default) or XLM-R (--model-type xlmr) on the canonical eligible pool minus
    # every frozen evaluation record
    python scripts/eval_pipeline.py train --dataset DATASET.json --eval-set EVAL/manifest.json \
        --out artifacts/evaluations/tfidf_v1 [--model-type xlmr]

    # Evaluate that model on the frozen set; writes evaluation.json + predictions.csv (no text)
    python scripts/eval_pipeline.py evaluate --dataset DATASET.json --eval-set EVAL/manifest.json \
        --model artifacts/evaluations/tfidf_v1 --out artifacts/evaluations/tfidf_v1_eval_1

Every command first runs the same checks and refuses (exit 1) unless all pass:
- the dataset manifest (dataset_manifest.py snapshot) still matches every file and record, and its
  provenance check found no problems;
- the frozen evaluation set exists, is canonical, and passes eval_set.verify(), including that every
  member is still eligible in the dataset's working file.
`train` additionally refuses leakage (by comment_id and by normalised text, re-checked with
eval_set.verify(train=...)). `evaluate` refuses a model without training provenance, one trained
against a different frozen set, any recorded training ID or normalised-text hash that is an
evaluation member, and a model file whose hash does not match.

Outputs go only into a new folder under artifacts/evaluations/ (Git-ignored), written in a staging
folder and renamed at the end; existing outputs are never overwritten. A frozen set is never repaired
or regenerated here. Exit codes: 0 = ok, 1 = refused, 2 = unreadable input.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import sklearn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.models import tfidf_baseline as tf, xlm_roberta as xr  # noqa: E402
from scripts import dataset_manifest as dm, eval_set as es  # noqa: E402
from scripts.evaluate_baseline import _round  # noqa: E402
from scripts.validate_dataset import (  # noqa: E402
    MIN_TRAINING_ROWS, SENTIMENT_LABELS, SUPPORTED_LANGUAGES, DatasetReadError, load_dataset,
    normalise_for_duplicates,
)

OUTPUT_ROOT = ROOT / "artifacts" / "evaluations"
PROVENANCE = "training_provenance.json"
TRAIN_FORMAT = "centi-training-run/1"
RUN_FORMAT = "centi-evaluation-run/1"
MODELS = {"tfidf": tf.TfidfBaseline, "xlmr": xr.XlmRoberta}  # --model-type -> class
BY_NAME = {tf.MODEL_NAME: tf.TfidfBaseline, xr.MODEL_NAME: xr.XlmRoberta}  # provenance model name -> class
METADATA_FILE = tf.METADATA_FILE  # both models write metadata.json holding the weights' "sha256"
CONFIG_KEYS = ("tfidf__analyzer", "tfidf__ngram_range", "tfidf__sublinear_tf",
               "clf__C", "clf__class_weight", "clf__max_iter")


class Refused(Exception):
    """The pipeline did not run; the message says what to correct."""


def _json(path: Path, what: str) -> dict:
    if not path.is_file():
        raise Refused(f"{what} not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise Refused(f"{what} is corrupted (not valid JSON: {exc}): {path}") from None
    if not isinstance(data, dict):
        raise Refused(f"{what} is corrupted (not a JSON object): {path}")
    return data


def check_inputs(dataset: Path, eval_manifest: Path) -> dict:
    """Verify the dataset manifest and the frozen set; return what the other steps need. Raises Refused."""
    if not eval_manifest.is_file():
        raise Refused(f"no frozen evaluation set at {eval_manifest}. Freeze one with eval_set.py freeze once "
                      "canonical eligible records exist; no evaluation can run before that.")
    em = _json(eval_manifest, "evaluation-set manifest")
    if em.get("format") != es.FORMAT:
        raise Refused(f"{eval_manifest} is not an evaluation-set manifest")
    if em.get("canonical") is not True:
        raise Refused("the frozen set is NON-CANONICAL (includes single-reviewed records); this pipeline uses "
                      "canonical sets only. Freeze a canonical set without --include-single-reviewed.")
    ds = _json(dataset, "dataset manifest")
    if ds.get("format") != dm.FORMAT:
        raise Refused(f"{dataset} is not a dataset manifest (make one with dataset_manifest.py snapshot)")
    try:
        problems = dm.verify(ds)
        working = Path(next(f["path"] for f in ds["files"] if f["role"] == "working"))
        provenance = ds["provenance_problems"]
    except (KeyError, TypeError, StopIteration):
        raise Refused(f"dataset manifest is incomplete or corrupted: {dataset}") from None
    if problems:
        raise Refused("the dataset changed since its manifest; make a new snapshot: " + "; ".join(problems))
    if provenance:
        raise Refused(f"dataset provenance is insufficient ({provenance}); fix it (check_provenance.py), "
                      "then make a new snapshot")
    work = dm._working(working)
    try:
        problems = es.verify(eval_manifest, work)
        members = em["members"]
        ids = {m["comment_id"] for m in members}
        norm = {m["normalised_text_sha256"] for m in members}
        eval_ref = {"manifest": str(eval_manifest), "manifest_sha256": dm.file_sha256(eval_manifest),
                    "eval_csv_sha256": em["eval_csv"]["sha256"], "created": em["created"],
                    "seed": em["selection"]["seed"], "records": len(members), "canonical": True}
    except (KeyError, TypeError, AttributeError):
        raise Refused(f"evaluation-set manifest is incomplete or corrupted: {eval_manifest}") from None
    if problems:
        raise Refused("the frozen evaluation set failed verification. Never repair or regenerate it; freeze a "
                      "new set under a new name if the data really changed: " + "; ".join(problems))
    working_sha = next(f["sha256"] for f in ds["files"] if f["role"] == "working")
    return {"work": work, "ids": ids, "norm": norm, "eval_set": eval_ref,
            "dataset": {"manifest": str(dataset), "manifest_sha256": dm.file_sha256(dataset),
                        "version": ds.get("version"), "working_file": str(working), "working_sha256": working_sha}}


def exclude_members(pool: pd.DataFrame, ids: set[str], norm: set[str]) -> tuple[pd.DataFrame, list[str], dict]:
    """(training frame, its normalised-text hashes, exclusion counts): pool minus members by ID or normalised text."""
    hashes = pd.Series([dm.text_sha256(n) for n in normalise_for_duplicates(pool["text"])], index=pool.index)
    by_id = pool["comment_id"].str.strip().isin(ids)
    by_text = hashes.isin(norm)
    keep = ~by_id & ~by_text
    return (pool[keep].reset_index(drop=True), hashes[keep].tolist(),
            {"by_comment_id": int(by_id.sum()), "by_normalised_text_only": int((by_text & ~by_id).sum())})


def _check_out(out: Path) -> None:
    try:
        resolved, root = out.resolve(), OUTPUT_ROOT.resolve()
    except (OSError, RuntimeError, ValueError):
        raise Refused(f"output path cannot be resolved safely: {out}") from None
    if resolved == root or not resolved.is_relative_to(root):
        raise Refused(f"output must be a new folder under {OUTPUT_ROOT} (Git-ignored), never a historical one")
    if out.exists():
        raise Refused(f"output already exists, nothing written: {out}; choose a new name")


def _publish(out: Path, write) -> None:
    """write(staging) fills a new staging folder, which becomes `out` in one rename; a failure leaves no `out`."""
    out.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{out.name}.incomplete-", dir=out.parent))
    try:
        write(staging)
        if out.exists():  # shortcut: check-then-rename; Windows also refuses an existing folder itself
            raise FileExistsError(f"{out} appeared meanwhile")
        os.rename(staging, out)
    except (OSError, ValueError) as exc:
        raise Refused(f"nothing written to {out}: {exc}. The incomplete files were kept in {staging}; "
                      "remove that folder by hand, then rerun.") from None


def _write_json(data: dict, path: Path) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as f:  # "x": never overwrite
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _dist(df: pd.DataFrame) -> dict:
    return {"sentiment": {lb: int((df["sentiment"] == lb).sum()) for lb in SENTIMENT_LABELS},
            "language": {lg: int((df["language"] == lg).sum()) for lg in SUPPORTED_LANGUAGES}}


def train(dataset: Path, eval_manifest: Path, out: Path, model_type: str = "tfidf") -> dict:
    _check_out(out)
    inp = check_inputs(dataset, eval_manifest)
    pool = es.eligible_pool(inp["work"], include_single=False)
    data, hashes, excluded = exclude_members(pool, inp["ids"], inp["norm"])
    if leaks := es.verify(eval_manifest, train=data):  # independent re-check of the exclusion
        raise Refused("training data overlaps the frozen evaluation set: " + "; ".join(leaks))
    if len(data) < MIN_TRAINING_ROWS:
        raise Refused(f"only {len(data)} canonical training records outside the frozen set (< {MIN_TRAINING_ROWS})")
    try:
        model = MODELS[model_type].train(data)
    except (ValueError, OSError) as exc:  # OSError: XLM-R base model missing from the local cache
        raise Refused(str(exc)) from None
    if model_type == "tfidf":
        params = model.pipeline.get_params()
        about = {"name": tf.MODEL_NAME, "sklearn_version": sklearn.__version__,
                 "config": {k: params[k] for k in CONFIG_KEYS}}
    else:
        about = {"name": xr.MODEL_NAME, **model.info}
    record = {
        "format": TRAIN_FORMAT, "created_utc": _now(),
        "model": about,
        "dataset": inp["dataset"], "eval_set": inp["eval_set"],
        "training": {"rule": "export_canonical() eligible pool (two independent annotators) minus every frozen "
                             "evaluation member, matched by comment_id and by normalised text",
                     "rows": len(data), "excluded": excluded, **_dist(data),
                     "comment_ids": sorted(data["comment_id"]), "normalised_text_sha256": sorted(hashes)},
    }

    def write(staging: Path) -> None:
        model.save(staging, training_rows=len(data))
        record["model"]["model_sha256"] = json.loads((staging / METADATA_FILE).read_text(encoding="utf-8"))["sha256"]
        _write_json(record, staging / PROVENANCE)

    _publish(out, write)
    return record


def evaluate(dataset: Path, eval_manifest: Path, model_dir: Path, out: Path) -> dict:
    _check_out(out)
    inp = check_inputs(dataset, eval_manifest)
    prov_path = model_dir / PROVENANCE
    if not prov_path.is_file():
        raise Refused(f"{model_dir} has no {PROVENANCE}, so its training data cannot be checked for leakage. "
                      "Only models trained by `eval_pipeline.py train` can be evaluated here.")
    prov = _json(prov_path, "training provenance")
    try:
        if prov.get("format") != TRAIN_FORMAT:
            raise Refused(f"{prov_path} is not a training provenance record")
        if prov["eval_set"]["manifest_sha256"] != inp["eval_set"]["manifest_sha256"]:
            raise Refused("the model was trained against a different frozen evaluation set (manifest sha256 "
                          "differs); train a new model against this set")
        leaked_ids = sorted(set(prov["training"]["comment_ids"]) & inp["ids"])
        leaked_text = len(set(prov["training"]["normalised_text_sha256"]) & inp["norm"])
        model_sha = prov["model"]["model_sha256"]
        model_cls = BY_NAME.get(prov["model"]["name"])
    except (KeyError, TypeError):
        raise Refused(f"training provenance is incomplete or corrupted: {prov_path}") from None
    if leaked_ids or leaked_text:
        raise Refused(f"LEAKAGE: the model's training data contains {len(leaked_ids)} evaluation comment_id(s) "
                      f"{leaked_ids[:10]} and {leaked_text} evaluation text(s) (normalised)")
    if model_cls is None:
        raise Refused(f"unknown model type in {prov_path}: {prov['model']['name']!r}")
    try:
        model = model_cls.load(model_dir)  # checks file hashes and the four labels (TF-IDF: also sklearn version)
        saved_sha = json.loads((model_dir / METADATA_FILE).read_text(encoding="utf-8"))["sha256"]
    except (OSError, ValueError, KeyError, AttributeError) as exc:
        raise Refused(f"model artifact missing or invalid in {model_dir}: {exc}") from None
    if saved_sha != model_sha:
        raise Refused("the model file is not the one its training provenance records (sha256 differs)")

    df = load_dataset(eval_manifest.parent / "eval_set.csv")
    preds = pd.DataFrame({"comment_id": df["comment_id"],
                          "predicted": [p.label for p in model.predict(df["text"].tolist())]})
    report = es.evaluation_report(eval_manifest, preds)  # verifies the set once more before scoring
    created = _now()
    run = {
        "format": RUN_FORMAT,
        "run_id": f"{created[:19].replace(':', '').replace('-', '')}-{uuid.uuid4().hex[:8]}",
        "created_utc": created,
        "model": {"directory": str(model_dir), **prov["model"],
                  "training_provenance_sha256": dm.file_sha256(prov_path),
                  "trained_on_dataset": prov["dataset"], "training_rows": prov["training"]["rows"]},
        "eval_set": inp["eval_set"], "dataset": inp["dataset"],
        "sample_count": report["records"],
        "label_distribution": {lb: sum(c[lb] for c in report["sample_counts"].values()) for lb in SENTIMENT_LABELS},
        "sample_counts": report["sample_counts"],
        "metrics": _round(report["metrics"]), "warnings": report["warnings"],
        "verified_before_scoring": [
            "dataset manifest matches every file and record; provenance check found no problems",
            "frozen set unchanged, valid, canonical and every member still eligible",
            "model trained against this frozen set; no training ID or normalised text is an evaluation member",
            "model files match their recorded sha256 and predict exactly the four labels",
        ],
        "limitations": [
            "TF-IDF training is deterministic; XLM-R training is seeded but not guaranteed bit-identical on CPU. "
            "This run did not retrain the model to confirm either.",
            "Leakage checks cover identical IDs and normalised text, not paraphrases or near-duplicates.",
            "Overall four-class metrics say nothing about mixed-sentiment breakdown quality.",
            "This is one model's evaluation; it does not select a production model.",
        ],
    }

    def write(staging: Path) -> None:
        _write_json(run, staging / "evaluation.json")
        with (staging / "predictions.csv").open("x", encoding="utf-8", newline="") as f:
            preds.to_csv(f, index=False)

    _publish(out, write)
    return run


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Frozen-set evaluation pipeline (no text printed).")
    parser.add_argument("mode", choices=["check", "train", "evaluate"])
    parser.add_argument("--dataset", type=Path, required=True, help="dataset manifest (dataset_manifest.py snapshot)")
    parser.add_argument("--eval-set", type=Path, required=True, help="frozen set's manifest.json (eval_set.py freeze)")
    parser.add_argument("--model", type=Path, help="evaluate: folder written by `train`")
    parser.add_argument("--out", type=Path, help="train/evaluate: new folder under artifacts/evaluations/")
    parser.add_argument("--model-type", choices=sorted(MODELS), default="tfidf", help="train: which model")
    args = parser.parse_args(argv)
    if args.mode != "check" and not args.out:
        parser.error(f"{args.mode} needs --out")
    if (args.mode == "evaluate") != bool(args.model):
        parser.error("--model is required for evaluate and only for evaluate")
    try:
        if args.mode == "check":
            inp = check_inputs(args.dataset, args.eval_set)
            print(f"PIPELINE READY: dataset {inp['dataset']['version']} and frozen set "
                  f"({inp['eval_set']['records']} records) verified. This checks the pipeline's inputs only; "
                  "the set's own warnings (evaluate) say whether its metrics are reliable.")
        elif args.mode == "train":
            r = train(args.dataset, args.eval_set, args.out, args.model_type)
            print(f"Trained on {r['training']['rows']} records (frozen members excluded: {r['training']['excluded']}); "
                  f"saved to {args.out}. Not evaluated yet.")
        else:
            r = evaluate(args.dataset, args.eval_set, args.model, args.out)
            o = r["metrics"]["overall"]
            print(f"Run {r['run_id']}: accuracy {o['accuracy']}, macro F1 {o['macro_f1']} on {r['sample_count']} "
                  f"records; written to {args.out}")
            print("\n".join(f"WARNING: {w}" for w in r["warnings"]))
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except (Refused, ValueError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
