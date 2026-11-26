"""Separate blind review round for approved_single_review records (M20 P1, Option B).

These records already had a second reviewer who was uncertain (annotator_2 set, label_2
blank) and were then resolved by an adjudicator as approved_single_review. The normal
`second_review.py transfer` correctly refuses them ("already has a second review"). This
round gets a genuinely independent review WITHOUT touching their history.

Usage:
    # 1. Blind worksheet (same format as second_review.py; never overwrites; must be under data/)
    python scripts/independent_review.py create data/annotations/worksheets/second_review_02.csv \
        data/annotations/working/review_15_adjudicated.csv

    # 2. Record the reviewer's decisions in a NEW, separate file. Dry run unless --write is given.
    python scripts/independent_review.py record data/annotations/worksheets/second_review_02.csv \
        data/annotations/working/review_15_adjudicated.csv --reviewer REVIEWER_ID \
        [--write data/annotations/working/independent_review_01.csv]

    # 3. Record the final adjudicator's own ID in a NEW adjudication record (dry run unless --write).
    #    Completed decisions get it; pending ones stay blank. Every other value is copied unchanged.
    python scripts/independent_review.py assign data/annotations/working/independent_adjudication_01.csv \
        --adjudicator ADJUDICATOR_ID [--write data/annotations/working/independent_adjudication_02.csv]

    # 4. Dry-run promotion preview of the final adjudication. Reads only; never promotes or writes.
    python scripts/independent_review.py preview data/annotations/working/independent_adjudication_02.csv \
        data/annotations/working/review_15_adjudicated.csv \
        --reviews data/annotations/working/independent_review_01.csv

    # 5. Promote the completed decisions into a NEW working file (dry run unless --write).
    python scripts/independent_review.py promote data/annotations/working/independent_adjudication_02.csv \
        data/annotations/working/review_15_adjudicated.csv \
        --reviews data/annotations/working/independent_review_01.csv \
        [--write data/annotations/working/review_16_independent_verified.csv]

Eligible records: review_status approved_single_review, label_2 blank, annotator_2 set (the
earlier uncertain second review), privacy review applied. The reviewer must differ from
annotator_1, annotator_2 and adjudicator. Decisions go to a separate file with
INDEPENDENT_COLUMNS; record, assign and preview never write the working file.

promote (D7) is the only step that changes review data, and only in a new working file: for each
completed decision that passes every preview check, annotator_2/label_2 become reviewer 3,
adjudicator/adjudicated_label become the final adjudicator's decision, review_status becomes
approved, and notes gain the earlier review (reviewer 2, their uncertainty, the earlier
adjudicator and label) plus the final adjudicator's notes. Nothing else changes. It refuses
everything if any record is excluded for a reason other than pending qualified Hindi review.
Promoted records join the independently verified pool, which canonical training and evaluation
draw on. Output shows IDs and counts only, never text.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.services.annotation import (  # noqa: E402
    ANNOTATION_SCHEMA_3, APPROVED, APPROVED_SINGLE, DATA_USE_NOTICE, EXPLANATION_MARKER, assess, has_explanation,
    pipeline_counts, schema_of,
)
from scripts.consumed_registry import guarded_cli, load_checked  # noqa: E402
from scripts.export_annotations import location_problem, publish_csv  # noqa: E402
from scripts.second_review import PRIVACY_CLEARED, SHEET_COLUMNS, _working, build_sheet, transfer  # noqa: E402
from scripts.validate_dataset import (  # noqa: E402
    SENTIMENT_LABELS, SUPPORTED_LANGUAGES, DatasetReadError,
)

INDEPENDENT_COLUMNS = ["comment_id", "independent_reviewer", "independent_label", "independent_uncertain",
                       "independent_notes", "worksheet"]
# The adjudication record as first written (independent_adjudication_01.csv), before adjudicator_id existed.
LEGACY_ADJUDICATION_COLUMNS = ["comment_id", "language", "annotator_1", "label_1", "earlier_adjudicator",
                               "earlier_adjudicated_label", "earlier_review_status", "reviewer_2",
                               "reviewer_2_uncertain", "reviewer_3", "reviewer_3_label", "reviewer_3_uncertain",
                               "final_label", "adjudicator_notes", "adjudication_status", "worksheet"]
ADJUDICATION_COLUMNS = [*LEGACY_ADJUDICATION_COLUMNS[:12], "adjudicator_id", *LEGACY_ADJUDICATION_COLUMNS[12:]]
EARLIER_PEOPLE = ["annotator_1", "reviewer_2", "earlier_adjudicator"]
ADJUDICATED, PENDING_HINDI = "adjudicated", "pending_qualified_hindi_review"
PREVIEW_COLUMNS = ["comment_id", "language", "final_label", "decision", "reasons"]
# adjudication record column -> the column it must equal in the working file / the independent review file
HISTORY = {"language": "language", "annotator_1": "annotator_1", "label_1": "label_1", "reviewer_2": "annotator_2",
           "earlier_adjudicator": "adjudicator", "earlier_adjudicated_label": "adjudicated_label",
           "earlier_review_status": "review_status"}
REVIEW_3 = {"reviewer_3": "independent_reviewer", "reviewer_3_label": "independent_label",
            "reviewer_3_uncertain": "independent_uncertain"}
PENDING_REASON = "pending qualified Hindi review: no final adjudication yet"
PROMOTED_COLUMNS = ["annotator_2", "label_2", "adjudicator", "adjudicated_label", "review_status", "notes"]
ELIGIBILITY_NOTE = ("Promotion adds records to the independently verified pool, so they become eligible for canonical "
                    "export and training. The duplicate, leakage and consumed-set checks still apply downstream. "
                    + DATA_USE_NOTICE)


def eligible(work: pd.DataFrame) -> pd.Series:
    """approved_single_review after an uncertain second review (annotator_2 set, label_2 blank)."""
    work = _working(work)
    if schema_of(work.columns) == ANNOTATION_SCHEMA_3:  # not an approved P8 schema 3 tool (owner, 2026-11-23)
        raise DatasetReadError("schema 3 (independent evaluation source) files are not accepted by this round")
    return (work["review_status"].str.strip() == APPROVED_SINGLE) & (work["label_2"].str.strip() == "") \
        & (work["annotator_2"].str.strip() != "")


def _blind_view(work: pd.DataFrame) -> pd.DataFrame:
    # In-memory only: hides the earlier uncertain second review so second_review's own
    # selection and validation can be reused unchanged. Never written anywhere.
    view = work.copy()
    view.loc[eligible(work), "annotator_2"] = ""
    return view


def build_round_sheet(work: pd.DataFrame) -> pd.DataFrame:
    """Blind worksheet for eligible, privacy-cleared records, in working-file order."""
    return build_sheet(_blind_view(work)[eligible(work)])


def record(sheet: pd.DataFrame, work: pd.DataFrame, reviewer: str, sheet_name: str) -> tuple[list[str], pd.DataFrame]:
    """(refusals, separate review records). Refuses everything on any problem; never changes `work`."""
    work = _working(work)
    if list(sheet.columns) != SHEET_COLUMNS:
        raise DatasetReadError(f"worksheet columns must be exactly {SHEET_COLUMNS}")
    wid = work["comment_id"].str.strip()
    by_id = work.assign(_id=wid, _ok=eligible(work))[~wid.duplicated(keep=False)].set_index("_id")
    sid = sheet["comment_id"].str.strip()
    known = sid.isin(by_id.index)  # unknown/duplicate IDs: transfer reports them
    who = reviewer.strip().casefold()
    refusals = []
    not_eligible = known & ~sid.map(by_id["_ok"]).fillna(False).astype(bool)
    if not_eligible.any():
        refusals.append("not eligible for this round (needs approved_single_review, blank label_2 and an "
                        f"earlier uncertain annotator_2): {int(not_eligible.sum())} row(s), "
                        f"e.g. {sid[not_eligible].tolist()[:10]}")
    for col in ("annotator_2", "adjudicator"):
        same = known & (sid.map(by_id[col].fillna("").str.strip().str.casefold()) == who)
        if same.any():
            refusals.append(f"reviewer is the same person as {col} (not independent): {int(same.sum())} row(s), "
                            f"e.g. {sid[same].tolist()[:10]}")
    # Every other check (duplicates, unknown IDs, rejected, privacy, edited text/language, annotator_1,
    # label/uncertain rules, adjudication marker) is second_review.transfer's, unchanged.
    refusals += transfer(sheet, _blind_view(work), reviewer, sheet_name)[0]
    if refusals:
        return refusals, pd.DataFrame(columns=INDEPENDENT_COLUMNS)
    return [], pd.DataFrame({
        "comment_id": sid, "independent_reviewer": reviewer.strip(), "independent_label": sheet["my_label"],
        "independent_uncertain": sheet["uncertain"], "independent_notes": sheet["review_notes"],
        "worksheet": sheet_name})[INDEPENDENT_COLUMNS].reset_index(drop=True)


def _is_one_of(who: pd.Series, adjudication: pd.DataFrame, cols: list[str]) -> pd.Series:
    """Per row: is `who` blank or the same person (case-insensitive) as any of `cols`?"""
    who = who.fillna("").str.strip().str.casefold()
    return (who == "") | pd.concat([adjudication[c].fillna("").str.strip().str.casefold() == who for c in cols],
                                   axis=1).any(axis=1)


def assign_adjudicator(adjudication: pd.DataFrame, adjudicator_id: str) -> tuple[list[str], pd.DataFrame]:
    """(refusals, new record with adjudicator_id). Never changes `adjudication`.

    Completed decisions get adjudicator_id; pending ones stay blank. Every other value, final
    labels, notes, statuses and earlier reviewer identities included, is copied unchanged.
    """
    if list(adjudication.columns) != LEGACY_ADJUDICATION_COLUMNS:
        raise DatasetReadError(f"adjudication record columns must be exactly {LEGACY_ADJUDICATION_COLUMNS}")
    who = adjudicator_id.strip()
    if not who:
        return ["--adjudicator is required (the final adjudicator's own ID; never guessed)"], \
            pd.DataFrame(columns=ADJUDICATION_COLUMNS)
    status = adjudication["adjudication_status"].fillna("").str.strip()
    done = status == ADJUDICATED
    refusals = []
    for problem, mask in (
            (f"adjudication_status must be '{ADJUDICATED}' or '{PENDING_HINDI}'",
             ~status.isin([ADJUDICATED, PENDING_HINDI])),
            ("adjudicator is the same person as an earlier reviewer (not independent)",
             done & _is_one_of(pd.Series(who, index=adjudication.index), adjudication,
                               EARLIER_PEOPLE + ["reviewer_3"]))):
        if mask.any():
            refusals.append(f"{problem}: {int(mask.sum())} row(s), e.g. {adjudication['comment_id'][mask].tolist()[:10]}")
    if refusals:
        return refusals, pd.DataFrame(columns=ADJUDICATION_COLUMNS)
    return [], adjudication.assign(adjudicator_id=done.map({True: who, False: ""}))[ADJUDICATION_COLUMNS]


def preview(adjudication: pd.DataFrame, reviews: pd.DataFrame, work: pd.DataFrame) -> pd.DataFrame:
    """Dry run: which adjudicated records a later, separately approved promotion could take, and why not.

    One row per adjudication-record row (PREVIEW_COLUMNS, no text or notes). decision is
    'would_promote' only when every check passes; otherwise 'excluded' with all reasons. Reads
    only; nothing is promoted, approved or written.
    """
    work = _working(work)
    for df, cols, name in ((adjudication, ADJUDICATION_COLUMNS, "adjudication record"),
                           (reviews, INDEPENDENT_COLUMNS, "independent review file")):
        if list(df.columns) != cols:
            raise DatasetReadError(f"{name} columns must be exactly {cols}")
    a = {c: adjudication[c].fillna("").str.strip() for c in ADJUDICATION_COLUMNS}
    aid = a["comment_id"]

    def aligned(df: pd.DataFrame) -> pd.DataFrame:  # df's unique-ID row for each adjudication row, else blanks
        ids = df["comment_id"].str.strip()
        found = df.assign(_found=True)[~ids.duplicated(keep=False)].set_index(ids[~ids.duplicated(keep=False)])
        out = found.reindex(aid)
        out.index = adjudication.index
        return out.fillna({"_found": False}).fillna("")

    w = aligned(work.assign(_eligible=eligible(work)))
    r = aligned(reviews)
    in_w, in_r = w["_found"].astype(bool), r["_found"].astype(bool)
    same = lambda cols, src: pd.concat([a[k] == src[v].str.strip() for k, v in cols.items()], axis=1).all(axis=1)  # noqa: E731
    status, final = a["adjudication_status"], a["final_label"]
    done = status == ADJUDICATED
    checks = [
        ("duplicate comment_id in the adjudication record", aid.duplicated(keep=False)),
        ("not found exactly once in the working file", ~in_w),
        ("not found exactly once in the independent review file", ~in_r),
        ("working record is no longer an approved_single_review awaiting independent review (already "
         "promoted or changed); never overwritten", in_w & ~w["_eligible"].astype(bool)),
        (PENDING_REASON, status == PENDING_HINDI),
        (f"adjudication_status must be '{ADJUDICATED}' or '{PENDING_HINDI}'", ~status.isin([ADJUDICATED, PENDING_HINDI])),
        ("pending record already has a final_label", ~done & (final != "")),
        (f"final_label must be one of {SENTIMENT_LABELS}", done & ~final.isin(SENTIMENT_LABELS)),
        (f"adjudicator_notes lack '{EXPLANATION_MARKER} <reason>'", done & ~has_explanation(a["adjudicator_notes"])),
        ("missing or unsupported language", ~a["language"].isin(SUPPORTED_LANGUAGES)),
        ("review history differs from the working file", in_w & ~same(HISTORY, w)),
        ("reviewer 3 fields differ from the independent review file", in_r & ~same(REVIEW_3, r)),
        ("reviewer 3 gave no valid label", (a["reviewer_3_uncertain"] != "no") | ~a["reviewer_3_label"].isin(SENTIMENT_LABELS)),
        ("reviewer 3 is not independent of earlier reviewers", _is_one_of(a["reviewer_3"], adjudication, EARLIER_PEOPLE)),
        ("completed decision has no adjudicator_id", done & (a["adjudicator_id"] == "")),
        ("pending record already has an adjudicator_id", ~done & (a["adjudicator_id"] != "")),
        ("final adjudicator is not independent of earlier reviewers",
         done & (a["adjudicator_id"] != "")
         & _is_one_of(a["adjudicator_id"], adjudication, EARLIER_PEOPLE + ["reviewer_3"])),
        ("privacy review not completed in the working file", in_w & ~w["anonymized"].str.strip().isin(PRIVACY_CLEARED)),
    ]
    reasons = pd.Series([[] for _ in aid], index=adjudication.index)
    for problem, mask in checks:
        for i in mask[mask].index:
            reasons[i].append(problem)
    return pd.DataFrame({
        "comment_id": aid, "language": a["language"], "final_label": final,
        "decision": ["excluded" if rs else "would_promote" for rs in reasons],
        "reasons": ["; ".join(rs) for rs in reasons]})[PREVIEW_COLUMNS].reset_index(drop=True)


def promote(adjudication: pd.DataFrame, reviews: pd.DataFrame, work: pd.DataFrame,
            adjudication_name: str, reviews_name: str) -> tuple[list[str], pd.DataFrame, pd.DataFrame]:
    """(refusals, new working file, preview plan). Never changes its inputs.

    Promotes every 'would_promote' record of preview(); refuses everything if any record is
    excluded for a reason other than pending qualified Hindi review, or if assess() would not
    approve a promoted record. Only PROMOTED_COLUMNS of promoted rows change.
    """
    plan = preview(adjudication, reviews, work)
    ok = (plan["decision"] == "would_promote").to_numpy()
    refusals = [f"{r.comment_id}: {r.reasons}" for r, good in zip(plan.itertuples(), ok)
                if not good and r.reasons != PENDING_REASON]
    if not ok.any():
        refusals.append("no completed decision passes every check; nothing to promote")
    if refusals:
        return refusals, pd.DataFrame(), plan
    a = adjudication.fillna("").apply(lambda c: c.str.strip())[ok]
    wid = work["comment_id"].str.strip()
    rows = pd.Index(pd.Series(work.index, index=wid).loc[a["comment_id"]])  # preview: each found exactly once
    history = [f"independent verification ({reviews_name}, {adjudication_name}): earlier annotator_2 {r.reviewer_2} "
               f"(uncertain={r.reviewer_2_uncertain}, no label_2), earlier adjudicator {r.earlier_adjudicator} "
               f"({r.earlier_adjudicated_label}, {r.earlier_review_status}); now annotator_2 = reviewer 3, "
               "adjudicator = final adjudicator" for r in a.itertuples()]
    out = work.copy()
    out.loc[rows, "annotator_2"] = a["reviewer_3"].to_numpy()
    out.loc[rows, "label_2"] = a["reviewer_3_label"].to_numpy()
    out.loc[rows, "adjudicator"] = a["adjudicator_id"].to_numpy()
    out.loc[rows, "adjudicated_label"] = a["final_label"].to_numpy()
    out.loc[rows, "review_status"] = APPROVED
    out.loc[rows, "notes"] = [" | ".join(p for p in parts if p) for parts in
                              zip(work.loc[rows, "notes"], history, a["adjudicator_notes"])]
    changed = [c for c in work.columns if not out[c].equals(work[c])]
    touched = (out != work).any(axis=1)
    if not set(changed) <= set(PROMOTED_COLUMNS) or set(touched[touched].index) != set(rows):
        raise ValueError(f"internal error: promotion would change {changed} outside the promoted rows")
    before, after = assess(work)[0], assess(out)[0]
    if not (after.loc[rows, "approved"] & ~after.loc[rows, "single"]).all():
        bad = wid[rows][~(after.loc[rows, "approved"] & ~after.loc[rows, "single"])].tolist()
        return [f"not approved by the annotation checks after promotion: {bad[:10]}"], pd.DataFrame(), plan
    others = ~work.index.isin(rows)
    if not after["approved"][others].equals(before["approved"][others]):
        raise ValueError("internal error: promotion would change the approval of other records")
    return [], out, plan


def _plan_lines(plan: pd.DataFrame) -> None:
    for row in plan.itertuples():
        print(f"  {row.comment_id}  {row.language}  {row.final_label or '-'}  {row.decision}"
              + (f"  ({row.reasons})" if row.reasons else ""))
    ok = plan["decision"] == "would_promote"
    print(f"Would promote: {int(ok.sum())}; excluded: {int((~ok).sum())}.")
    print("by language:", plan[ok]["language"].value_counts().sort_index().to_dict(),
          "by label:", plan[ok]["final_label"].value_counts().sort_index().to_dict())


def _print_preview(args: argparse.Namespace) -> int:
    try:
        plan = preview(load_checked(args.worksheet), load_checked(args.reviews), load_checked(args.working))
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print("DRY RUN: nothing promoted, approved or written. IDs and labels only, never text or notes.")
    _plan_lines(plan)
    print(ELIGIBILITY_NOTE)
    return 0


def _promote(args: argparse.Namespace) -> int:
    try:
        work = _working(load_checked(args.working))
        refusals, out, plan = promote(load_checked(args.worksheet), load_checked(args.reviews), work,
                                      args.worksheet.name, args.reviews.name)
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print("IDs and labels only, never text or notes.")
    _plan_lines(plan)
    if refusals:
        print("REFUSED: nothing promoted or written:", file=sys.stderr)
        for r in refusals:
            print(f"  - {r}", file=sys.stderr)
        return 1
    print("Eligibility after promotion:", {k: v for k, v in pipeline_counts(out).items() if k in (
        "independently_verified", "canonical_training_eligible", "evaluation_eligible")})
    print(ELIGIBILITY_NOTE)
    if not args.write:
        print("DRY RUN: nothing written. Add --write OUTPUT to create the new working file.")
        return 0
    try:
        publish_csv(out, args.write, check=lambda df: [] if list(df.columns) == list(work.columns)
                    else ["unexpected working-file columns"])
    except (OSError, ValueError, DatasetReadError) as exc:
        print(f"ERROR: nothing written: {exc}", file=sys.stderr)
        return 1
    print(f"Created {args.write}; {args.working}, {args.worksheet} and {args.reviews} are unchanged.")
    return 0


def _assign(args: argparse.Namespace) -> int:
    try:
        refusals, out = assign_adjudicator(load_checked(args.worksheet), args.adjudicator)
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if refusals:
        print("REFUSED: nothing recorded:", file=sys.stderr)
        for r in refusals:
            print(f"  - {r}", file=sys.stderr)
        return 1
    given = int((out["adjudicator_id"] != "").sum())
    print(f"adjudicator_id set on {given} completed decision(s), left blank on {len(out) - given} pending; "
          "nothing else changed, nothing promoted.")
    if not args.write:
        print("DRY RUN: nothing written. Add --write OUTPUT to create the new adjudication record.")
        return 0
    try:
        publish_csv(out, args.write, check=lambda df: [] if list(df.columns) == ADJUDICATION_COLUMNS
                    else ["unexpected adjudication-record columns"])
    except (OSError, ValueError, DatasetReadError) as exc:
        print(f"ERROR: nothing written: {exc}", file=sys.stderr)
        return 1
    print(f"Created {args.write}; {args.worksheet} is unchanged.")
    return 0


@guarded_cli
def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Independent review round for approved_single_review records.")
    parser.add_argument("mode", choices=["create", "record", "assign", "preview", "promote"])
    parser.add_argument("worksheet", type=Path,
                        help="the worksheet (assign/preview/promote: the adjudication record)")
    parser.add_argument("working", type=Path, nargs="?", help="the working file (not used by assign)")
    parser.add_argument("--reviewer", help="record: the independent reviewer's own ID (required)")
    parser.add_argument("--adjudicator", help="assign: the final adjudicator's own ID (required)")
    parser.add_argument("--write", type=Path, metavar="OUTPUT", help="record/assign/promote: create this new file")
    parser.add_argument("--reviews", type=Path, help="preview/promote: the independent review file (required)")
    args = parser.parse_args(argv)
    if args.mode != "record" and args.reviewer is not None:
        parser.error("--reviewer only applies to record")
    if (args.mode == "assign") != (args.adjudicator is not None):
        parser.error("--adjudicator is required for assign and only applies to it")
    if args.mode not in ("record", "assign", "promote") and args.write:
        parser.error("--write only applies to record, assign and promote")
    if (args.mode in ("preview", "promote")) != (args.reviews is not None):
        parser.error("--reviews is required for preview and promote and only applies to them")
    if (args.mode == "assign") != (args.working is None):
        parser.error("assign takes only the adjudication record; the other modes need the working file")
    if args.mode == "preview":
        return _print_preview(args)
    for target in [args.worksheet] if args.mode == "create" else [args.write] if args.write else []:
        if target.exists():
            print(f"ERROR: already exists, nothing written: {target}", file=sys.stderr)
            return 1
        if problem := location_problem(target):
            print(f"ERROR: {problem}", file=sys.stderr)
            return 1
    if args.mode == "assign":
        return _assign(args)
    if args.mode == "promote":
        return _promote(args)
    if args.mode == "record" and not (args.reviewer or "").strip():
        print("ERROR: --reviewer is required (the reviewer's own ID; never guessed)", file=sys.stderr)
        return 1
    try:
        work = _working(load_checked(args.working))
        if args.mode == "create":
            sheet = build_round_sheet(work)
        else:
            refusals, out = record(load_checked(args.worksheet), work, args.reviewer, args.worksheet.name)
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.mode == "create":
        try:
            publish_csv(sheet, args.worksheet, check=lambda df: [] if list(df.columns) == SHEET_COLUMNS
                        else ["unexpected worksheet columns"])
        except (OSError, ValueError, DatasetReadError) as exc:
            print(f"ERROR: worksheet not created: {exc}", file=sys.stderr)
            return 1
        withheld = int(eligible(work).sum()) - len(sheet)
        print(f"Created {args.worksheet}: {len(sheet)} rows (eligible but withheld pending privacy review: {withheld}).")
        return 0
    if refusals:
        print("REFUSED: nothing recorded; fix the worksheet first:", file=sys.stderr)
        for r in refusals:
            print(f"  - {r}", file=sys.stderr)
        return 1
    print(f"Rows that pass every check: {len(out)}; working file untouched, nothing approved.")
    if not args.write:
        print("DRY RUN: nothing written. Add --write OUTPUT to create the separate review file.")
        return 0
    try:
        publish_csv(out, args.write, check=lambda df: [] if list(df.columns) == INDEPENDENT_COLUMNS
                    else ["unexpected review-file columns"])
    except (OSError, ValueError, DatasetReadError) as exc:
        print(f"ERROR: nothing written: {exc}", file=sys.stderr)
        return 1
    print(f"Created {args.write}. Adjudication into the verified pool is a separate, manual step.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
