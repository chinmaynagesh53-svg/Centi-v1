"""The pre-registered scoring route (P12): score the one pre-registered candidate once on one frozen fresh set.

    python scripts/eval_pipeline.py evaluate-preregistered P5.json --set data/evaluation/<set_id>/manifest.json
    python scripts/preregistered_route.py draft     # prints the code_manifest and libraries sections; writes nothing

Design: docs/evaluation/v1_en_scoring_route_design.md, as amended by docs/decisions/v1_en_p12_scoring_route_decisions.md
(the record wins). Every step refuses (fail closed) and nothing is written unless all pass:

  1  consumed_registry.load()
  2  the output folder artifacts/evaluations/<set_id>/preregistered_run/ (set_id = the frozen set's folder name)
     must not exist: this fixed path is the one-run guard
  3  read the P5 file below, validate every field, record its SHA-256
  4  code manifest: SHA-256 of every .py under backend/app/ and scripts/ equals P5's list exactly (nothing added,
     removed or changed); its commit is an ancestor of HEAD (owner decision B2, 2026-11-24: later commits are
     allowed while every pinned file stays unchanged); `git status --porcelain` shows no pinned file;
     installed torch, transformers, scikit-learn, numpy, pandas equal P5's versions; tripwire: every loaded
     backend.app/scripts module comes from a pinned file under this repository with its pinned hash (re-run at
     step 10, after the load). A change needs a recorded owner decision and a new P5, never an override flag
  5  eval_set.verify on the frozen set (re-runs the registry guard on members; labels are read here) and the
     manifest's preregistration.sha256 equals the step 3 hash; the masters it names still match their hashes
  7  leakage: the run record's SHA-256 equals P5's; only its training/validation comment_ids and
     normalised_text_sha256 are read; refuses if any member's ID or normalised-text hash is among them. Text is
     never read and require_clean is never called on those IDs
  8  checked load: model.safetensors' SHA-256 equals P5's candidate hash, and so does every weights_sha256 in the
     pinned W5 result (whose own SHA-256 must equal P5's); metadata.json's SHA-256 equals P5's
     candidate.metadata_sha256 (owner decision M1, 2026-11-26: the wrapper then checks every other model file
     against metadata.json's hash list and refuses extra files); only then the model wrapper loads it (research_only
     accepted here, the app's loader is not used or changed); it must predict exactly the four labels
  9  predict each member once with class scores; the predicted label is the argmax of the scores
 10  steps 3-5 and every hashed input are re-checked: anything changed while the model ran refuses
 11  metrics, verdicts and disclosures; the loaded-module tripwire runs once more after them, then
     evaluation.json is published through a staging folder renamed whole

The route never writes the consumed registry, the model folder or data/, and never scores a second model.

P5 file (JSON, every field required, no other field allowed):

    {"format": "centi-preregistration/1",
     "created": "YYYY-MM-DD",                       # must not be after the frozen manifest's created date
     "set_id": "<frozen set folder name>",
     "candidate": {"model_dir": "<path>", "safetensors_sha256": "<64 hex>", "metadata_sha256": "<64 hex>"},
     "run_record": {"path": "<path>", "sha256": "<64 hex>", "normaliser": "normalise_for_duplicates"},
     "code_manifest": {"commit": "<40 hex>", "files": [{"path": "backend/app/...py", "sha256": "<64 hex>"}, ...]},
                                                    # sorted by path; every .py under backend/app/ and scripts/
     "libraries": {"torch": "...", "transformers": "...", "scikit-learn": "...", "numpy": "...", "pandas": "..."},
     "rules": {"W1_min_accuracy": 0.9, "W2_min_recall": 0.85, "W3_min_mixed_recall": 0.85,
               "W3_min_mixed_precision": 0.8,
               "W5_limits": {"single_p95_ms": 500, "batch_1000_s": 300, "load_s": 60,
                             "peak_memory_bytes": 2.5e9, "model_files_bytes": 1.5e9},
               "w5_statistic": "median" | "worst"},
     "w5_benchmark": {"path": "<path>", "sha256": "<64 hex>"},
     "calibrator": "none", "threshold": "none", "supplementary_set": "none"}

Relative paths resolve against the repository root. The rules must equal the approved ones (evaluation.py W1-W3
constants and benchmark_w5.LIMITS). P5 states the normaliser, and the run record itself must also name it
(top level or per part) as normalise_for_duplicates; a run record that does not name it is refused (P12 decision 4).

Owner decision 2026-11-23: a historical training run record is never edited. Instead P5's run_record may pin an
immutable evaluation-run companion record (the P5 schema is unchanged), written once and never edited:

    {"format": "centi-run-record-companion/1", "created": "YYYY-MM-DD",
     "run_record": {"path": "<original training run record>", "sha256": "<its 64 hex>"},
     "leakage_normaliser": "normalise_for_duplicates"}   # the evaluation-time leakage normaliser only

The route checks P5's hash of the companion, then the companion's hash of the original, and reads the IDs and
normalised-text hashes from the original only. An original that names a different normaliser still refuses.

Exit codes (via eval_pipeline.py): 0 = ok, 1 = refused, 2 = unreadable input. Prints counts and verdicts only.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import re
import subprocess
import sys
from datetime import date
from importlib import metadata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.services.annotation import DATA_USE_NOTICE  # noqa: E402
from backend.app.services import evaluation as ev  # noqa: E402
from scripts import benchmark_w5 as bw, consumed_registry as cr, eval_pipeline as ep, eval_set as es  # noqa: E402
from scripts.validate_dataset import SENTIMENT_LABELS, DatasetReadError  # noqa: E402

FORMAT = "centi-preregistration/1"
RESULT_FORMAT = "centi-preregistered-evaluation/1"
OUTPUT_ROOT = ep.OUTPUT_ROOT
RUN_DIR = "preregistered_run"
CODE_DIRS = ("backend/app", "scripts")
LIBRARIES = ("torch", "transformers", "scikit-learn", "numpy", "pandas")
NORMALISER = "normalise_for_duplicates"
COMPANION_FORMAT = "centi-run-record-companion/1"
COMPANION_FIELDS = ("format", "created", "run_record", "leakage_normaliser")
WEIGHTS_FILE = "model.safetensors"
METADATA_FILE = "metadata.json"
APPROVED_RULES = {"W1_min_accuracy": ev.W1_MIN_ACCURACY, "W2_min_recall": ev.W2_MIN_RECALL,
                  "W3_min_mixed_recall": ev.W3_MIN_MIXED_RECALL, "W3_min_mixed_precision": ev.W3_MIN_MIXED_PRECISION}
W5_LIMITS = {k: v[0] for k, v in bw.LIMITS.items()}
SCORE_LABEL = "uncalibrated model score"
CODE_LIMITATION = ("The training-time code is unverified; see docs/decisions/xlmr_tv_v1_en_01_code_version_limitation.md "
                   "§2.5. The pinned code manifest covers the scoring code only.")
INDEPENDENCE = ("Independent of Centi development; pretraining exposure excluded by post dates. The 31 December 2018 "
                "boundary is operational, not a proven exact pretraining cutoff.")
_HEX64, _HEX40 = re.compile(r"[0-9a-f]{64}"), re.compile(r"[0-9a-f]{40}")
_SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}")
Refused = ep.Refused


# --- P5 file ---

def _is_str(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def validate_p5(p) -> list[str]:
    """Every problem with a parsed P5 object (empty = valid). Never quotes values."""
    problems = []

    def obj(o, keys, where) -> bool:
        if not isinstance(o, dict):
            problems.append(f"{where} must be an object")
            return False
        if missing := set(keys) - o.keys():
            problems.append(f"{where}: missing {sorted(missing)}")
        if extra := o.keys() - set(keys):
            problems.append(f"{where}: unknown field(s) {sorted(extra)}")
        return set(keys) <= o.keys()

    def need(ok, what):
        if not ok:
            problems.append(what)

    top = ("format", "created", "set_id", "candidate", "run_record", "code_manifest", "libraries", "rules",
           "w5_benchmark", "calibrator", "threshold", "supplementary_set")
    if not obj(p, top, "P5"):
        return problems
    need(p["format"] == FORMAT, f"format must be {FORMAT}")
    try:
        need(isinstance(p["created"], str) and len(p["created"]) == 10 and bool(date.fromisoformat(p["created"])),
             "created must be a YYYY-MM-DD date")
    except (TypeError, ValueError):
        problems.append("created must be a YYYY-MM-DD date")
    need(isinstance(p["set_id"], str) and bool(_SLUG.fullmatch(p["set_id"])), "set_id must be a folder name")
    if obj(p["candidate"], ("model_dir", "safetensors_sha256", "metadata_sha256"), "candidate"):
        need(_is_str(p["candidate"]["model_dir"]), "candidate.model_dir must be a path")
        for key in ("safetensors_sha256", "metadata_sha256"):
            need(isinstance(p["candidate"][key], str) and bool(_HEX64.fullmatch(p["candidate"][key])),
                 f"candidate.{key} invalid")
    for name, extra in (("run_record", ("normaliser",)), ("w5_benchmark", ())):
        if obj(p[name], ("path", "sha256", *extra), name):
            need(_is_str(p[name]["path"]), f"{name}.path must be a path")
            need(isinstance(p[name]["sha256"], str) and bool(_HEX64.fullmatch(p[name]["sha256"])),
                 f"{name}.sha256 invalid")
    if isinstance(p["run_record"], dict) and "normaliser" in p["run_record"]:
        need(p["run_record"]["normaliser"] == NORMALISER, f"run_record.normaliser must be {NORMALISER}")
    if obj(p["code_manifest"], ("commit", "files"), "code_manifest"):
        cm = p["code_manifest"]
        need(isinstance(cm["commit"], str) and bool(_HEX40.fullmatch(cm["commit"])), "code_manifest.commit invalid")
        files = cm["files"]
        ok = isinstance(files, list) and bool(files) and all(
            isinstance(f, dict) and set(f) == {"path", "sha256"} and _is_str(f["path"]) and f["path"].endswith(".py")
            and isinstance(f["sha256"], str) and bool(_HEX64.fullmatch(f["sha256"])) for f in files)
        need(ok, "code_manifest.files must be a non-empty list of {path, sha256} for .py files")
        if ok:
            paths = [f["path"] for f in files]
            need(paths == sorted(set(paths)), "code_manifest.files must be sorted by path, without repeats")
    if obj(p["libraries"], LIBRARIES, "libraries"):
        need(all(_is_str(v) for v in p["libraries"].values()), "libraries must give exact version strings")
    if obj(p["rules"], (*APPROVED_RULES, "W5_limits", "w5_statistic"), "rules"):
        r = p["rules"]
        need(all(_is_num(r[k]) for k in APPROVED_RULES), "rules W1-W3 must be numbers")
        need(all(_is_num(r[k]) and r[k] == v for k, v in APPROVED_RULES.items()),
             "rules W1-W3 differ from the approved rules (v1_en_p5_readiness_decisions.md §1)")
        if obj(r["W5_limits"], W5_LIMITS, "rules.W5_limits"):
            need(all(_is_num(r["W5_limits"][k]) and r["W5_limits"][k] == v for k, v in W5_LIMITS.items()),
                 "rules.W5_limits must be numbers equal to the approved W5 limits")
        need(r["w5_statistic"] in ("median", "worst"), "rules.w5_statistic must be median or worst")
    for k in ("calibrator", "threshold", "supplementary_set"):
        need(p[k] == "none", f"{k} must be none in this cycle")
    return problems


def _read_json_hashed(path: Path, what: str) -> tuple[dict, str]:
    """(object, sha256) from one read. Missing or unparseable is unreadable input (exit 2)."""
    try:
        raw = Path(path).read_bytes()
    except OSError:
        raise DatasetReadError(f"{what} not found or unreadable: {path}") from None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise DatasetReadError(f"{what} is not valid JSON: {path}") from None
    if not isinstance(data, dict):
        raise DatasetReadError(f"{what} is not a JSON object: {path}")
    return data, cr.sha256(raw)


def read_p5(path: Path) -> tuple[dict, str]:
    p, sha = _read_json_hashed(path, "pre-registration file")
    if problems := validate_p5(p):
        raise Refused("pre-registration file invalid: " + "; ".join(problems))
    return p, sha


# --- code manifest (step 4) ---

def code_files(root: Path) -> list[dict]:
    """Sorted [{path, sha256}] of every .py under backend/app/ and scripts/ (paths relative, with /)."""
    files = [p for d in CODE_DIRS for p in (Path(root) / d).rglob("*.py") if p.is_file()]
    return sorted(({"path": p.relative_to(root).as_posix(), "sha256": cr.sha256(p.read_bytes())} for p in files),
                  key=lambda f: f["path"])


def run_git(root: Path, *args: str) -> str:
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        raise Refused(f"git {args[0]} failed; the commit and working tree cannot be checked") from None
    return r.stdout.decode("utf-8", "replace")


def installed_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def _dirty(porcelain: str) -> set[str]:
    """Paths named by `git status --porcelain=v1 -z` (a rename's source entry included)."""
    out, entries = set(), porcelain.split("\0")
    i = 0
    while i < len(entries):
        e = entries[i]
        if len(e) > 3:
            out.add(e[3:])
            if e[0] in "RC":  # the next entry is the original path
                i += 1
                out.add(entries[i] if i < len(entries) else "")
        i += 1
    return out


def check_code(p5: dict, root: Path, git=None, versions=None) -> None:
    git = git or (lambda *a: run_git(root, *a))
    versions = versions or installed_version
    pinned = {f["path"]: f["sha256"] for f in p5["code_manifest"]["files"]}
    now = {f["path"]: f["sha256"] for f in code_files(root)}
    added, removed = now.keys() - pinned.keys(), pinned.keys() - now.keys()
    changed = [k for k in now.keys() & pinned.keys() if now[k] != pinned[k]]
    if added or removed or changed:
        raise Refused(f"code differs from the pre-registered manifest: {len(added)} added, {len(removed)} removed, "
                      f"{len(changed)} changed. A change needs a recorded owner decision and a new P5 file")
    # owner decision B2 (2026-11-24): later commits are allowed if the pinned commit is an ancestor of HEAD; the hash
    # check above and the status check below keep every pinned file byte-identical to the pin in HEAD and on disk
    commit = p5["code_manifest"]["commit"]
    if git("merge-base", commit, "HEAD").strip() != commit:
        raise Refused("the pre-registered commit is not an ancestor of HEAD")
    status = git("status", "--porcelain=v1", "-z", "--untracked-files=all", "--", *CODE_DIRS)
    if dirty := _dirty(status) & pinned.keys():
        raise Refused(f"{len(dirty)} pinned file(s) are not committed as they are (git status shows them)")
    if wrong := [n for n in LIBRARIES if versions(n) != p5["libraries"][n]]:
        raise Refused(f"installed library version(s) differ from the pre-registration: {wrong}")


def draft_sections(root: Path = ROOT, git=None, versions=None) -> dict:
    """The code_manifest and libraries sections from the current tree, for drafting P5. Writes nothing."""
    git = git or (lambda *a: run_git(root, *a))
    versions = versions or installed_version
    return {"code_manifest": {"commit": git("rev-parse", "HEAD").strip(), "files": code_files(root)},
            "libraries": {n: versions(n) for n in LIBRARIES}}


# --- frozen set (step 5) ---

def _resolve(path: str, root: Path) -> Path:
    p = Path(path)
    return p if p.is_absolute() else Path(root) / p


def verified_set(manifest_path: Path, p5_sha: str) -> tuple[dict, str, pd.DataFrame, list[str]]:
    """(manifest, its sha256, verified frame, source ID per frame row). Raises Refused."""
    m, m_sha = _read_json_hashed(manifest_path, "frozen-set manifest")
    try:
        problems, frozen = es.inspect_set(manifest_path)  # registry guard on every member; labels read here
    except (KeyError, TypeError, AttributeError):
        raise Refused("the frozen-set manifest is incomplete or corrupted") from None
    if problems:
        raise Refused("the frozen set failed verification: " + "; ".join(problems))
    if frozen["manifest_sha256"] != m_sha:
        raise cr.ConsumedGuardError("dataset_changed")
    try:
        if m.get("canonical") is not True:
            raise Refused("the frozen set is not canonical")
        if m["preregistration"]["sha256"] != p5_sha:
            raise Refused("the frozen set's recorded pre-registration SHA-256 is not this P5 file's")
        known = {s["source_decision_record_id"] for s in m["sources"]}
        source_of = {}
        for entry in m["masters"]:  # only the ID and source columns are kept; their text is never used
            data = Path(entry["path"]).read_bytes()
            if cr.sha256(data) != entry["sha256"]:
                raise Refused("a master file named by the frozen set changed since the freeze")
            cols = pd.read_csv(io.BytesIO(data), usecols=["record_id", "source_decision_record_id"], dtype=str,
                               keep_default_na=False)
            source_of.update(zip(cols["record_id"].str.strip(), cols["source_decision_record_id"].str.strip()))
        sources = [source_of.get(i, "") for i in frozen["frame"]["comment_id"].str.strip()]
    except (KeyError, TypeError, AttributeError, ValueError, OSError):
        raise Refused("the frozen set is not a schema 3 pre-registered set (preregistration, sources or masters "
                      "missing or unreadable)") from None
    if any(s not in known for s in sources):
        raise Refused("a member's source is not among the frozen set's recorded sources")
    return m, m_sha, frozen["frame"], sources


# --- leakage (step 7) ---

def _companion(c: dict, root: Path) -> tuple[dict, str]:
    """(original training run record, its sha256) after checking an evaluation-run companion record."""
    if set(c) != set(COMPANION_FIELDS) or not isinstance(c["run_record"], dict) \
            or set(c["run_record"]) != {"path", "sha256"} or not _is_str(c["run_record"]["path"]) \
            or not (isinstance(c["run_record"]["sha256"], str) and _HEX64.fullmatch(c["run_record"]["sha256"])):
        raise Refused(f"the run-record companion must have exactly {list(COMPANION_FIELDS)}, with run_record "
                      "{path, sha256}")
    try:
        ok = isinstance(c["created"], str) and len(c["created"]) == 10 and bool(date.fromisoformat(c["created"]))
    except ValueError:
        ok = False
    if not ok:
        raise Refused("the run-record companion's created must be a YYYY-MM-DD date")
    if c["leakage_normaliser"] != NORMALISER:
        raise Refused(f"the run-record companion's leakage_normaliser must be {NORMALISER}")
    rec, sha = _read_json_hashed(_resolve(c["run_record"]["path"], root), "original run record")
    if sha != c["run_record"]["sha256"]:
        raise Refused("the original run record's SHA-256 is not the one its companion pins")
    if isinstance(rec, dict) and rec.get("format") == COMPANION_FORMAT:
        raise Refused("a run-record companion must pin the original run record, not another companion")
    return rec, sha


def check_leakage(p5: dict, manifest: dict, root: Path) -> tuple[str, str]:
    """(P5-pinned sha256, training run record sha256); equal unless P5 pins a companion record."""
    rec, sha = _read_json_hashed(_resolve(p5["run_record"]["path"], root), "run record")
    if sha != p5["run_record"]["sha256"]:
        raise Refused("the run record's SHA-256 is not the pre-registered one")
    companion = isinstance(rec, dict) and rec.get("format") == COMPANION_FORMAT
    rec, original_sha = _companion(rec, root) if companion else (rec, sha)
    ids, hashes = set(), set()
    try:
        for part in ("training", "validation"):
            r = rec[part]
            # P12 decision 4: the pinned record must name it, the run record itself or its companion (2026-11-23)
            named = r.get("normaliser", rec.get("normaliser", NORMALISER if companion else None))
            if named is None:
                raise Refused(f"the run record does not name its normaliser ({NORMALISER} is required); "
                              "historical run records are never edited, so pin an evaluation-run companion "
                              f"record ({COMPANION_FORMAT}) in P5 instead")
            if named != NORMALISER:
                raise Refused(f"the run record names a normaliser other than {NORMALISER}")
            pid, ph = r["comment_ids"], r["normalised_text_sha256"]
            if not (isinstance(pid, list) and isinstance(ph, list) and pid and len(pid) == len(ph)
                    and all(isinstance(x, str) for x in pid) and all(isinstance(x, str) for x in ph)):
                raise Refused(f"the run record's {part} IDs and hashes are missing or inconsistent")
            ids.update(x.strip() for x in pid)
            hashes.update(ph)
    except (KeyError, TypeError, AttributeError):
        raise Refused("the run record has no training/validation comment_ids and normalised_text_sha256") from None
    by_id = sum(m["comment_id"].strip() in ids for m in manifest["members"])
    by_text = sum(m["normalised_text_sha256"] in hashes for m in manifest["members"])
    if by_id or by_text:
        raise Refused(f"LEAKAGE: {by_id} member ID(s) and {by_text} member normalised text(s) are in the run "
                      "record's training or validation parts")
    return sha, original_sha


# --- checked load (step 8) ---

def load_wrapper(model_dir: Path):
    from backend.app.models.xlm_roberta import XlmRoberta
    return XlmRoberta.load(model_dir)  # checks every file against its metadata, library versions, four labels


def checked_load(p5: dict, root: Path, load=None):
    """(model, weights sha256, W5 result, its sha256). Hashes are checked BEFORE anything is loaded."""
    want = p5["candidate"]["safetensors_sha256"]
    model_dir = _resolve(p5["candidate"]["model_dir"], root)
    weights = model_dir / WEIGHTS_FILE
    if not weights.is_file():
        raise Refused(f"no {WEIGHTS_FILE} in the candidate's model folder")
    if (weights_sha := cr.sha256(weights.read_bytes())) != want:
        raise Refused("the candidate's safetensors SHA-256 is not the pre-registered one")
    # metadata.json lists every other model file's hash, so anchoring it fixes config and tokenizer files too (M1)
    meta = model_dir / METADATA_FILE
    if not meta.is_file() or cr.sha256(meta.read_bytes()) != p5["candidate"]["metadata_sha256"]:
        raise Refused(f"the candidate's {METADATA_FILE} SHA-256 is not the pre-registered one")
    w5, w5_sha = _read_json_hashed(_resolve(p5["w5_benchmark"]["path"], root), "W5 benchmark result")
    if w5_sha != p5["w5_benchmark"]["sha256"]:
        raise Refused("the W5 benchmark result's SHA-256 is not the pre-registered one")
    try:
        if w5.get("format") != bw.FORMAT:
            raise Refused(f"the W5 benchmark result is not {bw.FORMAT}")
        recorded = [r["weights_sha256"] for r in w5["runs"]] + [w5["model"]["weights_sha256"]]
        if len(w5["runs"]) != bw.RUNS or any(h != want for h in recorded):
            raise Refused("the W5 benchmark was not taken on the pre-registered weights (weights_sha256 differs)")
        if any(w5["summary"][k]["limit"] != v for k, v in W5_LIMITS.items()):
            raise Refused("the W5 benchmark's limits are not the approved ones")
        # shortcut: checks the CPU model, not the specific laptop (no hostname is recorded, for privacy)
        if "i3-1005G1" not in w5["machine"]["cpu"]:
            raise Refused("the W5 benchmark was not taken on the approved i3-1005G1 test machine")
    except (KeyError, TypeError, AttributeError):
        raise Refused("the W5 benchmark result is incomplete") from None
    try:
        model = (load or load_wrapper)(model_dir)  # research_only accepted here only (decision C)
        labels = [model.model.config.id2label[i] for i in range(len(model.model.config.id2label))]
    except Refused:
        raise
    except Exception as exc:  # noqa: BLE001 - type only, never the message
        raise Refused(f"the candidate could not be loaded ({type(exc).__name__})") from None
    if labels != SENTIMENT_LABELS:
        raise Refused("the model does not predict exactly the four sentiment labels")
    return model, weights_sha, w5, w5_sha


# --- prediction (step 9) ---

def predict(model, texts: list[str]) -> tuple[list[str], list[float], list[list[float]]]:
    """(argmax label, top score, score rows in SENTIMENT_LABELS order), one per text, from one predict call."""
    out = list(model.predict(list(texts)))
    if len(out) != len(texts):
        raise Refused("the model did not give exactly one prediction per member")
    try:
        if any(set(p.probabilities) != set(SENTIMENT_LABELS) for p in out):
            raise ValueError("score labels")
        rows = ev.check_probabilities([[float(p.probabilities[lb]) for lb in SENTIMENT_LABELS] for p in out])
    except (ValueError, TypeError, AttributeError):
        raise Refused("the model did not give one valid score vector over the four labels per member") from None
    best = rows.argmax(1)  # first in label order on ties, as calibration_metrics does
    return [SENTIMENT_LABELS[i] for i in best], [float(r[i]) for r, i in zip(rows, best)], rows.tolist()


def check_loaded_modules(p5: dict, root: Path, modules=None) -> int:
    """Design step 4 tripwire (Q1): every loaded project module must come from a pinned file under root that still
    has its pinned hash. Hashing the files on disk cannot see a project module imported from somewhere else (another
    checkout or a stale sys.path entry) or from an unpinned file such as a sourceless .pyc. Returns modules checked."""
    pinned = {f["path"]: f["sha256"] for f in p5["code_manifest"]["files"]}
    root = Path(root).resolve()
    dirs = [root / d for d in CODE_DIRS]
    names = tuple(d.replace("/", ".") for d in CODE_DIRS)

    def inside(path: Path) -> bool:
        return any(path == d or d in path.parents for d in dirs)

    checked, bad = 0, 0
    for name, mod in list((sys.modules if modules is None else modules).items()):
        file = getattr(mod, "__file__", None)
        path = Path(file).resolve() if file else None
        if not (name in names or name.startswith(tuple(n + "." for n in names)) or (path and inside(path))):
            continue
        checked += 1
        if path is None:  # a namespace package holds no code; its folders must still be ours
            bad += not all(inside(Path(x).resolve()) for x in getattr(mod, "__path__", None) or ["?"])
            continue
        rel = path.relative_to(root).as_posix() if inside(path) else None
        bad += rel not in pinned or cr.sha256(path.read_bytes()) != pinned[rel]
    if bad:
        raise Refused(f"{bad} loaded project module(s) are not the pre-registered files under this repository "
                      "(loaded from elsewhere, unpinned, or changed since)")
    return checked


# --- the route ---

def _inputs(p5_path, manifest_path, root, git, versions, modules=None):
    """Steps 3-5 (P5, code, frozen set). Re-run unchanged at step 10."""
    p5, p5_sha = read_p5(p5_path)
    if p5["set_id"] != Path(manifest_path).parent.name:
        raise Refused("the P5 file's set_id is not this frozen set's folder name")
    check_code(p5, root, git, versions)
    check_loaded_modules(p5, root, modules)
    m, m_sha, frame, sources = verified_set(Path(manifest_path), p5_sha)
    if p5["created"] > str(m.get("created")):
        raise Refused("the P5 file is dated after the freeze")
    return p5, p5_sha, m, m_sha, frame, sources


def _w5_verdict(w5: dict, statistic: str) -> dict:
    measures = {k: {"measured": w5["summary"][k][statistic], "limit": v, "unit": bw.LIMITS[k][1],
                    "passed": w5["summary"][k][statistic] <= v} for k, v in W5_LIMITS.items()}
    return {"statistic": statistic, "passed": all(x["passed"] for x in measures.values()), "measures": measures,
            "note": "Copied from the pinned W5 benchmark result; this run timed nothing."}


def evaluate_preregistered(p5_path: Path, manifest_path: Path, *, output_root: Path | None = None,
                           root: Path = ROOT, git=None, versions=None, load=None, modules=None) -> dict:
    registry = cr.load()  # 1
    manifest_path = Path(manifest_path)
    set_id = manifest_path.parent.name
    if not _SLUG.fullmatch(set_id):
        raise Refused("the frozen set's folder name is not a valid set ID")
    out = Path(output_root or OUTPUT_ROOT) / set_id / RUN_DIR  # 2
    if out.exists():
        raise Refused(f"this set was already scored, nothing written: {out}")
    p5, p5_sha, m, m_sha, frame, sources = _inputs(p5_path, manifest_path, root, git, versions, modules)  # 3, 4, 5
    run_sha = check_leakage(p5, m, root)  # 7
    model, weights_sha, w5, w5_sha = checked_load(p5, root, load)  # 8
    cr.require_frame(frame)  # independently of step 5, just before prediction
    predicted, top, rows = predict(model, frame["text"].tolist())  # 9
    again = _inputs(p5_path, manifest_path, root, git, versions, modules)  # 10: modules imported by the load are checked
    if (again[1], again[3], again[5]) != (p5_sha, m_sha, sources) or not again[4].equals(frame) \
            or check_leakage(p5, m, root) != run_sha or cr.load().identity != registry.identity:
        raise cr.ConsumedGuardError("dataset_changed")
    _, weights_now, _, w5_now = checked_load(p5, root, lambda _d: model)  # re-hash only; the loaded model is reused
    if (weights_now, w5_now) != (weights_sha, w5_sha):
        raise cr.ConsumedGuardError("dataset_changed")

    y_true = frame["sentiment"].tolist()  # 11
    metrics = ev.compute_metrics(y_true, predicted)
    rules = ev.preregistered_rule_verdicts(metrics)
    w5v = _w5_verdict(w5, p5["rules"]["w5_statistic"])
    missed = rules["missed"] + ([] if w5v["passed"] else
                                [f"W5 ({', '.join(k for k, x in w5v['measures'].items() if not x['passed'])})"])
    languages = m["selection"]["languages"]
    counts = {lg: {lb: int(((frame["language"] == lg) & (frame["sentiment"] == lb)).sum()) for lb in SENTIMENT_LABELS}
              for lg in languages}
    warnings = es.sample_warnings(counts, languages)
    cm = metrics["confusion_matrix"]["rows_true_columns_predicted"]
    mi = SENTIMENT_LABELS.index("mixed")
    shown = {("balanced_set_accuracy" if k == "accuracy" else k): v for k, v in metrics.items()}
    excluded = m["selection"].get("excluded") or []
    result = {
        "format": RESULT_FORMAT, "created_utc": ep._now(), "set_id": set_id,
        "result": "MEETS W1–W3 AND W5" if not missed else "TARGET NOT MET ON INDEPENDENT EVALUATION",
        "missed_rules": missed,
        "inputs": {"preregistration_sha256": p5_sha, "preregistration_created": p5["created"],
                   "code_commit": p5["code_manifest"]["commit"], "code_files": len(p5["code_manifest"]["files"]),
                   "libraries": p5["libraries"], "manifest_sha256": m_sha,
                   "eval_csv_sha256": m["eval_csv"]["sha256"], "run_record_sha256": run_sha[0],
                   "training_run_record_sha256": run_sha[1], "run_record_normaliser": NORMALISER, "candidate_safetensors_sha256": weights_sha,
                   "candidate_metadata_sha256": p5["candidate"]["metadata_sha256"],
                   "w5_benchmark_sha256": w5_sha, "consumed_registry": registry.identity,
                   "calibrator": "none", "threshold": "none", "supplementary_set": "none"},
        "records": len(frame),
        "metrics": {**shown, "accuracy_wording": "balanced-set accuracy (the set is balanced by quota; no "
                                                 "real-world accuracy claim)",
                    "mixed": {**metrics["per_class"]["mixed"], "row_true_mixed": cm[mi],
                              "column_predicted_mixed": [r[mi] for r in cm]}},
        "verdicts": {"W1_W3": rules, "W5": w5v,
                     "wilson_95": {**ev.wilson_intervals(metrics),
                                   "note": "Reported beside the point estimates; never decides a rule (O1)."}},
        "calibration": {**ev.calibration_metrics(y_true, rows), "score_wording": SCORE_LABEL},
        "annotation": {"kappa": m.get("kappa"),
                       "excluded_by_reason": {r: sum(x.get("reason") == r for x in excluded)
                                              for r in sorted({x.get("reason") for x in excluded}, key=str)}},
        "disclosures": {
            "data_use_notice": DATA_USE_NOTICE,
            "usage_terms": [s["usage_terms"] for s in m["sources"]],
            "per_source_counts": ev.per_source_counts(sources, y_true),
            "independence": INDEPENDENCE,
            "code_version_limitation": CODE_LIMITATION,
            "metrics_reliable": not warnings, "sample_counts": counts, "warnings": warnings,
            "mixed_breakdown": "Overall four-class metrics say nothing about mixed-sentiment breakdown quality.",
            "not_claimed": "W4 (confidence) and W6 (mixed breakdown) are not assessed by this run.",
            "one_run": "One run per set: the fixed output path refuses a second run; a local tool cannot stop a "
                       "copy of the set being scored elsewhere. Registering the set as consumed is an owner step.",
        },
        "predictions": [{"comment_id": i, "predicted_label": lb, SCORE_LABEL.replace(" ", "_"): s}
                        for i, lb, s in zip(frame["comment_id"], predicted, top)],
    }
    check_loaded_modules(p5, root, modules)  # tripwire boundary: covers project modules imported during step 11
    ep._publish(out, lambda staging: ep._write_json(result, staging / "evaluation.json"))
    return result


def summary_lines(r: dict, out: Path) -> list[str]:
    """What the CLI prints: counts, verdicts and disclosures only (no text, IDs or per-record labels)."""
    return [f"Scored {r['records']} records once; written to {out}",
            f"Result: {r['result']}" + (f" (missed: {', '.join(r['missed_rules'])})" if r["missed_rules"] else ""),
            *(f"WARNING: {w}" for w in r["disclosures"]["warnings"]),
            DATA_USE_NOTICE, *r["disclosures"]["usage_terms"]]


@cr.guarded_cli
def main(argv: list[str] | None = None) -> int:
    """`eval_pipeline.py evaluate-preregistered P5 --set MANIFEST`. 0 ok, 1 refused, 2 unreadable."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(prog="eval_pipeline.py evaluate-preregistered",
                                     description="Score the pre-registered candidate once (no text printed).")
    parser.add_argument("p5", type=Path, help="the dated pre-registration file (P5, JSON)")
    parser.add_argument("--set", dest="manifest", type=Path, required=True, help="the frozen set's manifest.json")
    args = parser.parse_args(argv)
    try:
        r = evaluate_preregistered(args.p5, args.manifest)
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except (Refused, ValueError, OSError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    print("\n".join(summary_lines(r, OUTPUT_ROOT / r["set_id"] / RUN_DIR)))
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["draft"]:
        print(json.dumps(draft_sections(), indent=2))
        sys.exit(0)
    sys.exit(main())
