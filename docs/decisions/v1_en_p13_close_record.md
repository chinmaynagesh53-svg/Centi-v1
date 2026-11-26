# Record: P13 close for the Centi V1 research web application

**Date:** 2026-11-26. This record was written on that date. It does not backdate any approval or other record.
**Authority:** the project owner's explicit authorization of 2026-11-26, given in the Claude Code session, to create
this P13 close record only. An AI coding assistant wrote this record from that authorization and from the evidence
listed below. It is not a signature.
**Scope:** the P13 review and commit of the research web application changes in commit
`1176f1f077b18de279d4d8ec0dbf4357d7b68743` only.
**Status:** P13 is **implementation-complete**. This record changes no decision, threshold or method. It does **not**
create, approve or date P5, and it authorises no push, P5, registry operation, training, inference, evaluation,
benchmark, model selection or production use.
**References:** [v1_en_p12_scoring_route_decisions.md](v1_en_p12_scoring_route_decisions.md) ("Addendum 2026-11-26:
P13 owner review", which covers the earlier scoring-route commits and is not changed by this record).

## 1. Commit

| Item | Value |
|---|---|
| Commit | `1176f1f077b18de279d4d8ec0dbf4357d7b68743` on `main` |
| Parent | `18c99645607a48901c371df145bbdc07e21b89ab` |
| Subject | "Complete Centi V1 P13 research app review" |
| Committed | 2026-11-26T23:15:28+05:30 |
| Size | 13 files changed, 477 insertions, 53 deletions |
| Pushed | No. `main` is 37 commits ahead of the last-fetched `origin/main` (checked without a fetch). |

The commit contains exactly these 13 files, all modified (none added, deleted or renamed). The owner authorized
exactly this list. `git show --stat 1176f1f` reproduces it.

| Group | Files |
|---|---|
| Python, P5-pinned (3) | `backend/app/api/app.py`, `backend/app/models/xlm_roberta.py`, `backend/app/services/ingestion.py` |
| Frontend (3) | `backend/app/static/app.js`, `backend/app/static/index.html`, `backend/app/static/styles.css` |
| Tests (4) | `backend/tests/test_api.py`, `backend/tests/test_frontend.py`, `backend/tests/test_ingestion.py`, `backend/tests/test_model_loader.py` |
| Documentation (3) | `README.md`, `docs/app_user_guide.md`, `docs/backend.md` |

## 2. Verified and tested evidence

1. **Python review.** The three Python files were reviewed read-only against the recorded decisions and safeguards.
   The review found no confirmed correctness defects. Loopback-only binding (`scripts/serve_app.py`) and ContextVar
   propagation (`backend/app/services/csv_pipeline.py`) were confirmed by reading the code; ContextVar propagation was
   also confirmed by a test.
2. **Python integrity check.** The combined diff of the three Python files hashed (SHA-256) to
   `65ce6a3b49603de6f6c74488f86a0d13f0238c4ae0c3ba12ba0c88ff5699d84d` at the review checkpoint. It produced the same
   hash at the pre-commit consolidation, against parent `18c9964`. After the commit, the changes to the three Python
   files from `18c9964` to `1176f1f` were hashed again and matched this fingerprint, so the committed Python changes
   are the reviewed ones.
3. **Tests.** The four agreed modules (`test_api`, `test_frontend`, `test_ingestion`, `test_model_loader`) were run
   together, in one execution in the existing environment: `Ran 99 tests in 88.665s`, 99 passed, with no failures,
   errors or skips and no reported warnings. The modules were named directly with `PYTHONPATH=backend/tests`. The
   documented `unittest discover -p <pattern>` form cannot select exactly these four modules. File modification
   times show the test and static files were not changed after the run; no pre-run hashes were recorded.
4. **Frontend and test review.** The modified frontend and test files were reviewed read-only. The review is complete.
5. **Documentation review.** `README.md`, `docs/app_user_guide.md` and `docs/backend.md` were reviewed. The owner
   approved the corrections, which were applied and then verified line by line. Two `docs/backend.md` wordings were
   refined at the owner's request. The review is complete.
6. **Closure check.** A read-only check after the commit confirmed:
   - HEAD is `1176f1f` on `main`;
   - the commit holds exactly the 13 files listed above;
   - no `.py` file under `backend/app/` or `scripts/` has uncommitted changes;
   - nothing is staged.

   The 10 remaining status entries are unrelated to P13: three modified evaluation documents, one untracked evaluation
   sidecar CSV, and six protected untracked guides. None was changed or committed as part of P13; the protected guides
   were not opened.

**Evidence source.** The 99-test output (item 3) and the Python checkpoint fingerprint (item 2) were captured in the
Claude Code session on 2026-11-26. They are not archived in the repository.

## 3. Accepted limitations (not tested, not resolved)

The owner explicitly accepted the following gaps as documented limitations, without requiring further tests, in the
Claude Code session on 2026-11-26. They are **accepted, not verified**. Nothing in section 2 tests or resolves them.

- No `truncates()` check with the real model or tokenizer, so the 128-token figure is unverified.
- Research-only enforcement in `test_api` is simulated by a fake `load_model`, not exercised with the real loader.
- Frontend behaviour is checked mostly by source-string tests, not in a browser.
- Not tested:
  - the request body-size cap and chunked requests;
  - the missing security headers: code inspection confirms that early 403 and 413 responses lack the CSP and
    `X-Content-Type-Options: nosniff` headers; their absence from generic 500 responses is inferred from how the
    framework builds them and has not been checked at runtime;
  - the duration of a real 5,000-row file (the 18-minute figure is an estimate);
  - browser timeout;
  - loopback binding at runtime;
  - astral (non-BMP) characters at the length limit.
- Language policy Option 2: the declared language is trusted and there is no language detection. This is a design
  decision, not a tested property.

## 4. What this record does not do

- **P5 stays separate and is not authorized by this record.** P5 needs its own owner authorization. A P5 drafted later
  would pin the `.py` files as they are at the HEAD it names.
- It does not push `1176f1f`.
- It does not change the earlier P13 owner-review addendum in `v1_en_p12_scoring_route_decisions.md`, or any other
  decision record.
- It makes no decision about the three modified evaluation documents or the untracked sidecar CSV.
