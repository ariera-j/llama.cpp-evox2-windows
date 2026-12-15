# Qwen4 Q4 512K / 1M, 2026-12-15

[Matrix plan](qwen4-q4-long-context-512k-1m-20261215.psd1). Four target runs, **one attended run at a time**, Vulkan first. ROCm is optional follow-up, not a prerequisite for Vulkan. No MTP, PLE replacement, build or runner modification.

Reference actual 256K conditions: Vulkan run 20261213-015402-455-cli-vulkan-b13171-ctx262144-1fbdb623031a; ROCm Q4 successful 2026-12-13 no-host series. Same Q4 UD-Q4_K_XL, upstream b13171 88405c1af, UMA96GB, Performance, b/ub1024, t4, ngl999, ncmoe0, f16 KV, fa1, fit off, cache-ram0, temp0.2, top-p0.8, reasoning off, jinja, single-turn, spec none, n1024. ROCm uses --no-host, Vulkan does not. No explicit seed (as previous summary runs). Ordinary monitoring 2s/ADLX2000ms retained; extra RAM detail 250ms (14400s sampler timeout, not inference timeout) is a diagnostic difference from the 256K baseline. Do not combine results as if monitor overhead were measured equal.

Input identity verified against original d31-b1 template reconstruction and the newly supplied D63/D127 files:

| Key | Context | File | Bytes | SHA-256 | Estimated prompt tokens |
|---|---:|---|---:|---|---:|
| 512k | 524288 | nlp-survey-ch3-d63-b1.txt | 2536307 | 36ce9471047a101dfb16c5619d548bddd37255f9d2d0692529d590abce2532d0 | 513048 |
| 1m | 1048576 | nlp-survey-ch3-d127-b1.txt | 5086451 | f30b7a041a3a6072ed3b1dae879057627083538b0932978f26f76d0567f441ee | 1028760 |

Inputs and local settings stay outside public Git. Add keys 512k and 1m to the previous local overlay, pointing to existing generated files. Verify local hashes before execution. No prompt corpus is committed.

From repo root:
```powershell
$runner = '.\tools\evox2\benchmark\Invoke-BenchmarkMatrix.ps1'
$plan = '.\tools\evox2\benchmark\configs\qwen4-q4-long-context-512k-1m-20261215.psd1'
# $local = absolute path of updated local overlay
& $runner -Plan $plan -LocalConfig $local -MaxRuns 4 -PlanOnly
& $runner -Plan $plan -LocalConfig $local -OnlyJob 'vk-512k' -MaxRuns 1
# Only after inspecting the result and recovery:
& $runner -Plan $plan -LocalConfig $local -OnlyJob 'vk-1m' -MaxRuns 1
# Optional ROCm, similarly separate:
# & $runner -Plan $plan -LocalConfig $local -OnlyJob 'rocm-512k' -MaxRuns 1
# & $runner -Plan $plan -LocalConfig $local -OnlyJob 'rocm-1m' -MaxRuns 1
```

Before each run confirm executable version, exact model shards, SHA-256 of input, GPU/UMA, P-MODE, idle processes, available RAM (prefer >=25 GiB, gate minimum 20 GiB), comparable starting temperature, and event baseline. During first runs stay present, monitor RAM/commit/GPU/temperature, stop on approach to 4 GiB available RAM, serious GPU/driver events or abnormal progress. No automatic in-run stop in current matrix. Do not infer actual memory feasibility from simple KV estimates. Confirm full context, all 42/42 layers offloaded (MTP off), actual input token count, no truncation/context shift, complete answer, PP/TG, detailed RAM, ADLX, lifecycle and recovery, new System/Application events before next run. SafetyGate checks between runs (not event log or in-run safety); separate invocations have separate baselines, manually compare to pre-run baseline. No retries, settings changes, or automatic fallback. If 512K fails, hold 1M for diagnosis. If detailed monitoring unavailable, hold and inspect. Exact Windows PlanOnly and actual GPU execution not tested here.

