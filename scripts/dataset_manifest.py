"""Dataset versions: snapshot a working file into a manifest, verify it later, report collection gaps.

Usage:
    # Status and collection-gap report (read-only, counts only)
    python scripts/dataset_manifest.py status data/annotations/working/review_01_duplicates_resolved.csv

    # Record a dataset version (new JSON file under data/, never overwritten)
    python scripts/dataset_manifest.py snapshot data/annotations/working/review_01_duplicates_resolved.csv \
        --sources data/annotations/twitter_x_196_batch.csv data/datasets/twitter_x_reviews_pilot.csv \
        --out data/manifests/dataset_v1.json [--previous data/manifests/dataset_v0.json] \
        [--redaction-log LOG [LOG ...]] [--eval-manifest data/evaluation/eval_v1/manifest.json] \n        [--evidence FILE ...]   # extra files pinned by sha256 only (later logs, decision worksheets)

    # Has anything changed since the snapshot? (read-only)
    python scripts/dataset_manifest.py verify data/manifests/dataset_v1.json

A snapshot records: version (the file's stem), creation date, every file's path and sha256,
counts at each review stage, language x label distributions, status, privacy and duplicate
counts, the provenance check result, one entry per record (comment_id, sha256 of its text,
status, source file) and, with --previous, the history and every added, removed or changed
record since that version. Nothing is silently accepted: additions, removals, text and status
changes are listed. No comment text is ever written to a manifest or printed.

`verify` re-hashes every recorded file and compares the working file's records with the
snapshot. A format 1 (historical) manifest gets an integrity check of its listed files only: it is not
usable, and its own record list is not verified. Every command refuses a consumed record, and everything
until the consumed registry is activated (docs/decisions/consumed_registry.md).
Exit codes: 0 = consistent, 1 = refused, or changes or problems found, 2 = unreadable input.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.services.annotation import (  # noqa: E402
    DATA_USE_NOTICE, TARGET_PER_CELL, assess, pipeline_counts, schema_of,
)
from scripts.annotation_readiness import NEEDED_PER_LABEL, NEEDED_PER_LANGUAGE  # noqa: E402
from scripts import consumed_registry as cr  # noqa: E402
from scripts.check_provenance import ORIGIN, trace  # noqa: E402
from scripts.export_annotations import location_problem  # noqa: E402
from scripts.validate_dataset import (  # noqa: E402
    SENTIMENT_LABELS, SUPPORTED_LANGUAGES, DatasetReadError, load_dataset,
)

FORMAT = "centi-dataset-manifest/2"
HISTORICAL_FORMAT = "centi-dataset-manifest/1"  # annotation schema 1: readable as evidence and history only


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_json_once(data: dict, dest: Path) -> None:
    """Create dest (under data/ only); refuses an existing file. Raises OSError/ValueError."""
    cr.load()  # no manifest, frozen set or split is created until the registry is usable
    if problem := location_problem(dest):
        raise ValueError(problem)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("x", encoding="utf-8", newline="\n") as f:  # "x": never overwrite
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def _bytes(path: Path) -> bytes:
    if not path.is_file():
        raise DatasetReadError(f"File not found: {path}")
    return path.read_bytes()


def _working(path: Path, data: bytes | None = None) -> pd.DataFrame:
    cr.load()  # refuse before reading
    df = load_dataset(path, data)
    if not schema_of(df.columns):  # schema 2 or 3 exactly; source_sentiment_label is never read
        raise DatasetReadError(f"{path}: not an annotation working file (schema 2 or 3)")
    return cr.require_frame(df)


def matrix(lang: pd.Series, label: pd.Series, mask: pd.Series) -> dict:
    return {lg: {lb: int((mask & (lang == lg) & (label == lb)).sum()) for lb in SENTIMENT_LABELS}
            for lg in SUPPORTED_LANGUAGES}


def summary(work: pd.DataFrame) -> dict:
    """Counts only: review stages, distributions, status, privacy and duplicate state."""
    state, issues = assess(work)
    lang = work["language"].str.strip()
    active = state["status"] != "rejected"
    eligible = state["approved"] & ~state["single"]
    problems: dict[str, int] = {}
    for i in issues:
        problems[i["problem"]] = problems.get(i["problem"], 0) + 1
    return {
        "stages": pipeline_counts(work),
        "status": {k: int(v) for k, v in state["status"].value_counts().sort_index().items()},
        "privacy_anonymized": {k or "(blank)": int(v) for k, v in
                               work.loc[active, "anonymized"].str.strip().value_counts().sort_index().items()},
        "duplicates": {"rejected_records": int((~active).sum()),
                       "unresolved_duplicate_text": problems.get(
                           "duplicate text (same after case, spacing and Unicode normalisation)", 0),
                       "duplicate_comment_id": problems.get("duplicate comment_id", 0)},
        "language": {lg: int((active & (lang == lg)).sum()) for lg in SUPPORTED_LANGUAGES},
        "label_1_unverified_by_language": matrix(lang, work["label_1"].str.strip(), active),
        "eligible_by_language": matrix(lang, work["adjudicated_label"].str.strip(), eligible),
        "problems": problems,
    }


def records(work: pd.DataFrame) -> list[dict]:
    status = assess(work)[0]["status"]
    origin = work["notes"].str.extract(ORIGIN, expand=False).fillna("")
    return [{"comment_id": i.strip(), "text_sha256": text_sha256(t), "status": s, "source_file": o}
            for i, t, s, o in zip(work["comment_id"], work["text"], status, origin)]


def diff(old: list[dict], new: list[dict]) -> dict:
    a, b = {r["comment_id"]: r for r in old}, {r["comment_id"]: r for r in new}
    both = set(a) & set(b)
    return {"added": sorted(set(b) - set(a)), "removed": sorted(set(a) - set(b)),
            "text_changed": sorted(i for i in both if a[i]["text_sha256"] != b[i]["text_sha256"]),
            "status_changed": sorted(i for i in both if a[i]["status"] != b[i]["status"])}


def snapshot(working: Path, sources: list[Path], name: str, previous: Path | None = None,
             redaction_log: Path | list[Path] | None = None, eval_manifest: Path | None = None,
             evidence: list[Path] | None = None) -> dict:
    cr.load()  # refuse before reading
    logs = [redaction_log] if isinstance(redaction_log, Path) else list(redaction_log or [])
    inputs = [("working", working), *(("source", p) for p in sources), *(("redaction_log", p) for p in logs),
              *(("evidence", p) for p in evidence or [])]
    data = [_bytes(p) for _, p in inputs]  # each file once: what is parsed is what is hashed
    work = _working(working, data[0])
    if work.empty:
        raise DatasetReadError(f"{working}: no records")
    source_frames, log_frames = {}, []
    for (role, p), raw in zip(inputs, data):
        if role == "source":
            source_frames[p.name] = cr.require_frame(load_dataset(p, raw))
        elif role == "redaction_log":
            log_frames.append(cr.require_frame(load_dataset(p, raw)))
    cr.require_distinct(work["comment_id"], [])
    # shortcut: logs are pooled, so a record whose text changed in two logs still fails; compose hashes if that ever occurs.
    log = pd.concat(log_frames, ignore_index=True) if log_frames else None
    provenance = trace(work, source_frames, log)
    files = [{"role": role, "path": str(p), "sha256": cr.sha256(raw)} for (role, p), raw in zip(inputs, data)]
    recs = records(work)
    out = {"format": FORMAT, "annotation_schema": schema_of(work.columns), "data_use_notice": DATA_USE_NOTICE,
           "version": name, "created": date.today().isoformat(), "files": files,
           "summary": summary(work), "provenance_problems": {k: len(v) for k, v in provenance.items()},
           "history": [], "changes_since_previous": None, "evaluation_set": None, "records": recs}
    if previous:
        prev_raw = previous.read_bytes()
        prev = json.loads(prev_raw.decode("utf-8"))
        if prev.get("format") not in (FORMAT, HISTORICAL_FORMAT):
            raise DatasetReadError(f"{previous}: not a dataset manifest")
        cr.require_clean([r["comment_id"] for r in prev["records"]], hashes=[r["text_sha256"] for r in prev["records"]])
        out["history"] = prev["history"] + [{"version": prev["version"], "created": prev["created"],
                                             "manifest_sha256": cr.sha256(prev_raw)}]
        out["changes_since_previous"] = diff(prev["records"], recs)
    if eval_manifest:
        em_raw = eval_manifest.read_bytes()
        em = json.loads(em_raw.decode("utf-8"))
        cr.require_clean([m["comment_id"] for m in em["members"]], hashes=[m["text_sha256"] for m in em["members"]])
        members = {m["comment_id"] for m in em["members"]}
        out["evaluation_set"] = {"manifest": str(eval_manifest), "manifest_sha256": cr.sha256(em_raw),
                                 "members": len(members),
                                 "members_missing_from_this_version": sorted(members - {r["comment_id"] for r in recs})}
    return out


def verify(manifest: dict) -> list[str]:
    """Every difference between the recorded snapshot and the files as they are now."""
    cr.load()  # refuse before reading
    fmt = manifest.get("format")
    if fmt not in (FORMAT, HISTORICAL_FORMAT):
        return ["unknown dataset manifest format: refused"]
    problems, working, working_data = [], None, None
    if fmt == FORMAT:
        recorded = manifest["records"]
        cr.require_clean([r["comment_id"] for r in recorded], hashes=[r["text_sha256"] for r in recorded])
        if not recorded or len({r["comment_id"] for r in recorded}) != len(recorded):
            problems.append("the manifest's records are empty or repeat an ID")
    for f in manifest["files"]:
        p = Path(f["path"])
        data = p.read_bytes() if p.is_file() else None
        if data is None:
            problems.append(f"{f['role']} file missing: {p}")
        elif cr.sha256(data) != f["sha256"]:
            problems.append(f"{f['role']} file changed since the snapshot (sha256 differs): {p}")
        if f["role"] == "working" and working is None:
            working, working_data = p, data
    if fmt == HISTORICAL_FORMAT:
        return problems  # integrity of the listed files only: its record list is not verified, and it is not usable
    if working is None:
        return problems + ["the manifest lists no working file"]
    if working_data is not None:
        d = diff(manifest["records"], records(_working(working, working_data)))
        problems += [f"records {k.replace('_', ' ')}: {len(v)}" for k, v in d.items() if v]
    return problems


def gap_report(work: pd.DataFrame) -> list[str]:
    """Collection gaps against the project's existing targets (no new thresholds)."""
    s = summary(work)
    lines = ["Review stages (each a separate count):"]
    lines += [f"  {k}: {v}" for k, v in s["stages"].items()]
    lab, elig = s["label_1_unverified_by_language"], s["eligible_by_language"]
    lines += ["", f"Language x label, labelled by annotator 1 (unverified) / eligible; cell target {TARGET_PER_CELL}:",
              "  lang  " + "".join(f"{lb:>16}" for lb in SENTIMENT_LABELS) + "     total"]
    for lg in SUPPORTED_LANGUAGES:
        lines.append(f"  {lg:<6}" + "".join(f"{f'{lab[lg][lb]}/{elig[lg][lb]}':>16}" for lb in SENTIMENT_LABELS)
                     + f"{sum(lab[lg].values()):>10}")
    lines += ["", f"Collection planning guide (not a required dataset size): {TARGET_PER_CELL} per language x label "
              f"cell (TARGET_PER_CELL), i.e. {4 * TARGET_PER_CELL} per language and per label.",
              f"  Evaluation adequacy needs about {NEEDED_PER_LABEL} eligible per label and {NEEDED_PER_LANGUAGE} per "
              "language (MIN_EVAL_PER_LABEL / MIN_EVAL_PER_LANGUAGE over a 15% test split); the guide covers both "
              "without demanding 200 per cell.",
              "  Readiness is decided by the readiness audit (annotation_readiness.py / eval_set.py freeze), "
              "not by reaching the guide.",
              "", "Still to collect per cell to reach the guide, if every labelled record were later verified and "
              "privacy-cleared:"]
    for lg in SUPPORTED_LANGUAGES:
        need = {lb: max(0, TARGET_PER_CELL - lab[lg][lb]) for lb in SENTIMENT_LABELS}
        lines.append(f"  {lg}: " + ", ".join(f"{lb} {n}" for lb, n in need.items()) + f" (total {sum(need.values())})")
    st = s["stages"]
    lines.append(f"  Canonically eligible (independently verified, passing every check) now: {st['evaluation_eligible']}")
    lines.append(f"  {DATA_USE_NOTICE}")
    return lines


@cr.guarded_cli
def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Dataset manifests and collection gaps (no text printed).")
    parser.add_argument("mode", choices=["status", "snapshot", "verify"])
    parser.add_argument("file", type=Path, help="working file (status, snapshot) or manifest (verify)")
    parser.add_argument("--sources", type=Path, nargs="+", default=[])
    parser.add_argument("--out", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--redaction-log", type=Path, nargs="+", default=[],
                        help="privacy_review.py logs, in order (earlier first)")
    parser.add_argument("--eval-manifest", type=Path)
    parser.add_argument("--evidence", type=Path, nargs="+", default=[], help="snapshot: further files to pin by sha256")
    args = parser.parse_args(argv)
    if args.mode == "snapshot" and not (args.sources and args.out):
        parser.error("snapshot needs --sources and --out")
    try:
        if args.mode == "status":
            print("\n".join(gap_report(_working(args.file))))
            return 0
        if args.mode == "verify":
            manifest = json.loads(args.file.read_text(encoding="utf-8"))
            problems = verify(manifest)
            ok = ("Integrity only: the listed files are unchanged. Format 1 is historical and not usable."
                  if manifest.get("format") == HISTORICAL_FORMAT else
                  "Consistent: every file and record matches the snapshot.")
            print("\n".join(f"  - {p}" for p in problems) or ok)
            return 1 if problems else 0
        if args.out.exists():
            print(f"ERROR: already exists, nothing written: {args.out}", file=sys.stderr)
            return 1
        m = snapshot(args.file, args.sources, args.out.stem, args.previous, args.redaction_log, args.eval_manifest,
                     args.evidence)
        if verify(m):  # re-reads every file and re-runs the guard just before writing
            raise cr.ConsumedGuardError("dataset_changed")
        write_json_once(m, args.out)
    except (DatasetReadError, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(f"Created {args.out}: {len(m['records'])} records, stages {m['summary']['stages']}")
    print(f"Provenance problems: {m['provenance_problems'] or 'none'}")
    if m["changes_since_previous"]:
        print("Changes since previous: " + ", ".join(f"{k} {len(v)}" for k, v in m["changes_since_previous"].items()))
    return 1 if m["provenance_problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
