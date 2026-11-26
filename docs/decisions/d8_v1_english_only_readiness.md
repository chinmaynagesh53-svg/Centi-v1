# D8: Centi V1 readiness is English-only

- **Decision number:** D8. It follows D1–D7 in `m18_data_strategy_decisions.md`.
- **Approval date:** 2026-11-20
- **Status:** approved by the project owner
- **Amends:** M18 decisions D3 (languages) and D6 (Hindi scope), for V1 readiness only. The M18 record is
  kept unchanged as the historical record.

## Decision

**Centi V1 readiness is English-only.**

### V1 requirements

| Requirement | Value |
|---|---|
| Overall minimum | **400** eligible records (`MIN_TRAINING_ROWS`, unchanged) |
| Per sentiment label | **200** independently verified records each for positive, negative, neutral and mixed (`NEEDED_PER_LABEL`, unchanged) |
| Language | **200** independently verified **English** records (`NEEDED_PER_LANGUAGE`, unchanged, applied to `en`) |
| Held-out validation and test | Unchanged. At least **30** per label in validation and in test, and at least 30 English records in test covering every label (`MIN_EVAL_PER_LABEL`, `MIN_EVAL_PER_LANGUAGE`, `assess_adequacy()`) |
| Safeguards | All existing privacy, provenance, permission, adjudication, independent-review, duplicate and leakage safeguards stay in force |
| Single-reviewed records | Still **excluded** from independently verified training data and protected evaluation (M18 D7) |

Because each of the four labels needs 200 English records, V1 still needs at least **800** eligible English
records in practice. M18 D1 described the same figure across all languages.

### Future multilingual release

The original M18 requirements are **retained**, not deleted, for a later multilingual release:

- English, Spanish, Russian and Hindi each need **200** independently verified records (M18 D3).
- Each sentiment label needs **200** independently verified records (M18 D2).
- The existing multilingual evaluation and reporting requirements still apply: per-language metrics,
  pooled and per-language mixed metrics, and "insufficient data" marking (M18 D4–D6; development instructions §4–5).

**Spanish, Hindi and Russian are deferred from V1 readiness. They are not validated, not ready, and no
performance claim may be made for them.** Any result reported for them must still be labelled
"insufficient data" until the multilingual requirements are met.

## What changes and what does not

This amendment changes **only the V1 language scope**:

- It does **not** reduce the overall minimum, the per-label minimum or the 30-per-split held-out minimums.
- It does **not** relax independent verification, or any privacy, provenance, permission, owner-accepted-risk
  disclosure, adjudication, duplicate or leakage safeguard.
- Non-English records are **never counted as English**. Under V1 they are reported separately as outside
  scope, and they count toward no V1 minimum.
- It approves no record, source, licence or dataset, and it does not make any dataset ready.

## Implementation

`scripts/annotation_readiness.py` has two named policies (`POLICIES`):

| Policy | Languages required | Use |
|---|---|---|
| `v1` (default) | `en` | V1 readiness |
| `multilingual` | `en`, `hi`, `es`, `ru` | the future multilingual release (`--policy multilingual`) |

Under each policy, the audit:
1. Decides eligibility exactly as before.
2. Keeps only the eligible records in the policy's languages, and reports the rest as "outside this policy's
   languages (not counted, not validated)".
3. Applies the unchanged checks to what remains: 400 overall, 200 per label, 200 per required language, the
   validator, the stratified split and held-out adequacy.

Cross-file duplicate checks still cover every input file in every language.

`scripts/eval_set.py preview|freeze --language en` already applies the same English-only filtering. Its
default with no `--language` is unchanged: all four languages.

---

*Publication note:* in this published copy, references to the project's internal development instructions, which are not included in this publication, have been reworded, and some citations of them removed. These edits do not change any decision, date, status or authority recorded here. Where this record says that a record or section is kept unedited or unchanged, it refers to the project's internal records, not to these publication edits.
