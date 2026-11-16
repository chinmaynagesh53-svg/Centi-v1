# Centi V1 — Annotation Workflow

This guide explains how to collect real comments, label them, review the labels and turn the result into Centi's training dataset. It is written for the project owner, so no programming is needed apart from copying the commands shown.

The **label definitions** are in [dataset_labeling_guide.md](dataset_labeling_guide.md). That guide decides what `positive`, `negative`, `neutral` and `mixed` mean. This document only describes the process around it.

## 1. The goal

Collect **60 approved comments for every language and label pair**:

|  | positive | negative | neutral | mixed | Total |
|---|---:|---:|---:|---:|---:|
| English (`en`) | 60 | 60 | 60 | 60 | 240 |
| Hindi (`hi`) | 60 | 60 | 60 | 60 | 240 |
| Spanish (`es`) | 60 | 60 | 60 | 60 | 240 |
| Russian (`ru`) | 60 | 60 | 60 | 60 | 240 |

That makes about **960 comments**. This number is a starting target chosen for this project. Reaching it does **not** prove the dataset is good enough; only the later evaluation results can show that. You will usually have to collect more than 960, because some comments will be rejected and some labels will turn out to be rarer than others (genuine `mixed` comments are often the hardest to find).

## 2. Where the files live

| File | Purpose | Tracked by Git? |
|---|---|---|
| `docs/templates/annotation_template.csv` | Empty template (column names only) | Yes. It must never contain real comments. |
| `data/annotations/annotations.csv` | Your working file with real comments and review notes | **No** (everything in `data/` is ignored) |
| `data/datasets/centi_v1.csv` | The final exported training file | **No** |
| Progress reports | Counts only, no comment text | Keep them in `artifacts/` or `data/` (both ignored) |

To start, copy the template:

```text
mkdir data\annotations
copy docs\templates\annotation_template.csv data\annotations\annotations.csv
```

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
| `source_reference` | Optional. An internal reference that lets *you* find the original again, such as a ticket number or a file name. Never a person's name, e-mail, phone number or profile link. |
| `permission_status` | `granted` (the owner of the text agreed, or it is your organisation's own data and its terms allow this use), `licensed` (it comes with a licence that allows training use), `pending`, `unknown` or `denied`. Required. |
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

**Good sources** are comments you are allowed to use: your organisation's own customer feedback (if its privacy terms allow this use), datasets whose licence allows model training, or comments written for the project by volunteers who agreed to it.

**Do not assume permission.** A comment being publicly visible on a website does **not** mean you may copy it into a training set. Platform terms, copyright and privacy law may forbid it. If you do not know, write `unknown`. Records with `pending`, `unknown` or `denied` permission are never exported for training.

**Personal information.** Before a comment enters the working file, replace names, e-mail addresses, phone numbers, order numbers, addresses and similar details with a placeholder such as `[NAME]`, `[EMAIL]` or `[PHONE]`, and set `anonymized` to `yes`. This is the **only** change ever made to a comment. If a comment cannot be understood without its personal details, leave it out. Do not collect anything about the writer (name, age, location, profile) that the comment itself does not need.

**Variety.** Collect comments from different products, topics, lengths and writing styles. Do not write many near-copies of the same sentence: models score unrealistically well on such data, and the score means nothing. Do not generate comments with AI tools or templates.

**Mixed comments.** Look actively for genuine `mixed` comments in all four languages, including some that also contain a neutral fact (dataset_labeling_guide.md, section 6).

**Not in this milestone:** no website scraping and no downloading of datasets. Collection is done by hand from sources you are allowed to use.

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
3. **Explain in `notes`** whenever the final label is not simply the annotators' answer: when the annotators disagreed, when you overrule two annotators who agreed, or when you overrule the only annotator of a single-reviewed record. Write the reason, not the comment (e.g. "sarcasm: praise is ironic"). Without that note the record is blocked. Your label is never changed back.
4. If it is still unclear after discussion, set `review_status` to `rejected` rather than guessing (labelling guide, section 4.5). Rejected rows stay in the working file as a record, but are never exported.
5. If it is settled, clear `uncertain` (blank or `no`) and set `review_status` to `approved`.

The tools **never** choose a label for you. A record with disagreeing labels and no adjudicated label is blocked, even if someone marked it approved.

## 11. When no second annotator is available

Sometimes only one person can label a comment (for example, nobody else reads Russian). Then:

- Fill in only `annotator_1` and `label_1`, and leave `annotator_2` and `label_2` blank.
- The adjudicator still checks it and fills in `adjudicated_label` and `adjudicator`.
- Set `review_status` to **`approved_single_review`**, never `approved`. The tools refuse `approved` without two different annotators.

Single-reviewed records are counted separately in every progress report, and they are **left out of the export** unless you explicitly ask for them (section 14). Record in the evaluation notes how many single-reviewed records were used, because their labels have not been checked independently. Replace them with double-reviewed records when a second annotator becomes available.

## 12. What makes a record "approved"

A record counts as a training example only if **all** of these are true:

- `review_status` is `approved` (two different annotators) or `approved_single_review`
- `adjudicated_label` and `adjudicator` are filled in, and `notes` explains any disagreement or overruled label (section 10)
- `uncertain` is not `yes`
- `comment_id` is present and unique, the text is not empty and the language is supported
- the text is not a duplicate of another record that has not been rejected (section 13)
- the provenance columns are complete, the date is valid and not in the future, `permission_status` is `granted` or `licensed`, and `anonymized` is not `no`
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
.venv\Scripts\python.exe scripts\evaluate_baseline.py data\datasets\centi_v1.csv artifacts\evaluations\tfidf_logreg_run1 --seed 42
```

Its report says `pipeline_test_only` until the held-out data is large enough. Do not quote numbers from such a report as accuracy.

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
6. Run the progress report again and check the gaps against the 60-per-cell target.
7. When enough is approved, export to a new file, then validate it.
