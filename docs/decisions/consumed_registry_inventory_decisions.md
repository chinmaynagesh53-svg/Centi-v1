# Consumed-registry inventory decisions

**Status: owner decisions approved on 2026-11-24, including explicit acceptance of ID2's permanent-exclusion consequence.**
- This record sets registry inventory policy only.
- It does not build, pin or activate the registry.
- It does not authorise Phase 2, file-level verification, record-level verification or P5.
- Whether a registry file has been built (populated) is unverified, as stated in [consumed_registry.md](consumed_registry.md).
- `PINS` is empty, so every guarded operation still refuses.

**Naming:** the inventory decisions below are labelled **ID1–ID5**. The quota-selection safeguards in [v1_en_p5_readiness_decisions.md](v1_en_p5_readiness_decisions.md) include D1–D4, and this avoids confusing the two.

## 1. Relationship to the registry record

This record applies [consumed_registry.md](consumed_registry.md). It does not amend it.

- **The definition of "consumed" is unchanged.** A record is consumed if its dataset was used in training, validation, evaluation or a scored experiment. The rule applies to every record of that dataset, whatever part, language, label or review status it had (consumed_registry.md, "What consumed means").
- **The Scope list is unchanged.** Registry decision 2 binds the registry to the datasets under "Scope", including "every other dataset used in a previously scored experiment". ID1–ID4 set how the owner decides which files belong in that list. ID2 conservatively extends **registration** to files that cannot be ruled out. It does not redefine "consumed".
- **Registry decisions 1–9 apply unchanged** to everything registered under this record.

## 2. Scope

The registry is **project-wide**. It is not limited to the English V1 evaluation, any one language or any one model. This follows from the existing definition, which already ignores language and the reason a dataset was used.

## 3. Decisions

| ID | Decision | Rationale |
|---|---|---|
| ID1 | The inventory is the **union** of every consumed candidate source found in any project record. | Omitting a consumed file is the failure that matters. A union cannot drop a source because another list missed it. |
| ID2 | When the historical inputs to a training, validation, evaluation or scored-experiment run are unknown, **every plausible candidate file is registered** as if consumed. | The code cannot discover consumed sources. Unknown inputs are resolved towards exclusion. |
| ID3 | A source with an unresolved record-level question is **registered wholly**. R6 and R10 are accepted, unresolved risks (section 7). | Registering a whole source never relies on unverified record-level membership. |
| ID4 | Historically consumed **pilot and non-English sources are registered**. Evaluation eligibility is a separate question (section 4). | The existing definition covers every language and every part of a consumed dataset. |
| ID5 | **No record-level verification procedure** is adopted. | Such a procedure would expose protected record contents. Any later record-level procedure needs a new owner decision (section 6). |

### Consequence of ID2: permanent exclusion

Every record in a file registered under ID2 inherits **registry decision 1**: it is permanently excluded from future training, validation and evaluation. This holds even if the file was never actually used. Under registry decision 5, version 1 of the registry has no override.

The owner explicitly accepted this consequence on 2026-11-24, including its cost in data for every plausible file that is registered.

## 4. Registration, eligibility and permission

- **Registration means exclusion.** A registered record is permanently excluded from future training, validation and evaluation (registry decision 1). It can never be evaluation-eligible.
- **Not being registered does not establish eligibility.** An unregistered record is not thereby fresh, independent or eligible for evaluation. Eligibility of an independent evaluation source is decided separately: its usage terms and the owner's written assessment must be recorded in a source decision record ([v1_en_evaluation_sources_revision.md](v1_en_evaluation_sources_revision.md)). It must also pass every other safeguard in the evaluation protocol.
- **Recording source terms is never a claim of permission.** Neither registration nor eligibility is a permission state, permission field or substitute for one.
- **Whole-source refusal.** A match against the registry refuses the whole input, and matching rows are never silently removed. This is set by registry decision 4 and applied to P5 by Q5 of [v1_en_p5_readiness_decisions.md](v1_en_p5_readiness_decisions.md).

## 5. Candidate-file inventory requirements

At **Phase 2 step 1**, before any build, the owner records the following for each candidate file:

1. the file's name and location as recorded in project documentation;
2. which ID1–ID4 basis applies;
3. its **expected record count**, taken from existing project documentation where one is recorded. Where no count is recorded, it is entered as **unknown**.
   - Expected counts are owner-recorded expectations. They are not verified.
   - This record does not authorise reading a protected file to produce a missing count.
4. the earlier recorded hash, where one exists, for the check at Phase 2 step 2;
5. whether a redaction log or pre-redaction hashes exist for it.
   - Known gaps: there is no confirmed redaction log for the pilot. Manifests list redaction logs for twx384_08 (`twx384_02_privacy_log.csv` and `twx384_07_privacy_followup_log.csv`, labelled "evidence" in the review_23 manifest) and for TWX627 (`twx627_01_privacy_applied_log.csv`).
   - Without pre-redaction text or hashes, a re-import of original text can escape a match on the redacted text (consumed_registry.md, "Scope").

## 6. Phase 2 sequence and the limits of ID5

This record authorises no step below. Phase 2 still needs separate authorisation (consumed_registry.md, "Phase 2").

- **Step 1: owner attestation.** The owner records the sources (section 5), their expected counts and an attestation that the list is complete. The attestation must exist before the build at step 3. §5 step 2 of the P5 readiness decisions lists an "owner scope attestation" within the consumed-record registry step. That record does not define a separate attestation, and this step-1 attestation is the one it refers to.
- **Step 2: hash check.** Each source is checked against an earlier recorded hash where one exists. This is the only check of the source files. Steps 5 and 7 check the built registry file and its pin, not the sources. None of these is record-level verification.
- **Step 3: the build.** The owner runs the builder once, locally, outside any AI session. The builder reads only IDs, text and redaction-log hashes. It never reads labels, split files or `eval_set.csv`. This read of protected rows needs explicit authorisation.
  - The build, once separately authorised, is **not** a record-level verification procedure, and ID5 does not prohibit it.
  - ID5 excludes any separate procedure that inspects, compares or reports record IDs, text or membership to establish which records were used.
- **Any later record-level procedure** needs a new, dated owner decision. Neither this record nor ID5 implies one.

## 7. Risks

| Risk | Status |
|---|---|
| **Omitted candidate file (principal risk).** A consumed file left out of the inventory is never registered. Its records would pass the guard as "no match", and the code cannot detect the omission. | Reduced, not eliminated, by ID1, ID2 and the step-1 attestation. It remains open. |
| **R6.** It is not established whether review_22's redaction log covers its anonymised records. | Accepted and unresolved (ID3). The source is registered wholly. |
| **R10.** It is not established whether `original_text_sha256` hashes the text before redaction. | Accepted and unresolved (ID3). |
| **Text-matching limits.** The matching rules do not detect paraphrases, translations, truncation, punctuation edits or an unknown redaction (consumed_registry.md). | Unchanged. |
| **Unverified files.** A source altered before its earlier hash was recorded, or one with no recorded hash, cannot be confirmed at step 2. | Unchanged. |
| **File-level provenance does not prove record-level membership.** | Addressed by whole-file registration. It is not resolved. |

## 8. Authority, permission and data use

- The owner approved these decisions on 2026-11-24. They concern consumed-registry policy only.
- Consumption is separate from data use. This record grants no permission and adds no permission field: see [permission_workflow_removal.md](permission_workflow_removal.md).
- Approval of registry policy is not permission, licensing or redistribution authorisation. It does not describe any data as permitted.
- *owner_accepted_risk:* for project data collected so far: "permission not obtained; used under the project owner's accepted risk for non-commercial education." Neither the data nor models trained on it may be redistributed.
