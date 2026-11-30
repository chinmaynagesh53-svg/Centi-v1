# Screening record: Apple App Store feed extraction (2026-11-27) for P5 set `centi_v1_en_independent_01`

**Date:** 2026-11-27. This record was written on that date. It does not backdate any approval or other record.
**Authority:** the project owner's instruction of 2026-11-27 to run five screening stages on this file. An AI coding
assistant ran local deterministic scripts and wrote this record. It is not a signature.
**Status:** **SCREENING ONLY.** This record approves no source, dataset or record. The owner's clarification record
(below) sets the source as **NOT APPROVED** for P5. No record has been imported, staged, privacy-reviewed, annotated or
scored.

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

## 1. Inputs (read only, hash-checked on every run, unchanged)

| File (in `D:\downloads of disk D\`) | Bytes | SHA-256 |
|---|---|---|
| `app_reviews_raw_extraction_2026-11-27 (3).csv` | 176,942 | `55f7f40a63e812f73aaa3e8d86e35ed808d0cc4753db53d9d1e8a8e65735e229` |
| `source_information_2026-11-27.txt` | 3,758 | `b414078a3abd13c91197a14dbc78c65e18851de05afee8c8095e7103418ea2f4` |
| `p5_apple_source_clarification_2026-11-27.txt` | 2,118 | `400c01b74fe10fe4a909804d659cd039783acc9f0d7a5467cadf0c8b16325377` |

Preregistration `abacfe5e…a478a7` and consumed registry `501943e7…19ef5` were verified unchanged after the run.
The owner's AI-exposure clarification (clarification record §1) is preserved as given: it states that review bodies
were not submitted to or processed by Claude's AI model.

## 2. Method

Tool: `tools_oneoff/p5_apple_app_store/screen.py` (SHA-256 `dc85340affdecc4e71e81154c1f9fe6aab8572b60dc56fb49f76ee0ede7f3f7b`),
outside `scripts/` and `backend/app/`, importing pinned code read-only. All text comparison is local and deterministic;
no text was printed, logged or sent anywhere. Outputs hold opaque IDs, hashes, counts and reason codes only, in the
gitignored `data/sources/apple_app_store_feed_2026_11_27/derived/screen_v1/`.

Collection order is the CSV row order (protocol §2). Cycles are row-order fifths (106, 105, 105, 105, 105 rows).
Rules, all existing ones (first failing reason wins):

1. **Structure and eligibility:** malformed row, missing, repeated or non-numeric review ID, empty text,
   unparseable date, date before 2019-01-02.
2. **Consumed registry:** `stable_id(review_id)`, exact-text SHA-256 and `centi-match/1` key, through
   `scripts/consumed_registry.load()`. The Q5 deviation does not cover this source.
3. **Exact duplicates** (byte-identical text) and **normalised duplicates** (`normalise_for_duplicates`, protocol §2),
   against references and earlier rows of this file.
4. **Near duplicates:** pinned `similarity()` at `NEAR_DUP = 0.8`. Both members of a pair are held, never dropped.
   Each cycle is compared with every reference text and every later survivor, and is saved with a checkpoint.
5. **Flags, not exclusions:**
   - pinned `english_check` (a `check` result is held for a person);
   - pinned `PRIVACY` patterns (mention, URL, email, long digit run).

   The project has no spam or promotion rule, and none was added.

References:
- **Exact and normalised duplicates:** CSV text columns of 174 files under `data/annotations`, `data/imports` and
  `data/datasets` (56,400 reference rows including the Zenodo corpus), plus both Play Market 2025 raw files
  (1,049,870 rows). Two worksheets saved as Windows-1252 were read with that encoding.
- **Near duplicates:** the project files and Zenodo.
- **Not read:** `data/evaluation` (protocol §2 forbids `eval_set.csv`), any path containing "restricted", and
  `data/restricted_evidence`.

## 3. Results

| Stage | Result |
|---|---|
| Structure | 526 rows, 11 columns, UTF-8 with BOM, comma, no malformed rows, no replacement characters |
| IDs | 0 missing, 0 repeated, 0 non-numeric |
| Empty text / bad date / before 2019-01-02 | 0 / 0 / 0 (dates 2026-06-15 to 2026-11-25) |
| 1. Consumed registry | **0** matches (ID, exact text, match key) |
| 2. Exact duplicate of a reference | **2** excluded (both match Play Market 2025 raw rows) |
| 2. Normalised duplicate of a reference | 0 |
| 2. Exact / normalised duplicate within the file | 0 / 0 |
| 2. Match-key-only overlap (informational) | 0 |
| 3. Near-duplicate screen | 524 screened; 2 pairs; **2 held** |
| 4. Language check `check` | **5 held** for human confirmation |
| 4. Privacy flags | 1 record (`mention`), left for privacy review |
| **Remaining** | **517** `eligible_pending_privacy_review`; 7 held; 2 excluded |

By cycle (eligible / held / excluded): cycle 1: 103 / 2 / 1; cycle 2: 103 / 2 / 0; cycle 3: 103 / 2 / 0;
cycle 4: 105 / 0 / 0; cycle 5: 103 / 1 / 1. All 71 apps keep records (6 to 8 rows per app).

Opaque IDs:
- **Excluded, exact duplicate of a Play Market row:** 14834844309, 14759372508.
- **Held near-duplicates:**
  - 14834711409 matches reference `P:6fcba0fa:53` (`data/annotations/working/twx384_01_first_review.csv` row 53),
    score 0.8667;
  - 14791279952 matches Zenodo row `Z:927`, score 0.8000.
- **Held for language confirmation:** 14835001920, 14760908848, 14831044557, 14833234130, 14821544519.
- **Privacy flag:** 14834784175 (`mention`).

## 4. Evidence

| File | SHA-256 |
|---|---|
| `pre_screen_v1.csv` | `5f6e917c548559df2e240651b327318b96cc4473792f18b535f3d6b1458b6812` |
| `references_v1.json` | `242bd30bf1d2381e82fae553b8378974f6db686f813585345d9fddfa92be0fa9` |
| `near_dup_cycle_1.csv` | `81699d2dfce0ce667e5f82e9d769713c20cfffbc6cdd43c37c0fd2cb83be1238` |
| `near_dup_cycle_1.json` | `5da539ad3335db9a19dfd853d36d2e2bf14d3dece1d57803592cdb42b0548912` |
| `near_dup_cycle_2.csv` | `618d90dc0c9675abdfec6d7cbfeed85e759ca8859f7a4a2c10706ee5f13c1576` |
| `near_dup_cycle_2.json` | `9650b9fd0c9ffa44a2d54d0fc5ac10f19702f25f35e4472c45c8332f63f24d73` |
| `near_dup_cycle_3.csv` | `2b7177e7ae2c078f6162224501ef8ee99ba34eb03bc3c350eb3ca9334679a09f` |
| `near_dup_cycle_3.json` | `e98e96eae10775e1fdba2be79b92d00ca86f00c970ee779b7aabb6f38b32fbe1` |
| `near_dup_cycle_4.csv` | `618d90dc0c9675abdfec6d7cbfeed85e759ca8859f7a4a2c10706ee5f13c1576` |
| `near_dup_cycle_4.json` | `d8af768d9f532430b7926d886583366f78c44e2b0ef33736bbbfbb71d5fa960b` |
| `near_dup_cycle_5.csv` | `618d90dc0c9675abdfec6d7cbfeed85e759ca8859f7a4a2c10706ee5f13c1576` |
| `near_dup_cycle_5.json` | `69aeb7daa4cc0cc57bdaa91210555b2c7e581ac46124f1cb0900777314e0b964` |
| `audit_v1.csv` (record level) | `fd17694b78ea96f208c9544f4c4aceb00ecb141ae37284434a109a09c57f5360` |
| `summary_v1.json` | `dc82ac92a0197046cd29fa05b6f90ce5b971c1c2ff8d2550ef0bce292ffa3c99` |

Cycles 2, 4 and 5 share a hash because each is the header-only file (0 pairs).

## 5. Open items (owner decisions; screening does not resolve them)

1. **Usage terms.** The clarification record's preliminary reading is that Apple Media Services Terms §F ¶118
   restricts automated scraping and copying. Until a source decision record holds an owner assessment other than
   `inconsistent` or `cannot assess`, the source is not eligible (protocol §2; CLAUDE.md §10).
2. **AI exposure.** The source-information file says review text "was read during the transfer ... so it passed
   through an AI model (Claude)", and that one record was removed "on reading". The owner's clarification supersedes
   this statement, but records it as the owner's account, not a technical audit. Protocol §2 excludes text known to
   have been sent to an AI model, so the source decision record must settle this.
3. **Collection method.** The feed calls were run by an AI browser agent. Whether this counts as "personally operated
   by an individual" (protocol §2) is for the owner to decide.
4. **Date basis.** `review_date` is the feed's `updated` timestamp, so the original posting date is not established
   (clarification §3). Dates of 2026 make a pre-2019 original unlikely but not proven.
5. **Supplier pre-filters.** Before transfer, the supplier dropped:
   - 84 records under 4 words;
   - 2 records by promotional-phrase match;
   - 39 records by an English heuristic;
   - 1 record removed manually as spam.

   These are selection steps outside the protocol, and the under-4-words rule shifts the length mix.
6. **Play Market overlap.** The 2 exclusions match a candidate source that has not been staged. Excluding them is the
   conservative choice; the owner should confirm it.
7. **Volume.** The 517 eligible records come before privacy review, annotation and rejections, and label balance is
   unknown. 400 records with 100 per label is unlikely from this file alone; the 240 minimum (P-f) may also be out of
   reach.

**Technical readiness:** the screening stages are complete and reproducible. **Approval readiness:** not ready.
Privacy review and blind annotation must not start until items 1 to 4 are decided in a source decision record and
the owner approves the source.

### Later status clarification — 2026-11-30

This section records subsequent decisions and does not alter the historical screening findings above.

1. The source's initial NOT APPROVED disposition was subsequently superseded by the owner approval recorded in §9 of `centi_v1_en_independent_01_p5_apple_app_store_source_decision.md`.
2. The source approval was subsequently confirmed in the signed owner decision in §7 of `centi_v1_en_independent_01_p5_privacy_review_pause_release_20261128.md`.
3. The original screening open items were subsequently addressed through the source decision's D1–D6 decisions, subject to the scope and limitations recorded in those decisions.
4. The usage-terms eligibility assessment requirement was superseded by the project-wide policy recorded in §4 of `dataset_permission_not_eligibility_gate.md`.
5. This clarification does not retrospectively change the screening outcome or imply that privacy review or other paused activities were authorized before their separately recorded release.
