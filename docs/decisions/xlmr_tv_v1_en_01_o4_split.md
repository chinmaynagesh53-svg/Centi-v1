# Decision: O4 split into research-evaluation checks and production checks for XLM-R epoch 8

**Date:** 2026-11-23. This record was written on that date. It does not backdate any approval or other record.
**Authority:** the project owner's written approval of 2026-11-23 to split open decision O4 into two requirements for
XLM-R epoch 8: *"O4(a): Evaluation identity and research-readiness checks before pre-registration. O4(b):
Machine-generated production provenance and production-readiness checks before production approval."* An AI coding
assistant wrote this record from that instruction. It is not a signature.
**Scope:** open decision O4 in the [acceptance proposals](v1_en_owner_acceptance_proposals.md) §7, and the
"production-provenance decision for XLM-R" in protocol prerequisite P5
([protocol](../evaluation/v1_en_fresh_independent_evaluation_protocol.md) §6 and §11), for one candidate only:
`xlmr_tv_v1_en_01`, epoch 8, weights SHA-256 `88c61b5e9e5c2d6bf0313f2da521a19411213f1e0051f200242b52ed5ac6a990`.
**Status:** **APPROVED** owner decision (2026-11-23). It runs no check and authorises no evaluation run,
pre-registration, engineering step, model selection or production use.

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

## 1. The decision

O4 as first written ("XLM-R production provenance (`training_provenance.json`) and readiness check before
pre-registration") is replaced, for this candidate, by two separate requirements.

| | O4(a): research evaluation | O4(b): production eligibility |
|---|---|---|
| Requirement | Evaluation identity and research-readiness checks | Machine-generated production provenance and production-readiness checks |
| When it must pass | Before pre-registration (P5) | Before any production approval |
| Gates | Pre-registration and the one fresh evaluation | Production use only |
| Status today | NOT ATTEMPTED | NOT MET (no production provenance record exists) |

**Passing O4(a) does not authorise production use**, and does not make the candidate production-eligible, selected
or promoted. A fresh-evaluation result for this candidate stays **RESEARCH-ONLY — NOT APPROVED FOR PRODUCTION**
until O4(b) is met and a separate owner production decision is recorded.

## 2. O4(a): evaluation identity and research-readiness checks

What O4(a) covers, using checks the project already has:

- **Identity.** The model files at `artifacts/evaluations/xlmr_tv_v1_en_01/model/` match, by SHA-256, the hashes
  recorded in the [retrospective attestation](../provenance/xlmr_tv_v1_en_01_retrospective_attestation.md) §1 and the
  [evidence-basis decision](xlmr_tv_v1_en_01_retrospective_evidence_basis.md) §1, including the weights hash above.
- **Research readiness.** The model loader's research-mode check (`--research`) reports `research_only`, which means
  its file, hash, label and library-version checks pass ([backend.md](../backend.md), loader states). A refusal
  (`unavailable` or `invalid`) fails O4(a).
- **Record.** The result is written down with its date, before the pre-registration file is dated, and is cited in
  that file.

What O4(a) does not need: a `training_provenance.json`, or a `ready` state. Training provenance for the evaluation
rests on the retrospective evidence basis the owner accepted on 2026-11-23, with its disclosures and limits.

This record does not run either check. They are run only when the owner authorises it.

## 3. O4(b): machine-generated production provenance and production-readiness checks

- **Production provenance** must be written by an approved, machine route (today that is `eval_pipeline.py train`,
  which writes `training_provenance.json`), and must pass the loader's provenance check. This answers outstanding
  requirement 3 of the attestation (§8): a production provenance route that does not rely on a handwritten record.
- **Production readiness** means the loader reports `ready` (exit 0) without `--research`.
- **Not allowed:** a hand-written, reconstructed or backfilled `training_provenance.json`, or any file added to the
  model folder from this record or the attestation (attestation §8). The loader checks a file's contents, not who
  wrote it, so such a file could pass and must never be made.
- **Known consequence:** this checkpoint was trained by a wrapper that wrote no production provenance, and training
  is blocked. So no route to meet O4(b) for epoch 8 exists today. A retrained model would be a new candidate with a
  new hash, needing its own decisions (evidence-basis decision §6) and a new independent evaluation set (proposals §3).
- Meeting O4(b) is not a production decision either. `production: true` only means the provenance check passed;
  choosing the production model is a separate owner decision.

## 4. Relation to earlier decisions

- **Retrospective evidence basis** ([record](xlmr_tv_v1_en_01_retrospective_evidence_basis.md)): its §6 left open
  whether it fulfils the "production-provenance decision for XLM-R" in P5 and O4. This decision answers that: the
  production-provenance decision P5 asks for is this record. Production provenance (O4(b)) is **not** a precondition
  of pre-registration. The evidence-basis record is kept unedited; its §6 wording stands as written on its date.
- **Attestation:** unchanged. Requirement 1 was answered by the evidence-basis decision; requirement 3 is now the
  condition in O4(b); requirements 2, 4, 5 and 6 stay open.
- The other parts of P5 (calibrator, threshold, metric code, rules; O1, O3) and P1–P10 are unchanged.

## 5. What this decision does not do

- run, schedule or authorise any loading, readiness check, scoring, evaluation or retraining;
- create, approve or replace the pre-registration file (P5), or satisfy checklist item 13;
- authorise any code or tool change. In particular, the scoring route still refuses this candidate (`eval_pipeline.py
  evaluate` requires `training_provenance.json`, and the consumed-record registry is not active). A route that can
  score a research-only candidate, with a leakage check against its training records, needs its own approved
  engineering step;
- create or permit a `training_provenance.json`, or any file in the model folder;
- select the model, approve it for production, or grant permission, a licence or a redistribution right;
- apply to any other checkpoint, epoch, retrained model or calibrator;
- change any historical record, the acceptance criteria or the 0.90 target.

## 6. Documents changed by this decision

Exact pre-change copies are kept in `artifacts/backups/o4_split_20261123/` (local, Git-ignored), with SHA-256 in
`manifest.sha256.txt`.

- [Acceptance proposals](v1_en_owner_acceptance_proposals.md): header, §3 (candidate bullet), §7 (O4 row) and a new
  amendment section §8.
- [Evaluation protocol](../evaluation/v1_en_fresh_independent_evaluation_protocol.md): header, §6 (candidate bullet)
  and §11 (P5 row).
- [Readiness checklist](../evaluation/v1_en_dataset_readiness_checklist.md): item 13.

---

*Publication note:* in this published copy, references to the project's internal development instructions, which are not included in this publication, have been reworded, and some citations of them removed. These edits do not change any decision, date, status or authority recorded here. Where this record says that a record or section is kept unedited or unchanged, it refers to the project's internal records, not to these publication edits.
