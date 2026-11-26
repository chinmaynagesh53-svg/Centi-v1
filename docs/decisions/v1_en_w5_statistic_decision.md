# Decision: W5 deciding statistic and benchmark machine

**Date:** 2026-11-23. This record was written on that date. It does not backdate any approval or other record.
**Authority:** the project owner's approval of 2026-11-23 of the W5 choices below, given after the W5 investigation of
the same date. An AI coding assistant wrote this record from that approval. It is not a signature.
**Status:** **APPROVED** owner decisions (2026-11-23). This record creates, approves or dates **no** P5. It authorises
no benchmark run, model load, code change, evaluation run or commit.
**Applies to:** W5 and P-d in [v1_en_p5_readiness_decisions.md](v1_en_p5_readiness_decisions.md) §1, for the fresh
independent English evaluation. That record is not edited; this record fills the choice P-d leaves to P5.

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

## 1. Decisions

| # | Decision |
|---|---|
| 1 | P5 must set `rules.w5_statistic` to `"worst"`. |
| 2 | "Worst" means the maximum of each measure taken independently across all three runs. The five maxima may come from different runs. |
| 3 | All three runs must be taken on the same i3 machine: the project's i3-1005G1 test machine named in P-d. |
| 4 | The five W5 thresholds and the measurement methods are unchanged. |

## 2. How this maps to existing code (as of 2026-11-23)

- `scripts/benchmark_w5.py` `summarise` already computes `worst` as `max` per measure, and records `worst_passes`
  with `<=`.
- `scripts/preregistered_route.py` already accepts `w5_statistic = "worst"` and applies it to all five measures.
- Decision 3 is enforced in code for the CPU model only. `scripts/benchmark_w5.py` takes the three runs one after
  another, in one invocation on the same computer, and records that computer's CPU model (no hostname) in the result's
  `machine` field. Under the owner-approved fix of 2026-11-23, `scripts/preregistered_route.py` refuses a W5 result
  unless that recorded CPU identifies `i3-1005G1`. The CPU model does not identify the exact laptop, so the owner
  still checks that the result came from the project's i3-1005G1 test machine before pinning its SHA-256 in P5.

## 3. What this decision does not do

It does not create P5, run the benchmark, choose a rerun rule, change a threshold or method, or add an entry to
`v1_en_owner_acceptance_proposals.md` §8.
