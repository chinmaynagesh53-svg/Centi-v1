# Source decision record: SDR-centi-v1-apple-app-store-20261127 — Apple App Store customer reviews (2026-11-27)

- **Record ID:** SDR-centi-v1-apple-app-store-20261127
- **Prepared by / date:** an AI coding assistant, on the owner's instruction / 2026-11-29. This record is not a
  signature and does not backdate any approval.
- **Status:** APPROVED
- **Authority for the status:** the owner's explicit approval, given in the Claude Code session on 2026-11-29, of
  this record ID, the APPROVED status and every provenance value in §§1–2.
- **Supporting provenance:** the existing Apple source decision, record ID
  `centi_v1_en_independent_01_p5_apple_app_store_source_decision`
  ([file](../centi_v1_en_independent_01_p5_apple_app_store_source_decision.md)). That record is the full source
  decision, including its §0 decisions D1–D6, its §9 approval and its §11 addendum. This record does not change,
  replace or restate it. Where the two differ, that record governs everything except the values in §§1–2 below.
- **Purpose:** the provenance record read by the staging and conversion tools
  (`scripts/convert_master_v3.py` `collection_method`), filed under `docs/decisions/sources/` as those tools
  require.

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."
> Usage terms recorded in SDR-centi-v1-apple-app-store-20261127; this is not a claim of permission.

## 1. Source file

Values copied from §1 of the supporting source decision, except where marked as owner-approved on 2026-11-29.

| Field | Value |
|---|---|
| File location | `D:\downloads of disk D\` |
| File name and size | `app_reviews_raw_extraction_2026-11-27 (3).csv`, 176,942 bytes |
| Source file SHA-256 | `55f7f40a63e812f73aaa3e8d86e35ed808d0cc4753db53d9d1e8a8e65735e229` |
| Row or record count | 526 records, 71 apps (6 to 8 each), 11 columns |
| `acquisition_date` | 2026-11-27 (owner-approved 2026-11-29) |
| `source_platform` | `apple_app_store` (owner-approved 2026-11-29) |
| `source_category` | `apple_app_store_customer_reviews` (owner-approved 2026-11-29) |
| Text column | `review_text` (owner-approved 2026-11-29) |
| `collection_date` column | `review_date` (owner-approved 2026-11-29). Under decision D3 of the supporting source decision, this is the operational review date; it does not establish the original posting date |
| `source_sentiment_label` | blank. No source sentiment labels were collected (owner-approved 2026-11-29) |

## 2. Original collection

| Field | Value |
|---|---|
| Collection method | Human-operated browser automation using Claude in Chrome, with JavaScript fetch requests to Apple's public customer-reviews RSS/JSON feed; app names obtained through the iTunes Lookup API. |
| `original_collection_date` | `unknown` (owner-approved 2026-11-29) |
| Further detail | §2 of the supporting source decision, including decision D1 |

## 3. Usage terms (provenance only; not an eligibility requirement)

The usage terms are recorded in §3 of the supporting source decision and are not repeated here. Under decision D2 of
that record and the project-wide policy (`docs/decisions/dataset_permission_not_eligibility_gate.md`):

- The Apple automated-collection terms issue remains **unresolved**.
- **No permission, licence, legal clearance or redistribution right is claimed** by this record or the supporting
  source decision.
- **Raw reviews from this source must not be redistributed**, inside or outside the project's published outputs.

This section is provenance only. It is not a claim of permission and must never be described as one.

## 4. What this record does not do

Approval of this provenance record authorises **no operation**. In particular it does not authorise:

- staging (`scripts/stage_eval_source.py`), conversion or any other script or tool run;
- applying privacy decisions, including any run of `scripts/privacy_review.py` (T1);
- annotation, adjudication, quota selection, dataset freeze, scoring or evaluation;
- registry operations.

Each still needs its own owner authorisation and must meet the applicable P5 r1 requirements. This record does not
release the P5 incident-related pause or the evidence hold, resolve the 7 held records, Group C or the wider
incident-affected population, or decide any record's eligibility. It does not change P5 r1, its pinned files, the
supporting source decision, the privacy review procedure or the pause release.
