# Centi V1 English: acceptance criteria for the fresh independent evaluation

- **Prepared:** 2026-11-22. **Updated:** 2026-11-22 (working criteria set by the owner's task of that date).
  2026-11-23: O4 decided (split into O4(a) and O4(b)); §3, §7 and the new §8 amendment section changed
  (`xlmr_tv_v1_en_01_o4_split.md`). 2026-11-23: P5 readiness decisions (O1, O2, O3 decided except P-e); §7 and §8
  changed (`v1_en_p5_readiness_decisions.md`). Sections 2 to 6 keep their original wording.
- **Status of this document:** three kinds of statement, always labelled:
  - **WORKING — AUTHORISED FOR PLANNING.** Set by the project owner on 2026-11-22 for planning the fresh
    independent evaluation. These are the pass/fail rules the evaluation will apply. They are not a release
    approval, and they do not select or promote any model.
  - **PROPOSED — OWNER APPROVAL REQUIRED.** Additional requirements recommended here but not yet approved.
  - **OPEN — OWNER DECISION.** Questions the owner has not decided.
- **Scope:** the English-only V1 four-class overall classifier (D8). The mixed-sentiment breakdown is a separate
  capability, evaluated separately.
- **Data disclosure:** every result below comes from records that are `owner_accepted_risk`: *permission not obtained; used under the project owner's accepted risk for non-commercial education. The data, and models trained on it, must not be redistributed.*
- **No fresh evaluation set exists.** No model has passed, or been run on, an independent evaluation since the
  protected set was consumed. XLM-R's 0.9152 is a validation result only.
- **Companion documents** (all in `docs/evaluation/`): `v1_en_fresh_independent_evaluation_protocol.md`,
  `v1_en_annotation_guide.md`, `v1_en_adjudication_guide.md`, `v1_en_dataset_readiness_checklist.md`, and the blank
  templates in `templates/`.

## 1. Already approved before this document (unchanged)

| Requirement | Source |
|---|---|
| Four mutually exclusive labels: positive, negative, neutral, mixed; one label per comment | Development instructions §2 (not published) |
| Mixed breakdown only for overall `mixed`, evaluated separately; never invented text | Development instructions §3, §5 (not published) |
| TF-IDF + LR versus XLM-R comparison on the same data and split; selection never by accuracy alone; one production model | Development instructions §5 (not published) |
| V1 readiness is English-only; hi/es/ru deferred, no claim made for them | D8 |
| 200 independently verified records per label; ≥30 per label in validation and test (`MIN_EVAL_PER_LABEL`) | M18 D2, D8 |
| Single-reviewed records are excluded from verified training and protected evaluation | M18 D7 |
| `owner_accepted_risk` is not permission; disclosed everywhere; relaxes no safeguard | `permission_owner_accepted_risk.md` |
| **Minimum validation accuracy = 0.90**, with macro F1, weighted F1, per-class P/R/F1 and confusion matrices always reported beside it | `v1_en_acceptance_target.md` |
| The protected set `eval_v1_en_01` is consumed and is never used again | `v1_en_acceptance_target.md` |

## 2. Working acceptance criteria — WORKING — AUTHORISED FOR PLANNING

All are measured **once**, on the fresh independent English set (400 records, 100 per label), for the single
pre-registered primary candidate (section 3). Each rule is a **point-estimate** rule: the measured value is compared
with the threshold. Intervals are always reported (section 4) but are not pass/fail rules.

| # | Criterion | Working threshold |
|---|---|---|
| W1 | Overall accuracy on the fresh independent set | **≥ 0.90** |
| W2 | Recall, each class | positive **≥ 0.85**, negative **≥ 0.85**, neutral **≥ 0.85**, mixed **≥ 0.85** |
| W3 | Mixed class | recall **≥ 0.85**, precision **≥ 0.80**; mixed confusion patterns and errors reported separately (row and column of the confusion matrix, where mixed errors went, error categories, counts) |
| W4 | Confidence | XLM-R confidence scores are **not** presented as calibrated probabilities. A probability claim needs calibration evidence from an approved, independent process. A confidence-based review threshold may only be used if it is documented and frozen **before** the evaluation |
| W5 | CPU performance and resources | single comment p95 **≤ 500 ms**; 1,000-comment batch **≤ 5 minutes**; model load **≤ 60 s**; peak memory **≤ 2.5 GB**; model files **≤ 1.5 GB** |
| W6 | Mixed-sentiment breakdown | a **separate capability requirement**. It cannot be claimed to pass until a valid extraction method and human-marked evaluation spans exist. No component labels or spans are invented |
| W7 | Primary candidate | one candidate, frozen before evaluation (section 3) |
| W8 | Set design | 400 records, 100 per label, English, two blind annotators plus a separate adjudicator, used once |

**Outcome rule.** The primary candidate meets the working criteria only if W1, W2, W3 and W5 all hold. W4 and W6 are
reported; they do not make the classifier pass, and neither may be claimed as passed without its own evidence.
Meeting the working criteria is not production readiness and not a model selection.

## 3. Pre-registration of the primary candidate — WORKING — AUTHORISED FOR PLANNING

- **Proposed primary candidate:** XLM-R, epoch 8 of 10 (`artifacts/evaluations/xlmr_tv_v1_en_01`, checkpoint
  sha256 `88c61b5e…a990`). It is the primary candidate **subject to** the checks in protocol §6 and checklist
  item 13, as decided on 2026-11-23 (O4, section 8): the evaluation identity and research-readiness checks (O4(a))
  must pass before pre-registration. It has no production `training_provenance.json`, so the backend loads it as
  research-only; machine-generated production provenance and production readiness (O4(b)) are required before any
  production approval, not before pre-registration. Passing O4(a) does not authorise production use.
- **Logistic Regression** (`tfidf_logreg`, `908b224c…ad0b`) is documented as a **historical reference only**: its
  validation result (0.8303) and its consumed protected-set result (0.8364). It is not run on the fresh set and
  cannot be chosen because of it.
- **The fresh evaluation is not a model choice.** It is never used to pick whichever model scores better.
- **Nothing is tuned on it:** no training, calibration, threshold, epoch or configuration choice may use fresh-set
  results.
- **If the primary candidate fails, the set is consumed.** Any new candidate-selection cycle (a different model, a
  retrained XLM-R, another epoch, a new calibrator) needs another independent evaluation set.
- No model is registered or promoted by this document.

Note on the model-comparison requirement: the two-model comparison (accuracy, per-class metrics, speed, size) is already documented on
validation (`logs/v1_en_improvement_run_01.md`). The fresh set confirms one pre-registered candidate; it does not
repeat the comparison.

## 4. Statistical reporting — WORKING — AUTHORISED FOR PLANNING

- **Intervals are always reported.** Wilson 95% intervals for accuracy and for each class's recall, with the
  sample counts.
- **Pass/fail uses the point estimates** in section 2. A lower bound of an interval is never silently turned into a
  further pass/fail rule. Whether to add one is open decision O1.
- **What 400 balanced records can and cannot show.**
  - 100 per class gives useful class coverage: a measured recall of 0.85 has an interval of about 0.767–0.907.
  - It does **not** make a 90% accuracy result statistically decisive. A measured 0.90 at 400 records has an
    interval of about 0.867–0.926. A model whose true accuracy is exactly 0.90 measures below 0.90 about 46% of the
    time; one whose true accuracy is 0.92 does so about 6% of the time.
- **Balanced is not real-world.** With 100 per class the set measures performance on a balanced distribution. Real
  comment streams have different label proportions (for example far more neutral or positive than mixed), so
  balanced-set accuracy is not necessarily production accuracy. Results are reported as **balanced-set
  accuracy**, with macro F1 beside it, and no re-weighting.
- **If a real-world accuracy claim is needed** (prevalence-weighted), a separate representative-distribution
  evaluation is recommended: a set sampled in natural proportions from the intended source (open decision O2).

## 5. Evidence today (validation unless stated; 165 records: 44 positive, 49 negative, 36 neutral, 36 mixed)

| Measure | XLM-R (epoch 8) | TF-IDF + LR (C=4) | TF-IDF + LinearSVM (C=0.3) |
|---|---|---|---|
| Accuracy | **0.9152** (151/165; Wilson 95% CI 0.863–0.949) | 0.8303 | 0.8242 |
| Macro F1 | 0.9160 | 0.8302 | 0.8254 |
| Recall positive / negative / neutral / mixed | 0.955 / 0.857 / 0.889 / 0.972 | 0.750 / 0.857 / 0.806 / 0.917 | 0.750 / 0.857 / 0.833 / 0.861 |
| Precision positive / negative / neutral / mixed | 0.875 / 0.955 / 0.941 / 0.897 | 0.846 / 0.824 / 0.806 / 0.846 | 0.892 / 0.778 / 0.811 / 0.838 |
| Independent (protected) evaluation | **none** | accuracy 0.8364, macro F1 0.8402 (set now consumed) | none |
| Calibration (ECE, 10 bins) | 0.087 uncalibrated; 98% of predictions ≥ 0.9 confidence, its least confident error was at 0.96 | 0.171 uncalibrated, 0.060 after temperature scaling (T = 0.464, fitted on training out-of-fold) | no probabilities |
| Single comment, median / p95 | 113 ms / 162 ms | 1.1 ms / 1.8 ms | not servable |
| 1,000 comments (batch) | 110 s | 0.25 s | — |
| Peak memory | 1.87 GB | 207 MB | — |
| Model on disk | 1.13 GB (1.11 GB weights) | 2.0 MB | — |
| Load time | 35 s | 0.13 s | — |

Test machine: Intel i3-1005G1 (2 cores, 4 threads), 7.75 GB RAM, CPU only, one measurement run.

**What this evidence does not show.** The 0.9152 is optimistic: the same 165 validation records chose the epoch
and ranked 14+ candidates. It is not independent, not production readiness, and says nothing about Hindi, Spanish,
Russian or the mixed breakdown. XLM-R's validation figures would meet W2 and W3, and its measured resources meet W5,
but only the fresh set can show whether W1–W3 hold independently.

## 6. Additional proposed requirements — PROPOSED — OWNER APPROVAL REQUIRED

| # | Proposal | Why |
|---|---|---|
| P-a | **Calibration acceptance: ECE (10 bins) ≤ 0.05 on the fresh set**, and in every confidence band holding ≥ 20 records, accuracy within 0.10 of the band's mean confidence; log loss and Brier reported. Any calibrator is fitted on training or validation data only and frozen with its hash before the set is frozen | XLM-R's ECE is 0.087 and its errors score ≥ 0.96, so raw confidence misleads. Stricter values (for example ≤ 0.02) cannot be measured reliably on 400 records |
| P-b | Until P-a is met, confidence is shown as an "uncalibrated model score", or hidden. The current export (`confidence` column) is unchanged until a separately approved engineering task | W4 forbids probability claims; it does not say how the score is displayed |
| P-c | Inter-annotator agreement: Cohen's kappa **≥ 0.70** before the set is frozen; below it, the guide or annotation is reviewed | Low agreement means the gold labels themselves are unreliable |
| P-d | Performance limits (W5) are measured at least 3 times on hardware no faster than the test machine; median and worst run reported | The current figures come from one run on one machine |
| P-e | Breakdown criteria, once W6 can be tested: 0 invented or altered text; portion-label accuracy ≥ 0.85; positive and negative portion coverage ≥ 0.80; neutral portions and flagged rate reported | Gives W6 a measurable pass rule |
| P-f | Fall-back minimum size: if collection cannot reach 400, the set may be frozen at no fewer than 240 (60 per label) only with a recorded owner decision | Below 60 per class the recall floors are mostly noise (a measured 0.85 at 60 has an interval of about 0.74–0.92) |

## 7. Open owner decisions — OPEN — OWNER DECISION

| # | Decision | Notes |
|---|---|---|
| O1 | Whether a confidence-interval lower bound (for example accuracy lower bound ≥ 0.85) becomes an additional pass rule | **DECIDED 2026-11-23: no additional rule**; intervals always reported (section 8). Original note: not approved. Until decided, point estimates only |
| O2 | Whether a real-world (prevalence-weighted) accuracy claim is needed, and so a separate representative-distribution evaluation | **DECIDED 2026-11-23: deferred**; "balanced-set accuracy" only (section 8). Original note: balanced-set accuracy is not a production-accuracy claim |
| O3 | Approval of P-a to P-f | **DECIDED 2026-11-23 except P-e** (section 8): P-a descriptive only, P-b, P-c, P-d, P-f approved; P-e still PROPOSED |
| O4 | XLM-R production provenance (`training_provenance.json`) and readiness check before pre-registration | **DECIDED 2026-11-23: split** into O4(a) evaluation identity and research-readiness checks before pre-registration, and O4(b) machine-generated production provenance and production-readiness checks before production approval (section 8). Original wording kept in the first column |
| O5 | The new English source, the permission basis per record, and the annotators and adjudicator | No source, records or people are arranged |
| O6 | The `eval_set.py` freeze-mode change that lets a whole disjoint batch be frozen (protocol P6) | Code change; not authorised yet |

The owner records each decision (approved / changed / rejected, date) in a new decision file or in an amendment
section of this one. `v1_en_acceptance_target.md` is unchanged: it remains the approved validation target and the
record that the protected set is consumed.

## 8. Amendments — owner decisions recorded

### O4, decided 2026-11-23 — APPROVED

Record: [xlmr_tv_v1_en_01_o4_split.md](xlmr_tv_v1_en_01_o4_split.md). For XLM-R epoch 8 (`88c61b5e…a990`) only:

| | Requirement | Must pass before | Status |
|---|---|---|---|
| O4(a) | Evaluation identity (model file hashes match the recorded ones) and research-readiness check (loader reports `research_only`) | Pre-registration (P5) | NOT ATTEMPTED |
| O4(b) | Machine-generated production provenance (never hand-written) and production-readiness check (loader reports `ready`) | Any production approval | NOT MET; no route exists for this checkpoint today |

Passing O4(a) does not authorise production use. A fresh-evaluation result stays research-only until O4(b) is met and
a separate owner production decision is recorded. This decision runs no check and authorises no engineering step.

### P5 readiness decisions, decided 2026-11-23 — APPROVED

Record: [v1_en_p5_readiness_decisions.md](v1_en_p5_readiness_decisions.md). In summary:

| Item | Decision |
|---|---|
| W1–W3, W5 | Binding pass rules for the primary set (no longer working-only) |
| P-a | Not a pass rule; calibration metrics reported descriptively |
| P-b | Approved as policy; implementation separate |
| P-c | Approved; below kappa 0.70 the set is not frozen |
| P-d | Approved: 3 runs on the i3 test machine, synthetic 128-token text |
| P-e | Still PROPOSED |
| P-f | Approved; reduction decided from collection counts only, before the freeze |
| O1 / O2 | No additional rule / deferred ("balanced-set accuracy") |
| Calibrator, threshold, supplementary set | None in this cycle |
| Pretraining cutoff (XLM-R) | 31 December 2018, a conservative operational boundary, not a proven exact cutoff; primary records need a post date of 2019-01-01 or later |

It also records Q1–Q5 and the quota-selection safeguards C1, C2 and D1–D4. It authorises no engineering, and P6, P8,
P9 and P10 remain not authorised.

---

*Publication note:* in this published copy, references to the project's internal development instructions, which are not included in this publication, have been reworded, and some citations of them removed. These edits do not change any decision, date, status or authority recorded here. Where this record says that a record or section is kept unedited or unchanged, it refers to the project's internal records, not to these publication edits.
