# Decision: attested code versions accepted as unrecoverable for XLM-R epoch 8

**Date:** 2026-11-23. This record was written on that date. It does not backdate any approval or other record.
**Authority:** the project owner's approval of 2026-11-23 of Option B: accept the missing historical versions of
`loader.py` and `xlm_roberta.py` as an unrecoverable limitation. An AI coding assistant wrote this record from that
instruction. It is not a signature.
**Scope:** candidate `xlmr_tv_v1_en_01`, epoch 8, weights SHA-256
`88c61b5e9e5c2d6bf0313f2da521a19411213f1e0051f200242b52ed5ac6a990`, only.
**Status:** **APPROVED** owner decision (2026-11-23). It runs no check and authorises no evaluation run,
pre-registration, engineering step, model selection or production use.

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

## 1. The discrepancy

The [retrospective attestation](../provenance/xlmr_tv_v1_en_01_retrospective_attestation.md) (last written 2026-11-22
14:06 UTC) records two code hashes that do not match the current files:

| File | Attested SHA-256 | Current SHA-256 (as run in O4(a)) |
|---|---|---|
| `backend/app/models/loader.py` | `aa804c7692166714cbeccc981fd696f874d3a94219be8ec891e634b8d7d761d5` (§9) | `80da4b5df2fe32efe9742b9a4c3800807faffe2c5ac9a95852b568b900422731` |
| `backend/app/models/xlm_roberta.py` | `6bfec98825e6f155d4d54ba6f3fe9c3a15847be9efbbbf3e37c1100d3832a487` (§7) | `540a48655b479ab0528d40f1f0adf469444cc8017504e63fc74bd58ad49ce2a8` |

Both current files were last written on 2026-11-22, after the attestation. Line-ending conversion does not explain
the difference.

## 2. The decision

1. **The attested source versions cannot be recovered from the project.** A read-only search on 2026-11-23 found
   neither version in Git history (`loader.py` was never committed; the only commit of `xlm_roberta.py`, `76eb00a`,
   matches neither hash), in any project backup, or in any other copy inside the project folder. The `__pycache__` files
   are timestamp-based and from 2026-11-20, so they cannot reproduce either source. Locations outside the project were
   not searched, and the owner chose not to search them.
2. **The exact training-time code remains unverified.** The attested hashes were snapshots taken when the attestation
   was prepared, not records of the code that trained the model (the attestation itself marks `xlm_roberta.py`
   "Unknown: not recorded by this run"). Whether loading, preprocessing, tokenisation, label mapping or inference
   logic differs between training time, the attestation and today is unknown and is accepted as unknown.
3. **O4(a) remains passed and valid** for the current code and the pinned model artifacts, as recorded in the O4(a)
   readiness record (`artifacts/evaluations/xlmr_tv_v1_en_01/o4a_readiness_20261123/05_record.md`, local and
   Git-ignored; SHA-256 in that folder's `manifest.sha256.txt`). The model-identity check used file hashes computed
   independently of the loader, and the readiness check pins the code it ran:
   - `scripts/classify_csv.py`: `a9f92aea7c82a535a9a1ffb05b5d76981f551e74ad4280e1cb912d8a318db8c2`
   - `backend/app/models/loader.py`: `80da4b5df2fe32efe9742b9a4c3800807faffe2c5ac9a95852b568b900422731`
   - `backend/app/models/xlm_roberta.py`: `540a48655b479ab0528d40f1f0adf469444cc8017504e63fc74bd58ad49ce2a8`
4. **Future P5 registration must pin exact code versions.** The pre-registration file must record the SHA-256 of every
   file used for scoring, preprocessing, tokenisation and metric calculation, including the loader and model wrapper,
   as they will be run. Any change to a pinned file after the pre-registration is dated needs a recorded owner
   decision before the evaluation runs.
5. **The limitation must be disclosed in every future evaluation report** for this candidate, in substance: "The code
   that trained this model is not verified. The code versions hashed in the retrospective attestation could not be
   recovered; evaluation used the code versions pinned in the pre-registration."

## 3. What this decision does not do

- start, create, approve or replace the pre-registration file (P5), or satisfy checklist item 13;
- authorise any code change, tool change, scoring route, evaluation, prediction or retraining;
- authorise any search outside the project folder;
- change the attestation, the evidence-basis decision, the O4 split decision, the O4(a) evidence folder or any other
  historical record; they stay as written on their dates;
- meet O4(b), select the model, approve it for production, or grant permission, a licence or a redistribution right;
- apply to any other checkpoint, epoch, retrained model or calibrator.

## 4. Addendum, 2026-11-24: line-ending normalization (historical clarification)

**Date:** 2026-11-24. Added on that date. Sections 1 to 3 above are unchanged and keep their 2026-11-23 meaning.
**Authority:** the project owner's approval of 2026-11-24 to record this clarification. An AI coding assistant wrote
it from that instruction. It is not a signature. It changes no decision in this record.

On 2026-11-24 the working copies of tracked Python files were converted from CRLF to LF line endings, and
`.gitattributes` (`*.py text eol=lf`) was committed in `b32eaf2`. The committed Python source did not change: every
file's Git blob is the same before and after, and its on-disk bytes now equal that blob exactly. Only the SHA-256 of
the on-disk bytes changed, because the earlier hashes were taken over CRLF bytes.

| File | Git blob (commit `83715a8`) | SHA-256 before, CRLF on disk | SHA-256 after, LF on disk |
|---|---|---|---|
| `backend/app/models/xlm_roberta.py` | unchanged | `540a48655b479ab0528d40f1f0adf469444cc8017504e63fc74bd58ad49ce2a8` | `d9f91d42da277b904cce2124ddd560b9a3663d002b3e153530a411e05a4147ba` |
| `scripts/classify_csv.py` | unchanged | `06df0bfd60dc0daa80d0ecd88da8eaa14cd02f45cf099646cac14466d39775b0` | `781b90a6554ce854e56827beda6af7dd6c5de7e65a5a979d879c0c098f343692` |

- The `xlm_roberta.py` hash `540a4865…` in sections 1 and 2.3 is the CRLF form of the same committed source.
- The `classify_csv.py` hash `a9f92aea…` in section 2.3 is not affected by this normalization. It was already superseded
  by the O4(a) rerun of 2026-11-24 (owner decision B4), which pinned `06df0bfd…`, the CRLF form shown above.
- `backend/app/models/loader.py` was already LF on disk; its hash `80da4b5d…` is unchanged.
- The Git-ignored O4(a) readiness records are left as written. Their hashes were correct for the bytes on disk when
  they were taken.
