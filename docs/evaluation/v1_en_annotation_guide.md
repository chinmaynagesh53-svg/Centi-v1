# Centi V1 English fresh evaluation: annotation guide (for both independent annotators)

- **Status:** working material for a future set. **No records exist yet.** Nothing has been annotated.
- **Applies to:** the fresh independent English evaluation set (protocol:
  `v1_en_fresh_independent_evaluation_protocol.md`).
- **The label definitions are the project's existing ones.** `docs/dataset_labeling_guide.md` §2–4 is the full
  reference, with its examples. This guide is a short summary plus the rules specific to this evaluation. If the
  two ever seem to differ, the labelling guide wins and the difference is reported to the owner.
- Every record you see is real text under privacy controls. Project data collected so far is used as follows
  (*permission not obtained; used under the project owner's accepted risk for non-commercial
  education*). Any usage terms noted in a source decision record are provenance only, not a claim of
  permission and not an eligibility condition. Do not copy, share or send any text outside the worksheet, and never paste it into a translation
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

- Each worksheet row takes exactly one answer: either one of `positive`, `negative`, `neutral`, `mixed` in
  `my_label` with `uncertain` set to `no`, or `my_label` left empty with `uncertain` set to `yes`. The transfer tool
  refuses anything else. In this guide, "use `uncertain`" means the second form.
- Use `uncertain` when no label can be chosen under this guide. **Never** pick `mixed` or `neutral` as a fall-back.
- Every `uncertain` needs a short note giving the reason category: `context`, `sarcasm`, `weak_side`,
  `unreadable`, `not_english`, or `other: <few words>`.
- You may add a note to any label (for example "leaning positive"), but the note never replaces a label. Notes
  must not quote personal details from the text.
- `uncertain` always goes to adjudication. It is a valid answer, not a failure.
- Your answer is stored as given and never changed. Your uncertainty is kept apart from the other annotator's and the
  adjudicator's (`uncertain_1`, `uncertain_2`, `uncertain_adj` in the working file). The agreement measure (Cohen's
  kappa) treats `uncertain` as a fifth category. It is computed from the two annotators' original answers, before
  adjudication and before records are selected. An adjudicator's uncertainty never changes your answer or that
  measure; a record the adjudicator is also uncertain about is rejected.

## 6. Where you record labels

You receive a blind worksheet that holds only the record ID, the text and your empty label and notes columns. The
coordinator transfers your submitted worksheet with the tools into the schema 3 working file. **That working file is
the sole authoritative record of annotation decisions.** You never work in the master file
(`docs/evaluation/templates/fresh_v1_en_400_template_v3.csv` and its filled copies), and nobody copies labels into it:
its review columns 16–27 (`annotator_1_ref` to `final_gold_label`) stay blank, with no back-fill or
synchronisation, and the freeze refuses a master in which any of them holds a value. Your annotator reference is a
pseudonymous code assigned by the owner (for example a role code), not your name.

*Revised 2026-11-27 (owner decision, Option A).* An earlier version of this section said that the coordinator copies
labels into `annotator_1_*` or `annotator_2_*` in the master file. That no longer applies; see
`docs/decisions/centi_v1_en_independent_01_p5_companion_record.md` §8.

## 7. Sentence-type tag (neutral records only)

You may be asked to give a second, separate tag to neutral records. It never changes the sentiment label.

- **When:** only for neutral records that are in the frozen set, and only after the record's sentiment label is
  final. Never while you are labelling.
- **Choose exactly one:**
  - `factual_statement`: states information without expressing sentiment, asking a question, or requesting action.
  - `question`: primarily seeks information or clarification.
  - `request`: primarily asks someone to perform an action. "Can you send me the address?" is a request, not a
    question, because its main purpose is to ask for an action.
  - `other_neutral`: a neutral comment that does not fit the other three.
- **Second reviewer:** the other blind sentiment annotator tags every record independently, on a blind sheet that
  shows only the record ID, the text and your empty tag column. You must not see the primary annotator's tag or any
  model prediction. The two tags are compared only after both are submitted; the owner resolves any disagreement.
- **Where it goes:** the coordinator copies tags into the sidecar
  `docs/evaluation/templates/fresh_v1_en_400_sentence_type_sidecar_v1.csv` (filled copies stay under `data/`), never
  into the master file.
- Tags never influence which records are in the set, any relabelling, or the adjudication of sentiment. They are
  reported descriptively only.
