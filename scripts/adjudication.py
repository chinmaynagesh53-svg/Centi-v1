"""Blind, independent adjudication of double-reviewed records (see docs/twx384_review_procedure.md).

Usage:
    # 1. Create the blind worksheet (refuses until every language confirmation is filled in and matches)
    python scripts/adjudication.py create data/annotations/worksheets/adjudication_TWX384.csv \
        data/annotations/working/twx384_03_second_r01.csv \
        --languages data/annotations/worksheets/language_confirmation_TWX384.csv

    # 2. Copy the adjudicator's decisions into a NEW working file. Dry run unless --write is given.
    python scripts/adjudication.py transfer data/annotations/worksheets/adjudication_TWX384_done.csv \
        data/annotations/working/twx384_03_second_r01.csv \
        --languages data/annotations/worksheets/language_confirmation_TWX384.csv \
        --adjudicator ADJUDICATOR_ID [--write data/annotations/working/twx384_04_adjudicated.csv]

    # 3. Read-only before/after check of a transfer
    python scripts/adjudication.py verify data/annotations/working/twx384_03_second_r01.csv \
        data/annotations/working/twx384_04_adjudicated.csv --adjudicator ADJUDICATOR_ID

    # Owner-selected records only: add the same --ids ID [ID ...] to create, transfer and verify.
    # Agreements only (after the disputed records were adjudicated): add --agreements to all three.

The worksheet holds only comment_id, language and the privacy-reviewed text, in random order,
plus blank adjudicated_label, uncertain and adjudication_reason. No annotator ID or label, no
notes (source labels), no source or status column, and nothing that shows agreement. It covers
exactly the pending, privacy-cleared (anonymized yes/not_needed), double-reviewed records; every
other record is left out and never changed.

With --ids, the worksheet instead covers exactly the listed records, each once, and only unresolved
ones: pending, privacy-cleared, and either a disagreement or a record whose second annotator
reviewed it but was uncertain and gave no label (annotator_2 set, label_2 blank, uncertain yes,
valid label_1). Agreements and unknown, duplicate or blank IDs are refused. label_2 is never filled
in; the adjudicator decides from the text alone. Give the same --ids to transfer and verify.

With --agreements (never together with --ids), the worksheet covers only the default records whose
two annotators gave the same label: disagreements and second-annotator-uncertain records are left
out, so a batch whose disputed records were adjudicated with --ids can have its agreements confirmed.
Any selected agreement that is already adjudicated still refuses the whole run (never overwritten).
Give --agreements to create, transfer and verify alike.

`transfer` refuses everything unless the returned sheet holds exactly those records once each
(same text and language), every row has a label, uncertain yes/no and a reason, and the
adjudicator is independent (not an annotator of the file and not in NOT_INDEPENDENT). It sets
adjudicator and adjudicated_label, appends ' | adjudication: <reason>' to notes, and sets
uncertain to yes if the adjudicator was unsure (never clears it). review_status and every
other column are never touched: nothing is approved.

Schema 3 (independent evaluation): records with an uncertain annotator response count as unresolved. The adjudicator's
uncertainty is stored in uncertain_adj (yes or no) and never changes uncertain_1, uncertain_2 or the original labels,
so it never changes the pre-adjudication kappa. uncertain=yes must leave adjudicated_label empty; such a record must
then be rejected (it is never approved).
Prints counts and IDs only, never text or labels. Exit codes: 0 ok, 1 refused, 2 unreadable input.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.services.annotation import (  # noqa: E402
    ANNOTATION_SCHEMA_3, EXPLANATION_MARKER, PENDING, assess, bad_schema3_notes, has_explanation, schema_of,
)
from scripts.consumed_registry import guarded_cli, load_checked  # noqa: E402
from scripts.export_annotations import location_problem, publish_csv  # noqa: E402
from scripts.second_review import _working, privacy_cleared  # noqa: E402
from scripts.validate_dataset import SENTIMENT_LABELS, SUPPORTED_LANGUAGES, DatasetReadError  # noqa: E402

SHEET_COLUMNS = ["comment_id", "language", "text", "adjudicated_label", "uncertain", "adjudication_reason"]
# The fields a transfer may change. uncertain may only become "yes".
TRANSFER_COLUMNS = {"adjudicator", "adjudicated_label", "notes", "uncertain"}
# Schema 3: the adjudicator's own uncertainty goes to uncertain_adj; original responses are never touched.
TRANSFER_COLUMNS_3 = {"adjudicator", "adjudicated_label", "notes", "uncertain_adj"}


def is_schema3(work: pd.DataFrame) -> bool:
    return schema_of(work.columns) == ANNOTATION_SCHEMA_3
# IDs never accepted as an independent adjudicator, besides every annotator in the file:
# adjudicator_2 belongs to the project owner, who is annotator 1 of TWX384.
NOT_INDEPENDENT = {"adjudicator_2"}


def eligible(work: pd.DataFrame) -> pd.Series:
    """Pending, privacy-cleared, double-reviewed records: the only ones the adjudicator ever sees."""
    state, _ = assess(work)
    return state["double_reviewed"] & privacy_cleared(work) & (state["status"] == PENDING)


def unresolved(work: pd.DataFrame) -> pd.Series:
    """Selectable with --ids: pending, privacy-cleared disagreements and second-annotator-uncertain records."""
    state, _ = assess(work)
    if is_schema3(work):  # disagreement already covers every pair with an uncertain response
        return state["disagreement"] & privacy_cleared(work) & (state["status"] == PENDING)
    v = {c: work[c].str.strip() for c in ("annotator_1", "label_1", "annotator_2", "label_2", "uncertain")}
    second_unsure = (v["label_1"].isin(SENTIMENT_LABELS) & (v["annotator_1"] != "") & (v["annotator_2"] != "")
                     & (v["annotator_1"].str.casefold() != v["annotator_2"].str.casefold())
                     & (v["label_2"] == "") & (v["uncertain"] == "yes"))
    return (state["disagreement"] | second_unsure) & privacy_cleared(work) & (state["status"] == PENDING)


def selection_problems(work: pd.DataFrame, ids: list[str]) -> list[str]:
    """Every selected ID must be non-blank, listed once, found once in the working file and unresolved."""
    sel = pd.Series(list(ids), dtype=str).str.strip()
    if sel.empty:
        return ["no record IDs selected"]
    known = work["comment_id"].str.strip()
    once = sel.map(known.value_counts()).fillna(0) == 1
    out = []
    for problem, mask in (
        ("blank ID in the selection", sel == ""),
        ("appears more than once in the selection", sel.duplicated(keep=False)),
        ("not found exactly once in the working file", (sel != "") & ~once),
        ("not up for selected adjudication (must be pending, privacy-cleared, and a disagreement or a record "
         "whose second annotator was uncertain with a blank label_2)", once & ~sel.isin(known[unresolved(work)])),
    ):
        if mask.any():
            out.append(f"{problem}: {sel[mask].tolist()[:10]}")
    return out


def up_for_adjudication(work: pd.DataFrame, ids: list[str] | None = None, agreements: bool = False) -> pd.Series:
    """The default eligible() records, only their agreements, or exactly the selected unresolved ones."""
    if ids is not None and agreements:
        raise ValueError("--ids and --agreements cannot be combined")
    if agreements:
        return eligible(work) & ~assess(work)[0]["disagreement"]
    if ids is None:
        return eligible(work)
    return work["comment_id"].str.strip().isin({i.strip() for i in ids}) & unresolved(work)


def language_problems(conf: pd.DataFrame, work: pd.DataFrame) -> list[str]:
    """Every row of the owner's confirmation sheet must be filled in and match the working record."""
    if not {"comment_id", "confirmed_language"} <= set(conf.columns):
        return ["language confirmation sheet needs comment_id and confirmed_language columns"]
    if conf.empty:
        return ["language confirmation sheet has no rows"]
    cid, lang = conf["comment_id"].str.strip(), conf["confirmed_language"].str.strip()
    known = work.assign(_id=work["comment_id"].str.strip()).drop_duplicates("_id", keep=False).set_index("_id")
    current = known["language"].str.strip().reindex(cid).fillna("").to_numpy()
    out = []
    for problem, mask in (
        ("language not confirmed yet (confirmed_language blank)", lang == ""),
        (f"confirmed_language must be one of {SUPPORTED_LANGUAGES}", (lang != "") & ~lang.isin(SUPPORTED_LANGUAGES)),
        ("appears more than once in the language confirmation sheet", cid.duplicated(keep=False)),
        ("not found exactly once in the working file", ~cid.isin(known.index)),
        ("confirmed language differs from the working record (record the correction in a new numbered "
         "working copy and build from that)", lang.isin(SUPPORTED_LANGUAGES) & cid.isin(known.index) & (lang != current)),
    ):
        if mask.any():
            out.append(f"{problem}: {cid[mask].tolist()}")
    return out


def build_sheet(work: pd.DataFrame, conf: pd.DataFrame, seed: int | None = None,
                ids: list[str] | None = None, agreements: bool = False) -> tuple[list[str], pd.DataFrame]:
    """(refusals, blind worksheet in random order)."""
    work = _working(work)
    refusals = language_problems(conf, work)
    if ids is not None:
        refusals += selection_problems(work, ids)
    rows = work[up_for_adjudication(work, ids, agreements)]
    if rows.empty:
        refusals.append("no selected records up for adjudication" if ids is not None
                        else "no pending, privacy-cleared agreements" if agreements
                        else "no pending, privacy-cleared, double-reviewed records")
    done = (rows["adjudicator"].str.strip() != "") | (rows["adjudicated_label"].str.strip() != "")
    if done.any():
        refusals.append(f"already adjudicated (never overwritten): {rows['comment_id'][done].tolist()[:10]}")
    if refusals:
        return refusals, pd.DataFrame()
    sheet = pd.DataFrame({"comment_id": rows["comment_id"], "language": rows["language"], "text": rows["text"],
                          "adjudicated_label": "", "uncertain": "", "adjudication_reason": ""})
    return [], sheet.sample(frac=1, random_state=seed)[SHEET_COLUMNS].reset_index(drop=True)


def independence_problem(work: pd.DataFrame, adjudicator: str) -> str | None:
    adj = adjudicator.strip().casefold()
    annotators = set(pd.concat([work["annotator_1"], work["annotator_2"]]).str.strip().str.casefold())
    if not adj:
        return "the adjudicator ID is blank"
    if adj in annotators or adj in NOT_INDEPENDENT:
        return f"adjudicator '{adjudicator.strip()}' is not independent of this batch's annotators"
    return None


def transfer(sheet: pd.DataFrame, work: pd.DataFrame, conf: pd.DataFrame,
             adjudicator: str, ids: list[str] | None = None,
             agreements: bool = False) -> tuple[list[str], pd.DataFrame]:
    """(refusals, new working file). Refuses the whole transfer on any problem."""
    work = _working(work)
    if list(sheet.columns) != SHEET_COLUMNS:
        raise DatasetReadError(f"worksheet columns must be exactly {SHEET_COLUMNS}")
    refusals = language_problems(conf, work)
    if ids is not None:
        refusals += selection_problems(work, ids)
    if problem := independence_problem(work, adjudicator):
        refusals.append(problem)
    todo = work[up_for_adjudication(work, ids, agreements)].assign(_id=lambda d: d["comment_id"].str.strip())
    expected = pd.Index(todo["_id"])
    sid = sheet["comment_id"].str.strip()
    o = todo.reset_index().set_index("_id").reindex(sid)  # NaN rows where not expected
    o.index = sheet.index
    found = sid.isin(expected)
    schema3 = is_schema3(work)
    label, unsure, reason = (sheet[c].str.strip() for c in ("adjudicated_label", "uncertain", "adjudication_reason"))
    missing = expected[~expected.isin(sid)].tolist()
    if missing:
        refusals.append(f"missing from the worksheet: {len(missing)} record(s), e.g. {missing[:10]}")
    for problem, mask in (
        ("appears more than once in the worksheet", sid.duplicated(keep=False)),
        ("not an expected record (only the records up for adjudication)", ~found),
        ("already adjudicated in the working file (never overwritten)",
         found & ((o["adjudicator"].str.strip() != "") | (o["adjudicated_label"].str.strip() != ""))),
        ("language differs from the working record", found & (sheet["language"] != o["language"])),
        ("text differs from the working record (worksheet text must never be edited)", found & (sheet["text"] != o["text"])),
        (f"adjudicated_label must be one of {SENTIMENT_LABELS}",
         ~label.isin(SENTIMENT_LABELS) & ~(schema3 & (unsure == "yes") & (label == ""))),
        ("schema 3: uncertain=yes must leave adjudicated_label empty (the record is then rejected)",
         schema3 & (unsure == "yes") & (label != "")),
        ("uncertain must be exactly 'yes' or 'no'", ~unsure.isin(["yes", "no"])),
        ("adjudication_reason is required on every record", reason == ""),
        ("adjudication_reason must be one line without '|'", reason.str.contains(r"[|\r\n]", regex=True)),
        ("schema 3: adjudication_reason would break the notes rule (no 'source' in the reason)",
         (reason != "") & bad_schema3_notes(EXPLANATION_MARKER + " " + reason)
         if schema3 else pd.Series(False, index=sheet.index)),
    ):
        if mask.any():
            refusals.append(f"{problem}: {int(mask.sum())} row(s), e.g. {sid[mask].tolist()[:10]}")
    if refusals:
        return refusals, pd.DataFrame()

    out = work.copy()
    rows = pd.Index(o["index"].astype(int))
    out.loc[rows, "adjudicator"] = adjudicator.strip()
    out.loc[rows, "adjudicated_label"] = label.to_numpy()
    if schema3:
        out.loc[rows, "uncertain_adj"] = unsure.to_numpy()
    else:
        out.loc[rows, "uncertain"] = [("yes" if u == "yes" else prev) for u, prev in zip(unsure, out.loc[rows, "uncertain"])]
    note = [f"{EXPLANATION_MARKER} {r}" for r in reason]
    out.loc[rows, "notes"] = [f"{prev} | {n}" if prev else n for prev, n in zip(out.loc[rows, "notes"], note)]
    if problems := verify(work, out, adjudicator, ids, agreements):
        raise ValueError(f"internal error: transfer failed its own check: {problems}")
    return [], out


def verify(before: pd.DataFrame, after: pd.DataFrame, adjudicator: str,
           selection: list[str] | None = None, agreements: bool = False) -> list[str]:
    """Read-only before/after check of an adjudication transfer. Returns problems (IDs only)."""
    before, after = _working(before), _working(after)
    if list(before.columns) != list(after.columns):
        return ["the files have different columns or column order"]
    if len(before) != len(after) or not before["comment_id"].equals(after["comment_id"]):
        return ["the files hold different records or a different order"]
    problems = selection_problems(before, selection) if selection is not None else []
    if problem := independence_problem(before, adjudicator):
        problems.append(problem)
    ids = before["comment_id"]
    todo = up_for_adjudication(before, selection, agreements)
    schema3 = is_schema3(before)
    allowed = TRANSFER_COLUMNS_3 if schema3 else TRANSFER_COLUMNS
    for col in before.columns:
        moved = before[col] != after[col]
        if col not in allowed and moved.any():
            problems.append(f"{col} changed (never allowed): {ids[moved].tolist()[:10]}")
        elif (moved & ~todo).any():
            problems.append(f"{col} changed on a record that was not up for adjudication: {ids[moved & ~todo].tolist()[:10]}")
    prefix = before["notes"].where(before["notes"] == "", before["notes"] + " | ")
    added = pd.Series([a[len(p):] if a.startswith(p) else None for a, p in zip(after["notes"], prefix)], index=ids.index)
    for problem, mask in (
        ("was already adjudicated before the transfer",
         todo & ((before["adjudicator"] != "") | (before["adjudicated_label"] != ""))),
        ("adjudicator is not the expected independent ID", todo & (after["adjudicator"] != adjudicator.strip())),
        (f"adjudicated_label not one of {SENTIMENT_LABELS}", todo & ~after["adjudicated_label"].isin(SENTIMENT_LABELS)
         & ~(schema3 & (after.get("uncertain_adj", "") == "yes") & (after["adjudicated_label"] == ""))),
        ("schema 3: uncertain_adj is not exactly yes or no",
         todo & ~after["uncertain_adj"].isin(["yes", "no"]) if schema3 else pd.Series(False, index=ids.index)),
        ("notes were replaced, not appended to", todo & added.isna()),
        (f"appended note is not one '{EXPLANATION_MARKER} <reason>' part",
         todo & ~added.fillna("").str.fullmatch(rf"{EXPLANATION_MARKER} [^|\r\n]*[^|\s][^|\r\n]*")),  # not \S: it matches '|'
        ("no adjudication explanation in notes", todo & ~has_explanation(after["notes"])),
        ("uncertain changed to something other than 'yes'",
         pd.Series(False, index=ids.index) if schema3 else
         (before["uncertain"] != after["uncertain"]) & (after["uncertain"] != "yes")),
        ("became eligible for adjudication (was excluded)", up_for_adjudication(after, selection, agreements) & ~todo),
        ("approved by the transfer", assess(after)[0]["approved"] & ~assess(before)[0]["approved"]),
    ):
        if mask.any():
            problems.append(f"{problem}: {ids[mask].tolist()[:10]}")
    return problems


@guarded_cli
def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Blind independent adjudication (IDs and counts only).")
    parser.add_argument("mode", choices=["create", "transfer", "verify"])
    parser.add_argument("files", type=Path, nargs=2,
                        help="create: WORKSHEET WORKING; transfer: COMPLETED_WORKSHEET WORKING; verify: BEFORE AFTER")
    parser.add_argument("--languages", type=Path, help="create/transfer: the owner's language confirmation sheet")
    parser.add_argument("--adjudicator", help="transfer/verify: the independent adjudicator's ID (never guessed)")
    parser.add_argument("--write", type=Path, metavar="OUTPUT", help="transfer: create this new working file")
    parser.add_argument("--ids", nargs="+", metavar="ID",
                        help="only these unresolved records; give the same list to create, transfer and verify")
    parser.add_argument("--agreements", action="store_true",
                        help="only the records both annotators labelled the same; give it to create, transfer and verify")
    args = parser.parse_args(argv)
    if args.agreements and args.ids is not None:
        parser.error("--agreements and --ids cannot be combined")
    if (args.mode == "verify") != (args.languages is None):
        parser.error("--languages is required for create and transfer, and not used by verify")
    if (args.mode == "create") != (args.adjudicator is None):
        parser.error("--adjudicator is required for transfer and verify, and not used by create")
    if args.write and args.mode != "transfer":
        parser.error("--write only applies to transfer")
    for target in [args.files[0]] if args.mode == "create" else [args.write] if args.write else []:
        if target.exists():
            print(f"ERROR: already exists, nothing written: {target}", file=sys.stderr)
            return 1
        if problem := location_problem(target):
            print(f"ERROR: {problem}", file=sys.stderr)
            return 1
    try:
        first = None if args.mode == "create" else load_checked(args.files[0])
        work = load_checked(args.files[1])
        conf = load_checked(args.languages) if args.languages else None
        if args.mode == "create":
            refusals, out = build_sheet(work, conf, ids=args.ids, agreements=args.agreements)
        elif args.mode == "transfer":
            refusals, out = transfer(first, work, conf, args.adjudicator, args.ids, args.agreements)
        else:
            refusals = verify(first, work, args.adjudicator, args.ids, args.agreements)
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if refusals:
        print("REFUSED: nothing written:" if args.mode != "verify" else "VERIFY FAILED:", file=sys.stderr)
        for r in refusals:
            print(f"  - {r}", file=sys.stderr)
        return 1
    if args.mode == "verify":
        done = up_for_adjudication(first, args.ids, args.agreements)
        schema3 = is_schema3(work)
        unsure = work["uncertain_adj" if schema3 else "uncertain"] == "yes"
        print(f"VERIFIED: {int(done.sum())} record(s) adjudicated by {args.adjudicator.strip()}; "
              f"{int((~done).sum())} other record(s) unchanged; only "
              f"{sorted(TRANSFER_COLUMNS_3 if schema3 else TRANSFER_COLUMNS)} changed; "
              f"approved: {int(assess(work)[0]['approved'].sum())}; "
              f"{'adjudicator uncertain (to reject)' if schema3 else 'still uncertain'}: {int(unsure.sum())}")
        return 0
    if args.mode == "create":
        dest, check = args.files[0], lambda df: [] if list(df.columns) == SHEET_COLUMNS else ["unexpected columns"]
    else:
        print(f"Rows that pass every check: {int(up_for_adjudication(work, args.ids, args.agreements).sum())}; "
              "nothing approved.")
        if not args.write:
            print("DRY RUN: nothing written. Add --write OUTPUT to create the new working file.")
            return 0
        dest, check = args.write, lambda df: [] if list(df.columns) == list(out.columns) else ["unexpected columns"]
    try:
        publish_csv(out, dest, check=check)
    except (OSError, ValueError, DatasetReadError) as exc:
        print(f"ERROR: nothing written: {exc}", file=sys.stderr)
        return 1
    if args.mode == "create":
        print(f"Created {dest}: {len(out)} rows in random order. No annotator, label, note, source or status "
              "column. Do not hand it over until the owner authorizes release.")
    else:
        print(f"Created {dest}. Run `verify` on it next; review_status is unchanged (nothing approved).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
