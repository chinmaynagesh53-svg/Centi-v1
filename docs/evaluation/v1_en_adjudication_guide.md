# Centi V1 English fresh evaluation: adjudication guide

- **Status:** working material for a future set. **No records exist yet.** Nothing has been annotated or
  adjudicated.
- **Who:** a **third person**, different from both annotators (normally the owner; arranged by the owner). The
  adjudicator is identified by a pseudonymous reference code, not by name.
- **Label rules:** `docs/dataset_labeling_guide.md` §2–4 and `v1_en_annotation_guide.md`. Adjudication applies
  those rules; it does not create new ones.

## 1. When adjudication happens

- Only **after both annotators have submitted** every record. Never during annotation.
- `adjudication_required = yes` when the two labels differ, or when either label is `uncertain`.
- When both annotators chose the same real label, the adjudicator **confirms** the agreement (existing practice:
  `adjudication.py --agreements`) and records `adjudication_reason = agreement confirmed`. `adjudicator_label` stays
  empty. If the adjudicator believes an agreed label is wrong under the guide, they record that as an
  adjudication with a reason; the agreement statistics are not changed.

## 2. Rules

1. **Preserve both original annotations.** `annotator_1_label`, `annotator_1_notes`, `annotator_2_label` and
   `annotator_2_notes` are **never overwritten, edited or deleted**, including when they are wrong.
2. **Record your decision in your own columns only:** `adjudicator_label` and `adjudication_reason`.
3. `adjudicator_label` is one of `positive`, `negative`, `neutral`, `mixed`, or `unresolvable`.
4. **Every adjudication needs a reason** (`adjudication: <reason>` in the existing tools). Name the guide rule
   applied, for example "politeness is not praise (labelling guide §3)" or "fact implies evaluation (§4.4)". Do not
   quote personal details.
5. **`unresolvable`** means no label can be decided under the guide (for example missing context). The record is
   excluded with `exclusion_reason = unresolvable`. Its count and reason category are reported; it is never hidden.
6. **Difficulty is never a reason to exclude.** A hard record with a decidable label stays in the set.
7. **You never see model predictions** or confidence scores, and no model has been run on these records. **You
   never see any label that came with the source** (`source_sentiment_label`), and it is never evidence for a
   decision. If you see one, stop and tell the owner; that record is then reported as compromised.
8. Work from the blind adjudication worksheet; do not discuss individual records with the annotators until
   adjudication is complete.

## 3. Final gold label

- `final_gold_label` = the agreed label (agreements), or `adjudicator_label` (adjudicated records).
- Records with `unresolvable` have no gold label and are not members of the set.
- Only records with two independent annotations **and** adjudicator confirmation or decision can become `included`.

## 4. What is reported, and kept separate

| Report | Computed from | Never computed from |
|---|---|---|
| Pre-adjudication agreement rate, Cohen's kappa, label × label table | `annotator_1_label` and `annotator_2_label` only | the adjudicated labels |
| Number of records adjudicated, by disagreement type | `adjudication_required`, both annotator labels | — |
| Final label distribution and quotas | `final_gold_label` of `included` records | — |
| Excluded records, by reason | `inclusion_status`, `exclusion_reason` | — |

`pre_adjudication_agreement` is filled when both annotations are copied in, **before** adjudication starts, and is
never changed afterwards. Agreement figures are always presented as pre-adjudication figures, never as the
accuracy of the final labels.
