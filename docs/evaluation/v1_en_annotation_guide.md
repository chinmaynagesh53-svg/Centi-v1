# Centi V1 English fresh evaluation: annotation guide (for both independent annotators)

- **Status:** working material for a future set. **No records exist yet.** Nothing has been annotated.
- **Applies to:** the fresh independent English evaluation set (protocol:
  `v1_en_fresh_independent_evaluation_protocol.md`).
- **The label definitions are the project's existing ones.** `docs/dataset_labeling_guide.md` §2–4 is the full
  reference, with its examples. This guide is a short summary plus the rules specific to this evaluation. If the
  two ever seem to differ, the labelling guide wins and the difference is reported to the owner.
- Every record you see is real text under privacy controls. Project data collected so far is used as follows
  (*permission not obtained; used under the project owner's accepted risk for non-commercial
  education*). Each source's usage terms are recorded in its source decision record; that is not a claim of
  permission. Do not copy, share or send any text outside the worksheet, and never paste it into a translation
  tool or AI service.

## 1. Independence rules (read first)

1. **Both annotators label every record** in their worksheet. No record is skipped because it is hard.
2. **Work alone.** Do not discuss records, labels or patterns with the other annotator, the adjudicator or anyone
   else until both of you have submitted.
3. **You never see the other annotator's labels or notes** before you submit, **or any label that came with the
   source**. Your worksheet is blind: it hides every other label, status and note. If you ever see another label,
   including a source label, stop and tell the owner; that record is then reported as compromised.
4. **You never see model predictions or confidence scores** for these records.
5. Once submitted, your labels are **never changed**, by you or anyone else. Disagreements go to the adjudicator.
6. Label the **whole comment, as written.** Do not edit, correct, translate or shorten the text.

## 2. The four labels (one per comment)

| Label | Use when | Key test |
|---|---|---|
| `positive` | favourable opinion, satisfaction, praise, a good experience; **no** meaningful negative opinion | Positive opinion yes, negative no |
| `negative` | unfavourable opinion, dissatisfaction, criticism, a bad experience; **no** meaningful positive opinion | Negative yes, positive no |
| `neutral` | mainly factual, informational, a question or instruction; **no** meaningful opinion either way | Neither |
| `mixed` | the **same** comment has a meaningful positive **and** a meaningful negative opinion | Both |

Ask the two questions from the labelling guide §3: is there a meaningful positive opinion? Is there a meaningful
negative opinion? The answers give the label.

## 3. Mixed versus neutral

- **Mixed needs two opposing opinions.** It never means "a bit of everything" or "I'm not sure".
- **Facts never count as an opinion.** A fact plus one opinion is that opinion's label, not `mixed`.
- **Neutral means no meaningful opinion at all.** A comment with one clear opinion in it is not `neutral`, however
  much factual text surrounds it.
- **Politeness is not praise.** A "thanks" before a complaint does not make the comment mixed.
- **A comment with two opinions that cancel out is still `mixed`,** not `neutral`.

## 4. Hard cases

- **Negation.** Read what the writer means after the negation ("not bad" is a mild positive; "not good" is
  negative). Do not label from a single word.
- **Sarcasm and irony.** Label the intended meaning **only when the comment itself makes the intent clear.** If
  sarcasm is possible but not clear, use `uncertain` (section 5).
- **Several opinions.** Several positives and no negative is `positive`; several negatives and no positive is
  `negative`; at least one meaningful of each is `mixed`. A strong side and a weak side are still `mixed` if the
  weak side is a genuine opinion; if you cannot tell whether it is meaningful, use `uncertain`.
- **Implied evaluation.** A fact that clearly implies a judgement is labelled by that judgement (labelling guide
  §4.4).
- **Not enough context.** If the sentiment depends on something the comment does not contain (a reply to an unseen
  post, an unknown reference), use `uncertain`. Do not guess what the context was.
- **Unreadable, truncated, or not English.** Use `uncertain` and say why in the notes.

## 5. Recording uncertainty

- Your label field accepts exactly one of: `positive`, `negative`, `neutral`, `mixed`, `uncertain`.
- Use `uncertain` when no label can be chosen under this guide. **Never** pick `mixed` or `neutral` as a fall-back.
- Every `uncertain` needs a short note giving the reason category: `context`, `sarcasm`, `weak_side`,
  `unreadable`, `not_english`, or `other: <few words>`.
- You may add a note to any label (for example "leaning positive"), but the note never replaces a label. Notes
  must not quote personal details from the text.
- `uncertain` always goes to adjudication. It is a valid answer, not a failure.

## 6. Where you record labels

You receive a blind worksheet that holds only the record ID, the text and your empty label and notes columns. You
never work in the master file (`docs/evaluation/templates/fresh_v1_en_400_template_v3.csv` and its filled copies);
the coordinator copies your submitted labels into `annotator_1_*` or `annotator_2_*` there. Your annotator
reference is a pseudonymous code assigned by the owner (for example a role code), not your name.
