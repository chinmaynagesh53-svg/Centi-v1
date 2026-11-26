# Proposed design: the `evaluate-preregistered` scoring route (P12)

**Date:** 2026-11-23.
**Status:** **PROPOSED, for owner review.** Not approved and not built. This document authorises no engineering,
test run, freeze, pre-registration, scoring or evaluation. The route stays **not authorised** until the owner
approves this design (or a revision of it) in a dated decision record.
**Updated 2026-11-23:** **APPROVED as amended** by `docs/decisions/v1_en_p12_scoring_route_decisions.md`, which
adopts A–F and review findings 1–8. Where this text differs from that record, the record wins. The paragraph above
describes the state before that date.
**Author:** an AI coding assistant, at the owner's request of 2026-11-23. It is not a signature.
**Applies to:** the fresh independent English evaluation
([protocol](v1_en_fresh_independent_evaluation_protocol.md) §6–§8) and its single primary candidate, XLM-R epoch 8
(`88c61b5e…a990`).
**Builds on (not reopened):** [P5 readiness decisions](../decisions/v1_en_p5_readiness_decisions.md) (rules W1–W3
and W5, P-a, P-b, O1, O2, Q1, Q2, no calibrator, no threshold, no supplementary set) and the
[O4 split](../decisions/xlmr_tv_v1_en_01_o4_split.md).

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

## 1. Why a new route is needed

`eval_pipeline.py evaluate` checks leakage through the model folder's `training_provenance.json`. XLM-R epoch 8 has
none, and none may be created. `eval_set.py evaluate` is retired. So no tool today can score the pre-registered
candidate on a frozen fresh set. The route below replaces the provenance file with the two records the owner has
already approved for this purpose: the dated pre-registration file (P5) and the pinned run record (`6672…a7b`, Q2).

## 2. What the route does, in order

Every step refuses (fail closed) and writes nothing if its check fails. No label is read before step 6, and no
prediction is made before step 9.

| # | Step | Refuses when |
|---|---|---|
| 1 | `consumed_registry.load()` | The registry is not built, pinned and active |
| 2 | Check the output location (§4) | It already exists |
| 3 | Read the pre-registration file and record its SHA-256 | It is missing, unparseable, undated, or lacks a field in §3 |
| 4 | Code manifest (Q1): hash every `.py` file under `backend/app/` and `scripts/`, compare with the file's list, and compare `HEAD` with its commit SHA. Then compare loaded project modules with the list (tripwire only) | Any file is added, removed or changed, or the commit differs. A change needs a recorded owner decision first, never an override flag |
| 5 | `eval_set.py verify` on the frozen set | Verification fails, or the manifest's recorded P5 SHA-256 is not the step 3 hash |
| 6 | `require_frame` on every member against the registry | Any member matches a consumed record |
| 7 | Leakage (Q2): read only the IDs and normalised-text hashes of the training and validation parts of the pinned run record, whose SHA-256 the P5 file names | The run record's hash differs, or any member's ID or normalised-text hash is in it. Text is never read; `require_clean` is never called on those IDs |
| 8 | Load the model and compare its safetensors SHA-256 with the candidate hash in P5 | The hash differs or the model does not predict exactly the four labels. The route accepts the `research_only` status (O4(a) gates pre-registration; O4(b) gates production only). This does not change the app's loader |
| 9 | Predict every member once, with class scores | Not exactly one prediction and one score vector per member |
| 10 | Re-run steps 3–6 checks on the inputs | Anything changed while the model ran |
| 11 | Compute metrics (§5) and verdicts, and write the result (§4) | Writing fails (nothing partial is left) |

## 3. Fields the route needs from the pre-registration file

The P5 file's format is not designed yet. The route needs at least these fields, machine-readable:

- set ID, and the candidate's model folder and safetensors SHA-256;
- the pinned run record's path and SHA-256 (for Q2);
- the code manifest: sorted `{path, sha256}` for every `.py` under `backend/app/` and `scripts/`, plus the commit SHA;
- the rules W1–W3 and W5 as numbers, and which W5 run statistic decides (median or worst run; P-d leaves this to P5);
- the path and SHA-256 of the W5 benchmark result (3 runs, taken when P5 is drafted);
- `calibrator: none`, `threshold: none`, `supplementary_set: none`.

## 4. Output

- **Location:** fixed, derived from the set ID (for example `artifacts/evaluations/<set_id>/preregistered_run/`),
  never chosen by the caller, and refused if it exists. Written through a staging folder and published whole, as
  `eval_pipeline._publish` does today.
- **`evaluation.json`:** IDs, counts and aggregates only, never text. It records the step 3–8 hashes, the metrics,
  the verdicts and the disclosures in §6.
- **Per-member predictions:** comment ID, predicted label and its "uncalibrated model score" only. See open question
  F.

## 5. Metrics and verdicts

Computed by the evaluation functions added in Batch 1 (Wilson intervals, ECE with 10 bins, log loss, Brier, the
reliability table, W1–W3 verdicts, per-source counts), plus the existing label metrics: macro and weighted
precision, recall and F1, per-class precision, recall, F1, support and predicted count, the confusion matrix, and the
mixed row and column.

- **W1–W3:** point estimates, as approved. Wilson 95% intervals are printed beside them and never decide anything (O1).
- **W5:** copied from the pinned benchmark result, using the statistic fixed in P5. The route does not time
  anything itself.
- **Calibration:** descriptive only (P-a). Scores are labelled "uncalibrated model score" (P-b).
- **Accuracy** is labelled "balanced-set accuracy" (O2). No real-world accuracy claim is made.
- **Overall result:** "MEETS W1–W3 AND W5" or "TARGET NOT MET ON INDEPENDENT EVALUATION" (protocol §9), with every
  missed rule named.

## 6. Disclosures written into every result

The data-use notice; the usage-terms line for each contributing source decision record; record counts per source
decision record; the independence claim with the operational 31 December 2018 boundary stated as not a proven
cutoff; the code-version limitation (`xlmr_tv_v1_en_01_code_version_limitation.md` §2.5); `metrics_reliable` and the
sample warnings; and the statement that overall metrics say nothing about the mixed breakdown.

## 7. What the route never does

Score a second model (no comparator on the fresh set); choose a model, epoch, calibrator or threshold; read training
or validation text; read labels outside steps 5–11; run twice for one set (§4, and open question B); fall back to
`training_provenance.json`; write into the model folder or `data/`.

## 8. Dependencies

| Needs | Status |
|---|---|
| P11: registry built, pinned and activated by the owner | Builder in Batch 1; activation is owner-only |
| P6: freeze writes the P5 SHA-256, per-source entries, order key and cutoff into the manifest | Not started (Batch 3) |
| Batch 1 metric functions | Batch 1 |
| P5 file format with the §3 fields | Not designed |
| Q9: where `eval_readiness` lives | Open |

## 9. Tests it would need (synthetic data only)

One test per refusal in §2; a passing run with a fake model on a synthetic frozen set; no text in any output; a
second run on the same set refuses; a code-manifest change refuses; a run record with a matching ID or hash refuses.

## 10. Open questions for the owner

| # | Question | Recommendation |
|---|---|---|
| A | A new subcommand in `scripts/eval_pipeline.py`, or a separate script? | Subcommand, to reuse its input checks and atomic publish |
| B | One run per set: is a fixed output path that refuses if present enough, given that a local tool cannot stop someone copying the set? | Yes, plus registering the set in the consumed registry right after the run (sequence step 7). State the limit in the report |
| C | May this route, and only this route, load a model whose status is `research_only`? | Yes. That is what the O4 split implies; production approval stays gated by O4(b) |
| D | W5: read the pinned benchmark result, or time the model during the run? | Read the pinned result, so the scoring run does not depend on machine load at that moment |
| E | Commit SHA check: run `git rev-parse HEAD`, or read `.git` directly? | `git rev-parse HEAD` plus `git status --porcelain` on the pinned files |
| F | Per-member predictions: write them (ID, label, score) or aggregates only? | Write them, inside the same published result, since protocol §6 allows IDs after the run |
