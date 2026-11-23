# Consumed-record registry

**Status: the registry is not pinned, not activated and not operational. Whether a registry file has been built (populated) is unverified.** The guard and the builder are implemented and pass their synthetic tests (2026-11-23, temp folders inside the project). `PINS` is empty, so every guarded operation refuses.

| Phase | Content | Status |
|---|---|---|
| 1 | Guard code, synthetic tests, documentation | Implemented. Synthetic tests pass (2026-11-23) |
| 2 | Builder code (`scripts/build_consumed_registry.py`), then the owner builds the registry locally, approves and commits its pin | Builder implemented and passes synthetic tests (2026-11-23). Population unverified; pinning and activation not done. Needs separate authorization |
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

## Phase 2: building and activating (not authorized yet)

The builder, `scripts/build_consumed_registry.py`, is implemented and passes its synthetic tests (2026-11-23). It has not been verified as run on real sources, and no pin exists.

1. The owner records the sources, their expected counts and an attestation that the list is complete.
2. The owner confirms each source against an earlier recorded hash where one exists, so an already altered file is not trusted.
3. The owner runs the builder once, locally, outside any AI session. It reads only IDs, text and redaction-log hashes, never labels, split files or `eval_set.csv`. The consumed datasets' text includes protected rows, so this read needs explicit authorization.
4. The builder never overwrites a file and never edits the pins. It prints counts and the file hash only.
5. The owner rebuilds and confirms that the hash is identical.
6. The owner adds `(version, sha256)` to `PINS` in `scripts/consumed_registry.py`.
7. A second reviewer, if available, compares the pin with the file and checks that no earlier pin was removed or changed. The owner commits it.
8. Run the synthetic test suite before relying on the guard.

Never copy a test pin into `PINS`.

## Limits

- **Direct library calls cannot be controlled.** Code that calls scikit-learn, PyTorch, `build_pipeline().fit()`, `split_dataset()`, pandas or the metric functions directly does not pass through this guard.
- **Training provenance is written by whoever trained.** `evaluate` recomputes the records a model lists, but cannot detect records it omits.
- **Read-only screens are not guarded:** the validator, progress report, provenance check and cross-batch duplicate audit. Their output is not proof that records are fresh.
- **Pins protect against accidents and data tampering,** not against someone who can edit the code. They are reviewable only once committed.
- **Registration after an evaluation is an owner step.** Until a set is registered, the code does not prevent evaluating it again.

Consumption is separate from data use. This grants no permission and adds no permission field: see [permission_workflow_removal.md](permission_workflow_removal.md).
