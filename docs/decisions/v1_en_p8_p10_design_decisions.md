# Decision: P8 and P10 design points for the fresh independent English evaluation

**Date:** 2026-11-23. This record was written on that date. It does not backdate any approval or other record.
**Authority:** the project owner's approval of 2026-11-23, given in the P8-closure instruction and in answers to four
design questions on the same date. An AI coding assistant wrote this record from those instructions. It is not a
signature.
**Status:** **APPROVED** owner decisions (2026-11-23). The owner also authorised the engineering for P8, then P10, P6,
P12 and P13 in that order, each starting only after the previous one passes its tests. This record authorises **no**
real-data staging, registry build or activation, annotation, freeze, pre-registration, scoring, evaluation or commit.
**Applies to:** `docs/evaluation/v1_en_fresh_independent_evaluation_protocol.md` §11 (P8, P10) and
`docs/evaluation/v1_en_dataset_readiness_checklist.md` §4. Earlier decision records stay as written.

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

## 1. P8

| # | Decision |
|---|---|
| P8-1 (Q4 form) | **Controlled schema 3 notes.** `notes` is split into parts on `\|`. Every part must be one of the six kinds the tools write: `from <file>`; `privacy: <decision> per <sheet>` (optionally ` (stays blocked)`); the `UNRESOLVED DUPLICATE of …` warning; `reviewer note: <text>`; `second review from <sheet>` (optionally `: <text>`); `adjudication: <reason>`. Free text in the last three must not contain the word `source` in any case. Any other part refuses the whole file, rejected rows included. The rule never reads or compares `source_sentiment_label` |
| P8-2 | **Conversion is one way, master v3 → schema 3**, using the mapping in checklist §4. No schema 3 → master conversion is built; review results are copied back to the master file by hand (open design point 1 is closed by not building that direction) |
| P8-3 | **`collection_method` comes from the approved source decision record** `docs/decisions/sources/<SDR-ID>.md`, not from `provenance_notes` (closes open design point 2; no new master column). The tool requires `- **Status:** APPROVED` and copies the single "Collection method" row verbatim. It reads only the record ID, status and collection-method lines, never section 3 (usage terms). This is not a permission check |

## 2. P10

| # | Decision |
|---|---|
| P10-1 (D2 order key) | **No schema change.** `record_id` is `<batch prefix>-<source row number, 6 digits>`. An append-only staging log lists sources in staging order with the source decision record ID, source file SHA-256 and row count. The collection-order key is (staging-log position, source row number). It survives privacy review, which clears `source_reference` |
| P10-2 | **One generic CSV staging step.** The owner names the text, post-date and optional source-label columns on each run; they are recorded in the staging log. Dates must be `YYYY-MM-DD`; blank becomes `unknown`; any other value refuses the whole source. It writes the master v3 file under `data/`. The duplicate screen stays a separate existing step |

## 3. Addendum 2026-11-23

Owner decisions of 2026-11-23, given in answer to two questions. They narrow P8-1 and do not reword it. An AI coding
assistant wrote this from those answers. It is not a signature.

| # | Decision |
|---|---|
| P8-1a | The fixed slots of the controlled notes hold only what the tools write. A `<file>` or `<sheet>` slot is one `.csv` file name without spaces. The duplicate warning's slot is `<comment_id> (<file>)` entries joined by `; `. Free words in a slot refuse the file. A file name with spaces is refused (fails closed) |
| P8-4 | `independent_review.py` is not a schema 3 tool. It refuses a schema 3 working file in every step, before any worksheet or review file is built. Schema 2 is unchanged |

---

*Publication note:* in this published copy, references to the project's internal development instructions, which are not included in this publication, have been reworded, and some citations of them removed. These edits do not change any decision, date, status or authority recorded here. Where this record says that a record or section is kept unedited or unchanged, it refers to the project's internal records, not to these publication edits.
