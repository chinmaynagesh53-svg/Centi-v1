"""Dataset versions: snapshot a working file into a manifest, verify it later, report collection gaps.

Usage:
    # Status and collection-gap report (read-only, counts only)
    python scripts/dataset_manifest.py status data/annotations/working/review_01_duplicates_resolved.csv

    # Record a dataset version (new JSON file under data/, never overwritten)
    python scripts/dataset_manifest.py snapshot data/annotations/working/review_01_duplicates_resolved.csv \
        --sources data/annotations/twitter_x_196_batch.csv data/datasets/twitter_x_reviews_pilot.csv \
        --out data/manifests/dataset_v1.json [--previous data/manifests/dataset_v0.json] \
        [--redaction-log LOG] [--eval-manifest data/evaluation/eval_v1/manifest.json]

    # Has anything changed since the snapshot? (read-only)
    python scripts/dataset_manifest.py verify data/manifests/dataset_v1.json

A snapshot records: version (the file's stem), creation date, every file's path and sha256,
counts at each review stage, language x label distributions, status, privacy and duplicate
counts, the provenance check result, one entry per record (comment_id, sha256 of its text,
status, source file) and, with --previous, the history and every added, removed or changed
record since that version. Nothing is silently accepted: additions, removals and text
changes are listed. No comment text is ever written to a manifest or printed.

`verify` re-hashes every recorded file and compares the working file's records with the
snapshot. Exit codes: 0 = consistent, 1 = changes or problems found, 2 = unreadable input.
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
    ANNOTATION_COLUMNS, TARGET_PER_CELL, assess, pipeline_counts,
)
from scripts.annotation_readiness import NEEDED_PER_LABEL, NEEDED_PER_LANGUAGE  # noqa: E402
from scripts.check_provenance import ORIGIN, trace  # noqa: E402
from scripts.export_annotations import location_problem  # noqa: E402
from scripts.validate_dataset import (  # noqa: E402
    SENTIMENT_LABELS, SUPPORTED_LANGUAGES, DatasetReadError, load_dataset,
)

FORMAT = "centi-dataset-manifest/1"


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_json_once(data: dict, dest: Path) -> None:
    """Create dest (under data/ only); refuses an existing file. Raises OSError/ValueError."""
    if problem := location_problem(dest):
        raise ValueError(problem)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("x", encoding="utf-8", newline="\n") as f:  # "x": never overwrite
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def _working(path: Path) -> pd.DataFrame:
    df = load_dataset(path)
    if sorted(df.columns) != sorted(ANNOTATION_COLUMNS):
        raise DatasetReadError(f"{path}: not an annotation working file")
    return df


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
    return {"added": sorted(set(b) - set(a)), "removed": sorted(set(a) - set(b)),
            "text_changed": sorted(i for i in set(a) & set(b) if a[i]["text_sha256"] != b[i]["text_sha256"]),
            "status_changed": sorted(i for i in set(a) & set(b) if a[i]["status"] != b[i]["status"])}


def snapshot(working: Path, sources: list[Path], name: str, previous: Path | None = None,
             redaction_log: Path | None = None, eval_manifest: Path | None = None) -> dict:
    work = _working(working)
    log = load_dataset(redaction_log) if redaction_log else None
    provenance = trace(work, {p.name: load_dataset(p) for p in sources}, log)
    files = [{"role": "working", "path": str(working), "sha256": file_sha256(working)}]
    files += [{"role": "source", "path": str(p), "sha256": file_sha256(p)} for p in sources]
    if redaction_log:
        files.append({"role": "redaction_log", "path": str(redaction_log), "sha256": file_sha256(redaction_log)})
    recs = records(work)
    out = {"format": FORMAT, "version": name, "created": date.today().isoformat(), "files": files,
           "summary": summary(work), "provenance_problems": {k: len(v) for k, v in provenance.items()},
           "history": [], "changes_since_previous": None, "evaluation_set": None, "records": recs}
    if previous:
        prev = json.loads(previous.read_text(encoding="utf-8"))
        if prev.get("format") != FORMAT:
            raise DatasetReadError(f"{previous}: not a dataset manifest")
        out["history"] = prev["history"] + [{"version": prev["version"], "created": prev["created"],
                                             "manifest_sha256": file_sha256(previous)}]
        out["changes_since_previous"] = diff(prev["records"], recs)
    if eval_manifest:
        em = json.loads(eval_manifest.read_text(encoding="utf-8"))
        members = {m["comment_id"] for m in em["members"]}
        out["evaluation_set"] = {"manifest": str(eval_manifest), "manifest_sha256": file_sha256(eval_manifest),
                                 "members": len(members),
                                 "members_missing_from_this_version": sorted(members - {r["comment_id"] for r in recs})}
    return out


def verify(manifest: dict) -> list[str]:
    """Every difference between the recorded snapshot and the files as they are now."""
    problems = []
    for f in manifest["files"]:
        p = Path(f["path"])
        if not p.is_file():
            problems.append(f"{f['role']} file missing: {p}")
        elif file_sha256(p) != f["sha256"]:
            problems.append(f"{f['role']} file changed since the snapshot (sha256 differs): {p}")
    working = Path(next(f["path"] for f in manifest["files"] if f["role"] == "working"))
    if working.is_file():
        d = diff(manifest["records"], records(_working(working)))
        problems += [f"records {k.replace('_', ' ')}: {len(v)} {v[:10]}" for k, v in d.items() if v]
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
    lines.append(f"  Canonically eligible (independently verified) now: {s['stages']['evaluation_eligible']}")
    return lines


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Dataset manifests and collection gaps (no text printed).")
    parser.add_argument("mode", choices=["status", "snapshot", "verify"])
    parser.add_argument("file", type=Path, help="working file (status, snapshot) or manifest (verify)")
    parser.add_argument("--sources", type=Path, nargs="+", default=[])
    parser.add_argument("--out", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--redaction-log", type=Path)
    parser.add_argument("--eval-manifest", type=Path)
    args = parser.parse_args(argv)
    if args.mode == "snapshot" and not (args.sources and args.out):
        parser.error("snapshot needs --sources and --out")
    try:
        if args.mode == "status":
            print("\n".join(gap_report(_working(args.file))))
            return 0
        if args.mode == "verify":
            problems = verify(json.loads(args.file.read_text(encoding="utf-8")))
            print("\n".join(f"  - {p}" for p in problems) or "Consistent: every file and record matches the snapshot.")
            return 1 if problems else 0
        if args.out.exists():
            print(f"ERROR: already exists, nothing written: {args.out}", file=sys.stderr)
            return 1
        m = snapshot(args.file, args.sources, args.out.stem, args.previous, args.redaction_log, args.eval_manifest)
        write_json_once(m, args.out)
    except (DatasetReadError, OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(f"Created {args.out}: {len(m['records'])} records, stages {m['summary']['stages']}")
    print(f"Provenance problems: {m['provenance_problems'] or 'none'}")
    if m["changes_since_previous"]:
        print("Changes since previous: " + ", ".join(f"{k} {len(v)}" for k, v in m["changes_since_previous"].items()))
    return 1 if m["provenance_problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
