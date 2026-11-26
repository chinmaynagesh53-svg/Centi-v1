# Record: W5 benchmark reruns at `e08e914` for XLM-R `xlmr_tv_v1_en_01` (one failed, one controlled pass)

**Date:** 2026-11-27. This record was written on that date. It does not backdate any approval or other record.
**Authority:** the project owner's explicit authorization of 2026-11-27, given in the Claude Code session, to document
the W5 evidence. The two reruns were each authorized by the owner on 2026-11-26. An AI coding assistant wrote this
record from that authorization and from the evidence listed below. It is not a signature.
**Scope:** the two W5 benchmark reruns described here, for candidate `xlmr_tv_v1_en_01` only.
**Status:** factual record with a recommendation. It does **not** pin any result, and it does not create, approve,
date or authorize P5. It changes no decision, threshold or method, and authorizes no further benchmark run,
evaluation, model selection or production use.
**References:** [v1_en_w5_benchmark_run_record.md](v1_en_w5_benchmark_run_record.md) (the original run, unchanged by
this record); [v1_en_w5_statistic_decision.md](v1_en_w5_statistic_decision.md) (worst of three, same i3 machine);
[v1_en_p13_close_record.md](v1_en_p13_close_record.md) (commit `e08e914`).

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

## 1. The three W5 results

All three are kept. None replaces another. The result files are Git-ignored local copies; editing or losing one
breaks its hash below.

| # | Result file | SHA-256 | Code | Outcome (worst of three) |
|---|---|---|---|---|
| 1 | `artifacts/benchmarks/w5_xlmr_tv_v1_en_01.json` | `bd2dea48b2eb0d773e08497ce8fbc4a6c975eb94f1ec7243a46b0e92de7068a2` | before `846b2eb` (see the original record §3–§4) | all five pass |
| 2 | `artifacts/benchmarks/w5_xlmr_tv_v1_en_01_20261126_e08e914.json` | `5bf80ad8b6dc098b248231cbe23ee648fe0c7b0128c560395d9c791655893e9b` | `e08e914` | three timing measures fail; memory and model files pass |
| 3 | `artifacts/benchmarks/w5_xlmr_tv_v1_en_01_controlled_e08e914.json` | `a149892bab46eb5e28507d5cf3ad8a0305c7881be432096b1783060dbc73e591` | `e08e914` | all five pass |

Result 1 is described in the original run record and stays historical evidence. This record covers results 2 and 3.

## 2. Common to both reruns

| Item | Value |
|---|---|
| Code | `main` at `e08e914f067cae8b6f3b75ead44ef4ab1a508d6f`, checked with Git before each run, with no uncommitted changes to any `.py` file under `backend/app/` or `scripts/`. For result 3 this was also checked after the run. The result files themselves do not record a commit. |
| Command | `.venv/Scripts/python.exe scripts/benchmark_w5.py --model-type xlmr --model-dir artifacts/evaluations/xlmr_tv_v1_en_01/model --output <result file> --research`, identical to the original run's command except for the output path |
| Settings | unchanged: 3 runs in one invocation, each in a fresh child process; `cpu_only: true`; 3 warm-up and 200 single-comment calls; 1,000-comment batch; p95 by nearest rank |
| Machine (`machine.cpu`) | `Intel(R) Core(TM) i3-1005G1 CPU @ 1.20GHz`, 2 physical / 4 logical cores, Windows 11; `cuda_available: false` in every run |
| Input | synthetic English text only, 1,000 texts of 128 tokens, seed 20261123 (input SHA-256 `d07bddcc…afc6b`, the same as the original run); no project, customer or protected data |
| Model | weights SHA-256 `88c61b5e9e5c2d6bf0313f2da521a19411213f1e0051f200242b52ed5ac6a990` in every run; metadata SHA-256 `8f8ac8cf7abe614dd2aa542a47ee6ffd1b4846f8c489c7cf4727515c107b694c`; loaded with `--research` |

## 3. Result 2: failed rerun

| Item | Value |
|---|---|
| Started | about 2026-11-26 23:35 +0530 |
| Finished | `created_utc` 2026-11-26T18:39:39+00:00 (2026-11-27 00:09:39 +0530), about 34 minutes |

| Measure | Worst of 3 | Median | Threshold | Worst passes |
|---|---|---|---|---|
| Single-comment p95 | 1,326.8 ms | 775.1 ms | ≤ 500 ms | **no** |
| 1,000-comment batch | 467.3 s | 462.9 s | ≤ 300 s | **no** |
| Model load | 107.1 s | 101.4 s | ≤ 60 s | **no** |
| Peak memory | 2,042,753,024 bytes (2.04 GB) | 2.04 GB | ≤ 2.5 GB | yes |
| Model files | 1,129,315,766 bytes (1.13 GB) | 1.13 GB | ≤ 1.5 GB | yes |

**Observed conditions.**

- Before the run: about 1.17 GB of RAM free. Power source, power mode and CPU load were not checked.
- About 7 minutes after the run ended (2026-11-27 00:16 +0530), before the next attempt:
  - on battery (Windows battery status 1) at 28% charge;
  - power mode "Best power efficiency" (`961cc777…`) for both plugged-in and battery use;
  - CPU load 70% with no benchmark running, and Chrome among the busiest processes;
  - 2.23 GB of RAM free.

  These were not observed during the run itself.

## 4. Result 3: controlled passing rerun

| Item | Value |
|---|---|
| Started | 2026-11-27 00:23:28 +0530 |
| Finished | 2026-11-27 00:35:49 +0530 (`created_utc` 2026-11-26T19:05:49+00:00), 12 minutes 21 seconds |
| Before the run | on AC power (battery status 2), 26% charge; power mode "Best performance" (`ded574b5…`); 2.68 GB of 7.75 GB RAM free; CPU load samples 13, 7, 6, 7, 4%; no other process using noticeable CPU (12 idle Chrome processes were still open); CPU temperature not available |
| After the run | on AC power, 35% charge; power mode unchanged; 2.65 GB RAM free; CPU load samples 26, 12, 60, 70, 59% (source not checked) |

| Measure | Worst of 3 | Median | Threshold | Worst passes |
|---|---|---|---|---|
| Single-comment p95 | 265.4 ms | 212.2 ms | ≤ 500 ms | yes |
| 1,000-comment batch | 182.1 s | 181.2 s | ≤ 300 s | yes |
| Model load | 28.3 s | 19.7 s | ≤ 60 s | yes |
| Peak memory | 2,063,077,376 bytes (2.06 GB) | 2.06 GB | ≤ 2.5 GB | yes |
| Model files | 1,129,315,766 bytes (1.13 GB) | 1.13 GB | ≤ 1.5 GB | yes |

Per run (load s / p95 ms / batch s): 28.3 / 265.4 / 168.4; 19.7 / 212.2 / 182.1; 16.7 / 211.8 / 181.2.

## 5. Facts and hypothesis

**Observed facts.** Results 2 and 3 used the same code, command, settings, machine, input and model. Result 2 failed
three timing measures; result 3 passed all five, with every timing measure well inside its threshold. The memory and
model-file measures barely differ between them. The conditions in §3 and §4 differ as recorded there.

**Hypothesis, not proven.** The slowdown in result 2 was probably caused by the machine's state: battery power, the
power-efficiency mode and competing CPU load. Result 3 supports this, but does not prove it. The conditions in §3 were
seen after the run, not during it, and no run isolated any one condition.

## 6. Recommendation (not a decision)

Result 3 is the recommended W5 evidence to pin when P5 is drafted: it was measured against `e08e914`, the code
intended for P5, under controlled and recorded conditions. Results 1 and 2 stay in the evidence history and should be
disclosed alongside it, so that pinning result 3 is not read as choosing only a favourable result.

The owner has not decided this. Which result P5 pins, and P5 itself, remain owner decisions. This record does not
authorize drafting P5, and running W5 does not authorize the independent evaluation.
