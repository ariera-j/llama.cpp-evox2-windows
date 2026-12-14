# 2026-12-14 Qwen4 / Qwen3.8 follow-up (48 target runs)

Plans: [Qwen4 38](./qwen4-mh-repeat-abba-reasoning-20261214.psd1), [old IQ3 10 — attended only](./qwen38-iq3-original-mh-supervised-20261214.psd1).
Source: [previous plan](qwen4-qwen38-mh128k-mhh-fmmq-20261213.psd1) and actual 2026-12-13 conditions.json. Previous plan has 60 jobs / 150 expanded runs and requires explicit -MaxRuns 150 for a full run (default 100). No changes to historical plan. FMMQ OFF/ON is not reasoning OFF/ON.

## Conditions

- A: 10 inputs from previous plan, upstream b13171 Vulkan, Unsloth original UD-IQ3_XXS; same MH sampling and ctx. **Attended only**, separate plan. The prior actual 128k summary run with default load_mode=none reached minimum available RAM 0.116 GiB. The repository forbids unattended old IQ3 / UMA96GB / none (BENCHMARK-RULES.md §7); in-run 4 GiB auto-stop is not implemented. mmap/lazy on is an unvalidated alternative, verify on one attended run and stop before crossing the floor. If unavailable or unsafe, postpone A, do not silently revert to none or change UMA. This loader/monitor difference must be recorded.
- B: 128k paper d15-b1, Q6/Q8/Q8/Q6, b1024 ub1024 fa1 fit off temp0.2 top-p0.8 n1024, no MH-specific extra args; RamDetail 250ms. 4 runs.
- C: b13171 ROCm, Q4/Q8/Q6 then Q6/Q8/Q4, four inputs (MH 1025A,1026A; MHH 1112A,1114A), 2 independent rounds =24. Same MH settings as previous Vulkan except fit off and --no-host (prior successful ROCm summary route). Check actual offload/ctx and backend; no experimental MMQ environment.
- D: Q4/Q8 b13171 Vulkan, previous MH settings except reasoning on, n8192, --reasoning-budget 6144; five inputs (C + 1114B), 10 runs. First D00 is full-size representative check, included in 10, not an extra measured run. Check final answer, output schema, actual context and budget. Score only final answer, retain raw thinking and mark truncated/no-final as failure. Source b13171 common/arg.cpp supports --reasoning-budget; actual exe help still needs verification.
- Both plans clear experimental env from yesterday. Keep UMA96GB, P-MODE Performance, cooldown45s, standard resource/ADLX monitoring. No PLE replacement, 512k/1M, MTP/DFlash, downloads, rebuild, or runner edits.
- StopOnError by default; between-run gate checks available RAM >=20GiB, commit growth <=4GiB, GPU dedicated growth <=2GiB, residual processes, Performance at start/end, child lifecycle evidence. These are conservative proposed thresholds; do not bypass on failure. Gate is NOT in-run protection or complete event-log verification. Before unattended C, check representative ROCm runs attended, verify actual 128k allocation and recovery; monitor RAM especially Q6/Q8. Prior Q8 MH peak 30.11 GiB on 31.65 GiB OS RAM, so do not treat prior completion as proof of safe in-run memory. If safety cannot be ensured, keep those conditions attended/defer. Review new serious System/Application events per existing rules. No automatic retries.

## Local configuration (not committed)

Use yesterday's local overlay with two new entries: Builds.TempB13171Rocm and Models.TempQwen38_UnslothOriginal. Exact paths are taken from 2026-12-13 conditions.json; keep local config outside Git. All existing InputKeys are reused.

## Run commands (PowerShell 5.1, repo root)

```powershell
$runner = '.\tools\evox2\benchmark\Invoke-BenchmarkMatrix.ps1'
$cfg = '.\tools\evox2\benchmark\configs'
$plan = Join-Path $cfg 'qwen4-mh-repeat-abba-reasoning-20261214.psd1'
$manual = Join-Path $cfg 'qwen38-iq3-original-mh-supervised-20261214.psd1'
# Set $local to the absolute path of the new local overlay.
& $runner -Plan $plan -LocalConfig $local -MaxRuns 38 -PlanOnly
& $runner -Plan $manual -LocalConfig $local -MaxRuns 10 -PlanOnly
# D00 attended, counts as one of 38:
& $runner -Plan $plan -LocalConfig $local -OnlyJob 'd00*' -MaxRuns 1
# Only if the relevant safety/representative checks are satisfied:
& $runner -Plan $plan -LocalConfig $local -OnlyJob 'b*','c*','d01*','d02*' -MaxRuns 37 -PlanOnly
# The same selection without -PlanOnly starts 37 remaining runs.
# A: select ONE job at a time and stay present; never start all ten unattended.
& $runner -Plan $manual -LocalConfig $local -OnlyJob 'a01-*' -MaxRuns 1 -PlanOnly
```

Check actual paths, EXE --version (13171 / 88405c1af), --help, and all model shards/inputs before launch. Use the original frozen input files. If running a separate representative C job, exclude that job from the remaining selection or count it as extra; do not double-count repeats. Do not use an unbounded automatic retry. No clock-based cutoff is implemented by Matrix. Review results and stop on failure. Plan counts and parameter names statically checked; PowerShell import/PlanOnly and actual GPU runs not tested here.
