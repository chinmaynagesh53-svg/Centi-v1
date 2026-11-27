# Decision: dataset permission, licensing and redistribution rights are not eligibility gates

- **Date:** 2026-11-27. This record was written on that date. It does not backdate any decision.
- **Authority:** the project owner's standing, project-wide policy decision of 2026-11-27 (written instruction). An
  AI coding assistant wrote this record on that instruction. It is not a signature.
- **Status:** **ACTIVE. Project-wide and permanent.** It is not a one-source or one-set exception.
- **Scope:** every Centi dataset: existing ones, the current P5 Apple App Store source, and all future datasets and
  evaluation sets. It covers acquisition, screening, staging, annotation, evaluation and project completion.

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

## 1. Policy

1. Dataset permission, licence verification, copyright clearance and redistribution permission are **not**
   eligibility requirements for any Centi dataset or evaluation source.
2. Unresolved permission, licensing, copyright or usage-terms questions do **not** block acquisition, screening,
   staging, privacy review, annotation, evaluation or project completion.
3. No owner assessment or approval of these matters is required, either per source or at any recurring point. The
   usage-terms assessment (`consistent` / `inconsistent` / `cannot assess`) is withdrawn as an eligibility test.
4. A source's usage terms, licence and the supplier's account of them **may** still be recorded as provenance where
   known. Recording them is optional and informational. `not recorded` is an acceptable value. Recording them is
   never an assessment, never affects eligibility, and is never a claim of permission.
5. The policy applies to all datasets in the same way.

## 2. What this decision does not do

- **It grants nothing.** It does not claim that any dataset is legally cleared, licensed, permitted or freely
  redistributable. The project simply no longer uses those matters as internal eligibility gates.
- **The disclosure is unchanged.** CLAUDE.md §10's fixed notice still goes in every output that uses project data.
  The per-source line *"Usage terms recorded in <source record ID>; this is not a claim of permission."* stays
  wherever the tools print it or a report already uses it.
- **The no-redistribution rule is unchanged.** Do not redistribute the data or models trained on it (CLAUDE.md §10).
  This is a usage restriction, not an eligibility gate.
- **Owner approval of a source on its other criteria is unchanged.** The source decision record's final decision
  (template §9) still covers provenance, AI exposure, dates, contamination and the other rules. Only the
  terms-and-permission part is removed from it.
- **No code changes.** No tool ever read terms or an assessment (CLAUDE.md §10), so no script, test, pinned code or
  registry is affected.

## 3. Safeguards kept, unchanged

- Provenance and source identification, including the acquisition-route rules (protocol §2). Centi's own
  systems must not scrape, and published datasets come from their original distributor or an eligible Kaggle
  upload. These are provenance rules, and this decision does not change them.
- Data integrity and hash verification (source file SHA-256 on arrival, pins, the consumed-record registry).
- Exact, normalised and near-duplicate screening.
- Language and date eligibility rules, including the pretraining-cutoff rule for the primary set.
- Privacy review before annotation.
- AI-exposure restrictions: AI-generated, rewritten or reconstructed text, and text known to have been sent to an
  AI model or external service, stay ineligible.
- Annotation quality: two independent blind annotators, adjudication and label isolation, plus independent
  evaluation, the freeze and the pre-registration rules.

## 4. Historical records superseded on this point only (not edited)

These records keep their wording and hashes as history. On permission, licensing, redistribution rights and
usage-terms eligibility, this record takes precedence over them:

- [v1_en_evaluation_sources_revision.md](v1_en_evaluation_sources_revision.md):
  - decision 7 (usage terms as an eligibility requirement), with its 2026-11-23 `cannot assess` correction;
  - the matching part of its CLAUDE.md §10 reconciliation;
  - its 2026-11-27 Kaggle amendment, item 2's last bullet (evidence of the uploader's right to redistribute) and
    item 3 (owner's assessment still required).

  The amendment's other Kaggle provenance items (original creator, uploader, version and the uploader's own
  source) are kept.
- [m18_data_strategy_decisions.md](m18_data_strategy_decisions.md) "Sources and licences": the licence-verification
  step before use. Verifying the original data's provenance is kept.
- [centi_v1_en_independent_01_p5_source_eligibility_deviation.md](centi_v1_en_independent_01_p5_source_eligibility_deviation.md):
  - relaxation 1 (a provider's licence is enough) no longer needs to be a deviation;
  - §3's "owner's written usage-terms assessment is still required" no longer applies.

  Its relaxation 2 (undocumented collection method) and everything else stand.
- The Apple App Store P5 historical evidence:
  - the owner's clarification (`p5_apple_source_clarification_2026-11-27.txt`, SHA-256 `400c01b7…6325377`), §4–5,
    only as far as its "NOT APPROVED" disposition rests on the terms issue;
  - the [screening record](centi_v1_en_independent_01_p5_apple_app_store_screening.md), open item 1.

  The date point in both is handled by D3 of the Apple source decision record.
- [permission_workflow_removal.md](permission_workflow_removal.md) already removed permission as a workflow feature.
  This record extends it to evaluation sources, removing the exception that the sources revision had added.

## 5. Active documents updated on 2026-11-27 to match

- `CLAUDE.md` §10.
- `docs/evaluation/v1_en_fresh_independent_evaluation_protocol.md`, §1 related documents, §2 and §11 P2.
- `docs/evaluation/templates/source_decision_record_template.md`, §1 and §3.
- `docs/evaluation/v1_en_dataset_readiness_checklist.md`, item 1.
- `docs/evaluation/v1_en_annotation_guide.md`, header.
- `docs/annotation_workflow.md` §4 (training sources).
- `docs/decisions/centi_v1_en_independent_01_p5_apple_app_store_source_decision.md`, §3 and §9.

## 6. Application to P5 set `centi_v1_en_independent_01`

- **Preregistration unchanged.** `docs/decisions/centi_v1_en_independent_01_p5_preregistration.json`, SHA-256
  `abacfe5e6afa9a6cc1dc2b5a189bf75740ca725c92ba78a9011d496d22a478a7`, contains no permission, licence,
  redistribution or usage-terms rule and pins no source-eligibility document. Nothing in it is superseded.
- **Consumed registry unchanged.** Identity `501943e79a03bef79943f539378f9f4de3d5b4404ed09a3e69f4237770e19ef5`;
  pin unchanged.
- **Apple App Store source.**
  - No usage-terms assessment value or deviation is needed before the final source decision.
  - The unresolved Apple Media Services Terms question, and the fact that only the India terms were reviewed, no
    longer block eligibility.
  - D2 stays on record as the owner's position. Its no-redistribution condition continues under the project-wide
    rule.
  - Every other gate in that record is unchanged.
- **Every other P5 source.** This includes the Play Market and any Kaggle-hosted source. Neither redistribution
  evidence nor a terms assessment is required.
- **Unchanged for P5:**
  - the final source approval (template §9) on the remaining criteria;
  - privacy review;
  - the held items;
  - staging;
  - two-annotator labelling;
  - the freeze.
