"""Quota selection for a schema 3 evaluation freeze (protocol P6; P5 readiness decisions C1, C2, D1-D3).

Pure functions over frames already read and guarded by scripts/eval_set.py; nothing here reads or writes a file.

Collection order is the staging order key (stage_eval_source.py): (staging-log position, source row number), and
record_id is <batch prefix>-<row, 6 digits>. Working-file, privacy-worksheet and plan() order are never used.
Records are walked in that order and the walk stops at the first record that is not final (C1, D1). A held
near-duplicate or an unscreened record is not final and keeps its position (C2). Quotas are filled only from records
before the stop point. Selection reads release and annotation state only (D3). source_sentiment_label is never read.
"""

from __future__ import annotations

import math
import warnings

import pandas as pd
from sklearn.metrics import cohen_kappa_score

from backend.app.services.annotation import REJECTED, assess, export_canonical
from scripts.convert_master_v3 import MASTER_V3_COLUMNS
from scripts.dataset_manifest import text_sha256
from scripts.validate_dataset import SENTIMENT_LABELS

CUTOFF = "2019-01-01"  # operational XLM-R cutoff (protocol section 2): collection_date must be this or later
DEFAULT_QUOTA, MIN_QUOTA = 100, 60  # per label; below 100 only with a recorded owner decision (P-f)
MIN_KAPPA = 0.70  # P-c: pre-adjudication Cohen's kappa
DUPLICATE_STATUSES = {"exact_duplicate": "final", "near_duplicate_held": "wait", "pending": "wait",
                      "clear": "go", "near_duplicate_cleared": "go"}
PRIVACY_STATUSES = {"pending", "cleared", "anonymized", "excluded"}
RULE = ("C1/C2/D1 over the staging order key (staging-log position, source row number): walk every staged record "
        "in that order and stop at the first record that is not final; final = master exact_duplicate, a staged post "
        f"date that is unknown (unknown_post_date) or not a full date on or after {CUTOFF} (before_cutoff), privacy "
        "excluded (absent from the working file), rejected, or approved by two independent annotators passing every "
        "check (export_canonical); a held near-duplicate or pending duplicate screen is not final and keeps its "
        "position. Date exclusions are decided from the staged master before any release or annotation state. Only "
        "records before the stop point count; each label's quota is filled in order, later candidates are "
        "over_quota. Source-supplied labels are never read.")


def universe(log_rows: list[list[str]]) -> list[tuple[str, tuple[int, int], int]]:
    """(record_id, (position, row), log index) for every staged record, in collection order."""
    return [(f"{e[1]}-{row:06d}", (int(e[0]), row), i)
            for i, e in enumerate(log_rows) for row in range(1, int(e[4]) + 1)]


def match_masters(log_rows: list[list[str]], masters: list[pd.DataFrame]) -> dict[str, pd.Series]:
    """record_id -> master row. Each master must hold exactly one log entry's staged records. ValueError otherwise."""
    if len(masters) != len(log_rows):
        raise ValueError(f"give one --master per staging-log entry ({len(log_rows)}), not {len(masters)}")
    expected = [{f"{e[1]}-{r:06d}" for r in range(1, int(e[4]) + 1)} for e in log_rows]
    rows, used = {}, set()
    for m in masters:
        if list(m.columns) != MASTER_V3_COLUMNS:
            raise ValueError("a --master file is not a master record file v3")
        ids = list(m["record_id"])
        hit = [i for i, s in enumerate(expected) if s == set(ids) and len(ids) == len(s)]
        if len(hit) != 1 or hit[0] in used:
            raise ValueError("each --master must hold exactly the staged records of one staging-log entry")
        used.add(hit[0])
        if (m["source_decision_record_id"] != log_rows[hit[0]][2]).any():
            raise ValueError("a master's source_decision_record_id differs from its staging-log entry")
        if any(text_sha256(t) != h for t, h in zip(m["comment_text"], m["text_sha256"])):
            raise ValueError("text_sha256 does not match comment_text in a master file")
        if not m["duplicate_screen_status"].isin(list(DUPLICATE_STATUSES)).all() \
                or not m["privacy_review_status"].isin(list(PRIVACY_STATUSES)).all():
            raise ValueError("a master has an unknown duplicate_screen_status or privacy_review_status value")
        rows.update({r.record_id: r for _, r in m.iterrows()})
    return rows


def kappa(work: pd.DataFrame) -> tuple[float | None, int]:
    """(pre-adjudication Cohen's kappa between label_1 and label_2, records) over every record with both set."""
    l1, l2 = work["label_1"].str.strip(), work["label_2"].str.strip()
    both = (l1 != "") & (l2 != "")
    if not both.any():
        return None, 0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # undefined kappa (one class only) is nan, refused by the caller
        value = float(cohen_kappa_score(l1[both], l2[both]))
    return (None if math.isnan(value) else value), int(both.sum())


def select(work: pd.DataFrame, log_rows: list[list[str]], masters: list[pd.DataFrame], quota: int) -> dict:
    """The selection over the resolved prefix. Raises ValueError if the inputs do not describe one staged batch."""
    staged = universe(log_rows)
    master = match_masters(log_rows, masters)
    ids = work["comment_id"].str.strip()
    if ids.duplicated().any():
        raise ValueError("the working file holds a comment_id more than once")
    if outside := set(ids) - set(master):
        raise ValueError(f"the working file holds {len(outside)} record(s) that are not staged")
    status = dict(zip(ids, assess(work)[0]["status"]))
    dates = dict(zip(ids, work["collection_date"].str.strip()))
    canon = export_canonical(work, include_single_review=False).set_index("comment_id", drop=False)

    excluded, over, chosen, stop = [], [], [], None
    filled = dict.fromkeys(SENTIMENT_LABELS, 0)
    for rid, key, entry in staged:
        dup = DUPLICATE_STATUSES[master[rid]["duplicate_screen_status"]]
        posted = master[rid]["collection_date"]  # the staged post date (stage_eval_source.py), not working-file state
        if rid in dates and dates[rid] != posted:
            raise ValueError("a working-file collection_date differs from its staged master")
        if dup == "final":
            excluded.append({"comment_id": rid, "reason": "exact_duplicate"})
        elif posted == "unknown":  # checklist item 15: unknown post dates are not used in this cycle, so final
            excluded.append({"comment_id": rid, "reason": "unknown_post_date"})
        elif not (len(posted) == 10 and pd.to_datetime(posted, format="%Y-%m-%d", errors="coerce")
                  >= pd.Timestamp(CUTOFF)):  # NaT compares False: partial or invalid dates are excluded too
            excluded.append({"comment_id": rid, "reason": "before_cutoff"})
        elif dup == "wait":
            stop = key
        elif rid not in status:
            if master[rid]["privacy_review_status"] != "excluded":
                stop = key
            else:
                excluded.append({"comment_id": rid, "reason": "privacy_excluded"})
        elif status[rid] == REJECTED:
            excluded.append({"comment_id": rid, "reason": "rejected"})
        elif rid not in canon.index:
            stop = key
        elif canon.at[rid, "language"] != "en":
            raise ValueError("a staged record is not English")
        elif filled[label := canon.at[rid, "sentiment"]] >= quota:
            over.append(rid)
        else:
            filled[label] += 1
            chosen.append((rid, entry))
        if stop:
            break
    members = canon.loc[[rid for rid, _ in chosen]].reset_index(drop=True)
    return {"members": members, "member_entries": sorted({e for _, e in chosen}), "filled": filled,
            "excluded": excluded, "over_quota": over, "stop_position": list(stop) if stop else None,
            "ready": all(n == quota for n in filled.values())}
