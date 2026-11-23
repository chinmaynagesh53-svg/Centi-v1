# English Dataset Readiness (M21.2, updated M21.3)

**Date of assessment:** 2026-11-19 (M21.2 counts; M21.3 duplicate check, evaluation requirements and plan, same day)
**Source dataset:** `data/annotations/working/review_16_independent_verified.csv` (260 records, all languages; 103 English)
**Version:** sha256 `99d28610391fb6cc0d7b4a6061a64963cfb80f36336898af9cd0769cf6a35e21`, 204,513 bytes
**Permission register:** `data/permissions/permission_verifications.csv`. **It does not exist.**
**Method:** read-only. The counts come from the existing code (`assess()`, `pipeline_counts()` and `permission_verified()` in `backend/app/services/annotation.py`) and from `scripts/eval_set.py preview --language en`. Duplicate checks compare `comment_id` values only; no text was compared or printed. No dataset, permission field, rule or threshold was changed.

> **No protected evaluation set has been frozen.** No `eval_set.csv` or evaluation manifest exists for English or any other language. No model has been trained, evaluated or selected on this data.

This report keeps two questions apart:

- **Annotation readiness:** is the label trustworthy? It must be approved by two independent annotators and pass every check.
- **Permission eligibility:** may the record be used for training or evaluation? It needs a valid entry in the permission register. The working file's `permission_status=granted` was set by the importer and is **not** evidence.

## 1. Record identity and cross-file duplicates (M21.3)

Each record's identity is its `comment_id`; the code checks for duplicate text separately (see section 5). In the working file, every English record has a non-blank ID and no ID repeats, in English or in any other language.

**Where the English records come from.** The working file combines two sources that share no IDs:
- `data/annotations/twitter_x_196_batch.csv` (196 records) supplies **all 81** independently verified English records.
- `data/datasets/twitter_x_reviews_pilot.csv` (64 records) supplies the 22 other English records: **20 pending and 2 rejected**.

**Duplicate IDs across files.** I checked every other CSV under `data/`, 56 files in all, by ID only. The same English IDs appear in many of them, but always as the same record:
- every `review_NN` working file and its `_pre_update` copy;
- the `independent_*` files;
- the review and adjudication worksheets;
- the privacy and provenance logs.

These files are numbered snapshots of one record lineage. Each is a later copy of the same records, not a second record. No file contains a duplicated ID within itself, and none uses an English ID for a different language.

**Duplicates that are the same comment under two IDs.** IDs cannot detect these. An earlier text-based audit (`scripts/audit_cross_batch_duplicates.py`, 2026-11-16, see `docs/backend.md`) found 8 pilot↔batch pairs, 2 of them English (each an English pilot record and its English batch copy; IDs are not repeated here). In the current working file, both pilot copies are **rejected** and both batch copies are among the 81 verified records. Each of these comments is therefore counted once. The 2 rejected English records are exactly these pilot copies.

**Effect on the reported counts: none.** The counts are confirmed as unique records:

| | Unique English records |
|---|---|
| In the working file | **103** |
| Independently verified | **81** (positive 29, negative 22, neutral 19, mixed 11) |
| Pending | **20** |
| Rejected (duplicate pilot copies) | **2** |
| Verified records whose ID also appears as a different record in another file | **0** |

## 2. English annotation counts by review status

| Status | positive | negative | neutral | mixed | Total |
|---|---|---|---|---|---|
| Independently verified (`approved`, two independent annotators, all checks pass) | 29 | 22 | 19 | 11 | **81** |
| Approved but not independently verified (`approved_single_review`) | 0 | 0 | 0 | 0 | **0** |
| Pending: one annotator only, no final label | (4) | (15) | (0) | (1) | **20** |
| Rejected | – | – | – | – | **2** |
| Other statuses | – | – | – | – | **0** |
| **All English records** | | | | | **103** |

- **Pending:** the figures in brackets are the first annotator's provisional labels. They are not approved labels and must not be counted as annotations.
- **Rejected:** these 2 records have no labels. They also lack `permission_status` and `anonymized`. That doesn't matter, because rejected records are excluded.
- **Blocked approvals:** no English record is marked approved yet fails a check.

## 3. English permission eligibility (existing logic)

| Count | Records |
|---|---|
| English independently verified annotations | 81 |
| English permission-verified records | **0** |
| English training-eligible records | **0** |
| English evaluation-eligible records | **0** |
| Independently verified, awaiting permission verification | 81 |

**Why the eligible counts are 0:** all 81 verified records carry `permission_status=granted`, but that value came from the importer. Eligibility requires a register row for each record with:

- matching `permission`;
- non-empty `evidence` and `verified_by`;
- a valid `verified_on` date.

The register file does not exist, so `permission_verified()` returns false for every record. Training and evaluation eligibility are the same pool (`export_canonical()`). A frozen evaluation set would be carved out of that pool, and the rest would be used for training.

## 4. Existing evaluation requirements (from code; not changed)

| Requirement | Value | Source |
|---|---|---|
| Split | 70% train / 15% validation / 15% test | `DEFAULT_RATIOS`, `backend/app/services/evaluation.py` |
| Random seed | 42 | `DEFAULT_SEED` |
| Stratification | Split separately within each label. Records are sorted by `comment_id`, then shuffled with the seed. Each label's test part gets round-half-up(15% × n) records. | `split_dataset()` |
| Minimum per label | 30 in validation **and** 30 in test | `MIN_EVAL_PER_LABEL`, `assess_adequacy()` |
| Minimum per language | 30 English records in test, with every label present | `MIN_EVAL_PER_LANGUAGE`, `assess_adequacy()` |
| Eligible records needed per label | **200** = ceil(30 ÷ 0.15) | `NEEDED_PER_LABEL`, `scripts/annotation_readiness.py` |
| Eligible records needed for English | **200** | `NEEDED_PER_LANGUAGE` |
| Minimum training rows | 400 eligible, and 400 again after the frozen set is removed | `MIN_TRAINING_ROWS`, `validate_dataset.py`, `eval_pipeline.train` |

The code comments call these thresholds heuristics, not statistical guarantees. For example, `evaluation.py` says: "Heuristics, not guarantees".

**The protected evaluation set.** `eval_set.py freeze --language en` takes the eligible English pool and keeps the **test part** of `split_dataset()` (seed 42) as the frozen set. The other 85% (train and validation parts) form the training pool. The freeze writes:
- `eval_set.csv`;
- `manifest.json`. This holds the selection rule, seed, ratios, languages, the source file's sha256 and the set's sha256. For each member it also holds the `comment_id`, label, language, `text_sha256` and `normalised_text_sha256`.

Both files are written to a staging folder, verified there, then renamed into place. A failed freeze leaves no set.

**How evaluation records are kept out of training** (`scripts/eval_pipeline.py`):
- `train` takes the same eligible pool in the set's languages. It removes every frozen member **by `comment_id` and by normalised-text hash** (Unicode NFC, whitespace collapsed, case folded). It then re-checks the result independently with `eval_set.verify(train=...)`, and refuses if anything overlaps or if fewer than 400 rows remain.
- Each run records:
  - a **split ID** (`<set folder>@<first 12 characters of the manifest sha256>`);
  - the manifest and `eval_set.csv` hashes;
  - the dataset manifest and working-file hashes;
  - the training `comment_id`s and normalised-text hashes.
- `evaluate` refuses a model in any of these cases:
  - it was trained against a different manifest;
  - its training IDs or text hashes overlap the set;
  - the set fails `verify`. This covers a changed file, changed or removed members, members that are no longer eligible in the working file, or a non-canonical set.
- Inside a split, `find_leakage()` refuses a `comment_id` or normalised text that appears in two parts.

**Conditions that must all pass before a real English set can be frozen.** Each is enforced by `freeze` → `training_readiness()` unless noted:
1. The input is an annotation working file. The pool comes from `export_canonical()`: independently approved records that pass every check and have evidence-backed permission. The set must be frozen **without** `--include-single-reviewed`, because the pipeline rejects non-canonical sets.
2. There are at least 400 eligible records, and the pool passes `validate_dataset`, which includes no duplicate IDs and no duplicate normalised text.
3. Each label has at least 200 eligible English records, and English has at least 200 in total.
4. A stratified split is possible. Validation and test each have at least 30 records per label, and test has at least 30 English records covering all four labels.
5. **Procedural, not enforced by `freeze`:** run the cross-file duplicate audit on every source file before any combined working file is frozen. `freeze` calls the readiness check with an empty cross-file list, so it does not run the audit itself.
6. The output is a new folder under `data/` that does not already exist.
7. **Required before training or evaluation, not before freezing:** a `dataset_manifest.py` snapshot that matches every file and passes the provenance check.

`eval_set.py preview --language en` reports these blockers today without writing anything. Its current answer is `ready: false` (section 6).

## 5. Practical English dataset plan

**Current position against the 200-per-class figure.** It is both the M18 planning target (D2, `docs/decisions/m18_data_strategy_decisions.md`) and the `NEEDED_PER_LABEL` freeze gate.

| Class | Verified (unique) | Permission-eligible | Gap to 200 verified | Gap to 200 eligible |
|---|---|---|---|---|
| positive | 29 | 0 | 171 | 200 |
| negative | 22 | 0 | 178 | 200 |
| neutral | 19 | 0 | 181 | 200 |
| mixed | 11 | 0 | 189 | 200 |
| **Total** | **81** | **0** | **719** | **800** |

**Annotation and eligibility counts are separate gates.** A verified annotation means the label can be trusted. Permission verification means the record may be used. A record is usable only when it passes both. Today, 81 English records pass the first gate and none passes the second.

**Minimum eligible records for 30 per class in the evaluation set.** These are arithmetic estimates from the existing split rule:
- **Per class:** the test part of a class with n eligible records holds round-half-up(0.15 × n).
  - n = 196 gives 29;
  - n = 197 gives 30;
  - n = 200 gives 30 test, 30 validation and 140 train.

  The arithmetic floor is therefore 197. The **freeze gate is 200**, and this plan uses 200; it does not lower that threshold.
- **Total, if balanced:**
  - 4 × 200 = **about 800 eligible English records**;
  - which split into about 120 for evaluation (30 per class), about 120 for validation and about 560 for training.

  This also meets the 200-per-language and 400-training-row requirements.
- **Total, if imbalanced:** each class must reach 200 on its own, so the **scarcest class sets the total**. Suppose new data kept the current verified mix, where mixed is 11 of 81 (≈ 13.6%). Reaching 200 mixed would then need roughly 200 ÷ 0.136 ≈ **1,470 eligible English records**, most of them surplus positive, negative and neutral. Targeted collection of mixed and neutral comments is far cheaper than collecting more at random.
- **Collection overhead:** some collected records will never become eligible:
  - some will be rejected (for example, duplicates);
  - some will remain pending;
  - some will lack permission evidence.

  Collect more than the gap. The size of that margin is unknown and depends on the source.

**Estimates, not guarantees.** The split itself is deterministic: for a given eligible count per class, the test count is fixed by the rule above. What is uncertain is whether collection reaches those counts:
- the class mix of new data;
- how many records survive review, duplicate checks and permission verification.

Even 30 records per class in the test part is a reliability **heuristic**, not proof of statistical adequacy. At that size, the 95% confidence interval for a class's recall is about ±11 to ±18 percentage points wide, depending on the recall itself, and 30 mixed comments cannot cover the variety of English mixed sentiment. **The 200-per-class target is not a proven statistical adequacy threshold.**

**Order of work:**
1. **Permission register (needs the user's approval and real evidence).** Record evidence for the 81 verified English records. This cannot change any count in this report except the eligible column, and it can raise that column to 81 at most.
2. **Finish second review and adjudication of the 20 pending pilot records.** Their provisional labels (4 positive, 15 negative, 0 neutral, 1 mixed) would close little of the gap, and none of the neutral gap.
3. **Collect new English data with permission evidence recorded at collection time, targeted by class.** Collect mixed first (gap 189), then neutral (181), negative (178) and positive (171). Each new batch needs:
   - two independent annotations and adjudication;
   - a privacy and provenance review;
   - a cross-file duplicate audit against all earlier sources.
4. **Re-run `eval_set.py preview --language en` after each batch.** Freeze only when it reports `ready: true`, and only into a new folder. Never re-freeze or repair a frozen set.

## 6. Remaining blockers

`eval_set.py preview --language en` reports `ready: false`, with these blockers:
- no eligible records;
- each label has 0 eligible records (about 200 needed);
- English has only 101 active records collected;
- a stratified split is not possible.

| Blocker | Status |
|---|---|
| Permission register missing, so 0 eligible records | Open. Needs the user's approval and real permission evidence. |
| Each class below 200 eligible records | Open. Needs 719 more verified records even if all 81 become eligible. |
| English below 200 eligible records, and only 101 active records collected | Open. |
| Mixed is the scarcest class (11 verified) | Open. Needs targeted collection. |
| 20 pending records awaiting second review | Open. |
| Cross-file audit for future sources | Must run before each new source is combined (procedural). |
| Protected evaluation set | **Not frozen**, correctly so: freeze would refuse. |

**Even with all 81 verified records permission-verified, English would not be ready.** A 15% test part would hold about 12 records: roughly 4 positive, 3 negative, 3 neutral and 2 mixed. That is far below 30 per class, and validation would be the same size. Results on sets that small would be anecdotal.

## 7. Limitations

- **ID checks cannot catch every duplicate.** The M21.3 duplicate check used IDs only. The same comment under two different IDs can only be found by the separate text-based audit, which compares exact and normalised text. That audit was last run on 2026-11-16, and its findings for English are resolved (section 1). Paraphrases and near-duplicates are not detected by any existing check, which leaves a small pool more exposed to leakage between parts.
- **One working file, one point in time.** The counts cover only this file. Two worksheets (`privacy_review_196.csv` and `privacy_review_196_2.csv`) are not UTF-8. Their IDs were read with a Windows code page, and they contain no new English IDs.
- **Pending labels are unreviewed.** The class balance of future records is unknown.
- **Mixed-breakdown evaluation needs span annotations,** which this file does not contain. It is separate from the four-class evaluation planned here.
- **Nothing was trained, evaluated or frozen.** No model results are implied.
