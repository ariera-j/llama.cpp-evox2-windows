# Qwen4 Q4 Vulkan 32K speculative decoding sweep (2026-12-16)

Plan: [qwen4-q4-speculative-sweep-32k-20261216.psd1](qwen4-q4-speculative-sweep-32k-20261216.psd1). First-pass exploratory comparison, 16 runs (1 OFF, 12 MTP, 3 DFlash2); one run per condition, not a statistical ranking. 8K allocation smoke and five-log replay passed; full-prompt speculative execution is a new workload. Main wrapper adoption is separate from acceptance of a speculative mode for regular use.

## Conditions

b13171 / 88405c1af, Q4 UD-Q4_K_XL, Vulkan, UMA96GB Performance, ctx32768, existing Inputs.32k (nlp-survey-ch3-d3-b1.txt, SHA-256 1709ebfd6f2e005d94af03fe7029e8d4d87f66ba1a22a226d9f63da6a003b601, previous input29568 tokens), b/ub1024, t4, ngl999, ncmoe0, f16 KV, fa1, fit off, temp0.2/top-p0.8, reasoning off, cache-ram0, n1024, jinja, single-turn. No explicit seed, matching prior summary tests; generation length can vary. DraftPMin=0 for all enabled modes; draft GPU layers/cache flags follow the wrapper. 2s resource and ADLX, 250ms RAM detail. Fresh OFF measured with same monitoring. Only SpecType, DraftSource/model, DraftMax change. No PLE swap, no backend change, no MTP+ DFlash2 combined. External paths match operator's known files. Record model identity and draft metadata; download dates alone do not establish identical weights/revision.

| Mode | DraftMax |
|---|---|
| OFF | n/a |
| Embedded MTP | 1, 2, 3, 4 |
| External MTP BF16 | 1, 2, 3, 4 |
| External MTP Q8 | 1, 2, 3, 4 |
| External DFlash2 Q8 | 2, 4, 8 |

Order: off, embedded-2, external-bf16-2, external-q8-2, dflash2-4, then remaining 11 as listed by PlanOnly. Start each of first five separately, verify actual full input, effective context, 42/42 target offload where applicable (MTP may add layer), correct observed mode, complete output, timing/counters, resource recovery, event baseline. Confirm expected GPU placement and actual draft context/buffers from logs. Stop on failure or anomalous speed, missing evidence, unsafe RAM/commit/temperature or recovery. No automatic retry. Existing safety floor 4GiB; safety gate between runs only, not a live kill switch. The remaining 11 should also be supervised, especially new DraftMax values.

## Commands

Use a clean checkout of main, or the reviewed worktree at the adopted commit. Preserve other worktrees. Verify the ADLX monitor exists at the normal path (fresh worktree requires a verified copy or an explicit AdlxMonitorExe). The existing local overlay is the one the operator just used.

```powershell
$runner = '.\tools\evox2\benchmark\Invoke-BenchmarkMatrix.ps1'
$plan = '.\tools\evox2\benchmark\configs\qwen4-q4-speculative-sweep-32k-20261216.psd1'
$local = 'C:\Users\ai\AppData\Local\Temp\evox2-local-qwen4-20261215.psd1'
& $runner -Plan $plan -LocalConfig $local -PlanOnly -MaxRuns 16

# Execute individually, only after verifying previous run and recovery:
& $runner -Plan $plan -LocalConfig $local -OnlyJob 'off' -MaxRuns 1
& $runner -Plan $plan -LocalConfig $local -OnlyJob 'embedded-2' -MaxRuns 1
& $runner -Plan $plan -LocalConfig $local -OnlyJob 'external-bf16-2' -MaxRuns 1
& $runner -Plan $plan -LocalConfig $local -OnlyJob 'external-q8-2' -MaxRuns 1
& $runner -Plan $plan -LocalConfig $local -OnlyJob 'dflash2-4' -MaxRuns 1

# Remaining 11 (inspect PlanOnly; select one job at a time or supervised batch
# only after representative conditions are reviewed):
$remaining = @('embedded-1','embedded-3','embedded-4','external-bf16-1','external-bf16-3','external-bf16-4','external-q8-1','external-q8-3','external-q8-4','dflash2-2','dflash2-8')
& $runner -Plan $plan -LocalConfig $local -OnlyJob $remaining -MaxRuns 11 -PlanOnly
# & $runner -Plan $plan -LocalConfig $local -OnlyJob $remaining -MaxRuns 11
```

Use result.json, conditions.json, summary.csv and stderr with full timing/counter evidence, plus RAM detail and ADLX. Compare PP, TG, total elapsed, actual generated tokens, accepted/generated counts and acceptance, mean draft length if emitted, PP overhead vs OFF, GPU model/KV/compute, peak RAM/commit and recovery, qualitative summary fidelity/language. No inference about speed from 8K allocation-only smoke. Total elapsed comparisons confounded by output length; report PP/TG separately and optionally fixed-length test later. Matrix comparison workload strata separate differing generated lengths and speculative modes, so do not expect automated paired deltas across these modes. Use raw per-run results. Repeat promising settings and OFF with controlled order/seeds before long-context extrapolation; 64K–1M and ROCm remain separate planned phases. No actual 32K execution or PlanOnly verification performed in ChatGPT.
