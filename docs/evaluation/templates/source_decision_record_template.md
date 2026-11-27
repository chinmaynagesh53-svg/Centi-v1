# Source decision record: <SDR-ID> — <short source name>

<!--
Blank template. Copy it to docs/decisions/sources/<SDR-ID>.md (for example SDR-001) and fill every field.
The docs/decisions/sources/ folder doesn't exist yet. Create it when the first record is filed.
Write `unknown` where the source doesn't document a value. Never estimate or invent a value.
Never paste comment text, usernames, handles, names, profile links or any other personal details into this record.
One exception (2026-11-27): a Kaggle uploader is identified only by the public account display name or organisation
name shown on the dataset page. Never record their private name, contact details, profile link or other personal details.
Policy: docs/decisions/v1_en_evaluation_sources_revision.md and protocol §2.
A filled record does not approve the source. Approval is section 9, signed off by the owner.
-->

- **Record ID:** <SDR-ID>
- **Prepared by / date:** <name or role> / <YYYY-MM-DD>
- **Status:** DRAFT | APPROVED | REJECTED | WITHDRAWN

## 1. Source file

| Field | Value |
|---|---|
| Acquisition route | `bulk upload` (supplied by a person), `published dataset` (from its original distributor) or `Kaggle-hosted dataset` (including a legitimate re-upload; protocol §2, amended 2026-11-27) |
| Supplied by | Owner / other person (role only, no name) / distributor name / Kaggle uploader (below) |
| Distributor and version (published datasets) | <distributor, dataset version or release, page or DOI as cited by the authors>, or `not applicable` |
| Kaggle uploader (Kaggle-hosted datasets) | <public account display name or organisation name shown on the dataset page>, or `not applicable` |
| Kaggle dataset version (Kaggle-hosted datasets) | <version and date shown on the dataset page>, or `not applicable` |
| Original dataset creator or distributor (Kaggle-hosted datasets) | <as documented, with the evidence location>, or `unknown` / `not applicable` |
| Source from which the uploader obtained the dataset (Kaggle-hosted datasets) | <as documented by the uploader, with the evidence location>, or `not applicable` |
| Licence shown by the uploader (Kaggle-hosted datasets) | <licence name as shown on the dataset page>, `not recorded` or `not applicable`. Optional provenance only (2026-11-27 policy): not an eligibility requirement, and never treated as permission to use or redistribute |
| `acquisition_date` | <YYYY-MM-DD the project received the file> |
| File name and size | <name>, <bytes> |
| Source file SHA-256 | <64 hex characters>, recorded on arrival before any processing |
| Row or record count | <n> (counts only) |
| Labels supplied by the source | <none / column name and kind, e.g. sentence-level aspect labels>. Stored only in `source_sentiment_label`, never in `notes`; never shown to annotators or the adjudicator |

## 2. Original collection

| Field | Value |
|---|---|
| Original collector | <researchers, organisation or person (role only)> or `unknown` |
| Original platform(s) or site(s) | <name(s)> or `unknown` |
| Collection method | <manual copy / platform export / documented crawl / other> |
| Automated collection by the Centi project? | `none` / `personally operated extraction` (an individual collecting for the project ran the tool themselves; name the tool and the operator's role) / `Centi system` (Centi's own website, backend or unattended system). `Centi system` makes the source ineligible. Personally operated extraction is permitted only with this approved record and record-level provenance (sources revision, decision 3) |
| Automated collection by others | <none / documented crawl in a published dataset (cite) / undocumented>. Only a documented crawl in a **published** dataset is acceptable |
| Selection rule used by the original collector | <description> or `unknown` |
| `original_collection_date` | <YYYY-MM-DD> or `unknown` |
| Documented original collection period (only if there is no exact date) | <period, as documented> or `not applicable`. Each record then has `original_collection_date` = `unknown`, with the period in `provenance_notes` |
| Post dates available per record? | `yes` / `partial` / `no`. Where missing, `collection_date` is `unknown` |
| Evidence | <the paper, datasheet or distributor documentation, or the supplier's written account> |

## 3. Usage terms (optional provenance; not an eligibility requirement)

| Field | Value |
|---|---|
| Original platform terms | <the terms, with the version or date where known> or `not recorded` |
| Distributor licence or terms | <the licence name and text location> or `not applicable` / `not recorded` |
| Supplier's account of how they obtained the file | <summary> or `not recorded` |

Permission, licence verification, copyright clearance and redistribution permission are **not** eligibility
requirements, and no owner assessment of them is made (`docs/decisions/dataset_permission_not_eligibility_gate.md`,
2026-11-27). Unresolved questions here never block approval, screening, staging, annotation or evaluation.
This section is provenance only. **It is not a claim of permission, licence or redistribution right**, and must never
be described as one. Outputs that use this source carry the fixed notice plus: *"Usage terms recorded in <source
record ID>; this is not a claim of permission."* (with this record's ID in place of <source record ID>).

## 4. Record integrity

| Check | Result |
|---|---|
| Each record is one complete comment, exactly as distributed (no joining of sentences, fragments or tokens, and no guessed boundaries) | `yes` / `no` (`no` excludes the affected records) |
| Known AI-generated, templated, translated or rewritten content | <none known / description> |
| Language | <English only? share of other languages, counts only> |

## 5. AI and external-service exposure

| Field | Value |
|---|---|
| Was any of this text sent at any time, by the project, the owner or the supplier, to an AI model or external service? | `no` / `yes` (those records are ineligible) / `unknown` (explain) |
| Evidence | <statement and basis> |

## 6. Pretraining contamination

| Field | Value |
|---|---|
| Base model and the pretraining data cutoff relied on | <model, cutoff date, citation>. For XLM-R base: 31 December 2018, an operational boundary, not a proven exact cutoff; cite `docs/decisions/v1_en_p5_readiness_decisions.md` §4 |
| Post dates fall after that cutoff for every record? | `yes` / `no` / `unknown` |
| Publicly distributed benchmark or corpus? | `yes` / `no` |
| Known use in training sentiment models | <none known / description> |
| **Result** | `primary` only if pretraining exposure is excluded by documented post dates after the cutoff. Otherwise `supplementary only` |

## 7. Privacy and overlap (before annotation)

| Field | Value |
|---|---|
| Expected personal details | <kinds only, e.g. handles, names> |
| Duplicate screen against annotation working and batch files, and against every evaluation source staged so far (primary and supplementary) | <date, counts only: exact, near held, clear> |
| Consumed-record registry check | <passed / refused / not possible (registry not active)>. Staging cannot proceed until it passes |

## 8. Staging

| Field | Value |
|---|---|
| Staging step | <script and version, approved for this source format> or `none approved` |
| Batch prefix | <prefix> |
| Output format | Schema `centi-annotation/3` (checklist §4), with any source label in `source_sentiment_label` only |
| Selection order | Source-file row order. Source labels are never used to choose, order or drop records |

## 9. Owner decision

| Field | Value |
|---|---|
| Decision | `approved for primary set` / `approved for supplementary set only` / `rejected` |
| Conditions | <any> |
| Owner sign-off and date | <YYYY-MM-DD> |
