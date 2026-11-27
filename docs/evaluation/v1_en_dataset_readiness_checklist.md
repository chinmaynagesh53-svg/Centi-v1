# Centi V1 English fresh evaluation: collection and readiness checklist

- **Status:** working material. **No records exist; no item below is done** except where marked. The blank
  templates contain zero records. Each rule here has the status the protocol gives it (protocol header): the
  evaluation-source rules are approved (2026-11-23); approving them authorises no work. The P5 readiness decisions
  (`docs/decisions/v1_en_p5_readiness_decisions.md`, 2026-11-23) changed items 2, 5, 11, 12, 13, 14, 15 and 16, the
  kappa line, §4 and §5. They also authorise no work. An owner-approved change to source eligibility
  (2026-11-27) changed item 1 only: eligible Kaggle-hosted datasets, including legitimate re-uploads, are permitted
  (protocol §2). It authorises no work. The owner's annotation decisions of 2026-11-27 changed the kappa line,
  §2, §3 and §4. Their code is not yet committed, and they authorise no work
  (`docs/decisions/centi_v1_en_independent_01_p5_companion_record.md` §8).
- **Set:** 400 English comments, 100 per label (working criterion W8). Protocol:
  `v1_en_fresh_independent_evaluation_protocol.md`. Criteria: `docs/decisions/v1_en_owner_acceptance_proposals.md`.
- **Who** column: **O** = owner approval or decision; **S** = needs new source data; **A** = needs two human
  annotators; **J** = needs a separate adjudicator; **E** = an approved engineering step.

## 1. Checklist

| # | Item | Who | How it is checked | Status |
|---|---|---|---|---|
| 1 | Each source is approved in its own source decision record and obtained by a permitted route: a bulk file supplied by the owner or another person, a published dataset from its original distributor, or a dataset hosted on Kaggle, including a legitimate re-upload. Kaggle hosting alone does not establish eligibility: the record also documents the original creator or distributor where known, the Kaggle uploader, the dataset version, and the uploader's own source (no evidence of a right to redistribute is required: 2026-11-27 policy, `docs/decisions/dataset_permission_not_eligibility_gate.md`). No automated collection by Centi's own website, backend or unattended systems; automated extraction personally operated by an individual collecting for the project is permitted, subject to this record and record-level provenance (protocol §2) | O, S | Approved source decision record (`templates/source_decision_record_template.md`) covering original provenance and acquisition date (usage terms are optional provenance; permission, licence and redistribution rights are not eligibility requirements and need no owner assessment); source file SHA-256 recorded on arrival | BLOCKED (no source approved) |
| 2 | Every comment has traceable provenance | S | `source_decision_record_id`, `source_platform`, `source_reference`, `collection_date`, `original_collection_date`, `acquisition_date`, `provenance_notes` filled for every row (dates may be `unknown`, never invented); source file hash recorded; any source-supplied label is only in `source_sentiment_label`. Privacy review clears `source_reference` in the tool working file (Q3, 2026-11-23); the master file and the numbered pre-privacy copy keep it | NOT ATTEMPTED |
| 3 | No existing canonical record is reused (none of the 1,094; no rejected or earlier-batch record) | E | Exact and near-duplicate screen (item 5) against the annotation working and batch files; `eval_set.py verify --train` after freezing | NOT ATTEMPTED |
| 4 | No synthetic, AI-generated, templated, translated, rewritten or reconstructed comments, and no text previously sent to an AI model or external service | O, S | Provenance review per record; source decision record §4–5; such rows are never members | NOT ATTEMPTED |
| 5 | Duplicate and near-duplicate checks, without exposing protected text | E | Normalised exact match (`normalise_for_duplicates`) and difflib ≥ 0.8 (`NEAR_DUP`) against working and batch files and between all evaluation sources staged so far (primary and supplementary), never `eval_set.csv`; output IDs, matched IDs and scores only; done **before** annotation; result in `duplicate_screen_status`, `duplicate_match_ids`. A held near-duplicate keeps its source row position and pauses quota selection until a person resolves it (C2) | NOT ATTEMPTED |
| 6 | Privacy review before annotation | O | `privacy_review.py`; `privacy_review_status` is `cleared` or `anonymized` before any annotator sees the record | NOT ATTEMPTED |
| 7 | Withdrawn by `docs/decisions/permission_workflow_removal.md` (number kept for references) | — | Not checked | NOT APPLICABLE |
| 8 | Data-use disclosure carried, never presented as a grant or licence | O | Every manifest and report carries: *"permission not obtained; used under the project owner's accepted risk for non-commercial education."*, plus one line per source: *"Usage terms recorded in <source record ID>; this is not a claim of permission."* The tools print only the fixed notice: the line is added to reports by hand, and to the frozen manifest only by P6 (protocol §4 item 2) | NOT ATTEMPTED |
| 9 | Both annotators independently label every included record, blind | A | Two different annotator references per row; blind worksheets that never contain `source_sentiment_label`, `notes`, the other label or any status; `v1_en_annotation_guide.md` | BLOCKED (annotators not arranged) |
| 10 | Disagreements adjudicated by a third person | J | `adjudication_required = yes` rows all have `adjudicator_label` and `adjudication_reason`; original labels unchanged; `v1_en_adjudication_guide.md` | BLOCKED (adjudicator not arranged) |
| 11 | Class quotas checked | O | `fresh_v1_en_400_quota_tracker.csv`: 100 `included` per label; quotas filled in collection order (source-file row order; protocol §2), before outcomes are known for remaining records; source-supplied labels never used. **Approved 2026-11-23 (protocol §5, "Quota selection"):** quotas filled only over the fully resolved prefix (C1, D1); order from the staging order key, never from privacy-worksheet or release order (D2); selection never feeds back into privacy review, release or annotation (D3). Fewer than 400 only under P-f (≥ 240, 60 per label, decided from collection counts before the freeze) | NOT ATTEMPTED |
| 12 | Final dataset frozen and hashed before evaluation | E | Freeze writes the set file and a manifest with per-member hashes and the SHA-256 of the dated pre-registration file; `eval_set.py verify` passes; set hash pinned in documentation. Not frozen if kappa is below 0.70. Needs the freeze-mode change (protocol P6) | BLOCKED (P6 built 2026-11-23, not committed; nothing to freeze: no records, no P5) |
| 12a | Sentence-type tagging of the neutral records in the frozen set, then sidecar finalization (protocol §7 and §11 step 7; annotation guide §7) | A, O | After the freeze and `eval_set.py verify` (item 12) and before any model scoring (item 14): the primary annotator tags each neutral record of the frozen set after its sentiment label is final; the second reviewer, the other existing blind sentiment annotator, tags independently without seeing the primary tag or model predictions; the tags are compared only after both are submitted; the owner resolves disagreements and records the resolution (`tag_outcome`, `final_tag`, `resolution_note`); the sidecar (`templates/fresh_v1_en_400_sentence_type_sidecar_v1.csv`; a filled copy stays under `data/`) is finalized and its SHA-256 is recorded before any model scoring; the hash is subsequently stated in the evaluation report. Descriptive only, never a pass/fail rule. No tool builds the blind tag sheet or reads the sidecar | NOT ATTEMPTED (nothing to tag until a set is frozen) |
| 13 | Model, configuration, thresholds and evaluation procedure pre-registered before the fresh evaluation | O, E | Pre-registration file with hashes, dated after the pinned code is committed (protocol P13) and before the freeze: XLM-R epoch 8 (`88c61b5e…a990`) after its evaluation identity and research-readiness checks (O4(a)) pass and are recorded (production provenance, O4(b), gates production approval only, not pre-registration; `docs/decisions/xlmr_tv_v1_en_01_o4_split.md`); calibrator, threshold and supplementary set **none**; the fixed code manifest (SHA-256 of every `.py` file under `backend/app/` and `scripts/`) plus the commit SHA (Q1; `docs/decisions/xlmr_tv_v1_en_01_code_version_limitation.md`); binding rules W1–W3 and W5 with the P-d method and the run statistic that decides W5; P-c; P-f; "balanced-set accuracy" wording; the scoring route's command | NOT ATTEMPTED (O4(a) PASSED 2026-11-23, `artifacts/evaluations/xlmr_tv_v1_en_01/o4a_readiness_20261123/05_record.md`; rules decided 2026-11-23, `docs/decisions/v1_en_p5_readiness_decisions.md`; no pre-registration file exists) |
| 14 | Each frozen set is used once, only for the pre-registered primary candidate (no supplementary set in this cycle) | O | One run per set through the scoring route named in the pre-registration file (`eval_set.py evaluate` is retired; the route is protocol P12, design approved and BUILT 2026-11-23, with synthetic tests only; later route changes are recorded in the protocol's P12 and P13 rows); scoring starts only after item 12a is complete; no other model run; if the primary result fails, the set is consumed; afterwards the set is registered in the consumed-record registry | NOT ATTEMPTED |
| 15 | Pretraining contamination assessed per source before staging; only `primary` sources fill the primary set | O | Source decision record §6; protocol §2 and §5. For XLM-R the operational cutoff is 31 December 2018 (a conservative boundary, not a proven exact cutoff): primary records need a `collection_date` of 2019-01-01 or later; earlier, `unknown` or partial dates are not used in this cycle | NOT ATTEMPTED |
| 16 | Staging and the tools possible for the source format and schema 3 | E | Protocol P11 (consumed-record registry tested and activated), P8 (tools accept schema 3), P10 (approved staging step writing schema 3 and the order key), P9 only if a source needs it | TOOLS BUILT; real-source use BLOCKED (protocol rows: P8 and P10 BUILT 2026-11-23, synthetic tests only; P11 registry v1 pinned and the runtime guard active, 2026-11-25; running P10 on a real source stays blocked because no source is approved, P2; P9 not authorised and needed only if a source has unknown post dates) |

Also before freezing (protocol §3, P-c, **APPROVED 2026-11-23**): pre-adjudication Cohen's kappa ≥ 0.70. Below it,
the set is not frozen and an owner decision is recorded. **Defined 2026-11-27 (owner):**
- The kappa is computed from the two annotators' **original independent responses**, before adjudication and before
  quota selection.
- It has five categories: `positive`, `negative`, `neutral`, `mixed` and `uncertain`.
- Its population is every record with two valid original responses from two different annotators. Records rejected
  later stay in.
- Incomplete pairs are reported separately and left out.
- An adjudicator's uncertainty (`uncertain_adj`) never changes the original responses or the kappa population.

## 2. Template files (blank)

| File | Content |
|---|---|
| `docs/evaluation/templates/fresh_v1_en_400_template_v3.csv` | Master record file (v3: v2 plus `source_decision_record_id`, `original_collection_date`, `acquisition_date`, `source_sentiment_label`; 29 columns). Header only, **zero records**. Template v2 is kept unchanged as history |
| `docs/evaluation/templates/annotation_schema3_template.csv` | Tool working file, schema `centi-annotation/3` (section 4). Header only, **zero records**. No tool reads it until P8 |
| `docs/evaluation/templates/source_decision_record_template.md` | One record per source (protocol §2). Blank. Filled copies go in `docs/decisions/sources/<SDR-ID>.md`; create that folder when the first record is filed |
| `docs/evaluation/templates/fresh_v1_en_400_quota_tracker.csv` | Four rows of **target quotas** (100 each, total 400). **Not collected or approved records**; count columns are empty |
| `docs/evaluation/templates/fresh_v1_en_400_sentence_type_sidecar_v1.csv` | Neutral sentence-type tags (protocol §7), a **separate sidecar**: eight columns, header only, **zero records**. The 29-column master above is unchanged and never holds these tags. Only neutral records **included in the frozen set** get a row (none for other labels or unselected candidates). No tool reads it. The sidecar is finalized and its SHA-256 is recorded before any model scoring; the hash is subsequently stated in the evaluation report. Descriptive reporting only, never a pass/fail rule |

**Where filled copies go.** A filled copy contains real comment text, so it is never kept in `docs/`. Copy the blank
file to a new working folder under `data/` (git-ignored), numbered as in `annotation_workflow.md` §20–22. The blank
templates are never filled in place.

**Annotators and the adjudicator never work in the master file**, because it holds the source label.
**Option A (owner decision, 2026-11-27):**
- The schema 3 working file is the **sole authoritative annotation decision record**.
- The master file's review columns 16–27 (`annotator_1_ref` … `final_gold_label`, §3) **remain blank**. There is no
  back-fill or synchronisation of review decisions into the master file.
- `eval_set.py freeze` refuses a master in which any of those columns holds a value.
- The freeze manifest records the working file's SHA-256 (`source.sha256`). They work on blind worksheets: `review_worksheet.py create` (annotator 1), `second_review.py create`
(annotator 2) and `adjudication.py` (adjudicator). Each builds its worksheet from a fixed column list that has no
`source_sentiment_label` and no `notes`. **Updated 2026-11-23 (P8 built):** those tools also read schema 3, and
`scripts/convert_master_v3.py` converts the master file to schema 3 one way (section 4).

## 3. Field definitions (master template)

| Field | Purpose | Allowed values / rule | Filled by |
|---|---|---|---|
| `record_id` | Unique permanent ID, never reused or changed | New batch prefix plus number; never an existing canonical ID | coordinator |
| `comment_text` | Complete original comment, exactly as written | Never edited, except privacy placeholders from item 6 | from source |
| `text_sha256` | Hash of the stored text, for the audit trail and reports without text | 64 hex characters | tool |
| `language` | Language code | `en` only | coordinator |
| `source_decision_record_id` | The approved source decision record this row comes from | For example `SDR-001`. A provenance link only: no tool reads usage terms or an assessment from it, and it is not a permission field or a substitute for one (CLAUDE.md §10) | coordinator |
| `source_platform` | Kind of source | Short category (for example "survey export"); no URL | coordinator |
| `source_reference` | Where in the source file the comment came from | Source file hash prefix plus row number; **no URL, handle or name** | coordinator |
| `collection_date` | Post date: when the comment was posted or written (not the annotation date) | `YYYY-MM-DD` or `unknown`; never estimated. The annotation check accepts `unknown` only after P9 | from source |
| `original_collection_date` | When the original collector gathered the comment | `YYYY-MM-DD` or `unknown`; never estimated | from source documentation |
| `acquisition_date` | When the project received the source file | `YYYY-MM-DD`; same for every row of a file | coordinator |
| `provenance_notes` | Collection method, any partial date or documented period, and anything affecting provenance | Free text; no personal details; **never a source label** | coordinator |
| `source_sentiment_label` | The label the source supplied, if any | Copied unchanged, unverified, or empty. **Never in any annotator or adjudicator worksheet**, never ground truth, never used to choose, order or drop records or to fill quotas; never copied into another column | staging step (P10) |
| `duplicate_screen_status` | Result of item 5 | `pending`, `clear`, `exact_duplicate`, `near_duplicate_held`, `near_duplicate_cleared` | tool, then owner for held rows |
| `duplicate_match_ids` | IDs that matched in the screen | Semicolon-separated IDs; never text | tool |
| `privacy_review_status` | Result of item 6 | `pending`, `cleared`, `anonymized`, `excluded` | privacy reviewer |
| `annotator_1_ref`, `annotator_2_ref` | Pseudonymous codes of the two annotators | Two different codes; never names | owner |
| `annotator_1_label`, `annotator_2_label` | Independent labels | `positive`, `negative`, `neutral`, `mixed`, `uncertain`; **never overwritten** | copied from each blind worksheet |
| `annotator_1_notes`, `annotator_2_notes` | Annotator notes, including the `uncertain` reason | Free text; no personal details; never overwritten | copied from worksheets |
| `pre_adjudication_agreement` | Whether the two labels matched, before adjudication | `agree` if identical, otherwise `disagree`; never changed later | tool |
| `adjudication_required` | Whether adjudication is needed | `yes` if labels differ or either is `uncertain`, else `no` | tool |
| `adjudicator_ref` | Pseudonymous code of the adjudicator | Different from both annotators | owner |
| `adjudicator_label` | Adjudicator's decision | `positive`, `negative`, `neutral`, `mixed`, `unresolvable`; empty for confirmed agreements | adjudicator |
| `adjudication_reason` | Why | Guide rule applied, or `agreement confirmed` | adjudicator |
| `final_gold_label` | Label used for evaluation | Agreed label or `adjudicator_label`; empty if excluded | tool |
| `inclusion_status` | Membership | `pending`, `included`, `excluded`, `over_quota` | coordinator |
| `exclusion_reason` | Why excluded | For example `exact_duplicate`, `privacy`, `unresolvable`, `not_english`; empty if included | coordinator |

**Columns 16–27 above (`annotator_1_ref` … `final_gold_label`) remain blank under Option A (2026-11-27).** Their
rows describe the template's layout only: nothing copies, back-fills or synchronises review decisions into them. The
review decisions are in the schema 3 working file (§4).

Maps to the canonical schema as `record_id` → `comment_id`, `comment_text` → `text`, `language` → `language`. The
`sentiment` comes from the working file's `adjudicated_label` (Option A), not from `final_gold_label`.

## 4. Schema 3: the tool working file (evaluation sources only)

**Status:** the definition and blank template are approved (2026-11-23). **Updated 2026-11-23:** P8 is built and
tested on synthetic data (`docs/decisions/v1_en_p8_p10_design_decisions.md` §1); the tools read schema 3, and
`export_annotations.py` refuses it (evaluation sources are never exported for training). P6 is built too
(2026-11-23): `eval_set.py freeze` freezes a schema 3 batch by the staging order key. Until then, the earlier sentence "No tool reads schema 3" described the state of that date. Schema 2 (`docs/templates/annotation_template_v2.csv`, 17 columns) is
unchanged and stays the format for training annotation.

`centi-annotation/3` has 23 columns (21 until 2026-11-27), in this order: schema 2's first 8 (`comment_id`, `text`,
`language`, `source_category`, `collection_date`, `source_reference`, `anonymized`, `collection_method`), then
`source_decision_record_id`, `original_collection_date`, `acquisition_date`, `source_sentiment_label`, then 11 review
columns: `annotator_1`, `label_1`, `uncertain_1`, `annotator_2`, `label_2`, `uncertain_2`, `adjudicator`,
`adjudicated_label`, `uncertain_adj`, `review_status`, `notes`. **Changed 2026-11-27 (owner):**
- Schema 2's single `uncertain` column became one column per person.
- An annotator's response is either a label with `uncertain_n` = `no`, or no label with `uncertain_n` = `yes`.
- Responses are never changed after transfer.
- A record with an uncertain response needs adjudication.
- A record with `uncertain_adj` = `yes` has no final label and must be rejected.

The identifier stays `centi-annotation/3`. No real schema 3 file existed before the change. Blank template: `templates/annotation_schema3_template.csv`. Columns
shared with schema 2 keep their schema 2 meaning, except that `collection_date` is the post date (or `unknown`,
after P9), and that `notes` never holds a source label.

**Provenance, master → schema 3** (one way; the master file is the record of provenance):

| Schema 3 | From the master template v3 |
|---|---|
| `comment_id`, `text`, `language` | `record_id`, `comment_text`, `language` |
| `source_category` | `source_platform` |
| `source_reference`, `collection_date`, `source_decision_record_id`, `original_collection_date`, `acquisition_date`, `source_sentiment_label` | Same name, copied unchanged |
| `anonymized` | `privacy_review_status`: `anonymized` → `yes`, `cleared` → `not_needed`. Rows still `pending` or `excluded` are not converted |
| `collection_method` | ~~The collection method from `provenance_notes`~~ **2026-11-23 (P8-3):** the "Collection method" row of the approved source decision record `docs/decisions/sources/<SDR-ID>.md` |

**Open design points for P8** (all three **closed 2026-11-23**, `v1_en_p8_p10_design_decisions.md`: 1 by building
the conversion one way only (P8-2), 2 by P8-3, 3 by exact column set as built):
1. How the review columns map back to the master file: schema 3 has one `uncertain` column and labels without an
   `uncertain` value, while the master file keeps two annotator labels that may each be `uncertain`, plus separate
   notes per annotator. *(2026-11-27: superseded. Schema 3 now keeps one uncertainty column per person, and under
   Option A nothing maps back: master columns 16–27 stay blank.)*
2. Whether `collection_method` gets its own master column instead of being taken from `provenance_notes`.
3. How the tools tell schema 2 from schema 3 (by exact column set, as today) and which tools accept schema 3.

P8 must in every case:
- keep `source_sentiment_label` out of every annotator and adjudicator worksheet;
- never read it as a label or a gold label;
- refuse a schema 3 file whose `notes` hold a source label, by a rule a tool can detect; its exact form is a P8
  design point for owner approval (Q4, 2026-11-23). **Decided 2026-11-23 (P8-1):** controlled note parts;
- never read `source_sentiment_label` in assessment, export, readiness or freeze code;
- cover every tool that checks schema 2 columns exactly, including `privacy_review`,
  `annotation_readiness.build_report` and `audit_cross_batch_duplicates.load_batch`;
- add the D4 tests (`docs/decisions/v1_en_p5_readiness_decisions.md` §3);
- leave schema 2 behaviour unchanged;
- include tests that prove these points.

## 5. Nothing here starts the work

Filling any template, collecting comments, annotating, freezing or evaluating needs the prerequisites in protocol
§11 first (owner decisions, an approved source decision record, annotators, an adjudicator, the approved tool
changes P6, P8, P10 and, if needed, P9, the registry activation P11, the scoring route P12 and the commit P13), in
the order given there.
