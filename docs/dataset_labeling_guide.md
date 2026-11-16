# Centi V1 — Dataset Labeling Guide

This guide defines how annotators assign the **overall sentiment** of a comment in Centi V1 datasets. Its purpose is consistency: two annotators reading the same comment should choose the same label. The collection, review and export process is described in [annotation_workflow.md](annotation_workflow.md).

## 1. Dataset format

Every dataset is a UTF-8 CSV with exactly these columns:

```text
comment_id,text,language,sentiment
```

| Column | Rule |
|---|---|
| `comment_id` | Unique, non-empty identifier. Never reused, never changed after labeling. |
| `text` | The complete original comment, exactly as written. Do not translate, correct spelling, trim content, or paraphrase. |
| `language` | One of `en`, `hi`, `es`, `ru`. |
| `sentiment` | One of `positive`, `negative`, `neutral`, `mixed` (lowercase). |

Validate every dataset before use:

```text
.venv\Scripts\python.exe scripts\validate_dataset.py path\to\dataset.csv
```

## 2. The four overall labels

Each comment receives **exactly one** label for the **complete comment**. The labels are mutually exclusive. Never split one comment into several records.

### `positive`

The comment expresses a favourable opinion, satisfaction, appreciation, or a positive experience, and no meaningful negative opinion.

- "The headphones are comfortable and the sound is crystal clear." → `positive`
- "Delivered on Monday, and the quality is fantastic." → `positive` (a fact plus a positive opinion)

### `negative`

The comment expresses an unfavourable opinion, dissatisfaction, criticism, or a negative experience, and no meaningful positive opinion.

- "The app keeps crashing every time I open settings." → `negative`
- "I ordered the large size. It fell apart after one wash." → `negative` (a fact plus a negative opinion)

### `neutral`

The comment is primarily factual or informational, or it expresses no meaningful positive or negative opinion.

- "The package includes a charger and a USB cable." → `neutral`
- "Does this model come in black?" → `neutral` (a question with no opinion)
- "I received the order yesterday." → `neutral`

### `mixed`

The **same comment** contains **meaningful positive AND meaningful negative opinions**.

- "The camera takes great photos, but the battery barely lasts half a day." → `mixed`
- "The room was clean, the staff were rude, and check-in was at 2 pm." → `mixed` (the factual part does not change this)

## 3. Deciding whether a comment is `mixed`

Ask two questions:

1. Is there a meaningful **positive opinion** in the comment?
2. Is there a meaningful **negative opinion** in the comment?

| Positive opinion? | Negative opinion? | Label |
|---|---|---|
| Yes | Yes | `mixed` |
| Yes | No | `positive` |
| No | Yes | `negative` |
| No | No | `neutral` |

Facts and neutral statements never count as an opinion for this decision.

- **Neutral + positive is not mixed.** "It arrived on Friday and works perfectly." → `positive`
- **Neutral + negative is not mixed.** "It arrived on Friday and was broken." → `negative`

"Meaningful" means the opinion is a genuine evaluation the writer holds, not a filler word or a passing politeness:

- "Thanks, but the item never arrived and nobody replied." → `negative` ("Thanks" is politeness, not praise.)
- "Not bad." → `positive` (one mild opinion, not two opposing ones)
- "Good price, terrible quality." → `mixed`

When one side is clearly stated and the other is weak or hedged, label by what the writer actually expresses. If you cannot decide whether the weaker side is meaningful, follow the rule in section 4.5.

## 4. Special cases

### 4.1 Sarcasm and irony

Label the **intended** meaning, not the literal words.

- "Great, it broke on day two. Exactly what I wanted." → `negative`

Only treat a comment as sarcastic when the context makes the intent clear. If you are unsure whether it is sarcastic, flag the comment for review (section 4.5) instead of guessing.

### 4.2 Ambiguous opinions

- Hedged statements ("I guess it's okay") count as a weak opinion in that direction.
- A comment that could reasonably be read two ways should be flagged for review, not forced into a label.
- Do not use `mixed` as a fallback for "I'm not sure". `mixed` means both opinions are present, not that the annotator is uncertain.

### 4.3 Multilingual and code-mixed comments

- Keep the original text and script exactly as written. Never translate the `text` field.
- Set `language` to the **dominant** language of the comment.
- Code-mixed comments (for example Hindi written with English words, or Hinglish in Latin script) use the dominant language's code. Hindi in Latin script (romanized Hindi) uses `hi`.
- Apply the same sentiment rules in every language. Judge sentiment in the original language. Do not label from a machine translation.
- Comments in unsupported languages are not included in the dataset.

### 4.4 Factual statements

- Pure facts, questions, and instructions are `neutral`.
- A fact that clearly implies an evaluation is labeled by that evaluation: "It stopped working after two days." → `negative`.
- A fact with no implied evaluation stays `neutral`: "It was delivered after two days." → `neutral`.

### 4.5 When to flag instead of label

Flag a comment for review (do not add it to the dataset until it is resolved) when:

- the sentiment depends on context the comment does not contain,
- sarcasm is possible but not clear,
- two annotators disagree after discussion,
- the text is unreadable, truncated, or not in a supported language.

### 4.6 Duplicate records

- Each comment appears **once**. Do not add the same comment twice, even with a different ID.
- Two texts that differ only in capitalisation, spacing or invisible differences in how accented or Hindi characters are stored (Unicode form) are duplicates. The validator flags them. Texts that differ by even one word or punctuation mark are not duplicates.
- If a true duplicate is found, keep one record and remove the other. Never keep two copies with different labels.
- Each `comment_id` is unique and permanent.

### 4.7 Privacy

- Never put real customer data into shared or committed datasets.
- Do not send real customer comments to external services (including translation tools or AI APIs) to help with labeling.
- Synthetic examples must be original and must not copy real reviews.

## 5. Mixed-sentiment breakdown (separate capability)

The breakdown is **not** an overall label and **not** part of the four-class dataset. It is a separate processing step that runs after overall classification.

Rules:

1. Only comments whose overall sentiment is `mixed` receive a breakdown. Comments labeled `positive`, `negative`, or `neutral` never do.
2. Extract the **exact original** positive and negative text portions from the comment.
3. Include a neutral portion **only when a genuinely neutral statement is present**. Do not force one into every breakdown.
4. Each extracted portion gets its own label: `positive`, `negative`, or `neutral`. Never `mixed`.
5. Preserve the complete original comment and its `comment_id`. Extracted portions are not new records.
6. Do not rewrite, summarise, translate, or invent statements. Every portion must be text that appears in the original.
7. If the extraction is uncertain, incomplete, or ambiguous, flag it rather than inventing text.

Example:

Original comment (`comment_id` = `example_001`):

> "The product looks beautiful, delivery was delayed, and the package arrived yesterday."

| Portion (exact text) | Portion label |
|---|---|
| The product looks beautiful | `positive` |
| delivery was delayed | `negative` |
| the package arrived yesterday | `neutral` |

The overall label of this comment stays `mixed`. The breakdown is evaluated separately from the four-class classifier (extraction accuracy, portion-label accuracy, coverage).

## 6. Dataset composition requirements

- All four labels must be adequately represented. The validator warns about imbalance.
- The validator's warning thresholds are **configurable heuristics, not universal training requirements**. They are set at the top of `scripts/validate_dataset.py` and only produce warnings, never failures:
  - `IMBALANCE_RATIO = 0.5`: warn when the smallest label has fewer than half the records of the largest.
  - `MIN_TRAINING_ROWS = 400`: warn that a smaller file looks like a smoke-test set. How much data a model actually needs depends on the model, the languages, and how hard the examples are, and must be judged from evaluation results.
- All four languages must be included, with all four labels present in each language.
- Mixed examples must vary: positive + negative only, positive + negative + neutral, different sentence structures and writing styles, and every supported language.
- `data/samples/smoke_test.csv` (16 rows) is a **smoke-test file only**. It is far too small for training, validation, or performance evaluation and must never be used for them.
