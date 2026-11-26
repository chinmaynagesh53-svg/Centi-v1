# Decision: retrospective training record accepted as the evidence basis for evaluating XLM-R epoch 8

**Date:** 2026-11-23. This record was written on that date. It does not backdate any approval or other record.
**Authority:** the project owner's written approval given on 2026-11-23: *"The owner has approved using the unsigned
retrospective training record as the evidence basis for evaluating the preserved XLM-R epoch 8 candidate."* An AI
coding assistant wrote this record from that instruction. It is not a signature.
**Scope:** the evidence basis for a future independent evaluation of one candidate, `xlmr_tv_v1_en_01` (epoch 8),
under the [evaluation protocol](../evaluation/v1_en_fresh_independent_evaluation_protocol.md).
**Status:** **APPROVED** owner decision (2026-11-23). It authorises no evaluation run, no pre-registration, no
engineering step (P5, P6, P8, P9 and P10 stay as recorded in protocol §11), no model selection and no production use.

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

## 1. Candidate identity

| Item | Value |
|---|---|
| Run | `xlmr_tv_v1_en_01`: XLM-RoBERTa (`FacebookAI/xlm-roberta-base`), four-class, epoch 8 of 10 kept |
| Location | `artifacts/evaluations/xlmr_tv_v1_en_01/model/` |
| Weights SHA-256 | `88c61b5e9e5c2d6bf0313f2da521a19411213f1e0051f200242b52ed5ac6a990` (1,112,211,160 bytes) |
| Verification | Rehashed from local bytes on 2026-11-23, when the model folder was backed up. The hash matches the run record and the retrospective attestation. |
| Verified backup | `artifacts/backups/xlmr_tv_v1_en_01/` (local, Git-ignored), with all 5 files matching. Manifest `manifest.sha256.tsv` SHA-256 `c3e0f19298bed2c049ef2fd789a1673f601b4beeccb01b34feeeec52671f57d4` |

The other model files and their hashes are listed in the [attestation](../provenance/xlmr_tv_v1_en_01_retrospective_attestation.md)
§1.

## 2. The evidence basis accepted

| Document | Nature | SHA-256 on 2026-11-23 |
|---|---|---|
| [Retrospective research provenance attestation](../provenance/xlmr_tv_v1_en_01_retrospective_attestation.md) | **Retrospective.** Written on 2026-11-22, after training, from surviving local evidence. **Unsigned**, and not independently reviewed. Prepared by an AI assistant at the owner's instruction. | `8cc1d060404e42b7101f43b059c53e738b290f1bbd30b2fe540ec3af587efbc1` |
| [Run record](../../artifacts/evaluations/xlmr_tv_v1_en_01/run_record.json) | Written at training time (2026-11-21) by the process it describes. **Unsigned.** | `6672dcec9f280a3a2b1654eff1cbaa7d9d905818972fa21dd552b38930a32a7b` (same as at attestation) |

- Neither document was changed by this decision. Both are kept as they are.
- Accepting them as the evidence basis means: the owner accepts that **no stronger training provenance will be
  required** before this candidate is evaluated, and that the evaluation report will rely on these documents, with
  their stated limits, for what is known about how the candidate was trained.
- It does **not** mean the documents are verified, signed or complete, or that the facts they label `Recorded`,
  `Derived` or `Unknown` are now confirmed.
- If either document changes after today, its new hash must be recorded with a dated note before the evaluation relies
  on it. Otherwise the hashes above apply.

This answers outstanding requirement 1 of the attestation (§8) **for the evaluation only**: retrospective evidence is
acceptable as the basis for the candidate's later pre-registration.

## 3. No formal pre-registration took place

- **Training:** the run's plan, configuration, epoch-selection rule and candidate choice were **not formally
  pre-registered**. The improvement log says the plan preceded the results, but the file was last written afterwards,
  so the timing is unknown (attestation §7).
- **Evaluation:** no pre-registration file exists. Protocol prerequisite **P5** and checklist item 13 are **NOT
  ATTEMPTED**. This record is not a pre-registration file and does not stand in for one.
- **Candidate choice:** epoch 8 was chosen on validation, which also ranked 14 or more candidates. The validation
  results (accuracy 0.9152, macro F1 0.9160) are therefore optimistic.

## 4. Known limitations

The [attestation](../provenance/xlmr_tv_v1_en_01_retrospective_attestation.md) is the full list. The main ones:

| Area | Limitation |
|---|---|
| Provenance | That the saved weights are epoch 8 can't be proved independently (no per-epoch checkpoints). The base-model revision was not pinned in code. Run records are unsigned and written by the process they describe. Deleted or unrecorded runs can't be ruled out. |
| Code provenance | The run hashed only its wrapper script, not the imported training loop, model module or split loader. Current code hashes don't prove which code ran. Several library versions at run time are unknown. |
| Dataset | The dataset, manifest, working and split files were not rehashed for the attestation; their identities are recorded, not verified. The permission register now differs from the version pinned by the dataset manifest. |
| Reproducibility | No rerun or rescoring has been done. CPU reruns are recorded as differing by a few predictions. |
| Leakage and overlap | At least 140 of the 764 training records come from source batches used in earlier experiments (at least 305 of 929 training plus validation). No record-level overlap audit has been done. Earlier experimental results are not independent corroboration. |
| Test isolation | The protected test set was not scored by this run, but the code read the whole canonical file into memory. The run started about 30 minutes after the Logistic Regression protected-test result was recorded; whether that result influenced the run is unknown. |
| Language and scope | Trained on English only. No evidence for Hindi, Spanish, Russian or the mixed breakdown. |
| Data use | Training and validation records are under owner-accepted risk only, with zero records of verified permission. |

## 5. Required disclosures in any future evaluation report of this candidate

Every report, summary or manifest that gives an evaluation result for this candidate must state:

1. The fixed data-use notice: *"permission not obtained; used under the project owner's accepted risk for
   non-commercial education."* Add one line per evaluation source: *"Usage terms recorded in <source record ID>;
   this is not a claim of permission."*
2. That the candidate's training provenance rests on an **unsigned, retrospective** attestation and an unsigned run
   record, accepted by this owner decision of 2026-11-23, and that the training was **not formally pre-registered**.
3. The weights SHA-256 in §1, and the SHA-256 of both evidence documents as relied on.
4. The limitations in §4 that bear on the result, at least: epoch identity not independently provable, incomplete
   code provenance, no reproducibility verification, source-batch reuse with no record-level overlap audit, and the
   unknown influence of the earlier protected-test result.
5. That the validation figures are optimistic development results and are not to be compared with an independent
   result.
6. That the result is **RESEARCH-ONLY — NOT APPROVED FOR PRODUCTION** unless a separate owner decision says otherwise,
   and that it covers English only.

## 6. Scope and limits of this approval

**This approval does:**

- accept the two documents in §2 as the evidence basis for evaluating this one candidate (`88c61b5e…a990`).

**This approval does not:**

- run, authorise or schedule any evaluation, scoring, inference, loading or retraining of the model;
- create, approve or replace the pre-registration file (P5), or satisfy checklist item 13;
- decide whether it fulfils the "production-provenance decision for XLM-R" that P5 and open decision O4 mention.
  That stays an open owner decision;
- authorise any tool or code change, including the scoring workflow and the checks that currently refuse to score
  this candidate (P6, P8, P9 and P10 stay unauthorised);
- create or permit a `training_provenance.json`, or any file in the model folder. A hand-written provenance file must
  not be made from this record (attestation §8);
- select the model, approve it for production, or grant permission, a licence or a redistribution right;
- apply to any other checkpoint, epoch, retrained model or calibrator. Any of those needs its own decision;
- change any historical record, the protocol, the acceptance criteria or the 0.90 target.

## 7. Documents changed by this decision

None. This record is new. No existing document, model file, dataset or training record was changed.
