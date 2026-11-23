# Record: W5 benchmark run for XLM-R `xlmr_tv_v1_en_01`, and its procedural deviation

**Date:** 2026-11-24. This record was written on that date. It does not backdate any approval or other record.
**Authority:** the project owner's approval of 2026-11-24 to write a separate, dated record of this deviation. An AI
coding assistant wrote this record from that approval and from the evidence listed below. It is not a signature.
**Scope:** the one W5 benchmark run described here, for candidate `xlmr_tv_v1_en_01` only.
**Status:** factual record. It does **not** accept the deviation, pin the result, or create, approve or date P5. It
changes no decision, threshold or method, and authorises no benchmark rerun, evaluation run, model selection or
production use.
**References:** [v1_en_p5_readiness_decisions.md](v1_en_p5_readiness_decisions.md) (W5, P-d, §5);
[v1_en_w5_statistic_decision.md](v1_en_w5_statistic_decision.md) (worst of three, same i3 machine).

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

## 1. The run

| Item | Value |
|---|---|
| Started | 2026-11-23T18:25:32Z (2026-11-23 23:55:32 +0530) |
| Finished | `created_utc` 2026-11-23T18:40:07+00:00 (2026-11-24 00:10:07 +0530) |
| Command | `.venv/Scripts/python.exe scripts/benchmark_w5.py --model-type xlmr --model-dir artifacts/evaluations/xlmr_tv_v1_en_01/model --output artifacts/benchmarks/w5_xlmr_tv_v1_en_01.json --research` |
| Result file | `artifacts/benchmarks/w5_xlmr_tv_v1_en_01.json` (Git-ignored; local copy only) |
| Result SHA-256 | `bd2dea48b2eb0d773e08497ce8fbc4a6c975eb94f1ec7243a46b0e92de7068a2` |
| Machine (`machine.cpu`) | `Intel(R) Core(TM) i3-1005G1 CPU @ 1.20GHz`, 2 physical / 4 logical cores, Windows 11 |
| Method | 3 runs one after another in one invocation, each in a fresh child process; `cpu_only: true`; `cuda_available: false` in every run |
| Input | synthetic English text only, 1,000 texts of 128 tokens (input SHA-256 `d07bddcc…afc6b`); no project, customer or protected data |
| Model | weights SHA-256 `88c61b5e…a990`, the same in all three runs; loaded with `--research` because the candidate has no production provenance |

The run was not repeated. Before it started, the computer had about 1.28 GB of RAM available (85% in use).

## 2. Worst-of-three results against the W5 thresholds

"Worst" is the largest value of each measure across the three runs, as fixed in the W5 statistic decision.

| Measure | Worst of 3 | Threshold | Passes |
|---|---|---|---|
| Single-comment p95 | 296.8 ms | ≤ 500 ms | yes |
| 1,000-comment batch | 219.0 s | ≤ 300 s (5 minutes) | yes |
| Model load | 40.9 s | ≤ 60 s | yes |
| Peak memory | 2,063,675,392 bytes (2.06 GB) | ≤ 2.5 GB | yes |
| Model files | 1,129,315,766 bytes (1.13 GB) | ≤ 1.5 GB | yes |

(1 GB = 10^9 bytes.) The median of the three runs also passes every measure. The benchmark gives no overall verdict.

## 3. Procedural deviation

Readiness §5 puts the W5 run in step 5, after step 4 ("owner review and commit of all code to be pinned"). This
run took place **before step 4 was complete**. The CPU-model check in `scripts/preregistered_route.py`, which enforces
decision 3 of the W5 statistic decision, was committed after the run, in
`846b2eb9d13b2252d8034a43f24f9af33f7167c9` (2026-11-24 00:21:58 +0530). That is about 12 minutes after the run ended.

The owner has **not** formally accepted this deviation.

## 4. Verified mitigating facts (checked 2026-11-24 against Git)

- `scripts/benchmark_w5.py` and everything under `backend/app/` (including the modules the benchmark imports:
  `backend.app.models.loader` and `backend.app.services.annotation`) are identical in `83715a8` (committed 2026-11-23
  22:54:51 +0530, before the run) and in `846b2eb` (HEAD). Between those commits, the only change under `scripts/`
  and `backend/app/` is the 3-line CPU check in `scripts/preregistered_route.py`.
- `scripts/benchmark_w5.py` does not import `scripts/preregistered_route.py`. The CPU check therefore could not
  affect any measurement.
- The result file's `machine.cpu` names the i3-1005G1, so it passes the CPU check now in HEAD. The CPU model does not
  identify the exact laptop. The owner must still confirm that the result came from the project's i3-1005G1 test
  machine.

What was not verified: whether the working tree held uncommitted changes to the imported files during the run.
Their content in Git is unchanged, and the working tree is clean now.

## 5. Current status

- **Not pinned in P5. No P5 exists.** Whether this result can be pinned, given the deviation in §3, is for the owner
  to decide later. The other option is a fresh run after step 4.
- If it is pinned, the pin would be the path and SHA-256 in §1. Editing or losing the local result file breaks that
  pin.
- Running W5 does not authorise the independent evaluation.
