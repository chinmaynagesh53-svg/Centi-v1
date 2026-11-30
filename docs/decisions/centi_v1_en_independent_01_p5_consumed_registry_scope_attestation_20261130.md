# Decision and attestation (APPROVED 2026-11-30): P5 consumed-registry scope for set `centi_v1_en_independent_01`

**Record ID:** `centi_v1_en_independent_01_p5_consumed_registry_scope_attestation_20261130`
**Date:** 2026-11-30. This record was written on that date. It does not backdate any approval or other record.
**Authority:** the project owner's explicit approval of 2026-11-30, given in the Claude Code session, of the
registration scope recorded in §2 and of this attestation. An AI coding assistant wrote this record from that
instruction and from the governing records named below, read read-only. It is not a signature; the owner's sign-off
is in §8.
**Status:** **APPROVED** owner decision and P5-specific Phase 2 step-1 scope attestation (2026-11-30). It is not a
proposal. It authorises no step after step 1 (§6).

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education." The data, and models trained on it, must not be redistributed.
> Usage terms recorded in SDR-centi-v1-apple-app-store-20261127; this is not a claim of permission.

Listing a file here is not permission, licensing or a statement that its data is permitted, and registration is not a
permission state ([`consumed_registry_inventory_decisions.md`](consumed_registry_inventory_decisions.md) §4, §8).

## 1. Purpose and relationship to other records

- Phase 2 step 1 ([`consumed_registry.md`](consumed_registry.md), "Phase 2") requires the owner to record the sources,
  their expected counts and an attestation that the list is complete. This record does that **for the P5 evaluation
  set only**, for a future registry version that adds it.
- It is a **P5-specific inventory and scope attestation**. It does not replace, amend or reopen the project-wide
  Phase 2 step-1 attestation
  ([`consumed_registry_phase2_step1_attestation.md`](consumed_registry_phase2_step1_attestation.md)) or the v1
  inventory it adopts. Those records, registry v1 and its pin stay as they are.
- Inventory decisions **ID1–ID5 remain in force** and are not amended by this record. Registry owner decisions 1–9
  apply unchanged, except for the decision 7 timing exception for this one set (below).
- **Timing exception preserved.** Registration of this set may begin after its single primary-candidate evaluation,
  under the owner-approved Option A in
  [`centi_v1_en_independent_01_p5_registration_timing_proposal_20261130_DRAFT.md`](centi_v1_en_independent_01_p5_registration_timing_proposal_20261130_DRAFT.md),
  SHA-256 `0d3e475f712165a70dc68c7a94ed384aba9d9e811b71a0ba1ba949ea4e5d37d6`. This record does not change it.
- **Outcome preserved.** The one pre-registered evaluation of the primary candidate (2026-11-29) resulted in
  **`TARGET NOT MET ON INDEPENDENT EVALUATION`**
  ([`centi_v1_en_independent_01_p5_evaluation_outcome_20261129_DRAFT.md`](centi_v1_en_independent_01_p5_evaluation_outcome_20261129_DRAFT.md),
  SHA-256 `687a5b09152cf76f09fce97d795cb743b1a989252a6fe1d1d37142b23686d818`). P5 did not pass. This record does not
  claim that the candidate is production-ready or that a model is selected.

## 2. Owner scope decision (2026-11-30)

The owner approved, on 2026-11-30, that the P5 registration covers **exactly the 380 records of the frozen and scored
P5 evaluation set**, and no other record.

| Field (inventory decisions §5) | Value |
|---|---|
| Evaluation set ID | `centi_v1_en_independent_01` |
| Source file (the only source) | `data/evaluation/centi_v1_en_independent_01_p5_frozen_v1/eval_set.csv` |
| Basis | The set was used in the one pre-registered evaluation on 2026-11-29, so it is consumed under registry decision 1 and the definition of consumed (`consumed_registry.md`, "What consumed means"). The scope is the owner's decision in this record |
| Expected record count | **380** (owner-recorded expectation, from the frozen set's existing records) |
| Contribution by source batch | **255** APPLE27 and **125** APPLE28 (total 380) |
| Earlier recorded SHA-256 | `0c379fb500d7f5d2aa44ee602f0ad1e34bcf73b1232f0842cab1f79244c35323` |
| Redaction log or pre-redaction hashes | **Not selected by this record** (§5) |

**About the recorded hash.** The SHA-256 above is the existing frozen-set baseline, as already recorded in the
evaluation outcome record (§2 and §6 of that record). It is **not** a new hash check. No file was hashed, opened or
counted for this record. The comparison against this baseline is Phase 2 step 2 and is not performed here (§6).

**Matching-`set_id` copy.** The byte-for-byte copy at `data/evaluation/centi_v1_en_independent_01/eval_set.csv`
(created so that the evaluator's `set_id` check would pass; outcome record §4) is byte-identical to the frozen file,
as recorded in the outcome record. It is **not an additional source**, its records are **not counted separately**,
and it must not be supplied as a second source. The 380 records are counted once.

## 3. Explicit exclusions

By the owner's decision, the following are **not** in this P5 registration scope:

- the wider APPLE27 and APPLE28 candidate pool;
- unselected records;
- over-quota records;
- rejected records;
- held records;
- every other record in the APPLE27 or APPLE28 staging masters and working files.

Exclusion from this scope only means these records are not registered by the P5 registration. It does **not** make
them fresh, independent or eligible for any evaluation (inventory decisions §4: "Not being registered does not
establish eligibility"), and it does not change ID1–ID5 for any other inventory.

## 4. Attestation

The owner attests that the single source in §2, with 380 expected records (255 APPLE27, 125 APPLE28), is the
**complete P5 consumed-evaluation-set scope selected by the owner** for registration of set
`centi_v1_en_independent_01`.

This attestation covers that owner-selected scope only. The code cannot discover consumed sources or check
completeness (`consumed_registry.md`, "Scope"); the attestation rests on the owner's decision.

## 5. Redaction log: not selected

This record selects, names and infers **no** redaction-log path and records no redaction-log hash. Whether a
redaction log or pre-redaction hashes exist for the 380 records, and which file would be used, needs its own owner
decision before any build. Until then, a re-import of original (pre-redaction) text could escape a match on the
redacted text (`consumed_registry.md`, "Scope"). Risk R10 (whether `original_text_sha256` hashes the text before
redaction) stays unresolved.

Naming caution: "P5" here is the evaluation pre-registration. It is unrelated to the redaction-log ID `P5`
(`review_03_privacy_log.csv`) in the v1 redaction-log selection, which is not selected and is not associated with this
set.

## 6. What this record does not do

- **Builder limitation not resolved.** The registry builder (`scripts/build_consumed_registry.py`) currently refuses
  any input named `eval_set.csv`, accepts only the 46 v1 sources in its fixed `SOURCES` table and only the v1
  redaction logs, and its `--verify` compares companions with those shared tables. This record does not resolve that
  engineering limitation and authorises no builder change.
- It does not perform or authorise Phase 2 step 2 (hash check), step 3 (build), step 5 (rebuild), step 5a
  (verification), step 6 (pin), step 7 (commit) or step 8 (tests).
- It does not select a redaction log (§5) or change the registry, its pins or the runtime guard.
- It does not authorise any model evaluation, inference, training, tuning, calibration or scoring.
- It does not stage, commit, push or publish anything.
- It does not modify registry v1 (SHA-256 `501943e79a03bef79943f539378f9f4de3d5b4404ed09a3e69f4237770e19ef5`), the
  project-wide step-1 attestation, the inventory decisions, the pre-registration, the frozen set, its manifest, the
  evaluation report or any other historical record.

## 7. Preparation

Prepared from these records, read read-only: `consumed_registry.md`, `consumed_registry_inventory_decisions.md`,
`consumed_registry_phase2_step1_attestation.md` (header), `v1_en_p5_readiness_decisions.md`, the evaluation outcome
record and the registration-timing record. No file under `data/` or `artifacts/` was opened, hashed or listed, and no
record ID, text, label or per-record hash was inspected. The values in §2 are the owner-supplied scope, matching those
already recorded in the evaluation outcome record.

## 8. Owner sign-off

| Field | Value |
|---|---|
| Owner decision | Approved: P5 registration scope is exactly the 380 records of the frozen set in §2; the wider APPLE27 and APPLE28 pool is excluded; the §4 attestation is given |
| Date | 2026-11-30 |
| Owner sign-off | Owner — 2026-11-30 |
