# Centi V1 English: fresh independent evaluation protocol

- **Prepared:** 2026-11-22
- **Updated:** 2026-11-22, to apply the owner's working acceptance criteria (W1–W8 in
  `docs/decisions/v1_en_owner_acceptance_proposals.md` §2) and the single-candidate pre-registration rule.
  2026-11-23, to apply the approved revision of evaluation sources (`docs/decisions/v1_en_evaluation_sources_revision.md`).
  This revision changes §1, §2, §3 item 7, §4 item 2, §5, §7, §8 and §11. Also 2026-11-23, to apply the owner's
  corrections from the final review (source label column, schema 3, and consistency fixes; same decision record,
  "Corrections after the final review"). Also 2026-11-23, to apply the owner's O4 decision
  (`docs/decisions/xlmr_tv_v1_en_01_o4_split.md`); this changes §6 (candidate bullet) and §11 (P5). Also 2026-11-23,
  to record that O4(a) passed and to link the owner's code-version limitation decision
  (`docs/decisions/xlmr_tv_v1_en_01_code_version_limitation.md`); this changes §6 (candidate bullet) and §11 (P5).
  Also 2026-11-23, to apply the owner's P5 readiness decisions (`docs/decisions/v1_en_p5_readiness_decisions.md`):
  evaluation rules, Q1–Q5, quota safeguards C1, C2 and D1–D4, and the XLM-R operational cutoff; this changes §2, §3
  item 3, §5, §6, §7, §8 and §11. Also 2026-11-23, to record the owner's P8 and P10 design decisions and P8's
  completion (`docs/decisions/v1_en_p8_p10_design_decisions.md`); this changes §2 ("Tool format") and §11 (P8, P10).
  2026-11-24, to record the owner's decisions B2–B5 of that date (route ancestry check, P5 `set_id` and location,
  O4(a) rerun, P13 review confirmation); this changes §11 (P5, P12, P13) only. Earlier wording is kept.
  2026-11-26, to record owner decision M1 (P5 pins `metadata.json`); this changes §11 (P5, P13) only.
  2026-11-26, to correct stale commit status and record the P13 owner review; this changes §11 (P5, P12, P13) only.
  2026-11-26, to add the owner-approved descriptive neutral sentence-type breakdown; this changes §7 (reported
  metrics) and §8 only. It adds no pass/fail rule and changes no threshold.
  2026-11-26, to record the owner-approved sentence-type tagging procedure (primary annotator, independent second
  reviewer, owner resolution, separate annotation field); this changes §7 (the same bullet) only. It adds no
  pass/fail rule and changes no threshold.
  2026-11-26, to state that the primary annotator and the second reviewer for sentence-type tagging are the two
  existing blind sentiment annotators; this changes §7 (the same bullet) only. It adds no pass/fail rule and changes
  no threshold.
  2026-11-26, to add the blank sentence-type sidecar `fresh_v1_en_400_sentence_type_sidecar_v1.csv` (eight fields,
  owner-approved definitions, blind second review, owner resolution, sidecar hash recorded before scoring); this
  changes the working-materials line and §7 (the same bullet) only. The 29-column master template is unchanged. It
  adds no pass/fail rule and changes no threshold.
  2026-11-26, to place sentence-type tagging in the planned order (§11, step 7): after the freeze and its
  verification, and before the one evaluation; this changes §11 (step 7 of the planned order) only. The existing
  sequence is otherwise unchanged. It adds no pass/fail rule and changes no threshold.
  2026-11-26, to clarify the sidecar hash timing: the hash is recorded before any model scoring and subsequently
  stated in the evaluation report; this changes §7 (the "Before scoring" item) and §11 (step 7 of the planned order)
  only. It adds no pass/fail rule and changes no threshold.
  2026-11-27, owner-approved change to source eligibility: eligible Kaggle-hosted datasets, including legitimate
  re-uploads, are permitted; this changes §2 (permitted acquisition and the mirrors bullet) only. Before this date
  re-uploads were not acceptable. It adds no pass/fail rule and changes no threshold.
  2026-11-27, to record the owner's annotation decisions: per-person uncertainty in schema 3, a five-category
  pre-adjudication kappa and its population, a coordinator-only aggregate second-review comparison, and Option A
  (the working file is the sole authoritative record; master columns 16–27 stay blank). This changes §3 (item 3 and
  the new item 3a) only. The 0.70 threshold is unchanged. The code is not yet committed; see the companion record §8.
- **Status:** a plan only. **APPROVED (2026-11-23, P5 readiness decisions):** W1–W3 and W5 as binding pass rules,
  the P-d measuring method, P-c and P-f, no calibrator, no threshold, no supplementary set in this cycle, the
  quota-selection rules in §2 and §5, and the operational cutoff in §2. The 400-record design and the
  single-candidate rule remain **WORKING — AUTHORISED FOR PLANNING**. The evaluation-source rules are **APPROVED
  (2026-11-23)**: all of §2,
  §3 item 1, §4 item 2, the "Sources" row and the supplementary set in §5 (except its size and quotas, still
  undecided), the "Freeze and integrity" rules for multiple sources, the first and disclosure bullets of §7, the last
  two sentences of §8's working rule, and the *definitions* of P2, P8, P9 and P10. Approving a definition does not
  authorise the work: P6, P8, P9 and P10 are **not authorised**. Every other requirement here is
  **PROPOSED — OWNER APPROVAL REQUIRED** unless marked otherwise. **No fresh evaluation set exists.** No comment has
  been collected, staged, annotated or frozen for it, and no model has been evaluated under it.
- **Working materials (blank; zero records):** `docs/evaluation/templates/fresh_v1_en_400_template_v3.csv`
  (template v2 is kept as history), `docs/evaluation/templates/source_decision_record_template.md`,
  `docs/evaluation/templates/fresh_v1_en_400_quota_tracker.csv`,
  `docs/evaluation/templates/fresh_v1_en_400_sentence_type_sidecar_v1.csv` (neutral sentence-type tags; separate from
  the master template, which is unchanged), `v1_en_annotation_guide.md`,
  `v1_en_adjudication_guide.md`, `v1_en_dataset_readiness_checklist.md` (field definitions are in the checklist).
- **Scope:** English (`en`) only (D8). The four-class overall classifier. The mixed breakdown needs its own span
  evaluation (section 10).
- **Related documents:**
  - `docs/decisions/v1_en_owner_acceptance_proposals.md` (thresholds);
  - `docs/decisions/v1_en_acceptance_target.md` (approved 0.90 validation target, consumed protected set);
  - `docs/annotation_workflow.md` (annotation, privacy and adjudication steps);
  - `docs/decisions/permission_workflow_removal.md`;
  - `docs/decisions/v1_en_evaluation_sources_revision.md` (sources, acquisition, dates, contamination);
  - `docs/decisions/dataset_permission_not_eligibility_gate.md` (2026-11-27; permission, licensing, redistribution
    rights and usage terms are not eligibility gates; supersedes the sources revision's decision 7).

## 1. Why a fresh set is needed

The only protected set, `eval_v1_en_01` (165 records), was consumed on 2026-11-21 by the one evaluation of
`tfidf_logreg`. It is **permanently excluded** from tuning, selection, calibration, thresholds and evaluation, so it
cannot confirm XLM-R's 0.9152 validation accuracy. That validation figure is optimistic because the same records
chose the epoch and ranked the candidates. Only records that no Centi model, person or decision in development has
touched can give an independent estimate. For published or public text, exposure during the base model's
pretraining can't always be ruled out. §2 ("Pretraining contamination") limits what such records can show.

## 2. Data sourcing

Policy: `docs/decisions/v1_en_evaluation_sources_revision.md`. These rules apply to evaluation sources only.
Training collection still follows `annotation_workflow.md` §4.

**What is needed.** English comments from one or more sources, each approved in its own **source decision record**
(`templates/source_decision_record_template.md`). The comments may have been written, collected or published
before or after this plan was approved. Together they must contain enough genuine mixed and neutral comments to
meet the quotas in section 5. The usual over-collection need is about 2 to 3 times the target size, because of
duplicates, privacy exclusions, rejections and label imbalance.

**Permitted acquisition:**
- a bulk file supplied by the owner or by any other person;
- a published dataset, obtained from its original distributor (for example the authors' page, an institutional or
  archival repository, or a named and versioned package distribution);
- a dataset hosted on Kaggle, including a legitimate re-upload of a published dataset (owner-approved, 2026-11-27).
  Kaggle hosting alone does not make a source eligible: every other requirement in this protocol still applies.
  The source decision record also documents the original dataset creator or distributor where known, the Kaggle
  uploader, the dataset version and the source from which the uploader obtained it. Evidence of a right to
  redistribute is not required (2026-11-27 policy). A licence shown on the dataset page may be recorded as
  provenance (usage terms, below); it is never treated as permission.

The source file's SHA-256 is recorded on arrival, before any processing.

**Not acceptable:**
- automated scraping, crawling or harvesting by Centi's own website, backend or unattended systems, whatever the tool
  is called. Automated extraction personally operated by an individual collecting data for the project is
  permitted, subject to source approval and provenance;
- comments in an unpublished file that were gathered with automated tools, unless the extraction was personally
  operated by an individual collecting for the project, as permitted above. The only other crawled data that is
  acceptable is a published dataset whose original researchers documented their crawl;
- copies of a published dataset from anywhere other than its original distributor (mirrors, re-uploads,
  aggregators), except an eligible Kaggle-hosted dataset as permitted above;
- AI-generated, templated, translated or rewritten comments;
- reconstructed comments: text rebuilt by joining sentences, fragments or tokens, or by guessing review boundaries;
- text known to have been sent at any time, by the project, the owner or the supplier, to an AI model or an external
  service;
- synthetic records of any kind. These are never counted as evaluation data, not even as filler.

**Source-level provenance (source decision record).** This covers:
- the acquisition route, the supplier and, for a published dataset, the distributor and version;
- the original collector, platform, collection method, selection rule and original collection period, each
  backed by the paper, datasheet, distributor documentation or the supplier's written account;
- the source file SHA-256 and the acquisition date;
- the AI-exposure statement and the contamination assessment, and any known usage terms (below; optional).

A source whose original collection can't be documented is not eligible.

**Usage terms (optional provenance; not an eligibility requirement).** Under the project-wide policy of 2026-11-27
(`docs/decisions/dataset_permission_not_eligibility_gate.md`), permission, licence verification, copyright clearance
and redistribution permission are not eligibility requirements. Unresolved questions about them do not block
screening, staging, annotation or evaluation, and no owner assessment of them is required. The source decision
record may note the original platform's terms, the distributor's licence and the supplier's account where known, or
write `not recorded`. It is not a record field, a permission status or a tool check, and recording terms is
**never** a claim of permission, licence or redistribution right (CLAUDE.md §10). The per-record `source_decision_record_id` is a provenance link to that record: no tool reads
terms or an assessment from it, and it is not a permission field or a substitute for one.

**Record-level provenance** (master template v3):

| Field | Holds |
|---|---|
| `source_decision_record_id` | The source decision record ID |
| `source_reference` | Source file hash prefix plus row position |
| `collection_date` | The post date, or `unknown` |
| `original_collection_date` | When the original collector gathered the comment, or `unknown` |
| `acquisition_date` | When the project received the file |
| `provenance_notes` | Collection method and any partial date or documented period |
| `source_sentiment_label` | Any label supplied by the source, copied unchanged and unverified, or empty. **Never shown to annotators or the adjudicator** (§3 item 1) |
| (batch file) | The batch prefix |

Dates are taken only from the source. They are never estimated, derived or invented, and none of them is ever the
annotation date. A partial date (for example a year alone) or a documented period (for example the months a crawl
ran) goes in `provenance_notes`, and the field stays `unknown`.

**Tool format (schema 3).** The existing tools read schema `centi-annotation/2` only (17 columns), which has no place
for the fields above. Records from evaluation sources use **schema `centi-annotation/3`** instead: schema 2's 17
columns plus `source_decision_record_id`, `original_collection_date`, `acquisition_date` and
`source_sentiment_label` (21 columns; definition and mapping in the checklist §4; blank template
`templates/annotation_schema3_template.csv`). Schema 3 is for evaluation sources only; schema 2 stays the format for
everything else. **Updated 2026-11-23:** P8 is built; the tools read schema 3 (export refuses it). Also 2026-11-23: P6 is built; `eval_set.py freeze` freezes a
schema 3 batch with `--staging-log`, `--master` and `--preregistration`.

**Staging.** `prepare_x_fresh_batch.py` handles only the Twitter/X column layout. It rejects rows without a post
date, writes schema 2, stores any source label in `notes`, and writes neither `original_collection_date`,
`acquisition_date` nor the source decision record ID. It is therefore not usable for evaluation sources as it
stands. Every source needs an approved staging step that writes schema 3 (prerequisite P10).

**Selection order.** For each source file (a bulk file or a published dataset), "collection order" (section 5) is
the source file's row order. Across sources, it is the order in which sources were staged. Labels supplied by the source are never used to choose, order or drop
records, or to fill quotas. **APPROVED 2026-11-23 (`v1_en_p5_readiness_decisions.md` §3, D2):** collection order is
read from an explicit order key written at staging (staging order of sources, then source row number; P10). It is
never taken from the privacy-worksheet order, the release order or the order `privacy_review.plan()` returns, which
is worksheet order. Held near-duplicates keep their source row position (C2).

**Pretraining contamination.** Each source decision record states:
- the base model's pretraining data cutoff, with its citation (for XLM-R, the operational cutoff below, citing
  its decision record);
- whether every record's post date falls after it;
- whether the source is a publicly distributed benchmark or corpus;
- any known use in training sentiment models.

A source counts towards the **primary set** only if pretraining exposure is excluded by documented post dates after
the cutoff. Otherwise, including when post dates are `unknown`, its records may only form a separate
**supplementary set** (section 5).

**Operational cutoff for XLM-R (APPROVED 2026-11-23, `v1_en_p5_readiness_decisions.md` §4).** The cutoff is
**31 December 2018**: a record counts towards the primary set only if its `collection_date` is **2019-01-01 or
later**. This is a conservative operational boundary set by the owner, **not a proven exact pretraining cutoff**, and
it has no published citation; a source decision record cites the decision record instead, and every report states
the limitation. There is no supplementary set in this cycle, so records dated on or before 2018-12-31, `unknown` or
only partially dated are not used.

**No existing record is eligible.** The fresh set must not include any of the 1,094 records in the canonical dataset
(764 training, 165 validation, 165 consumed protected), any record that was rejected, or any record from an earlier
batch file.

**Duplicate and near-duplicate screening, without opening protected files.**
- Screen new rows against the **annotation working files and batch files**, which already contain every existing
  record, the protected ones included. Do not use `eval_set.csv` or its frozen manifest.
- Exact duplicates: identical after case, spacing and Unicode normalisation (`normalise_for_duplicates`). These are
  excluded.
- Near-duplicates: difflib ratio ≥ 0.8 against every reference record and between the new rows
  (`prepare_x_fresh_batch.py`, `NEAR_DUP`). These are held back for a human decision and are never silently
  included.
- "Between the new rows" covers every evaluation source staged so far, primary and supplementary alike, so one
  comment can never be a member of both sets, or of the same set twice through two sources.
- Screening output contains IDs, matched IDs and scores only. Text is never printed.
- Screening happens **before annotation**, so no exclusion can be influenced by a label or a model prediction.
- After freezing, `eval_set.py verify --train` re-checks ID and normalised-text overlap against the training CSV.
  Paraphrases are not detectable automatically, and this limitation is disclosed in the report.

## 3. Annotation protocol

1. **Annotator 1** is a different person from annotator 2 and the adjudicator. They label each record from a
   blind worksheet (`review_worksheet.py create`), with the labelling guide only: `positive`, `negative`,
   `neutral` or `mixed`, or `uncertain`. **Source labels (APPROVED 2026-11-23):** any label that came with the
   source is kept only in `source_sentiment_label`, unchanged and unverified. It is never written into `notes` or
   any other column, never included in any annotator or adjudicator worksheet, never treated as ground truth, and
   never used to choose, order or drop records or to fill quotas. Today's worksheets are built from fixed column
   lists, so a column they don't list never reaches them. P8 must keep it that way for schema 3 and test it.
2. **Annotator 2** is a different person. They label from a blind worksheet (`second_review.py create`) that hides
   annotator 1's label, the notes and every status.
3. **Agreement report** (`second_review.py compare`): agreement rate, Cohen's kappa, the label × label table and the
   IDs of disagreements. Kappa is reported in the evaluation report. **Minimum: pre-adjudication kappa ≥ 0.70**
   (P-c, APPROVED 2026-11-23). Below that, **the set is not frozen**; an owner decision is recorded (guide revision
   and a full blind re-annotation).
   **Changed 2026-11-27 (owner decisions; the wording above is kept as approved, and the deviation is recorded in
   `docs/decisions/centi_v1_en_independent_01_p5_companion_record.md` §8):**
   - For this evaluation set (schema 3), `compare` is **coordinator-only** (`--coordinator`, never an annotator). It
     runs only **after both transfers** and prints **aggregate counts only**: no IDs, no per-record labels and no
     label × label table.
   - The kappa is computed from the two annotators' **original independent responses**, before adjudication and
     before quota selection. It has **five categories**: the four labels plus `uncertain`.
   - Its population is every record with two valid original responses, including records rejected later.
     Incomplete pairs are reported separately and left out.
   - An adjudicator's uncertainty never changes the original responses or the kappa.
   - The same kappa is the one checked at freeze and recorded in the freeze manifest.
   - First-review comparison with source labels stays disabled. The independent-review route is prohibited for
     schema 3 and this set.
3a. **Authoritative record (Option A, owner decision 2026-11-27).**
   - The schema 3 working file is the **sole authoritative annotation decision record**.
   - The master file's review columns 16–27 (`annotator_1_ref` … `final_gold_label`) **remain blank**. There is no
     back-fill or synchronisation of review decisions into the master file.
   - The freeze refuses a master in which any of those columns holds a value.
   - The freeze manifest records the working file's SHA-256 (`source.sha256`).
   Annotators follow `v1_en_annotation_guide.md`; the adjudicator follows `v1_en_adjudication_guide.md`.
4. **Adjudication** is done by a third role, normally the owner (`adjudication.py`, blind worksheet).
   - Every disagreement needs an `adjudication: <reason>` note.
   - Agreements are confirmed with `--agreements`.
   - A record that cannot be settled is `rejected`. Its count and the reason category are reported, never hidden.
   - **No record is removed because it is difficult.** Rejection only covers records whose correct label cannot be
     decided under the guide, and it is decided before any model output on the set exists.
5. Only `approved` records (two annotators plus adjudication) enter the set. `approved_single_review` is excluded
   (M18 D7).
6. **Never:**
   - labels generated or suggested by a model, rule or tool;
   - model predictions shown to annotators or adjudicators;
   - changes to a human decision after it is recorded.
7. **Annotator independence from development (proposed):** annotators should not have seen validation errors or
   model outputs for these records. Since no Centi model has seen them, this holds by construction if no model is
   run on them before the freeze. It does not cover the base model's pretraining (§2, "Pretraining contamination").

## 4. Privacy and audit gates (before a record enters the set)

In this order, each in a new numbered working copy (`annotation_workflow.md` §20–22):

1. **Privacy review** (`privacy_review.py`). Personal details are replaced with placeholders. The result is
   recorded as `privacy_review_status` in the master file (`cleared` or `anonymized`) and as `anonymized` in the
   tool file (`not_needed` or `yes`). A record that cannot be understood without its personal details is excluded.
   Privacy review is complete **before any annotator** sees the record.
2. **Disclosure.** Every manifest and report built on project data carries the notice: *"permission not obtained; used under the project owner's accepted risk for non-commercial education."* For each evaluation source it uses, it adds one line: *"Usage terms recorded in <source record ID>; this is not a claim of permission."*
   The tools print only the fixed notice (`DATA_USE_NOTICE`). The per-source line is written into a report by hand
   until a tool does it. It cannot be added to a frozen manifest by hand, because the frozen folder is never edited,
   so the freeze-mode change (P6) must write it.
3. **Record-level audit trail** kept for every member:
   - source, provenance and privacy decision;
   - both annotator IDs and labels;
   - the adjudicator and the reason;
   - the text SHA-256 and the normalised-text SHA-256.

   The frozen manifest records the IDs, labels and hashes, never the text in reports.
4. **Withdrawal.** If the owner withdraws a member, its `review_status` becomes `rejected` in a new numbered copy,
   the set fails `verify --working` and must be rebuilt. Earlier results become non-comparable.

## 5. Set design

| Item | Design (status as in the header unless marked) |
|---|---|
| Language | English only |
| Size | **400 (100 per label)** — WORKING. A smaller set (never below 240, 60 per label) only with a recorded owner decision made from collection counts only, before the freeze (P-f, APPROVED 2026-11-23) |
| Label balance | Equal quotas per label. Stop accepting new records of a label once its quota is filled, **in collection order (§2, "Selection order"), before annotation outcomes or model outputs are known for the remaining records**. Source-supplied labels are never used. Records beyond the quota stay pending and unused |
| Quota selection (APPROVED 2026-11-23, `v1_en_p5_readiness_decisions.md` §3) | **C1:** quotas are filled only over a fully resolved prefix: walk records in collection order, stop at the first record that is not final, and fill quotas only from records before it. Excluded and rejected records are listed with their reason. **D1:** final = adjudicated, rejected, or privacy `exclude` applied; not final = blank or `pending` privacy decision, a contradictory privacy decision held back, cleared but not yet released or annotated, awaiting adjudication, or a held near-duplicate (**C2**). **D3:** selection only reads release and annotation state; privacy review, release and annotation never read selection or quota status, and annotator 2 is never told either. **D4** lists the tests P6 and P8 must add |
| Sources | **APPROVED 2026-11-23.** Only sources whose source decision record gives the result `primary` count towards this set (§2, "Pretraining contamination") |
| Imbalance handling | Balanced quotas make macro and per-class metrics stable. Because the balance is artificial, accuracy on the set is reported as balanced-set accuracy, and macro F1 is reported beside it. No re-weighting of results |
| Difficult content (where available) | Report counts of negation, contrast or multi-aspect, long (> 40 words), possible irony, emoji, and mixed comments with a neutral portion. Natural occurrence; no minimum is forced, and none are removed |
| Mixed | 100 adjudicated mixed records (60 only under P-f), including some with a neutral portion where they occur naturally |
| Synthetic records | Never members; never counted |

**Supplementary set (sources whose pretraining exposure is not excluded). APPROVED 2026-11-23, except its size and
quotas. None is built in this cycle** (P5 readiness decisions, 2026-11-23); the rules below stay for later cycles.
- Built under every rule of this protocol: annotation, privacy, the duplicate screen, adjudication, freeze and
  verification.
- Frozen separately under its own set ID.
- Never merged into the primary set, and never used to fill its quotas.
- Its size and label quotas are set by the owner in the pre-registration file before it is frozen (not yet decided).
- Evaluated once, only with the same pre-registered candidate, and only after the primary result is recorded.
- Never used to decide the 0.90 target (W1–W3), or to choose a model, epoch, calibrator or threshold.
- Reported separately, with the claim "independent of Centi development; pretraining exposure not excluded".

**Freeze and integrity.**
- Each set (primary, and supplementary if any) is frozen once, after its own quotas are met and every member is
  approved. The supplementary set's quotas are the ones fixed in the pre-registration file.
- The freeze writes `eval_set.csv` and a `manifest.json` with the selection rule, the set hash, per-member ID,
  label, language and text hashes, and, **for every source that contributes members**, its source decision record
  ID, source file SHA-256 and the usage-terms line (§4 item 2). It also records the **SHA-256 of the dated
  pre-registration file** and refuses without it (P6; P5 readiness decisions §5).
- `eval_set.py verify` must pass before every use. Any later change to a member or its eligibility
  fails verification.
- The frozen folder is never edited. A correction means a new set with a new ID (for example `eval_v1_en_02`).
- The new set's hash is pinned in documentation at freeze time.

**Tool gap (prerequisite P6).** Today, `eval_set.py freeze` freezes the seeded test part of `split_dataset()` over the
whole eligible pool. It cannot freeze an entire new, disjoint batch as the evaluation set while leaving the existing
764/165 split untouched. Freezing the fresh set needs a small, separately approved change: a freeze mode that takes
every eligible record of the new batch and refuses any overlap with the canonical dataset. Until then, this step is
**BLOCKED**.

## 6. Separation of development and evaluation

**Before the set is frozen**, these must be frozen first and recorded with their hashes in a pre-registration file,
dated before the freeze:

- the **single primary candidate** (WORKING: XLM-R epoch 8, safetensors `88c61b5e…a990`, subject to its evaluation
  identity and research-readiness checks, O4(a), passing and being recorded before this file is dated), including its
  training data, configuration and epoch. Production provenance and production readiness (O4(b)) are required
  before any production approval, not before pre-registration; passing O4(a) does not authorise production use
  (`docs/decisions/xlmr_tv_v1_en_01_o4_split.md`). O4(a) **passed** on 2026-11-23
  (`artifacts/evaluations/xlmr_tv_v1_en_01/o4a_readiness_20261123/05_record.md`, local and Git-ignored). The
  training-time code is unverified, and the pre-registration must pin the SHA-256 of the scoring, preprocessing,
  tokenisation and metric code, including the loader and model wrapper
  (`docs/decisions/xlmr_tv_v1_en_01_code_version_limitation.md`). **APPROVED 2026-11-23 (Q1):** this is done with a
  fixed code manifest, the SHA-256 of every `.py` file under `backend/app/` and `scripts/` plus the commit SHA, and
  the code is committed before P5 is dated. A run-time check of loaded project modules against it is a tripwire only;
- no comparator is run on the fresh set. `tfidf_logreg` (`908b224c…ad0b`) is cited as a **historical reference
  only** (validation 0.8303; consumed protected set 0.8364);
- calibrator: **none** in this cycle (APPROVED 2026-11-23). Any future calibrator is fitted on non-consumed data
  only, with its hash;
- low-confidence threshold: **none** in this cycle (APPROVED 2026-11-23);
- the metric code and the pass and fail rules in section 8, and the W5 measuring method (P-d: 3 runs on the i3 test
  machine with synthetic 128-token text; the pre-registration file fixes which run statistic decides W5).

**Access to labels.**
- Annotators and the adjudicator see the records and their own labels during annotation.
- After the freeze, nobody reads a set's labels, and nobody looks at per-record results, until that set's one
  evaluation run (§7).
- The evaluation run reads them only through the scoring route named in the pre-registration file, which verifies
  the set first and checks leakage. `eval_set.py evaluate` is retired. The proposed route (`evaluate-preregistered`)
  is **not yet approved or built** (prerequisite P12). **APPROVED 2026-11-23 (Q2):** its leakage check may read the
  pinned run record's consumed training and validation IDs and normalised-text hashes, never their text; the
  consumed-record registry is the second layer.
- Model developers never see per-record labels or predictions of the fresh set before the result is recorded.
- Afterwards, the report gives IDs, counts and aggregates only.

**Why the set must remain untouched.** Every look at results, whether for a threshold, an epoch, a calibrator or a
choice between models, fits the model to that set, and the score stops being independent. It happened with
validation, which is why 0.9152 is optimistic, and it is why the protected set is now consumed.

## 7. Evaluation run and metrics

- **One run per set, one model.** Only the pre-registered primary candidate is scored, once on the primary set and,
  if one exists, once on the supplementary set afterwards (section 5). Neither set is ever used to choose between
  models, epochs, calibrators or thresholds.
- **Reported metrics (all mandatory):**
  - accuracy, with its Wilson 95% interval;
  - macro precision, macro recall, macro F1 and weighted F1;
  - per-class precision, recall, F1, support and predicted count;
  - the confusion matrix;
  - mixed analysis: mixed P/R/F1, the mixed row and column, and error rates by category (working criterion W3);
  - calibration, descriptive only (P-a is not a pass rule): ECE (10 bins), log loss, Brier, the reliability table,
    and accuracy by confidence band. No threshold is frozen in this cycle. Confidence is described as an
    "uncalibrated model score" (P-b);
  - neutral recall by sentence type, descriptive only (owner-approved 2026-11-26): for the neutral records of the
    primary set, report neutral recall (correct / total, with the Wilson 95% interval) and the subgroup record count
    for each of **factual statements**, **questions**, **requests**, and **other neutral comments** (where
    applicable), beside the overall neutral recall. Where a model error occurs, also report the label it received,
    per subgroup. Subgroup counts are always shown with the recall. Each neutral record belongs to exactly one
    subgroup. **Tagging procedure and sidecar (owner-approved 2026-11-26):**
    - **Where:** the tags are kept in the separate sidecar
      `docs/evaluation/templates/fresh_v1_en_400_sentence_type_sidecar_v1.csv`, never in the 29-column master template
      and never merged into the sentiment label. Only neutral records included in the frozen set get a row; there
      are no rows for non-neutral records or unselected candidates. The eight fields, in order, are `record_id`,
      `primary_annotator_ref`, `primary_annotator_tag`, `second_reviewer_ref`, `second_reviewer_tag`, `tag_outcome`,
      `final_tag` and `resolution_note`.
    - **Categories:** `factual_statement` (states information without expressing sentiment, asking a question, or
      requesting action); `question` (primarily seeks information or clarification); `request` (primarily asks
      someone to perform an action; "Can you send me the address?" is a request, not a question); `other_neutral`
      (a neutral comment that does not fit the other three).
    - **Procedure:** (1) the primary annotator, who is one of the two existing blind sentiment annotators, assigns
      exactly one tag to each such record, only after its sentiment label is final; (2) the second reviewer, who is
      the other of the two, independently assigns exactly one tag without seeing the primary annotator's tag or any
      model prediction; (3) the tags are compared only after both are submitted; (4) if they agree,
      `tag_outcome` is `agreed`, `final_tag` is the shared tag and `resolution_note` is blank; (5) if they disagree,
      the owner resolves it, sets `tag_outcome` to `owner_resolved`, enters the owner's decision in `final_tag` and
      records the resolution in `resolution_note`, which is then required; (6) the two `*_annotator_ref` fields
      show which existing annotator held each role.
    - **Before scoring:** The sidecar is finalized and its SHA-256 is recorded before any model scoring; the hash is
      subsequently stated in the evaluation report.
    - **Separation:** tags never influence record selection, addition, removal, relabelling or the adjudication of
      sentiment. This is not a pass/fail rule (§8);
  - inter-annotator agreement and the count of rejected records;
  - the data-use notice, plus the usage-terms line for each source (§4);
  - record counts per source decision record, and the independence claim: "independent of Centi development;
    pretraining exposure excluded by post dates" for the primary set, with the limitation that the 31 December 2018
    boundary is operational, not a proven exact pretraining cutoff (§2);
  - the code-version limitation disclosure (`xlmr_tv_v1_en_01_code_version_limitation.md` §2.5);
  - `metrics_reliable` and the sample warnings from `eval_set.py`.

## 8. Assessing the 0.90 target

**Rule (APPROVED 2026-11-23 as binding; `v1_en_p5_readiness_decisions.md` §1):** the candidate meets the criteria if, on the fresh
set, **accuracy ≥ 0.90** (W1), **recall ≥ 0.85 for every class** (W2), **mixed recall ≥ 0.85 and mixed precision
≥ 0.80** (W3), and the **CPU limits** hold (W5). These are point-estimate rules. Wilson 95% intervals for accuracy
and per-class recall are always reported beside them but are not pass/fail rules. Confidence (W4) and the mixed
breakdown (W6) are reported separately and are never claimed as passed without their own evidence. Only the
primary set decides these rules. A supplementary set (section 5) never does.

Because the set is balanced (100 per label), the result is **balanced-set accuracy**, not real-world accuracy. A
prevalence-weighted claim needs a separate representative-distribution evaluation (O2, **deferred** 2026-11-23: no
such claim is made in this cycle).

**Neutral sentence-type breakdown is descriptive only (owner-approved 2026-11-26).** The breakdown in §7 adds no
acceptance criterion. W1, W2, W3 and W5 and their thresholds are unchanged. In particular, the W2 neutral recall
floor (≥ 0.85) is still assessed on all neutral records together, not per subgroup, and no subgroup recall is a pass
or fail rule. Subgroups will be small (100 neutral records in total), so a subgroup recall is reported with its count
and interval and is not read as a stable estimate.

**What a 400-record set can show.**
- A model whose true accuracy is exactly 0.90 measures below 0.90 about 46% of the time.
- A model whose true accuracy is 0.92 measures below 0.90 about 6% of the time.
- A measured 0.90 at 400 records has an interval of about 0.867 to 0.926.

An interval lower bound as an additional rule (O1) was **decided against** on 2026-11-23: intervals are always
reported and are never pass/fail rules.

## 9. If the result is below 0.90, or a floor is missed

- **Outcome:** "TARGET NOT MET ON INDEPENDENT EVALUATION". The result is recorded as it is. No re-scoring, no removal
  of records, no change to the set.
- **The set is consumed for selection.** It is never used to tune, retrain, recalibrate or pick a replacement.
- **Any new candidate-selection cycle needs another fresh set** (a different model, a retrained XLM-R, another
  epoch or a new calibrator), built under this same protocol.
- **Error analysis** on the failed set is allowed only as aggregates, and only after the owner accepts that the set
  is then consumed.
- **Owner decisions after a miss:** accept a lower bar (this needs a new decision record), collect more training
  data, or try other models on validation only.

## 10. Mixed breakdown evaluation (separate; not part of this set)

- No extractor exists, and there are no human span annotations.
- Evaluating the breakdown needs gold portions (exact substrings and portion labels) marked by two annotators on
  mixed comments, with adjudication.
- That needs its own guide and worksheet, which do not exist yet.
- Its criteria are proposed in `v1_en_owner_acceptance_proposals.md` §6 D2.
- **Status: BLOCKED** until an extractor and an approved span-annotation procedure exist.

## 11. Prerequisites before a fresh set can be created (none are met today)

| # | Prerequisite | Who | Status |
|---|---|---|---|
| P1 | Working criteria W1–W8 set (2026-11-22); proposals P-a to P-f and open decisions O1–O6 decided | owner | W1–W8 COMPLETED for planning. **2026-11-23 (`v1_en_p5_readiness_decisions.md`):** W1–W3 and W5 binding; P-a (descriptive only), P-b, P-c, P-d, P-f, O1, O2, O3 and O4 decided. P-e, O5 and O6 still open |
| P2 | Each English source is approved in its own source decision record, giving the result `primary` or `supplementary only`. The record covers original provenance, AI exposure and contamination (usage terms are optional provenance, not an eligibility requirement, under the 2026-11-27 policy). The source is obtained by a permitted route (§2), with no automated collection by Centi's own website, backend or unattended systems (extraction personally operated by an individual collecting for the project is permitted under §2), and its distributor or supplier, acquisition date and SHA-256 are recorded | owner | BLOCKED (no source approved) |
| P3 | Withdrawn by `docs/decisions/permission_workflow_removal.md` (number kept for references) | — | NOT APPLICABLE |
| P4 | Two independent annotators (different people) and an adjudicator are available | owner | BLOCKED (not arranged) |
| P5 | The pre-registration file freezes the single primary candidate, any calibrator and threshold, and the rules, with hashes, **before** the set is frozen (section 6); this includes a production-provenance decision for XLM-R. That decision was made on 2026-11-23 (O4 split): XLM-R's evaluation identity and research-readiness checks (O4(a)) must pass before pre-registration; production provenance (O4(b)) gates production approval only. The file must also pin the SHA-256 of the scoring, preprocessing, tokenisation and metric code, including the loader and model wrapper (`docs/decisions/xlmr_tv_v1_en_01_code_version_limitation.md`). **2026-11-23:** the rules, the fixed code manifest with the commit SHA (Q1), the W5 method, "balanced-set accuracy", and "none" for calibrator, threshold and supplementary set are decided (`v1_en_p5_readiness_decisions.md`). P5 is dated after P11–P13 and before the freeze | owner + engineering | NOT ATTEMPTED (O4 decided; O4(a) PASSED 2026-11-23, `artifacts/evaluations/xlmr_tv_v1_en_01/o4a_readiness_20261123/05_record.md`; rules decided 2026-11-23; no pre-registration file exists). **2026-11-24 (owner decisions B3, B4):** P5's `set_id` is `centi_v1_en_independent_01` and the P5 file will be stored in `docs/decisions/`; O4(a) rerun against the current `scripts/classify_csv.py` (`06df0bfd…75b0`, changed in `83715a8` after the first run): **PASSED** 2026-11-24, `artifacts/evaluations/xlmr_tv_v1_en_01/o4a_readiness_20261124/05_record.md` (manifest SHA-256 `002146c2…0fbb`). Still no pre-registration file. **2026-11-26 (owner decision M1):** P5's `candidate` also pins `metadata_sha256` (baseline `8f8ac8cf…694c`, attestation §1; all five model files re-hashed and matched on 2026-11-26), which through the wrapper's own checks fixes `config.json`, `tokenizer.json` and `tokenizer_config.json` too (`v1_en_p12_scoring_route_decisions.md`, addendum 2026-11-26). Not committed. **2026-11-26 (correction):** M1 was committed in `f74cfab`; `3fd1d48` corrected the commit reference in the decision record. P5 remains NOT ATTEMPTED and is not authorized |
| P6 | An approved tool change lets `eval_set.py` freeze a whole disjoint batch as the evaluation set (section 5), with each contributing source's record ID, file SHA-256 and usage-terms line in the manifest. **It must also:** replace the training readiness check with an evaluation readiness check (400 and 100 per label, or a P-f decision); select by C1, C2 and D1–D3 using the staging order key; refuse records not dated 2019-01-01 or later; record P5's SHA-256; and add the D4 tests | owner approval, then engineering | **BUILT 2026-11-23** (`scripts/eval_set.py`, `scripts/eval_selection.py`; synthetic tests pass; not committed). ~~A record with an `unknown` post date pauses the prefix until rejected (P9 not authorised).~~ **Corrected 2026-11-23:** a record whose staged post date is `unknown`, partial or before 2019-01-01 is excluded from this cycle's primary set (checklist item 15) without pausing the prefix, listed in the manifest with reason `unknown_post_date` or `before_cutoff`; its master row and provenance are unchanged. A real freeze still needs P5, P7 and the active registry. Was BLOCKED (code change not authorised) |
| P7 | Privacy review, two-annotator labelling, adjudication and the duplicate screen are completed, and quotas are met (100 per label) | annotators, adjudicator, owner | NOT ATTEMPTED |
| P8 | An approved change that makes the annotation tools (`annotation.py`, `review_worksheet.py`, `second_review.py`, `adjudication.py`, `eval_set.py`) accept schema 3 for evaluation sources, plus a conversion between the master template v3 and schema 3 (checklist §4). It must keep `source_sentiment_label` out of every worksheet, never read it as a label, and refuse a source label found in `notes`, with tests proving this. Schema 2 behaviour is unchanged. Open design points are listed in the checklist §4. **2026-11-23:** the "source label in `notes`" rule must be detectable by a tool; its exact form is a P8 design point for owner approval (Q4). Privacy review keeps clearing `source_reference` (Q3). The scope includes every tool that checks schema 2 columns exactly, including `privacy_review`, `annotation_readiness.build_report` and `audit_cross_batch_duplicates.load_batch` | owner approval, then engineering | **BUILT 2026-11-23** (authorised and approved design, `v1_en_p8_p10_design_decisions.md` §1; synthetic tests pass; not committed). Was NOT AUTHORISED |
| P9 | An approved change lets the annotation check (`backend/app/services/annotation.py`, which today requires a valid `YYYY-MM-DD` `collection_date`) accept `unknown`, with its tests updated. Until then, any record with an unknown post date is blocked | owner approval, then engineering | BLOCKED (code change not authorised) |
| P10 | An approved staging step for each source format that writes schema 3: the source decision record ID, the three dates (allowing `unknown`), the source file hash, and any source label in `source_sentiment_label` only (never `notes`). It calls the consumed-record registry as `prepare_x_fresh_batch.py` does. The registry must be activated first (`docs/decisions/consumed_registry.md`); registry v1 is pinned and the guard is active (2026-11-25). **2026-11-23:** it also writes the collection-order key (D2). A consumed match refuses the whole source, with no override (Q5). **Design approved 2026-11-23** (order key and generic CSV step, `v1_en_p8_p10_design_decisions.md` §2) | owner approval, then engineering | **BUILT 2026-11-23** as `scripts/stage_eval_source.py` (synthetic tests pass; not committed). Running it on a real source stays BLOCKED (no source approved) |
| P11 | The consumed-record registry is tested (temp folders inside the project), its Phase 2 builder written and tested on synthetic data, and the owner attests the scope, builds, pins and activates it outside any AI session | owner, then engineering | Registry v1 built and verified by the owner (Step 5a passed), then pinned and activated on owner authorization (2026-11-25). Step 5 owner-run rebuild matched the registry SHA-256 `501943e79a03bef79943f539378f9f4de3d5b4404ed09a3e69f4237770e19ef5`. Step 7: pin and companion record committed in `ef908c2227315abc604151ca9fffea112250c75a`. Step 8 selected synthetic suite passed: 34 modules, 569 tests run, 567 passed, 2 skipped, 0 failures, 0 errors; this was not the full repository suite. Details: `docs/decisions/consumed_registry.md` |
| P12 | An approved scoring route for the pre-registered candidate, plus the metric additions (Wilson intervals, calibration metrics, rule verdicts, per-source counts) and a W5 benchmark script | owner approval, then engineering | **BUILT 2026-11-23** (design approved, `v1_en_p12_scoring_route_decisions.md`; `scripts/preregistered_route.py`, `eval_pipeline.py evaluate-preregistered`; synthetic tests pass; not committed). ~~**Open:** the pinned run record names no normaliser; the route takes it from P5 (owner decision pending).~~ **Corrected 2026-11-23:** the route now refuses any run record that does not itself name `normalise_for_duplicates` (P12 decision 4, as approved), so the current pinned run record, which names none and is not edited, cannot pass step 7: a real run needs a new pinned run record (owner decision). The loaded-project-modules tripwire (design step 4) is now implemented and re-run after the load. Cannot pass its code check until P13. Was NOT AUTHORISED (route design PROPOSED). **2026-11-24 (owner decision B2):** step 4 no longer requires `HEAD` to equal P5's commit; it requires that commit to be an ancestor of `HEAD`, with every pinned file unchanged (the file-hash and `git status` checks are kept). This replaces design decision E's `git rev-parse HEAD` comparison; `v1_en_p12_scoring_route_decisions.md` is not edited. Implemented in `scripts/preregistered_route.py` with synthetic tests (including a real temporary Git repository); not committed. **2026-11-26 (correction):** the route and `eval_pipeline.py evaluate-preregistered` were committed in `83715a8` (2026-11-23), with the W5 check added in `846b2eb` (both covered by B5), and the B2 change was committed in `4a22958` (2026-11-24). The earlier "not committed" notes describe the state on those dates |
| P13 | All code to be pinned in P5 is reviewed and committed | owner approval | NOT ATTEMPTED. **2026-11-24 (owner decision B5):** the owner confirms that the P13 code committed up to `153fe070d819f2c4c26b5a699167e3e7963145ff` was reviewed. **Not yet complete:** the B2 route change (P12 row, not committed on 2026-11-24) is a later change to pinned code and still needs owner review and commit before P5. **2026-11-26:** the registry activation (P11) was committed as `ef908c2227315abc604151ca9fffea112250c75a`, and the owner confirms they completed the P13 review of that commit. P5 is not authorized. **2026-11-26:** the M1 route change (`scripts/preregistered_route.py`, not committed) is a later change to pinned code and needs owner review and commit before P5. **2026-11-26 (correction):** the B2 change was committed in `4a22958` and the M1 change in `f74cfab`; `3fd1d48` corrected the commit reference in the decision record. **2026-11-26 (owner review):** the owner recorded a P13 review of `4a22958`, `0ebe987`, `049cf7d`, `d7781ce` and `f74cfab`, together with documentation commit `3fd1d48`, with the limitations stated there (`v1_en_p12_scoring_route_decisions.md`, addendum 2026-11-26 "P13 owner review"). That review does not authorize P5, training or any push. P5 is not authorized |

**Planned order (corrected 2026-11-23, `v1_en_p5_readiness_decisions.md` §5).** P5 pins the code, so every change to
pinned code comes before it:
1. owner decisions (P1, done for the items above);
2. P11 (registry tests, builder, owner activation);
3. P8, P10, P6, P12, and P9 only if a source needs it, each separately authorised;
4. P13 (review and commit);
5. P5 drafted with the code manifest and commit SHA, the W5 benchmark run, then P5 dated;
6. P2, P4, staging and duplicate screen, privacy review, annotation and adjudication (P7). These may run before or
   after step 5 with the committed tools, but P5 must be dated before the freeze;
7. kappa check (P-c) → quota selection (C1) → freeze (records P5's SHA-256) → verify → sentence-type tagging of the frozen set's neutral records (primary
   tag, blind second tag, owner resolution) → sidecar finalization (§7) → only then one evaluation of the primary
   candidate → registration of the set in the consumed-record registry, with its redaction log → report. The sidecar
   is finalized and its SHA-256 is recorded before any model scoring; the hash is subsequently stated in the
   evaluation report.
The step-by-step checklist is `v1_en_dataset_readiness_checklist.md`.
