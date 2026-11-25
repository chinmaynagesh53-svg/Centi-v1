# Consumed-registry inventory record (Stage 3)

**Status: DRAFT for owner review, prepared 2026-11-24. Sections 3–6 approved by the owner as the inventory basis for the Phase 2 step-1 attestation. The complete document and Phase 2 attestation are not yet approved. Every file found in the session reports has a classification recorded in this inventory. Not every classification has its own owner decision: those that do cite OD1–OD11 (section 2), while N4, N5, P8 and P9 are classified here without a separately recorded owner decision. The only open item (Decision G, section 8) is optional and does not block.**
- This record lists files under the policy in [consumed_registry_inventory_decisions.md](consumed_registry_inventory_decisions.md) (ID1–ID5). It does not change that policy or [consumed_registry.md](consumed_registry.md).
- It does not build, pin or activate the registry, and does not authorise Phase 2, the builder, P5 or any XPS412 evaluation. `PINS` is empty, so every guarded operation still refuses.
- It is not the Phase 2 step-1 owner attestation. The owner may adopt it as the basis for one.
- Prepared by an AI coding assistant from the investigation reports of this working session (Stage 1, Stage 2, Decisions A, C and E, the manifest review and the final reconciliation) and the owner decisions given in that session. It is not a signature. No dataset file was opened to prepare it.
- *owner_accepted_risk:* "permission not obtained; used under the project owner's accepted risk for non-commercial education." Listing a file here is not permission, licensing or a statement that its data is permitted.

## 1. How to read this record

**Evidence labels:**
- **CONFIRMED:** stated in a project record or manifest, or measured from file metadata.
- **PLAUSIBLE:** an inference from file names, order, counts or documentation. Not verified.
- **UNKNOWN:** no evidence either way.
- **OWNER DECISION:** a classification the owner made. It is a decision, not a finding of fact.

**Hash sources:**
- **recorded:** copied from a manifest or log, at the citation given in the earlier reports.
- **session:** computed locally from file bytes during the Stage 2 Decision A or Decision C metadata check. No project record holds these values, so Phase 2 step 2 has no earlier value to compare them against.
- Where both exist, they matched (C1, B12, N3, P1–P4, `twx384_07_privacy_followup.csv`, `twx627_06`–`08`).

**Row counts** are data rows, excluding the header. "unknown" follows §5 item 3 of the decisions record.

## 2. Owner decisions applied (all dated 2026-11-24)

| # | Owner decision |
|---|---|
| OD1 | ID1–ID5 and the permanent-exclusion consequence of ID2 (decisions record §3). |
| OD2 | Register B2 and the five manifest-review additions (C1–C5) under ID2. |
| OD3 | Register every distinct, non-identical review-text intermediate CSV of the review, TWX384 and TWX627 chains under ID2. Byte-identical duplicates are documented but not registered separately. Logs and worksheets are excluded from ID2. |
| OD4 | N3 (`twx627_04_adjudicated.csv`) and B12 (`review_16_independent_verified.csv`) are ID2 candidates. N3's earlier "not consumed" label is withdrawn. |
| OD5 | The approved redaction logs, `review_03_privacy_log.csv` and the split file are supporting provenance only. |
| OD6 | `data/annotations/annotations.csv` is an empty, lineage-only working-file stub. |
| OD7 | `fresh_v1_en_400` stays outside ID2. Its 403 records stay evaluation-ineligible because of exposure (sources revision, decision 9). The four `fresh_v1_en_400_working_v*.csv` files and both `data/centi_leak_*.csv` files are also outside ID2. |
| OD8 | Baseline scripts: no evidence of a standalone real-data run was found, but undocumented or deleted runs remain possible. Recorded as a limitation. |
| OD9 | TWX622 dataset files are outside ID2. |
| OD10 | `review_06_privacy_pilot_log.csv` and `twx622_02_privacy_log.csv` are supporting provenance only, not ID2 candidates. |
| OD11 | `independent_review_01.csv`, `independent_adjudication_01.csv`, `independent_adjudication_02.csv` and `review_19_adjudicated_working.xlsx` are worksheets: lineage-only and excluded from ID2. |

OD10 and OD11 are recorded as stated in the owner's Stage 3 correction instruction of 2026-11-24, which says the owner made them during the Stage 2 reconciliation. The session reports themselves list them as open questions and contain no earlier record of the answers.

## 3. Registered candidates (permanent exclusion applies)

Every record in every file in sections 3.1 and 3.2 is permanently excluded from future training, validation and evaluation (section 7). The "Use" column records evidence of historical use. A file registered under ID2 is registered because use **cannot be ruled out**, not because use is proven.

### 3.1 Datasets, the pilot and raw imports

| ID | Path | SHA-256 (source) | Rows | Use | Basis |
|---|---|---|---|---|---|
| B1 | `data/datasets/centi_v1_en_canonical_01.csv` | `3d6dbf96f770bb148ceac590dd15b0858b41836eb072e003e333b6b6eeb34205` (recorded) | 1094 | CONFIRMED (`tv_v1_en_01` runs, protected evaluation) | ID1 |
| B2 | `data/annotations/working/v1_en_merged_01.csv` | `aba1de5e1108022e913fc4c62a0b9b061b3fb7b0d0b20c53147176c1db0e6710` (recorded) | 1264 | PLAUSIBLE | ID2 (OD2) |
| B3 | `data/annotations/working/review_23_privacy_followup.csv` | `96217aaa729e5564ce2dddcb36ff06176444f2b2c9b3e3edc9ae0dd0b021bc99` (recorded) | 260 (101 eligible) | PLAUSIBLE | ID2 |
| B4 | `data/annotations/working/twx384_08_approved.csv` | `d0fcecacdbddaf88e17774057536b20597b631b73562353e875e0469c73a3941` (recorded) | 377 (369 eligible) | CONFIRMED (`xlmr_470`) | ID1 |
| B5 | `data/annotations/working/twx627_09_approved.csv` | `f7a7755eb8aa7f492cc404acca613ca515e5b0d1e025c8940271b319bf7f9f7c` (recorded) | 627 (624 eligible) | PLAUSIBLE | ID2 |
| B6 | `data/evaluation/eval_v1_en_01/eval_set.csv` | `dd680701692cb26a455ab724dd73075f03d1e76793bab2e250f77b5256949b42` (recorded) | 165 | CONFIRMED. The builder covers it through B1. | ID1 |
| B7 | `data/annotations/working/review_22_en_approved.csv` | `f59b01d8214bd6b10d19d8449b583b7b362543f6353b012c819635d01c5a3b73` (recorded) | 260 (101 used) | CONFIRMED (`xlmr_470`, M13) | ID1, ID3 (R6) |
| B8 | `data/annotations/working/review_01_duplicates_resolved.csv` | `5894df8bce658398772fe0f92bc37a0c66c57da3bdcc8f063cd203ed77907285` (recorded) | 260 | CONFIRMED (M9–M12) | ID1 |
| B9 | `data/annotations/twitter_x_196_batch.csv` | `9d551d36453e84eb6da50894f56cec00c184d137a1baacae3fcb05c42bc94a77` (recorded) | **unknown** (see U-B9) | CONFIRMED (M9) | ID1 |
| B10 | `data/datasets/twitter_x_reviews_pilot.csv` | `3886445d0049cf76d1f48dc21a2657a20f2647aa1ee75afb2f6ba4a042c0ed0d` (recorded) | 64 | PLAUSIBLE | ID2, ID4 |
| C1 | `data/annotations/working/review_08_permission_pending.csv` | `778ad63cd71cd5602c5f512d2d4c3f6c7f4a24628692cd45ce2f5b634ce99804` (recorded) | 260 | UNKNOWN | ID2 (OD2) |
| C2 | `data/annotations/working/review_20_adjudicated.csv` | `68b32fa7acd97322f17058243e8881377e53b80d0c99ffb2da1ae313bbb3de72` (recorded) | 260 | UNKNOWN | ID2 (OD2) |
| C3 | `data/annotations/working/review_21_en_owner_risk.csv` | `28cc2ab0109bea699d61f7bc3b0be155b4cdd279e0ef869ff91195d34f185d38` (recorded) | 260 | UNKNOWN | ID2 (OD2) |
| C4 | `data/imports/x_fresh_384/TWX384_batch_pending.csv` | `18d894eb332d6ec061e451333bb7c044d65d706d2b52d764afc955d9850ad1d1` (recorded) | unknown | UNKNOWN (raw import) | ID2 (OD2) |
| C5 | `data/annotations/working/twx627_00_group2_pending.csv` | `8462bfa291069f104dfea461ca1816b2fd6dd37244d7cc050494ddc9becbb443` (recorded) | unknown | UNKNOWN (raw import) | ID2 (OD2) |

Whether C1–C3 hold the same records as B8, B3 or B7 is not established, and ID5 rules out checking it.

### 3.2 Review-text intermediates (OD3, OD4)

All files are in `data/annotations/working/`. Basis for every row: ID2. Use for every row: UNKNOWN (no run record names any of them as an input).

**Review chain (196 batch and pilot), 17 files**

| ID | File | SHA-256 (source) | Rows | Lineage |
|---|---|---|---|---|
| I01 | `review_01_transferred.csv` | `df4237cd638b61006d4a092417aae7b552cfe2ff38e4857f9928624c2f6d18c7` (session) | 260 | CONFIRMED parent of B8 (`annotation_workflow.md:370`) |
| I02 | `review_03_privacy.csv` | `b90207635a37e3034f9ff7504d54742457c7e7a5b5d63219e79e828d05a5183b` (session) | 260 | CONFIRMED (`annotation_workflow.md:405, 424`) |
| I03 | `review_04_second_review.csv` | `2baf49519cc846dfe0ea728b530917ae98c37c39f311b9f99716a76f6cdb52e8` (session) | 260 | CONFIRMED (`:439, :460`) |
| I04 | `review_05_adjudicated.csv` | `5c236117548049c4dac99e25c2f8a09df9b8fe4342c8c65e8a360cb4b14b2eda` (session) | 260 | CONFIRMED (`:388`) |
| I05 | `review_06_privacy_pilot.csv` | `4ef13dfc1b641b0fd8f617f92751a69690594cd6114b1b671209981a16a3c074` (session) | 260 | PLAUSIBLE step 2b. The documented name `review_03b_privacy_pilot.csv` (`:383`) does not exist. |
| I06 | `review_07_provenance_pilot.csv` | `8add7ac40c4e1b52d5fdb66b5e56cc68b1dbdc235e12ebcf80242b68cd9a25f3` (session) | 260 | PLAUSIBLE (`:383`) |
| I07 | `review_09_adjudicated.csv` | `72c095e21ca4c7b72036a93d40a96b82318f449f852bc02250d673ae305bc125` (session) | 260 | Generic lineage statement only (`english_dataset_readiness.md:24-30`) |
| I08 | `review_10_adjudicated.csv` | `e89552b61b6113f433dae346da7b2fe5565572c882e31eda8c6d217efdf65f21` (session) | 260 | As I07 |
| I09 | `review_11_adjudicated.csv` | `516a93f777ae3a51d76e1869d3428a026565ae36588181ff27cde5cbc8cb40b5` (session) | 260 | As I07 |
| I10 | `review_12_adjudicated.csv` | `48f4a95a0e17371a9cc3e77e8559e9376fc49e4f8f2e76c92e9a3a2dd1c6d486` (session) | 260 | As I07 |
| I11 | `review_13_adjudicated.csv` | `10772ececfd2246e5657b6bb6d2a20799d565777609b203e5320e0a08ee22aa8` (session) | 260 | As I07 |
| I12 | `review_14_adjudicated.csv` | `0fe3dfac8ed0d341923729114ad5e6c4cd162334ee53ad4f48a91ff30c52d8dd` (session) | 260 | As I07 |
| I13 | `review_15_adjudicated.csv` | `9d324314f179c2d5560e7ecc8ec224146c34a84370e287cc317b8178da370432` (session) | 260 | As I07 |
| B12 | `review_16_independent_verified.csv` | `99d28610391fb6cc0d7b4a6061a64963cfb80f36336898af9cd0769cf6a35e21` (recorded, `english_dataset_readiness.md:4-5`) | 260 (103 English) | CONFIRMED |
| I14 | `review_17_second_review_en.csv` | `b3e86ad4aa611ae893a7b6372453f115edf4c252b2e44585d82f3fcf8700a227` (session) | 260 | Generic statement only |
| I15 | `review_18_adjudicated.csv` | `7954b77b9f8cc043c6ee9420959b472556b69b3787448288f001eaef29c290fa` (session) | 260 | Generic statement only |
| I16 | `review_19_adjudicated_excel_export.csv` | `597a7f2ca079290f9a7840685b1243769f99d50be8f049d0f0d1bbfbcc0da497` (session) | 260 | PLAUSIBLE Excel round-trip |

**TWX384 chain (feeds B4), 7 files.** Lineage for all seven is PLAUSIBLE, from names, equal row counts and rising modification times, except I23, which is CONFIRMED in manifests.

| ID | File | SHA-256 (source) | Rows |
|---|---|---|---|
| I17 | `twx384_01_first_review.csv` | `8efa0cbbeb4cb124ec8371a28d44128156adad489d1aba636637675bd4b57eff` (session) | 377 |
| I18 | `twx384_02_privacy.csv` | `9c6bd5cf35265708a5878374e64ae5bfc787fb87195f0bfd6e69b72b3a7a585d` (session) | 377 |
| I19 | `twx384_03_second_r01.csv` | `ee176cf6e19304637c044e5d3b9521517356dc4698451a653d3236a30f2bec43` (session) | 377 |
| I20 | `twx384_04_adjudicated.csv` | `a0eebc8d1ad2b9620b753f940b9edf858871f53c92e5adfe22cd9728c1ecf9bc` (session) | 377 |
| I21 | `twx384_05_owner_resolved.csv` | `d596b339d8d8b3df6bdfcf437e56168bf76e165ff8f58d7fd1588df392edc843` (session) | 377 |
| I22 | `twx384_06_owner_risk_registered.csv` | `67f5cbdd2ef6d1f831370b70e95899e90b060db066cc2136b9f60e0f624a8dda` (session) | 377 |
| I23 | `twx384_07_privacy_followup.csv` | `50d48a07dd34fc18c645f34c37b064feda1cd6ad7b9d531f0af48e56618a826a` (recorded, `dataset_review_23.json`) | 377 |

I23 has the role "evidence" in `dataset_review_23.json`. It is registered as a review-text intermediate under OD3.

**TWX627 chain (feeds B5), 8 files**

| ID | File | SHA-256 (source) | Rows | Lineage |
|---|---|---|---|---|
| I24 | `twx627_01_privacy_applied.csv` | `2ab9f04a9ebb45dc44cbfa07c1194fdfd71678e363571ca5ff9334840a6197c9` (session) | 627 | PLAUSIBLE |
| I25 | `twx627_02_first_review_transferred.csv` | `d73c95b97651bf54dac6d0f8d8fa409ce8b12617ba6355ed1b977a072d8e7797` (session) | 627 | PLAUSIBLE |
| I26 | `twx627_03_second_review_transferred.csv` | `e75780c8b70704c7e701273a8b3e1e8d208208fe58d46d15cbfa14e967c9779b` (session) | 627 | PLAUSIBLE |
| N3 | `twx627_04_adjudicated.csv` | `071dad348655eca1eeafc39065483a58f6f1ab06a414299095dc6add30434078` (recorded, `logs/twx627_agreements_release_01.md:8`) | 627 | CONFIRMED (`twx627_group1_owner_decisions_01.md:7,9`) |
| I27 | `twx627_05_agreements_adjudicated.csv` | `56980a906f497f258e329c8f5c7d8b2625582d58e4f61442a7df9264b4c4908b` (session) | 627 | PLAUSIBLE |
| I28 | `twx627_06_uncertainty_resolved.csv` | `5b2dfbc85026e05e719de125aa8f6a47719d4a44fd91275976b31444bd18e451` (recorded and session) | 627 | CONFIRMED |
| I29 | `twx627_07_owner_risk_registered.csv` | `c6574167fde83da069a0f8759ff782a9a3b2bfe6bcbf91845c2f1bc7f1da15db` (recorded and session) | 627 | CONFIRMED |
| I30 | `twx627_08_owner_risk_complete.csv` | `b112e29d16175140ab6ead571d568531b2deeebe7072881a8e51b284777c3a68` (recorded and session) | 627 | CONFIRMED input to the approval decision. That B5 is its output is PLAUSIBLE (U-L2). |

**Totals:** 15 files in 3.1 and 32 in 3.2, so **47 registered files**, all distinct and non-identical.

### 3.3 Byte-identical duplicates (documented, not registered separately)

Each file's bytes equal those of a registered file at the time of the Decision A check, so registering the twin covers the same text.

| File (`data/annotations/working/`) | Identical to |
|---|---|
| `review_05_adjudicated_pre_update.csv` | I03 `review_04_second_review.csv` |
| `review_09_adjudicated_pre_update.csv` | C1 `review_08_permission_pending.csv` |
| `review_10_adjudicated_pre_update.csv` to `review_15_adjudicated_pre_update.csv` (6 files) | each equals the previous `_adjudicated` file (I07–I12) |
| `review_19_adjudicated.csv` | I14 `review_17_second_review_en.csv` (see U-L3) |

If any of these files no longer matches its twin's hash, it is no longer covered and needs a new owner decision.

### 3.4 Reconciliation with the Decision A file count (52)

The Stage 2 Decision A metadata check found 52 files in `data/annotations/working/` that matched its named filename patterns: `review_01_transferred`, `review_03_privacy`, `review_04` through `review_19`, `independent_*`, `twx384_01` through `twx384_07` and `twx627_01` through `twx627_08`. That count is every matching file, not a count of candidates. All 52 are accounted for in this record:

| Group | Files | Count | Where in this record |
|---|---|---|---|
| Distinct, non-identical review-text intermediates | I01–I30, B12, N3 | 32 | 3.2 (registered) |
| `review_08_permission_pending.csv` | C1 | 1 | 3.1 (registered) |
| Byte-identical duplicates | review_05 and review_09–15 `_pre_update` (8), `review_19_adjudicated.csv` (1) | 9 | 3.3 (documented, not registered) |
| Logs | P1, P2, P3, P4, P5, P10 | 6 | 4 (provenance only) |
| Worksheets | the three `independent_*` files and `review_19_adjudicated_working.xlsx` | 4 | 5, L12–L15 (lineage only) |
| **Total** | | **52** | |

The 47 registered files are the 33 registered files from this table (32 + C1) plus the 14 files in 3.1 that lie outside the Decision A patterns (B1–B10, C2–C5). The discrepancy is fully explained by these reports; no file is unaccounted for.

## 4. Supporting provenance only (not consumed datasets)

These files are not registered. They do not by themselves trigger permanent exclusion of any record (OD5, OD10). P8 and P9 are classified here as provenance-only, in line with that provenance treatment, but no OD entry names them individually. The builder may read redaction-log hashes from them (consumed_registry.md).

| ID | Path | SHA-256 (source) | Rows | Notes |
|---|---|---|---|---|
| P1 | `data/annotations/working/review_08_privacy_log_combined.csv` | `c69d673f257d3b956d72ebc4f793bfa1b4b25a33186dd5dc2eec6b7ba017cd43` (recorded) | 252 (session) | Whether it covers the pilot records is UNKNOWN. |
| P2 | `data/annotations/working/twx384_02_privacy_log.csv` | `d2b1f20897ed33196f66e855702b142853fbc4cb31a8af402b69f93b13f1ed16` (recorded) | 377 (session) | Role "evidence" in `dataset_review_23.json`, "redaction_log" in `dataset_review_24.json` and the merged manifest. |
| P3 | `data/annotations/working/twx384_07_privacy_followup_log.csv` | `428a92373d659c7535c6f5bfbdd67e9905b49006c9e1e8c3310daca9d0395f4d` (recorded) | 1 (session) | Same role difference as P2. |
| P4 | `data/annotations/working/twx627_01_privacy_applied_log.csv` | `56d1833a9a8f5d61e1e853ddb021f3953624dd2d032eb151bc29fbd955dacf3b` (recorded) | 627 (session) | |
| P5 | `data/annotations/working/review_03_privacy_log.csv` | `4e034c1a74387c9b0e22d13d236238c260be5afa4c74be120a7632fdbfdc9b28` (session) | 196 (session) | No project record holds its hash. |
| P6 | `review_23_privacy_followup_log.csv` (listed in `dataset_review_23.json`; directory not recorded in the session reports) | `543a5c42d2d8b6fb3fe48ff9ec82b684f719c08d6fcb4076643dccc72dd405c6` (recorded) | unknown | Redaction log for B3. Role "evidence" in the manifest. |
| P7 | `data/splits/split_v1_en_01.json` | not recorded in the session reports | — | Split membership for every v1_en run. |
| P8 | `data/evaluation/eval_v1_en_01/manifest.json` | `9db5846878dba8517aee423e2dca3b7b82d2b84d34dc51636a6b62540e7cab1c` (recorded, freeze record:23) | 165 members | |
| P9 | `data/manifests/`: `dataset_m13b_baseline.json`, `dataset_review_08.json`, `dataset_review_20.json`, `dataset_review_21.json`, `dataset_review_22.json`, `dataset_review_23.json`, `dataset_review_24.json`, `dataset_v1_en_merged_01.json` | Merged manifest: `22d4ef465020f2eb180ada619455acf204d38319457d183146aaff9da09a546f` (recorded). `dataset_review_22.json`: `cb26a5907993a366eca426ccfab35953a3eea5604faaf0b15abb828585b0284c` (recorded, `artifacts/experiments/m13_cv_en_101/report.json` lines 39–40; current file verified identical 2026-11-25). M13-B manifest: none recorded. Others: not recorded in the session reports. | — | Metadata references. `dataset_m13b_baseline.json` has `evaluation_set: null` (line 119). |
| P10 | `data/annotations/working/review_06_privacy_pilot_log.csv` | `2082448d4dee333af20fd5d08ffa765dbac3a27b094c58131d8f9c57a358fd4a` (session) | 56 (session) | OD10. PLAUSIBLY the pilot redaction log (56 matches `privacy_review_pilot_56`). Not confirmed. |
| P11 | `data/annotations/working/twx622_02_privacy_log.csv` | not recorded | unknown | OD10. Log of the TWX622 chain, which is outside ID2 (OD9). |

No **confirmed** redaction log exists for the pilot (decisions record §5 item 5). P10 is the plausible candidate.

## 5. Lineage-only (not registered, not provenance)

| ID | Path | SHA-256 (source) | Notes |
|---|---|---|---|
| L1 | `data/annotations/annotations.csv` | `62832e7b8c0661d09b357dfa4266238234acdee75419f63bf6734b04d5743d14` (session) | Header only, 0 data rows, 221 bytes (OD6). If the hash changes, records were written to it and it needs a new decision. |
| L2 | `data/annotations/worksheets/privacy_review_22_mentions_followup_01_completed.csv` | `bfb58c4c05202c852501e3cb993866ef5c75ec17ff7be5c6d5848d359274f7f4` (recorded) | Evidence role, `dataset_review_23.json` |
| L3 | `data/annotations/worksheets/privacy_review_TWX384.csv` | `74a64cdc950a154779321ba728438631fa2849bd27544638b1d5ae74332ba6cb` (recorded) | Evidence role, `dataset_review_23.json` |
| L4 | `data/annotations/worksheets/privacy_review_TWX384_047_followup_01_completed.csv` | `e81a13d54e8b42a347a0e6166d5184de620e168c5ecff7cb87de54c3ba87be24` (recorded) | Evidence role, `dataset_review_23.json` |
| L5 | `language_confirmation_TWX384.csv` (directory not recorded in the session reports) | `31141425e5c4c45710c39adabe5e503c48a7e618be35eca1c25a8c7449ee2ce1` (recorded) | Evidence role, `dataset_review_24.json` |
| L6 | `language_confirmation_TWX384_owner_01.csv` (directory not recorded) | `82378b0b4161d06f6fce962589a5eaa112911c20d84f9e20113c6046447db5ae` (recorded) | Evidence role, `dataset_review_24.json` |
| L7 | `adjudication_TWX384_done.csv` (directory not recorded) | `d8c4d33ac79ad83038365440271928a2da9657f3a08e54a188fff122f940ba83` (recorded) | Evidence role, `dataset_review_24.json` |
| L8 | `adjudication_TWX627.csv` (directory not recorded) | `ed7706b1ac3f89a02c17de51a30095767cdb7da618cc005d8cf77b947c4cacfa` (recorded, `logs/twx627_adjudication_release_01.md:9`) | Adjudicator worksheet |
| L9 | `adjudication_TWX627_batch_02.csv` (directory not recorded) | `436fa1c1e29bc0441ae066f9962c9d57d308e390b2d801db3023a98194d0b5d9` (recorded, `logs/twx627_agreements_release_01.md:13`) | Adjudicator worksheet |
| L10 | `data/annotations/worksheets/`: `privacy_review_196.csv`, `privacy_review_196_2.csv`, `privacy_review_pilot_56.csv`, `second_review_01.csv`, `review_01.csv` | not recorded | Named in `annotation_workflow.md` and `english_dataset_readiness.md`. Existence not checked. |
| L11 | `logs/twx384_08_approve.py`, `logs/v1_en_merge_01.py` | not recorded | Scripts that produced B4 and B2 |
| L12 | `data/annotations/working/independent_review_01.csv` | `ace269f60df513de3d67e7d70c3e9e03b160ec739b976859788996b6d66b9f0c` (session) | Worksheet, 45 rows (OD11) |
| L13 | `data/annotations/working/independent_adjudication_01.csv` | `24d41e77de0c7510d6a14af0a8823faaaef22c0b98875a0297b75b35618bcb86` (session) | Worksheet, 45 rows (OD11) |
| L14 | `data/annotations/working/independent_adjudication_02.csv` | `6902ca09c52662d5174337f77b3d5f472d192433cdd4dd0f8a8684b4c5aaec94` (session) | Worksheet, 45 rows (OD11) |
| L15 | `data/annotations/working/review_19_adjudicated_working.xlsx` | `d07e4d25d87cd77f1d472ac97dc804bd6e164b51776d8331161b5389c1dfb3ca` (session) | Excel working copy, rows unknown (OD11) |

Worksheets may contain review text. They are excluded from ID2 by owner decisions OD3 and OD11, and their text is therefore not matched by the registry (section 9, R-W).

## 6. Explicitly outside ID2

Being outside ID2 does not make any record fresh, independent or evaluation-eligible (decisions record §4).

| ID | Path | SHA-256 | Reason |
|---|---|---|---|
| X1 | `data/imports/fresh_v1_en_400/new_comments_round3.csv` | `49cebe178fb951ba28f274de6e8514efa26555fc61e539fa1b8d90e8dda973a2` | OD7. 403 records. Exposure to an external service is not consumption. **Evaluation-ineligible** under sources revision decision 9. |
| X2–X5 | `data/annotations/fresh_v1_en_400_working_v1.csv`, `_v2.csv`, `_v2_updated.csv`, `_v3.csv` | not recorded | OD7. Part of the `fresh_v1_en_400` batch. |
| X6, X7 | `data/centi_leak_10664.csv`, `data/centi_leak_20612.csv` | identical to each other per `logs/twx622_*.sha` (value not recorded here) | OD7. PLAUSIBLE stray outputs of the export-refusal test (`backend/tests/test_annotation.py:546`). Found only through scope incident R2. |
| N1 | `data/annotations/working/twx622_05_owner_risk_registered.csv` | `e06765818f89e18ac133ffe635b37b545c963478667f086b67cd800205f70415` | OD9. 237 rows, 0 approved. Duplicate audit only (freeze record:13). |
| N2 | `data/annotations/working/twx622_04_adjudicated.csv` | `897c774391d0bd54813ee4612649e3e42e9d186de320811468ad5a94b0395359` | OD9. Listed as excluded/guarded in `xlmr_470`, not as an input. |
| X8 | `data/annotations/working/`: `twx622_00_group1_pending`, `twx622_01_first_review`, `twx622_02_privacy`, `twx622_03_second_review`, `twx622_owner_decisions_01` | not recorded | OD9. TWX622 chain. |
| N4 | `data/permissions/permission_verifications.csv` | three recorded values (U-H3) | A register, not a dataset. |
| N5 | `data/samples/smoke_test.csv` | not recorded | 16-row smoke file. Always refused by `evaluate_baseline`. Whether `train_baseline` was run on it is UNKNOWN. Classified as not consumed in the earlier inventory; no separate owner decision is recorded. |

**Not files on disk:** `data/datasets/centi_v1.csv` (documented example export, absent), and the XPS412 source file `X product and service reviews with sentiment labels - Reviews.csv`. The repository search in Stage 2 found no file named `Reviews*.csv` and no file matching `*XPS*` or `*412*`. XPS412 is an evaluation source under the sources revision, not a consumed candidate, and no evaluation has been performed.

## 7. Permanent-exclusion consequence

- Under registry decision 1, every record in every file in sections 3.1 and 3.2 is **permanently excluded** from future training, validation and evaluation. This applies to all 47 files.
- The exclusion applies **even where historical use is unproven**. Registration under ID2 records that use cannot be ruled out. It does not prove that the file was used, and it does not prove that any record overlaps any other file.
- Version 1 of the registry has no override (registry decision 5). The owner accepted this consequence, including its cost in data, on 2026-11-24.
- A registry match refuses the whole input. Matching rows are never silently removed (registry decision 4; P5 Q5).
- Most registered intermediates PLAUSIBLY hold the same records as B1, B3–B5 and B7–B10, so the added cost is probably small. This is an inference from counts and lineage, not a verified fact.

## 8. Open owner items

No classification is open. N4, N5, P8 and P9 have classifications recorded in this inventory but no separately recorded owner decision (OD1–OD11 do not name them). Their classifications stand as recorded. One optional item remains:

| Item | Status |
|---|---|
| **Decision G** | Optional and non-blocking: whether to delete the R3 tool-results file (section 9). The file has not been deleted. |

## 9. Accepted limitations and unresolved matters

**Counts and hashes**
- **U-B9:** B9's row count is not in any project record (Stage 1). The earlier Step 3 report gave 196, but that figure was not traced to a record.
- **U-C:** C4 and C5 row counts are unknown. P6, P7 and P11 have no count or hash in the session reports.
- **U-H1:** every "session" hash in sections 3–5 has no earlier recorded value, so Phase 2 step 2 cannot confirm those files were unaltered before 2026-11-24.
- **U-H2:** no hash is recorded for the M13-B manifest, the split file or the TWX622 chain files.
- **U-H3:** three different hashes are recorded for N4 (`323b7d9e2d418339995e4001fb1a798bd9eed6d80d552930c4fb5da72c47d3e4` at freeze record:14, `450fe0ee85d0ab5c4ad9fa0f3e2748accb90462c3848304e2029bb728a7d1d68` in the `xlmr_470` provenance, `1ef5c5b1fe8311f7482bac4720bb2745a71652fc76ab99aec852513f6c0905bf` in `dataset_review_24.json`).

**Paths**
- **U-P1:** directories for P6 and L5–L9 are not recorded in the session reports. They must be confirmed before any build.
- **U-P2:** the pilot's step-2b output is documented as `review_03b_privacy_pilot.csv`, which does not exist. I05 (`review_06_privacy_pilot.csv`) is PLAUSIBLY that step.

**Lineage**
- **U-L1:** that each transfer copied text unchanged is PLAUSIBLE, not verified. The provenance check (`annotation_workflow.md:366`) was not run.
- **U-L2:** that B5 (`twx627_09`) was produced from I30 (`twx627_08`) is PLAUSIBLE, not verified.
- **U-L3:** `review_19_adjudicated.csv` is byte-identical to `review_17_second_review_en.csv` and has an earlier timestamp than `review_18_adjudicated.csv`. Which step it belongs to is UNRESOLVED.
- **U-L4:** TWX384 lineage for `twx384_01`–`06` rests on names, counts and order only. No allowed record names them.
- **U-L5:** P2 and P3 carry different manifest roles ("evidence" and "redaction_log").
- **U-L6:** whether P1 covers the pilot records is UNKNOWN. No confirmed pilot redaction log exists.

**Runs**
- **R-B (OD8):** Git history shows no standalone real-data run of `train_baseline.py` or `evaluate_baseline.py`. The documented output paths and `data/datasets/centi_v1.csv` are absent on disk. Runs that were never documented, wrote elsewhere, or were deleted remain possible, and their inputs cannot be traced. Reflog, stash and git-ignored folders were not checked.
- **R-U:** unrecorded runs of any kind cannot be detected.
- **R-M13: CONFIRMED (2026-11-25).** The only recorded M13 run report (`artifacts/experiments/m13_cv_en_101/report.json`, lines 39–40) records input manifest `data/manifests/dataset_review_22.json` with SHA-256 `cb26a5907993a366eca426ccfab35953a3eea5604faaf0b15abb828585b0284c`. The current file has the identical hash (checked 2026-11-25). The manifest's working entry is B7 (`data/annotations/working/review_22_en_approved.csv`) by exact path and SHA-256. M13's consumed input is B7. The M13-B manifest's three files match B8, B9 and B10 by exact path and SHA-256; no `m13b*` folder exists directly under `artifacts/experiments/`. U-B9 and the B10 PLAUSIBLE classification are unchanged. Unrecorded runs remain covered by R-U.

**Registry limits**
- **R-O (principal risk):** a consumed file omitted from this record is never registered, and its records would pass the guard. ID1, ID2 and the step-1 attestation reduce this risk; they do not eliminate it.
- **R6, R10:** accepted and unresolved (ID3).
- **R-T:** matching does not detect paraphrases, translations, truncation, punctuation edits or an unknown redaction (consumed_registry.md).
- **R-W:** worksheets and lineage-only files (section 5) are not registered. Any review text they hold is not matched (OD3, OD11).
- **R-F:** whole-file registration does not prove record-level membership.

**Exposure and scope incidents (kept on record)**
- `fresh_v1_en_400`: all 403 comments were sent to Anthropic through Claude Code on 2026-11-22. Anthropic-side handling is unknown. Items U22–U24 of its records remain open.
- **R1:** a Stage 2 content search covered the six protected guides. Two returned filename fragments. No guide was opened.
- **R2:** a Stage 2 search on `logs/` without a Markdown filter returned file-level hash lines and one aggregate metrics line.
- **R3:** an oversized search output was saved to a local tool-results file (script source only). Deletion is optional (Decision G).
- **Stage 1 call 5:** per-record `text_sha256` values were saved to a local tool-results file. The file was deleted, and 268 values in the subagent transcript were redacted, with owner authorisation.
- **Record-ID suffixes:** three three-digit record-ID suffixes from `logs/twx627_owner_risk_registration_01.md:13` reached the session context during Decision A. They are not reproduced here.

**Status of the policy record:** `consumed_registry_inventory_decisions.md`, which this record applies, was untracked in Git and had never been committed at the time this record was prepared.

## 10. Owner review

| Item | Owner entry |
|---|---|
| Decision G (optional) | |
| Sections 3–6 accepted as the inventory basis for the Phase 2 step-1 attestation | APPROVED — Sections 3–6 accepted as the inventory basis for the Phase 2 step-1 owner attestation. Owner approval: 2026-11-24. |
| Owner sign-off and date | |
