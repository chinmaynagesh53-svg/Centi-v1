# P5 owner decision: uniform quota of 95 per sentiment

- **Decision ID:** `centi_v1_en_independent_01_p5_quota_95_owner_decision_20261129`
- **Date:** 2026-11-29
- **Status:** OWNER APPROVED
- **Authority:** Owner's explicit approval in the project conversation on 2026-11-29.
- **Rule:** P-f in `docs/decisions/v1_en_p5_readiness_decisions.md`.

## Decision

The owner approves a uniform quota of **95 records per sentiment**, for a balanced English evaluation set of **380 records**.

This is a P-f quota decision, made from available collection counts only and before evaluation freeze. It is not based on model predictions, model performance, evaluation accuracy or evaluation results.

## Collection counts supporting the decision

Available approved and adjudicated Apple records across APPLE27 and APPLE28:

| Sentiment | Available approved records |
|---|---:|
| Positive | 153 |
| Negative | 328 |
| Neutral | 95 |
| Mixed | 143 |
| **Total** | **719** |

Neutral is the limiting category, with 95 approved records available. Therefore, 95 per sentiment is the largest uniform quota supported by the present approved collection.

The chosen quota is above P-f's minimum of 60 per label.

## Selection requirements

- Use the existing C1 collection-order selection rule.
- Select exactly 95 records per sentiment.
- Total target: 380 records.
- Preserve existing label definitions, the operational date cutoff, staging order and duplicate-screen rules.
- Do not alter the original preregistration JSON.
- Record this decision's path and SHA-256 in the eventual evaluation manifest.

## Supporting artifact identities

- APPLE27 working file: `data/annotations/working/apple27_working_10_rejected.csv`
  - SHA-256: `7ba71747ea5863aff9e393f8d9960fb8eee0aae310da925af319080b6d50d335`
- APPLE28 working file: `data/annotations/working/apple28_working_01_adjudicated.csv`
  - SHA-256: `70d7631a000e1d3ccbdd3366899f746ce7626e3eb8f634de9f1cedf814fc2acb`
- Combined staging log SHA-256: `e7bfdec1bdf44fcaabd1a48069753beb40361f41e356ceca5158a8bb684aaa76`
- APPLE27 master SHA-256: `36ea4338605aa43c5114588577829c3860bf6f32cfb522940eb7e06649bda86b`
- APPLE28 master SHA-256: `082f5c7b1585ebbf665f6524dd9abecc990ecadff5d6210658082221c586c427`
- Original P5 preregistration SHA-256: `805f4f3a1be97c4b6b0d8df414f8c1d5c659a72b13e4897549db3c15535b5cdb`

## Scope limitation

This decision authorizes the quota of 95 only. It does not itself authorize evaluation freeze, evaluation execution, registry update or publication.

The original preregistration remains unchanged. The separately recorded APPLE28 source-use and staging approvals remain applicable. Before freeze, the owner-approved APPLE28 addition must be reconciled with the P5 readiness decision's declaration that no supplementary set was planned; if a formal protocol-scope amendment is required, it must be recorded separately.

**Owner decision date:** 2026-11-29
