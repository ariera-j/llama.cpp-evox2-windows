# Qwen4 Q4 embedded MTP long-context baseline (2026-12-16)

User direction: use embedded MTP only for the next long-context series; keep b13171 unchanged. Vulkan first, ROCm MTP smoke and follow-up separately. Existing OFF 32K–1M series is the historical control. 32K sweep already completed, embedded Max2/3 TG66.49/66.87, OFF45.43; PP992.39/988.54 vs1090.14. One run per condition, not statistically resolved. No new OFF repetitions in this six-run plan to avoid unnecessary long PP costs; repeat matched OFF if timing/identity/environment differs materially or before making causal claims.

## Conditions and order

Same Q4 model and summary inputs as previous b13171 tests: 64K 61800, 128K 126264, 256K 255192, 512K 513048, 1M 1028760 prompt tokens expected. Confirm actual file SHA, prompt count, no truncation, effective ctx, EXE/model identity, GPU offload and P-MODE. f16 KV, b/ub1024, t4, ngl999, ncmoe0, fa1, fit off, cache-ram0, temp0.2/top-p0.8, reasoning off, n1024, jinja/single-turn. DraftPMin0; embedded draft only, no -md. RAM detail250ms, normal/ADLX2s, RAM monitor timeout14400s. No fixed seed to match original summary series. New flag state must be Verified; inspect actual draft context and buffers, including additional KV, not just requested ctx. OFF success does not establish ON memory safety.

| Job | Context | DraftMax | Historical OFF PP | Historical OFF TG |
|---|---:|---:|---:|---:|
| vk-64k-mtp2 | 65536 | 2 | 874.70 | 43.13 |
| vk-128k-mtp2 | 131072 | 2 | 648.14 | 37.98 |
| vk-128k-mtp3 | 131072 | 3 | 648.14 | 37.98 |
| vk-256k-mtp2 | 262144 | 2 | 487.88 | 30.47 |
| vk-512k-mtp2 | 524288 | 2 | 359.27 | 22.13 |
| vk-1m-mtp2 | 1048576 | 2 | 265.81 | 11.87 |

Start 64K then 128K max2/3 then 256K; review before 512K, and review 512K before 1M. Each is a separate attended invocation; do not queue all six or leave the first run of a new long context unattended. Minimum available RAM preflight20GiB, commit growth4GiB/GPU growth2GiB recovery limits, Performance, 45s cooldown configured; safety gate is not an in-run automatic stop. Observe free RAM (4GiB safety floor), commit and GPU memory, process/driver errors, monitor health, P-MODE, recovery and new severe Windows events. Stop on anomalies; no automatic retry. Do not change UMA, KV type, offload or input to force a run to pass.

## Commands

Use existing manual worktree with verified ADLX executable, existing local overlay (the operator's actual path). No rebuild or source flags required.

```powershell
$runner = '.\tools\evox2\benchmark\Invoke-BenchmarkMatrix.ps1'
$plan = '.\tools\evox2\benchmark\configs\qwen4-q4-embedded-mtp-long-context-20261216.psd1'
$local = 'C:\Users\ai\AppData\Local\Temp\evox2-local-qwen4-20261215.psd1'
& $runner -Plan $plan -LocalConfig $local -PlanOnly -MaxRuns 6

# Run individually, reviewing each before the next:
& $runner -Plan $plan -LocalConfig $local -OnlyJob 'vk-64k-mtp2' -MaxRuns 1
& $runner -Plan $plan -LocalConfig $local -OnlyJob 'vk-128k-mtp2' -MaxRuns 1
& $runner -Plan $plan -LocalConfig $local -OnlyJob 'vk-128k-mtp3' -MaxRuns 1
& $runner -Plan $plan -LocalConfig $local -OnlyJob 'vk-256k-mtp2' -MaxRuns 1
& $runner -Plan $plan -LocalConfig $local -OnlyJob 'vk-512k-mtp2' -MaxRuns 1
& $runner -Plan $plan -LocalConfig $local -OnlyJob 'vk-1m-mtp2' -MaxRuns 1
```

Collect PP/TG and actual times, total duration/length, accepted/generated and position rates, mean len, draft duration/calls, target/draft buffers, RAM/commit/ADLX peaks/recovery and summary quality. Compute fixed-output-length break-even per context (PP extra time divided by per-token TG saving if positive); do not extrapolate 32K acceptance or speed to 1M. Distinguish historical cross-run comparisons from controlled A/B. PlanOnly and inference pending. No source or monitor changes.
