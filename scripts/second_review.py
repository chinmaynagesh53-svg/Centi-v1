"""Blind second-annotator review of an annotation working file.

Usage:
    # 1. Create a blind worksheet for annotator 2 from the privacy-reviewed file
    #    (never overwrites; must be under data/; see docs/annotation_workflow.md, section 20)
    python scripts/second_review.py create data/annotations/worksheets/second_review_01.csv \
        data/annotations/working/review_03_privacy.csv [--language en]

    # 2. Copy annotator 2's decisions into a NEW working file. Dry run unless --write is given.
    python scripts/second_review.py transfer data/annotations/worksheets/second_review_01.csv \
        data/annotations/working/review_03_privacy.csv --annotator SECOND_ID \
        [--write data/annotations/working/review_04_second_review.csv]

    # 3. Agreement and disagreement report for a working file (read-only)
    python scripts/second_review.py compare data/annotations/working/review_04_second_review.csv \
        [--coordinator COORDINATOR_ID]   # required, and aggregate output only, for a schema 3 file

The worksheet holds source_file, comment_id, language and the text (copied exactly), plus the
blank reviewer columns my_label, uncertain, review_notes. label_1, annotator_1, notes (which
hold source labels and annotator 1's notes) and every status column are left out. Rejected
records, records that already have a second review, and records whose privacy review has not
been applied (anonymized not yes/not_needed) are left out, so a second person never receives
unreviewed text. Run privacy_review.py first and build the worksheet from its output.
`--language` keeps only that language's eligible records (default: every language).

`transfer` refuses everything unless every worksheet row is complete, matches its working
record exactly once (same text and language), and SECOND_ID differs from every row's
annotator_1. It writes annotator_2, label_2, adds a note, and turns `uncertain` to yes if
annotator 2 is uncertain (it never clears annotator 1's uncertainty). review_status,
adjudicator and adjudicated_label are never touched: nothing is approved or resolved, and
disagreements stay for a person to adjudicate.

`compare` prints counts, IDs and labels only, never text. On a schema 3 file (independent evaluation) it is
coordinator-only and aggregate-only: it needs --coordinator ID, an ID that is neither annotator; it refuses while any
non-rejected, privacy-cleared record lacks either annotator's response; and it prints only the five-category
pre-adjudication kappa, its record count, the incomplete pairs left out and the number needing adjudication, never an
ID or a per-record label. In schema 3, transfer writes annotator 2's own uncertainty to uncertain_2 (yes or no).
Exit codes as review_worksheet.py.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.services.annotation import (  # noqa: E402
    ANNOTATION_SCHEMA_3, EXPLANATION_MARKER, PRIVACY_CLEARED_VALUES, REJECTED, agreement, assess, bad_schema3_notes,
    has_explanation, require_schema3_notes, responses, schema_of,
)
from scripts.check_provenance import ORIGIN  # noqa: E402
from scripts.consumed_registry import guarded_cli, load_checked  # noqa: E402
from scripts.export_annotations import location_problem, publish_csv  # noqa: E402
from scripts.validate_dataset import SENTIMENT_LABELS, SUPPORTED_LANGUAGES, DatasetReadError  # noqa: E402

SHEET_COLUMNS = ["source_file", "comment_id", "language", "text", "my_label", "uncertain", "review_notes"]
PRIVACY_CLEARED = PRIVACY_CLEARED_VALUES


def _working(df: pd.DataFrame) -> pd.DataFrame:
    if schema_of(df.columns) is None:  # schema 2 or 3, never silently reduced
        raise DatasetReadError("the working file must have the annotation template's columns (schema 2 or 3)")
    require_schema3_notes(df)  # a Schema3NotesError is a DatasetReadError
    return df


def privacy_cleared(work: pd.DataFrame) -> pd.Series:
    """Privacy review done (anonymized yes or not_needed). Others must never reach a second person."""
    return work["anonymized"].str.strip().isin(PRIVACY_CLEARED)


def in_language(work: pd.DataFrame, language: str | None) -> pd.Series:
    return work["language"].str.strip() == language if language else pd.Series(True, index=work.index)


def build_sheet(work: pd.DataFrame, language: str | None = None) -> pd.DataFrame:
    """Non-rejected, privacy-cleared records without a second review; nothing that could bias annotator 2."""
    work = _working(work)
    todo = (work["review_status"].str.strip() != REJECTED) & (work["label_2"].str.strip() == "") \
        & (work["annotator_2"].str.strip() == "") & privacy_cleared(work) & in_language(work, language)
    rows = work[todo]
    return pd.DataFrame({
        "source_file": rows["notes"].str.extract(ORIGIN, expand=False).fillna(""),
        "comment_id": rows["comment_id"], "language": rows["language"], "text": rows["text"],
        "my_label": "", "uncertain": "", "review_notes": ""})[SHEET_COLUMNS].reset_index(drop=True)


def transfer(sheet: pd.DataFrame, work: pd.DataFrame, annotator: str, sheet_name: str) -> tuple[list[str], pd.DataFrame]:
    """(refusals, new working file). Refuses the whole transfer on any problem."""
    work = _working(work)
    if list(sheet.columns) != SHEET_COLUMNS:
        raise DatasetReadError(f"worksheet columns must be exactly {SHEET_COLUMNS}")
    if sheet.empty:
        return ["the worksheet has no rows"], pd.DataFrame()
    wid = work["comment_id"].str.strip()
    unique = work.assign(_id=wid)[~wid.duplicated(keep=False)].reset_index().set_index("_id")
    sid = sheet["comment_id"].str.strip()
    found = sid.isin(unique.index)
    o = unique.reindex(sid)  # NaN rows where not found
    o.index = sheet.index
    mine, unsure = sheet["my_label"], sheet["uncertain"]
    first = o["annotator_1"].fillna("").str.strip().str.casefold()
    note = pd.Series([f"second review from {sheet_name}" + (f": {n}" if n.strip() else "")
                      for n in sheet["review_notes"]], index=sheet.index)
    schema3 = schema_of(work.columns) == ANNOTATION_SCHEMA_3
    refusals = []
    for problem, mask in (
        ("appears more than once in the worksheet", sid.duplicated(keep=False)),
        ("not found exactly once in the working file", ~found),
        ("rejected in the working file", found & (o["review_status"].str.strip() == REJECTED)),
        ("privacy review not completed in the working file (anonymized must be yes or not_needed)",
         found & ~o["anonymized"].fillna("").str.strip().isin(PRIVACY_CLEARED)),
        ("already has a second review (never overwritten)",
         found & ((o["label_2"].str.strip() != "") | (o["annotator_2"].str.strip() != ""))),
        ("source_file differs from the working record's 'from <file>' note",
         found & (sheet["source_file"] != o["notes"].str.extract(ORIGIN, expand=False).fillna(""))),
        ("language differs from the working record", found & (sheet["language"] != o["language"])),
        ("text differs from the working record (worksheet text must never be edited)",
         found & (sheet["text"] != o["text"])),
        ("second annotator is the same person as annotator_1 (not independent)",
         found & (first == annotator.strip().casefold())),
        ("uncertain must be exactly 'yes' or 'no' (blank = not reviewed yet)", ~unsure.isin(["yes", "no"])),
        (f"uncertain=no needs exactly one of {SENTIMENT_LABELS} in my_label",
         (unsure == "no") & ~mine.isin(SENTIMENT_LABELS)),
        ("uncertain=yes must leave my_label empty", (unsure == "yes") & (mine != "")),
        (f"review_notes contain '{EXPLANATION_MARKER}' (only the adjudicator adds that)",
         sheet["review_notes"].str.contains(EXPLANATION_MARKER, case=False, regex=False)),
        ("schema 3: review_notes would break the notes rule (no '|' and no 'source' in review_notes)",
         bad_schema3_notes(note) if schema3 else pd.Series(False, index=sheet.index)),
    ):
        if mask.any():
            refusals.append(f"{problem}: {int(mask.sum())} row(s), e.g. {sid[mask].tolist()[:10]}")
    if refusals:
        return refusals, pd.DataFrame()

    out = work.copy()
    rows = pd.Index(o["index"].astype(int))
    out.loc[rows, "annotator_2"] = annotator.strip()
    out.loc[rows, "label_2"] = mine.to_numpy()
    if schema3:  # annotator 2's own uncertainty, stored apart from annotator 1's
        out.loc[rows, "uncertain_2"] = unsure.to_numpy()
    else:
        out.loc[rows, "uncertain"] = [("yes" if u == "yes" else prev) for u, prev in
                                      zip(unsure, out.loc[rows, "uncertain"])]
    out.loc[rows, "notes"] = [f"{prev} | {n}" if prev else n for prev, n in zip(out.loc[rows, "notes"], note)]
    if (has_explanation(out["notes"]) & ~has_explanation(work["notes"])).any():
        raise ValueError("internal error: transfer notes would count as an adjudication explanation")
    changed = [c for c in work.columns if not out[c].equals(work[c])]
    if not set(changed) <= {"annotator_2", "label_2", "uncertain_2" if schema3 else "uncertain", "notes"}:
        raise ValueError(f"internal error: transfer would change {changed}")
    if (assess(out)[0]["approved"] & ~assess(work)[0]["approved"]).any():
        raise ValueError("internal error: transfer would approve records")
    return [], out


def compare_schema3(work: pd.DataFrame, coordinator: str | None) -> dict:
    """Schema 3: aggregate counts only, for a coordinator who is neither annotator, after both transfers.

    Refuses (DatasetReadError) without a coordinator ID distinct from every annotator_1/annotator_2, or while any
    non-rejected, privacy-cleared record lacks a valid response from either annotator. Never returns an ID or a
    per-record label: the five-category kappa (annotation.agreement) and counts.
    """
    who = (coordinator or "").strip().casefold()
    annotators = set(pd.concat([work["annotator_1"], work["annotator_2"]]).str.strip().str.casefold()) - {""}
    if not who:
        raise DatasetReadError("schema 3 compare needs --coordinator (the coordinator's ID; never an annotator)")
    if who in annotators:
        raise DatasetReadError("schema 3 compare is coordinator-only: the coordinator must not be an annotator")
    todo = (work["review_status"].str.strip() != REJECTED) & privacy_cleared(work)
    waiting = todo & ((responses(work, "1") == "") | (responses(work, "2") == ""))
    if waiting.any():
        raise DatasetReadError(f"schema 3 compare runs only after both transfers: {int(waiting.sum())} record(s) "
                               "still lack an annotator response")
    state, _ = assess(work)
    k = agreement(work)
    return {"pre_adjudication_kappa_5_categories": None if k["value"] is None else round(k["value"], 4),
            "kappa_records": k["records"], "incomplete_pairs_excluded": k["incomplete_pairs"],
            "needs_adjudication": int(state["disagreement"].sum())}


def compare(work: pd.DataFrame, coordinator: str | None = None) -> dict:
    """Agreement between label_1 and label_2 where two different annotators labelled (no text)."""
    work = _working(work)
    if schema_of(work.columns) == ANNOTATION_SCHEMA_3:
        return compare_schema3(work, coordinator)
    state, _ = assess(work)
    both = state["double_reviewed"]
    l1, l2 = work["label_1"].str.strip()[both], work["label_2"].str.strip()[both]
    ids = work["comment_id"].str.strip()[both]
    agree = l1 == l2
    kappa = None
    if both.any() and len(set(l1) | set(l2)) > 1:
        from sklearn.metrics import cohen_kappa_score
        kappa = round(float(cohen_kappa_score(l1, l2, labels=SENTIMENT_LABELS)), 4)
    lang = work["language"].str.strip()[both]
    return {
        "double_reviewed": int(both.sum()),
        "agree": int(agree.sum()), "disagree": int((~agree).sum()),
        "cohen_kappa": kappa,
        "by_language": {lg: {"double_reviewed": int((lang == lg).sum()), "agree": int((agree & (lang == lg)).sum())}
                        for lg in sorted(set(lang))},
        "label_1_x_label_2": {a: {b: int(((l1 == a) & (l2 == b)).sum()) for b in SENTIMENT_LABELS}
                              for a in SENTIMENT_LABELS},
        "second_reviewer_uncertain": work["comment_id"][(work["annotator_2"].str.strip() != "")
                                                        & (work["label_2"].str.strip() == "")].tolist(),
        "disagreements": [f"{i}: label_1 {a}, label_2 {b}" + (" (adjudicated)" if adj else " (NEEDS ADJUDICATION)")
                          for i, a, b, adj in zip(ids[~agree], l1[~agree], l2[~agree],
                                                  state["adjudicated"][both][~agree])],
    }


@guarded_cli
def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Blind second-annotator review (IDs and counts only).")
    parser.add_argument("mode", choices=["create", "transfer", "compare"])
    parser.add_argument("files", type=Path, nargs="+",
                        help="create: WORKSHEET WORKING; transfer: WORKSHEET WORKING; compare: WORKING")
    parser.add_argument("--annotator", help="transfer: the second annotator's ID (required)")
    parser.add_argument("--write", type=Path, metavar="OUTPUT", help="transfer: create this new working file")
    parser.add_argument("--language", choices=SUPPORTED_LANGUAGES, help="create: only this language's records")
    parser.add_argument("--coordinator", help="compare, schema 3 only: the coordinator's ID (never an annotator)")
    args = parser.parse_args(argv)
    if args.mode != "compare" and args.coordinator is not None:
        parser.error("--coordinator only applies to compare")
    if len(args.files) != (1 if args.mode == "compare" else 2):
        parser.error("compare takes WORKING; create and transfer take WORKSHEET WORKING")
    if args.mode != "transfer" and (args.annotator is not None or args.write):
        parser.error("--annotator and --write only apply to transfer")
    if args.mode != "create" and args.language:
        parser.error("--language only applies to create")
    for target in [args.files[0]] if args.mode == "create" else [args.write] if args.write else []:
        if target.exists():
            print(f"ERROR: already exists, nothing written: {target}", file=sys.stderr)
            return 1
        if problem := location_problem(target):
            print(f"ERROR: {problem}", file=sys.stderr)
            return 1
    try:
        if args.mode == "compare":
            result = compare(load_checked(args.files[0]), args.coordinator)
        elif args.mode == "create":
            work = _working(load_checked(args.files[1]))
            sheet = build_sheet(work, args.language)
            withheld = int(((work["review_status"].str.strip() != REJECTED) & ~privacy_cleared(work)
                            & in_language(work, args.language)).sum())
        else:
            if not (args.annotator or "").strip():
                print("ERROR: --annotator is required (the second annotator's own ID; never guessed)", file=sys.stderr)
                return 1
            refusals, out = transfer(load_checked(args.files[0]), load_checked(args.files[1]),
                                     args.annotator, args.files[0].name)
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.mode == "compare":
        for key, value in result.items():
            if key != "disagreements":
                print(f"{key}: {value}")
        if "disagreements" not in result:  # schema 3: aggregate only, no IDs or per-record labels
            return 0
        print("\nDisagreements (neither label wins automatically; adjudicate with 'adjudication: <reason>'):")
        print("\n".join(f"  {d}" for d in result["disagreements"]) or "  none")
        return 0
    if args.mode == "create":
        try:
            publish_csv(sheet, args.files[0], check=lambda df: [] if list(df.columns) == SHEET_COLUMNS
                        else ["unexpected worksheet columns"])
        except (OSError, ValueError, DatasetReadError) as exc:
            print(f"ERROR: worksheet not created: {exc}", file=sys.stderr)
            return 1
        print(f"Created {args.files[0]}: {len(sheet)} rows. label_1, annotator_1, notes and source labels "
              "are not in it. Give it only to a second person; fill my_label / uncertain / review_notes.")
        print(f"Withheld until their privacy review is applied (anonymized not yes/not_needed): {withheld}")
        return 0
    if refusals:
        print("REFUSED: nothing transferred; fix the worksheet first:", file=sys.stderr)
        for r in refusals:
            print(f"  - {r}", file=sys.stderr)
        return 1
    added = out["annotator_2"].str.strip() != load_checked(args.files[1])["annotator_2"].str.strip()
    print(f"Rows that pass every check: {int(added.sum())}; nothing approved or adjudicated.")
    if not args.write:
        print("DRY RUN: nothing written. Add --write OUTPUT to create the new working file.")
        return 0
    try:
        publish_csv(out, args.write, check=lambda df: [] if list(df.columns) == list(out.columns)
                    else ["unexpected working-file columns"])
    except (OSError, ValueError, DatasetReadError) as exc:
        print(f"ERROR: nothing written: {exc}", file=sys.stderr)
        return 1
    print(f"Created {args.write}. Run `compare` on it, then adjudicate disagreements by hand.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
