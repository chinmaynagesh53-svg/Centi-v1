"""Validate a privacy-review worksheet and apply its explicit decisions to a NEW working file.

Usage:
    # Dry run: validates every decision, prints counts and IDs only, writes nothing
    python scripts/privacy_review.py data/annotations/worksheets/privacy_review_196.csv \
        data/annotations/working/review_01_duplicates_resolved.csv

    # Apply: creates a new working file and a redaction log (both new, under data/)
    python scripts/privacy_review.py data/annotations/worksheets/privacy_review_196.csv \
        data/annotations/working/review_01_duplicates_resolved.csv \
        --write data/annotations/working/review_03_privacy.csv --log data/annotations/working/review_03_privacy_log.csv

Worksheet columns: comment_id, language, original_text, privacy_review_decision, redacted_text,
review_notes. privacy_review_decision is entered by a person, one of:
    (blank) or pending  not decided yet: record unchanged, stays blocked (anonymized=no)
    not_needed          no personal details: text unchanged, anonymized=not_needed
    redact              text replaced by the reviewer's redacted_text exactly, anonymized=yes
    exclude             must not be used: record unchanged, stays blocked, note added
Nothing is inferred: blank cells or an unchanged text never count as a decision,
and no text is ever redacted automatically.

Refuses everything if the worksheet does not match the working file (columns, duplicate or
unknown IDs, edited original_text or language). A contradictory decision (unknown value,
redacted_text with a non-redact decision, missing or unchanged redacted_text, a record whose
anonymized is already yes or not_needed) leaves only that record unchanged and blocked, and is
listed. A blank anonymized (e.g. a pilot record) counts as undecided, like no.

The redaction log has one row per applied decision with the sha256 of the original and new
text (never the text), so check_provenance.py --redaction-log can trace redacted records to
their unchanged source. Source files, the worksheet and the input working file are never modified.
The working file may be schema 2 or schema 3; the new file keeps its schema and column order, and under
schema 3 the source columns (source_sentiment_label, source_decision_record_id, dates) are never changed.
The new working file has source_reference blank for every record (a post link identifies the author
even after redaction); the original stays in the unchanged input file, found by comment_id.
Exit codes: 0 = valid (and written with --write), 1 = refused or contradictions found, 2 = unreadable.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.services.annotation import require_schema3_notes, schema_of  # noqa: E402
from scripts import consumed_registry as cr  # noqa: E402
from scripts.export_annotations import location_problem, publish_csv  # noqa: E402
from scripts.validate_dataset import DatasetReadError  # noqa: E402

SHEET_COLUMNS = ["comment_id", "language", "original_text", "privacy_review_decision", "redacted_text",
                 "review_notes"]
DECISIONS = ["", "pending", "not_needed", "redact", "exclude"]
LOG_COLUMNS = ["comment_id", "decision", "worksheet", "worksheet_sha256", "original_text_sha256",
               "new_text_sha256", "applied_on"]


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def plan(sheet: pd.DataFrame, work: pd.DataFrame) -> tuple[list[str], dict[str, list[str]], pd.DataFrame]:
    """(refusals, contradictions by problem -> IDs, applicable rows with their working-file position)."""
    cr.load()  # refuse before anything else
    if list(sheet.columns) != SHEET_COLUMNS:
        raise DatasetReadError(f"privacy worksheet columns must be exactly {SHEET_COLUMNS}")
    if schema_of(work.columns) is None:
        raise DatasetReadError("the working file must have the annotation template's columns (schema 2 or 3)")
    require_schema3_notes(work)  # a Schema3NotesError is a DatasetReadError
    cr.require_frame(work)  # original and redacted text, while the original is still available
    cr.require_frame(sheet)
    sid, wid = sheet["comment_id"].str.strip(), work["comment_id"].str.strip()
    pos = pd.Series(range(len(work)), index=wid)[~wid.duplicated(keep=False).to_numpy()]
    found = sid.isin(pos.index)
    at = sid.map(pos)
    orig_text = pd.Series([work["text"].iat[int(i)] if f else None for i, f in zip(at, found)], index=sheet.index)
    orig_lang = pd.Series([work["language"].iat[int(i)] if f else None for i, f in zip(at, found)], index=sheet.index)
    refusals = []
    for problem, mask in (
        ("appears more than once in the worksheet", sid.duplicated(keep=False)),
        ("not found exactly once in the working file", ~found),
        ("original_text differs from the working file's text (worksheet edited, or text already changed)",
         found & (sheet["original_text"] != orig_text)),
        ("language differs from the working file", found & (sheet["language"] != orig_lang)),
    ):
        if mask.any():
            refusals.append(f"{problem}: {int(mask.sum())} row(s), e.g. {sid[mask].tolist()[:10]}")
    if refusals:
        return refusals, {}, pd.DataFrame()

    d, red = sheet["privacy_review_decision"], sheet["redacted_text"]
    # Blank (e.g. pilot records) means undecided, like "no"; only a real earlier decision is protected.
    already = pd.Series([work["anonymized"].iat[int(i)].strip() not in ("", "no") for i in at], index=sheet.index)
    contradictions = {}
    for problem, mask in (
        (f"unknown decision (use one of: {', '.join(x for x in DECISIONS if x)}, or leave blank)", ~d.isin(DECISIONS)),
        ("redacted_text given but the decision is not 'redact'", d.isin(["", "pending", "not_needed", "exclude"])
         & (red != "")),
        ("decision 'redact' without redacted_text", (d == "redact") & (red.str.strip() == "")),
        ("decision 'redact' but redacted_text is identical to the original", (d == "redact")
         & (red == sheet["original_text"])),
        ("working record's anonymized is already set (an earlier decision is never overwritten)",
         d.isin(["not_needed", "redact", "exclude"]) & already),
    ):
        if mask.any():
            contradictions[problem] = sid[mask].tolist()
    bad = sid.isin({i for ids in contradictions.values() for i in ids})
    keep = d.isin(["not_needed", "redact", "exclude"]) & ~bad
    ok = sheet[keep].assign(row_pos=at[keep].astype(int))  # at[keep]: an empty frame must stay empty
    return [], contradictions, ok


def apply(sheet: pd.DataFrame, work: pd.DataFrame, sheet_name: str, sheet_sha: str,
          today: date | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(new working file, redaction log). Only rows plan() accepted are changed."""
    refusals, _, ok = plan(sheet, work)
    if refusals:
        raise ValueError("refused: " + "; ".join(refusals))
    out, log = work.copy(), []
    # Post links lead to the author even after redaction; the frozen input keeps them, traceable by comment_id.
    out["source_reference"] = ""
    for r in ok.itertuples():
        i, decision, before = r.row_pos, r.privacy_review_decision, work["text"].iat[r.row_pos]
        after = r.redacted_text if decision == "redact" else before
        if decision != "exclude":
            out.iat[i, out.columns.get_loc("text")] = after
            out.iat[i, out.columns.get_loc("anonymized")] = "yes" if decision == "redact" else "not_needed"
        prev = out["notes"].iat[i]
        note = f"privacy: {decision} per {sheet_name}" + (" (stays blocked)" if decision == "exclude" else "")
        out.iat[i, out.columns.get_loc("notes")] = f"{prev} | {note}" if prev else note
        log.append([r.comment_id.strip(), decision, sheet_name, sheet_sha, text_sha256(before), text_sha256(after),
                    (today or date.today()).isoformat()])
    changed = [c for c in work.columns if not out[c].equals(work[c])]
    if not set(changed) <= {"text", "anonymized", "notes", "source_reference"}:
        raise ValueError(f"internal error: privacy apply would change {changed}")
    return out, pd.DataFrame(log, columns=LOG_COLUMNS, dtype=str)


@cr.guarded_cli
def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Validate and apply explicit privacy-review decisions (no text printed).")
    parser.add_argument("worksheet", type=Path)
    parser.add_argument("working", type=Path, help="annotation working file (read only)")
    parser.add_argument("--write", type=Path, metavar="OUTPUT", help="new working file to create")
    parser.add_argument("--log", type=Path, metavar="LOG", help="new redaction log to create (required with --write)")
    args = parser.parse_args(argv)
    if bool(args.write) != bool(args.log):
        parser.error("--write and --log go together")
    for target in [args.write, args.log] if args.write else []:
        if target.exists():
            print(f"ERROR: already exists, nothing written: {target}", file=sys.stderr)
            return 1
        if problem := location_problem(target):
            print(f"ERROR: {problem}", file=sys.stderr)
            return 1
    try:
        (sheet, sha), (work, work_sha) = cr.read_checked(args.worksheet), cr.read_checked(args.working)
        refusals, contradictions, ok = plan(sheet, work)
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if refusals:
        print("REFUSED: the worksheet does not match the working file; nothing applied:", file=sys.stderr)
        for r in refusals:
            print(f"  - {r}", file=sys.stderr)
        return 1
    d = sheet["privacy_review_decision"]
    print(f"Worksheet rows: {len(sheet)}")
    for name in ["not_needed", "redact", "exclude"]:
        print(f"  {name}: {int((d == name).sum())} ({int((ok['privacy_review_decision'] == name).sum())} applicable)")
    print(f"  pending or blank (stay blocked): {int(d.isin(['', 'pending']).sum())}")
    print("Contradictory or ambiguous (left unchanged and blocked):" if contradictions else "Contradictions: none")
    for problem, ids in contradictions.items():
        print(f"  - {problem}: {len(ids)} {ids[:10]}")
    if not args.write:
        print("DRY RUN: nothing written. Add --write OUTPUT --log LOG to create the new files.")
        return 1 if contradictions else 0
    if ok.empty:
        print("Nothing to apply: no explicit decision. Nothing written.")
        return 1
    out, log = apply(sheet, work, args.worksheet.name, sha)
    cr.require_unchanged(args.worksheet, sha, "source_changed")
    cr.require_unchanged(args.working, work_sha)
    cr.require_frame(out)  # before the log is written
    try:
        publish_csv(log, args.log, check=lambda df: [] if list(df.columns) == LOG_COLUMNS else ["bad log columns"])
        publish_csv(out, args.write, check=lambda df: [] if list(df.columns) == list(work.columns)
                    else ["unexpected working-file columns"])
    except (OSError, ValueError, DatasetReadError) as exc:
        print(f"ERROR: {exc}. If the log was created but the working file was not, the log refers to "
              "nothing; keep it aside and rerun with a new --log name.", file=sys.stderr)
        return 1
    print(f"Created {args.write} and {args.log}: {len(log)} decision(s) applied. Nothing approved.")
    return 1 if contradictions else 0


if __name__ == "__main__":
    sys.exit(main())
