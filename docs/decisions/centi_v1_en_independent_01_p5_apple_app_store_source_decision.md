# Source decision record: Apple App Store feed extraction (2026-11-27) for P5 set `centi_v1_en_independent_01`

- **Record ID:** `centi_v1_en_independent_01_p5_apple_app_store_source_decision` (this file). It follows the sections of
  `docs/evaluation/templates/source_decision_record_template.md`. The owner chose this path, not `docs/decisions/sources/`.
- **Prepared by / date:** an AI coding assistant, on the owner's instruction / 2026-11-27. This record is not a signature
  and does not backdate any approval.
- **Status:** **READY FOR THE OWNER'S FINAL SOURCE-APPROVAL DECISION (§9). NOT APPROVED.** The owner has approved six
  P5-specific eligibility decisions (§0). They settle the eligibility questions in §2, §3, §5 and §7. They are **not**
  the §9 source approval. §9 is still blank. No record has been imported, staged, privacy-reviewed, annotated or
  scored. Privacy review and blind annotation are **not authorized**.
- **Project-wide policy (2026-11-27):** under
  [dataset_permission_not_eligibility_gate.md](dataset_permission_not_eligibility_gate.md), permission, licensing,
  copyright clearance and redistribution rights are no longer eligibility gates for any Centi dataset. No usage-terms
  assessment is required (§3). This claims no permission or legal clearance.
- **Revisions:**
  - The first version replaced the DRAFT of 2026-11-27 (SHA-256
    `a8dde52814766be05a00f0d63ee187012f4944a48eaf4a4516dc087e3bf7f722`), which listed these questions as open. The draft
    was never approved and was not committed.
  - This version replaces that one (SHA-256 `29f2291cdfa620dbac6b9643a21386da36c5bc68bd042fbde58a5c438d1f34a5`, not
    committed). It applies the project-wide policy to §3 and §9.

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."
> Usage terms recorded in `centi_v1_en_independent_01_p5_apple_app_store_source_decision`; this is not a claim of permission.

Historical evidence, preserved unchanged. This record adds to it and does not rewrite it:

| File (in `D:\downloads of disk D\`) | SHA-256 |
|---|---|
| `source_information_2026-11-27.txt` (the supplier's account) | `b414078a3abd13c91197a14dbc78c65e18851de05afee8c8095e7103418ea2f4` |
| `p5_apple_source_clarification_2026-11-27.txt` (the owner's clarification and assessment; its disposition was "NOT APPROVED ... at this stage") | `400c01b74fe10fe4a909804d659cd039783acc9f0d7a5467cadf0c8b16325377` |

Screening record: [Apple App Store screening](centi_v1_en_independent_01_p5_apple_app_store_screening.md) (unchanged).

## 0. Owner-approved P5-specific decisions (2026-11-27)

Each decision below was approved by the owner. Each applies **only** to this source within P5 set
`centi_v1_en_independent_01`. None changes the protocol, the preregistration
(`abacfe5e6afa9a6cc1dc2b5a189bf75740ca725c92ba78a9011d496d22a478a7`) or the consumed registry (identity
`501943e79a03bef79943f539378f9f4de3d5b4404ed09a3e69f4237770e19ef5`, pin unchanged). None of them is the §9 decision.

| # | Decision | Where it applies |
|---|---|---|
| D1 | **Collection method.** Human-operated browser automation, including Claude in Chrome, is accepted. The human operator must initiate and supervise collection. Automated feed requests and data transfers must be disclosed. Review text must not be submitted to or processed by an AI model. This exception applies only to this P5 dataset. The original preregistration and its SHA-256 must remain unchanged | §2 |
| D2 | **Apple usage terms.** The dataset is accepted for P5 research and evaluation even though the automated-collection terms issue is unresolved. Permission has **not** been established. No legal clearance is claimed. Raw reviews must not be redistributed | §3 |
| D3 | **Date basis.** The feed's `updated` timestamp is accepted as the operational review-date basis for this P5 set. It does **not** establish the original posting date | §2, §6 |
| D4 | **AI contact.** The owner's account, that review text was not submitted to or processed by a Claude AI model, is accepted. The supplier's conflicting earlier statement is preserved. The owner's account is **not independently verified** | §5 |
| D5 | **Pre-delivery filtering.** The collector's filtering is accepted for this P5 set: 84 reviews under four words, 2 promotional-phrase removals, 39 language-heuristic failures and 1 manually removed spam record. The resulting selection limits are disclosed | §2 |
| D6 | **Play Market matches.** The two Apple records that are byte-identical to rows in the Play Market 2025 raw files, `14834844309` and `14759372508`, are excluded from this P5 set under a P5-specific exclusion rule | §7 |

## 1. Source file

| Field | Value |
|---|---|
| Acquisition route | `bulk upload` (supplied by a person) |
| Supplied by | Owner |
| Distributor / Kaggle fields | `not applicable` |
| `acquisition_date` | 2026-11-27 |
| File name and size | `app_reviews_raw_extraction_2026-11-27 (3).csv`, 176,942 bytes |
| Source file SHA-256 | `55f7f40a63e812f73aaa3e8d86e35ed808d0cc4753db53d9d1e8a8e65735e229` |
| Row or record count | 526 records, 71 apps (6 to 8 each), 11 columns |
| Labels supplied by the source | none. Star ratings were not collected |

## 2. Original collection

| Field | Value |
|---|---|
| Original collector | the owner, through Claude in Chrome (owner's account) |
| Original platform | Apple App Store customer reviews, English-language storefronts US 244, GB 112, CA 67, AU 58, IN 45 |
| Collection method | JavaScript `fetch` calls run in the browser by Claude in Chrome against Apple's public customer-reviews RSS/JSON feed (`https://itunes.apple.com/{storefront}/rss/customerreviews/page=1/id={app_id}/sortby=mostrecent/json`); app names from the iTunes Lookup API. Responses were written to the CSV with a per-row checksum verified after transfer (supplier's account) |
| Automated collection by the Centi project? | `personally operated extraction`, accepted under **D1**. Tool: Claude in Chrome. Operator: the owner, who initiated and supervised the collection (owner's account) |
| Automated collection by others | none |
| Selection rule | page 1 of the feed (the 50 most recent entries) per app and storefront, most recent first, then the supplier's filters below. Not based on rating, sentiment or any label (supplier's account). How the 71 apps were chosen is not documented |
| `original_collection_date` | `unknown`. The extraction ran on 2026-11-27, but no date is recorded for when each review was first gathered |
| Post dates available per record? | `yes`, on the operational basis of **D3** (the `updated` date). See "Date basis" |
| Evidence | the supplier's account and the owner's clarification (both above) |

**D1 conditions.**

- Disclosure is met: the automated feed requests and the transfer are described above and in the supplier's account.
- The no-AI-processing condition rests on the owner's account, accepted under D4 (§5).

**Date basis (D3, with its limitation).**

- `review_date` is the date part of the feed's `updated` timestamp, in the feed's own timezone offset.
- Under D3, this date is the operational review date and `collection_date` for this P5 set.
- It **does not establish the original posting date**. The `updated` timestamp may record a later edit, and the feed
  cannot tell an edit from a first posting (clarification §3).
- Because an edit comes after posting, the true posting date can be earlier than `review_date`, never later.

**How the P5 cutoff was applied.** The screening accepted a `review_date` of 2019-01-02 or later. All 526 dates fall
between 2026-06-15 and 2026-11-25, so none was excluded.

- The rule follows the form of the Play Market date deviation
  ([processing decisions](centi_v1_en_independent_01_p5_play_market_processing_decisions.md) item 2).
- That deviation is written "for this source only", so it does not cover Apple. For Apple, the basis is D3.

**Filtering before the project received the file** (supplier's account; 527 candidates before the manual removal;
accepted under **D5**):

| Filter | Dropped |
|---|---|
| Empty body | 0 |
| Body under 4 words | 84 |
| Text containing links | 0 |
| Simple promotional phrases ("DM me", "promo code", "follow me", …) | 2 |
| Not English by a heuristic (Latin letters ≥ 95% and common English words ≥ 20% of words) | 39 |
| Exact duplicate text within the set | 0 |
| Dated before 2019-01-02 | 0 |
| Removed by hand as spam at transfer (feed review ID 14664409095, not in the CSV) | 1 |

**Selection limitations (disclosed under D5).**

- None of these filters is a protocol rule.
- The under-4-words filter removes very short reviews, so the set under-represents them and its length mix shifts.
- The language heuristic is not a language-identification model. English reviews it misjudged were dropped, and
  non-English reviews it passed remain (the pinned `english_check` holds 5 for a person, §7).
- The promotional and spam removals are the collector's judgment, not a project rule.
- Only the most recent reviews per app were taken, so every date is in 2026 and older reviews are absent.
- `source_record_id` is blank. Reviewer names and handles were not collected.

## 3. Usage terms (provenance only; not an eligibility requirement)

Under the project-wide policy of 2026-11-27 ([decision](dataset_permission_not_eligibility_gate.md)), the terms below
are recorded as provenance. They do not decide eligibility, and no owner assessment value is required.

| Field | Value |
|---|---|
| Original platform terms | Apple Media Services Terms and Conditions. Only the India version was reviewed (`https://www.apple.com/in/legal/internet-services/itunes/in/terms-en.html`). The versions for the other four storefronts were not reviewed |
| Distributor licence or terms | `not applicable` (no distributor). The supplier reports no open licence |
| Supplier's account | public feed accessed through the browser. The supplier states that redistribution rights have **not** been established and must be assessed separately |
| Owner's position (recorded; no assessment required) | **D2:** the owner accepts the dataset for P5 research and evaluation even though the automated-collection terms issue is unresolved. Permission has not been established, no legal clearance is claimed, and raw reviews must not be redistributed |

**The limitation, as recorded in clarification §4** (a preliminary assessment, not legal advice):

- Section F, paragraph 118 of those terms restricts automated scraping, copying, measurement, analysis or monitoring
  of Services or Content.
- The automated collection and CSV copying described above appear to raise a terms-compliance issue.
- No permission or exception has been established.

This record does **not** say that the collection, use or redistribution is permitted. It does not say that any rights
have been cleared, and it draws no legal conclusion. D2 is the owner's acceptance of an unresolved issue, not a
resolution of it.

**Conditions under D2.**

- Raw reviews from this source must not be redistributed, inside or outside the project's published outputs.
- Every output built on this source carries the two notice lines at the top of this record.

**Resolved by the project-wide policy (2026-11-27).**

- The previous version asked the owner for an assessment value (`consistent` / `inconsistent` / `cannot assess`) or
  a P5 deviation, because protocol §2, the template and CLAUDE.md §10 then made only `consistent` eligible.
- That rule is withdrawn for every dataset. No value or deviation is needed.
- The India-only terms review and the unresolved §F ¶118 question no longer block eligibility. They stay recorded
  above as provenance.
- The no-redistribution condition continues under the project-wide rule in CLAUDE.md §10.

## 4. Record integrity

| Check | Result |
|---|---|
| Each record is one complete comment, exactly as distributed | `yes`, per the supplier ("no translation, summarising, rewriting or trimming"). Checked structurally only: 526 rows, no malformed rows, no replacement characters |
| Known AI-generated, templated, translated or rewritten content | none known |
| Language | `en` for all 526 by the supplier's heuristic. The pinned `english_check` holds 5 for a person to confirm |

## 5. AI and external-service exposure

| Field | Value |
|---|---|
| Was any of this text sent to an AI model or external service? | `no`, **accepted under D4 on the owner's account**. This is not an independently verified technical finding, and no technical audit of the transfer was performed |
| Evidence | The owner states that Claude in Chrome ran direct JavaScript feed requests and transferred the responses to the CSV. The owner also states that review bodies were not submitted to or processed by Claude's AI model (clarification §1) |

**Conflicting earlier statement, preserved.**

- The supplier wrote that review text "was read during the transfer ... so it passed through an AI model (Claude)".
- The supplier also wrote that one review was removed "on reading".
- The owner's clarification supersedes that statement for this record, and both files stay on file unchanged.
- Protocol §2 makes text *known* to have been sent to an AI model ineligible. D4 rests that point on the owner's
  account. If evidence later shows that review text reached a model, the affected records become ineligible.

## 6. Pretraining contamination

| Field | Value |
|---|---|
| Base model and cutoff relied on | XLM-R base: 31 December 2018, an operational boundary, not a proven exact cutoff (`docs/decisions/v1_en_p5_readiness_decisions.md` §4) |
| Post dates after the cutoff for every record? | `yes`, on the D3 operational basis. All 526 `updated` dates are in 2026 |
| Publicly distributed benchmark or corpus? | `no` |
| Known use in training sentiment models | none known |
| **Result** | **`primary`, on the D3 basis** |

**Limitation of the §6 result.** The `updated` date shows only that a review existed in 2026. A review first posted
on or before 2018-12-31 and edited in 2026 would pass. D3 accepts that residual risk for this P5 set. For reviews on
the feed's most-recent page, such a case is unlikely, but it is not excluded.

## 7. Privacy and overlap (screening of 2026-11-27, counts only)

Details, IDs and evidence hashes are in the [screening record](centi_v1_en_independent_01_p5_apple_app_store_screening.md).
The screening outputs are unchanged by this record.

| Field | Value |
|---|---|
| Expected personal details | first names of staff or others written into review bodies (supplier's note). One record has a privacy-pattern flag (`mention`) |
| Consumed-record registry check | **passed**: 0 matches by ID, exact text or match key |
| Exact / normalised duplicates against the annotation working and batch files, the other project files and Zenodo | 0 / 0 |
| Within the file | 0 exact, 0 normalised |
| Exact duplicates of Play Market 2025 raw rows | 2, **excluded under D6** |
| Near duplicates (pinned `similarity()` ≥ 0.8) | 2 records held, one against a project working file and one against Zenodo |
| Language confirmation | 5 records held |
| Screening outcome | 517 `eligible_pending_privacy_review`, 7 held, 2 excluded |

**The two Play Market matches: excluded under D6.**

- Records 14834844309 and 14759372508 are byte-identical to rows in the Play Market 2025 raw files.
- Protocol §2 alone would not exclude them, because Play Market is not a staged evaluation source. They are excluded
  under the P5-specific rule in D6.
- The audit file already marks them `excluded`, so its status now matches this record. The audit file was not edited.
- They were not put through near-duplicate, language or privacy screening, and as excluded records they need none.

**Still to review by a person, after §9 approval and before any record enters the set** (protocol §4):

- the 2 held near-duplicate pairs;
- the 5 language confirmations;
- the 1 privacy flag;
- the full privacy review of every record.

None has started.

## 8. Staging

| Field | Value |
|---|---|
| Staging step | `none approved` |
| Batch prefix | not assigned |
| Output format | schema `centi-annotation/3` when a staging step is approved |
| Selection order | source-file row order (CSV row order). No label, rating or prediction is used to choose, order or drop records |

## 9. Owner decision (final source approval)

The six decisions in §0 settle eligibility questions. This section is the separate final approval (template §9). The
owner made it on 2026-11-27. It is a research-design classification only.

| Field | Value |
|---|---|
| Decision | **`approved for primary set`**: approved as the primary evaluation dataset |
| Dataset | Apple App Store |
| Set ID | `centi_v1_en_independent_01` |
| Conditions | none stated by the owner beyond those already recorded in §0 |
| Owner sign-off and date | project owner, `2026-11-27` |

### Before the owner signs

1. **Volume, for information.** 517 records, before privacy review, annotation and rejections, are unlikely to give
   100 per label. They may also fall short of the 240 minimum (P-f). This does not block approval of the source, but
   P5 may need a further source.

After approval, these remain before any record enters the set:

- the person-review items in §7;
- an approved staging step (§8).

## 10. Unchanged

These were verified on 2026-11-27, after this revision was written:

- Preregistration `docs/decisions/centi_v1_en_independent_01_p5_preregistration.json`:
  `abacfe5e6afa9a6cc1dc2b5a189bf75740ca725c92ba78a9011d496d22a478a7`.
- Consumed registry v1: `501943e79a03bef79943f539378f9f4de3d5b4404ed09a3e69f4237770e19ef5`. It loads against its
  source-code pin, and `scripts/` is unmodified.
- The source CSV, the two historical records above, the screening record and every screening output, with the same
  hashes as in the screening record.

## 11. Addendum (2026-11-28): §9 approval confirmed

**Basis:** the project owner's decision of 2026-11-28, given in the Claude Code session. This addendum clarifies
that decision. An AI coding assistant drafted it for the owner's review. It is not a signature. It adds to this
record and does not rewrite it.

- **Approval stands.** The owner's decision of 2026-11-28 recognises that the source approval recorded in §9 on
  2026-11-27 ("approved for primary set") stands.
- **Status line outdated.** The status line at the top of this record conflicts with §9. It reads "READY FOR THE
  OWNER'S FINAL SOURCE-APPROVAL DECISION (§9). NOT APPROVED.", together with "Privacy review and blind annotation
  are **not authorized**". That wording is outdated. It was written before §9 was completed and was not updated
  afterwards.
- **Nothing rewritten.** The status line and every earlier section, §1 to §10, are kept exactly as written, as
  historical wording. This includes the recorded usage terms and permission wording.
- **Scope.** This clarification confirms source approval only. It does not authorise staging, privacy review,
  annotation, adjudication, selection, freeze, evaluation, scoring, a registry operation or any other operation.
- **Pause release recorded separately.** The scoped release of the P5 incident-related pause, for human privacy
  review only, is recorded in
  [centi_v1_en_independent_01_p5_privacy_review_pause_release_20261128.md](centi_v1_en_independent_01_p5_privacy_review_pause_release_20261128.md).
- **Privacy review not authorised here.** This addendum itself does not authorize privacy review. Any such
  authorization is recorded separately in the scoped pause-release decision referenced above.
- **Still required.** The person-review items in §7 and an approved §8 staging step are still required
  before any record enters the set.
- **P5 r1 unchanged.** P5 r1 is unchanged.

| Field | Value |
|---|---|
| Owner sign-off and date | ____ |

**Owner-approved clarification — 2026-11-30**

The confirmation recorded in this section is supported by the signed owner decision in §7 of `centi_v1_en_independent_01_p5_privacy_review_pause_release_20261128.md`, particularly its §2 confirmation that the source approval recorded in §9 of this document stands.

This clarification does not constitute a separate signature in §11 and does not transfer or reproduce the signature from the pause-release record.
