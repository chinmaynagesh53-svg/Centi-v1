# Deviation record: source-eligibility relaxations for P5 set `centi_v1_en_independent_01`

**Date:** 2026-11-27. This record was written on that date. It does not backdate any approval or other record.
**Authority:** the project owner's explicit approval of 2026-11-27, given in the Claude Code session, of the two
relaxations below. An AI coding assistant wrote this record from those instructions. It is not a signature.
**Scope:** sources for the independent English evaluation set `centi_v1_en_independent_01` only (the P5 set).
Training rules, other evaluation sets and the general policy in the
[sources revision](v1_en_evaluation_sources_revision.md) are unchanged.
**Status:** **APPROVED** protocol deviation (2026-11-27). **No source, dataset or record is approved by this record.**
Each source still needs its own source decision record and owner sign-off
([template](../evaluation/templates/source_decision_record_template.md) §9).

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

## 1. What is preserved

- The P5 file [`centi_v1_en_independent_01_p5_preregistration.json`](centi_v1_en_independent_01_p5_preregistration.json)
  is not changed. Its SHA-256 was checked on 2026-11-27 before this record was written and is still
  `abacfe5e6afa9a6cc1dc2b5a189bf75740ca725c92ba78a9011d496d22a478a7`. P5 pins the model, code, libraries, rules
  and W5 evidence. It pins no source-eligibility document, so this record does not change any P5 value.
- The [protocol](../evaluation/v1_en_fresh_independent_evaluation_protocol.md), the sources revision decisions
  1–12, its 2026-11-27 Kaggle amendment and the source decision record template are not rewritten. Their wording
  stays as approved. For this set only, the two points below take precedence over it.
- The consumed-record registry and its pin are unchanged.

## 2. The two relaxations

1. **A dataset provider's stated licence is enough for eligibility.** For this set, the licence or terms stated by
   the dataset provider (for a Kaggle-hosted dataset, the licence shown on the dataset page) are accepted as enough
   for research and evaluation eligibility. This holds even when the original authors of the third-party text
   (for example review writers) have not been shown to have given permission, and when the provider documents no
   authority to redistribute that text.
   - This relaxes the redistribution-evidence item of the Kaggle amendment (item 2, last bullet) and the matching
     template §1 row. The source decision record still records what the provider says. Where no authority is
     documented, it says so in those words, and cites this record.
2. **An undocumented original collection method is accepted.** For this set, a dataset may be accepted even when
   its original collection method is undocumented, including an undocumented crawl or scrape by the dataset
   provider.
   - This relaxes decision 4, protocol §2 ("a published dataset whose original researchers documented their
     crawl") and the template §2 row "Automated collection by others". The source decision record writes
     `undocumented` in that row and cites this record.

## 3. What these relaxations are not

- **They are accepted limitations, not findings.** They do not establish any legal right to use or redistribute
  the text, and they do not reinterpret any source as permitted. Recording a provider's licence is **never** a
  claim of permission (decision 7 and Kaggle amendment item 3).
- **The owner's written usage-terms assessment (decision 7) is still required** for every source. A `cannot assess`
  or `inconsistent` assessment still makes a source ineligible.
- **Unknown values stay `unknown`.** Collection dates, periods, tools and selection rules that the provider does not
  document are recorded as `unknown`. They are never estimated or invented (decision 5).
- **Nothing else is relaxed:**
  - Centi's own systems must not scrape (decision 3).
  - Records that are AI-generated, rewritten or reconstructed are excluded (decisions 3 and 10).
  - Text known to have been sent to an AI is excluded (decision 9), except as waived for this set by the separate
    AI-exposure waiver (§5).
  - The pretraining rule holds: primary only with documented post dates after 2018-12-31 (decision 11).
  - The privacy review, two annotators and adjudication, label isolation and the duplicate and near-duplicate
    screen are unchanged.
  - So are the consumed-record registry, the freeze and the pre-registration rules (decision 12).
- **Kaggle only:** other mirrors and aggregators stay prohibited (Kaggle amendment item 1).

### Later policy clarification — 2026-11-30

The usage-terms assessment requirement described in §3 was superseded on 2026-11-27 by the project-wide policy recorded in §4 of `dataset_permission_not_eligibility_gate.md`.

Accordingly, the first relaxation described in this deviation is no longer needed as a separate eligibility deviation. The historical approval and original wording above remain unchanged. This clarification does not alter the second relaxation or expand the scope of the original owner approval.

## 4. Disclosure

Every report on this set states, in substance: *"Source eligibility for this set relied on the dataset provider's
stated licence without established permission from the original authors, and accepted an undocumented original
collection method (deviation record of 2026-11-27)."* This is in addition to the fixed notice and the per-source
line *"Usage terms recorded in <source record ID>; this is not a claim of permission."*

## 5. Related approval recorded separately

The owner has stated that an AI-exposure waiver approved earlier on 2026-11-27 stays in force. No project record of
that waiver's wording or scope existed when this record was written, and this record does not define or extend it.
(Added 2026-11-27: the waiver is now recorded in
[centi_v1_en_independent_01_p5_ai_exposure_waiver.md](centi_v1_en_independent_01_p5_ai_exposure_waiver.md).)
