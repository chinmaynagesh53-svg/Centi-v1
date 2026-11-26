# Decision: permission is no longer an active workflow feature

**Permission is no longer an active workflow feature of Centi V1.** No permission status, verification, approval or eligibility check is a condition of development, annotation, export, freezing, training or evaluation.

**Date:** 2026-11-22.
**Authority:** the project owner's written implementation instruction of 2026-11-22, which "explicitly authorizes removing the permission field and permission-based eligibility feature from the active Centi V1 project". The owner confirmed the decision in a second written instruction the same day, which also directed the change to §10 of the project's development instructions (not included in this publication). An AI coding assistant wrote this record from those instructions. It is not a signature.
**Supersedes, for the active workflow only:**
- the permission rule previously in §10 of those instructions;
- the per-record field, register, gate, revocation steps and tool behaviour in [permission_owner_accepted_risk.md](permission_owner_accepted_risk.md);
- the permission prerequisites in [D8](d8_v1_english_only_readiness.md), [M18](m18_data_strategy_decisions.md), [the acceptance target](v1_en_acceptance_target.md) and [the acceptance proposals](v1_en_owner_acceptance_proposals.md).

Those records are kept unedited as history.

## What changed

1. Active annotation files use schema `centi-annotation/2`: 17 columns, with no permission field and no replacement for it. The template is [annotation_template_v2.csv](../templates/annotation_template_v2.csv).
2. A record is eligible when it is independently verified (two annotators) and passes every other check.
3. No tool reads the permission register. No importer writes a permission value.
4. New dataset manifests and frozen sets use format 2.
5. Section 10 of the project's development instructions no longer treats permission as a prerequisite for project work.

## What this does not do

- **It grants nothing.** No permission, licence or redistribution right is created, and no past record is reinterpreted as permitted.
- **It does not lift the disclosure.** Section 10 of the development instructions keeps it as a statement of fact about the data, not as a condition. Outputs carry one fixed sentence (`DATA_USE_NOTICE`), which is not a record field and is never validated. For project data collected so far: *permission not obtained; used under the project owner's accepted risk for non-commercial education.* Do not redistribute the data or models trained on it.
- **It relaxes no other safeguard:** privacy, provenance, duplicates, two annotators, adjudication and leakage checks are unchanged.

## Historical evidence

The register, schema 1 data files, format 1 manifests, split files, reports, checkpoints, provenance records, logs and the retrospective attestation stay as they are.

- Schema 1 files are never a source of eligibility. Only read-only checks still accept them: duplicate screens, the provenance trace and worksheet comparison.
- Schema 1 files are not converted automatically. A new schema 2 copy is a separate, owner-authorised data step. After conversion, nothing distinguishes records that were `denied`, `pending`, `unknown` or withdrawn, so the owner must first decide which of them to leave out.
- Format 1 dataset manifests can still be verified by file hash and named as a previous version.
- `docs/templates/annotation_template.csv`, `docs/evaluation/templates/fresh_v1_en_400_template.csv`, `docs/twx384_review_procedure.md` and `docs/english_dataset_readiness.md` describe the historical workflow.

## The consumed test set

`eval_v1_en_01` stays consumed:

- format 1 frozen sets cannot be verified, evaluated or compared by the active tools;
- every record of every consumed dataset is excluded from new datasets and evaluations, matched by ID, exact text or normalized text, and a match refuses the whole input. Registry v1 is pinned and the guard is active (2026-11-25): see [consumed_registry.md](consumed_registry.md).

`train-validate` cannot use the pinned historical split: it is temporarily blocked, along with the other training commands and both model classes' `train()` methods, until consumed evaluation records can be reliably excluded. This does not make a fresh independent evaluation set available. None is available.

## Withdrawing a record

Set `review_status` to `rejected` in a new numbered working copy. It is then ineligible, and any frozen set containing it fails `verify --working`.

---

*Publication note:* in this published copy, references to the project's internal development instructions, which are not included in this publication, have been reworded, and some citations of them removed. These edits do not change any decision, date, status or authority recorded here. Where this record says that a record or section is kept unedited or unchanged, it refers to the project's internal records, not to these publication edits.
