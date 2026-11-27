# Centi V1 — Annotation Workflow

This guide explains how to collect real comments, label them, review the labels and turn the result into Centi's training dataset. It is written for the project owner, so no programming is needed apart from copying the commands shown.

The **label definitions** are in [dataset_labeling_guide.md](dataset_labeling_guide.md). That guide decides what `positive`, `negative`, `neutral` and `mixed` mean. This document only describes the process around it.

> **Consumed-record guard (activated: registry v1 pinned, 2026-11-25).** Dataset preparation, export, readiness, manifests, freezing, verification and evaluation check every input against the pinned [consumed-record registry](decisions/consumed_registry.md). A match refuses the whole input, with no override. Training stays blocked, and no independent fresh evaluation set exists. Ordinary CSV classification is unaffected.

## 1. The goal

There is **no fixed dataset size**. The project no longer requires 960 comments; the progress report's 60-per-language-and-label figure is only a rough collection guide, not a requirement and not proof of adequacy (section 23 separates the guide, evaluation adequacy and record eligibility). The dataset is ready for training when the readiness audit (section 17) says so, and that depends on:

- **Reviewed data quality:** only approved, valid records count. Source-provided labels never do.
- **Coverage:** enough reviewed examples of every label in every language for the held-out test set to measure them. The audit reports the shortfall per label and language.
- **Duplicate resolution:** no unresolved duplicates within or across files.
- **Valid splits:** the train/validation/test split succeeds with the existing minimums.
- **Honest limitations:** whatever remains weak (for example Hindi, or single-reviewed labels) is stated in the evaluation report, not hidden.

Never invent examples or force an artificial balance to reach a number.

**Single-reviewed vs independently verified.** A record is *independently verified* (`approved`) only when two different people labelled it without seeing each other's label. A record labelled by one person (`approved_single_review`) is a reviewed record, but nobody has checked that label; agreeing with the collector's source label does not count as a check, because the collector is the same person. Single-reviewed records are left out of the default export, and every result that uses them must say so.

## 2. Where the files live

| File | Purpose | Tracked by Git? |
|---|---|---|
| `docs/templates/annotation_template_v2.csv` | Empty template, schema `centi-annotation/2` (column names only) | Yes. It must never contain real comments. |
| `data/annotations/annotations.csv` | Your working file with real comments and review notes | **No** (everything in `data/` is ignored) |
| `data/datasets/centi_v1.csv` | The final exported training file | **No** |
| Progress reports | Counts only, no comment text | Keep them in `artifacts/` or `data/` (both ignored) |

To start, copy the template:

```text
mkdir data\annotations
copy docs\templates\annotation_template_v2.csv data\annotations\annotations.csv
```

**Schema 2 (since 2026-11-22).** The tools work on files with exactly the template's 17 columns ([decision](decisions/permission_workflow_removal.md)). Older 18-column files are historical schema 1: the duplicate screens, the provenance check and worksheet `compare` still read them, and every other annotation tool refuses them. Commands and counts later in this guide that name older `review_*` or batch files record historical runs.

**Schema 3 (defined 2026-11-23, independent evaluation sources only).** `centi-annotation/3` is schema 2 plus four columns: `source_decision_record_id`, `original_collection_date`, `acquisition_date` and `source_sentiment_label` ([definition](evaluation/v1_en_dataset_readiness_checklist.md), section 4). **No tool reads it yet.** Every tool refuses it until the approved change P8 exists ([protocol](evaluation/v1_en_fresh_independent_evaluation_protocol.md) §11). Schema 2 stays the format for all training annotation.

**Schema 3 update (owner decisions, 2026-11-27; code not yet committed).** The paragraph above describes 2026-11-23: the tools now read schema 3 (P8).

- **Columns.** Schema 3 has 23 columns. Its single `uncertain` column became `uncertain_1`, `uncertain_2` and `uncertain_adj`, one for each annotator and one for the adjudicator ([definition](evaluation/v1_en_dataset_readiness_checklist.md), section 4). Schema 2 is unchanged. For an evaluation source:
  1. **The working file is the sole authoritative annotation decision record.**
  2. The master file's review columns 16–27 (`annotator_1_ref` … `final_gold_label`) **remain blank**.
  3. Review decisions are **never back-filled or synchronised** into the master file. `eval_set.py freeze` refuses a master in which any of those columns holds a value.
  4. The freeze manifest records the working file's SHA-256 (`source.sha256`).
  5. The pre-adjudication kappa comes from the two annotators' **original independent responses**, before adjudication and quota selection. It uses five categories (the four labels and `uncertain`) and counts every record with two valid responses, rejected ones included. Incomplete pairs are reported separately and left out.
  6. An adjudicator's uncertainty (`uncertain_adj`) never changes the original responses or the kappa population. A record the adjudicator is uncertain about is rejected.
- **Tool restrictions.** Comparing the first review with source labels is disabled for evaluation sources. `second_review.py compare` is coordinator-only, runs only after both transfers, and prints totals only (section 22). The independent-review route (`independent_review.py`) refuses schema 3.

Keep **one** working file for the whole dataset. Back it up regularly to private storage, never to the Git repository, a public cloud folder or a chat tool.

## 3. The working file, column by column

Each row is one complete comment. Never split a comment over several rows, and never put two comments in one row.

**The comment itself**

| Column | What to enter |
|---|---|
| `comment_id` | A unique, permanent ID (section 5). |
| `text` | The original comment, exactly as written (section 6). Nothing else ever goes in this column. |
| `language` | `en`, `hi`, `es` or `ru` (section 7). |

**Where it came from (provenance)**

| Column | What to enter |
|---|---|
| `source_category` | The kind of source, e.g. `own_support_tickets`, `own_app_reviews`, `licensed_dataset`, `volunteer_written`. Required. |
| `collection_date` | The date you collected it, as `YYYY-MM-DD` (e.g. `2026-11-16`). Required. |
| `source_reference` | Optional. An internal reference that lets *you* find the original again, such as a ticket number or a file name. Never a person's name, e-mail, phone number or profile link. A public post link is not an internal reference: it opens the author's post and profile even without a username in it, and leads back to the unredacted original. `privacy_review.py` therefore leaves this field blank in every working file it creates; the original stays only in the unchanged earlier files, found by `comment_id`. |
| `anonymized` | `yes` (personal details were replaced, see section 4), `not_needed` (it contained none) or `no`. Required. |
| `collection_method` | How it was obtained, e.g. `manual copy from support system`, `export from licensed corpus`. Required. |

**Review (filled in during labelling)**

| Column | What to enter |
|---|---|
| `annotator_1`, `label_1` | First annotator's initials and label. |
| `annotator_2`, `label_2` | Second annotator's initials and label. Must be a different person. |
| `uncertain` | `yes` if anyone is unsure; otherwise leave blank or write `no`. |
| `adjudicator` | Initials of the person who makes the final decision. |
| `adjudicated_label` | The final label. Only this label goes into the training data. |
| `review_status` | `pending` (or blank), `approved`, `approved_single_review` or `rejected`. |
| `notes` | Optional short reason, e.g. "sarcastic: praise is ironic". Do not copy the comment into it. |

All labels and codes are lowercase, exactly as written above. The tools reject anything else rather than guessing.

## 4. Getting suitable comments

**Sources** are real comments: your organisation's own customer feedback (if its privacy terms allow this use), published datasets, or comments written for the project by volunteers who agreed to it.

**Permission is not an eligibility gate, and it is not granted.** Dataset permission, licence verification, copyright clearance and redistribution permission are not eligibility requirements for any Centi dataset. Unresolved questions about them do not block collection, annotation or evaluation ([decision of 2026-11-27](decisions/dataset_permission_not_eligibility_gate.md)). This claims nothing: no dataset is described as cleared, licensed, permitted or redistributable. The tools do not record or check permission, so being accepted by a tool is never evidence of it. For project data collected so far: *permission not obtained; used under the project owner's accepted risk for non-commercial education*. Do not redistribute the data or models trained on it.

**Personal information.** Before a comment enters the working file, replace names, e-mail addresses, phone numbers, order numbers, addresses and similar details with a placeholder such as `[NAME]`, `[EMAIL]` or `[PHONE]`, and set `anonymized` to `yes`. This is the **only** change ever made to a comment. If a comment cannot be understood without its personal details, leave it out. Do not collect anything about the writer (name, age, location, profile) that the comment itself does not need.

**Variety.** Collect comments from different products, topics, lengths and writing styles. Do not write many near-copies of the same sentence: models score unrealistically well on such data, and the score means nothing. Do not generate comments with AI tools or templates.

**Mixed comments.** Look actively for genuine `mixed` comments in all four languages, including some that also contain a neutral fact (dataset_labeling_guide.md, section 6).

**Not in this milestone:** no website scraping and no downloading of datasets. Collection is done by hand from sources you are allowed to use.

**Evaluation sources are different.** This section governs training collection. Sources for the independent English evaluation set follow `docs/evaluation/v1_en_fresh_independent_evaluation_protocol.md` §2 and `docs/decisions/v1_en_evaluation_sources_revision.md` instead. There, a published dataset may be obtained from its original distributor, and `collection_date` holds the post date, which may be `unknown` (accepted by the tools only after the approved change P9). Nothing in that revision changes the training rules above.

## 5. Comment IDs

- Use the pattern `<language>-<number>`, for example `en-0001`, `hi-0001`, `es-0153`.
- An ID is permanent. Never change it, never reuse it, even after a record is rejected.
- If a comment's language turns out to be wrong, correct the `language` column but keep the ID.

## 6. Keeping the original text exactly

- Paste the comment exactly as written: same spelling mistakes, emojis, punctuation, capital letters and line breaks.
- Do **not** translate, correct, shorten, summarise or rewrite it. The only exception is replacing personal details (section 4).
- **Spreadsheet warning.** Excel and similar programs can damage a CSV file:
  - Always save as **"CSV UTF-8 (comma delimited)"**. Other CSV formats destroy Hindi and Russian characters. The tools refuse files that are not UTF-8.
  - Excel may turn IDs like `0001` into `1` and dates into another format. Using the `en-0001` ID pattern and checking the date column avoids this. The progress tool reports dates that are not `YYYY-MM-DD`.
  - A comment beginning with `=`, `+`, `-` or `@` may be treated as a formula. Check such cells after saving.

## 7. Choosing the language

- Use the **dominant** language of the comment.
- Hindi written in Latin letters ("bahut accha hai") is still `hi`.
- A comment mixing two languages ("The delivery was bahut late") gets the language most of it is written in. If you truly cannot tell, set `uncertain` to `yes`.
- Comments in any other language are not included at all.

## 8. Labelling: one label for the whole comment

Follow [dataset_labeling_guide.md](dataset_labeling_guide.md). The essentials:

- Every complete comment gets **exactly one** label: `positive`, `negative`, `neutral` or `mixed`.
- `mixed` needs a **meaningful positive opinion AND a meaningful negative opinion** in the same comment.
- A fact plus a positive opinion is `positive`, not `mixed`. A fact plus a negative opinion is `negative`, not `mixed`.
- `mixed` is never a way of saying "I'm not sure". If you are unsure, use the `uncertain` column.
- **Sarcasm:** label what the writer clearly means ("Great, it broke on day two" → `negative`). If you cannot tell whether it is sarcastic, mark it uncertain.
- **Ambiguous comments:** if a comment can reasonably be read two ways, or depends on context it does not contain, mark it uncertain. Do not force a label.
- Judge the comment in its original language. Do not label from a machine translation, and never paste real comments into translation tools or AI chat services.

## 9. Independent review by two annotators

The aim is that two people label each comment **without seeing each other's answer**, so that agreement means something.

1. **Annotator 1** fills in `annotator_1` and `label_1`, and sets `uncertain` to `yes` (leaving the label blank if needed) when unsure.
2. **Annotator 2** does the same in `annotator_2` and `label_2`, **with the `label_1` column hidden** (or on a copy of the file without it). The tools can check that the two names differ, but they cannot check that annotator 2 did not look. This depends on your process.
3. If both labels are the same, the adjudicator confirms the label.
4. If they differ, the progress report lists the record as "annotators disagree". It stays out of the training data until it is adjudicated.

## 10. Adjudication: making the final decision

The adjudicator (normally the project owner, or an experienced third person) handles every record before it can be approved:

1. Read the comment, both labels and any notes, and check them against the labelling guide.
2. Decide the final label and enter it in `adjudicated_label`, with your initials in `adjudicator`. The final label may differ from both annotators if the guide clearly supports it (e.g. one said `positive`, the other `negative`, but the comment contains both → `mixed`).
3. **Explain in `notes`** whenever the final label is not simply the annotators' answer: when the annotators disagreed, when you overrule two annotators who agreed, when you overrule the only annotator of a single-reviewed record, or when a second annotator reviewed the record but was uncertain and gave no label (section 11), even if your final label matches `label_1`. Add it as a part that starts with `adjudication:`, for example `adjudication: sarcasm, praise is ironic`. If `notes` already holds text, add it after a ` | ` separator. Write the reason, not the comment. Only an `adjudication:` part with a real reason counts. Any other text in `notes` does not, including source details, duplicate warnings and reviewer notes that a tool added. Without that part the record is blocked. Your label is never changed back.
4. If it is still unclear after discussion, set `review_status` to `rejected` rather than guessing (labelling guide, section 4.5). Rejected rows stay in the working file as a record, but are never exported.
5. If it is settled, clear `uncertain` (blank or `no`) and set `review_status` to `approved` (two independent labels) or `approved_single_review` (section 11).

The tools **never** choose a label for you. A record with disagreeing labels and no adjudicated label is blocked, even if someone marked it approved.

## 11. When no second annotator is available

Sometimes only one person can label a comment (for example, nobody else reads Russian). Then:

- Fill in only `annotator_1` and `label_1`, and leave `annotator_2` and `label_2` blank.
- The adjudicator still checks it and fills in `adjudicated_label` and `adjudicator`.
- Set `review_status` to **`approved_single_review`**, never `approved`. The tools refuse `approved` without two different annotators.

**Exception: the second annotator was uncertain.** If `annotator_2` is filled in but `label_2` is blank (the second annotator looked and set `uncertain` to `yes`), the record is not double-reviewed. Keep `annotator_2` as it is, never fill in `label_2` for them, and then either reject the record (section 10, step 4) or, if you can settle it, enter `adjudicated_label` and `adjudicator`, clear `uncertain`, add an `adjudication: <reason>` part to `notes` saying how you resolved the second annotator's doubt, and set `review_status` to `approved_single_review`. Without that part the record is blocked, even when your label matches `label_1`. It then counts and exports exactly like any other single-reviewed record.

**Adjudicating only selected records.** By default `scripts/adjudication.py create` covers every pending, privacy-cleared, double-reviewed record, agreements included, and never these second-annotator-uncertain records. When the owner names the records to adjudicate, give the same `--ids ID [ID ...]` to `create`, `transfer` and `verify`. Only unresolved records can be selected: disagreements, and records whose second annotator was uncertain (`annotator_2` filled in, `label_2` blank, `uncertain` = `yes`, valid `label_1`). Agreements and unknown, duplicate or blank IDs are refused. The worksheet stays blind. The transfer expects exactly the selected records, never fills in `label_2`, never clears `uncertain`, and leaves every other record untouched. Resolving the second annotator's doubt, clearing `uncertain` and approving stay manual, as described above.

**Adjudicating the agreements afterwards.** Once a batch's disputed records have been adjudicated with `--ids`, the default `create` refuses the whole batch, because some of its records are already adjudicated (they are never overwritten). To have the agreements confirmed (section 9, step 3), give `--agreements` to `create`, `transfer` and `verify`. It selects only the pending, privacy-cleared records that two different annotators labelled the same. Disagreements, second-annotator-uncertain records, rejected, privacy-excluded and single-annotator records are left out. If any selected agreement is already adjudicated, the whole run is still refused. `--agreements` cannot be combined with `--ids`. The worksheet, transfer and verify safeguards are the same as in the default mode: blind sheet, independent adjudicator, notes appended, `uncertain` never cleared, nothing approved.

Single-reviewed records are counted separately in every progress report, and they are **left out of the export** unless you explicitly ask for them (section 14). Record in the evaluation notes how many single-reviewed records were used, because their labels have not been checked independently. Replace them with double-reviewed records when a second annotator becomes available.

## 12. What makes a record "approved"

**Status definitions.** `review_status` is set by hand. The tools derive the other states and never change a status themselves.

| State | Meaning | In the default export? |
|---|---|---|
| `pending` (or blank) | Not finished. May already have `label_1` (annotated) but no final decision yet. | No |
| `approved_single_review` | **Single-reviewed.** One annotator, then an adjudicator's final label. Nobody checked the label independently. | No. Only with `--include-single-reviewed`. |
| `approved` | **Independently verified.** Two different annotators labelled blind, and an adjudicator decided. | Yes, if it passes every check below |
| `rejected` | Kept as a record (duplicate copy, unusable, unresolvable), never used. | No |
| *blocked* (derived) | Marked approved but fails a check below. The progress report lists why. | No |
| *uncertain* (derived) | `uncertain` = `yes`. Must be resolved or rejected first. | No |

A single annotator can never produce `approved`. Do not enter a second name for work one person did.

A record counts as a training example only if **all** of these are true:

- `review_status` is `approved` (two different annotators) or `approved_single_review`
- `adjudicated_label` and `adjudicator` are filled in, and `notes` holds an `adjudication: <reason>` part for any disagreement or overruled label (section 10)
- `uncertain` is not `yes`
- `comment_id` is present and unique, the text is not empty and the language is supported
- the text is not a duplicate of another record that has not been rejected (section 13)
- the provenance columns are complete, the date is valid and not in the future, and `anonymized` is not `no`
- every value is one of the allowed values

Pending, rejected, uncertain, conflicting and blocked records are never counted as approved and never exported.

## 13. Duplicates

Two comments count as duplicates if they are the same after ignoring capital letters, extra spaces and invisible differences in how accented or Hindi characters are stored. Both copies are blocked. Keep one and set the other's `review_status` to `rejected`. Comments that differ by even one word or punctuation mark are **not** duplicates. Near-copies are not detected automatically, so avoid collecting them (section 4).

## 14. Commands

Run these from `D:\Centi-v1`. All of them work locally; nothing is sent anywhere.

**Check progress** (prints counts, gaps and problems, never comment text):

```text
.venv\Scripts\python.exe scripts\annotation_progress.py data\annotations\annotations.csv
```

To also save the report (existing files are never overwritten):

```text
.venv\Scripts\python.exe scripts\annotation_progress.py data\annotations\annotations.csv --json artifacts\annotation\progress_2026-11-16.json --markdown artifacts\annotation\progress_2026-11-16.md
```

The report shows:

- totals: collected, annotated, independently reviewed (with agreements and disagreements), adjudicated, approved (with single-reviewed), blocked, pending, rejected, invalid `review_status`, uncertain, missing or unsupported language, and records with any problem. Approved + blocked + pending + rejected + invalid status always adds up to collected. Rows with an invalid status or language are never counted as annotated, reviewed or adjudicated.
- counts per language, plus a `missing_or_unsupported` row, so the language rows add up to collected
- approved records per language and label, with how many are still needed to reach 60
- which language and label combinations are empty or below target
- every problem, by comment ID (e.g. `es-0042: annotators disagree; needs adjudication`)

**Export the training file** (approved records only, as `comment_id,text,language,sentiment`):

```text
.venv\Scripts\python.exe scripts\export_annotations.py data\annotations\annotations.csv data\datasets\centi_v1.csv
```

- The `sentiment` column is the `adjudicated_label`. The text is copied exactly.
- Single-reviewed records are left out. Add `--include-single-reviewed` only if you have decided to use them, and record that decision.
- The output file must not exist yet. Use a new name for each export, e.g. `centi_v1_2026-12-01.csv`.
- The export is only allowed under this repository's `data/` folder (not `data/samples/`, and never outside the repository), so real comments cannot end up in a Git-tracked folder. Paths are fully resolved first, so `..`, different capitalisation, symbolic links and junctions cannot get around this.
- The file appears complete or not at all. It is first written to a hidden temporary file next to the destination, read back and validated, and only then published. If anything fails, the temporary file is deleted and no output file is created. If the destination appears while the export runs, it is left untouched and the export fails. Publishing uses a hard link; on drives that do not support hard links (e.g. some USB sticks formatted FAT32) the export refuses rather than risking a half-written file.

**Validate the exported file** before any training or evaluation:

```text
.venv\Scripts\python.exe scripts\validate_dataset.py data\datasets\centi_v1.csv
```

It must say `RESULT: PASSED`. Read its warnings too, especially class imbalance and any language missing a label.

**Evaluate** (a later step, see [backend.md](backend.md)):

```text
.venv\Scripts\python.exe scripts\eval_pipeline.py check --dataset data\manifests\DATASET.json --eval-set data\evaluation\EVAL\manifest.json
```

Never score an exported CSV directly: `evaluate_baseline.py` is retired because it cannot protect held-out data. `check` refuses until a fresh frozen set exists (none does yet). The train and evaluate steps that follow it are under "How a set becomes eligible, and the order of steps" below.

## 15. Privacy rules (always)

- Real comments live only in `data/` (ignored by Git) and in your private backups.
- Never paste real comments into OpenRouter, ChatGPT, translation websites or any other external service, not even to "help with labelling".
- Never put real comments into the template, tests, documentation, progress reports or Git commits. The progress report contains counts and IDs only, so it is safe to share.
- Do not collect personal details that the comment does not need, and replace those it contains (section 4).

## 16. Quick checklist per batch

1. Collect comments you are allowed to use and fill in the provenance columns.
2. Anonymise them, assign IDs and paste the text exactly.
3. Annotator 1 labels; annotator 2 labels with annotator 1's labels hidden.
4. Run the progress report. Fix every listed problem.
5. Adjudicate: final label, adjudicator, clear uncertainty, approve or reject.
6. Run the progress report again to see the gaps, then the readiness audit (section 17) to see what actually blocks training.
7. When enough is approved, export to a new file, then validate it.

## 17. Reviewing the Twitter/X batches

This applies to `data/annotations/twitter_x_196_batch.csv` (196 records, all pending) and to any pilot record you want to use for training. Nobody has independently reviewed either file yet. The labels that came with them are the collector's own **unverified** labels: the batch keeps them in `notes`, and the pilot has them as its `sentiment`. They are never counted as reviewed labels.

1. **Check the 8 duplicate pairs first** ([backend.md](backend.md), "Duplicates across batches"). For each pair, decide which copy to keep. To drop the batch copy, set its `review_status` to `rejected` with a note such as `duplicate of TWX-001 in the pilot`. To drop the pilot copy, leave it out when the combined dataset is built. Never edit either original file.
2. **Check for personal details.** Every batch record has `anonymized` set to `no`, which blocks approval. Record a decision per record in the privacy worksheet (redacted text as described in section 4, or `not_needed` if the text contains none) and apply it with `privacy_review.py` into a new file (section 21). Never edit the frozen working file (section 20).
3. **Annotator 1 labels blind.** Use the review worksheet (section 18), which leaves out the `notes` column and every source label, so the unverified source label cannot influence the decision. Label the whole comment with the [labelling guide](dataset_labeling_guide.md), and use `mixed` only when the same comment holds a meaningful positive and a meaningful negative opinion. When unsure, set `uncertain` to `yes` rather than guessing.
4. **Annotator 2 labels blind too**, only after step 2 (section 22): a different person, on a worksheet with `label_1`, `annotator_1` and `notes` all hidden. Record their name in `annotator_2`. The tools check that the two names differ; they cannot check that annotator 2 did not look, so this depends on you.
5. **Adjudicate** every record as in section 10. Every disagreement needs a final label and an `adjudication: <reason>` part in `notes`. Uncertain records are resolved or rejected, never approved while still uncertain.
6. **Approve** only records that meet section 12. If no second annotator exists for a language, use `approved_single_review` (section 11). Never mark a record `approved` as if a second person had reviewed it.
7. **Run the readiness audit** (read-only, counts and IDs only):

   ```text
   .venv\Scripts\python.exe scripts\annotation_readiness.py data\annotations\twitter_x_196_batch.csv data\datasets\twitter_x_reviews_pilot.csv
   ```

   It counts reviewed labels only, lists every disagreement, missing note, duplicate and ineligible record, and says `READY` or `NOT READY` with the exact blockers. Those blockers decide readiness (section 1): collect more where it reports a shortfall, and never invent or artificially balance examples.

**Hindi:** the batch has only 3 Hindi comments (24 with the pilot). That is far too few for any meaningful Hindi evaluation. Hindi results stay unreliable until many more Hindi comments have been collected and reviewed.

## 18. Reviewing alone (single annotator)

When you are the only annotator, every record you approve is `approved_single_review` (section 11), never `approved`. The rules for `approved` (two different people) do not change, and single-reviewed records stay out of the default export.

1. **Create a blind worksheet** (a new file under `data/`, which Git ignores; an existing file is never overwritten):

   ```text
   .venv\Scripts\python.exe scripts\review_worksheet.py create data\annotations\worksheets\review_01.csv data\annotations\twitter_x_196_batch.csv data\datasets\twitter_x_reviews_pilot.csv
   ```

   It holds `source_file`, `comment_id`, `language`, `duplicate_warning`, the original `text`, and three blank columns for you: `my_label`, `uncertain`, `review_notes`. Source labels, source references and all other metadata are left out. Rejected records are left out.
2. **Review each comment without looking up its source label.** Do not open the original files while reviewing.
3. **Assign one label** in `my_label`: `positive`, `negative`, `neutral` or `mixed`, following the [labelling guide](dataset_labeling_guide.md).
4. **Fill `uncertain` on every row, and mark doubt instead of guessing.** Confident: `uncertain` = `no` plus exactly one label. In doubt: `uncertain` = `yes`, `my_label` left **empty**, and say why in `review_notes`. A blank `uncertain` means "not reviewed yet"; the transfer (step 11) refuses it, and refuses a label on an uncertain row.
5. **Explain when needed** in `review_notes`: why a comment is `mixed`, sarcasm, a language question, anything you would want to remember.
6. **Never edit `text`.** The comparison refuses a worksheet whose text differs from the original.
7. **Duplicates:** rows with a `duplicate_warning` are the same comment in two places. Label both if you like, but write in `review_notes` which copy to keep. Only one copy may ever be approved; the other must be rejected (or, for the pilot copy, left out of the combined dataset). The readiness audit stays `NOT READY` while any pair is unresolved, so both copies cannot slip into training together.
8. **Save the worksheet** when every row has `uncertain` = `no` with a label, or `uncertain` = `yes` with no label. That file is your review record; keep it.
9. **Only now compare with the source labels** (read-only, prints IDs and labels, never text):

   ```text
   .venv\Scripts\python.exe scripts\review_worksheet.py compare data\annotations\worksheets\review_01.csv data\annotations\twitter_x_196_batch.csv data\datasets\twitter_x_reviews_pilot.csv
   ```

   It refuses to run until the review is complete, so the source labels cannot be seen early. It reports agreements, disagreements and uncertain rows, and lists each disagreement as `ID: yours X, source Y`.
10. **Investigate every disagreement.** Re-read the comment and the labelling guide. Neither label wins automatically. If you change your mind, record why in `review_notes`. If it is still unclear, keep it `uncertain`.
11. **Transfer your labels into a new working file.** First a dry run (validates everything, writes nothing), then the real transfer. `YOUR_ID` is the annotator ID you choose for yourself; it is never guessed.

    ```powershell
    # Dry run: checks every row, prints counts and the IDs of any problem rows, writes nothing
    .venv\Scripts\python.exe scripts\review_worksheet.py transfer data\annotations\worksheets\review_01.csv data\annotations\twitter_x_196_batch.csv data\datasets\twitter_x_reviews_pilot.csv --annotator YOUR_ID

    # Real transfer, only after all 260 rows are complete and the dry run passes
    .venv\Scripts\python.exe scripts\review_worksheet.py transfer data\annotations\worksheets\review_01.csv data\annotations\twitter_x_196_batch.csv data\datasets\twitter_x_reviews_pilot.csv --annotator YOUR_ID --write data\annotations\working\review_01_transferred.csv

    # Progress of the new working file (counts and IDs only)
    .venv\Scripts\python.exe scripts\annotation_progress.py data\annotations\working\review_01_transferred.csv
    ```

    The transfer refuses everything (and writes nothing) if any row is unreviewed, has an invalid label or `uncertain` value, has a different language or text from its source, has an edited `duplicate_warning`, refers to an unknown file or to an ID that is missing, rejected or not unique, or if the source record already has review data. It never overwrites an existing file and only writes under `data/`.

    What it writes, per source:
    - **196 batch** (annotation file): the record copied unchanged, plus `annotator_1` = `YOUR_ID`, `label_1` = your label (blank if uncertain), `uncertain` = `yes`/`no`.
    - **Pilot** (canonical file, `comment_id,text,language,sentiment` only): the same fields, but the pilot never recorded source category, collection date, source reference, anonymisation or collection method. These stay **blank** (nothing is invented), which blocks approval until you fill them in from the original source. Its source label goes into `notes` as "unverified, not an annotation", as the batch importer does.
    - `notes` starts with `from <file>`, keeps the existing note, and adds the duplicate warning and your `review_notes`.
    - `review_status` stays `pending`. `adjudicator`, `adjudicated_label` and `anonymized` are never set. Nothing is approved, rejected or marked resolved.

    **Duplicates in the working file:** both copies of each of the 8 pairs are in the same file, so `assess()` flags them as duplicate text and blocks approval of **both** until you set one copy's `review_status` to `rejected` by hand.

12. **Approve by hand in a new numbered copy of the newest working file**, never in the original batch file and never in a file that has been frozen. For the current batch, `review_01_transferred.csv` and `review_01_duplicates_resolved.csv` are both frozen: create the copy and follow the order in section 20 (privacy first). For each record you are confident about, after the privacy decision has been applied (section 21) and, for pilot rows, filling in the provenance: `adjudicator` = your ID, `adjudicated_label` = the final label, `review_status` = `approved_single_review`. If the final label differs from `label_1`, add ` | adjudication: <reason>` to the end of `notes`. Keep the existing text: it is the record's provenance. The text the transfer wrote never counts as an explanation, so the record stays blocked until you add your own. Records still uncertain stay `pending` with `uncertain` = `yes`.
13. **Run the readiness audit** (section 17, step 7). By default it does not count single-reviewed records. Use `--include-single-reviewed` to see whether they would be enough, and if you train with them, say so in the evaluation report.

Agreement with the source labels is **not** independent verification: you collected those labels yourself. Treat it only as a consistency check.

## 19. Checking provenance (every record traces to its source)

Every record in a transferred working file starts its `notes` with `from <source file>`. Keep that text: it links the record to its original. Run this check before approving records and again before any export (read-only, prints IDs, counts and file hashes only):

```text
.venv\Scripts\python.exe scripts\check_provenance.py data\annotations\working\review_01_duplicates_resolved.csv data\annotations\twitter_x_196_batch.csv data\datasets\twitter_x_reviews_pilot.csv
```

It confirms that:
- each working record names a source file that was given;
- its `comment_id` occurs exactly once in that file;
- its text and language are identical to the original, byte for byte;
- no non-rejected source record is missing from the working file.

A difference means one of the files was edited by accident. Do not "fix" it by copying text across. Find out which file changed, and restore that file from your backup. It also prints each file's sha256. For the batch and the working file, compare these with `source_sha256` in `artifacts/experiments/m9_single_review_196/training_config.json`.

**Source labels, in short:**
- They are the collector's unverified labels, kept only in `notes` (batch) or `sentiment` (pilot).
- They are left out of the blind worksheet.
- They can be compared only after your review is complete (section 18, step 9).
- No tool ever copies them into `label_1`, `label_2` or `adjudicated_label`.

**Privacy review:** `data/annotations/worksheets/privacy_review_196.csv` has a decision column for each of the 196 batch records, and none is filled in yet. Until each record's personal details are handled and `anonymized` is set in the working file (section 17, step 2), no batch record can be approved. Section 21 explains how to apply the decisions.

If redactions have been applied, add `--redaction-log <log>` to the provenance check. A redacted record then still traces, but only if its source text and its new text hash to exactly what the log recorded. Check each later file of section 20 the same way: give the newest file instead of `review_01_duplicates_resolved.csv`, together with the same two source files.

## 20. The frozen working file and the order of the next steps

`data/annotations/working/review_01_duplicates_resolved.csv` is **frozen historical input**. Never edit it, not for adjudication, privacy changes, provenance or anything else. The same applies to `review_01_transferred.csv`, from which it was made. Its exact sha256 is recorded in, and checked by:
- M9 (`source_sha256` in `artifacts/experiments/m9_single_review_196/training_config.json`);
- M11, which stops if the file changed;
- the M12 model check, which rebuilds the M9 dataset from it;
- the M13-B baseline `data/manifests/dataset_m13b_baseline.json`.

Editing it would break all four and lose the baseline. Every change is made in a **new numbered derivative file** instead. The numbers only need to go up; gaps are fine.

| Step | Who | Input | Output (new file) | Section |
|---|---|---|---|---|
| 0 | — | `review_01_duplicates_resolved.csv` (frozen) | — | — |
| 1 | a person | `worksheets\privacy_review_196.csv` | the same worksheet, decisions filled in | 21 |
| 2 | `privacy_review.py` | frozen file + filled privacy worksheet | `review_03_privacy.csv` + `review_03_privacy_log.csv` | 21 |
| 2b | a person, then `privacy_review.py` | `worksheets\privacy_review_pilot_56.csv` filled in; `review_03_privacy.csv` | `review_03b_privacy_pilot.csv` + its log; then fill the pilot provenance by hand in a numbered copy | 18, 21 |
| 3 | `second_review.py create` | `review_03_privacy.csv` | `worksheets\second_review_01.csv` | 22 |
| 4 | the second annotator | `second_review_01.csv` | the same worksheet, labels filled in | 22 |
| 5 | `second_review.py transfer` | `review_03_privacy.csv` + filled second-review worksheet | `review_04_second_review.csv` | 22 |
| 6 | `second_review.py compare` | `review_04_second_review.csv` | nothing (report only) | 22 |
| 7 | a person (adjudicator) | copy of `review_04_second_review.csv` | `review_05_adjudicated.csv`, edited by hand | 10, 12 |
| 8 | `dataset_manifest.py snapshot` | the newest file | a new manifest under `data\manifests\` | 23 |

**Privacy comes before the second annotator.** The second annotator must never receive text whose privacy review is not complete. `second_review.py create` leaves out every record whose `anonymized` is not `yes` or `not_needed`, and prints how many it withheld. `transfer` refuses such records too. Records marked `exclude`, or still pending, therefore never reach the second annotator. The 56 pilot records are not in `privacy_review_196.csv`. Their own worksheet, `privacy_review_pilot_56.csv`, has the same columns and is blank. They stay withheld until a person records their privacy decisions there (step 2b) and fills in their provenance (source category, collection date, source reference, collection method) from the original source. Nothing is invented: unknown provenance stays blank and keeps the record blocked.

**Hand edits (step 7, and any manual fix) always go into a copy with a new name.** `Copy-Item` would silently replace an existing file, so check first:

```powershell
$old = "data\annotations\working\review_04_second_review.csv"
$new = "data\annotations\working\review_05_adjudicated.csv"
if (Test-Path $new) { "STOP: $new already exists; choose a new number" } else { Copy-Item $old $new }
```

Then edit only `$new`. Run the provenance check (section 19, with `--redaction-log`) and a new snapshot (section 23) after each step.

## 21. Applying privacy decisions

**Input:** the frozen `review_01_duplicates_resolved.csv` and the privacy worksheet `data\annotations\worksheets\privacy_review_196.csv`. **Output:** a new `review_03_privacy.csv` and its log `review_03_privacy_log.csv`. Neither input is changed.

The privacy worksheet has these columns: `comment_id, language, original_text, privacy_review_decision, redacted_text, review_notes`. A person enters each decision:

| `privacy_review_decision` | Meaning | Effect in the new working file |
|---|---|---|
| blank or `pending` | Not decided | Unchanged; stays blocked (`anonymized` stays `no`, or blank) |
| `not_needed` | No personal details | Text unchanged, `anonymized` = `not_needed` |
| `redact` | Personal details replaced | Text = your `redacted_text`, exactly as written; `anonymized` = `yes` |
| `exclude` | Must not be used | Unchanged, stays blocked, note added. Reject it by hand (in a numbered copy) if you wish. |

Nothing is inferred:
- approval or provenance does not mean the text is safe;
- no text is ever redacted automatically or by an AI model.

Run a dry run first, then add `--write` and `--log`:

```text
.venv\Scripts\python.exe scripts\privacy_review.py data\annotations\worksheets\privacy_review_196.csv data\annotations\working\review_01_duplicates_resolved.csv
.venv\Scripts\python.exe scripts\privacy_review.py data\annotations\worksheets\privacy_review_196.csv data\annotations\working\review_01_duplicates_resolved.csv --write data\annotations\working\review_03_privacy.csv --log data\annotations\working\review_03_privacy_log.csv
```

**Refused completely** if the worksheet does not match the working file: duplicate or unknown IDs, or an edited `original_text` or language.

**Left unchanged and blocked, and listed**, if a decision is contradictory or ambiguous:
- an unknown value (for example `approved`);
- `redacted_text` given with a decision other than `redact`;
- `redact` with an empty or unchanged `redacted_text`;
- a record whose `anonymized` is already `yes` or `not_needed`. Earlier decisions are never overwritten. A blank `anonymized` counts as undecided, like `no`.

**The log** has one row per applied decision. It records the worksheet's sha256 and the sha256 of each record's original and new text, never the text. The original text stays in the protected source files.

## 22. Second annotator (independent verification)

**Do this only after section 21.** **Input:** `review_03_privacy.csv`. **Output:** a blind worksheet, then a new `review_04_second_review.csv`. The input is never changed.

Only a **different person** can produce `approved`. The tools check that annotator IDs differ, but they cannot check who actually did the work. Never enter a second ID for work you did yourself.

1. **Create a blind worksheet** from the privacy-reviewed file. It contains `source_file`, `comment_id`, `language`, the exact text and blank `my_label`, `uncertain` and `review_notes` columns. It leaves out `label_1`, `annotator_1`, `notes` (which hold the source labels) and every status. It also leaves out rejected records, records that already have a second review, and records whose privacy review is not complete.

   ```text
   .venv\Scripts\python.exe scripts\second_review.py create data\annotations\worksheets\second_review_01.csv data\annotations\working\review_03_privacy.csv
   ```

2. **The second annotator fills it in** with the labelling guide only. They must not see the working file, the first worksheet or the source files.
3. **Transfer it** into a new file. Run a dry run first (without `--write`), then add `--write`. The transfer refuses everything if any of these is true:
   - a row is incomplete or has an invalid value;
   - an ID is not found exactly once;
   - text, language or `source_file` was edited;
   - a record already has a second review, or its privacy review is not complete;
   - `SECOND_ID` equals any row's `annotator_1` (case-insensitive).

   It sets `annotator_2` and `label_2`, sets `uncertain` to `yes` if the second annotator was unsure (it never clears it), and appends `second review from <worksheet>` to `notes`. Status and adjudication fields are never touched.

   ```text
   .venv\Scripts\python.exe scripts\second_review.py transfer data\annotations\worksheets\second_review_01.csv data\annotations\working\review_03_privacy.csv --annotator SECOND_ID --write data\annotations\working\review_04_second_review.csv
   ```

4. **Compare** (read-only, IDs and labels only). This prints agreement, Cohen's kappa, a label_1 × label_2 table and every disagreement. No disagreement is resolved automatically.

   ```text
   .venv\Scripts\python.exe scripts\second_review.py compare data\annotations\working\review_04_second_review.csv
   ```

   **Schema 3 (evaluation sources, 2026-11-27):**
   - The transfer writes annotator 2's own `uncertain_2` (`yes` or `no`) and never touches `uncertain_1`.
   - `compare` needs `--coordinator COORDINATOR_ID`, an ID that is neither annotator.
   - It refuses while any non-rejected, privacy-cleared record lacks either annotator's response.
   - It prints only the five-category pre-adjudication kappa, the number of records it covers, the incomplete pairs left out and the number needing adjudication. It never prints an ID, a per-record label or the label table.

5. **Adjudicate** each disagreement as in section 10, in a numbered copy (section 20, step 7), never in `review_04_second_review.csv` itself.

## 23. Dataset versions, frozen evaluation set and collection gaps

**Status and collection gaps** (read-only, counts only). This prints each review stage as a separate count, from total records to evaluation-eligible. It also prints language × label counts and what is still to collect. Give it the newest working file.

```text
.venv\Scripts\python.exe scripts\dataset_manifest.py status data\annotations\working\review_01_duplicates_resolved.csv
```

**Dataset version.** `snapshot` writes a new JSON manifest under `data/`, which is never overwritten. It records:
- every file's sha256;
- the stage counts and distributions;
- status, privacy and duplicate counts;
- the provenance check result;
- one entry per record: ID, text sha256, status and source file.

With `--previous` it also records the history and lists every added, removed or changed record. `verify` re-hashes the files and compares the records with the snapshot. Run both from the project folder, because the paths are stored relative to it. The baseline is `data/manifests/dataset_m13b_baseline.json`. For a file made after the privacy step, add `--redaction-log data\annotations\working\review_03_privacy_log.csv`.

```text
.venv\Scripts\python.exe scripts\dataset_manifest.py snapshot WORKING --sources data\annotations\twitter_x_196_batch.csv data\datasets\twitter_x_reviews_pilot.csv --out data\manifests\NEW_NAME.json --previous data\manifests\dataset_m13b_baseline.json
.venv\Scripts\python.exe scripts\dataset_manifest.py verify data\manifests\NEW_NAME.json
```

**Frozen evaluation set.** Eligible records are the ones `export_canonical()` exports: schema 2, `approved` by two independent annotators and passing every check.

- **Disclosure.** Exports, readiness reports, manifests, frozen sets and run records carry a fixed data-use notice: *permission not obtained; used under the project owner's accepted risk for non-commercial education*. It is not a record field and never decides eligibility.
- **Withdrawing a record.** Set its `review_status` to `rejected` in a new numbered copy. Any frozen set containing it then fails `verify --working`.
- **Consumed records.** Every record of every dataset already used in training, validation, evaluation or a scored experiment is permanently excluded. A match by ID, exact text or normalized text refuses the whole input, in any language, status or part. There is no override, and false positives are accepted. Format 1 sets, including `eval_v1_en_01`, are never evaluated again. See the [consumed-record registry](decisions/consumed_registry.md).

- `approved_single_review` records are excluded unless you pass `--include-single-reviewed`. The set is then marked **NON-CANONICAL** in its manifest and in every evaluation report.
- `freeze` uses the readiness audit's blockers. If any remain, it prints them and writes nothing.
- Otherwise it takes the seeded test part of the standard split. It writes `eval_set.csv` and `manifest.json`: the selection rule, seed, source hash, the set's sha256 and per-member hashes of the text and of the normalised text.
- Both files are written and checked in a staging folder next to `--out`, which becomes `--out` in one step only when both are valid. If anything fails, `--out` does not exist and the staging folder (`.NAME.incomplete-…`) is kept for inspection. It is not a frozen set: remove it by hand, then run `freeze` again.

```text
.venv\Scripts\python.exe scripts\eval_set.py freeze WORKING --out data\evaluation\eval_v1
.venv\Scripts\python.exe scripts\eval_set.py verify data\evaluation\eval_v1\manifest.json --working WORKING --train TRAINING.csv
# eval_set.py evaluate is retired: predictions from elsewhere are never scored. Use eval_pipeline.py evaluate.
```

`evaluate` here scores predictions from a model trained elsewhere (for example XLM-R), so it requires that model's training CSV (`--train`) and refuses on any leakage. For TF-IDF, use the pipeline in section 24, which trains the model itself and records provenance.

`verify` fails if any of these is true:
- the file changed;
- a member was added, removed or edited;
- a member is no longer eligible in the current working file;
- a training record shares an ID or normalised text with an evaluation record (**leakage**).

`evaluate` refuses a set that fails verification. Its predictions file has the columns `comment_id,predicted` and must cover every record exactly once. It reports:
- accuracy, macro and weighted F1;
- per-class precision, recall and F1;
- the confusion matrix and per-language metrics;
- per-language × per-class sample counts;
- warnings for every label or language below the minimum sample size.

**Three different things, kept apart:**

| | What it is | Decided by |
|---|---|---|
| **Collection planning guide** | 60 per language × label cell (`TARGET_PER_CELL`): 240 per language and per label. A planning figure for what to collect next, **not a required dataset size** (section 1). | `dataset_manifest.py status` reports the distance to it |
| **Evaluation adequacy** | About 200 eligible per label and 200 per language, so that 30 of each fall in a 15% test split (`MIN_EVAL_PER_LABEL` / `MIN_EVAL_PER_LANGUAGE`). The guide meets both without demanding 200 in every cell. For V1 the language requirement is English only (decision D8, `annotation_readiness.py --policy v1`, the default); `--policy multilingual` keeps all four for the future release. | the readiness audit (`annotation_readiness.py`, and `eval_set.py freeze`, which uses it) |
| **Canonical eligibility** | Which individual records may be used: `approved` by two independent annotators, and passing every check. | `assess()` / `export_canonical()` |

Only the readiness audit decides whether the data is ready. Reaching the guide does not make it ready, and missing the guide does not block a dataset the audit accepts. Natural data will not be balanced: collect more of the scarce cells instead of discarding common ones, and never invent or artificially balance examples.

## 24. The evaluation pipeline (frozen set → training → evaluation)

`scripts/eval_pipeline.py` joins the existing pieces: the dataset manifest (section 23), the frozen evaluation set (section 23) and the two models, TF-IDF (default) and XLM-R (`--model-type xlmr`). It adds no new selection or metric logic. Both models go through exactly the same checks.

**Pipeline readiness is not evaluation readiness.**
- *Pipeline readiness* means the tools work and refuse bad inputs. This is tested with synthetic fixtures only.
- *Evaluation readiness* means a canonical frozen set exists. The only one frozen so far, `eval_v1_en_01`, is consumed and format 1, so check, train, evaluate and compare refuse it. A fresh set is needed before any further evaluation.

**Reviewing the existing records is not enough.** Even if all 252 active records were privacy-cleared, independently reviewed and approved, `freeze` would still refuse with 24 blockers (checked in memory on 2026-11-17, nothing written):
- only 252 records, against the 400 minimum;
- the labels fall short of the roughly 200 each needs: positive 55, negative 117, neutral 58, mixed 22;
- the languages fall short of the roughly 200 each needs: en 101, hi 23, es 84, ru 44;
- the test part would have no Hindi positive, neutral or mixed record, and no Russian mixed one.

So a real evaluation also needs **more collected, reviewed comments**. `dataset_manifest.py status` lists what is still missing per language × label.

### How a set becomes eligible, and the order of steps

1. Records become canonically eligible (two independent annotators, privacy-cleared, every check passed: sections 12, 20–22).
2. The readiness audit has no blockers. Then `eval_set.py freeze` writes the frozen set under `data\evaluation\` (section 23). It is never edited, repaired or regenerated. If the data really changes, freeze a **new** set under a new name.
3. `dataset_manifest.py snapshot` of the working file the set was frozen from (or a later one), with `--eval-manifest`.
4. Run the pipeline. **Training is temporarily blocked because consumed evaluation records cannot yet be reliably excluded. Resolve the consumed-set safeguard before training.** So `train` and `train-validate` refuse and are not listed below. `evaluate` needs a fresh frozen set, which does not exist yet, and a model already trained against it.

```text
.venv\Scripts\python.exe scripts\eval_pipeline.py check    --dataset data\manifests\DATASET.json --eval-set data\evaluation\eval_v1\manifest.json
.venv\Scripts\python.exe scripts\eval_pipeline.py evaluate --dataset data\manifests\DATASET.json --eval-set data\evaluation\eval_v1\manifest.json --model artifacts\evaluations\tfidf_v1 --out artifacts\evaluations\tfidf_v1_eval_1
.venv\Scripts\python.exe scripts\eval_pipeline.py evaluate --dataset data\manifests\DATASET.json --eval-set data\evaluation\eval_v1\manifest.json --model artifacts\evaluations\xlmr_v1 --out artifacts\evaluations\xlmr_v1_eval_1
```

When training is unblocked, both models must train on exactly the same rows: the canonical pool minus the frozen set. XLM-R keeps the M9 settings and takes its best epoch on a seeded, stratified 15 % validation slice *of those rows*, never on the frozen set. It needs the base model `FacebookAI/xlm-roberta-base` in the local Hugging Face cache, because it never downloads anything, and at least 5 GB of free RAM plus page file. Otherwise it refuses. On CPU, M9 and M10 took 20–25 minutes for about 140 training records over 10 epochs. Time grows roughly in proportion to the number of records.

### Which workflows are protected

| Workflow | Status | Use for |
|---|---|---|
| `eval_pipeline.py train`, `train-validate` | **Blocked**: refuse before reading anything | Nothing until the consumed-set safeguard is resolved |
| `eval_pipeline.py check / evaluate` (TF-IDF and XLM-R) | **Protected; refused if the pinned consumed registry is missing or does not match its pin**: manifest, frozen set, leakage, artifact hashes, provenance, no overwriting | All real evaluations and model comparisons |
| `eval_set.py evaluate` (external predictions) | **Retired**: refuses before reading | Nothing |
| `v1_en_improvement.py analyse`, `verify_backend_inference.py`, `run_experiment_xlmr_470.py check` | **Retired**: historical readers, refuse before reading | Nothing |
| `train_baseline.py` | **Blocked**: refuses every run | Nothing until the consumed-set safeguard is resolved |
| `run_experiment_m13.py` | **Retired**: the cross-validation path refuses every run | Nothing |
| `run_xlmr_train_validate.py`, `run_experiment_xlmr_470.py train`, `v1_en_improvement.py experiments / calibrate` | **Blocked**: refuse before reading anything | Nothing until the consumed-set safeguard is resolved |
| `evaluate_baseline.py` | **Retired**: refuses every call | Nothing; use `eval_pipeline.py` |
| `run_experiment_m9.py`, `run_error_analysis_m10.py`, `run_tfidf_investigation_m11.py`, `check_model_artifacts.py` | **Retired**: refuse every run | Nothing; use `eval_pipeline.py`. No fresh independent evaluation set exists yet |

### What every command checks first (and refuses if any fails)

- The frozen set's manifest exists, is valid JSON and is a canonical set. NON-CANONICAL sets are refused here.
- `eval_set.verify` passes: the file is unchanged, the members are unchanged, and every member is still eligible in the dataset's working file.
- The dataset manifest still matches every file and record (`dataset_manifest.py verify`), and its provenance check recorded no problems.

### How training avoids leakage

**Training is temporarily blocked because consumed evaluation records cannot yet be reliably excluded. Resolve the consumed-set safeguard before training.** The steps below describe `train` before the block. They do not reliably exclude consumed evaluation records.

`train` takes the canonical eligible pool (`export_canonical()`, single-reviewed records excluded) and removes every frozen member by `comment_id` **and** by normalised text. It then re-checks the result independently with `eval_set.verify(train=…)` and refuses on any overlap or below 400 records.

The model folder also gets `training_provenance.json`. This holds no text, only:
- the dataset and frozen-set manifest hashes;
- the training IDs and normalised-text hashes;
- the label and language counts;
- the model hash and settings.

### What `evaluate` checks and records

It refuses any of these:
- a model without `training_provenance.json` (for example one made by `train_baseline.py`), because its training data cannot be checked;
- a model trained against a different frozen set;
- any recorded training ID or text hash that is an evaluation member;
- a model file that is missing, changed, or not the one the provenance names. For XLM-R, every saved file (weights, config, tokenizer) is hash-checked, and any extra file is refused.

It writes `evaluation.json` and `predictions.csv` (`comment_id,predicted`, no text). `evaluation.json` records:
- the run ID and time;
- the model hash, settings and training dataset;
- the frozen set and dataset manifest hashes;
- the sample count, the label distribution and the language × label counts;
- the metrics and small-sample warnings;
- the checks that passed;
- the limitations.

### How failures are handled

- Outputs go only into a **new** folder under `artifacts\evaluations\` (Git-ignored); existing ones are never overwritten.
- Files are written in a staging folder and renamed at the end. If anything fails, the output folder does not exist and the `.NAME.incomplete-…` staging folder is kept: remove it by hand and rerun.
- Exit codes: 0 = ok, 1 = refused (the message says what to correct), 2 = unreadable file.

### Limitations

- The XLM-R path is tested only with a tiny randomly initialised model on synthetic records. A real-size fine-tune has not been run through it, because there is no frozen set.
- Leakage checks find identical IDs and normalised text, not paraphrases.
- `evaluate` does not retrain the model to prove the training run reproduces. It verifies the saved model file by hash.
- One evaluation does not select a production model (section 5 of `CLAUDE.md`). Overall metrics say nothing about the mixed breakdown.
- `train_baseline.py` is a blocked earlier development tool that is not connected to the frozen set. `evaluate_baseline.py` is retired and refuses to run.
