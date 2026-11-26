"""Frozen-set evaluation pipeline: check the inputs, train without evaluation records, evaluate with provenance.

Usage:
    # Pipeline readiness: are the dataset manifest, its provenance and the frozen set all valid? (read-only)
    python scripts/eval_pipeline.py check --dataset data/manifests/DATASET.json \
        --eval-set data/evaluation/eval_v1/manifest.json

    # train and train-validate are BLOCKED: both refuse before reading anything (see TRAINING_BLOCKED).
    # There is no training command to run until the consumed-set safeguard is resolved.

    # Evaluate an already trained model on the frozen set; writes evaluation.json + predictions.csv (no text)
    python scripts/eval_pipeline.py evaluate --dataset DATASET.json --eval-set EVAL/manifest.json \
        --model artifacts/evaluations/tfidf_v1 --out artifacts/evaluations/tfidf_v1_eval_1

    # Compare two or more evaluation runs on the same frozen set and dataset (read-only, prints JSON,
    # ranks and selects nothing; macro F1 is the primary metric)
    python scripts/eval_pipeline.py compare --dataset DATASET.json --eval-set EVAL/manifest.json \
        --runs artifacts/evaluations/tfidf_v1_eval_1 artifacts/evaluations/xlmr_v1_eval_1

    # Score the pre-registered candidate once on a frozen fresh set (P12; scripts/preregistered_route.py)
    python scripts/eval_pipeline.py evaluate-preregistered P5.json --set data/evaluation/SET_ID/manifest.json

Training uses only the frozen set's languages (manifest selection.languages; English-first: en).

Dataset manifests and frozen sets of format 1 are historical: check, train, evaluate and compare refuse
them, so the consumed test set cannot be scored again. official_split(), the reader of the historical
split, is retired. check, evaluate and compare refuse any consumed record, and refuse everything until
the consumed registry is activated (docs/decisions/consumed_registry.md).

Every command that is not blocked first runs the same checks and refuses (exit 1) unless all pass:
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
import hashlib
import json
import os
import platform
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
from backend.app.services.annotation import DATA_USE_NOTICE  # noqa: E402
from backend.app.services.evaluation import evaluate_predictions  # noqa: E402
from scripts import consumed_registry as cr, dataset_manifest as dm, eval_set as es, split_membership as sm  # noqa: E402
from scripts.evaluate_baseline import _round  # noqa: E402
from scripts.validate_dataset import (  # noqa: E402
    MIN_TRAINING_ROWS, SENTIMENT_LABELS, SUPPORTED_LANGUAGES, DatasetReadError,
    normalise_for_duplicates,
)

OUTPUT_ROOT = ROOT / "artifacts" / "evaluations"
PROVENANCE = "training_provenance.json"
TRAIN_FORMAT = "centi-training-run/1"
RUN_FORMAT = "centi-evaluation-run/1"
MODELS = {"tfidf": tf.TfidfBaseline, "xlmr": xr.XlmRoberta}  # --model-type -> class
BY_NAME = {tf.MODEL_NAME: tf.TfidfBaseline, tf.SVM_MODEL_NAME: tf.TfidfLinearSvm,
           xr.MODEL_NAME: xr.XlmRoberta}  # provenance model name -> class
METADATA_FILE = tf.METADATA_FILE  # both models write metadata.json holding the weights' "sha256"
CONFIG_KEYS = ("tfidf__analyzer", "tfidf__ngram_range", "tfidf__sublinear_tf",
               "clf__C", "clf__class_weight", "clf__max_iter")
# train-validate: candidate -> class, and the FIXED, bounded classifier settings tried on the validation part.
# TF-IDF settings are build_pipeline()'s and are not searched. Changing a grid is a reviewed code change,
# never a runtime option. Declared before any real run; C=1.0 is each classifier's unchanged default.
CANDIDATES = {"tfidf_logreg": tf.TfidfBaseline, "tfidf_linearsvm": tf.TfidfLinearSvm}
GRIDS = {"tfidf_logreg": ({"C": 0.25}, {"C": 1.0}, {"C": 4.0}),
         "tfidf_linearsvm": ({"C": 0.1}, {"C": 0.3}, {"C": 1.0})}
CONTROLLED_MODE = "train-validate"
PACKAGES = ("scikit-learn", "numpy", "pandas", "scipy", "joblib")


TRAINING_BLOCKED = ("Training is temporarily blocked because consumed evaluation records cannot yet be reliably "
                    "excluded. Resolve the consumed-set safeguard before training.")


class Refused(Exception):
    """The pipeline did not run; the message says what to correct."""


def _json(path: Path, what: str) -> dict:
    return _json_hashed(path, what)[0]


def _json_hashed(path: Path, what: str) -> tuple[dict, str]:
    """(object, sha256) from one read of the file."""
    if not path.is_file():
        raise Refused(f"{what} not found: {path}")
    raw = path.read_bytes()
    try:
        data = json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise Refused(f"{what} is corrupted (not valid JSON: {exc}): {path}") from None
    if not isinstance(data, dict):
        raise Refused(f"{what} is corrupted (not a JSON object): {path}")
    return data, cr.sha256(raw)


def _verified_manifests(dataset: Path, eval_manifest: Path) -> tuple[dict, str, dict, str, Path, pd.DataFrame]:
    """(frozen-set manifest, its sha256, dataset manifest, its sha256, working path, working frame) once the
    dataset manifest still matches every file and record. Never opens eval_set.csv. Raises Refused."""
    cr.load()  # refuse before reading
    if not eval_manifest.is_file():
        raise Refused(f"no frozen evaluation set at {eval_manifest}. Freeze one with eval_set.py freeze once "
                      "canonical eligible records exist; no evaluation can run before that.")
    em, em_sha = _json_hashed(eval_manifest, "evaluation-set manifest")
    if em.get("format") != es.FORMAT:
        raise Refused(f"{eval_manifest} is not a {es.FORMAT} evaluation-set manifest; format 1 sets, including the "
                      "consumed V1 English set, are historical and are never evaluated again")
    if em.get("canonical") is not True:
        raise Refused("the frozen set is NON-CANONICAL (includes single-reviewed records); this pipeline uses "
                      "canonical sets only. Freeze a canonical set without --include-single-reviewed.")
    ds, ds_sha = _json_hashed(dataset, "dataset manifest")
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
    data = working.read_bytes()
    if cr.sha256(data) != next(f["sha256"] for f in ds["files"] if f["role"] == "working"):
        raise cr.ConsumedGuardError("dataset_changed")
    return em, em_sha, ds, ds_sha, working, dm._working(working, data)


def _eval_ref(em: dict, eval_manifest: Path, sha: str) -> dict:
    """The frozen set's identity from its manifest (metadata only; no member labels)."""
    return {"split_id": f"{eval_manifest.parent.name}@{sha[:12]}",  # folder name + manifest hash prefix
            "manifest": str(eval_manifest), "manifest_sha256": sha,
            "eval_csv_sha256": em["eval_csv"]["sha256"], "created": em["created"],
            "seed": em["selection"]["seed"], "languages": em["selection"].get("languages", SUPPORTED_LANGUAGES),
            "records": len(em["members"]), "canonical": True}


def _dataset_ref(ds: dict, dataset: Path, working: Path, sha: str) -> dict:
    return {"manifest": str(dataset), "manifest_sha256": sha, "version": ds.get("version"),
            "working_file": str(working),
            "working_sha256": next(f["sha256"] for f in ds["files"] if f["role"] == "working")}


def check_inputs(dataset: Path, eval_manifest: Path) -> dict:
    """Verify the dataset manifest and the frozen set; return what the other steps need. Raises Refused."""
    em, em_sha, ds, ds_sha, working, work = _verified_manifests(dataset, eval_manifest)
    try:
        problems, frozen = es.inspect_set(eval_manifest, work)
        members = em["members"]
        ids = {m["comment_id"] for m in members}
        norm = {m["normalised_text_sha256"] for m in members}
        eval_ref = _eval_ref(em, eval_manifest, em_sha)
    except (KeyError, TypeError, AttributeError):
        raise Refused(f"evaluation-set manifest is incomplete or corrupted: {eval_manifest}") from None
    if problems:
        raise Refused("the frozen evaluation set failed verification. Never repair or regenerate it; freeze a "
                      "new set under a new name if the data really changed: " + "; ".join(problems))
    if frozen["manifest_sha256"] != em_sha:
        raise cr.ConsumedGuardError("dataset_changed")
    return {"work": work, "ids": ids, "norm": norm, "frame": frozen["frame"], "eval_set": eval_ref,
            "dataset": _dataset_ref(ds, dataset, working, ds_sha), "consumed_registry": cr.load().identity}


def _check_recorded_parts(prov: dict, parts: list[dict], controlled: bool, inp: dict) -> None:
    """The recorded training (and validation) records, recomputed from the verified dataset. Raises Refused.
    What a record omits cannot be detected: provenance is written by whoever trained."""
    if prov["dataset"]["manifest_sha256"] != inp["dataset"]["manifest_sha256"]:
        raise Refused("the model was trained from a different dataset manifest, so its training records cannot "
                      "be re-checked")
    if not controlled and "validation" in prov:
        raise Refused("training provenance has a validation part but is not a train-validate record")
    work = inp["work"]
    texts = dict(zip(work["comment_id"].str.strip(), work["text"]))
    for p in parts:
        ids = p["comment_ids"]
        if not ids or not len(ids) == len(set(ids)) == p["rows"] or not set(ids) <= set(texts):
            raise Refused("training provenance does not match the dataset's records (count or IDs)")
        part = [texts[i] for i in ids]
        norm = normalise_for_duplicates(pd.Series(part, dtype=object))
        if sorted(dm.text_sha256(n) for n in norm) != sorted(p["normalised_text_sha256"]):
            raise Refused("training provenance does not match the dataset's records (text hashes)")
        cr.require_clean(ids, part)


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
    raise Refused(TRAINING_BLOCKED)
    _check_out(out)
    inp = check_inputs(dataset, eval_manifest)
    pool = es.eligible_pool(inp["work"], include_single=False)
    pool = pool[pool["language"].isin(inp["eval_set"]["languages"])].reset_index(drop=True)  # same scope as the set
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
        "training": {"rule": "export_canonical() eligible pool (two independent annotators, every check passed) in "
                             "the frozen set's languages, minus every frozen evaluation member, matched by "
                             "comment_id and by normalised text",
                     "languages": inp["eval_set"]["languages"],
                     "data_use_notice": DATA_USE_NOTICE,
                     "rows": len(data), "excluded": excluded, **_dist(data),
                     "comment_ids": sorted(data["comment_id"]), "normalised_text_sha256": sorted(hashes)},
    }

    def write(staging: Path) -> None:
        model.save(staging, training_rows=len(data))
        record["model"]["model_sha256"] = json.loads((staging / METADATA_FILE).read_text(encoding="utf-8"))["sha256"]
        _write_json(record, staging / PROVENANCE)

    _publish(out, write)
    return record


def official_split(dataset: Path, eval_manifest: Path, split_path: Path) -> dict:
    """The official train and validation records from the frozen split-membership artifact, with strict isolation.

    Only bytes are hashed for the pinned inputs; the frozen manifest (which holds member labels) is never parsed
    and eval_set.csv is never opened or hashed. The canonical CSV is read by sm.load_rows(), which drops every
    protected row as soon as its comment_id is read. The pinned dataset manifest may be format 1 (historical).
    Any mismatch refuses; there is never a fallback split. Raises Refused.
    RETIRED: every call refuses before reading, because all of these records are consumed.
    """
    raise Refused(cr.HISTORICAL_RETIRED)
    try:
        art = sm.load(split_path)
        if problems := sm.pinned_problems(art, dataset, eval_manifest):
            raise sm.SplitMembershipError("; ".join(problems))
        ds = _json(dataset, "dataset manifest")
        if ds.get("format") not in (dm.FORMAT, dm.HISTORICAL_FORMAT):
            raise Refused(f"{dataset} is not a dataset manifest")
        if ds["provenance_problems"]:
            raise Refused(f"dataset provenance is insufficient ({ds['provenance_problems']})")
        em_sha, can = art["sources"]["eval_manifest"]["sha256"], art["sources"]["canonical_dataset"]
        if (ds.get("evaluation_set") or {}).get("manifest_sha256") != em_sha:
            raise Refused("the dataset manifest does not pin this frozen set (evaluation_set.manifest_sha256)")
        if can["sha256"] not in {f["sha256"] for f in ds["files"]}:
            raise Refused("the dataset manifest does not pin the canonical CSV named by the split membership")
        m = art["members"]
        test_ids, keep = set(m["test"]), set(m["train"]) | set(m["validation"])
        rows = sm.load_rows(Path(can["path"]), keep, test_ids)
        working = next(f for f in ds["files"] if f["role"] == "working")
    except sm.SplitMembershipError as exc:
        raise Refused(f"the official split cannot be verified; no other split is used: {exc}") from None
    except (KeyError, TypeError, AttributeError, StopIteration):
        raise Refused(f"dataset manifest is incomplete or corrupted: {dataset}") from None
    languages = art["derivation"]["languages"]
    if not rows["language"].isin(languages).all():
        raise Refused(f"the canonical CSV holds a train/validation record outside {languages}")
    parts = {}
    for name in ("train", "validation"):
        part = rows[rows["comment_id"].isin(m[name])].sort_values("comment_id").reset_index(drop=True)
        data, hashes, _ = exclude_members(part, test_ids, set())
        if len(data) != len(part) or len(part) != art["counts"][name]:
            raise Refused(f"LEAKAGE or missing records in the {name} part")
        parts[name] = (data, hashes)
    if set(parts["train"][1]) & set(parts["validation"][1]):
        raise Refused("LEAKAGE: the train and validation parts share a normalised text")
    return {"train": parts["train"], "validation": parts["validation"],
            "counts": art["counts"], "seed": art["derivation"]["seed"], "ratios": art["derivation"]["ratios"],
            "languages": languages, "test_ids": test_ids,
            "membership": {"path": str(split_path), "sha256": dm.file_sha256(split_path),
                           "artifact_id": art["artifact_id"], "schema_version": art["schema_version"],
                           "content_sha256": art["integrity"]["content_sha256"]},
            "eval_set": {"split_id": f"{eval_manifest.parent.name}@{em_sha[:12]}", "manifest": str(eval_manifest),
                         "manifest_sha256": em_sha, "eval_csv_sha256": art["sources"]["eval_set_csv"]["sha256"],
                         "seed": art["derivation"]["seed"], "languages": languages, "records": art["counts"]["test"],
                         "canonical": True,
                         "identity_source": "split membership artifact; frozen manifest hashed, not parsed"},
            "dataset": {"manifest": str(dataset), "manifest_sha256": art["sources"]["dataset_manifest"]["sha256"],
                        "version": ds.get("version"), "working_file": working["path"],
                        "working_sha256": working["sha256"], "canonical_file": can["path"],
                        "canonical_sha256": can["sha256"],
                        "pinned_files": [{k: f[k] for k in ("role", "path", "sha256")} for f in ds["files"]]}}


def _params(estimator) -> dict:
    """JSON-safe settings; functions/classes by qualified name (their repr would hold a memory address)."""
    def safe(v):
        if callable(v):
            return f"{v.__module__}.{v.__qualname__}"
        if isinstance(v, tuple):
            return list(v)
        return v if isinstance(v, (str, int, float, bool, type(None))) else str(v)
    return {k: safe(v) for k, v in sorted(estimator.get_params().items())}


def vectorizer_fingerprint(pipeline) -> str:
    """sha256 of the fitted TF-IDF vectorizer (settings, vocabulary, idf weights) stored inside model.joblib.
    Recomputable from the loaded artifact; the vectorizer is not saved as a separate file."""
    v = pipeline.named_steps["tfidf"]
    blob = {"params": _params(v), "vocabulary": sorted((t, int(i)) for t, i in v.vocabulary_.items()),
            "idf": [float(x) for x in v.idf_]}
    return hashlib.sha256(json.dumps(blob, ensure_ascii=False).encode("utf-8")).hexdigest()


def _environment() -> dict:
    from importlib.metadata import version
    env = {"python": platform.python_version(), "implementation": platform.python_implementation(),
           "os": platform.platform(), "machine": platform.machine(), "processor": platform.processor(),
           "logical_cpus": os.cpu_count(), "packages": {p: version(p) for p in PACKAGES}}
    try:
        import psutil
        env["ram_total_gb"] = round(psutil.virtual_memory().total / 2**30, 2)
    except ImportError:  # psutil is pinned in requirements-ml.txt; without it only this field is lost
        env["ram_total_gb"] = None
    return env


def _part_record(df: pd.DataFrame, hashes: list[str], part: str) -> dict:
    return {"split_part": part, "rows": len(df), **_dist(df),
            "comment_ids": sorted(df["comment_id"]), "normalised_text_sha256": sorted(hashes)}


CONTROLLED_FIELDS = ("format", "mode", "run_id", "created_utc", "command", "model", "dataset", "eval_set", "split",
                     "training", "validation", "protected_test", "search", "validation_metrics", "environment",
                     "metric_limitations", "not_performed")
ISOLATION_FLAGS = ("eval_set_csv_opened", "eval_manifest_parsed", "protected_text_loaded", "protected_labels_loaded",
                   "test_rows_given_to_any_model", "test_metrics_computed")
_hex = sm._hex


def controlled_provenance_problems(record: dict, model_dir: Path, test_ids: set[str]) -> list[str]:
    """Every reason a train-validate record is incomplete or does not match its saved model (empty = valid)."""
    if missing := [k for k in CONTROLLED_FIELDS if k not in record]:
        return [f"missing fields: {missing}"]
    problems = []
    try:
        m, tr, va, se, pt = (record[k] for k in ("model", "training", "validation", "search", "protected_test"))
        meta = json.loads((model_dir / METADATA_FILE).read_text(encoding="utf-8"))
        loaded = CANDIDATES[m["candidate"]].load(model_dir)  # re-checks file hash, labels, sklearn version, name
        if not m["model_sha256"] == meta["sha256"] == dm.file_sha256(model_dir / tf.MODEL_FILE):
            problems.append("model_sha256 does not match model.joblib")
        if m["vectorizer_fingerprint_sha256"] != vectorizer_fingerprint(loaded.pipeline):
            problems.append("vectorizer fingerprint does not match the saved model")
        if meta["training_rows"] != tr["rows"]:
            problems.append("metadata training_rows differs from the training part")
        for name, part in (("training", tr), ("validation", va)):
            if not (part["rows"] == len(part["comment_ids"]) == len(set(part["comment_ids"]))
                    == len(part["normalised_text_sha256"]) == record["split"]["counts"][part["split_part"]]):
                problems.append(f"{name} rows, IDs, hashes and split counts disagree")
        if set(tr["comment_ids"]) & set(va["comment_ids"]):
            problems.append("training and validation IDs overlap")
        if (set(tr["comment_ids"]) | set(va["comment_ids"])) & test_ids:
            problems.append("LEAKAGE: a protected test ID is in the training or validation part")
        if [pt[k] for k in ISOLATION_FLAGS] != [False] * len(ISOLATION_FLAGS):
            problems.append("protected test flags are not all false")
        if not (_hex(record["split"]["membership_artifact"]["sha256"])
                and _hex(record["split"]["membership_artifact"]["content_sha256"])):
            problems.append("split membership artifact identity (sha256) missing")
        if not (len(se["attempts"]) == len(se["grid"]) == len(GRIDS[m["candidate"]]) > se["chosen_index"] >= 0):
            problems.append("search record is not the fixed grid")
        elif record["validation_metrics"] != se["attempts"][se["chosen_index"]]["validation"]:
            problems.append("validation_metrics are not the chosen attempt's")
    except (KeyError, TypeError, IndexError, OSError, ValueError) as exc:  # JSONDecodeError is a ValueError
        problems.append(f"incomplete or unverifiable: {exc!r}")
    return problems


def train_validate(dataset: Path, eval_manifest: Path, out: Path, candidate: str, split_path: Path,
                   command: list[str] | None = None) -> dict:
    """Fit each fixed configuration of `candidate` on the official train part only, score it on the
    validation part only, and save the configuration with the best validation macro F1 (ties: earliest in
    the grid). Loads no protected text or label, computes no test metric, selects no production model."""
    raise Refused(TRAINING_BLOCKED)
    _check_out(out)
    if candidate not in CANDIDATES:
        raise Refused(f"unknown candidate {candidate!r}; supported: {sorted(CANDIDATES)}")
    sp = official_split(dataset, eval_manifest, split_path)
    (train_df, train_hashes), (val_df, val_hashes) = sp["train"], sp["validation"]
    if len(train_df) < MIN_TRAINING_ROWS:
        raise Refused(f"only {len(train_df)} records in the official train part (< {MIN_TRAINING_ROWS})")
    cls, grid = CANDIDATES[candidate], [dict(g) for g in GRIDS[candidate]]
    attempts, models, scores = [], [], []
    for i, params in enumerate(grid):
        try:
            model = cls.train(train_df, **params)  # vectorizer and classifier fitted on the train part only
        except ValueError as exc:
            raise Refused(str(exc)) from None
        val_metrics = evaluate_predictions(val_df, model.predict_labels(val_df["text"].tolist()))
        diag = evaluate_predictions(train_df, model.predict_labels(train_df["text"].tolist()))["overall"]
        scores.append(val_metrics["overall"]["macro_f1"])
        models.append(model)
        attempts.append({"index": i, "classifier_params": params, "validation": _round(val_metrics),
                         "training_diagnostics": {"note": "on the records the model was fitted on; NOT validation "
                                                          "performance", "accuracy": _round(diag["accuracy"]),
                                                  "macro_f1": _round(diag["macro_f1"])}})
    if all(x is None for x in scores):
        raise Refused("validation macro F1 is undefined for every configuration; nothing saved")
    best = max(range(len(grid)), key=lambda i: (scores[i] is not None, scores[i] or 0.0, -i))
    model, created = models[best], _now()
    pipe = model.pipeline
    params = pipe.get_params()
    training = {**_part_record(train_df, train_hashes, "train"),
                "rule": "train IDs of the frozen split membership artifact, loaded from the pinned canonical CSV; "
                        "protected rows dropped by comment_id before any text or label was read",
                "languages": sp["languages"], "excluded": {"by_comment_id": 0, "by_normalised_text_only": 0}}
    record = {
        "format": TRAIN_FORMAT, "mode": CONTROLLED_MODE,
        "run_id": f"{created[:19].replace(':', '').replace('-', '')}-{uuid.uuid4().hex[:8]}", "created_utc": created,
        "command": command or ["eval_pipeline.py", CONTROLLED_MODE, "--candidate", candidate],
        "model": {"name": cls.name, "candidate": candidate, "sklearn_version": sklearn.__version__,
                  "probability_outputs": cls.probability_outputs, "config": {k: params[k] for k in CONFIG_KEYS},
                  "vectorizer": _params(pipe.named_steps["tfidf"]), "classifier": _params(pipe.named_steps["clf"]),
                  "chosen_classifier_params": grid[best],
                  "vectorizer_fingerprint_sha256": vectorizer_fingerprint(pipe)},
        "dataset": sp["dataset"], "eval_set": sp["eval_set"],
        "split": {"id": sp["membership"]["artifact_id"], "membership_artifact": sp["membership"],
                  "function": "split_dataset() (applied once, at artifact derivation)",
                  "seed": sp["seed"], "ratios": sp["ratios"], "languages": sp["languages"], "counts": sp["counts"],
                  "verified": ["split membership artifact: schema and content integrity",
                               "canonical CSV, dataset manifest and frozen manifest sha256 match the artifact "
                               "(bytes hashed only)",
                               "dataset manifest pins this frozen manifest and this canonical CSV",
                               "loaded IDs = artifact train and validation IDs exactly; every canonical ID is in "
                               "exactly one part",
                               "train, validation and protected test disjoint by comment_id; train and validation "
                               "disjoint by normalised text (against protected text: verified at derivation)"]},
        "training": training,
        "validation": {**_part_record(val_df, val_hashes, "validation"),
                       "used_for": "validation metrics and the fixed configuration comparison only; never fitted on"},
        "protected_test": {"split_part": "test", "split_id": sp["eval_set"]["split_id"],
                           "records": sp["counts"]["test"], "eval_set_csv_opened": False,
                           "eval_manifest_parsed": False, "protected_text_loaded": False,
                           "protected_labels_loaded": False,
                           "test_rows_given_to_any_model": False, "test_metrics_computed": False,
                           "note": "Only the comment_id of each protected canonical record was extracted; its "
                                   "other fields were passed over by index scanning (their raw characters were in "
                                   "the file buffer) and never parsed, kept or hashed. The frozen manifest was "
                                   "hashed, never parsed; eval_set.csv was neither opened nor hashed."},
        "search": {"primary_metric": "macro_f1 on the validation part",
                   "selection_rule": "highest validation macro F1; ties go to the earliest configuration in the grid",
                   "grid": grid, "attempts": attempts, "chosen_index": best},
        "validation_metrics": attempts[best]["validation"],
        "environment": _environment(),
        "metric_limitations": [
            "Validation metrics serve configuration comparison; the validation part also chose the configuration, "
            "so they are optimistic and are not a protected test result.",
            "Label metrics only (accuracy, precision, recall, F1, confusion matrix); no probability-based metric "
            "is computed." + ("" if cls.probability_outputs else " This model has no probabilities or confidences."),
            "Leakage checks cover identical IDs and normalised text, not paraphrases or near-duplicates.",
            "Overall four-class metrics say nothing about mixed-sentiment breakdown quality."],
        "data_use_notice": DATA_USE_NOTICE,
        "not_performed": ["protected test evaluation", "production model selection", "deployment"],
    }

    def write(staging: Path) -> None:
        model.save(staging, training_rows=len(train_df))
        record["model"]["model_sha256"] = json.loads((staging / METADATA_FILE).read_text(encoding="utf-8"))["sha256"]
        if problems := controlled_provenance_problems(record, staging, sp["test_ids"]):
            raise ValueError("training provenance failed validation: " + "; ".join(problems))
        _write_json(record, staging / PROVENANCE)

    _publish(out, write)
    return record


def evaluate(dataset: Path, eval_manifest: Path, model_dir: Path, out: Path) -> dict:
    cr.load()  # refuse before anything else
    _check_out(out)
    inp = check_inputs(dataset, eval_manifest)
    prov_path = model_dir / PROVENANCE
    if not prov_path.is_file():
        raise Refused(f"{model_dir} has no {PROVENANCE}, so its training data cannot be checked for leakage. "
                      "Training is temporarily blocked, so none can be created now.")
    prov, prov_sha = _json_hashed(prov_path, "training provenance")
    try:
        if prov.get("format") != TRAIN_FORMAT:
            raise Refused(f"{prov_path} is not a training provenance record")
        if prov["eval_set"]["manifest_sha256"] != inp["eval_set"]["manifest_sha256"]:
            raise Refused("the model was trained against a different frozen evaluation set (manifest sha256 "
                          "differs); train a new model against this set")
        controlled = prov.get("mode") == CONTROLLED_MODE
        parts = [prov["training"]] + ([prov["validation"]] if controlled else [])  # neither may hold a member
        leaked_ids = sorted({i for p in parts for i in p["comment_ids"]} & inp["ids"])
        leaked_text = len({h for p in parts for h in p["normalised_text_sha256"]} & inp["norm"])
        model_sha = prov["model"]["model_sha256"]
        model_cls = BY_NAME.get(prov["model"]["name"])
        if leaked_ids or leaked_text:
            raise Refused(f"LEAKAGE: the model's training data contains {len(leaked_ids)} evaluation comment_id(s) "
                          f"and {leaked_text} evaluation text(s) (normalised)")
        _check_recorded_parts(prov, parts, controlled, inp)
    except (KeyError, TypeError):
        raise Refused(f"training provenance is incomplete or corrupted: {prov_path}") from None
    if model_cls is None:
        raise Refused(f"unknown model type in {prov_path}: {prov['model']['name']!r}")
    try:
        model = model_cls.load(model_dir)  # checks file hashes and the four labels (TF-IDF: also sklearn version)
        saved_sha = json.loads((model_dir / METADATA_FILE).read_text(encoding="utf-8"))["sha256"]
    except (OSError, ValueError, KeyError, AttributeError) as exc:
        raise Refused(f"model artifact missing or invalid in {model_dir}: {exc}") from None
    if saved_sha != model_sha:
        raise Refused("the model file is not the one its training provenance records (sha256 differs)")
    if controlled:  # train-validate run: its saved record, and its split artifact's test part = the frozen members
        if problems := controlled_provenance_problems(prov, model_dir, inp["ids"]):
            raise Refused("training provenance failed validation: " + "; ".join(problems))
        ref = prov["split"]["membership_artifact"]
        try:
            art = sm.load(Path(ref["path"]))  # trusted file hash only
        except sm.SplitMembershipError as exc:
            raise Refused(f"the run's split membership artifact cannot be verified: {exc}") from None
        if dm.file_sha256(Path(ref["path"])) != ref["sha256"] or set(art["members"]["test"]) != inp["ids"]:
            raise Refused("the run's split membership artifact is not the one it recorded, or its test part is not "
                          "exactly the frozen members")

    df = inp["frame"]  # parsed from the bytes check_inputs verified
    cr.require_frame(df)  # independently of check_inputs, before any prediction
    predicted = (model.predict_labels(df["text"].tolist()) if hasattr(model, "predict_labels")
                 else [p.label for p in model.predict(df["text"].tolist())])
    if len(predicted) != len(df):
        raise Refused("the model did not give exactly one prediction per evaluation record")
    now = check_inputs(dataset, eval_manifest)  # nothing may have changed while the model ran
    if any(now[k] != inp[k] for k in ("eval_set", "dataset", "consumed_registry")):
        raise cr.ConsumedGuardError("dataset_changed")
    preds = pd.DataFrame({"comment_id": df["comment_id"], "predicted": predicted})
    languages = inp["eval_set"]["languages"]
    counts = {lg: {lb: int(((df["language"] == lg) & (df["sentiment"] == lb)).sum()) for lb in SENTIMENT_LABELS}
              for lg in SUPPORTED_LANGUAGES}
    warnings = es.sample_warnings(counts, languages)
    report = {"languages": languages, "records": len(df), "sample_counts": counts, "warnings": warnings,
              "metrics_reliable": not warnings, "metrics": evaluate_predictions(df, list(predicted))}
    created = _now()
    run = {
        "format": RUN_FORMAT,
        "run_id": f"{created[:19].replace(':', '').replace('-', '')}-{uuid.uuid4().hex[:8]}",
        "created_utc": created,
        "model": {"directory": str(model_dir), **prov["model"],
                  "training_provenance_sha256": prov_sha,
                  "trained_on_dataset": prov["dataset"], "training_rows": prov["training"]["rows"]},
        "eval_set": inp["eval_set"], "dataset": inp["dataset"], "consumed_registry": inp["consumed_registry"],
        "evaluation_date": created[:10], "seed": inp["eval_set"]["seed"], "languages": report["languages"],
        "primary_metric": "macro_f1", "metrics_reliable": report["metrics_reliable"],
        "sample_count": report["records"],
        "label_distribution": {lb: sum(c[lb] for c in report["sample_counts"].values()) for lb in SENTIMENT_LABELS},
        "sample_counts": report["sample_counts"],
        "metrics": _round(report["metrics"]), "warnings": report["warnings"],
        "data_use_notice": DATA_USE_NOTICE,
        "verified_before_scoring": [
            "dataset manifest matches every file and record; provenance check found no problems",
            "no dataset, member or recorded training record matches the consumed registry",
            "frozen set unchanged, valid, canonical and every member still eligible",
            "model trained against this frozen set; no training ID or normalised text is an evaluation member",
            "model files match their recorded sha256 and predict exactly the four labels",
        ] + (["train-validate run: no validation ID or normalised text is an evaluation member; its saved "
              "provenance re-validated; its trusted split artifact's test part = the frozen members exactly"]
             if controlled else []),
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


def compare(dataset: Path, eval_manifest: Path, runs: list[Path]) -> dict:
    """Read-only side-by-side of evaluation runs on the same, still-valid frozen set. Ranks and selects nothing."""
    inp = check_inputs(dataset, eval_manifest)
    if len(runs) < 2:
        raise Refused("compare needs at least two evaluation run folders")
    rows = []
    for run_dir in runs:
        r = _json(run_dir / "evaluation.json", "evaluation run")
        try:
            if r.get("format") != RUN_FORMAT:
                raise Refused(f"{run_dir} is not an evaluation run")
            if r["eval_set"]["manifest_sha256"] != inp["eval_set"]["manifest_sha256"]:
                raise Refused(f"{run_dir} was evaluated on a different frozen set; only runs on the same set compare")
            if r["dataset"]["manifest_sha256"] != inp["dataset"]["manifest_sha256"]:
                raise Refused(f"{run_dir} used a different dataset manifest; only runs on the same dataset compare")
            if r.get("consumed_registry") != inp["consumed_registry"]:
                raise Refused(f"{run_dir} was not evaluated under the current consumed registry")
            o = r["metrics"]["overall"]
            rows.append({
                "run": str(run_dir), "run_id": r["run_id"], "evaluation_date": r["created_utc"][:10],
                "model": r["model"]["name"], "model_sha256": r["model"]["model_sha256"],
                "config": r["model"].get("config"), "training_rows": r["model"]["training_rows"],
                "metrics_reliable": r.get("metrics_reliable", not r["warnings"]), "records": o["records"],
                "macro_f1": o["macro_f1"], "accuracy": o["accuracy"],
                "macro_precision": o.get("macro_precision"), "macro_recall": o.get("macro_recall"),  # older runs: None
                "per_class": {lb: {k: c[k] for k in ("precision", "recall", "f1", "support")}
                              for lb, c in o["per_class"].items()},
                "confusion_matrix": o["confusion_matrix"], "warnings": r["warnings"],
            })
        except (KeyError, TypeError, AttributeError):
            raise Refused(f"evaluation run is incomplete or corrupted: {run_dir}") from None
    if len({row["run_id"] for row in rows}) < len(rows):
        raise Refused("the same evaluation run was listed more than once")
    return {
        "format": "centi-model-comparison/1", "created_utc": _now(), "data_use_notice": DATA_USE_NOTICE, "eval_set": inp["eval_set"],
        "dataset": inp["dataset"], "primary_metric": "macro_f1",
        "all_metrics_reliable": all(row["metrics_reliable"] for row in rows),
        "runs": rows,  # in the order given; deliberately not sorted
        "note": "Comparison only; no model is selected. Selection also weighs per-class (especially mixed) "
                "results, inference speed, model size and operational reliability, and is a separate decision. "
                "Runs with metrics_reliable false must not be used to choose a model.",
    }


def main(argv: list[str] | None = None) -> int:
    given = sys.argv[1:] if argv is None else [str(a) for a in argv]
    if given[:1] == ["evaluate-preregistered"]:  # its own arguments and checks; imported here (it imports this module)
        from scripts import preregistered_route
        return preregistered_route.main(given[1:])
    if "train" in given or CONTROLLED_MODE in given:  # before parsing and before the registry is needed
        print(f"REFUSED: {TRAINING_BLOCKED}", file=sys.stderr)
        return 1
    return _main(given)


@cr.guarded_cli
def _main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Frozen-set evaluation pipeline (no text printed).")
    parser.add_argument("mode", choices=["check", "train", CONTROLLED_MODE, "evaluate", "compare"])
    parser.add_argument("--dataset", type=Path, required=True, help="dataset manifest (dataset_manifest.py snapshot)")
    parser.add_argument("--eval-set", type=Path, required=True, help="frozen set's manifest.json (eval_set.py freeze)")
    parser.add_argument("--model", type=Path, help="evaluate: folder written by `train`")
    parser.add_argument("--out", type=Path, help="train/evaluate: new folder under artifacts/evaluations/")
    parser.add_argument("--model-type", choices=sorted(MODELS), default="tfidf", help="train: which model")
    parser.add_argument("--candidate", choices=sorted(CANDIDATES), help=f"{CONTROLLED_MODE}: which candidate")
    parser.add_argument("--runs", type=Path, nargs="+", help="compare: two or more folders written by `evaluate`")
    parser.add_argument("--split", type=Path, help=f"{CONTROLLED_MODE}: frozen split membership artifact")
    args = parser.parse_args(argv)
    if not (args.mode == CONTROLLED_MODE) == bool(args.candidate) == bool(args.split):
        parser.error(f"--candidate and --split are required for {CONTROLLED_MODE} and only for {CONTROLLED_MODE}")
    if args.mode in ("train", CONTROLLED_MODE, "evaluate") and not args.out:
        parser.error(f"{args.mode} needs --out")
    if (args.mode == "compare") != bool(args.runs):
        parser.error("--runs is required for compare and only for compare")
    if (args.mode == "evaluate") != bool(args.model):
        parser.error("--model is required for evaluate and only for evaluate")
    try:
        if args.mode == "check":
            inp = check_inputs(args.dataset, args.eval_set)
            print(f"PIPELINE READY: dataset {inp['dataset']['version']} and frozen set "
                  f"({inp['eval_set']['records']} records) verified. This checks the pipeline's inputs only; "
                  "the set's own warnings (evaluate) say whether its metrics are reliable.")
        elif args.mode == "compare":
            print(json.dumps(compare(args.dataset, args.eval_set, args.runs), indent=2))
        elif args.mode == CONTROLLED_MODE:
            r = train_validate(args.dataset, args.eval_set, args.out, args.candidate, args.split,
                               ["eval_pipeline.py", *argv])
            best = r["search"]["attempts"][r["search"]["chosen_index"]]
            print(f"Fitted {len(r['search']['grid'])} fixed configuration(s) on the official train part "
                  f"({r['training']['rows']} records), scored on the validation part ({r['validation']['rows']} "
                  f"records). Saved {best['classifier_params']} (validation macro F1 "
                  f"{r['validation_metrics']['overall']['macro_f1']}) to {args.out}. The protected test set was "
                  "not opened, and nothing was selected for production.")
            print(DATA_USE_NOTICE)
        elif args.mode == "train":
            r = train(args.dataset, args.eval_set, args.out, args.model_type)
            print(f"Trained on {r['training']['rows']} records (frozen members excluded: {r['training']['excluded']}); "
                  f"saved to {args.out}. Not evaluated yet.")
            print(DATA_USE_NOTICE)
        else:
            r = evaluate(args.dataset, args.eval_set, args.model, args.out)
            o = r["metrics"]["overall"]
            print(f"Run {r['run_id']}: accuracy {o['accuracy']}, macro F1 {o['macro_f1']} on {r['sample_count']} "
                  f"records; written to {args.out}")
            print("\n".join([*(f"WARNING: {w}" for w in r["warnings"]), DATA_USE_NOTICE]))
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except (Refused, ValueError, OSError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
