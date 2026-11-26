# Fresh V1 English batch: privacy-safe copy plan

**Status: PLAN ONLY. Not executed.** No privacy-safe or annotation-facing copy exists yet.

| | |
|---|---|
| Batch | `data/imports/fresh_v1_en_400/new_comments_round3.csv` (403 records) |
| Input SHA-256 | `49cebe178fb951ba28f274de6e8514efa26555fc61e539fa1b8d90e8dda973a2` |
| Written | 2026-11-22 |
| Depends on | `data/imports/fresh_v1_en_400_audit/owner_privacy_review_worksheet.csv` (restricted), filled in by the owner |

The plan reuses the project's existing tools and adds no new code:
- **`scripts/prepare_x_fresh_batch.py`** handles staging, stable IDs, dropping metadata and duplicate holds.
- **`scripts/privacy_review.py`** applies the privacy decisions and writes the redaction log.

## 1. Preconditions

None of the steps below run until all of these are true:

1. Collection method (A) is recorded in `owner_decisions_required.md`.
2. Every record in the owner privacy worksheet has a decision other than `PENDING_REVIEW`, or the owner explicitly
   accepts that pending records stay blocked. Each decided record also has a reviewer identity and a review date.
3. Every duplicate pair in `owner_duplicate_decision_worksheet.csv` has an owner decision.
4. The ID prefix (G5) is chosen.
5. The input SHA-256 still equals the value above. If it does not, stop.

## 2. Stable IDs and traceability

- **Record IDs:** each record gets `comment_id = <PREFIX>-<source #>`. That is the same rule as earlier batches,
  so it is stable and can be traced back to the source.
- **Review-stage IDs:** `row-NNN` in the review worksheets is a temporary key for the review stage only. It maps
  one-to-one to `<PREFIX>-NNN` and to source row `NNN`.
- **What carries over:** a restricted source-metadata file links each ID to its source row, the input file hash,
  the original collection label (marked unverified) and the post date.
- **What does not:** handles and post links are not copied into that file, or into any other new file.

## 3. Protecting the original

- The original CSV is never edited, renamed or moved. It is the only place the handles and post links are kept.
- It stays outside any annotation folder and is never shared with annotators.
- **Audit check:** before and after every step, the SHA-256 of the input file is checked against the value
  recorded above.

## 4. Applying owner-approved redactions

The owner's worksheet decisions are copied into the existing `privacy_review.py` worksheet (one row per
`comment_id`) as follows:

| Owner decision | `privacy_review.py` decision | Effect |
|---|---|---|
| APPROVE_AS_IS | `not_needed` | text unchanged, `anonymized = not_needed` |
| APPROVE_AFTER_REDACTION | `redact` | text replaced by `owner_approved_replacement_text`, exactly as written by the owner; `anonymized = yes` |
| EXCLUDE | `exclude` | record stays blocked; never enters annotation |
| PENDING_REVIEW | blank or `pending` | record stays blocked |

**Rules:**
- Only text the owner wrote is used. The suggested redaction actions in the worksheet are hints, never applied
  directly.
- **The tool already refuses these inputs:**
  - a `redact` decision without replacement text;
  - replacement text identical to the original;
  - replacement text with any decision other than `redact`;
  - an unknown decision.
- **Language:** the owner's language confirmations (`owner_language_confirmation`) go to the language-confirmation
  file used in earlier batches. Until confirmed, the 5 flagged rows keep `language_confirmed = no`.

## 5. Redaction audit trail

`privacy_review.py` writes a redaction log with one row per applied decision. Each row records:
- the decision;
- the worksheet file and its SHA-256;
- the SHA-256 of the original text and of the new text (never the text itself);
- the date the decision was applied.

**The owner's worksheet is kept unchanged** after it is applied, with its SHA-256 recorded in the log, so every
change can be traced to a named reviewer and date.

## 6. Keeping excluded and pending records out

- Only `not_needed` and `redact` records get an `anonymized` value. The existing annotation tools
  (`second_review.py`, `adjudication.py`) only select records where `privacy_cleared` is true, so records marked
  `exclude` or pending are never offered to annotators.
- Records in a duplicate pair go to the held or near-duplicate file (`prepare_x_fresh_batch.py` behaviour) until
  the owner's duplicate decision is applied by hand.
- **Annotator files:** blind worksheets carry only `comment_id` and `text`. Collection labels, dates, handles,
  links and statuses are left out.

## 7. Validation of the copy (when it is made)

1. Run `scripts/validate_dataset.py` on the working copy (schema, IDs, empty text, duplicates).
2. Confirm the row count equals 403 minus the records the owner excluded, with every ID traceable to one source row.
3. Confirm no `Posted by` or `Link` value, and no `x.com` or `twitter.com` string, appears in any annotation-facing
   file.
4. Confirm each `redact` row's text SHA-256 matches the redaction log's new-text SHA-256.
5. Confirm each `not_needed` row is byte-identical to the original text.
6. Confirm the input file's SHA-256 is unchanged.

## 8. Not covered

- Data use: this plan grants no rights to any record (`docs/decisions/permission_workflow_removal.md`).
- Gold labels and annotation: not part of this plan.
- Exclusions: none are decided here.
- The 3 extra Neutral records: nothing about their handling is decided here.
- Evaluation use: needs the separate fresh-evaluation protocol.
