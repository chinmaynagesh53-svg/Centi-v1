# Record: O4(a) research-readiness check of `xlmr_tv_v1_en_01`, epoch 8, at commit `e08e914` (2026-11-27)

**Date:** 2026-11-27. This record was written on that date. It does not backdate any approval or other record. The
check ran 2026-11-26 19:15:38–19:16:24 UTC, which is 2026-11-27 00:45:38–00:46:24 +0530.
**Authority:** the project owner authorized the check on 2026-11-26 and authorized this record on 2026-11-27. Both
were given in the Claude Code session. An AI coding assistant ran the check and wrote this record. It is not a
signature.
**Decision:** [O4 split](xlmr_tv_v1_en_01_o4_split.md) §2. Precedent: owner decision B4 of 2026-11-24 says O4(a) is
rerun when code that the check runs changes.
**Scope:** the O4(a) evaluation-identity and research-readiness check for candidate `xlmr_tv_v1_en_01` only.
**Status:** factual evidence record. It does **not** create, approve, date or authorize P5, and it is not the P5
pre-registration file. It changes no decision, threshold or method, and it authorizes no evaluation, model selection or
production use.

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

## 1. Why it was rerun

The previous O4(a) run, on 2026-11-24, recorded in the Git-ignored
`artifacts/evaluations/xlmr_tv_v1_en_01/o4a_readiness_20261124/05_record.md`, ran
`backend/app/models/xlm_roberta.py` at `540a4865…ce2a8`. Commit `1176f1f` (P13) then changed that file by adding
`truncates()`, so it is now `13f96eb4…056a`. `loader.py` is unchanged. `classify_csv.py` has the same content, now
stored with LF line endings (see §3). This run checks O4(a) against the code at `e08e914`, which is the code P5 is
intended to pin.

## 2. Result

| Item | Result |
|---|---|
| **O4(a) research-readiness check** | **PASS**: the model identity and research-readiness checks both pass (rows below) |
| Identity: SHA-256 of the 5 model files against the [attestation](../provenance/xlmr_tv_v1_en_01_retrospective_attestation.md) §1, before and after the run | **PASS**: 5 of 5 match both times |
| Research readiness: loader check with `--research` | **PASS**: exit 0 and `status: research_only` |
| Loader status `research_only` | The files, hashes, labels and library versions pass the loader's checks. The model may load **for research only**. This is not the `ready` state. |
| Reason `provenance_missing` | There is no `training_provenance.json`. This is expected under the O4 split, which does not require one for O4(a). Nothing was created. |
| Production approval | **FALSE**: `production: false`. The candidate is **RESEARCH-ONLY — NOT APPROVED FOR PRODUCTION**. |
| **O4(b)** (production provenance and readiness) | **NOT MET**, and not affected by this record |

No prediction, scoring, evaluation, benchmark, test or training was run.

## 3. Code and repository state

| Item | Value |
|---|---|
| Branch | `main` |
| HEAD | `e08e914f067cae8b6f3b75ead44ef4ab1a508d6f`, checked before and after the run |

| File as run | SHA-256 | Compared with the 2026-11-24 run |
|---|---|---|
| `scripts/classify_csv.py` | `781b90a6554ce854e56827beda6af7dd6c5de7e65a5a979d879c0c098f343692` | Same content. The 2026-11-24 hash `06df0bfd…75b0` was of the CRLF form of the file. |
| `backend/app/models/loader.py` | `80da4b5df2fe32efe9742b9a4c3800807faffe2c5ac9a95852b568b900422731` | Unchanged |
| `backend/app/models/xlm_roberta.py` | `13f96eb4cbe794a51ef402aaf2fe0d607407abb00ef61080bdfb3660929b056a` | Changed in `1176f1f`, which adds `truncates()` |

The difference between these files and the attestation's code hashes remains covered by the
[code-version limitation decision](xlmr_tv_v1_en_01_code_version_limitation.md). This record does not change that
decision.

## 4. Model files (SHA-256, `artifacts/evaluations/xlmr_tv_v1_en_01/model/`)

| File | SHA-256 | Before | After |
|---|---|---|---|
| `model.safetensors` | `88c61b5e9e5c2d6bf0313f2da521a19411213f1e0051f200242b52ed5ac6a990` | match | match |
| `config.json` | `6f6e704ca0ba6ff1b64c3c6ab846c19f45b30ca9b6f2d5ec4550f1092bfa110e` | match | match |
| `tokenizer.json` | `b7c3dd928f1e48cb67c2af5f9f7754e20704ed2ea20e7cb0b30ada3a4140532b` | match | match |
| `tokenizer_config.json` | `8e6ea43163ad400a2d33690361b109b21887323ca1f15d03b04fccc524bcadef` | match | match |
| `metadata.json` | `8f8ac8cf7abe614dd2aa542a47ee6ffd1b4846f8c489c7cf4727515c107b694c` | match | match |

"Match" means the hash equals the hash recorded in attestation §1. The folder held no other files.

## 5. Command and environment

The check ran once:

```
.venv/Scripts/python.exe -B scripts/classify_csv.py --check-model --model-type xlmr --model-dir artifacts/evaluations/xlmr_tv_v1_en_01/model --research
```

- **Start:** 2026-11-26T19:15:38Z. **End:** 2026-11-26T19:16:24Z, about 46 seconds. **Exit code:** 0.
- **Environment:**
  - `PYTHONDONTWRITEBYTECODE=1`, `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` and `HF_HUB_DISABLE_TELEMETRY=1`;
  - `HF_HOME=D:\Centi-v1\.cache\huggingface` and `TORCH_HOME=D:\Centi-v1\.cache\torch`;
  - `TMP` and `TEMP` pointed to the session scratchpad, which is outside the project directory.

## 6. Output

- **Log line:**
  `{"event": "model_loaded", "model_type": "xlmr", "production": false, "provenance_sha256": null, "weights_sha256": "88c61b5e…a990"}`
- **JSON status:** `status: research_only`, `reason: provenance_missing`, `production: false`.
- **Model identity reported:**

| Field | Value |
|---|---|
| Weights SHA-256 | `88c61b5e9e5c2d6bf0313f2da521a19411213f1e0051f200242b52ed5ac6a990` |
| Metadata SHA-256 | `8f8ac8cf7abe614dd2aa542a47ee6ffd1b4846f8c489c7cf4727515c107b694c` |
| Training rows | 764 |
| Base model | `FacebookAI/xlm-roberta-base` at revision `e73636d4f797dec63c3081bb6ed5c7b0bb3f2089` |
| `max_length` | 128 |
| PyTorch | `2.15.0+cpu` |
| Transformers | `5.23.0` |
| `provenance` | null |
| Research note | "NOT a production model; results are for research only." |

These identity fields match the two earlier O4(a) runs, on 2026-11-23 and 2026-11-24.

## 7. Integrity before and after

- Branch and HEAD were the same before and after the run.
- The SHA-256 fingerprint of the working-tree status was the same before and after (`e5b32d71…1840`). Git status
  showed the same 11 entries, and nothing was staged.
- The 5 model-file hashes (§4) and the 3 code hashes (§3) were the same before and after.

## 8. Limitations (differences from the 2026-11-24 run)

- **No evidence folder.** No before-and-after snapshots, stdout or stderr files, or manifest were archived. This run was
  done under a no-file-creation constraint. The evidence above was captured in the Claude Code session and is not
  archived in the repository.
- **No network monitoring.** Network activity was not monitored. Offline operation rests on the environment settings
  in §5 only.
- **No location sweep.** Watched locations such as `.cache\` and `__pycache__` were not snapshotted, and there was no
  project-wide sweep of modification times. The unchanged Git status covers tracked files and the listed untracked
  entries only. Files under Git-ignored paths were not checked, apart from the model files in §4.
- **Temporary folder.** `TMP` and `TEMP` pointed to the session scratchpad rather than an isolated folder inside the
  evidence folder. PyTorch left an empty `torchinductor_Admin` directory there, outside the project. The 2026-11-24
  run left the same kind of directory.

## 9. Relationship to earlier O4(a) records

This record supersedes the earlier O4(a) evidence **only** as confirmation of research readiness against the updated
code at `e08e914`. The earlier records stay valid historical evidence for the code they ran, and they are not rewritten
or invalidated:

- `artifacts/evaluations/xlmr_tv_v1_en_01/o4a_readiness_20261123/`
- `artifacts/evaluations/xlmr_tv_v1_en_01/o4a_readiness_20261124/`

Under O4 split §2, P5 must cite the O4(a) result and must be dated after it. This record is offered as that citation.
Whether P5 cites it, and P5 itself, remain owner decisions.
