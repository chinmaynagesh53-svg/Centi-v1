# Decision: sources for the independent English evaluation set

**Date:** 2026-11-23.
**Authority:** the project owner's written approval of 2026-11-23 of the proposed protocol revision, and their
answers the same day to four follow-up questions (date fields, usage-terms test, which sources need terms, and the
disclosure line). An AI coding assistant wrote this record from those instructions. It is not a signature.
**Scope:** sources for the independent English evaluation set only
([protocol](../evaluation/v1_en_fresh_independent_evaluation_protocol.md) §2). **Training rules are unchanged**
([annotation_workflow.md](../annotation_workflow.md) §4 still governs training collection).
**Status:** **APPROVED** policy decision (2026-11-23), with the corrections listed at the end, also approved on
2026-11-23. **No source, dataset or record is approved by this record**, and no engineering step (P6, P8, P9, P10)
is authorised. Each source needs its
own source decision record ([template](../evaluation/templates/source_decision_record_template.md)). The evaluation
process stays blocked by the prerequisites in protocol §11.

## Decisions

1. **No collection-date restriction.** Comments may have been written, collected or published before or after the
   protocol was approved. The rule "collected after this plan is approved" is removed.
2. **How the project may obtain a source (acquisition).**
   - A bulk file supplied by the owner or by any other person.
   - A published dataset, obtained from its original distributor.
3. **What stays prohibited.**
   - Automated scraping, crawling or harvesting by Centi's own website, backend or unattended systems, whatever the
     tool is called. Automated extraction personally operated by an individual collecting data for the project is
     permitted, subject to source approval and provenance (decisions 6 and 7).
   - Copies of a published dataset from anywhere other than its original distributor.
   - AI-generated, templated, translated or rewritten comments, and synthetic records.
4. **Original crawling.** A published dataset stays acceptable when its original researchers collected it by
   crawling, provided that method is documented. This exception covers published datasets only. Comments in an
   unpublished file that were gathered with automated tools stay not acceptable, unless the extraction was
   personally operated by an individual collecting for the project, as permitted under decision 3.
5. **Dates.** Three dates are kept separately, and `unknown` is allowed where the source doesn't document them.
   Dates are never estimated or invented.
   - `collection_date` holds the **post date** (when the comment was written or posted), as before.
   - `original_collection_date` is when the original collector gathered it.
   - `acquisition_date` is when the project received the file. It is always known.

   The backend check does not yet accept `unknown` in `collection_date`. This is protocol prerequisite P9.
6. **Provenance at two levels.** Every source has a source decision record. Every record carries record-level
   provenance (protocol §2).
7. **Usage terms are an eligibility requirement for every source.** This includes uploads by the owner or by
   anyone else, because the comments were written by other people somewhere.
   - The applicable terms must be identified and recorded in the source decision record. These are the original
     platform's terms where known, the distributor's licence or terms for a published dataset, and the supplier's
     account of how they obtained the file.
   - The owner records a written assessment of whether non-commercial evaluation use is consistent with those terms.
   - If the terms can't be identified, or the owner judges the use inconsistent with them, the source is ineligible.
     (Corrected 2026-11-23: an assessment of `cannot assess` is also ineligible, until a revised assessment
     resolves it.)
   - Recording terms, or the owner's assessment, is **never** a claim of permission.
8. **Disclosure.** The fixed notice stays unchanged in every output: *"permission not obtained; used under the
   project owner's accepted risk for non-commercial education."* Outputs built on an evaluation source add one line
   per source: *"Usage terms recorded in <source record ID>; this is not a claim of permission."*
9. **AI-exposed text is excluded.** A record is ineligible if its text is known to have been sent at any time, by the
   project, the owner or the supplier, to an AI model or an external service.
10. **Reconstructed reviews are excluded.** A record must be one complete comment exactly as the source distributes
    it. Text rebuilt by joining sentences, fragments or tokens, or by guessing review boundaries, is ineligible.
11. **Uncertain pretraining exposure means supplementary only.** A source counts towards the primary set (and the
    W1–W3 rules) only if its source decision record shows that exposure during the base model's pretraining is
    excluded. Otherwise its records may only form a separate supplementary set. A supplementary set:
    - never fills the primary set's quotas;
    - is never used to decide the 0.90 target;
    - is never used to choose a model, epoch, calibrator or threshold.
12. **Safeguards unchanged:**
    - privacy review;
    - two independent annotators and adjudication;
    - label isolation, with source labels never shown to annotators;
    - the duplicate and near-duplicate screen;
    - the consumed-record registry;
    - the freeze and pre-registration rules.

## Reconciliation with §10 of the development instructions and the permission-removal record

[permission_workflow_removal.md](permission_workflow_removal.md) says no permission status, verification, approval or
eligibility check is a condition of evaluation. Decision 7 creates a **narrow, documented exception** to that, for
evaluation sources only:

- It is a documentation requirement, kept in source decision records. It is **not** a per-record field, a permission
  status, a register or a tool check. Schema `centi-annotation/2` is unchanged and no tool reads it. The per-record
  `source_decision_record_id` (master template v3, schema 3) is a provenance link to the source decision record. It
  holds no terms or assessment, no tool reads either through it, and it is not a substitute for a permission field.
- It grants nothing and reinterprets no past record as permitted.
- Training, annotation and export of other project data are unaffected.

Section 10 of the project's development instructions (not included in this publication) is amended to state this exception. The permission-removal record and M18 are kept unedited as history.
This record supersedes them only on the point above, and only for evaluation sources. M18's "Sources and licences"
requirement (verify licence and original provenance before a public dataset is used) is kept, and is carried out
through the source decision record.

## Documents changed by this decision

- Section 10 of the project's development instructions (not included in this publication): the exception and the extra disclosure line.
- [Evaluation protocol](../evaluation/v1_en_fresh_independent_evaluation_protocol.md): §1, §2, §3, §4, §5, §7, §8 and
  §11.
- [Readiness checklist](../evaluation/v1_en_dataset_readiness_checklist.md): items 1, 2, 4, 8 and 11, new items 15
  and 16, the template and the field definitions.
- [annotation_workflow.md](../annotation_workflow.md) §4: a pointer for evaluation sources only.
- New: [source decision record template](../evaluation/templates/source_decision_record_template.md) and master
  template [fresh_v1_en_400_template_v3.csv](../evaluation/templates/fresh_v1_en_400_template_v3.csv). Template v2 is
  kept unchanged as history.
- Corrections (same day): the documents above, plus the
  [annotation guide](../evaluation/v1_en_annotation_guide.md), the
  [adjudication guide](../evaluation/v1_en_adjudication_guide.md) and the new blank schema 3 template
  [annotation_schema3_template.csv](../evaluation/templates/annotation_schema3_template.csv). Master template v3 gains
  `source_sentiment_label` (29 columns).

## Corrections after the final review (approved 2026-11-23)

The owner approved four choices and the correction of every confirmed problem from the final consistency review.
Earlier wording is kept in `artifacts/backups/evaluation_sources_revision_20261123/` (local, not committed).

1. **Source labels** go only in a dedicated `source_sentiment_label` column (master template v3 and schema 3). They
   are never in `notes`, never in any annotator or adjudicator worksheet, never ground truth, and never used for
   selection or quotas. This replaces the earlier wording "stays in `notes`".
2. **Schema 3.** `centi-annotation/3` (schema 2 plus `source_decision_record_id`, `original_collection_date`,
   `acquisition_date` and `source_sentiment_label`) is the tool working file for evaluation sources only. Schema 2
   is unchanged for everything else. Schema 3 is a definition and a blank template only. No tool reads it until P8
   is approved and built (definition: [checklist](../evaluation/v1_en_dataset_readiness_checklist.md) §4).
3. **`cannot assess`** makes a source ineligible until a revised assessment resolves it (decision 7).
4. **Backups.** The four exact pre-revision copies are kept in the backup folder above. The annotation guide had no
   backup; its earlier wording is reconstructed there from the session log, labelled as a reconstruction.
5. **Consistency fixes:**
   - A documented original collection *period* goes in `provenance_notes`, and the date field is `unknown`.
   - A manifest records every contributing source's record ID, file SHA-256 and usage-terms line.
   - Each set (primary and supplementary) is evaluated once.
   - The prohibition reads "by or for the project" everywhere. (Amended 2026-11-24: the prohibition now covers
     Centi's own website, backend or unattended systems; extraction personally operated by an individual collecting
     for the project is permitted, subject to source approval and provenance. See decision 3.)
   - Privacy review is complete before any annotator sees a record.
   - The per-source disclosure line is written by hand into reports, and by the P6 freeze change into manifests.
   - The duplicate screen covers all evaluation sources and both sets.
   - The approved parts of the protocol are marked approved.

## Not decided here

- Whether the other candidate sources (the dataset referred to as 393 records, or the Hu–Liu corpus) are eligible.
  Each needs its own source decision record and owner approval.
- Formal approval of the 412-row `X product and service reviews with sentiment labels - Reviews.csv` (XPS412). The
  owner personally operated the extraction tool to collect the Twitter data (owner confirmation, 2026-11-24). This
  acquisition method is approved in principle under decision 3, and the owner has accepted the source as eligible in
  principle. Its formal source decision record, usage-terms assessment, record-level provenance and every other
  protocol safeguard remain outstanding. No independent evaluation has been performed.
- The previously exposed `fresh_v1_en_400` incident, which is handled separately.
- The P8 design points listed in the checklist §4 (mapping review columns back to the master file, where
  `collection_method` comes from, and how tools tell schema 2 from schema 3).

---

*Publication note:* in this published copy, references to the project's internal development instructions, which are not included in this publication, have been reworded, and some citations of them removed. These edits do not change any decision, date, status or authority recorded here. Where this record says that a record or section is kept unedited or unchanged, it refers to the project's internal records, not to these publication edits.
