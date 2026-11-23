# Decision: P5 readiness decisions for the fresh independent English evaluation

**Date:** 2026-11-23. This record was written on that date. It does not backdate any approval or other record.
**Authority:** the project owner's approval of 2026-11-23, given after the coordinated P5 readiness review, of
Q1–Q5, the evaluation rules, the safeguards C1, C2 and D1–D4, and the operational pretraining cutoff for XLM-R. The
owner clarified the scope on the same date (§7). An AI coding assistant wrote this record from those instructions. It
is not a signature.
**Status:** **APPROVED** owner decisions (2026-11-23). This record authorises **no** engineering, test run, registry
build or activation, staging, annotation, freeze, pre-registration, scoring or evaluation. P6, P8, P9 and P10 remain
**not authorised**.
**Applies to:** the fresh independent English evaluation
(`docs/evaluation/v1_en_fresh_independent_evaluation_protocol.md`) and its single primary candidate, XLM-R epoch 8
(`88c61b5e…a990`).

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

## 1. Evaluation rules

| Item | Decision |
|---|---|
| W1–W3 | **Binding** pass rules for the primary set: accuracy ≥ 0.90; recall ≥ 0.85 for every class; mixed recall ≥ 0.85 and mixed precision ≥ 0.80. Point estimates. Precision for the other classes is reported, with no rule |
| W5 | **Binding**: single comment p95 ≤ 500 ms; 1,000-comment batch ≤ 5 minutes; model load ≤ 60 s; peak memory ≤ 2.5 GB; model files ≤ 1.5 GB |
| P-d (how W5 is measured) | **Approved**: 3 runs on the project's i3-1005G1 test machine, CPU only, median and worst run reported. Input is **synthetic English text at the 128-token maximum**, a conservative upper bound that touches no project or protected data. Which run statistic decides W5 is not set by this record and must be fixed in the pre-registration file |
| Calibrator | **None** in this cycle. Fitting one needs training or validation records, which the consumed-record registry permanently excludes. A calibrator needs new, non-consumed data and a later cycle |
| Confidence threshold | **None** in this cycle, for the same reason |
| P-a | **Not a pass rule.** ECE (10 bins), log loss, Brier and the reliability table are reported descriptively only |
| P-b | **Approved as policy**: confidence is shown as an "uncalibrated model score", or hidden. Implementing it is a separate engineering task and does not block P5 |
| O1 | **Decided: no additional rule.** Wilson 95% intervals are always reported and are never pass/fail rules |
| O2 | **Deferred.** Results are reported as "balanced-set accuracy", and the pre-registration file uses that wording. No real-world accuracy claim is made |
| P-c | **Approved**: pre-adjudication Cohen's kappa ≥ 0.70. Below it, **the set is not frozen**; an owner decision is recorded (guide revision and a full blind re-annotation). No model output exists at that point, so separation holds |
| P-f | **Approved**: the set may be frozen at no fewer than 240 records (60 per label) only with a recorded owner decision, made from **collection counts only**, before the freeze |
| Supplementary set | **None** in this cycle; the pre-registration file declares "none". The protocol's supplementary-set rules stay approved for later cycles |
| Not decided here | P-e (breakdown criteria) stays **PROPOSED**. The `evaluate-preregistered` scoring route design stays **PROPOSED**; its engineering is not authorised |

## 2. Questions Q1–Q5 (from the P5 design validation)

| # | Question | Decision |
|---|---|---|
| Q1 | Fixed code manifest instead of hashing `sys.modules`? | **Approved.** The pre-registration file pins the SHA-256 of every `.py` file under `backend/app/` and `scripts/`, sorted, plus the commit SHA. A run-time comparison of loaded project modules against that list is only a tripwire. Any change to a pinned file after P5 is dated needs a recorded owner decision before the evaluation runs (consistent with `xlmr_tv_v1_en_01_code_version_limitation.md` §2.4) |
| Q2 | May the scoring route read the run record's consumed IDs and hashes (no text) for the leakage comparison? | **Approved.** Only IDs and normalised-text hashes from the pinned run record (`6672…a7b`); never consumed text, and never `require_clean` on those IDs |
| Q3 | Keep clearing `source_reference` at privacy review for schema 3? | **Approved: keep clearing it.** Record provenance stays in the master file and in the numbered pre-privacy working copy |
| Q4 | Detectable rule for "notes must not hold a source label"? | **Principle approved:** P8 must make the rule detectable by a tool and test it. Its exact form is a P8 design point and needs owner approval with P8 |
| Q5 | Accept that whole-source refusal on any consumed match rules out some public sources? | **Accepted.** A source with even one consumed match is refused whole, with no override |

Q6 (web research on the pretraining cutoff) is superseded by §4. Q7 and Q8 are answered by C1 and C2 (§3). Q9 (where
`eval_readiness` lives) stays **open**.

## 3. Quota-selection safeguards (C1, C2, D1–D4)

| # | Rule |
|---|---|
| C1 | **Quotas are filled only over a fully resolved prefix.** Records are walked in collection order. The walk stops at the first record that is not final (D1). Each label's quota is filled only from records before that point. Excluded and rejected records are listed with their reason, never silently skipped |
| C2 | **Held near-duplicates keep their source row position.** Until a person resolves them they are not final, so by C1 they pause the prefix |
| D1 | **Final** means: adjudicated; rejected; or privacy `exclude` applied by `privacy_review`. **Not final** (pauses the prefix): a blank or `pending` privacy decision; a contradictory privacy decision held back by `privacy_review.plan()`; cleared but not yet released or annotated; awaiting adjudication; a held near-duplicate |
| D2 | **Collection order comes from an explicit order key written at staging** (P10): staging order of sources, then source row number. It is never taken from privacy-worksheet order, release order or `plan()` output order (`plan()` returns worksheet order). The working-file position may serve only as a cross-check |
| D3 | **One-way dependency.** Selection (P6) reads release and annotation state. Nothing in privacy review, release or annotation reads selection or quota status. Annotator 2 is never told which records were selected or how full the quotas are. Records go to annotation whatever their label or quota status, up to a stopping point fixed in advance |
| D4 | **Tests required with P6 and P8:** a privacy worksheet out of collection order does not change the prefix; a contradictory record pauses the prefix; rejected records and records that already have `annotator_2` or `label_2` are blocked from release; under schema 3 the blind sheets still exclude `source_sentiment_label` and `source_decision_record_id` |

## 4. Operational pretraining cutoff for XLM-R

- **Boundary:** **31 December 2018.** A record counts towards the primary set only if its documented post date
  (`collection_date`) is **2019-01-01 or later**.
- **Limitation:** this is a **conservative operational boundary set by the owner, not a proven exact pretraining
  cutoff.** It was not established by research for this project and carries no published citation. Pretraining
  exposure of records after it is excluded only as far as the boundary itself is right; every report states this.
- Records whose post date is on or before 2018-12-31, `unknown`, or only partial are **not used** in this cycle
  (there is no supplementary set, §1).
- A source decision record cites this decision in place of a cutoff citation.
- It applies to `FacebookAI/xlm-roberta-base` and the candidate above only.

## 5. Implementation sequence

1. Owner decisions: this record. **Done.**
2. Consumed-record registry: run its tests with `TMP` and `TEMP` set inside the project; write and test the Phase 2
   builder on synthetic data; owner scope attestation; owner build, pin and activation outside any AI session.
3. Engineering, each separately authorised and tested on synthetic data only: P8, P10, P6 (C1, C2, D1–D4, an
   evaluation readiness check, the order key, the cutoff rule, the P5 hash in the manifest), P9 only if a source
   needs it, the scoring route, the metric additions (Wilson intervals, calibration metrics, rule verdicts, per-source
   counts) and the W5 benchmark script.
4. Owner review and commit of all code to be pinned.
5. Pre-registration file (P5): drafted with the rules above, the code manifest and the commit SHA; W5 benchmark run
   3 times; owner dates P5. It must be dated after step 4 and before the freeze.
6. Sources (P2), people (P4), staging and the duplicate screen, privacy review, two-annotator labelling and
   adjudication (P7). These may run before or after step 5, using the committed tools.
7. Kappa check (P-c) → quota selection (C1) → freeze, which records P5's SHA-256 → verify → one evaluation of the
   primary candidate → register the set in the consumed-record registry, with its redaction log → report.

## 6. What this decision does not do

- authorise any engineering (P6, P8, P9, P10, the scoring route, the benchmark, metric additions), any test run, or
  the registry build or activation;
- create, approve or date the pre-registration file (P5), or satisfy checklist item 13;
- approve P-e, the scoring route design, any source, annotator or adjudicator;
- amend registry decision 7 (`consumed_registry.md`, "after both models…"); that needs its own record;
- change any earlier dated decision record; they stay as written;
- select a model, approve production use, or grant permission, a licence or a redistribution right.

## 7. Owner clarifications of 2026-11-23

Asked before this record was written:
- record location: this new file plus an entry in `v1_en_owner_acceptance_proposals.md` §8;
- Q4: principle only, form defined in P8;
- "the evaluation rules" means exactly the list in §1; P-e and the scoring route stay proposed;
- cutoff applied as "post date 2019-01-01 or later", with the source decision record template citing this record.
