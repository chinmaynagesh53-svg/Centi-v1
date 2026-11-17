"""Annotation working file: review-state tracking, quality checks, progress counts, export.

The working file holds one row per collected comment. Its `text` column is the original
comment and is never modified; every other column is provenance or review metadata.
Nothing here returns or prints comment text except `export_canonical`, whose output is
the canonical training CSV itself.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from scripts.validate_dataset import (
    REQUIRED_COLUMNS, SENTIMENT_LABELS, SUPPORTED_LANGUAGES, normalise_for_duplicates, validate,
)

PROVENANCE_COLUMNS = ["source_category", "collection_date", "source_reference",
                      "permission_status", "anonymized", "collection_method"]
REVIEW_COLUMNS = ["annotator_1", "label_1", "annotator_2", "label_2", "uncertain",
                  "adjudicator", "adjudicated_label", "review_status", "notes"]
ANNOTATION_COLUMNS = ["comment_id", "text", "language"] + PROVENANCE_COLUMNS + REVIEW_COLUMNS

TARGET_PER_CELL = 60  # initial collection target per language x label; not a guarantee of adequacy

PERMISSION_VALUES = ["granted", "licensed", "pending", "unknown", "denied"]
USABLE_PERMISSIONS = {"granted", "licensed"}
ANONYMIZED_VALUES = ["yes", "not_needed", "no"]
UNCERTAIN_VALUES = ["", "no", "yes"]
PENDING, APPROVED, APPROVED_SINGLE, REJECTED = "pending", "approved", "approved_single_review", "rejected"
STATUS_VALUES = ["", PENDING, APPROVED, APPROVED_SINGLE, REJECTED]  # blank means pending


# An adjudicator's explanation is a notes part (parts are separated by "|") that starts with this
# marker. Anything else in notes (source info, duplicate warnings, reviewer or importer notes) never
# counts as an explanation, so text added automatically cannot unblock an overruled label.
EXPLANATION_MARKER = "adjudication:"


def has_explanation(notes: pd.Series) -> pd.Series:
    """True where notes hold an "adjudication: <reason>" part with a non-blank reason."""
    return notes.str.contains(r"(?:^|\|)\s*adjudication:\s*[^\s|]", case=False, regex=True)


class AnnotationFileError(ValueError):
    """The working file cannot be assessed at all (e.g. missing columns)."""


def assess(df: pd.DataFrame, today: date | None = None) -> tuple[pd.DataFrame, list[dict]]:
    """Derive each record's review state and list every problem found.

    Returns (state, issues). `state` is aligned to df.index with boolean columns
    invalid_status, unsupported_language, has_problem, annotated, double_reviewed,
    disagreement, adjudicated, uncertain, approved, single, approval_blocked and the
    normalised `status`. Review counts skip rows with an invalid status or language. A record is `approved` only if it is
    marked approved AND passes every check, so pending, rejected, uncertain or
    conflicting records are never counted as training examples. Issues identify records
    by comment_id (or CSV line), never by text.
    """
    missing = [c for c in ANNOTATION_COLUMNS if c not in df.columns]
    if missing:
        raise AnnotationFileError(f"Missing annotation column(s): {', '.join(missing)}")
    if not isinstance(df.index, pd.RangeIndex) or df.index.start != 0:
        df = df.reset_index(drop=True)  # issue line numbers assume CSV order
    today = today or date.today()
    v = {c: df[c].str.strip() for c in ANNOTATION_COLUMNS if c != "text"}
    status = v["review_status"].replace("", PENDING)
    active = status != REJECTED
    problems: dict[int, list[str]] = {i: [] for i in df.index}

    def flag(mask: pd.Series, message: str) -> None:
        for i in mask[mask].index:
            problems[i].append(message)

    # Identity and content. IDs are checked on every row: they are permanent, even if rejected.
    flag(v["comment_id"] == "", "missing comment_id")
    flag((v["comment_id"] != "") & v["comment_id"].duplicated(keep=False), "duplicate comment_id")
    flag(active & (df["text"].str.strip() == ""), "empty text")
    flag(active & ~v["language"].isin(SUPPORTED_LANGUAGES), "missing or unsupported language")
    norm = normalise_for_duplicates(df["text"])
    flag(active & (norm != "") & norm[active].duplicated(keep=False).reindex(df.index, fill_value=False),
         "duplicate text (same after case, spacing and Unicode normalisation)")

    # Allowed values. Messages name the accepted values so a reviewer can fix the cell directly.
    one_of = lambda allowed: "use one of: " + ", ".join(a for a in allowed if a)  # noqa: E731
    for col in ("label_1", "label_2", "adjudicated_label"):
        flag(active & (v[col] != "") & ~v[col].isin(SENTIMENT_LABELS), f"invalid {col} ({one_of(SENTIMENT_LABELS)})")
    for col, allowed in (("uncertain", UNCERTAIN_VALUES), ("review_status", STATUS_VALUES),
                         ("permission_status", PERMISSION_VALUES), ("anonymized", ANONYMIZED_VALUES)):
        flag((v[col] == "") & ~v[col].isin(allowed), f"missing {col} ({one_of(allowed)})")
        flag((v[col] != "") & ~v[col].isin(allowed), f"invalid {col} ({one_of(allowed)})")

    # Provenance: required for every record that may be used.
    for col in ("source_category", "collection_method"):
        flag(active & (v[col] == ""), f"missing {col}")
    dates = pd.to_datetime(v["collection_date"], format="%Y-%m-%d", errors="coerce")
    flag(active & dates.isna(), "missing or invalid collection_date (use YYYY-MM-DD)")
    flag(active & (dates > pd.Timestamp(today)), "collection_date is in the future")  # NaT -> False

    # Review state.
    label_ok = {c: v[c].isin(SENTIMENT_LABELS) for c in ("label_1", "label_2", "adjudicated_label")}
    for n in ("1", "2"):
        flag(active & (v[f"label_{n}"] != "") & (v[f"annotator_{n}"] == ""), f"label_{n} has no annotator_{n}")
    same_person = (v["annotator_1"] != "") & (v["annotator_1"].str.casefold() == v["annotator_2"].str.casefold())
    flag(active & (v["label_2"] != "") & same_person, "annotator_2 is the same person as annotator_1 (not independent)")
    double = label_ok["label_1"] & label_ok["label_2"] & (v["annotator_2"] != "") & ~same_person
    disagreement = double & (v["label_1"] != v["label_2"])
    uncertain = v["uncertain"] == "yes"
    flag(active & disagreement & ~label_ok["adjudicated_label"], "annotators disagree; needs adjudication")
    flag(active & uncertain, "flagged uncertain; resolve before approval")

    # Adjudication must be explained whenever the final label is not simply the annotators' label.
    no_note = ~has_explanation(df["notes"])
    final = label_ok["adjudicated_label"]
    flag(active & disagreement & final & no_note,
         f"disagreement resolved without an explanation in notes ('{EXPLANATION_MARKER} <reason>')")
    flag(active & double & ~disagreement & final & (v["adjudicated_label"] != v["label_1"]) & no_note,
         "adjudicated_label overrides both annotators' agreed label; explain why in notes "
         f"('{EXPLANATION_MARKER} <reason>')")
    sole = label_ok["label_1"] & (v["label_2"] == "")
    flag(active & sole & final & (v["adjudicated_label"] != v["label_1"]) & no_note,
         "adjudicated_label differs from the only annotator's label; explain why in notes "
         f"('{EXPLANATION_MARKER} <reason>')")

    # Approval requirements.
    wants = status.isin([APPROVED, APPROVED_SINGLE])
    flag(wants & ~label_ok["adjudicated_label"], "approved without a valid adjudicated_label")
    flag(wants & (v["adjudicator"] == ""), "approved without an adjudicator")
    flag((status == APPROVED) & ~double, f"'{APPROVED}' needs two independent annotator labels "
         f"(use '{APPROVED_SINGLE}' if a second annotator is unavailable)")
    flag((status == APPROVED_SINGLE) & ~label_ok["label_1"], f"'{APPROVED_SINGLE}' needs label_1")
    flag((status == APPROVED_SINGLE) & (v["label_2"] != ""), f"'{APPROVED_SINGLE}' has a label_2; use '{APPROVED}'")
    flag(wants & ~v["permission_status"].isin(USABLE_PERMISSIONS),
         f"approved but permission_status is not one of {sorted(USABLE_PERMISSIONS)}")
    flag(wants & (v["anonymized"] == "no"), "approved but anonymized is 'no'")

    has_problem = pd.Series([bool(problems[i]) for i in df.index], index=df.index, dtype=bool)
    approved = wants & ~has_problem
    # Only rows with a known workflow status and a supported language feed the review counts.
    countable = status.isin([PENDING, APPROVED, APPROVED_SINGLE]) & v["language"].isin(SUPPORTED_LANGUAGES)
    state = pd.DataFrame({
        "status": status,
        "invalid_status": ~status.isin(STATUS_VALUES),
        "unsupported_language": ~v["language"].isin(SUPPORTED_LANGUAGES),
        "has_problem": has_problem,
        "annotated": countable & (label_ok["label_1"] | label_ok["label_2"]),
        "double_reviewed": countable & double,
        "disagreement": countable & disagreement,
        "adjudicated": countable & label_ok["adjudicated_label"],
        "uncertain": countable & uncertain,
        "approved": approved,
        "single": approved & (status == APPROVED_SINGLE),
        "approval_blocked": wants & has_problem,
    })
    issues = [{"record": v["comment_id"][i] or f"line {i + 2}", "problem": p}
              for i in df.index for p in problems[i]]
    return state, issues


def progress(df: pd.DataFrame, target: int = TARGET_PER_CELL, today: date | None = None) -> dict:
    """Counts only (never text): totals, per-language, approved label x language, gaps to target."""
    state, issues = assess(df, today)
    lang = df["language"].str.strip()
    label = df["adjudicated_label"].str.strip()
    count = lambda mask: int(mask.sum())  # noqa: E731
    totals = {
        "collected": len(df),
        "annotated": count(state["annotated"]),
        "independently_reviewed": count(state["double_reviewed"]),
        "agreements": count(state["double_reviewed"] & ~state["disagreement"]),
        "disagreements": count(state["disagreement"]),
        "adjudicated": count(state["adjudicated"]),
        "approved": count(state["approved"]),
        "approved_single_review": count(state["single"]),
        "approval_blocked": count(state["approval_blocked"]),
        "pending_review": count(state["status"] == PENDING),
        "rejected": count(state["status"] == REJECTED),
        "invalid_status": count(state["invalid_status"]),  # with the four above, sums to collected
        "uncertain": count(state["uncertain"]),
        "missing_or_unsupported_language": count(state["unsupported_language"]),
        "records_with_problems": count(state["has_problem"]),
    }
    groups = {lg: lang == lg for lg in SUPPORTED_LANGUAGES}
    groups["missing_or_unsupported"] = state["unsupported_language"]
    by_language = {
        lg: {"collected": count(m), "annotated": count(state["annotated"] & m),
             "approved": count(state["approved"] & m), "approved_single_review": count(state["single"] & m)}
        for lg, m in groups.items()
    }
    matrix = {lg: {lb: count(state["approved"] & (lang == lg) & (label == lb)) for lb in SENTIMENT_LABELS}
              for lg in SUPPORTED_LANGUAGES}
    remaining = {lg: {lb: max(0, target - n) for lb, n in row.items()} for lg, row in matrix.items()}
    gaps = [{"language": lg, "label": lb, "approved": n, "remaining": target - n,
             "status": "empty" if n == 0 else "below target"}
            for lg, row in matrix.items() for lb, n in row.items() if n < target]
    return {"target_per_cell": target, "totals": totals, "by_language": by_language,
            "approved_by_language_and_label": matrix, "remaining_to_target": remaining,
            "gaps": gaps, "issues": issues}


def pipeline_counts(df: pd.DataFrame, today: date | None = None) -> dict[str, int]:
    """How far records have got, from collected to eligible. Each stage is a separate count, never merged.

    Evaluation-eligible and canonical-training-eligible are the same pool (independently verified,
    approved, passing every check); a frozen evaluation set is carved out of it.
    """
    state, _ = assess(df, today)
    active = state["status"] != REJECTED
    labels = {c: df[c].str.strip().isin(SENTIMENT_LABELS) for c in ("label_1", "label_2")}
    labelled = active & (labels["label_1"] | labels["label_2"])
    verified = state["approved"] & ~state["single"]
    return {
        "total_records": len(df),
        "rejected": int((~active).sum()),
        "active": int(active.sum()),
        "labelled": int(labelled.sum()),
        "labelled_by_one_annotator_only": int((labelled & ~state["double_reviewed"]).sum()),
        "labelled_by_two_independent_annotators": int((active & state["double_reviewed"]).sum()),
        "uncertain": int((active & state["uncertain"]).sum()),
        "privacy_cleared": int((active & df["anonymized"].str.strip().isin(["yes", "not_needed"])).sum()),
        "approved_single_review_valid": int(state["single"].sum()),
        "independently_verified": int(verified.sum()),
        "canonical_training_eligible": int(verified.sum()),
        "evaluation_eligible": int(verified.sum()),
    }


def export_canonical(df: pd.DataFrame, include_single_review: bool = False,
                     today: date | None = None) -> pd.DataFrame:
    """Approved records as the canonical comment_id,text,language,sentiment frame.

    Text is copied byte-for-byte. Single-reviewed records are left out unless
    include_single_review is set. Raises ValueError if the result fails validation.
    """
    state, _ = assess(df, today)
    keep = state["approved"] & (include_single_review | ~state["single"])
    out = pd.DataFrame({
        "comment_id": df["comment_id"].str.strip(),
        "text": df["text"],
        "language": df["language"].str.strip(),
        "sentiment": df["adjudicated_label"].str.strip(),
    })[keep.to_numpy()].reset_index(drop=True)[REQUIRED_COLUMNS]
    errors, _ = validate(out) if len(out) else ([], [])  # empty is the caller's decision
    if errors:  # assess() should make this impossible; refuse rather than export bad data
        raise ValueError("Exported dataset failed validation: " + "; ".join(errors))
    return out
