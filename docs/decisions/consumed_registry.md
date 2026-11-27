# Consumed-record registry

**Status: registry v1 is pinned and the runtime guard is activated (owner-authorized 2026-11-25; see "Pinning and activation").** The owner built registry v1 (Step 3), and the owner-run Step 5a verification printed `READY FOR PINNING` with SHA-256 `501943e79a03bef79943f539378f9f4de3d5b4404ed09a3e69f4237770e19ef5`. `PINS` holds `(1, "501943e79a03bef79943f539378f9f4de3d5b4404ed09a3e69f4237770e19ef5")`, so guarded operations check every input against that registry. The owner-run Step 5 reproducibility rebuild matched that SHA-256, and the Step 8 selected synthetic test suite (34 modules, not the full repository suite) passed (recorded 2026-11-26; see "Step 5 rebuild and Step 8 selected synthetic tests"). Step 7 is complete: the pin and its companion record were committed in `ef908c2227315abc604151ca9fffea112250c75a` ("feat: pin and activate consumed registry v1"; see "Step 7 commit"). R10, R-O, R-U and R-B remain unresolved.

| Phase | Content | Status |
|---|---|---|
| 1 | Guard code, synthetic tests, documentation | Implemented. Synthetic tests pass (2026-11-23) |
| 2 | Builder code (`scripts/build_consumed_registry.py`), then the owner builds the registry locally, approves and commits its pin | Builder implemented and passes synthetic tests (2026-11-23; companion record and `--verify` added 2026-11-25). Step 1 attestation signed. Step 2 hash comparisons run (2026-11-25, all MATCH; owner accepted 2026-11-25; see "Step 2 results"). Step 3 build authorized (recorded 2026-11-25; see "Step 3 authorization") and run by the owner. Step 5a verification passed (owner-run). Pinned and activated on owner authorization (2026-11-25; see "Pinning and activation"). Step 5 rebuild matched (owner-run). Step 8 selected synthetic suite passed (34 modules; not the full suite). Step 7 completed: pin and companion record committed in `ef908c2` |
| 3 | Decide whether and how training may resume | Not decided. Training stays blocked |

**No independent fresh evaluation set exists.** Activating the registry would not create one.

## Owner decisions

1. Every record of every consumed dataset is permanently excluded from future training, validation and evaluation.
2. The registry covers every dataset listed under "Scope".
3. A one-time, local-only builder is run by the owner, outside any AI session.
4. A match refuses the whole input. Matching rows are never silently removed.
5. Normalization is conservative. False positives are accepted, and version 1 has no override.
6. Historical evaluation readers and external-prediction scoring are retired.
7. An evaluation set is registered immediately after both models finish their pre-registered evaluation and comparison on it.
8. The owner approves and commits the pins. A second reviewer reviews them if available.
9. Guarded preparation, export and evaluation refuse until activation.

## What "consumed" means

A record is consumed if its dataset was used in training, validation, evaluation or a scored experiment. The rule applies to **every record of that dataset**, whatever part, language, label or review status it had. Excluding only the old test records would need protected split membership, and would reuse records that had already influenced model choices.

This makes the existing records of those datasets unusable for future training, validation and evaluation.

## Scope

The registry must include:

- `centi_v1_en_canonical_01`;
- every dataset supplied to M9, M10 and M11;
- every dataset supplied to M13;
- the 470-record XLM-RoBERTa experiment input;
- every other dataset used in a previously scored experiment.

The code cannot discover this list or check that it is complete. The owner attests to it in Phase 2. Include known pre-redaction text or its hashes (from redaction logs), otherwise a re-import of original text can escape a match on the redacted text.

## How a record is matched

Any one match refuses.

| Key | Definition |
|---|---|
| Stable ID | `comment_id` trimmed, NFC and casefolded |
| Exact text | SHA-256 of the unmodified UTF-8 text |
| Normalized text | SHA-256 of the `centi-match/1` form below |

`centi-match/1`, in order:

1. The existing duplicate key: NFC, whitespace collapsed, casefolded.
2. HTML-unescape once.
3. NFKC.
4. Remove U+00AD, U+200B to U+200F, U+202A to U+202E, U+2060, U+2066 to U+2069, U+FE0E, U+FE0F and U+FEFF.
5. Casefold.
6. NFKC again.
7. Collapse whitespace and trim. An empty result refuses.

Punctuation, accents, emoji, hashtags, mentions, URLs and digits are kept, subject to those Unicode steps. The original text is never changed. Any change to these rules needs a new normalization version and a new registry.

The rules do not detect paraphrases, translations, truncation, punctuation edits or an unknown redaction.

## Why a match refuses the whole input

Dropping rows would change a dataset's composition without a visible decision, and would hide that a consumed source had reached the workflow. Prepare a new input from fresh records instead.

Every row is checked before filtering, sampling or splitting, including rejected rows and other languages. An empty ID or text also refuses, because it cannot be proven fresh.

## Why false positives are accepted, with no override

Short common comments, case differences ("US" and "us"), compatibility forms and invisible joiners can make different comments match. A reused ID also matches, so fresh batches need a new ID prefix. Blocking a fresh record costs data. Admitting a consumed one invalidates an evaluation.

An override would let the records this guard exists to stop back in, so version 1 has none. The false blocks can bias the remaining data, for example against short comments.

## What refuses until activation

- **Preparation:** both Twitter/X importers, fresh-batch staging, privacy review, review worksheets, second and independent review, adjudication, progressive release.
- **Datasets:** export, readiness, dataset manifest status, snapshot and verify.
- **Evaluation:** split preview, freeze and verify, split derivation and reading, pipeline check, evaluate and compare.

These refuse with `trust_config_invalid` before reading their inputs. Without a trusted registry, "no match" would not mean "fresh".

Ordinary CSV classification, model loading and the web app are not guarded. They do not create datasets or evaluate models.

## Retired, whether or not the registry is activated

| Path | Reason |
|---|---|
| `eval_pipeline.official_split()` | Read consumed train and validation records |
| `v1_en_improvement.py analyse` | Scored old validation data |
| `verify_backend_inference.py` | Used old validation data as its texts |
| `run_experiment_xlmr_470.py check` | Loaded consumed data and recomputed its split |
| `eval_set.py evaluate` and `eval_set.evaluation_report()` | External predictions have no verifiable training data |

The earlier refusals of the baseline evaluator, M9 to M11, M13, every training command and both model classes' `train()` methods remain. **Activation does not unblock training.**

## Registry file

The file is `data/consumed/consumed_registry_v<N>.json`, which is Git-ignored. Treat it as sensitive: IDs are stored as they are, and hashes of short comments can be guessed.

| Field | Content |
|---|---|
| `format` | `centi-consumed-registry/1` |
| `normalisation` | `centi-match/1` |
| `version` | Integer N |
| `created` | `date` (YYYY-MM-DD) and `decision` (a short name without spaces) |
| `sources` | List of `name`, `sha256`, `records`, sorted by `sha256` |
| `ids` | Sorted, unique stable IDs |
| `text_sha256` | Sorted, unique exact-text hashes |
| `match_sha256` | Sorted, unique normalized-text hashes |
| `counts` | `records` (sum over sources), `ids`, `text_sha256`, `match_sha256` |

No other field is accepted. There is no text, label, username, post ID, URL or split name. The only accepted bytes are those of `consumed_registry.canonical_bytes()`: UTF-8 JSON, sorted keys, compact separators and a final newline. The same inputs, date and decision name therefore give the same file.

Versions are additive. Every pinned version must be present and valid, and their union is enforced.

### Companion build record

The builder also writes `docs/provenance/consumed_registry_v<N>.build.json` (design decision 4). It is the only build file committed; the registry stays local. It uses the same canonical bytes as the registry.

| Field | Content |
|---|---|
| `format` | `centi-consumed-registry-build/1` |
| `version` | Integer N |
| `created` | `date` and `decision`, as in the registry |
| `registry` | `path`, `sha256` (of the registry file) and `counts` (as in the registry) |
| `hash_counts` | `from_source_text`, `from_redaction_logs`, `in_both`, `registry_text_sha256` |
| `sources` | List of `name`, `path`, `sha256`, `records`, `expected_sha256` (or null), sorted by `name`. **Corrected 2026-11-26:** the wording "`expected_sha256` (or null)" above is stale, and the field list is incomplete. Each source has seven fields: `name`, `path`, `sha256`, `records` (observed count), `expected_records` (expected count; may be `null` when unknown), `expected_sha256` (never null) and `hash_check` (`recorded` or `session`); see "Source table". Still sorted by `name` (the registry's own `sources` are sorted by `sha256`). |
| `redaction_logs` | List of `id`, `path`, `sha256`, in the builder's approved order |
| `builder` | `path` and `sha256` of `scripts/build_consumed_registry.py` |
| `runtime` | `python` and `pandas` versions |
| `command` | The builder's arguments, as a list |

It contains no text, label, ID or record-level hash. Every path, including those in `command`, is repository-relative with forward slashes.

## Phase 2: building and activating (v1 built, verified, pinned and activated; Step 5 rebuild matched; Step 8 selected synthetic suite passed; Step 7 committed in `ef908c2`)

The builder, `scripts/build_consumed_registry.py`, is implemented and passes its synthetic tests (2026-11-23). On 2026-11-25 it gained the fixed redaction-log list, separate hash counts, the companion build record and a read-only `--verify` mode. Its synthetic tests pass (2026-11-25). The owner ran it on the real sources for v1 (Step 3), and v1 is pinned (see "Pinning and activation").

1. The owner records the sources, their expected counts and an attestation that the list is complete.
2. The owner confirms each source against an earlier recorded hash where one exists, so an already altered file is not trusted.
3. The owner runs the builder once, locally, outside any AI session. It reads only IDs, text and redaction-log hashes, never labels, split files or `eval_set.csv`. The consumed datasets' text includes protected rows, so this read needs explicit authorization. The owner has given it (see "Step 3 authorization" below).
   The builder takes exactly the 46 sources in its fixed `SOURCES` table, each as `--source ID PATH RECORDS KIND:SHA256` (see "Source table" below).
4. The builder never overwrites or deletes a file and never edits the pins.
   - The output must be `data/consumed/consumed_registry_v<N>.json`. The folders `data/consumed/` and `docs/provenance/` must already exist; it creates none. (**Corrected 2026-11-26:** this path applies unless `--companion-output` is supplied for a Step 5 reproducibility rebuild, which writes both outputs to new paths; see step 5.)
   - It refuses if the registry or its companion already exists.
   - It writes the companion build record `docs/provenance/consumed_registry_v<N>.build.json` first, then the registry.
   - If the registry write fails, the companion is left in place and a message says so. That companion is incomplete and must not be committed or pinned.
   - It prints the counts, the separate hash counts (from source text, from redaction logs, in both, in the registry), the registry file's SHA-256 and the companion's path. It prints no text, ID or record hash.
5. The owner rebuilds and confirms that the hash is identical. This is a registry-hash reproducibility comparison; it is not the Step 5a verification. Performed for v1 by the owner; the hash matched (see "Step 5 rebuild and Step 8 selected synthetic tests").
   - The rebuild repeats the Step 3 command exactly (same `--version`, `--date`, `--decision` and all 46 `--source` arguments; the fixed redaction logs are unchanged), except that `--output` names a new registry path and `--companion-output` (added 2026-11-25) names a new companion path, for example `--output data/consumed/rebuild/consumed_registry_v<N>.json --companion-output data/consumed/rebuild/consumed_registry_v<N>.build.json`.
   - Both paths must be inside the repository, must differ from each other, and must not exist; their folders must already exist (the builder never creates one, so the owner creates `data/consumed/rebuild/` first). The builder checks both before writing either and refuses rather than overwrite, so the original registry and companion are never touched.
   - The output paths are recorded only in the rebuild's own companion, never in the registry, so identical inputs give byte-identical registry files. The owner compares the printed `registry file sha256` with the original's, or runs `(Get-FileHash -Algorithm SHA256 -LiteralPath data/consumed/rebuild/consumed_registry_v<N>.json).Hash.ToLower()` and checks it equals the original's SHA-256.
   - The rebuild's companion is a reproducibility record, not the build record: `--verify` reads only the default paths, and it is neither committed nor pinned unless the owner decides otherwise.
   - 5a. The owner runs the builder's read-only verification (design decision 6, 2026-11-25): `python scripts/build_consumed_registry.py --verify --version <N>`. It checks that:
     - the companion exists, is in canonical bytes, has exactly the build record fields and the right format and version;
     - its registry path is `data/consumed/consumed_registry_v<N>.json`, and the registry file exists with the SHA-256 the companion records;
     - the guard's own parser accepts the registry, and its counts, `created` and sources (name, SHA-256, records) equal the companion's;
     - the hash counts reconcile: from source text + from redaction logs − in both = the registry's `text_sha256` count;
     - the redaction logs (IDs, paths, hashes, in order) equal the builder's approved list;
     - every recorded path is repository-relative with forward slashes;
     - the recorded command matches the companion's own fields;
     - the recorded builder path is `scripts/build_consumed_registry.py`, and its hash equals either the current builder or an approved historical builder (below); in both cases Git must also show the current builder is tracked and unchanged against `HEAD`;
     - the recorded runtime versions are not empty;
     - the sources equal the fixed `SOURCES` table: all 46 IDs, with their paths, expected counts (or `unknown`), hash kinds and hashes, and every known expected count equals the observed count (see "Source table" below).

     **Approved historical builders** (`ACCEPTED_BUILDERS` in the builder, fixed and committed). The only entry is commit `4473f84bcde7c73b7766cf17136ed5b30db47f69`, where `scripts/build_consumed_registry.py` has SHA-256 `42ba2399cdc197c6220dcf7fba9fa52eb803c4653b464c52985d0599a2579a2d`; this is the builder identity recorded in the v1 companion (owner-inspected, 2026-11-25). It lets the v1 companion pass verification after later builder changes are committed. A recorded hash is accepted this way only when it is on the list and Git, run with `--no-replace-objects` and `--end-of-options`, confirms that the full 40-character commit exists, is an ancestor of `HEAD`, and holds a `scripts/build_consumed_registry.py` blob with exactly that SHA-256. The builder path is fixed; the companion's path is never used to look anything up. Git history is never searched for other matches. It fails closed: a history missing that commit or builder blob, a Git error or timeout, a different path or hash, or any malformed list entry (not a 40-character lower-case commit ID, or not a SHA-256) means `NOT READY FOR PINNING`. A historical match skips no other check. Adding an entry needs an owner decision recorded here.

     It opens files for reading only, re-reads no source or log file, writes nothing and never edits `PINS`. It prints `READY FOR PINNING` with the registry hash and companion path (exit code 0), or `NOT READY FOR PINNING` with the reason (exit code 1). Only `READY FOR PINNING` permits going on to step 6. A failed or missing verification means the registry is not ready for pinning. The runtime guard is unchanged and trusts only the pin.
6. The owner adds `(version, sha256)` to `PINS` in `scripts/consumed_registry.py`.
7. A second reviewer, if available, compares the pin with the file and with the companion record's registry hash, and checks that no earlier pin was removed or changed. The owner commits the pin together with the companion record at `docs/provenance/consumed_registry_v<N>.build.json`.
8. Run the synthetic test suite before relying on the guard.

Never copy a test pin into `PINS`.

### Pinning and activation (recorded 2026-11-25)

- **Step 5a verification:** the owner ran `python scripts/build_consumed_registry.py --verify --version 1` outside any AI session. It printed `READY FOR PINNING: registry v1 sha256 501943e79a03bef79943f539378f9f4de3d5b4404ed09a3e69f4237770e19ef5`.
- **Read-only hash check:** in the AI session, the SHA-256 of `data/consumed/consumed_registry_v1.json` was computed read-only and equals `501943e79a03bef79943f539378f9f4de3d5b4404ed09a3e69f4237770e19ef5`. The registry was not otherwise read, rebuilt or re-verified in the session.
- **Owner authorization:** the owner explicitly authorized pinning registry v1 and activating the runtime guard together (Step 6).
- **Pin:** `PINS = ((1, "501943e79a03bef79943f539378f9f4de3d5b4404ed09a3e69f4237770e19ef5"),)` in `scripts/consumed_registry.py`. No other pin exists, and the guard logic is unchanged.
- **Activation status:** the guard is active. Guarded preparation, export and evaluation no longer refuse with `trust_config_invalid`. They check every input against registry v1 and refuse the whole input on any match. A missing or altered registry file refuses (`registry_unavailable` or `registry_untrusted`). Activation does not unblock training, and no independent fresh evaluation set exists.
- **Not performed:** the Step 5 reproducibility rebuild. (Later: performed by the owner, and the hash matched; see "Step 5 rebuild and Step 8 selected synthetic tests".)
- **Pending:** Step 7. A second reviewer, if available, compares the pin with the file and the companion record's registry hash. The owner commits the pin together with `docs/provenance/consumed_registry_v1.build.json`. (Later: completed in commit `ef908c2`; see "Step 7 commit".)
- **Unchanged:** R10, R-O, R-U and R-B remain unresolved. P5 evaluation is not authorized.

### Step 5 rebuild and Step 8 selected synthetic tests (recorded 2026-11-26)

- **Step 5 reproducibility rebuild:** the owner ran the rebuild outside any AI session, with the Step 3 arguments and new `--output` and `--companion-output` paths. It completed successfully, and the rebuilt registry's SHA-256 matched the pinned original: `501943e79a03bef79943f539378f9f4de3d5b4404ed09a3e69f4237770e19ef5`. The rebuild's companion is not committed or pinned.
- **Step 8 selected synthetic test suite:** run on owner approval at `HEAD` `ef908c2` with `.venv\Scripts\python.exe -m unittest` on 34 selected test modules (`PYTHONPATH` set to `backend\tests` for the run only). Result: 569 tests run, 567 passed, 2 skipped, 0 failures, 0 errors, exit code 0, 223.2 seconds. The run reported no blocked access to the real `data/` folder. Afterwards Git status was unchanged and the original registry's SHA-256 was still `501943e79a03bef79943f539378f9f4de3d5b4404ed09a3e69f4237770e19ef5`.
- **Selected suite only, not the full repository suite.** The excluded modules were not run: `test_eval_pipeline`, `test_v1_en_improvement`, `test_csv_pipeline`, `test_evaluation`, `test_experiment_cv`, `test_experiment_integrity`, `test_validate_dataset` and `test_frontend`. They were excluded because they start script subprocesses outside the test sandbox, read real files under `data/` or `artifacts/`, or launch a browser. The two skipped tests were not identified.
- **What this does not establish:** full test coverage, evaluation readiness, P5 approval or training authorization. Step 7 was completed separately (see "Step 7 commit"). R10, R-O, R-U and R-B remain unresolved. P5 evaluation is not authorized. Training stays blocked.

### Post-pin verification (2026-11-27)

- **Run:** on 2026-11-27 the owner ran `python -B scripts/build_consumed_registry.py --verify --version 1` outside any AI session, with the project's `.venv` active. The commit checked out at the time of the run was not recorded.
- **Output:** `READY FOR PINNING: registry v1 sha256 501943e79a03bef79943f539378f9f4de3d5b4404ed09a3e69f4237770e19ef5 (companion docs/provenance/consumed_registry_v1.build.json)`. Exit code `0`. The success message reads "READY FOR PINNING" even after pinning; it is the command's only success message.
- **Pinned-hash comparison:** `--verify` does not read `PINS`. The owner compared the printed hash separately with the v1 entry in `PINS` in `scripts/consumed_registry.py`; they are identical.
- **Builder path:** the current builder (last changed in `d7781ce`) differs from the builder recorded in the companion (SHA-256 `42ba2399cdc197c6220dcf7fba9fa52eb803c4653b464c52985d0599a2579a2d`). The builder check therefore passed through the approved historical builder in `ACCEPTED_BUILDERS`, commit `4473f84`, including its Git ancestry check against the real repository.
- **What this establishes:** the local registry matches its companion record and the pinned hash. This is the first `--verify` run recorded after pinning.
- **What this does not establish:** the builder version used at Step 5a, or fresh-clone reproducibility. R10, R-O, R-U and R-B remain unresolved. P5 preregistration is approved; dataset collection, freezing, scoring and independent evaluation remain unauthorized. Training stays blocked.

### Step 7 commit (recorded 2026-11-26)

- **Completed:** on the owner's statement, Step 7 was completed and committed as `ef908c2227315abc604151ca9fffea112250c75a`, message "feat: pin and activate consumed registry v1". That commit contains the pin in `scripts/consumed_registry.py` and the companion record `docs/provenance/consumed_registry_v1.build.json`.
- **Not recorded here:** whether a second reviewer took part (Step 7 asks for one only if available).
- **Unchanged:** R10, R-O, R-U and R-B remain unresolved. P5 evaluation is not authorized. Training stays blocked.

### Step 3 authorization (recorded 2026-11-25)

The project owner has explicitly authorized Step 3: running the builder committed at `049cf7d` once, against the 46 approved sources in its `SOURCES` table and the fixed P1, P2 and P4 redaction logs in `REDACTION_LOGS`.
- **Who and where:** the owner runs the build manually, in a normal PowerShell session outside any AI session, because it reads raw project data.
- **Not yet done:** at the time this is recorded, the build has not been run. No registry or companion record exists. (Later: the owner ran the build; see "Pinning and activation".)
- **Not authorized:** the Step 5a verification (`--verify`) of the resulting companion record, pinning (Steps 6–7) and activation each still need separate explicit owner authorization. P5 evaluation is not authorized.
- **Unchanged:** all owner decisions, the source table, hashes, counts, open risks (R-O, R-U, R-B) and R10.

### Step 2 results (2026-11-25)

Read-only SHA-256 checks of raw file bytes (`sha256sum -b`), run on the owner's authorization. No file contents, rows, labels or counts were read. Scope, baselines and gaps follow the [inventory record](consumed_registry_inventory_record.md) and the signed [step-1 attestation](consumed_registry_phase2_step1_attestation.md) (section 8 decisions). A match shows that the file's bytes equal the earlier recorded hash. It does not show that the file was used historically, and it does not detect unrecorded runs (R-U).

**Registered candidates (47)**
- **21 with an earlier recorded hash:** all exist, and all MATCH.
- **9 byte-identical duplicates (inventory §3.3):** all exist, and each is byte-identical to its registered twin now (decision 10). These hashes were computed to compare twins. They are not earlier recorded baselines.
- **26 with session hashes only:** not compared. They have no earlier recorded hash, and none was invented (G-7, decision 9). Their existence was not checked.

**Provenance and lineage files with a recorded path and baseline (11), all MATCH:** P1, P2, P3, P4, P7 (baseline from `docs/provenance/xlmr_tv_v1_en_01_retrospective_attestation.md:126`, decision 13(a)), P8, the merged manifest and `dataset_review_22.json` (P9), L2, L3 and L4.

**L5–L9, all MATCH.** The baseline and the current hash are identical for each file.

| ID | Path (owner-confirmed) | SHA-256 |
|---|---|---|
| L5 | `data/annotations/worksheets/language_confirmation_TWX384.csv` | `31141425e5c4c45710c39adabe5e503c48a7e618be35eca1c25a8c7449ee2ce1` |
| L6 | `data/annotations/worksheets/language_confirmation_TWX384_owner_01.csv` | `82378b0b4161d06f6fce962589a5eaa112911c20d84f9e20113c6046447db5ae` |
| L7 | `data/annotations/worksheets/adjudication_TWX384_done.csv` | `d8c4d33ac79ad83038365440271928a2da9657f3a08e54a188fff122f940ba83` |
| L8 | `data/annotations/worksheets/adjudication_TWX627.csv` | `ed7706b1ac3f89a02c17de51a30095767cdb7da618cc005d8cf77b947c4cacfa` |
| L9 | `data/annotations/worksheets/adjudication_TWX627_batch_02.csv` | `436fa1c1e29bc0441ae066f9962c9d57d308e390b2d801db3023a98194d0b5d9` |

- The inventory recorded only file names and baselines for L5–L9 (U-P1). The owner confirmed each directory before hashing.
- A second L5 candidate, `data/imports/x_fresh_384/language_confirmation_TWX384.csv`, was not opened or hashed. If it is a byte-identical copy, this check cannot tell which file was used historically.
- The logs cited for L8 and L9 were not opened to check what they state.

**Not checked or unresolved (unchanged)**
- The six P9 manifests without a recorded hash. Other files without a recorded path or baseline remain as documented in the inventory record and the attestation.
- P6: its hash is not used at step 2 (decision 13(c)). N4 (decision 2), X1, N1 and N2 (decision 11) are outside the step-2 hash check.
- R-O (an omitted consumed file), R-U (unrecorded runs) and R-B (undocumented baseline runs) remain open.
- Expected counts, owner decisions and the pre-build condition G-0 (decision 14) are not changed by this section.

**Status**
- Every in-scope source with an earlier recorded hash and a confirmed path has been compared, and all match.
- The step reads "the owner confirms each source". **Owner acceptance (2026-11-25):** the owner explicitly accepts these results; the limitations, exclusions and unresolved risks above; that a matching hash shows byte equality with a recorded baseline, not historical consumption; that files without a recorded baseline or confirmed path remain unchecked; and that R-O, R-U and R-B remain unresolved. Step 2 is complete for the sources in scope, within these limits.
- This section does not establish Phase 2 readiness. It does not authorize step 3, pinning, activation, P5 or any evaluation.

### G-0 completion reconciliation (2026-11-25)

The project owner reviewed the G-0 pre-build conditions against the committed Git evidence and the recorded Phase 2 Step 1 and Step 2 results.

The reconciliation found that the substantive G-0 requirements are satisfied in Git, subject to the recorded limitations and qualifications.

The signed attestation remains unchanged. Its earlier DRAFT and outstanding-commit status statements are historical text and are superseded by this dated reconciliation.

This reconciliation does not authorize Phase 2 Step 3, consumed-registry construction, pinning, activation, or P5 evaluation. Step 3 required separate explicit owner authorization, which has since been given (see "Step 3 authorization" above). The build must be run by the owner outside any AI session.

P6's directory condition is satisfied. During the owner-authorized read-only redaction-log investigation (2026-11-25), `data/annotations/working/review_23_privacy_followup_log.csv` was found to exist as a regular file, and its raw-byte SHA-256 matched the value recorded in `dataset_review_23.json`: `543a5c42d2d8b6fb3fe48ff9ec82b684f719c08d6fcb4076643dccc72dd405c6`. This establishes current file existence and hash agreement only. It does not establish historical consumption, completeness or approval to select P6. Decision 13(c)'s exclusion of the P6 hash from Step 2 is unchanged. P6 remains held pending provenance clarification and is not selected.

### Redaction-log selection and Step 3 auditability requirements (2026-11-25)

Owner decisions recorded on 2026-11-25. They select the redaction logs the builder must use. Under design decision 7 below, the selection is enforced by a fixed list in the builder, not passed with `--redaction-log`. They do not authorize Step 3, the build, pinning, activation or P5.

**Selected logs**

| ID | Path | Accepted SHA-256 |
|---|---|---|
| P1 | `data/annotations/working/review_08_privacy_log_combined.csv` | `c69d673f257d3b956d72ebc4f793bfa1b4b25a33186dd5dc2eec6b7ba017cd43` |
| P2 | `data/annotations/working/twx384_02_privacy_log.csv` | `d2b1f20897ed33196f66e855702b142853fbc4cb31a8af402b69f93b13f1ed16` |
| P4 | `data/annotations/working/twx627_01_privacy_applied_log.csv` | `56d1833a9a8f5d61e1e853ddb021f3953624dd2d032eb151bc29fbd955dacf3b` |

- These values match the previously recorded baselines ([inventory record](consumed_registry_inventory_record.md) §4; Step 2 results above). They must be verified against the actual files immediately before the owner-run build.
- P2: the owner's instruction gave a 63-character value with one character missing. On 2026-11-25 the owner chose the recorded 64-character baseline shown here.

**Other candidate dispositions**
- **P3** (`twx384_07_privacy_followup_log.csv`): held pending the R10 investigation.
- **P5** (`review_03_privacy_log.csv`): not selected. Its session-only hash evidence is accepted, but that does not authorize its inclusion.
- **P6** (`review_23_privacy_followup_log.csv`): held pending provenance clarification.
- **P10** (`review_06_privacy_pilot_log.csv`): held pending pilot provenance clarification.
- **P11** (`twx622_02_privacy_log.csv`): excluded. TWX622 remains outside the selected registry scope.

**Mandatory Step 3 auditability requirements**

These are newly accepted owner requirements. Step 3 must not proceed until each is implemented and verified:

1. Verify every selected redaction log's raw-byte SHA-256 against its approved value before consuming it.
2. Reject missing, unexpected or mismatched selected inputs.
3. Preserve the exact selected paths and hashes in the registry output or in a durable companion build record.
4. Record the exact builder command and the resulting registry hash.
5. Distinguish source-record hashes from redaction-log hashes in the build evidence.

**Implementation status (2026-11-25).** The builder implements requirements 1–5 and passes its synthetic tests. It has not been run on real sources, so none is verified on the real files.
1. It checks each selected log's raw-byte SHA-256 against its approved value before parsing it.
2. It refuses a missing, mismatched, empty or invalid selected log, and an approved list that is invalid or repeats an ID, path or hash. Logs cannot be passed as arguments.
3. The companion build record holds each selected log's ID, path and hash. `--verify` checks them against the approved list.
4. The companion holds the builder command (repository-relative paths) and the registry hash.
5. The companion's `hash_counts` give hashes from source text, from redaction logs and in both, separately.

**Correction (2026-11-26).** The implementation status above ("It has not been run on real sources, so none is verified on the real files") is out of date. Later, the owner ran the builder on the real sources (Step 3); the owner-run Step 5a run (recorded under "Pinning and activation" as `python scripts/build_consumed_registry.py --verify --version 1`) printed `READY FOR PINNING` for registry v1 before pinning; and the owner ran the Step 5 rebuild, whose hash matched. Step 5a checked the registry and companion record before pinning; no verification of the pinned registry after pinning is recorded. The Step 8 selected synthetic suite passed at `ef908c2`: 569 tests run, 567 passed, 2 skipped, across 34 modules; this is not the full repository suite. Limitations: no fresh-clone run is recorded; no `--verify` run after pinning is recorded; the exact builder version used for Step 5a has not been established, so it is not claimed that the historical-builder Git ancestry check was exercised against real Git.

**Correction (2026-11-27).** The limitation "no `--verify` run after pinning is recorded" above no longer holds: see "Post-pin verification (2026-11-27)". That run passed through the approved historical builder `4473f84`, so the historical-builder Git ancestry check has now been exercised against real Git. The other limitations stand: no fresh-clone run is recorded, and the exact builder version used for Step 5a has not been established.

**Limitations**
- R10 remains unresolved: it is not established that `original_text_sha256` hashes the text before redaction.
- P6 and P10 are not approved. P5 is not selected.
- The recorded baseline hashes have not yet been reverified as part of a build.
- Selecting a log does not by itself establish historical consumption.

### Step 3 builder design decisions (2026-11-25)

Owner decisions recorded on 2026-11-25. They settle design direction only. They do not authorize builder or guard implementation, tests, registry construction, pinning, activation or P5 evaluation.

1. **Source hashes:** the mandatory source-hash requirements are not expanded. The existing source-hash policy is retained.
2. **Companion build record:** it is committed alongside the consumed registry, subject to repository policy.
3. **Registry format:** a separate companion build record is accepted. The existing registry format (`centi-consumed-registry/1`) is not changed.

**Repository policy at the time of recording**
- `data/*` is Git-ignored (`.gitignore` line 27), so every file under `data/consumed/` is ignored.
- This record treats the registry file as Git-ignored and sensitive (see "Registry file"). The committed artefact is its pin in `PINS`, not the file.
- This section does not change any ignore rule.

**Further owner decisions (2026-11-25).** The owner approved four design recommendations. Like decisions 1–3, they settle design direction only and authorize no implementation, tests, build, pinning, activation or P5.

4. **Application of decision 2:** only the companion build record is committed, at the tracked path `docs/provenance/consumed_registry_v<N>.build.json`. The registry file stays local, Git-ignored and sensitive. Neither file is force-added, and no ignore exception is made.
5. **Empty logs:** the builder refuses a selected redaction log with no data rows.
6. **Pre-pin gate:** before pinning, the companion record must pass a read-only verification (Phase 2 steps 5a and 7). The runtime guard is unchanged and still trusts the pin alone.
7. **Log selection:** the approved redaction logs are a fixed list in the builder, changed only by a reviewed commit (like `PINS`). The free-form `--redaction-log` option is removed.

Implementation status (2026-11-25): decisions 4–7 are implemented in the builder; see Phase 2 steps 4 and 5a. This does not authorize Step 3, the build, pinning, activation or P5.

**Owner decision (2026-11-26): retrospective implementation authorization.** The owner confirms that the earlier "Yes, proceed" implementation authorization covered all consumed-registry builder decisions 4–7 (above) and 6a–6c (see "Source table" below), including implementation that may have occurred before that authorization. This clarifies authorization for the previously approved implementation scope only. It does not authorize new implementation, tests, registry build, verification, activation, staging, commit or push. Recorded by an AI coding assistant from the owner's instruction; it is not a signature.

**Limitation:** R10 remains unresolved. Verifying a log's raw-byte hash establishes that the file is unchanged. It does not establish that `original_text_sha256` hashes the text before redaction.

### Source table (owner decisions A–D, 6a–6c, 2026-11-25)

The owner settled the builder's source inputs on 2026-11-25. These decisions do not authorize Step 3, the build, pinning, activation or P5.

- **A. Unknown counts:** the eight sources whose expected count is `unknown` (B3, B4, B5, B7, B12 by attestation decision 1; B9, C4, C5 by U-B9 and U-C) stay unknown. No count is invented and zero is never substituted. The observed count is recorded separately.
- **B. B6:** `data/evaluation/eval_v1_en_01/eval_set.csv` is not a separate source. The inventory records it as covered through B1.
- **C. Names:** each source's name is its inventory ID.
- **D. Session-only hashes:** the 26 session-only hashes are build-time integrity checks, labelled as session-only and never as historical baselines. A mismatch stops the build. No hash is refreshed or replaced.
- **6a.** Every source hash on the command line carries an explicit `recorded:` or `session:` label; an unlabelled hash is refused.
- **6b.** The builder holds a fixed table, `SOURCES`, of the 46 approved sources (ID, path, expected count or `unknown`, hash kind, SHA-256), changed only by a reviewed commit, like `REDACTION_LOGS`.
- **6c.** All 46 IDs are required. A missing, repeated or unexpected ID, or an ID given with another path, count, label or hash than its table entry, is refused before any file is read.

**Derivation of the table.** The 46 entries were generated by script from inventory record §3.1 and §3.2 as committed at `6db3156` (the version the signed attestation adopts), not copied by hand. The working copy was confirmed identical to that commit. B6 was dropped (decision B). Paths in §3.2 take the directory the inventory states for that table, `data/annotations/working/`. The expected count is the inventory "Rows" value, except `unknown` for the eight sources under decision A. The hash kind is `recorded` where the inventory labels the hash "recorded" (including "recorded and session"), otherwise `session`. The result: 46 unique IDs, paths and hashes; **20 recorded and 26 session-only hashes**; eight unknown counts. Step 2's figure of 21 recorded hashes counted the 47 registered candidates and includes B6, which is not a source here.

**What a check shows.** A `recorded` match shows the bytes equal an earlier recorded baseline. A `session` match shows only that they equal the hash measured in the Stage 2 metadata check; it is not a historical baseline and says nothing about historical use. Neither shows that the list is complete (R-O remains).

**Implementation status (2026-11-25).** Implemented in `scripts/build_consumed_registry.py` with synthetic tests in `backend/tests/test_build_consumed_registry.py`. The tests have not been run. The builder has not been run on real sources.
- Each `--source` is `ID PATH RECORDS KIND:SHA256`, where `RECORDS` is a positive integer or `unknown` and `KIND` is `recorded` or `session`.
- Each source's hash is checked against the table before the file is parsed. A refusal names the kind ("differs from the session-only hash"). A source with no data rows is refused whether its count is known or unknown.
- Each companion source records `records` (observed), `expected_records` (the table's count, `null` for unknown), `expected_sha256` and `hash_check` (`recorded` or `session`). The recorded command writes `unknown` and the labelled hash. The registry format is unchanged: its `sources[].records` is the observed count.
- `--verify` also refuses a companion whose sources differ from `SOURCES` in IDs, paths, expected counts, hash kinds or hashes, or whose known expected count differs from the observed count.

**Correction (2026-11-26).** The implementation status above ("The tests have not been run. The builder has not been run on real sources.") is out of date; see the correction under "Mandatory Step 3 auditability requirements" for the owner-run Step 3 build, the owner-run Step 5a run (`READY FOR PINNING`, before pinning), the matching Step 5 rebuild, the Step 8 selected synthetic suite at `ef908c2` (569 run, 567 passed, 2 skipped, 34 modules; not the full suite) and the limitations that remain (no fresh-clone run, no `--verify` after pinning, Step 5a builder version not established).

**Correction (2026-11-27).** A `--verify` run after pinning is now recorded (see "Post-pin verification (2026-11-27)"). No fresh-clone run is recorded, and the Step 5a builder version is still not established.

## Limits

- **Direct library calls cannot be controlled.** Code that calls scikit-learn, PyTorch, `build_pipeline().fit()`, `split_dataset()`, pandas or the metric functions directly does not pass through this guard.
- **Training provenance is written by whoever trained.** `evaluate` recomputes the records a model lists, but cannot detect records it omits.
- **Read-only screens are not guarded:** the validator, progress report, provenance check and cross-batch duplicate audit. Their output is not proof that records are fresh.
- **Pins protect against accidents and data tampering,** not against someone who can edit the code. They are reviewable only once committed.
- **Registration after an evaluation is an owner step.** Until a set is registered, the code does not prevent evaluating it again.

Consumption is separate from data use. This grants no permission and adds no permission field: see [permission_workflow_removal.md](permission_workflow_removal.md).
