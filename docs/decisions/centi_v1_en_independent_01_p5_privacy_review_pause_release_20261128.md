# Decision: scoped release of the P5 incident-related pause for human privacy review of the Apple App Store pool (`centi_v1_en_independent_01`)

**Date:** 2026-11-28. This record was written on that date, except §9, which was added on 2026-11-29. It does not
backdate any approval or other record.
**Authority:** the project owner's two decisions of 2026-11-28, given in the Claude Code session. An AI coding
assistant drafted this record from the owner's words. It is not a signature.
**Status:** **DRAFT FOR OWNER REVIEW.** It records the owner's decisions of 2026-11-28 once the owner approves
this wording. It authorises nothing beyond §3.
**Applies to:** the Apple App Store candidate pool of P5 set `centi_v1_en_independent_01`
([source decision](centi_v1_en_independent_01_p5_apple_app_store_source_decision.md)).

## 1. Background

Incident `b0718ce6` (2026-11-27) concerned evaluation review text displayed in a Claude Code session. Its incident
record is a draft, is not approved, and is not held in this repository. After the incident, the owner placed P5
under an incident-related pause and placed the incident output and any transcript under an evidence hold. Neither
the pause nor the hold had a repository record before this one. This record does not describe, resolve or approve
the incident.

## 2. Decision 1: Apple source approval confirmed

The owner confirms that the Apple App Store source approval recorded in §9 of the source decision on 2026-11-27
("approved for primary set") stands. The status line at the top of that record is outdated. It was not updated
when §9 was completed. The source decision keeps its original wording, and its §11 addendum records this
clarification.

This confirmation authorises no operation.

## 3. Decision 2: scoped pause release, effective 2026-11-28

The P5 incident-related pause is released **solely** for human-performed privacy review of the Apple App Store
candidate pool for `centi_v1_en_independent_01`.

**Covered:**
- privacy review of the pool's records by a person, including the one privacy flag listed in source decision §7;
- recording each privacy decision in the privacy review worksheet, done by that person.

**Conditions:**
- The review takes place outside any AI session.
- No review text is shown to, or processed by, an AI model or external service (source decision D1).
- The two Group C records are not reviewed (§4.1).

**Not covered by this release:**
- the two held near-duplicate pairs and the five language confirmations in source decision §7;
- applying privacy decisions, including any run of `privacy_review.py`, and any other script or tool run;
- staging, annotation, adjudication, quota selection, dataset freeze, scoring or evaluation;
- registry operations;
- access to held incident evidence.

Each of these needs its own owner authorisation and must meet the applicable P5 r1 requirements.

**What a privacy decision does and does not show.** A privacy decision records only the outcome of privacy review
for a record. It does not establish:
- whether the record was affected by incident `b0718ce6`;
- whether its text was ever transmitted to or processed by an AI model or external service, at any time;
- whether the record is eligible for the set.

## 4. Incident-affected records

### 4.1 Group C: existing decision acknowledged

The two Group C records remain excluded under the owner's earlier, separate decision. This record only
acknowledges that decision. It does not create, expand, narrow or replace it.

That decision's original reference and date are not available in this document and are not given here. The two
records' opaque IDs are also not given here. This record adds no record-level content and no record identifiers.

### 4.2 Wider incident-affected population: unresolved

- The wider incident-affected population remains unresolved. It is not presumed to be limited to any particular
  row range.
- "Unresolved" means only that no disposition has been established yet. It does not mean that any record is
  exposed, or that any record is permanently ineligible.
- This record does not identify, classify or resolve that population. It decides no eligibility for any record.
- Completing privacy review of a record does not resolve its incident status or its eligibility (§3).
- No record whose eligibility is unresolved may be released for annotation until both of these are done:
  - its disposition has been established under the applicable P5 rules;
  - the owner has made the decision those rules require.

This section does not expand the release in §3. It authorises no annotation and no other operation.

## 5. Unchanged

- **Evidence hold:** still in force.
- **P5 r1:** unchanged, with SHA-256 `805f4f3a1be97c4b6b0d8df414f8c1d5c659a72b13e4897549db3c15535b5cdb` and its
  56 pinned code files.
- **Pause:** still in force for every P5 operation other than the one in §3.
- **Earlier records:** every earlier decision, deviation and source record stays as written. This includes the
  Apple source decision's recorded usage terms and permission wording.

## 6. What this record does not do

- release the pause for anything beyond §3;
- release the evidence hold or authorise access to held material;
- authorise staging, `privacy_review.py`, annotation, adjudication, selection, freeze, scoring, evaluation or any
  registry operation;
- create, change or replace the Group C exclusion decision;
- determine incident exposure, transmission status or eligibility for any record;
- approve incident record `b0718ce6`, or resolve or defer any of its open items;
- make any licensing or permission determination;
- change P5 r1, its pinned files, or any eligibility or selection rule.

## 7. Owner approval

| Field | Value |
|---|---|
| Approved | The complete record as written, including the decisions in §§2–3 and the scope, conditions and limitations in §§4–6 |
| Owner sign-off and date | Chinmay — 2026-11-28 |

## 8. Addendum: approval and status reconciliation

- The status line ("DRAFT FOR OWNER REVIEW") is historical wording, kept unchanged.
- **One signature.** The owner signs §7 after this §8 has been appended. That single §7 sign-off approves this whole
   record as written, including this §8. This §8 has no signature field of its own.
- §3 is in force from the effective date below, which is not earlier than the §7 sign-off date. No review may start
   under §3 before that date.
- §3 is not expanded. The procedure with record ID `centi_v1_en_independent_01_p5_apple_privacy_review_procedure`,
   as approved under its own §12, sets out how the person records decisions under §3. This reference is to the record
   ID, not to a file name, and holds if that document is renamed or moved. Its decisions copy and sidecar are the
   "privacy review worksheet" record of §3.
- Runs of `tools_oneoff/p5_apple_app_store/privacy_record.py` (`init`, `check`) are script runs outside §3. They are
   authorised separately by the owner's approvals A3 and A4 of that procedure.

| Field | Value |
|---|---|
| Effective date | 2026-11-28 |

## 9. Status note: privacy review record validated (added 2026-11-29)

Recorded on the owner's instruction of 2026-11-29, after the §7 sign-off. The §7 signature does not extend to this
note, which has no signature field. It changes nothing in §§1–8 and authorises nothing.

- **The "privacy review worksheet" record of §3** (§8) is now identified as this pair, local only, under
  `data/sources/apple_app_store_feed_2026_11_27/derived/privacy_v1/`:
  - `privacy_review_worksheet_LOCAL_ONLY_decisions_524_reviewfix_v2.csv`
  - `privacy_review_sidecar_LOCAL_ONLY_524_reviewfix_v2.csv`

  Earlier pairs and recovery candidates are historical artifacts, not the current record (procedure §13.1).
- **Privacy integrity check passed.** The counts-only `check` (authorised by A4) reported status `complete` with no
  errors:
  - 524 rows, the privacy-review population;
  - 517 completed reviews: 510 `not_needed`, 7 `redact`, 0 `exclude`;
  - 7 `held_deferred` rows, not reviewed;
  - 0 unresolved, 0 not yet reviewed;
  - all inputs unchanged.

  Strict CSV parsing of the decisions file also passed. Full detail: procedure §13.2.
- **The human privacy review was performed on 2026-11-28** under §3.
- **Nothing further is authorised.** This result does not:
  - release the pause for anything beyond §3;
  - authorise applying decisions (including any run of `privacy_review.py`), staging, annotation, adjudication,
    selection, freeze, scoring, evaluation or registry operations;
  - resolve the 7 holds, Group C (§4.1), the wider incident-affected population (§4.2) or any record's eligibility;
  - release the evidence hold.

  Each still needs its own owner authorisation (§3, §6).

## 10. Status note: unresolved history of the `reviewfix_v2` privacy review pair (added 2026-11-30)

Recorded on the owner's instruction of 2026-11-30, after the §7 sign-off. This note is unsigned. The §7 signature does
not extend to it. It changes nothing in §§1–9 or in the privacy review procedure, revokes or amends no decision,
signature or approval, and authorises nothing.

### 10.1 What the records state

- §9 and procedure §13.1 identify the `reviewfix_v2` decisions copy and sidecar under `derived/privacy_v1/` as the
  current pair. §9 and the procedure's §13 preamble say the identification authorises nothing.
- Procedure §13.1 classes as historical artifacts: the `init` pair, the `_completed` pair, "any recovery candidates
  made while repairing the record", the five-record files and the original worksheet.
- Procedure §12 preserves the approval ledger as written on 2026-11-28 and states that runs made since then are
  recorded in §13. Procedure §4, step 1, records an `init` run on 2026-11-29 under A3. Procedure §13.1 classes the
  pair created by the one `init` run under A3 as a historical artifact, not the current pair. These entries explain the difference in recorded dates
  and statuses; the underlying execution history has not been independently established.
- §9 and procedure §13.2 record the human privacy review as performed on 2026-11-28. Procedure §13.2 gives this as
  the owner's statement.
- Procedure §13.2 records the `check` result as reported by the owner. That result has no `group_c_excluded` count.

### 10.2 What is not established

- Who or what created the `_completed` pair, the recovery candidates and the `reviewfix_v2` pair, and when.
- Why `reviewfix_v2` replaced the `init` output, what defect was repaired, and whether any decision, redaction,
  skip status or row changed between pairs.
- Whether the execution history of the `init` run and resulting files can be independently corroborated from
  available evidence.
- Whether any AI session, AI model or script read, wrote or processed review content while those files were made.
  The owner does not recall these details. The tracked records and commit history contain nothing further. The owner
  cannot currently inspect the relevant local Claude Code session transcripts, so AI exposure remains unknown.
- How the 2026-11-29 `init` date fits with the reported 2026-11-28 review date. This note does not reconcile them.
- Whether any Group C record is among the 524 records, and how Group C exclusion was handled in the current pair.
  The available record does not show this (procedure §1, §13.2).

### 10.3 Status

- **Control gap: established.** The current pair cannot be traced, from the available records, to the `init` output
  recorded in procedure §4 or to a documented process.
- **Privacy incident: not established.** No incident has been determined, and none is ruled out.
- **Procedural deviation: not established.** Whether the creation of the later pairs complied with §3, A3 and A4 is
  neither confirmed nor refuted.
- **AI exposure: unknown.**

### 10.4 What this note does not do

- It does not certify the creation history of the `reviewfix_v2` pair or the earlier pairs, or state that they were
  made in compliance with §3.
- It does not grant retrospective authorisation, approve any unverified process, or confirm that review content was
  not exposed to an AI model or external service.
- It does not change the identification of the `reviewfix_v2` pair as the current pair.
- It does not alter the P5 pause, the evidence hold or the status of draft incident `b0718ce6` (§§1, 5).

### 10.5 Future work (not authorised by this note)

Each item below may proceed only when the owner can access the relevant material and separately authorises the work:

1. The owner reviews the local session transcripts for 2026-11-28 to 2026-11-29, outside any AI session, for whether
   any session read or wrote the privacy review files, and records the result.
2. An owner-authorised check of whether any local script produced the `_completed`, recovery or `reviewfix_v2` files.
3. A counts-only comparison of decision, skip-status and redaction values between the historical pairs and the
   current pair, done outside any AI session.
4. Recording the `group_c_excluded` count for the current pair.
5. The owner's explanation of the 2026-11-28 review date relative to the 2026-11-29 `init` run.
