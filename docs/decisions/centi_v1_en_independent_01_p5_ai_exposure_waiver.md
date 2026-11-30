# Deviation record: AI-exposure waiver for P5 set `centi_v1_en_independent_01`

**Date:** 2026-11-27. This record was written on that date. It records an approval the owner gave earlier the same
day. It does not backdate any approval or other record.
**Authority:** the project owner's explicit approval of 2026-11-27 of the P5 AI-exposure waiver, and their approval
the same day to document it as a protocol deviation with the original preregistration and its SHA-256 unchanged. An
AI coding assistant wrote this record from those instructions. It is not a signature.
**Scope:** the independent English evaluation set `centi_v1_en_independent_01` (the P5 set) only. Training rules,
other evaluation sets and the general policy in the [sources revision](v1_en_evaluation_sources_revision.md) are
unchanged.
**Status:** **APPROVED** protocol deviation (2026-11-27). **No source, dataset or record is approved by this record.**
Each source still needs its own source decision record and owner sign-off
([template](../evaluation/templates/source_decision_record_template.md) §9).

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

## 1. What is preserved

- The P5 file [`centi_v1_en_independent_01_p5_preregistration.json`](centi_v1_en_independent_01_p5_preregistration.json)
  is not changed. Its SHA-256 was checked on 2026-11-27 before this record was written and is still
  `abacfe5e6afa9a6cc1dc2b5a189bf75740ca725c92ba78a9011d496d22a478a7`. P5 pins no source-eligibility document, so
  this record does not change any P5 value.
- The protocol, the sources revision decisions 1–12 (including decision 9), its Kaggle amendment and the source
  decision record template are not rewritten. Their wording stays as approved. For this set only, §2 below takes
  precedence over it.
- The consumed-record registry and its pin are unchanged.

## 2. The waiver

1. **The no-AI-exposure requirement is waived for this P5 set.** For `centi_v1_en_independent_01` only, a record is
   not ineligible merely because its text is known to have been sent, before this record was written, to an AI model
   or an external service (sources revision decision 9; template §5, "`yes` (those records are ineligible)").
2. **This is a documented protocol deviation.** It is not an amendment of decision 9, which still governs every other
   set.
3. **The original preregistration is unchanged** (§1).
4. **No further review text may be sent to Claude or to any other AI model or external service**, by the project, the
   owner or anyone working for the project, for any purpose, including inspection, filtering, labelling, checking or
   reporting. CLAUDE.md §10 also continues to apply in full. This record does not decide whether text sent in breach of
   this prohibition stays eligible; that is for the owner.

## 3. What the waiver is not

- **It does not hide exposure.** Each source decision record still fills in template §5 accurately (`yes`, `no` or
  `unknown`, with the evidence) and, where exposure is `yes` or `unknown`, cites this record.
- **It does not approve any source.** In particular it removes only the decision 9 bar for XPS412 under this set. It
  does not resolve that source's conflicting provenance accounts, its missing source decision record, usage-terms
  assessment or any other requirement.
- **Nothing else is relaxed.** Records that are AI-generated, templated, translated, rewritten or reconstructed stay
  excluded (decisions 3 and 10). The pretraining rule holds (decision 11). The privacy review, two annotators and
  adjudication, label isolation, the duplicate and near-duplicate screen, the consumed-record registry, the freeze and
  the pre-registration rules are unchanged (decision 12). Records already consumed, including the exposed
  `fresh_v1_en_400` records, are not made eligible by this record.
- **It is not extended** to any other set, to training, or to any later version of this set.

## 4. Disclosure

Every report on this set states, in substance:
*"The no-AI-exposure requirement was waived for this set (deviation record of 2026-11-27); some evaluation text may
have been sent to an AI model or external service before evaluation."* This is in addition to the fixed notice, the
per-source usage-terms line and the disclosure in the source-eligibility deviation record.

## 5. Related record

The two source-eligibility relaxations approved the same day (provider licence, undocumented collection method) are
recorded separately in
[centi_v1_en_independent_01_p5_source_eligibility_deviation.md](centi_v1_en_independent_01_p5_source_eligibility_deviation.md).
That record's §5, which noted that no waiver record existed, now points here.
