# M18 data strategy decisions

- **Approval date:** 2026-11-18
- **Status:** approved by the project owner
- **Scope:** data collection targets and how evaluation results are reported for Centi V1

These decisions set targets and reporting rules. **They do not authorise any dataset source or licence.** No
threshold, code, test, dataset, manifest or model was changed by this record. Any future change to code or to
a threshold needs its own separate decision.

## Business model

**Centi V1 is a non-commercial project.**

Implication: sources whose licences allow non-commercial use may now be considered. Being considered is not
approval. Each source still needs its licence and the provenance of its original data verified first (see
"Sources and licences" below).

## Decisions

| # | Topic | Decision |
|---|---|---|
| D1 | Overall minimum | Keep the existing 400-record code floor (`MIN_TRAINING_ROWS = 400` in `scripts/validate_dataset.py`). Document **800 as the effective minimum** under the current per-label and per-language requirements. |
| D2 | Sentiment labels | Keep **200 independently verified records per label**: positive, negative, neutral and mixed. |
| D3 | Languages | Keep **200 independently verified records per language**: English, Spanish, Russian and Hindi. |
| D4 | Language × label cells | Keep **60 records per cell as a collection planning target**, not a release-readiness gate. Report cell-level metrics with their sample counts and limitations. |
| D5 | Mixed sentiment evaluation | The **primary measure is mixed sentiment metrics pooled across languages**. Report per-language mixed metrics separately, with sample counts. Mark insufficient samples honestly. |
| D6 | Hindi scope | **Hindi stays in V1 scope.** Until there is enough independently verified Hindi data, report Hindi performance as "insufficient data". **Do not weaken** the existing readiness or evaluation gates. |
| D7 | Single-review records | Keep single-review records **excluded** from independently verified training data and protected evaluation. They can enter the independently verified pool only after a genuine blind second review that passes the normal approval workflow. |

## Rationale and implications

**D1, overall minimum.** Four labels × 200 and four languages × 200 each require at least 800 records. That
makes the 400 floor non-binding in practice. Leaving the code unchanged avoids a threshold change; the
800 figure is the number to plan collection around.

**D2 and D3, per label and per language.** At 200 records and a 70/15/15 split, each label and language gets
about 30 records in the test split. That matches the existing minimum of 30 per label and per language in
evaluation. Fewer records would make per-label and per-language metrics too noisy to compare the two models
fairly.

- *Collection:* mixed and neutral comments are expected to be the scarcest labels. Collection must actively
  look for them without biasing the sample (see "Collection" below).

**D4, language × label cells.** 60 per cell fills the 16 cells evenly enough to reach D2 and D3. At about 9
test records per cell, cell-level metrics are indicative only.

- *Evaluation:* every cell-level result shows its sample count and is labelled indicative.
- The existing code check is unchanged: every language must have at least one record of each label in the
  test split.

**D5, mixed evaluation.** Mixed is the hardest and scarcest label. Pooling across languages gives the most
reliable mixed measure.

- *Evaluation:* per-language mixed results are still reported, each with its sample count.
- Any per-language result based on fewer than 30 test records is marked "insufficient sample". Such results
  are never hidden or dropped.

**D6, Hindi.** Hindi remains a V1 language, and the gates stay as they are. Consequences:

- Until Hindi reaches the per-language requirement, the readiness checks will keep reporting Hindi as a
  blocker. That is the intended outcome, not a fault to work around.
- Hindi results are reported as "insufficient data" rather than as supported performance.
- *Collection:* Hindi needs a source with verified permission and native-speaker annotators. Neither exists
  yet.

**D7, single-review records.** A record labelled by one person has not been independently checked. Counting
it as verified would overstate data quality and could leak unverified labels into protected evaluation.

- `approved_single_review` records stay out of the independently verified count and out of any frozen
  evaluation set.
- They move into the verified pool only after a blind second review through `scripts/second_review.py` and
  normal adjudication.

## Sources and licences

- **No dataset source is approved by this record.**
- The public dataset candidates identified in M18 remain **unapproved** until both of the following are
  verified for each one:
  - its licence;
  - the provenance of its original data.
- Records still need `permission_status` of `granted` or `licensed` before they can be used for training (see
  `docs/annotation_workflow.md`). Since 2026-11-19, a record may instead carry a registered, disclosed
  `owner_accepted_risk` (`docs/decisions/permission_owner_accepted_risk.md`); that is not permission, and it
  does not replace the licence check for the public dataset candidates above.

## Collection and evaluation rules that stay in force

- **Privacy:** privacy review must be completed before a record goes to a second annotator.
- **No AI-generated comments:** comments must not be generated or rewritten with AI tools.
- **No external models:** real data is never sent to external model providers.
- **Unchanged gates:** the existing readiness and evaluation gates are unchanged.

## What this record does not do

- It does not change the project's development instructions, code, tests, thresholds, datasets, manifests, models or Supabase.
- It does not approve any external dataset, licence, pilot or collection activity. Each of those needs
  separate approval.

---

*Publication note:* in this published copy, references to the project's internal development instructions, which are not included in this publication, have been reworded, and some citations of them removed. These edits do not change any decision, date, status or authority recorded here. Where this record says that a record or section is kept unedited or unchanged, it refers to the project's internal records, not to these publication edits.
