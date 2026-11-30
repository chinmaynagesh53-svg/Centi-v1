# Proposed procedure: human privacy review of the Apple App Store candidate pool (`centi_v1_en_independent_01`)

**Status:** **OWNER-APPROVED 2026-11-28** (A1–A4, §12). It authorises only what §12 records and changes no earlier
record. The `_DRAFT` filename suffix is historical and kept unchanged.
- The owner's decisions Q1–Q10 of 2026-11-28 are applied (§9).
- Q10: the procedure needs final owner approval (§12).

**Record ID:** `centi_v1_en_independent_01_p5_apple_privacy_review_procedure`. It is fixed: it does not change if this
file is renamed or moved (for example when the `_DRAFT` suffix is dropped on approval). Other records cite this ID.
**Date:** 2026-11-28. All revisions through §12 and Appendix A were written on that date; §13 and the notes pointing
to it were added on 2026-11-29. None backdates anything.
**Prepared by:** an AI coding assistant, on the owner's instructions of 2026-11-28. It is not a signature.
- **How the evidence was gathered:** documents, code, worksheet headers, and the counts-only outputs of the tool in
  §5.
- **Not read:** no review text, redacted text, reviewer note or decision value was read into the AI session.

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."
> Usage terms recorded in `centi_v1_en_independent_01_p5_apple_app_store_source_decision`; this is not a claim of permission.

## 0. Sources

| Ref | Document or file |
|---|---|
| SD | [Apple source decision](centi_v1_en_independent_01_p5_apple_app_store_source_decision.md): D1, D6, §5, §7, §9, §11 |
| SC | [Apple screening record](centi_v1_en_independent_01_p5_apple_app_store_screening.md): §3, §4 |
| PR | [Pause release, 2026-11-28](centi_v1_en_independent_01_p5_privacy_review_pause_release_20261128.md) |
| PT | `docs/evaluation/v1_en_fresh_independent_evaluation_protocol.md`: §2, §4 |
| AW | `docs/annotation_workflow.md`: §4, §15, §20, §21 |
| RD | `docs/decisions/v1_en_p5_readiness_decisions.md`: §3 (D1, D2) |
| R1 | P5 r1 pre-registration. `scripts/privacy_review.py` is one of its 56 pinned files |
| T1 | `scripts/privacy_review.py`: pinned, unchanged, not run |
| T2 | `tools_oneoff/p5_apple_app_store/post_screen.py`: built both worksheets. Unchanged |
| T3 | `tools_oneoff/p5_apple_app_store/privacy_record.py`: this procedure's tool (§5) |
| T4 | `tools_oneoff/p5_apple_app_store/check_completed_flagged.py`: the one-off check of the five-record file |

`derived/` means `data/sources/apple_app_store_feed_2026_11_27/derived/`. All worksheet files are under
`derived/privacy_v1/`, which Git ignores (`.gitignore`: `data/*`).

## 1. Population (verified by T3 `mapping`, 2026-11-28)

| Group | Count | Treatment |
|---|---|---|
| Source records | 526 | source SHA-256 matches SD §1 |
| Excluded under D6 | 2 | not in the worksheet, and no review needed (SD §7). The worksheet contains 0 rows with excluded status |
| **Full worksheet** | **524** | 524 unique IDs, equal to the screening audit's non-excluded IDs, in the same order |
| of which `eligible_pending_privacy_review` | 517 | reviewed now, except any Group C record |
| of which held (2 near-duplicate, 5 language) | 7 | **deferred** until their holds are resolved. Privacy review does not resolve the holds (owner Q1) |
| Group C | 2 | **excluded, not reviewed** (owner Q2; PR §3, §4.1) |

- **Group C overlap with the 524 cannot be determined from repository evidence.** Their IDs are held by the owner
  only and are deliberately absent from every document.
- The overlap becomes known when the owner marks them locally: the `group_c_excluded` count reported by T3 `check`
  is the number of Group C records among the 524 (0, 1 or 2).
- No ID is written into any document.
- **Decisions in the full worksheet:** none (0 rows hold a decision or redaction). No record has been reviewed.
- **The pinned flag and the full review are separate requirements:**
  - One record has the pinned `mention` flag (SD §7).
  - Every record needs a full privacy review (SD §7; PT §4).
  - The five-record file is a third set: the records flagged by 15 local patterns (§7). A flag is a hint, not a
    finding, and no flag is not a clearance.
- **Wider incident population:** unresolved (PR §4.2). Review does not settle incident status or eligibility.
- **Identifiers:** only `comment_id`, which is the Apple `review_id` (§3.2). Never physical CSV line numbers (51
  fields contain line breaks), and never worksheet order (RD D2).

## 2. Authoritative review record

The record is **two local-only files, joined by `comment_id`**. Neither file exists yet; T3 `init` creates both (§4).

> **Current authoritative pair (2026-11-29, §13):** `privacy_review_worksheet_LOCAL_ONLY_decisions_524_reviewfix_v2.csv`
> and `privacy_review_sidecar_LOCAL_ONLY_524_reviewfix_v2.csv`. The file names in the table below are those of the pair
> `init` created, which is now historical. Columns and rules (§2.1–§2.3) are unchanged.

| File | Role |
|---|---|
| `privacy_review_worksheet_LOCAL_ONLY_decisions.csv` (owner Q3) | the decisions. A byte-identical copy of the full worksheet, with exactly the 6 columns T1 requires, so the pinned tool can later apply it unchanged |
| `privacy_review_sidecar_LOCAL_ONLY.csv` | the fields T1 cannot hold: reviewer, dates, skip status, prior record. It holds no text |

**Why two files.**
- T1 refuses any worksheet whose columns are not exactly its 6.
- T1 is pinned by P5 r1, so changing it would need a new pre-registration. The fields Q9 requires therefore cannot
  go into the decisions copy.
- The original worksheet (SHA-256 `6683ca9b…c5ca`) stays unchanged.
- The five-record files stay unchanged and are not authoritative.

### 2.1 Decisions copy: 6 columns (the T1 schema; parity checked by T3 `selftest`)

| Column | Allowed values | May the reviewer edit it? |
|---|---|---|
| `comment_id` | as written | **no** |
| `language` | as written (`en`) | **no** |
| `original_text` | as written | **no** |
| `privacy_review_decision` | blank = not yet reviewed; `pending` = escalated; `not_needed`; `redact`; `exclude`. Exact lowercase, with no surrounding spaces | yes |
| `redacted_text` | only with `redact`, and different from `original_text`. Otherwise empty: not even a space | yes |
| `review_notes` | the pre-filled flag codes must stay at the start. Append after `; `. No personal details | append only |

### 2.2 Sidecar: 6 columns

| Column | Allowed values | Required |
|---|---|---|
| `comment_id` | each worksheet ID exactly once (created by `init`) | yes |
| `reviewer_ref` | `OWNER-01` (owner Q9) | for every row with a decision or `pending` |
| `review_date` | `YYYY-MM-DD`, not in the future: the date the person made or last re-confirmed the decision in the decisions copy | as `reviewer_ref` |
| `skip_status` | blank; `held_deferred` (pre-marked by `init` for the 7 held rows, owner Q1); `group_c_excluded` (entered by the owner, owner Q2). A held row may instead be marked `group_c_excluded` | for skipped rows |
| `prior_record` | blank, or `privacy_human_review_flagged_LOCAL_ONLY_completed_privacy_review.csv` (pre-marked by `init` for its 5 rows) | no |
| `prior_decision_date` | blank; `unknown`; or `YYYY-MM-DD` | only with `prior_record` |

**Date convention.**
- `review_date` is always the date of the decision that now stands in the decisions copy.
- `prior_decision_date` is the date of an earlier decision in another record. It is kept separate so that a
  re-confirmation never overwrites or invents an original date.
- For the five-record file no decision date is recorded: the file has no date column, and a file's modification time
  is not a decision date. `init` therefore pre-marks `unknown`.
- The owner may replace `unknown` with the actual date if the owner knows it.

### 2.3 Record states (T3 `check`)

| State | Condition |
|---|---|
| completed | `not_needed`, `redact` or `exclude`, valid, with `OWNER-01` and a date |
| unresolved | `pending`, with an `escalate:` note, `OWNER-01` and a date. Ineligible for evaluation (owner Q7) |
| not yet reviewed | blank decision, no skip status, no reviewer or date |
| held_deferred / group_c_excluded | skipped: blank decision and blank `redacted_text` |

- **complete:** there are no errors, and no row is unresolved or not yet reviewed.
- **incomplete:** there are no errors, but at least one row is unresolved or not yet reviewed.
- **invalid:** at least one error.

A complete record changes no eligibility. A recorded `exclude` becomes final only once it is applied (RD D1). Applying
needs its own authorisation.

## 3. Column mapping (verified)

### 3.1 Results

| Full worksheet (built by T2 `privacy-sheet`) | Five-record file (built by T2 `privacy`) | Source CSV | Verified |
|---|---|---|---|
| `comment_id` | `review_id` | `review_id` | all 524 worksheet IDs are source IDs; all 5 file IDs are worksheet IDs |
| `original_text` | `review_text` | `review_text` | 524 of 524 equal the source; 5 of 5 equal the worksheet |
| `language` | — | `language` | 524 of 524 equal the source |
| `review_notes` (pre-filled flag codes, 5 rows) | `flags` | — | same patterns (T2) |
| — | `screening_status` | (screening `audit_v1.csv`) | 0 of the 5 are held rows |
| (sidecar `reviewer_ref`) | `reviewer_ref` | — | blank in all 5 |
| (sidecar `review_date`) | — | — | no date in either |
| `privacy_review_decision`, `redacted_text` | same names | — | — |

### 3.2 The five-record file (T4 and T3 `diagnose`; counts only)

- **Structure:** the header is correct; 5 rows; IDs exactly the five flagged IDs; text unchanged.
- **Decisions:** all 5 decision values are **the same single value**, which is not an allowed value. It is not a
  case, space or hyphen variant of one.
- **Redactions and reviewer:** `redacted_text` and `reviewer_ref` are blank in all 5.
- **Not valid as decisions.** Nothing was converted or interpreted. The owner reads the value locally and makes the
  actual decisions (§4 step 4).

### 3.3 The `pending` inconsistency (resolved without changing pinned code)

- T1 (pinned) and AW §21 accept `pending` as undecided.
- T2 `privacy-check` rejects it, and also prints and saves IDs and hashes.
- **T3 `check` replaces T2 `privacy-check` for this record.** T3 accepts `pending` only together with an `escalate:`
  note, and prints counts only.
- T2 is unchanged and kept as history. **Do not run T2 `privacy-check` on this record.**

## 4. Procedure (only after the approvals in §11)

1. **Create the files.** Run `.venv\Scripts\python.exe -I tools_oneoff\p5_apple_app_store\privacy_record.py init`.
   - It refuses to run if either file already exists, or if the original worksheet's hash differs.
   - It creates both files or neither: if either cannot be created or written, it removes any file it created in that
     run, never a file that existed before, and reports the error. A clean re-run is then possible.
   - Limit: that cleanup needs the process to keep running. After a hard kill or power loss during `init`, check by
     hand whether either file exists before re-running.
   - It copies the worksheet byte for byte.
   - It writes the sidecar with the 7 held rows marked `held_deferred` and the 5 prior rows marked as such.
   - It prints counts only.
   - *2026-11-29:* done under A3; never re-run (§13).
2. **Work locally, outside any AI session.** Use an editor that does not change untouched cells, with AI features
   off.
   - No review text goes to any AI model, AI feature, translation tool or external service (SD D1; PR §3; AW §15).
   - Text exposed this way becomes ineligible (PT §2; SD §5).
   - `app_reviews_raw_extraction_2026_11_27_formatted_v1_LOCAL_ONLY.csv` is a copy of the raw source, not a worksheet.
     Never record decisions in it.
3. **Mark the Group C rows.** The owner marks each Group C row that is present with `skip_status` =
   `group_c_excluded` in the sidecar. Do not review them.
4. **Re-decide the five prior records.** Open the completed five-record file locally, read only to see the earlier
   work.
   - For each of its records, make the actual decision in the decisions copy and record `OWNER-01` with today's
     `review_date`.
   - Keep `prior_decision_date` as `unknown`, or enter the known date.
   - The completed file is not edited.
5. **Review every other row that is not skipped.** Read `original_text` in full and look for personal information.
   Enter exactly one decision, and record `OWNER-01` and the date in the sidecar.
   - **Placeholders (owner Q4):** `[NAME]`, `[EMAIL]`, `[PHONE]`, `[ADDRESS]`, `[ORDER_NUMBER]`, `[USERNAME]`,
     `[HANDLE]`, `[URL]`. Use them only where the actual content exposes personal information. Replacing personal
     details is the only change ever made to a comment (AW §4).
   - **Domains and public names (owner Q5):** app or company domains, brands and public-figure names are not
     automatically personal details. Assess the context.
   - **`exclude`:** use it only if the record cannot be understood without its personal details (PT §4).
   - **Uncertain (owner Q7):** set `pending` and append `escalate: <category of doubt>` to `review_notes`, without
     copying any personal detail. The owner resolves the case and replaces `pending` with a decision, updating
     `review_date`.
6. **Check:** run `.venv\Scripts\python.exe -I tools_oneoff\p5_apple_app_store\privacy_record.py check`.
   - It prints the status, state counts and error categories. It prints no IDs or content.
   - Fix any reported category locally and re-run.
   - *2026-11-29:* without paths, `check` reads the historical `init` pair. Always name the current pair (§13):
     `check --decisions-file data\sources\apple_app_store_feed_2026_11_27\derived\privacy_v1\privacy_review_worksheet_LOCAL_ONLY_decisions_524_reviewfix_v2.csv --sidecar-file data\sources\apple_app_store_feed_2026_11_27\derived\privacy_v1\privacy_review_sidecar_LOCAL_ONLY_524_reviewfix_v2.csv`
7. **Stop at `complete`.** Applying decisions and every later step need their own authorisation (§10).

## 5. Tool T3: `privacy_record.py`

| Command | What it does | Output |
|---|---|---|
| `selftest` | synthetic tests: `init` (copy, pre-marking, refusal to overwrite; partial creation: sidecar cannot be created, sidecar write fails, interruption, sidecar appearing after the existence check, failed write after file creation, clean retry); every validity rule; embedded line breaks; quoted fields; unclosed quotes; short rows; duplicate and unexpected IDs; dates; skips; parity of columns and decision values with pinned T1, read with `ast`, without running T1 | `ok` |
| `mapping` | population and column mapping (§1, §3) | counts, booleans |
| `diagnose` | the shape of the five-record file's decision values | counts |
| `init` | creates the two files as one operation, both or neither (§4 step 1) | counts |
| `check` | validates the record (§2.3) | status, counts, error categories |

- The tool prints no IDs, hashes, text, redacted text, reviewer references or notes (owner Q6).
- It writes no results file.
- It fingerprints its inputs before and after each run and reports whether they are unchanged.

**Run on 2026-11-28:** `selftest`: ok. `mapping`: verified, inputs unchanged. `diagnose`: §3.2. `check`:
`not_started` (the files do not exist). `init` was **not** run. After the both-or-neither change to `init`, `selftest`
(ok; a check with cleanup disabled made it fail, as it should), `mapping` (verified) and `diagnose` (unchanged) were
re-run on 2026-11-28; `init` and `check` were not run.

## 6. Superseded and obsolete instructions

The following earlier draft instructions are withdrawn:
- "use blank, not `pending`" (replaced by §3.3);
- "run T2 `privacy-check`" (replaced by T3 `check`);
- "add `reviewer_ref` to the worksheet" (replaced by the sidecar);
- the open schema questions S-a, S-b and S-c (resolved in §2 and §3);
- the open `[USERNAME]`/`[HANDLE]` question (both are allowed, as listed in owner Q4).

## 7. Earlier work

- **`privacy_human_review_flagged_LOCAL_ONLY.csv`** (T2 `privacy`, 5 rows, the 15-pattern flags): unchanged. It is a
  focused aid, not the record.
- **`privacy_human_review_flagged_LOCAL_ONLY_completed_privacy_review.csv`** (the owner's file): unchanged and kept.
  Its decision values are not valid (§3.2). It is linked from the sidecar as `prior_record`.

## 8. Pause-release reconciliation (owner Q8)

### 8.1 What the record currently says

- **Authority:** "the project owner's two decisions of 2026-11-28, given in the Claude Code session".
- **Status:** "DRAFT FOR OWNER REVIEW. It records the owner's decisions of 2026-11-28 once the owner approves this
  wording."
- **§7 sign-off:** `____`.

### 8.2 The contradiction

- The decisions were given, and the owner's write instruction of 2026-11-28 described the record as approved.
- The record's own text makes it effective only on approval, and §7 is unsigned.
- **Until §7 is signed, the release is not recorded as in force, and no review may start.**

### 8.3 Q1–Q9 compared with PR §3

None of them widens PR §3:
- Q1 narrows it.
- Q2–Q5, Q7 and Q9 govern how the person records decisions.
- Q6 and the T3 runs are script runs, which PR §3 leaves to separate authorisation. They are authorised separately
  (§11, A3 and A4), not through PR.

Appendix A gives the consistent approval wording for PR.

## 9. Owner decisions of 2026-11-28 (as given)

| # | Owner decision |
|---|---|
| Q1 | Defer privacy review of the seven held records until their existing holds are resolved. Privacy review does not resolve those holds. |
| Q2 | Keep the two Group C records excluded under the existing owner decision. Record their skipped status using a local-only mechanism, without putting their IDs or review text into project documentation. |
| Q3 | Approve the full 524-record worksheet as the basis for the authoritative privacy-review record, subject to schema reconciliation. Proposed decisions-copy filename: `privacy_review_worksheet_LOCAL_ONLY_decisions.csv`. The original worksheet must remain unchanged. |
| Q4 | Approve contextual placeholders beyond `[NAME]`, `[EMAIL]` and `[PHONE]`, including `[ADDRESS]`, `[ORDER_NUMBER]`, `[USERNAME]` or `[HANDLE]`, and `[URL]`. Apply only where the actual content exposes personal information. |
| Q5 | App/company domains and public-figure or brand names are not automatically personal details. Assess context. |
| Q6 | Authorize a read-only checker only after output is restricted to counts and structural validation. It must not print IDs, hashes, review text, redacted text, reviewer references or review notes. Checker execution is not authorized in this task. |
| Q7 | Approve the `escalate:` convention for uncertain cases. The project owner resolves escalations. Unresolved records remain pending and ineligible for evaluation. |
| Q8 | Reconcile the existing November 28 pause-release authorization and its draft/sign-off status. Complete its approval record only after reconciliation. Do not create contradictory or expanded authorization. |
| Q9 | Adopt `OWNER-01` as the non-personal reviewer reference and record the review date alongside it. The final worksheet schema must support both fields. |
| Q10 | The privacy-review procedure is NOT approved yet. It must be corrected before final owner approval. |

## 10. Prohibited until final approval, and still prohibited afterwards unless separately authorised

- **Before §11 A1–A4:**
  - running `init`;
  - creating or editing the decisions copy or the sidecar;
  - recording any decision.
- **At any time:**
  - AI-assisted review of review text of any kind (SD D1);
  - review of Group C;
  - the hold decisions for the 7 held records;
  - running T2 `privacy-check` on this record;
  - editing the original worksheet, the source or the five-record files.
- **Needs its own authorisation even after approval:**
  - applying decisions with T1;
  - staging, annotation, adjudication, quota selection, freeze, scoring, evaluation, training and registry operations;
  - access to held incident evidence or transcripts;
  - any change to eligibility, P5 r1 (`805f4f3a…5cdb`), the evidence hold or earlier records.

## 11. Owner approvals required (all of them; none is assumed)

| # | Approval |
|---|---|
| A1 | Approve this procedure (Q10), §12 |
| A2 | After A1: approve Appendix A, append it unchanged to PR after its §7, enter its effective date, then sign PR §7 once. That single §7 signature approves PR as written, including the appended §8; Appendix A has no signature field of its own |
| A3 | Authorise one run of T3 `init` to create the two files |
| A4 | Confirm that T3 `check` meets the Q6 conditions, and authorise its runs during the review |

**Owner's own work (not an approval):** read the five invalid decision values locally and make the actual decisions
(§4 step 4).

## 12. Owner approval of this procedure

| Field | Value |
|---|---|
| Approved | The complete procedure as written, including its latest corrections and Record ID (A1) |
| Owner sign-off and date | Chinmay — 2026-11-28 |

**Approval ledger** (all given by the owner on 2026-11-28; §11 sets out each approval):

| # | Date | Recorded |
|---|---|---|
| A1 | 2026-11-28 | Approved: this procedure as written (above). |
| A2 | 2026-11-28 | Completed: Appendix A appended to PR as its §8, effective date 2026-11-28, PR §7 signed once (`Chinmay — 2026-11-28`). PR §8 has no signature field. Recorded in PR itself, not here. |
| A3 | 2026-11-28 | Approved: exactly one real run of T3 `init` to create the two local-only files. Not yet executed. |
| A4 | 2026-11-28 | Approved: T3 `check` meets the Q6 counts-only conditions; its runs are authorised during the human privacy review. Not yet executed. |

The ledger above is kept as written on 2026-11-28. The runs made since then are recorded in §13.

## 13. Current authoritative record and its validation (added 2026-11-29)

Recorded on the owner's instruction of 2026-11-29. It identifies files and records a result. It changes no owner
decision (Q1–Q10), approval (A1–A4), review date or signature above, does not change this procedure's approval status
(§12), and authorises nothing.

### 13.1 The current authoritative pair

Both files are local only, under `derived/privacy_v1/`, joined by `comment_id`, with the columns of §2.1 and §2.2:

| File | Role |
|---|---|
| `privacy_review_worksheet_LOCAL_ONLY_decisions_524_reviewfix_v2.csv` | decisions copy (§2.1) |
| `privacy_review_sidecar_LOCAL_ONLY_524_reviewfix_v2.csv` | sidecar (§2.2) |

This pair is the **current authoritative privacy-review record** of §2, and the "privacy review worksheet" record of
PR §3 (PR §8, §9).

**Historical artifacts, not the current record.** They are kept as they are and must not be cited as the current
authoritative pair:
- the pair created by the one `init` run under A3: `privacy_review_worksheet_LOCAL_ONLY_decisions.csv` and
  `privacy_review_sidecar_LOCAL_ONLY.csv`;
- the earlier completed pair: `privacy_review_worksheet_LOCAL_ONLY_decisions_completed.csv` and
  `privacy_review_sidecar_LOCAL_ONLY_completed.csv`;
- any recovery candidates made while repairing the record;
- the five-record files (§7) and the original worksheet (§2), which stay unchanged.

### 13.2 Validation result (T3, counts only; `check` run under A4, as reported by the owner)

**Strict CSV syntax** (decisions file): parses; 525 records including the header.

**`check`** with this pair named explicitly:

| Field | Value |
|---|---|
| status | `complete` |
| rows | 524 |
| completed | 517 |
| unresolved (`pending`) | 0 |
| not yet reviewed | 0 |
| `held_deferred` | 7 |
| decisions: `not_needed` / `redact` / `exclude` | 510 / 7 / 0 |
| errors | none |
| all inputs unchanged | true |

**Reading these numbers:**
- **524** is the privacy-review population: the full worksheet (§1). The pair covers all 524 rows; no row was added or
  removed.
- **517** is the number of completed privacy reviews (510 + 7 + 0). It is not the population.
- **7** are the held rows: `held_deferred` under owner Q1, not reviewed, with no decision. Their holds are unresolved;
  privacy review does not resolve them.
- The human privacy review date remains **2026-11-28** (owner's statement). This section changes no `review_date`.

### 13.3 What this result does not do

- `complete` changes no eligibility (§2.3). It does not settle incident status (PR §4.2) or the 7 holds.
- The 7 `redact` decisions are recorded, not applied. Applying them with T1 needs its own authorisation (§10). T1 has
  not been run.
- It authorises no annotation, no annotation working file, no staging, adjudication, selection, freeze, scoring,
  evaluation or registry operation (§10; PR §3, §6).

## Appendix A. Proposed addendum to the pause-release record (for A2; not appended)

The text below is to be appended to PR after its §7, unchanged, only on the owner's approval and only after this
procedure is approved under §12 (A1). The existing PR text stays as written. The owner then signs PR §7 once (A2).

> ## 8. Addendum: approval and status reconciliation
>
> - The status line ("DRAFT FOR OWNER REVIEW") is historical wording, kept unchanged.
> - **One signature.** The owner signs §7 after this §8 has been appended. That single §7 sign-off approves this whole
>   record as written, including this §8. This §8 has no signature field of its own.
> - §3 is in force from the effective date below, which is not earlier than the §7 sign-off date. No review may start
>   under §3 before that date.
> - §3 is not expanded. The procedure with record ID `centi_v1_en_independent_01_p5_apple_privacy_review_procedure`,
>   as approved under its own §12, sets out how the person records decisions under §3. This reference is to the record
>   ID, not to a file name, and holds if that document is renamed or moved. Its decisions copy and sidecar are the
>   "privacy review worksheet" record of §3.
> - Runs of `tools_oneoff/p5_apple_app_store/privacy_record.py` (`init`, `check`) are script runs outside §3. They are
>   authorised separately by the owner's approvals A3 and A4 of that procedure.
>
> | Field | Value |
> |---|---|
> | Effective date | ____ |
