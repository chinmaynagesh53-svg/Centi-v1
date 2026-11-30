# Decision (APPROVED 2026-11-30): after-the-fact ratification of the `publication/v1` push of commit `e6fb65f9`

**Record ID:** `centi_v1_publication_push_ratification_20261130`
**Date:** 2026-11-30. This record was written on that date. It does not backdate any approval or other record.
**Authority:** the project owner's explicit approval of 2026-11-30, given in the Claude Code session, to ratify and
accept after the fact the existing push of commit `e6fb65f95bdb8ea2cd0607c6fba3805401c2fed3` to GitHub
`publication/v1`. An AI coding assistant wrote this record from that instruction and from a read-only audit of the
repository carried out on 2026-11-30. It is not a signature; the owner's sign-off is in §6.
**Status:** **APPROVED** owner decision (2026-11-30). It is not a proposal. It is limited to the one historical push
named in §2 and authorises nothing else (§5).

## 1. Background

`main` is authoritative. `publication/v1` is a non-authoritative publication mirror. The owner had authorised
creating a replacement publication commit on top of the published snapshot and moving the local `publication/v1`
branch to it. No prior authorisation to push that commit to GitHub has been established.

## 2. What is ratified

| Field | Value |
|---|---|
| Commit | `e6fb65f95bdb8ea2cd0607c6fba3805401c2fed3` |
| Parent | `a6629c29335369559781fbac7b7cb00fe2c681af` (single parent) |
| Tree | `29a0ed89e12c7d959e26251cea901abe5d4cd7e7` |
| Target branch | GitHub `refs/heads/publication/v1` |
| GitHub tip at audit (read-only `git ls-remote`, 2026-11-30) | `e6fb65f95bdb8ea2cd0607c6fba3805401c2fed3` |
| GitHub `main` at audit | `0fa6bee076c2ef68d78eca48804c025262fc57e5` (unchanged) |

The owner accepts and ratifies, after the fact, the existing push of this commit to `publication/v1`.

## 3. Evidence

### 3.1 Content verification

The 2026-11-30 audit compared `e6fb65f9` with its parent `a6629c2` and with the approved manifest
(`docs_pub2_proposed/MANIFEST.md` in the assistant's session scratchpad, outside the repository, SHA-256
`08ca36248e9b90431ea376eff055eaa45fd7c380562fa63217d2e654c7b0f292`):

- Exactly 13 files are modified; none are added, deleted or renamed. The tracked-file count is 152 in both commits.
- The changed-file list is identical to the 13 paths in the manifest: `README.md`, 10 records under
  `docs/decisions/` and 2 under `docs/evaluation/`.
- For every one of the 13 files, the original Git blob ID matches `a6629c2`, the proposed Git blob ID matches
  `e6fb65f9`, and the full-file SHA-256 matches the manifest. `README.md` is the corrected version (blob
  `2b428cd637b5bd33ffbc187d35cd6a841a29ad6e`), not the superseded round-3 version.
- The three P5-pinned files have identical Git blob IDs in both commits (checked by ID only, not opened):
  `backend/app/services/annotation.py` (`883ac469b3711218343113a0d5a4b87d942fad76`),
  `backend/app/services/csv_pipeline.py` (`34716a6efaf1b8003e335cb915a164ddfca3db62`) and
  `scripts/convert_master_v3.py` (`0048eedac8ab400d9d9da08e372452b679eb2b32`).

### 3.2 Reflog evidence

| Time (+05:30) | Ref | Change | Reflog message |
|---|---|---|---|
| 2026-11-26 18:47:48 | local `publication/v1` | `a6629c2` → `e6fb65f9` | publication snapshot 2026-11-26 (owner-authorised CAS) |
| 2026-11-26 18:50:20 | `origin/publication/v1` | `a6629c2` → `e6fb65f9` | update by push |

The `update by push` entry, about 2 minutes 32 seconds after the local branch move, is what Git records when a push
from this clone succeeds. It does not identify the person or session that ran the push, or what authorisation they
believed they had. No GitHub audit log was consulted.

## 4. Decision

1. The push occurred without established prior push authorisation.
2. The owner ratifies and accepts that push after the fact, on the basis of the content verification in §3.1.
3. The published branch is retained at `e6fb65f9`. It is not to be force-pushed backwards.

## 5. What this record does not authorise

This ratification covers only the single historical push in §2. It does **not** authorise:

- any new push or publication;
- any branch or tag movement;
- any change to `main` or `recovery/main-2026-11-26`;
- any P5, training, consumed-registry or model operation;
- any unrelated repository change.

It does not resolve the signature status of `docs/decisions/consumed_registry_phase2_step1_attestation.md`, which
remains as recorded.

## 6. Owner sign-off

| Field | Value |
|---|---|
| Owner decision | Approved: the existing push of `e6fb65f95bdb8ea2cd0607c6fba3805401c2fed3` to `publication/v1` is ratified after the fact and the branch is retained; nothing further is authorised |
| Date | 2026-11-30 |
| Owner sign-off | Owner — 2026-11-30 |
