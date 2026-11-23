"""Load the one overall sentiment model a run uses, by explicit type, with readiness states and identity.

Loading itself is done by TfidfBaseline.load / XlmRoberta.load (file hashes, four labels, library versions).
This module adds:
- the type match: the folder's metadata must name the requested model type; nothing is detected or substituted;
- production provenance: a production model needs a valid `training_provenance.json` that was written at
  training time and names this exact checkpoint (training is temporarily blocked, so none can be created now);
- an identity record (hashes, versions, provenance references) for the run summary.

It never calls `xlm_roberta.load_base()` (base model with a random head), never downloads, never falls back.
`production: true` means only that the checkpoint has valid production provenance. It is NOT a model-selection
or approval record; that is a separate owner decision.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import Path

from backend.app.models import tfidf_baseline as tf, xlm_roberta as xr

METADATA_FILE = "metadata.json"
# Must equal scripts/eval_pipeline.py PROVENANCE / TRAIN_FORMAT (checked by test_model_loader).
PROVENANCE_FILE = "training_provenance.json"
TRAIN_FORMAT = "centi-training-run/1"
MODEL_TYPES = {"tfidf": (tf.MODEL_NAME, tf.TfidfBaseline), "xlmr": (xr.MODEL_NAME, xr.XlmRoberta)}
SELECTION_NOTE = "Provenance check only; this is not a model-selection or production-approval record."
_HEX64 = re.compile(r"[0-9a-f]{64}")

log = logging.getLogger("centi.model")


def log_event(event: str, **fields) -> None:
    """One JSON log line. Callers pass counts, codes and hashes only: never comment text, IDs or messages."""
    log.info(json.dumps({"event": event, **fields}, sort_keys=True))


class ModelUnavailable(Exception):
    """No model can be used. status: unavailable | invalid | not_production; reason: a stable code."""

    def __init__(self, status: str, reason: str, message: str):
        super().__init__(message)
        self.status, self.reason = status, reason


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_json(path: Path, status: str, code: str) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise ModelUnavailable(status, code, f"{path.name} is unreadable or not valid JSON") from None
    if not isinstance(data, dict):
        raise ModelUnavailable(status, code, f"{path.name} is not a JSON object")
    return data


def _hex(value) -> bool:
    return isinstance(value, str) and bool(_HEX64.fullmatch(value))


def check_provenance(prov: dict, model_name: str, metadata: dict) -> tuple[str, str]:
    """("", "") if `prov` is a valid production training record for this checkpoint, else (code, problem).

    Checks what the record itself can prove. The leakage check against the frozen set's members was done by
    eval_pipeline.py at training time and is repeated by `eval_pipeline.py evaluate`; it needs the protected
    evaluation files, which serving never reads.
    """
    try:
        if prov.get("format") != TRAIN_FORMAT:
            return "provenance_invalid", f"format is not {TRAIN_FORMAT}"
        if not isinstance(prov.get("created_utc"), str) or not prov["created_utc"]:
            return "provenance_invalid", "no created_utc (training run identity)"
        model, dataset, eval_set, training = prov["model"], prov["dataset"], prov["eval_set"], prov["training"]
        # model identity: the record must name this exact checkpoint
        if model.get("name") != model_name:
            return "provenance_mismatch", "provenance names a different model type"
        if not _hex(model.get("model_sha256")) or model["model_sha256"] != metadata.get("sha256"):
            return "provenance_mismatch", "provenance model_sha256 is not this checkpoint's weights hash"
        if model_name == xr.MODEL_NAME and (model.get("base_model") != xr.BASE_MODEL
                                            or model.get("config") != metadata.get("config")):
            return "provenance_mismatch", "provenance base model or training config differs from the checkpoint"
        # dataset manifest identity
        if not (_hex(dataset.get("manifest_sha256")) and _hex(dataset.get("working_sha256"))):
            return "provenance_invalid", "dataset manifest identity (sha256) missing"
        # frozen evaluation set identity
        if not (_hex(eval_set.get("manifest_sha256")) and _hex(eval_set.get("eval_csv_sha256"))
                and isinstance(eval_set.get("split_id"), str) and eval_set.get("canonical") is True):
            return "provenance_invalid", "frozen evaluation set identity missing or not canonical"
        # training/evaluation separation, as recorded
        ids, hashes, excluded = training["comment_ids"], training["normalised_text_sha256"], training["excluded"]
        rows = training["rows"]
        if not (isinstance(rows, int) and rows > 0 and isinstance(ids, list) and isinstance(hashes, list)
                and len(ids) == rows and len(set(ids)) == rows and len(hashes) == rows
                and all(_hex(h) for h in hashes)):
            return "provenance_invalid", "training record (rows, IDs, text hashes) is incomplete or inconsistent"
        if not all(isinstance(excluded.get(k), int) for k in ("by_comment_id", "by_normalised_text_only")):
            return "provenance_invalid", "no record of excluding the frozen evaluation members"
        if metadata.get("training_rows") != rows:
            return "provenance_mismatch", "provenance training rows differ from the checkpoint metadata"
    except (KeyError, TypeError, AttributeError):
        return "provenance_invalid", "provenance record is incomplete or corrupted"
    return "", ""


def _identity(model_type: str, directory: Path, metadata: dict, metadata_sha: str) -> dict:
    info = {"model_type": model_type, "model_name": metadata.get("model"), "model_dir": directory.name,
            "weights_sha256": metadata.get("sha256"), "metadata_sha256": metadata_sha,
            "training_rows": metadata.get("training_rows")}
    if model_type == "xlmr":
        info.update(base_model=metadata.get("base_model"), base_model_revision=metadata.get("base_model_revision"),
                    max_length=(metadata.get("config") or {}).get("max_length"),
                    torch_version=metadata.get("torch_version"),
                    transformers_version=metadata.get("transformers_version"))
    else:
        info["sklearn_version"] = metadata.get("sklearn_version")
    return info


def load_model(model_dir: Path, model_type: str, research: bool = False):
    """(classifier, model_info) or ModelUnavailable. `research=True` loads a checkpoint without valid production
    provenance; the result then always has production=false. Logs model_loaded / model_unavailable."""
    try:
        classifier, info = _load(Path(model_dir), model_type, research)
    except ModelUnavailable as exc:
        log_event("model_unavailable", model_type=model_type, status=exc.status, reason=exc.reason)
        raise
    log_event("model_loaded", model_type=model_type, weights_sha256=info["weights_sha256"],
              production=info["production"], provenance_sha256=(info["provenance"] or {}).get("sha256"))
    return classifier, info


def _load(directory: Path, model_type: str, research: bool):
    if model_type not in MODEL_TYPES:
        raise ModelUnavailable("invalid", "unknown_model_type", f"model type must be one of {sorted(MODEL_TYPES)}")
    model_name, model_cls = MODEL_TYPES[model_type]
    if not directory.is_dir():
        raise ModelUnavailable("unavailable", "model_dir_missing", f"model folder not found: {directory.name}")
    meta_path = directory / METADATA_FILE
    if not meta_path.is_file():
        raise ModelUnavailable("unavailable", "metadata_missing", f"{METADATA_FILE} not found in {directory.name}")
    metadata = _read_json(meta_path, "invalid", "metadata_unreadable")
    if metadata.get("model") != model_name:  # explicit choice: never load what the folder happens to hold
        raise ModelUnavailable("invalid", "model_type_mismatch",
                               f"{directory.name} holds {metadata.get('model')!r}, not the requested {model_name!r}")
    metadata_sha = _sha256(meta_path)

    prov_path, provenance, problem = directory / PROVENANCE_FILE, None, ("", "")
    if not prov_path.is_file():
        problem = ("provenance_missing",
                   f"no {PROVENANCE_FILE}; training is temporarily blocked, so none can be created now")
    else:
        try:
            prov = _read_json(prov_path, "not_production", "provenance_unreadable")
            problem = check_provenance(prov, model_name, metadata)
            provenance = {"sha256": _sha256(prov_path), "created_utc": prov.get("created_utc"),
                          "dataset_manifest_sha256": (prov.get("dataset") or {}).get("manifest_sha256"),
                          "eval_set_split_id": (prov.get("eval_set") or {}).get("split_id"),
                          "eval_set_manifest_sha256": (prov.get("eval_set") or {}).get("manifest_sha256")}
        except ModelUnavailable as exc:
            problem = (exc.reason, str(exc))
        except AttributeError:  # .get on a nested non-dict
            problem = ("provenance_invalid", "provenance record is incomplete or corrupted")
    if problem[0] and not research:
        raise ModelUnavailable("not_production", problem[0],
                               f"{problem[1]}. Use --research only for non-production runs.")

    try:
        classifier = model_cls.load(directory)  # hashes, four labels, library versions, local files only
    except xr.CheckpointError as exc:
        raise ModelUnavailable("invalid", exc.code, str(exc)) from None
    except (ValueError, KeyError) as exc:
        raise ModelUnavailable("invalid", "checkpoint_invalid", str(exc)) from None
    except Exception as exc:  # noqa: BLE001 - e.g. unpickling or transformers errors; type only, never the message
        raise ModelUnavailable("invalid", "load_failed", f"model could not be loaded ({type(exc).__name__})") from None

    info = _identity(model_type, directory, metadata, metadata_sha)
    info.update(production=not research and not problem[0], provenance=provenance,
                provenance_problem=problem[0] or None, selection_note=SELECTION_NOTE)
    if research:
        info["research_note"] = "Loaded with --research: NOT a production model; results are for research only."
    return classifier, info


def check_model(model_dir: Path, model_type: str, research: bool = False) -> dict:
    """Readiness without classifying: status ready | research_only | unavailable | invalid | not_production."""
    try:
        _, info = load_model(model_dir, model_type, research)
    except ModelUnavailable as exc:
        return {"status": exc.status, "reason": exc.reason, "message": str(exc), "production": False,
                "model": None}
    return {"status": "ready" if info["production"] else "research_only", "reason": info["provenance_problem"],
            "message": "", "production": info["production"], "model": info}
