# Decision (APPROVED 2026-11-30, Option A): registration timing for P5 set `centi_v1_en_independent_01` under registry decision 7

**Record ID:** `centi_v1_en_independent_01_p5_registration_timing_proposal_20261130`
**Date:** 2026-11-30. This proposal was written on that date. It does not backdate any approval or other record.
**Authority:** the owner's instruction of 2026-11-30, given in the Claude Code session, to draft a separate owner-decision
proposal resolving only the P5 registration-timing conflict, with Option B reworded as the owner chose. An AI coding
assistant drafted it from the governing records listed in §2, read read-only. It is not a signature.
**Status:** **APPROVED** by the owner on 2026-11-30: **Option A** selected and signed (§7). It was a draft proposal
until then. The approval resolves only the registration-timing conflict for this one set and authorises none of the
work listed in §5. Registry decision 7 is unchanged for every other set.
**Scope:** the registration timing of the one P5 evaluation set `centi_v1_en_independent_01` only. No other set,
model, registry version or record is affected.

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."
> Usage terms recorded in SDR-centi-v1-apple-app-store-20261127; this is not a claim of permission.

## 1. The conflict

| Record | What it says |
|---|---|
| [`consumed_registry.md`](consumed_registry.md), owner decision 7 (approved) | "An evaluation set is registered immediately after both models finish their pre-registered evaluation and comparison on it." |
| [`v1_en_p5_readiness_decisions.md`](v1_en_p5_readiness_decisions.md) §5 step 7 (approved 2026-11-23) | "… one evaluation of the primary candidate → register the set in the consumed-record registry, with its redaction log → report." |
| [`v1_en_fresh_independent_evaluation_protocol.md`](../evaluation/v1_en_fresh_independent_evaluation_protocol.md) §11 planned order, step 7 | "… only then one evaluation of the primary candidate → registration of the set in the consumed-record registry, with its redaction log → report." |
| [`v1_en_p5_readiness_decisions.md`](v1_en_p5_readiness_decisions.md) §6 | The record does not "amend registry decision 7 (`consumed_registry.md`, "after both models…"); that needs its own record". |

The P5 procedure authorised and completed one evaluation of one pre-registered primary candidate. No second-model
evaluation or comparison was performed, and none is authorised. Decision 7's precondition ("both models … and
comparison") is therefore not met, while the P5 sequence calls for registration now. This proposal is the separate
record that readiness §6 requires for any amendment of decision 7.

## 2. Governing facts (read-only)

- **Evaluation outcome** (approved 2026-11-30):
  [`centi_v1_en_independent_01_p5_evaluation_outcome_20261129_DRAFT.md`](centi_v1_en_independent_01_p5_evaluation_outcome_20261129_DRAFT.md),
  SHA-256 `687a5b09152cf76f09fce97d795cb743b1a989252a6fe1d1d37142b23686d818`. The one pre-registered evaluation of the
  XLM-RoBERTa primary candidate ran on 2026-11-29. Result: **`TARGET NOT MET ON INDEPENDENT EVALUATION`**. Rules W1,
  W2 and W3 were missed. P5 did not pass.
- **Pre-registration in force:** P5 r1 (approved 2026-11-27), naming a single primary candidate.
- **Registry decision 1** (approved): "Every record of every consumed dataset is permanently excluded from future
  training, validation and evaluation."
- **Definition of consumed** (`consumed_registry.md`, "What consumed means"): a record is consumed if its dataset was
  used in training, validation, evaluation or a scored experiment, and the rule applies to every record of that
  dataset. [`consumed_registry_inventory_decisions.md`](consumed_registry_inventory_decisions.md) §1 keeps this
  definition and decisions 1–9 unchanged. The protocol applies the same reading to the earlier protected set:
  `eval_v1_en_01` "was consumed on 2026-11-21 by the one evaluation".
- **One run, one model** (protocol §7): "One run per set, one model. Only the pre-registered primary candidate is
  scored … Neither set is ever used to choose between models." Protocol §6 gives the reason: a choice between models
  fits the model to that set. The protocol header still marks "the single-candidate rule" as WORKING, authorised for
  planning. The approved readiness decisions and the approved r1 pre-registration apply it to this set's single
  primary candidate.
- **Registration means exclusion** (inventory decisions §4): a registered record is permanently excluded and can never
  be evaluation-eligible. Not being registered does not establish eligibility.
- **Registry state:** v1 is pinned and active, with SHA-256
  `501943e79a03bef79943f539378f9f4de3d5b4404ed09a3e69f4237770e19ef5`. Versions are additive, and the guard enforces the
  union of every pinned version.

**Consequence of these facts:** under decision 1 and the definition of consumed, set `centi_v1_en_independent_01`
became consumed when it was evaluated on 2026-11-29, whether or not it is registered. Registration does not make it
consumed. It makes the runtime guard enforce that status.

## 3. Option A (recommended): P5-specific timing exception

**Proposed decision text:**

> For the P5 evaluation set `centi_v1_en_independent_01` only, the set is ready for registration in the consumed-record
> registry after completion of the single evaluation of the pre-registered primary candidate (2026-11-29). No second
> candidate evaluation or model comparison is required before its registration begins. The exception applies
> regardless of whether the candidate met the evaluation thresholds; the actual result remains
> `TARGET NOT MET ON INDEPENDENT EVALUATION`. Registry decision 7 is unchanged for every other set.

**Consequences:**

- Resolves the conflict between decision 7 and readiness §5 step 7 for this set, consistently with decision 1, the
  definition of consumed and the protocol's one-run, one-model rule.
- Lets the remaining registration work be proposed and authorised separately (§5). Until that work is done and a new
  version is pinned, the set stays unregistered and the guard does not detect a re-import of its records.
- Once registered, the set is permanently refused by every guarded operation. It can never be used for the Model A
  versus Model B comparison required by `CLAUDE.md` §5; that comparison needs a new, fresh set. Decision 1 already
  excludes this set from future evaluation, so this closes no route that is open today.
- Creates a one-set precedent only. Any later set whose procedure evaluates one candidate needs its own decision.

## 4. Option B: retain decision 7 unchanged

**Proposed decision text:**

> Registry decision 7 is retained unchanged for set `centi_v1_en_independent_01`. The set is not registered until both
> models' pre-registered evaluations and comparison on it have taken place. The P5 registration step (readiness §5
> step 7) stays pending.

**Consequences:**

- **Its precondition cannot be met under the existing approved rules.** The set is already consumed (§2). A
  second-model evaluation on it would be a future evaluation of a consumed dataset, which decision 1 excludes, and it
  would also be contrary to the protocol's one-run, one-model rule and to the single-candidate r1 pre-registration.
  A second-model evaluation would need its own independent owner authorisation **and** an owner decision amending
  decision 1 and the one-model rule for this set. Neither exists, and this proposal drafts neither.
- **Registration would therefore stay pending indefinitely** unless those rules are also changed.
- **The consumed set would stay unguarded.** Its records are not in any pinned registry version, so a re-import of them
  into a guarded workflow would pass as "no match". Decision 1 would still exclude them in policy, but no code would
  enforce it. This is the omitted-file risk named as the principal risk in inventory decisions §7.
- The P5 sequence (readiness §5 step 7; protocol §11 step 7) stays incomplete, and its "report" step cannot follow a
  registration.

## 5. What approving either option does not do

Approving Option A resolves **only** the registration-timing conflict. Neither option authorises:

- registry source-scope selection (only the 380 frozen records, or a wider APPLE27 and APPLE28 pool under ID1–ID3);
- source attestation (the P5 equivalent of Phase 2 step 1);
- redaction-log selection, or any association of a redaction log with this set;
- file-hash checks (the P5 equivalent of Phase 2 step 2);
- builder engineering, including per-version source and log tables or an allowed route for an evaluation-set input
  (the current builder refuses `eval_set.csv` and accepts only the 46 v1 sources);
- registry building, rebuilding, verification, pinning or activation, or any change to `PINS`;
- staging, commits or pushes;
- any further model evaluation, training, tuning, calibration, inference or scoring.

Each of these needs its own record and authorisation.

## 6. What stays unchanged

- Registry v1, its entries, its companion record, its pin
  (`501943e79a03bef79943f539378f9f4de3d5b4404ed09a3e69f4237770e19ef5`) and the guard logic.
- Registry decisions 1–6, 8 and 9, for every set including this one. Decision 7 for every other set; under Option A
  only its timing is excepted, for this set alone.
- Every historical record, including `consumed_registry.md`, the readiness decisions, the inventory decisions, the
  protocol, the r1 pre-registration, the frozen set, its manifest and the evaluation report.
- The P5 result: **`TARGET NOT MET ON INDEPENDENT EVALUATION`**. The candidate failed the acceptance criteria. Neither
  option claims that P5 passed, that the candidate is production-ready, or that a model is selected.

## 7. Owner selection

The owner must explicitly select one option and sign.

| Option | Selected (owner marks one) | Date | Owner sign-off |
|---|---|---|---|
| A. P5-specific timing exception (recommended) | **Selected** | 2026-11-30 | Owner — 2026-11-30 |
| B. Retain decision 7 unchanged | Not selected | | |

**Approval.** On 2026-11-30, in the Claude Code session, the owner selected Option A and confirmed this sign-off. The
approved content is the draft with SHA-256 `df751a211fe482150016e9ecf103291c44539d8d6af83fe8a957dc1554673e21`; only
the title, the status line and this section were changed to record the approval. The approval adopts the Option A
decision text in §3 for set `centi_v1_en_independent_01` only. It resolves only the registration-timing conflict.
It authorises none of the work listed in §5, including source scope, attestation, redaction-log selection, hash
checks, builder engineering, any registry build, verification, pin or activation, commits, pushes, and any further
evaluation, training, tuning or scoring. The P5 result remains `TARGET NOT MET ON INDEPENDENT EVALUATION`.

## 8. Recommendation

The drafter recommends **Option A, for this P5 set only**. The P5 procedure authorised and completed one evaluation
of one primary candidate, no second-model evaluation is authorised, and the set is already consumed under decision 1.
Option A aligns the guard with that status. Option B leaves the set unguarded with no reachable path to registration
under the current rules. This is a recommendation, not a decision.
