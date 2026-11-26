# Centi V1 English: acceptance target and evaluation policy

- **Owner decision date:** 2026-11-22 (recorded by the improvement task of that date)
- **Status:** owner-defined requirement. Do not lower it, and do not replace it with another metric.

> Permission disclosure: permission not obtained; used under the project owner's accepted risk for non-commercial education. The data, and models trained on it, must not be redistributed.

## Target

**Minimum validation accuracy = 0.90** for the four-class overall sentiment model, measured on the 165
validation records of `data/splits/split_v1_en_01.json`.

- Accuracy is the primary owner-defined target. Macro F1, weighted F1, macro and per-class precision and
  recall, and confusion matrices are always reported beside it.
- A candidate "meets the target" only if its validation accuracy is at least 0.90. Accuracy and macro F1 are not
  interchangeable: a candidate whose accuracy meets the target while macro F1 is much lower is reported as such.
- No per-class numeric thresholds exist. None are invented here; they need a future owner decision.

## What the target can and cannot show

- The validation part also chooses configurations, epochs and candidates. A validation score is therefore
  **optimistic**: it is a development result, not an independent performance estimate.
- The protected test set (`eval_v1_en_01`, 165 records) was **consumed** on 2026-11-21 by the one protected
  evaluation of `tfidf_logreg` (accuracy 0.8364, macro F1 0.8402). It is never used again for tuning, retraining,
  candidate selection, calibration, thresholds or repeated comparisons, and it cannot independently confirm a
  0.90 result.
- An unbiased confirmation of any new candidate needs a **fresh** independent evaluation set, built with the same
  two-annotator, adjudication, permission and freeze safeguards. It must not be assembled from convenient records.

## Language scope

V1 readiness is English-only (decision D8, `d8_v1_english_only_readiness.md`). Hindi, Spanish and Russian are
deferred to the multilingual release; no claim is made for them.

## Missing criteria that need an owner decision

- Per-class floors (e.g. minimum recall for `positive` and `mixed`).
- Probability calibration requirements, if confidences are shown to users.
- Latency, memory and model-size limits for serving.
- Mixed-breakdown acceptance criteria (evaluated separately from the four-class model).
- How a fresh independent evaluation set will be created and how often it may be used.

---

*Publication note:* in this published copy, references to the project's internal development instructions, which are not included in this publication, have been reworded, and some citations of them removed. These edits do not change any decision, date, status or authority recorded here. Where this record says that a record or section is kept unedited or unchanged, it refers to the project's internal records, not to these publication edits.
