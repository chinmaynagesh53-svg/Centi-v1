# Decision: P12 scoring route design for the fresh independent English evaluation

**Date:** 2026-11-23. This record was written on that date. It does not backdate any approval or other record.
**Authority:** the project owner's answers of 2026-11-23 to four design questions, given within the instruction that
authorised P8, P10, P6, P12 and P13 in sequence. An AI coding assistant wrote this record from those answers. It is
not a signature.
**Status:** **APPROVED** owner decisions (2026-11-23). The design in
`docs/evaluation/v1_en_scoring_route_design.md` is approved as amended here. This record authorises the engineering
of the route on synthetic data only. It authorises **no** pre-registration, freeze, model load on real data,
evaluation run, registry build, activation or registration, or commit.

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

## 1. Open questions A–F (design §10)

All six recommendations are adopted:
- **A:** a subcommand of `scripts/eval_pipeline.py`.
- **B:** a fixed output path derived from the set ID, refused if it exists. Registering the set in the consumed-record
  registry after the run stays an owner step (sequence step 7); the route does not write to the registry.
- **C:** this route alone may load a `research_only` model.
- **D:** W5 is read from the pinned benchmark result; the route times nothing.
- **E:** `git rev-parse HEAD`, plus `git status --porcelain` on the pinned files.
- **F:** per-member comment ID, predicted label and uncalibrated model score are written inside the published result.

The pre-registration (P5) file is machine-readable JSON holding the design §3 fields.

## 2. Review findings (2026-11-23 design review)

| # | Decision |
|---|---|
| 1 | §8 lists P13: step 4 cannot pass until the pinned code is committed |
| 2, 3 | Labels are read from step 5 (`verify` loads the set); the §2 sentence is corrected, and steps 5 and 6 are one step |
| 4 | Leakage hashes use `normalise_for_duplicates`, the normaliser of the frozen manifest's `normalised_text_sha256`. The route refuses a run record that does not name it |
| 5 | The route has its own checked load path: the safetensors SHA-256 must equal P5's candidate hash before loading, and `research_only` is accepted there only. The app's loader is unchanged |
| 6 | P5 pins the exact versions of torch, transformers, scikit-learn, numpy and pandas; the route refuses on any mismatch. A change needs a recorded owner decision, never an override flag |
| 7 | The pinned W5 result's `weights_sha256` must equal P5's candidate hash |
| 8 | The predicted label is the argmax of the class scores |

## Addendum 2026-11-23: evaluation-run companion record

Owner decision of 2026-11-23, given in answer to a design question. It adds to decision 4 and does not reword it.
An AI coding assistant wrote this from that answer. It is not a signature.

| # | Decision |
|---|---|
| 4a | The original training run record stays byte-for-byte unchanged. P5's existing `run_record` {path, sha256, normaliser} may reference an immutable evaluation-run companion record (`centi-run-record-companion/1`: `format`, `created`, `run_record` {path, sha256} of the original, `leakage_normaliser`), so the P5 schema is unchanged. `leakage_normaliser` names `normalise_for_duplicates` strictly as the evaluation-time leakage normaliser. The route checks both hashes (P5 → companion, companion → original) and reads IDs and normalised-text hashes from the original only. An original that names another normaliser still refuses. No companion has been written for any real run record |
| 4b | The loaded-module tripwire also runs after metrics are computed, immediately before `evaluation.json` is published |

## Addendum 2026-11-24: commit check (owner decision B2)

Owner decision B2 of 2026-11-24. Added on that date. It amends decision E and does not reword it; sections 1 and 2
and the 2026-11-23 addendum stay as written. An AI coding assistant wrote this from the owner's instruction. It is not
a signature.

| # | Decision |
|---|---|
| E1 | Step 4 no longer requires `HEAD` to equal P5's pinned commit. It requires that commit to be an ancestor of `HEAD` (`git merge-base <commit> HEAD` equals the commit). Pinned-file integrity is still enforced: every `.py` file under `backend/app/` and `scripts/` must hash to its P5 value with none added or removed, and `git status --porcelain` must list no pinned file. A change to any pinned file still needs a recorded owner decision and a new P5 file, never an override flag. Implemented in `scripts/preregistered_route.py` (`check_code`) with synthetic tests, committed in `4a22958`. The design text in `docs/evaluation/v1_en_scoring_route_design.md` (§ step 4 and question E) is not edited; this addendum supersedes its `HEAD` equality wording |

## Addendum 2026-11-26: model-file integrity (owner decision M1)

Owner decision M1 of 2026-11-26, chosen in answer to the M1 assessment (option C). Added on that date. It adds to
step 8 and does not reword earlier decisions. An AI coding assistant wrote this from the owner's answer. It is not a
signature.

| # | Decision |
|---|---|
| M1 | P5's `candidate` gains a required field `metadata_sha256`. Before the model loads, the route refuses unless the candidate folder's `metadata.json` hashes to it, and it re-checks this at step 10. `metadata.json` lists the SHA-256 of `config.json`, `tokenizer.json`, `tokenizer_config.json` and `model.safetensors`, and the model wrapper (`XlmRoberta.load`, unchanged) refuses a listed file that does not match it or any unlisted file, so anchoring `metadata.json` fixes all four files. `model.safetensors` keeps its own P5 hash check. The format string stays `centi-preregistration/1` (no P5 file existed). Approved baseline: `8f8ac8cf7abe614dd2aa542a47ee6ffd1b4846f8c489c7cf4727515c107b694c` (`docs/provenance/xlmr_tv_v1_en_01_retrospective_attestation.md` §1); on 2026-11-26 all five model files were re-hashed and matched §1. `backend/__init__.py` and root-level Python files stay outside the pin (accepted limitation). Implemented in `scripts/preregistered_route.py` with synthetic tests; committed in `f74cfab92e1e1afac31460ed1f53ba2372ac431c`. This changes pinned code, so it needs P13 owner review before P5 |

## Addendum 2026-11-26: P13 owner review

Owner review statement of 2026-11-26, recorded on that date in the owner's words. It adds to the earlier addenda and
does not reword them. An AI coding assistant recorded it from the owner's instruction. It is not a signature.

> "I have reviewed the technical findings for commits `4a22958`, `0ebe987`, `049cf7d`, `d7781ce` and `f74cfab`,
> together with documentation commit `3fd1d48`.
>
> I find the implementation consistent with the recorded design decisions and found no confirmed correctness defects
> in the reviewed changes.
>
> I retain the existing P5 pin scope, including the exclusion of `backend/__init__.py` and root-level Python files. I
> acknowledge that later committed changes to unpinned files can pass the B2 ancestry check.
>
> I accept the documented check-then-load race for this version.
>
> I acknowledge that the test evidence is synthetic and that builder verification's real-Git behavior rests on the
> previous Step 5a run.
>
> This review does not authorize P5, training, or any push."

This record does not address whether implementing consumed-registry builder decisions 4–7 and 6a–6c was authorised;
that question stays open.

**Correction (2026-11-26).** That question is now answered: the owner confirmed that the earlier implementation
authorization covered builder decisions 4–7 and 6a–6c. See "Owner decision (2026-11-26): retrospective implementation
authorization" in `docs/decisions/consumed_registry.md`. It authorizes no new work.

## Addendum 2026-11-26: accepted check-then-load race

Accepted limitation (2026-11-26, owner). Check-then-load race: the route and model wrapper hash the model files before
loading them, and step 10 re-checks afterwards. Files could be swapped between integrity checking and loading, then
restored before the later recheck; this would not be detected. The race is accepted for this version, not eliminated.
M1 does not remove it.
