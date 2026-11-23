"""Release privacy-cleared records to the blind second annotator, a few at a time.

Usage:
    # Dry run: validates the privacy worksheet and earlier releases, prints counts and IDs only
    python scripts/progressive_release.py data/annotations/worksheets/privacy_review_TWX384.csv \
        data/imports/x_fresh_384/TWX384_batch_pending.csv data/annotations/worksheets/twx384_second_review

    # Create the next release worksheet (release_01.csv, release_02.csv, ...) in that folder
    python scripts/progressive_release.py ... --write

The privacy worksheet is the cumulative one the privacy reviewer keeps filling in (columns as in
privacy_review.py); FROZEN is the file annotator 1's review_worksheet.py transfer reads, which
privacy_review.py later applies the same worksheet to. A record is released only when its own
decision is not_needed or redact, privacy_review.py's checks accept it, it is not rejected, it has
no second review yet, and no earlier release in the folder holds it. Released text is exactly what
privacy_review.py will write (the original for not_needed, redacted_text for redact), so a later
second_review.py transfer accepts the release sheet. Blank, pending, exclude and contradictory
decisions are held back. Worksheets use second_review.py's blind columns: no label_1, notes,
source labels, handles or links. FROZEN may be schema 2 or schema 3 (checked by privacy_review.plan);
schema 3 source columns are never copied into a release.

Refuses (writes nothing) if an earlier release no longer matches the privacy worksheet (decision
withdrawn, redacted_text or language changed): released text cannot be recalled, so a person must
resolve it first. Nothing is approved, labelled or adjudicated. Exit codes: 0 = done (dry run, or
written, or nothing new to release), 1 = refused, 2 = unreadable input.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.services.annotation import REJECTED  # noqa: E402
from scripts.consumed_registry import guarded_cli, load_checked  # noqa: E402
from scripts.export_annotations import location_problem, publish_csv  # noqa: E402
from scripts.prepare_x_fresh_batch import PRIVACY  # noqa: E402
from scripts.privacy_review import plan  # noqa: E402
from scripts.second_review import SHEET_COLUMNS  # noqa: E402
from scripts.validate_dataset import DatasetReadError  # noqa: E402

CLEARING = ["not_needed", "redact"]
# Numbered releases only: completed sheets (release_01_done.csv, ...) share the folder.
RELEASE_GLOB = "release_[0-9][0-9].csv"


def earlier_releases(folder: Path) -> pd.DataFrame:
    files = sorted(folder.glob(RELEASE_GLOB)) if folder.is_dir() else []
    sheets = [load_checked(f) for f in files]
    if any(list(s.columns) != SHEET_COLUMNS for s in sheets):
        raise DatasetReadError(f"every release in {folder} must have exactly {SHEET_COLUMNS}")
    return pd.concat(sheets, ignore_index=True) if sheets else pd.DataFrame(columns=SHEET_COLUMNS, dtype=str)


def next_release(sheet: pd.DataFrame, frozen: pd.DataFrame, frozen_name: str,
                 released: pd.DataFrame) -> tuple[list[str], dict, pd.DataFrame]:
    """(refusals, counts/IDs report, new release rows)."""
    refusals, contradictions, ok = plan(sheet, frozen)
    if refusals:
        return refusals, {}, pd.DataFrame()
    cleared = ok[ok["privacy_review_decision"].isin(CLEARING)].copy()
    cleared["release_text"] = cleared["redacted_text"].where(cleared["privacy_review_decision"] == "redact",
                                                             cleared["original_text"])
    at = cleared["row_pos"]
    blocked = (frozen["review_status"].str.strip().iloc[at].to_numpy() == REJECTED) \
        | (frozen["annotator_2"].str.strip().iloc[at].to_numpy() != "") \
        | (frozen["label_2"].str.strip().iloc[at].to_numpy() != "")
    cleared = cleared[~blocked].assign(cid=lambda d: d["comment_id"].str.strip()).set_index("cid")

    rid = released["comment_id"].str.strip()
    if rid.duplicated().any():
        return [f"earlier releases hold an ID twice: {rid[rid.duplicated()].tolist()[:10]}"], {}, pd.DataFrame()
    now = cleared.reindex(rid)
    stale = now["release_text"].isna().to_numpy() | (now["release_text"].to_numpy() != released["text"].to_numpy()) \
        | (now["language"].to_numpy() != released["language"].to_numpy()) \
        | (released["source_file"].to_numpy() != frozen_name)
    if stale.any():
        return [f"already released but no longer cleared with the same text/language/source_file "
                f"(resolve by hand; released text cannot be recalled): {rid[stale].tolist()[:10]}"], {}, pd.DataFrame()

    new = cleared[~cleared.index.isin(rid)]
    out = pd.DataFrame({"source_file": frozen_name, "comment_id": new["comment_id"], "language": new["language"],
                        "text": new["release_text"], "my_label": "", "uncertain": "", "review_notes": ""},
                       columns=SHEET_COLUMNS).reset_index(drop=True)
    d = sheet["privacy_review_decision"]
    report = {
        "privacy worksheet rows": len(sheet),
        "awaiting a privacy decision (blank/pending)": int(d.isin(["", "pending"]).sum()),
        "decided": {k: int((d == k).sum()) for k in ["not_needed", "redact", "exclude"]},
        "contradictory (held back)": {p: ids[:10] for p, ids in contradictions.items()},
        "released earlier": len(released),
        "eligible for this release": len(out),
        # A person decided; this only points out residue worth a second look.
        "released text still matching an automated privacy pattern": [
            i for i, t in zip(out["comment_id"], out["text"]) if any(re.search(p, t) for p in PRIVACY.values())],
    }
    return [], report, out


@guarded_cli
def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    p = argparse.ArgumentParser(description="Release privacy-cleared records to the second annotator (no text printed).")
    p.add_argument("privacy_sheet", type=Path)
    p.add_argument("frozen", type=Path, help="the pre-privacy working file annotator 1's transfer reads (read only)")
    p.add_argument("release_dir", type=Path, help="folder holding release_NN.csv worksheets (under data/)")
    p.add_argument("--write", action="store_true", help="create the next release_NN.csv")
    a = p.parse_args(argv)
    if problem := location_problem(a.release_dir / "release_00.csv"):
        print(f"ERROR: {problem}", file=sys.stderr)
        return 1
    try:
        released = earlier_releases(a.release_dir)
        refusals, report, out = next_release(load_checked(a.privacy_sheet), load_checked(a.frozen),
                                             a.frozen.name, released)
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if refusals:
        print("REFUSED: nothing released:", *refusals, sep="\n  - ", file=sys.stderr)
        return 1
    for k, v in report.items():
        print(f"{k}: {v}")
    print("IDs eligible:", out["comment_id"].tolist())
    if not a.write or out.empty:
        print("Nothing written." + ("" if a.write else " Add --write to create the next release."))
        return 0
    target = a.release_dir / f"release_{len(list(a.release_dir.glob(RELEASE_GLOB))) + 1:02d}.csv" \
        if a.release_dir.is_dir() else a.release_dir / "release_01.csv"
    a.release_dir.mkdir(parents=True, exist_ok=True)
    try:
        publish_csv(out, target, check=lambda df: [] if list(df.columns) == SHEET_COLUMNS else ["bad columns"])
    except (OSError, ValueError, DatasetReadError) as exc:
        print(f"ERROR: nothing written: {exc}", file=sys.stderr)
        return 1
    print(f"Created {target}: {len(out)} records for the second annotator only.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
