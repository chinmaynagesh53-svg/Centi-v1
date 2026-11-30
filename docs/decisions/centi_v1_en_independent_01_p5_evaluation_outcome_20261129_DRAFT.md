# Outcome record (APPROVED 2026-11-30): P5 independent evaluation of set `centi_v1_en_independent_01`

**Record ID:** `centi_v1_en_independent_01_p5_evaluation_outcome_20261129`
**Date:** the evaluation ran on 2026-11-29. This record was written on 2026-11-30. It does not backdate any approval
or other record.
**Authority:** the owner's instruction of 2026-11-30, given in the Claude Code session, to draft a factual outcome
record. An AI coding assistant drafted this record from the evaluation report and the owner-supplied evidence
details, both verified read-only (§9). It is not a signature.
**Status:** **APPROVED** by the owner on 2026-11-30 (Owner review). It was a draft until then. The approval accepts
this factual record of the evaluation outcome only. It does not change the result, which remains
`TARGET NOT MET ON INDEPENDENT EVALUATION`, and it authorises no further work.
**Scope:** the one preregistered evaluation of the XLM-RoBERTa primary candidate on the frozen P5 r1 set
`centi_v1_en_independent_01`. No other set, model or record is affected.

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."
> Usage terms recorded in SDR-centi-v1-apple-app-store-20261127; this is not a claim of permission.

## 1. Outcome

The evaluation report's result is:

**`TARGET NOT MET ON INDEPENDENT EVALUATION`**

The candidate model **did not meet** the independent evaluation acceptance criteria. Rules W1, W2 (negative, neutral
and mixed recall) and W3 (mixed recall) were missed (§5). P5 did not pass. This record does not claim that the
candidate is production-ready, and it does not select a model.

## 2. Purpose and inputs

P5 was the fresh, independent English evaluation of the primary candidate, under the readiness decisions
([`v1_en_p5_readiness_decisions.md`](v1_en_p5_readiness_decisions.md)) and the scoring route design
([`v1_en_p12_scoring_route_decisions.md`](v1_en_p12_scoring_route_decisions.md)). Its purpose was to measure the
candidate once, on records independent of Centi development, against rules fixed before the set was frozen.

The evaluation used the existing original preregistration and the existing frozen set, without changes:

| Input | Path | SHA-256 |
|---|---|---|
| Preregistration (P5 r1) | `docs/decisions/centi_v1_en_independent_01_p5_preregistration_r1.json` ([record](centi_v1_en_independent_01_p5_preregistration_r1_record.md)) | `805F4F3A1BE97C4B6B0D8DF414F8C1D5C659A72B13E4897549DB3C15535B5CDB` |
| Frozen-set manifest | `data/evaluation/centi_v1_en_independent_01_p5_frozen_v1/manifest.json` | `ECAE4D46C70E4DDAD47B44B310BB0D4C741D5578009C2F5AB3D466F389416CE5` |
| Frozen evaluation CSV | `data/evaluation/centi_v1_en_independent_01_p5_frozen_v1/eval_set.csv` | `0c379fb500d7f5d2aa44ee602f0ad1e34bcf73b1232f0842cab1f79244c35323` |

The preregistration records `calibrator: none`, `threshold: none` and `supplementary_set: none`. The report
records the same three values.

## 3. Primary candidate pool: APPLE27 and APPLE28

APPLE27 and APPLE28 are two staging batches in one primary Apple App Store candidate pool. APPLE28 is not a separate
supplementary evaluation set
([`centi_v1_en_independent_01_p5_apple28_primary_pool_scope_20261129.md`](centi_v1_en_independent_01_p5_apple28_primary_pool_scope_20261129.md)).
The preregistration's `supplementary_set: none` is unchanged.

The frozen set holds 380 records, 95 per sentiment label (quota decision:
[`centi_v1_en_independent_01_p5_quota_95_owner_decision_20261129.md`](centi_v1_en_independent_01_p5_quota_95_owner_decision_20261129.md)).
It draws 255 records from APPLE27 and 125 from APPLE28, all attributed in the report to source
`SDR-centi-v1-apple-app-store-20261127`. All records are English (`en`).

## 4. Scoring execution: one scoring run

- **Pre-scoring refusal.** The first evaluator invocation was refused before any scoring, because the P5 `set_id`
  (`centi_v1_en_independent_01`) did not match the frozen-set folder name
  (`centi_v1_en_independent_01_p5_frozen_v1`). No records were scored and no report was written.
- **Matching folder.** A byte-for-byte copy of the frozen set was then created at
  `data/evaluation/centi_v1_en_independent_01/`. On 2026-11-30, both of its files were checked against the
  originals: `manifest.json` and `eval_set.csv` are byte-identical to the frozen originals and have the SHA-256
  values in §2. The original frozen folder is unchanged.
- **Scoring run.** The second invocation scored the frozen set **exactly once** and wrote the report at
  `2026-11-29T18:25:31+00:00` (report `created_utc`). This was the only scoring run. The first invocation was a
  refusal, not a scoring run.

Under the route's one-run rule, the fixed output path refuses a second run. The report also states that a local
tool cannot stop a copy of the set from being scored elsewhere.

## 5. Results

Report: `artifacts/evaluations/centi_v1_en_independent_01/preregistered_run/evaluation.json`
SHA-256: `7A6955F0E93E7206991E561C0B5E5DC964B02FE981A2D280B8C7EE1ACB9557DB`
Set ID: `centi_v1_en_independent_01`. Records scored: 380 (95 per class), with one prediction per record.

### 5.1 Overall metrics

| Metric | Result |
|---|---:|
| Balanced-set accuracy | 76.8421% |
| Macro precision | 80.6923% |
| Macro recall | 76.8421% |
| Macro F1 | 76.9240% |
| Weighted F1 | 76.9240% |

The report labels accuracy as "balanced-set accuracy (the set is balanced by quota; no real-world accuracy claim)".

### 5.2 Per-class metrics (95 records per class)

| Class | Precision | Recall | F1 | Predicted |
|---|---:|---:|---:|---:|
| Positive | 60.9272% | 96.8421% | 74.7967% | 151 |
| Negative | 88.0952% | 77.8947% | 82.6816% | 84 |
| Neutral | 86.5672% | 61.0526% | 71.6049% | 67 |
| Mixed | 87.1795% | 71.5789% | 78.6127% | 78 |

### 5.3 Confusion matrix

True labels are rows and predicted labels are columns, in the order positive, negative, neutral, mixed.

```text
positive: 92,  0,  2,  1
negative:  9, 74,  5,  7
neutral:  28,  7, 58,  2
mixed:    22,  3,  2, 68
```

The model predicts `positive` too often (151 predictions for 95 true positives). Most of its errors on neutral
(28) and mixed (22) records are `positive` predictions.

### 5.4 Rule outcomes

| Rule | Check | Measured | Threshold | Outcome |
|---|---|---:|---:|---|
| W1 | accuracy | 0.768421 | ≥ 0.90 | **FAIL** |
| W2 | positive recall | 0.968421 | ≥ 0.85 | PASS |
| W2 | negative recall | 0.778947 | ≥ 0.85 | **FAIL** |
| W2 | neutral recall | 0.610526 | ≥ 0.85 | **FAIL** |
| W2 | mixed recall | 0.715789 | ≥ 0.85 | **FAIL** |
| W3 | mixed recall | 0.715789 | ≥ 0.85 | **FAIL** |
| W3 | mixed precision | 0.871795 | ≥ 0.80 | PASS |
| W5 | CPU limits (`worst` statistic) | see §5.5 | see §5.5 | PASS (inherited, §5.5) |

The report's `missed_rules` field is: `W1 (accuracy)`, `W2 (negative_recall, neutral_recall, mixed_recall)`,
`W3 (mixed_recall)`. The rules compare point estimates using `>=`. The Wilson 95% intervals in the report are
descriptive only and decide no rule.

### 5.5 W5 provenance limitation

The W5 figures were **copied from the pinned W5 benchmark record** (SHA-256
`a149892bab46eb5e28507d5cf3ad8a0305c7881be432096b1783060dbc73e591`, `worst` statistic). They were **not measured**
during this evaluation, which timed nothing. The report's note reads: "Copied from the pinned W5 benchmark result;
this run timed nothing."

| Measure | Recorded | Limit |
|---|---:|---:|
| Single-comment p95 latency | 265.3829 ms | 500 ms |
| Batch of 1,000 comments | 182.0585 s | 300 s |
| Model load | 28.3344 s | 60 s |
| Peak memory | 2,063,077,376 bytes | 2,500,000,000 bytes |
| Model files | 1,129,315,766 bytes | 1,500,000,000 bytes |

### 5.6 Not assessed

As the report states, this run does not assess W4 (confidence) or W6 (mixed breakdown). Overall four-class
metrics say nothing about the quality of the mixed-sentiment breakdown. Scores are uncalibrated model scores, and
the calibration figures in the report are descriptive only.

## 6. Provenance pins recorded in the report

| Item | Value |
|---|---|
| Evaluation code commit | `b52218578e124f0f4c414209905ba7836ac2be9d` |
| Candidate weights (`model.safetensors`) SHA-256 | `88c61b5e9e5c2d6bf0313f2da521a19411213f1e0051f200242b52ed5ac6a990` |
| Candidate metadata (`metadata.json`) SHA-256 | `8f8ac8cf7abe614dd2aa542a47ee6ffd1b4846f8c489c7cf4727515c107b694c` |
| Consumed registry v1 SHA-256 | `501943e79a03bef79943f539378f9f4de3d5b4404ed09a3e69f4237770e19ef5` |
| Preregistration SHA-256 | `805F4F3A1BE97C4B6B0D8DF414F8C1D5C659A72B13E4897549DB3C15535B5CDB` |
| Frozen manifest SHA-256 | `ECAE4D46C70E4DDAD47B44B310BB0D4C741D5578009C2F5AB3D466F389416CE5` |
| Frozen evaluation CSV SHA-256 | `0c379fb500d7f5d2aa44ee602f0ad1e34bcf73b1232f0842cab1f79244c35323` |
| Report SHA-256 | `7A6955F0E93E7206991E561C0B5E5DC964B02FE981A2D280B8C7EE1ACB9557DB` |

The report records its hashes in lower case. Hex case does not change the hash value.

Limitation carried over from the report: the training-time code is unverified
(`docs/decisions/xlmr_tv_v1_en_01_code_version_limitation.md` §2.5). The pinned code manifest covers the scoring
code only.

## 7. Data use and redistribution

Data use (project data collected so far): permission not obtained; used under the project owner's accepted risk for
non-commercial education. Do not redistribute the data or models trained on it. This record does not claim that
any permission, licence or redistribution right was obtained.

## 8. Remaining P5 administrative work (not authorised by this record)

Under the approved procedure (readiness §5 step 7, and `consumed_registry.md`), the following steps remain:

1. Register the evaluation set `centi_v1_en_independent_01` as consumed in the consumed-record registry.
2. Register its associated redaction log with it.
3. Carry out the required verification of the new registry version, then report.

The owner runs the registry builder locally, outside any AI session. This record performs none of these steps and
authorises none of them.

## 9. Verification performed for this draft (2026-11-30, read-only)

- SHA-256 recomputed on disk for the preregistration, the frozen manifest, the frozen CSV and the report. All
  four match the values above. The copies in `data/evaluation/centi_v1_en_independent_01/` are byte-identical to
  the frozen originals.
- Report fields checked against the owner-supplied facts: `set_id`, `result`, `missed_rules`, `records` (380,
  with 380 predictions), every overall and per-class metric, the confusion matrix, every W1/W2/W3 check, every W5
  measure and its note, and `inputs` (code commit, candidate weights and metadata hashes, consumed registry v1 hash,
  `supplementary_set: none`). All match.
- Preregistration checked: `set_id` `centi_v1_en_independent_01` and `supplementary_set` `none`.
- Frozen CSV checked: 380 rows, 95 per label, 255 APPLE27 and 125 APPLE28 IDs.

No evaluator, model, inference or registry operation was run, and no other file was changed.

## 10. What this record does not do

- approve anything beyond accepting this factual outcome record (Owner review);
- claim that P5 passed or that the candidate is production-ready, or select a model;
- authorise rescoring, a new evaluation set, training, tuning, calibration or threshold changes;
- authorise any registry build, update, verification or attestation;
- change any earlier decision record, the preregistration, the frozen set or the report;
- grant permission, a licence or a redistribution right.

## Owner review

| Field | Value |
|---|---|
| Owner decision | Approved: the factual P5 evaluation outcome record is accepted |
| Date | 2026-11-30 |
| Sign-off | Owner — 2026-11-30 |

**Approved on 2026-11-30.** The project owner reviewed this record at SHA-256
`bb5d00a009ca22d15076818ff583cff4e4818b70eec70021f87fb8aa844f263a` and approved it in the Claude Code session. An
AI coding assistant recorded the approval here. It is not a signature.

The approval is limited to accepting this record as an accurate account of the completed one-time evaluation, its
failed acceptance criteria, the W5 inherited-benchmark limitation (§5.5) and the outstanding registry work (§8).
The evaluation result remains **`TARGET NOT MET ON INDEPENDENT EVALUATION`**. The approval does not mean that P5 or
Centi V1 passed, that the candidate is production-ready, or that a model is selected. It authorises no registry
operation, rescoring, training or other follow-up work. The preregistration, frozen set and report are unchanged.
