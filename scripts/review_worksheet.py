"""Blind single-annotator review worksheet: create it, then compare it with source labels.

Usage:
    # 1. Create a new worksheet (never overwrites; must be under data/, which Git ignores)
    python scripts/review_worksheet.py create data/annotations/worksheets/review_01.csv \
        data/annotations/twitter_x_196_batch.csv data/datasets/twitter_x_reviews_pilot.csv

    # 2. After EVERY row has my_label (or uncertain=yes): compare with the source labels
    python scripts/review_worksheet.py compare data/annotations/worksheets/review_01.csv \
        data/annotations/twitter_x_196_batch.csv data/datasets/twitter_x_reviews_pilot.csv

    # 3. Copy your labels into a NEW annotation working file. Dry run unless --write is given.
    python scripts/review_worksheet.py transfer data/annotations/worksheets/review_01.csv \
        data/annotations/twitter_x_196_batch.csv data/datasets/twitter_x_reviews_pilot.csv \
        --annotator YOUR_ID [--write data/annotations/working/review_01_transferred.csv]

The worksheet holds source_file, comment_id, language, duplicate_warning, the original text
(copied exactly) and three blank columns for the reviewer: my_label, uncertain, review_notes.
Source-provided labels (a canonical file's `sentiment`, or the label an importer kept in an
annotation file's `notes`) and every other column (source references, annotators, statuses)
are left out, so they cannot influence the review. Rejected records are left out, and so are
schema 3 records whose privacy review is not applied (anonymized not yes/not_needed).

`compare` is read-only and refuses to run until the review is complete. It prints counts,
comment IDs and labels only, never text.

`transfer` validates every worksheet row against its source record (found exactly once by
source_file + comment_id, same language, identical text, duplicate_warning unedited,
uncertain exactly yes/no, one valid label when uncertain=no, none when uncertain=yes) and
refuses the whole transfer on any problem. With --write it creates a NEW file in the
annotation template's columns: each source record unchanged except annotator_1, label_1,
uncertain (uncertain_1 in schema 3) and notes (source file, duplicate warning and your review note are appended).
review_status stays pending; adjudicator, adjudicated_label and anonymisation are
never set, so nothing is approved, rejected or resolved. Canonical sources (the pilot) carry
no provenance: those fields stay blank and block approval until a person fills them in.
create and transfer take schema 2 and schema 3 files (transfer keeps a schema 3 source schema 3 and
never mixes it with other files); compare also reads historical schema 1 files but refuses schema 3:
independent evaluation sources must never be compared with their source labels.
Source files, the worksheet and existing outputs are never modified.

Exit codes: 0 = done, 1 = refused (output exists or is outside data/, review incomplete,
invalid values, edited text), 2 = a file is missing, unreadable or has unexpected columns.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.services.annotation import (  # noqa: E402
    ANNOTATION_COLUMNS, ANNOTATION_SCHEMA_3, EXPLANATION_MARKER, PENDING, REJECTED, SCHEMA3_COLUMNS,
    SCHEMA3_REVIEW_COLUMNS, UNCERTAIN_VALUES, assess, bad_schema3_notes, has_explanation, schema_of,
)
from scripts.audit_cross_batch_duplicates import load_batch  # noqa: E402
from scripts.consumed_registry import guarded_cli, load_checked, require_frame  # noqa: E402
from scripts.export_annotations import location_problem, publish_csv  # noqa: E402
from scripts.validate_dataset import (  # noqa: E402
    REQUIRED_COLUMNS, SENTIMENT_LABELS, DatasetReadError,
)

WORKSHEET_COLUMNS = ["source_file", "comment_id", "language", "duplicate_warning", "text",
                     "my_label", "uncertain", "review_notes"]
REVIEW_FIELDS = ["my_label", "uncertain", "review_notes"]
# The label an importer stored in notes, e.g. "...source-provided sentiment (unverified, ...): positive".
SOURCE_NOTE = re.compile(r"source-provided sentiment[^:]*:\s*(\S+)\s*$")


def build_worksheet(batches: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One row per non-rejected, privacy-cleared record; duplicate texts (in any file) are flagged on every copy.

    Duplicates are searched among those rows only, so a withheld record is never named in a warning.
    """
    rows = pd.concat([b.assign(source_file=name) for name, b in batches.items()], ignore_index=True)
    rows = rows[~rows["rejected"] & rows["privacy_cleared"]].reset_index(drop=True)
    warning = pd.Series("", index=rows.index)
    for _, group in rows[rows["key"] != ""].groupby("key"):
        if len(group) > 1:
            for i in group.index:
                others = "; ".join(f"{r.comment_id} ({r.source_file})" for r in group.drop(i).itertuples())
                warning[i] = (f"UNRESOLVED DUPLICATE of {others}: keep only one copy; "
                              "the other must be rejected before approval")
    out = rows.assign(duplicate_warning=warning, my_label="", uncertain="", review_notes="")
    return out[WORKSHEET_COLUMNS]


def source_labels(path: Path) -> pd.DataFrame:
    """comment_id, original text and the unverified source label for one input file."""
    df = load_checked(path)
    if schema_of(df.columns) == ANNOTATION_SCHEMA_3:  # checked first: nothing of the file is read further
        raise DatasetReadError(f"{path.name}: schema 3 (independent evaluation source) files are never compared "
                               "with source labels")
    if sorted(df.columns) == sorted(REQUIRED_COLUMNS):
        label = df["sentiment"].str.strip()
    else:
        load_batch(path, historical=True)  # schema check (compare writes nothing); raises DatasetReadError
        label = df["notes"].str.extract(SOURCE_NOTE, expand=False).fillna("")
    return pd.DataFrame({"comment_id": df["comment_id"].str.strip(), "original": df["text"], "source": label})


def compare(sheet: pd.DataFrame, sources: dict[str, pd.DataFrame]) -> tuple[list[str], dict]:
    """(refusals, result). Refuses if the review is incomplete or the worksheet was altered."""
    if list(sheet.columns) != WORKSHEET_COLUMNS:
        raise DatasetReadError(f"worksheet columns must be exactly {WORKSHEET_COLUMNS}")
    mine, unsure = sheet["my_label"].str.strip(), sheet["uncertain"].str.strip()
    ids = sheet["comment_id"]
    known = pd.concat([s.assign(source_file=n) for n, s in sources.items()], ignore_index=True)
    known = known.drop_duplicates(["source_file", "comment_id"], keep=False)  # ambiguous IDs -> "not found"
    merged = sheet.merge(known, on=["source_file", "comment_id"], how="left")
    refusals = []
    for problem, mask in (
        ("invalid my_label", (mine != "") & ~mine.isin(SENTIMENT_LABELS)),
        ("invalid uncertain", ~unsure.isin(UNCERTAIN_VALUES)),
        ("not reviewed yet (no my_label and not uncertain=yes)", (mine == "") & (unsure != "yes")),
        ("not found in the given source files", merged["original"].isna()),
        ("text differs from the original (worksheet text must never be edited)",
         merged["original"].notna() & (merged["original"] != sheet["text"])),
    ):
        if mask.any():
            refusals.append(f"{problem}: {int(mask.sum())} row(s), e.g. {ids[mask].tolist()[:10]}")
    if refusals:
        return refusals, {}
    source = merged["source"].fillna("")
    settled = (unsure != "yes") & (source != "")
    disagree = settled & (mine != source)
    result = {
        "rows": len(sheet),
        "uncertain (not compared)": int((unsure == "yes").sum()),
        "no source label": int(((unsure != "yes") & (source == "")).sum()),
        "agree": int((settled & ~disagree).sum()),
        "disagree": int(disagree.sum()),
        "disagreements": [f"{i} ({f}): yours {m}, source {s}" for i, f, m, s in
                          zip(ids[disagree], sheet["source_file"][disagree], mine[disagree], source[disagree])],
    }
    return [], result


# Review fields a source record must still have blank: transfer never overwrites earlier review work.
PRIOR_REVIEW = ["annotator_1", "label_1", "annotator_2", "label_2", "uncertain", "adjudicator", "adjudicated_label"]
PRIOR_REVIEW_3 = [c for c in SCHEMA3_REVIEW_COLUMNS if c not in ("review_status", "notes")]


def uncertain_column(columns) -> str:
    """Where annotator 1's uncertainty goes: schema 3 keeps it apart from annotator 2's and the adjudicator's."""
    return "uncertain_1" if list(columns) == SCHEMA3_COLUMNS else "uncertain"


def annotation_rows(name: str, raw: pd.DataFrame) -> pd.DataFrame:
    """Every record of one source file in the annotation template's columns, nothing invented.

    Annotation files (schema 2 or 3) are copied as they are, in their own schema. Canonical files (comment_id,text,language,sentiment)
    have no provenance or anonymisation: those stay blank (which blocks approval)
    and the unverified source label is kept in notes, as the batch importer does.
    """
    if sorted(raw.columns) != sorted(REQUIRED_COLUMNS):
        schema = schema_of(raw.columns)
        if schema is None:  # selecting columns would silently convert it
            raise DatasetReadError(f"{name}: only canonical or schema 2/3 annotation files can be transferred")
        return raw[SCHEMA3_COLUMNS if schema == ANNOTATION_SCHEMA_3 else ANNOTATION_COLUMNS].copy()
    rows = pd.DataFrame("", index=raw.index, columns=ANNOTATION_COLUMNS)
    rows[["comment_id", "text", "language"]] = raw[["comment_id", "text", "language"]]
    rows["review_status"] = PENDING
    rows["notes"] = ("canonical source: no provenance or anonymisation recorded, fill these in "
                     "before approval; source-provided sentiment (unverified, not an annotation): "
                     + raw["sentiment"].str.strip())
    return rows


def transfer(sheet: pd.DataFrame, sources: dict[str, tuple[pd.DataFrame, pd.DataFrame]],
             annotator: str) -> tuple[list[str], pd.DataFrame]:
    """(refusals, working-file rows). sources maps file name -> (load_batch view, raw file).

    Refuses the whole transfer if any row is incomplete, invalid or does not match its source.
    Worksheet values are checked exactly as written; nothing is stripped or corrected.
    """
    if list(sheet.columns) != WORKSHEET_COLUMNS:
        raise DatasetReadError(f"worksheet columns must be exactly {WORKSHEET_COLUMNS}")
    if sheet.empty:
        return ["the worksheet has no rows"], pd.DataFrame()
    expected = build_worksheet({n: b for n, (b, _) in sources.items()})
    parts = [annotation_rows(n, raw) for n, (_, raw) in sources.items()]
    columns = list(parts[0].columns)
    if any(list(p.columns) != columns for p in parts):  # one working file has one schema
        raise DatasetReadError("schema 3 files can only be transferred together with other schema 3 files")
    originals = pd.concat([p.assign(source_file=n, key_id=raw["comment_id"].str.strip(),
                                    cleared=b["privacy_cleared"].to_numpy())
                           for p, (n, (b, raw)) in zip(parts, sources.items())], ignore_index=True)
    originals = originals[(originals["review_status"].str.strip() != REJECTED)
                          & originals["cleared"]].reset_index(drop=True)
    if originals["key_id"].tolist() != expected["comment_id"].tolist():  # same files, same filter
        raise ValueError("internal error: source records and expected worksheet rows are misaligned")
    originals["duplicate_warning"] = expected["duplicate_warning"]
    # Ambiguous IDs are dropped so they count as "not found".
    originals = originals.drop_duplicates(["source_file", "key_id"], keep=False).add_prefix("o_")
    m = sheet.merge(originals, how="left", left_on=["source_file", "comment_id"],
                    right_on=["o_source_file", "o_key_id"])
    mine, unsure, ids = m["my_label"], m["uncertain"], m["comment_id"]
    found = m["o_key_id"].notna()
    repeated = m.duplicated(["source_file", "comment_id"], keep=False)
    prior = PRIOR_REVIEW_3 if columns == SCHEMA3_COLUMNS else PRIOR_REVIEW
    reviewed_before = found & ((m[[f"o_{c}" for c in prior]].fillna("") != "").any(axis=1)
                               | ~m["o_review_status"].fillna("").str.strip().isin(["", PENDING]))
    # Built before the checks: the notes a transfer writes must never already hold an explanation.
    notes = pd.Series([" | ".join(p for p in parts if p) for parts in zip(
        "from " + m["source_file"], m["o_notes"].fillna(""), m["duplicate_warning"],
        m["review_notes"].map(lambda n: f"reviewer note: {n}" if n.strip() else ""))], index=m.index)
    refusals = []
    for problem, mask in (
        (f"notes contain '{EXPLANATION_MARKER}' (only the adjudicator adds that, in the working file, "
         "after the transfer)", notes.str.contains(EXPLANATION_MARKER, case=False, regex=False)),
        ("schema 3: notes would break the notes rule (no '|' and no 'source' in review_notes)",
         bad_schema3_notes(notes) if columns == SCHEMA3_COLUMNS else pd.Series(False, index=m.index)),
        ("missing comment_id", ids.str.strip() == ""),
        ("appears more than once in the worksheet", repeated),
        ("comment_id used in more than one source file (ambiguous in one working file)",
         ids.duplicated(keep=False) & ~repeated),
        ("unknown source_file (not one of the given source files)", ~m["source_file"].isin(sources)),
        ("source record not found exactly once (missing, rejected or duplicate comment_id)",
         m["source_file"].isin(sources) & ~found),
        ("language differs from the source record", found & (m["language"] != m["o_language"])),
        ("text differs from the original (worksheet text must never be edited)", found & (m["text"] != m["o_text"])),
        ("duplicate_warning was edited (it must stay as created)",
         found & (m["duplicate_warning"] != m["o_duplicate_warning"])),
        ("source record already has review data (transfer never overwrites it)", reviewed_before),
        ("uncertain must be exactly 'yes' or 'no' (blank = not reviewed yet)", ~unsure.isin(["yes", "no"])),
        (f"uncertain=no needs exactly one of {SENTIMENT_LABELS} in my_label",
         (unsure == "no") & ~mine.isin(SENTIMENT_LABELS)),
        ("uncertain=yes must leave my_label empty", (unsure == "yes") & (mine != "")),
    ):
        if mask.any():
            refusals.append(f"{problem}: {int(mask.sum())} row(s), e.g. {ids[mask].tolist()[:10]}")
    if refusals:
        return refusals, pd.DataFrame()

    out = m[[f"o_{c}" for c in columns]].set_axis(columns, axis=1)
    out["annotator_1"], out["label_1"], out[uncertain_column(columns)] = annotator, mine, unsure
    out["notes"] = notes
    if has_explanation(out["notes"]).any():  # the refusal above makes this impossible
        raise ValueError("internal error: transfer notes would count as an adjudication explanation")
    if assess(out)[0]["approved"].any():  # cannot happen (status stays pending); never risk it
        raise ValueError("internal error: transfer would approve records")
    return [], out


def _load_inputs(files: list[Path], loader) -> dict[str, pd.DataFrame]:
    if len({p.name for p in files}) < len(files):
        raise DatasetReadError("input file names must differ (they identify records in the worksheet)")
    return {p.name: loader(p) for p in files}


@guarded_cli
def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Blind single-annotator review worksheet (IDs and counts only).")
    parser.add_argument("mode", choices=["create", "compare", "transfer"])
    parser.add_argument("worksheet", type=Path, help="worksheet CSV (new file for create; completed one otherwise)")
    parser.add_argument("files", type=Path, nargs="+", help="annotation working files or canonical datasets (read only)")
    parser.add_argument("--annotator", help="transfer: your annotator ID, recorded as annotator_1 (required)")
    parser.add_argument("--write", type=Path, metavar="OUTPUT",
                        help="transfer: create this new working file (without it, transfer is a dry run)")
    args = parser.parse_args(argv)
    if args.mode != "transfer" and (args.annotator is not None or args.write):
        parser.error("--annotator and --write only apply to transfer")
    if args.mode == "transfer":
        return _run_transfer(args)

    if args.mode == "create":
        if args.worksheet.exists():
            print(f"ERROR: worksheet already exists, nothing written: {args.worksheet}", file=sys.stderr)
            return 1
        if problem := location_problem(args.worksheet):
            print(f"ERROR: {problem}", file=sys.stderr)
            return 1
        try:
            batches = _load_inputs(args.files, lambda p: require_frame(load_batch(p)))
            sheet = build_worksheet(batches)
        except DatasetReadError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        try:
            publish_csv(sheet, args.worksheet, check=lambda df: [] if list(df.columns) == WORKSHEET_COLUMNS
                        else ["unexpected worksheet columns"])
        except FileExistsError:
            print(f"ERROR: worksheet already exists, nothing written: {args.worksheet}", file=sys.stderr)
            return 1
        except (OSError, ValueError, DatasetReadError) as exc:
            print(f"ERROR: worksheet not created: {exc}", file=sys.stderr)
            return 1
        dups = sheet["duplicate_warning"] != ""
        print(f"Created {args.worksheet}: {len(sheet)} rows, {int(dups.sum())} flagged as unresolved duplicates")
        for name in sorted(sheet["source_file"].unique()):
            print(f"  {name}: {int((sheet['source_file'] == name).sum())} rows")
        withheld = sum(int((~b["rejected"] & ~b["privacy_cleared"]).sum()) for b in batches.values())
        print(f"Withheld until their privacy review is applied (schema 3, anonymized not yes/not_needed): {withheld}")
        print("Source labels are not in the worksheet. Fill my_label / uncertain / review_notes only.")
        return 0

    try:
        sources = _load_inputs(args.files, source_labels)
        refusals, result = compare(load_checked(args.worksheet), sources)
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if refusals:
        print("REFUSED: finish or repair the worksheet before comparing:", file=sys.stderr)
        for r in refusals:
            print(f"  - {r}", file=sys.stderr)
        return 1
    for key, value in result.items():
        if key != "disagreements":
            print(f"{key}: {value}")
    print("\nDisagreements to investigate (neither label wins automatically):")
    print("\n".join(f"  {d}" for d in result["disagreements"]) or "  none")
    print("\nAgreement with the source label is not independent verification: the source labels "
          "are the collector's own. Reviewed records can at most be approved_single_review.")
    return 0


def _run_transfer(args) -> int:
    annotator = (args.annotator or "").strip()
    if not annotator:
        print("ERROR: --annotator is required (your own annotator ID; it is never guessed)", file=sys.stderr)
        return 1
    if args.write:
        if args.write.exists():
            print(f"ERROR: output already exists, nothing written: {args.write}", file=sys.stderr)
            return 1
        if problem := location_problem(args.write):
            print(f"ERROR: {problem}", file=sys.stderr)
            return 1
    try:
        sources = _load_inputs(args.files, lambda p: (load_batch(p), load_checked(p)))
        refusals, out = transfer(load_checked(args.worksheet), sources, annotator)
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if refusals:
        print("REFUSED: nothing transferred; fix the worksheet first:", file=sys.stderr)
        for r in refusals:
            print(f"  - {r}", file=sys.stderr)
        return 1

    unsure = out[uncertain_column(out.columns)] == "yes"
    origin = out["notes"].str.extract(r"^from ([^|]+?)(?: \||$)", expand=False)
    flagged = out["notes"].str.contains("UNRESOLVED DUPLICATE of", regex=False)
    print(f"Rows that pass every check: {len(out)}")
    for name, n in origin.value_counts().sort_index().items():
        print(f"  {name}: {n} rows")
    print(f"Labelled: {int((~unsure).sum())} " + str({lb: int((out['label_1'] == lb).sum()) for lb in SENTIMENT_LABELS}))
    print(f"Uncertain (no label, stays unresolved): {int(unsure.sum())}")
    print(f"Unresolved duplicate rows (both copies kept, warning copied to notes): {int(flagged.sum())}")
    print("Nothing is approved or rejected: review_status stays pending; adjudicator, adjudicated_label, "
          "provenance and anonymisation are untouched.")
    if not args.write:
        print("\nDRY RUN: nothing written. Add --write OUTPUT to create the working file.")
        return 0
    try:
        publish_csv(out, args.write, check=lambda df: [] if list(df.columns) in (ANNOTATION_COLUMNS, SCHEMA3_COLUMNS)
                    else ["unexpected working-file columns"])
    except FileExistsError:
        print(f"ERROR: output already exists, nothing written: {args.write}", file=sys.stderr)
        return 1
    except (OSError, ValueError, DatasetReadError) as exc:
        print(f"ERROR: nothing written: {exc}", file=sys.stderr)
        return 1
    print(f"\nCreated {args.write}: {len(out)} rows, all pending.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
