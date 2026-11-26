# Decision: owner-accepted risk as a permission basis (`owner_accepted_risk`)

**Status:** approved by the project owner, 2026-11-19.
**Applies to:** Centi V1, a non-commercial educational school project.

## What was decided

Records may be used for annotation approval, training and protected evaluation without `granted` or `licensed` permission. This is allowed only when the project owner has explicitly accepted the risk for each record, and the record is labelled `permission_status = owner_accepted_risk`.

This value is **not** a claim that permission exists. It means: *nobody has granted or licensed this use; the project owner knows that and accepts the risk.* It must never be written as `granted` or `licensed`, and those two values keep their meaning of real, evidence-backed permission.

## Why

Development and model experimentation cannot proceed while every record is blocked on permission evidence that is not available. The owner accepts that risk so the work can continue, and the project records that honestly instead of inventing permission.

## Conditions (all required)

1. **Explicit, per record.** A record counts only when:
   - its `permission_status` is `owner_accepted_risk` (set by hand, in a new numbered working copy, never in a frozen file);
   - it has a row in the permission register `data/permissions/permission_verifications.csv` with:
     - `permission = owner_accepted_risk`;
     - `evidence` = a reference to this decision (`docs/decisions/permission_owner_accepted_risk.md`);
     - `verified_by` = the project owner;
     - `verified_on` = the date of acceptance.

   No tool sets either automatically.
2. **Non-commercial, educational use only.** The data, and models trained on it, are not sold, published or redistributed.
3. **Disclosed everywhere.** Every output that uses such records says so: exports, the readiness audit, dataset manifests, frozen evaluation sets, training provenance and evaluation reports. Any report, presentation or model description based on them must state: *"permission not obtained; used under the project owner's accepted risk for non-commercial education."*
4. **Nothing else changes.** All of these apply exactly as before:
   - privacy review and anonymisation;
   - provenance;
   - duplicate checks;
   - the two-independent-annotator rule for `approved`;
   - adjudication explanations;
   - the protected-evaluation and leakage checks.

   Real data is still never sent to external services.
5. **Revocable.** The owner can withdraw the acceptance for any record at any time:
   - set its `permission_status` back to `pending` in a new numbered copy;
   - remove its register row.

   Any frozen evaluation set containing it then fails `verify`, and a new set must be frozen. Results from the old set are no longer comparable.

## What this does not do

- It does not grant any right under a platform's terms, copyright or privacy law. It records the owner's risk decision only.
- It does not change the records already in the working files. Their `permission_status` is set by hand later, record by record.
- It does not turn the importer's unverified `granted` (written on every Twitter/X row by `import_twitter_batch.py`) into permission. Under this policy those records should be changed to `owner_accepted_risk` by hand, not registered as `granted`.

## How the tools treat it

| Place | Behaviour |
|---|---|
| `assess()` (approval) | `owner_accepted_risk` is accepted like `granted`/`licensed`; `pending`, `unknown`, `denied` and blank still block approval |
| `permission_verified()` (register) | Accepts a register row with `permission = owner_accepted_risk` only if it matches the record's `permission_status` and has evidence, `verified_by` and a valid past date. It cannot upgrade a record to `granted`, and a `granted` record cannot use an owner-risk row |
| `pipeline_counts()` | `permission_verified` counts granted/licensed only. Owner risk is counted separately in `permission_owner_accepted_risk` and `eligible_under_owner_accepted_risk` |
| `export_annotations.py` | Prints the permission basis and a warning; the CSV columns stay fixed |
| `annotation_readiness.py`, `dataset_manifest.py` | Report the owner-risk share separately. Manifests record each record's `permission_status` and list `permission_changed` between versions |
| `eval_set.py freeze` | Manifest records `permission_basis` and `permission_warning`. `canonical` still means two independent annotators |
| `eval_pipeline.py` | Training provenance and every evaluation run record the permission basis and carry the warning. Metric reliability is unaffected |

Implementation: `OWNER_RISK`, `ACCEPTED_PERMISSIONS`, `permission_basis()` and `owner_risk_warning()` in `backend/app/services/annotation.py`.
