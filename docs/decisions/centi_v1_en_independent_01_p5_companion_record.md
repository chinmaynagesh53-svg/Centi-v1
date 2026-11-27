# Record: P5 pre-registration companion for `centi_v1_en_independent_01` (APPROVED 2026-11-27)

**Date:** 2026-11-27. This record was written on that date. It does not backdate any approval or other record.
**Authority:** the project owner's instruction of 2026-11-27, given in the Claude Code session, to draft the P5 JSON
and this companion record, pinning commit `dd264af`. The owner resolved the earlier P5 decisions listed in §2 on
the same date, and approved P5 on that date (§9). An AI coding assistant drafted both files. It is not a signature.
**Status:** **APPROVED** by the owner on 2026-11-27 (§9). It was a draft until then. This record and the P5 file
authorise no annotation, freeze, evaluation run, registry operation, model selection or production use.
**P5 file:** [`centi_v1_en_independent_01_p5_preregistration.json`](centi_v1_en_independent_01_p5_preregistration.json),
9,953 bytes, UTF-8, LF line endings, SHA-256 `abacfe5e6afa9a6cc1dc2b5a189bf75740ca725c92ba78a9011d496d22a478a7`.
**Decisions applied:** [P5 readiness decisions](v1_en_p5_readiness_decisions.md);
[W5 statistic decision](v1_en_w5_statistic_decision.md); [P12 scoring route decisions](v1_en_p12_scoring_route_decisions.md)
with its addenda (4a companion, B2, M1, P13 review); [O4 split](xlmr_tv_v1_en_01_o4_split.md);
[code-version limitation](xlmr_tv_v1_en_01_code_version_limitation.md); owner decisions B3 and B4 of 2026-11-24
(recorded in the P5 row of `docs/evaluation/v1_en_fresh_independent_evaluation_protocol.md` at `dd264af`).

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

The JSON file holds only the strict fields that `scripts/preregistered_route.py` (`validate_p5`) accepts. This record
holds the supporting text that the JSON schema cannot carry. If the two disagree, the JSON file is what the scoring
route checks.

## 1. Pinned values

| P5 field | Value | Source |
|---|---|---|
| `format` | `centi-preregistration/1` | route `FORMAT` |
| `created` | `2026-11-27` | the same calendar date as the O4(a) record, but later in time: that record was committed in `dd264af` at 00:53 +0530, and P5 was drafted in `a4b9bc9` at 01:03 +0530. Also after the code commits (readiness §5 step 5; O4 split §2). Dated by the owner (§9) |
| `set_id` | `centi_v1_en_independent_01` | owner decision B3 (2026-11-24) |
| `candidate.model_dir` | `artifacts/evaluations/xlmr_tv_v1_en_01/model` | XLM-R epoch 8 |
| `candidate.safetensors_sha256` | `88c61b5e9e5c2d6bf0313f2da521a19411213f1e0051f200242b52ed5ac6a990` | attestation §1 |
| `candidate.metadata_sha256` | `8f8ac8cf7abe614dd2aa542a47ee6ffd1b4846f8c489c7cf4727515c107b694c` | owner decision M1; attestation §1 |
| `run_record` | `artifacts/evaluations/xlmr_tv_v1_en_01/run_record_companion.json`, `b2998476a8be8e79f63ea5b24d31d102a6bc5a33cc56b590cedf691d2edd465d`, normaliser `normalise_for_duplicates` | [companion record](xlmr_tv_v1_en_01_run_record_companion.md) §4; it names the original `run_record.json` `6672dcec…2a7b` |
| `code_manifest.commit` | `dd264af05288ef6396601b7391a8208ec4f85f1b` | owner instruction of 2026-11-27 (§3) |
| `code_manifest.files` | 56 `.py` files under `backend/app/` and `scripts/` | readiness Q1 |
| `libraries` | torch `2.15.0+cpu`, transformers `5.23.0`, scikit-learn `1.9.1`, numpy `2.5.5`, pandas `3.1.1` | P12 decision 6 (§4) |
| `rules` W1–W3 | accuracy ≥ 0.9; every class recall ≥ 0.85; mixed recall ≥ 0.85; mixed precision ≥ 0.8 | readiness §1 |
| `rules.W5_limits` | p95 ≤ 500 ms; 1,000-comment batch ≤ 300 s; load ≤ 60 s; peak memory ≤ 2.5e9 bytes; model files ≤ 1.5e9 bytes | readiness §1 |
| `rules.w5_statistic` | `worst` | W5 statistic decision 1 |
| `w5_benchmark` | `artifacts/benchmarks/w5_xlmr_tv_v1_en_01_controlled_e08e914.json`, `a149892bab46eb5e28507d5cf3ad8a0305c7881be432096b1783060dbc73e591` | owner decision 1 of 2026-11-27 (§5) |
| `calibrator`, `threshold`, `supplementary_set` | `none` | readiness §1 |

Results are reported as "balanced-set accuracy" (readiness O2). Confidence is shown as an "uncalibrated model score".

## 2. Owner decisions of 2026-11-27

1. The controlled W5 result is the pinned W5 evidence. The original pass and the failed rerun are kept and disclosed
   (§5).
2. P5 is a strict JSON file with this separate, dated Markdown companion record for supporting text.
3. The three modified evaluation documents (`v1_en_annotation_guide.md`, `v1_en_dataset_readiness_checklist.md`,
   `v1_en_fresh_independent_evaluation_protocol.md`) and the sentence-type sidecar CSV
   (`docs/evaluation/templates/fresh_v1_en_400_sentence_type_sidecar_v1.csv`) are excluded from this P5 cycle. They
   stay untouched and uncommitted. P5 pins none of them, and none of them is a `.py` file in the code manifest.
4. The code manifest pins commit `dd264af`.

## 3. Code manifest

- **How it was produced:** `.venv/Scripts/python.exe -B scripts/preregistered_route.py draft`, which only prints. Its
  `code_manifest` section was copied into P5 unchanged: the SHA-256 of the raw bytes of every `.py` file under
  `backend/app/` and `scripts/`, sorted by path, and `git rev-parse HEAD`.
- **Commit `dd264af` and `e08e914`:** `dd264af` (parent `e08e914`) adds only two Markdown evidence records. No `.py`
  file differs between the two commits, so the 56 pinned hashes are the same at both. The W5 reruns and the O4(a)
  check ran against `e08e914`; they apply to `dd264af` unchanged.
- **Checks on 2026-11-27, after writing P5:** all 56 files are tracked, with no untracked or modified `.py` file under
  either folder, and each file on disk equals its Git blob. `check_code` passed against the P5 file. It checks the
  hashes, that the commit is an ancestor of HEAD (B2), that `git status` shows no pinned file, and the library versions.
- Hashes of the files the O4(a) check runs: `scripts/classify_csv.py` `781b90a6…3692`, `backend/app/models/loader.py`
  `80da4b5d…2731`, `backend/app/models/xlm_roberta.py` `13f96eb4…056a`. These match the
  [O4(a) record](xlmr_tv_v1_en_01_o4a_readiness_20261127_record.md) §3.

## 4. Library versions

These came from the same `draft` output, which reads installed package metadata (`importlib.metadata`). They agree with
the `.venv` dist-info folder names. The torch and transformers versions match the O4(a) output of 2026-11-27. The
route refuses to run if any installed version differs. A change needs a recorded owner decision and a new P5 file.

## 5. W5 evidence, all three runs disclosed

| # | Result | SHA-256 | Code | Worst of three |
|---|---|---|---|---|
| 1 | `w5_xlmr_tv_v1_en_01.json` (original) | `bd2dea48…68a2` | before `846b2eb` | all five pass |
| 2 | `w5_xlmr_tv_v1_en_01_20261126_e08e914.json` | `5bf80ad8…93e9b` | `e08e914` | three timing measures fail |
| 3 | `w5_xlmr_tv_v1_en_01_controlled_e08e914.json` (**pinned**) | `a149892b…e591` | `e08e914` | all five pass |

All three files are in `artifacts/benchmarks/`. Pinned result 3, worst of three: p95 265.4 ms, batch 182.1 s, load
28.3 s, peak memory 2,063,077,376 bytes, model files 1,129,315,766 bytes. Checked on 2026-11-27:
- format `centi-w5-benchmark/1`, 3 runs;
- `weights_sha256` equals the candidate hash in every run and in the model section;
- the limits equal the approved limits;
- CPU `Intel(R) Core(TM) i3-1005G1`;
- CPU only, and CUDA unavailable in every run.

Pinning result 3 is not a choice of only a favourable result. Result 2 failed under the conditions recorded in the
[W5 reruns record](v1_en_w5_benchmark_reruns_e08e914_record.md): battery power, power-efficiency mode and competing CPU
load. That cause is a hypothesis, not proven. Every report of this evaluation discloses all three results. The route
checks the CPU model only. The owner confirmed on 2026-11-27 that result 3 came from the project's i3-1005G1 test
machine (W5 statistic decision §2; §9).

## 6. O4(a) citation

P5 cites the O4(a) research-readiness check of 2026-11-27 against `e08e914`:
[`xlmr_tv_v1_en_01_o4a_readiness_20261127_record.md`](xlmr_tv_v1_en_01_o4a_readiness_20261127_record.md), committed in
`dd264af`. Result: PASS, `research_only`, `production: false`. P5 is dated no earlier than that record (O4 split §2).
**O4(b) is NOT MET.** The candidate is **RESEARCH-ONLY — NOT APPROVED FOR PRODUCTION**, and nothing in P5 changes
that.

## 7. Accepted limitations carried into P5

- **Training-time code** is unverified. The manifest pins the scoring code only (code-version limitation §2.5).
- **Pin scope:** `backend/__init__.py` and root-level Python files are outside the pin. Later commits to unpinned files
  pass the B2 check (P13 owner review).
- **Check-then-load race:** accepted for this version (P12 addendum 2026-11-26).
- **Route tests** are synthetic only (P13 owner review).
- **P13 accepted gaps:** for example, `truncates()` has not been checked with the real tokenizer (P13 close record §3).
- **O4(a) record:** no archived evidence folder, and no network monitoring (O4(a) record §8).
- **Pretraining cutoff:** 31 December 2018 is an operational boundary, not a proven cutoff (readiness §4).
- **Line endings (risk found 2026-11-27, resolved the same day):** when this record was first committed
  (`a4b9bc9`), `.gitattributes` fixed line endings for `*.py` only. With `core.autocrlf=true`, a later checkout of
  this JSON file could have rewritten it with CRLF, which would change its SHA-256. The route hashes the bytes on
  disk, so the file must keep the exact bytes hashed above. **Resolved** in commit
  `299d85ac8b476f299cebe18b477c73f9dd4249b6`, which adds the rule `docs/decisions/*.json -text` to `.gitattributes`.
  The rule turns off Git's text line-ending conversion for JSON files under `docs/decisions/`, so Git stores and
  writes them byte for byte. Verified after that commit: `git check-attr` reports `text: unset` for the P5 file. The
  committed Git blob and the working-tree file both still have SHA-256
  `abacfe5e6afa9a6cc1dc2b5a189bf75740ca725c92ba78a9011d496d22a478a7`. The file has LF-only line endings and is valid
  JSON. The rule was checked with `git check-attr` and `git ls-files --eol`, not with an actual checkout.

## 8. Not done by this cycle

- The P5 status row in `v1_en_fresh_independent_evaluation_protocol.md` and checklist item 13 are not updated, because
  both files are excluded (§2.3). This record and the P5 file are the P5 status until the owner decides otherwise.
- **Commits (local, not pushed):** when this record was first written, nothing was staged or committed. With
  separate owner authorizations, the following were committed on `main` on 2026-11-27:
  - `a4b9bc979f8a5b48b8273f78d8aa778d6b963138` adds the P5 file and this record;
  - `299d85ac8b476f299cebe18b477c73f9dd4249b6` adds the `.gitattributes` rule `docs/decisions/*.json -text` (§7);
  - `7562f6f867b045f78d503f0711c65a63f31b78a7` records that line-ending safeguard in §7.

  This §8 update is a later change to this record. Its commit is in the Git history. None of these commits changes
  the P5 file, whose SHA-256 is still `abacfe5e…a478a7`, and none of them is pushed.
- No set exists, and nothing has been frozen or evaluated.
- The frozen set's manifest must later record this P5 file's SHA-256. Any edit to the P5 file before then changes that
  hash and requires this record to be updated.
- **Annotation decisions of 2026-11-27 and the deviation from the original P-c wording.** The owner decided the
  following after P5 was approved. They were implemented in code that is **not yet committed**. The P5 file and every
  earlier record are unchanged and stay as historical evidence.
  1. Schema 3 (`centi-annotation/3`) keeps its identifier and grows from 21 to 23 columns. Its single `uncertain`
     column is replaced by `uncertain_1`, `uncertain_2` and `uncertain_adj`, one for each person. Schemas 1 and 2 are
     unchanged.
  2. **Deviation from P-c.** P-c, as approved, says "pre-adjudication Cohen's kappa ≥ 0.70" and does not define its
     categories or population. The code pinned in P5 computed it over `label_1` and `label_2` only. The kappa is now:
     - computed over five categories: positive, negative, neutral, mixed and uncertain;
     - computed over every record with two valid original responses from two different annotators, taken before
       adjudication and before quota selection;
     - inclusive of records that are later rejected;
     - exclusive of incomplete pairs, which are reported separately as a count.

     An adjudicator's uncertainty does not alter the original responses or the kappa. The 0.70 minimum is unchanged.
  3. A record the adjudicator is uncertain about has no final label and must be rejected.
  4. Comparing the first review with source labels stays disabled for evaluation sources. The second-review
     comparison is limited to the coordinator, runs only after both transfers, and reports totals only, with no IDs
     or per-record labels. The independent-review route stays prohibited for schema 3 and for this evaluation set.
  5. **Option A.** The schema 3 working file is the sole authoritative record of annotation decisions.
     - Master-file columns 16–27 (`annotator_1_ref` to `final_gold_label`) stay blank.
     - Nothing back-fills or synchronises them.
     - The freeze refuses a master in which any of them holds a value.
     - The freeze manifest records the working file's SHA-256 (`source.sha256`).

  These changes alter 7 of P5's 56 pinned code files:
  - `backend/app/services/annotation.py`
  - `scripts/eval_selection.py`
  - `scripts/eval_set.py`
  - `scripts/review_worksheet.py`
  - `scripts/second_review.py`
  - `scripts/adjudication.py`
  - `scripts/convert_master_v3.py`

  As a result, P5 no longer passes `check_code`. A superseding preregistration (`…_p5_preregistration_r1.json`) is
  needed after these changes are committed. It will keep P5's candidate, run record, libraries, rules and W5
  benchmark, and take its code manifest from the committed state. Annotation does not begin until the owner has
  reviewed it.

## 9. Owner approval

**Approved on 2026-11-27.** The project owner gave this approval in the Claude Code session in answer to the
consolidated P5 owner-approval review. Their words were: "I approve all three decisions; record the approval in §9".
An AI coding assistant recorded it here. It is not a signature.

1. **Date.** P5 is dated 2026-11-27, the value already in the P5 file's `created` field. That date marks when the
   pinned candidate, code, libraries, rules and W5 evidence were fixed. Every record P5 relies on is dated 2026-11-27
   or earlier, and nothing is approved retroactively. The P5 file was not changed by this approval.
2. **Test machine.** The owner confirms that the controlled W5 result
   `artifacts/benchmarks/w5_xlmr_tv_v1_en_01_controlled_e08e914.json` (SHA-256
   `a149892bab46eb5e28507d5cf3ad8a0305c7881be432096b1783060dbc73e591`) was produced on the project's Intel
   i3-1005G1 test laptop. The file records only the CPU model and machine details (2 cores / 4 threads,
   8,325,779,456 bytes of RAM, Windows 11), not the specific device. The route checks only the CPU model.
3. **P5 approval.** The owner approves P5 `centi_v1_en_independent_01_p5_preregistration.json` (SHA-256
   `abacfe5e6afa9a6cc1dc2b5a189bf75740ca725c92ba78a9011d496d22a478a7`), committed in
   `a4b9bc979f8a5b48b8273f78d8aa778d6b963138`. The approval covers its pinned code at
   `dd264af05288ef6396601b7391a8208ec4f85f1b` and the evidence and accepted limitations in this record.

**Checked before this approval was recorded:**
- The P5 file passed `validate_p5` and `check_code`.
- Its SHA-256 was the same on disk and in Git.
- The 56 pinned code files equalled the files on disk, and no `.py` file changed after `dd264af`.
- The model, run-record and W5 hashes matched their pins.

**This approval does not authorize:**
- collecting, annotating or freezing the evaluation set;
- running the scoring route or the independent evaluation, or accessing any evaluation set;
- any registry operation;
- changing or retraining the model;
- selecting a model or making any production claim. O4(b) is NOT MET, and the candidate stays research-only;
- pushing, or changing the excluded documents (§2.3).
