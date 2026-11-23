# Record: evaluation-run companion written for XLM-R `xlmr_tv_v1_en_01`

**Date:** 2026-11-23. This record was written on that date. It does not backdate any approval or other record.
**Authority:** the project owner's Phase 2 instruction of 2026-11-23 to write the companion approved in
[addendum 4a](v1_en_p12_scoring_route_decisions.md) next to the original run record, without pinning it in P5. An AI
coding assistant wrote the companion and this record from that instruction. It is not a signature.
**Scope:** candidate `xlmr_tv_v1_en_01` only.
**Status:** factual record. It changes no decision, does not reword addendum 4a, and creates, approves or dates no
P5. It authorises no evaluation run, dataset freeze, model selection or production use.

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

## 1. Files

| File | SHA-256 | State |
|---|---|---|
| Original: `artifacts/evaluations/xlmr_tv_v1_en_01/run_record.json` | `6672dcec9f280a3a2b1654eff1cbaa7d9d905818972fa21dd552b38930a32a7b` | Unchanged byte-for-byte. Matches the [retrospective attestation](../provenance/xlmr_tv_v1_en_01_retrospective_attestation.md). Last written 2026-11-22 |
| Companion: `artifacts/evaluations/xlmr_tv_v1_en_01/run_record_companion.json` | `b2998476a8be8e79f63ea5b24d31d102a6bc5a33cc56b590cedf691d2edd465d` | New, 300 bytes, written 2026-11-23 |

Both files are Git-ignored (`artifacts/`). Only local copies exist; there is no Git history for either.

## 2. Companion content

Exactly the four approved fields, in this order (UTF-8, two-space indent, LF, final newline; written so it could not
overwrite an existing file):

| Field | Value |
|---|---|
| `format` | `centi-run-record-companion/1` |
| `created` | `2026-11-23` |
| `run_record` | `path` of the original above and its `sha256` `6672dcec…2a7b` |
| `leakage_normaliser` | `normalise_for_duplicates` |

## 3. Verification (2026-11-23)

- The field order equals `COMPANION_FIELDS` in `scripts/preregistered_route.py`.
- `preregistered_route._companion` accepted it: exact fields, valid date, approved normaliser, and the original's
  hash matches. The original is not itself a companion, so the chain has one link.
- After writing, the original's hash and last-write time were unchanged, and `git status` was unchanged.
- No real data, labels or review text were read; the check reads the original only to hash it.

## 4. Current status

- **Not pinned in P5.** No P5 exists. When the owner drafts P5 (readiness decisions §5 step 5), its `run_record`
  can be: `path` `artifacts/evaluations/xlmr_tv_v1_en_01/run_record_companion.json`, `sha256`
  `b2998476a8be8e79f63ea5b24d31d102a6bc5a33cc56b590cedf691d2edd465d`, `normaliser` `normalise_for_duplicates`.
- Addendum 4a's sentence "No companion has been written for any real run record" was true when written and is
  superseded in fact by this record; the addendum itself is not edited.
- Editing the companion changes its hash and breaks that P5 pin. Losing the local file has the same effect.
