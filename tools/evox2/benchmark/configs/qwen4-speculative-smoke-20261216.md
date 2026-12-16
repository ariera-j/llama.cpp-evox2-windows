# Speculative CLI wrapper extension (2026-12-16)

Status: **candidate / Windows and GPU validation pending**. Base main dd47db22e4099912fdd2529198e8ebc190285a46. Only benchmark tools, tests and a smoke plan. No llama.cpp implementation, build, monitor lifecycle, safety thresholds, model files, or existing plans changed. No upstream PR.

## Design

- Existing OFF and `-Mtp -DraftModel/-DraftModelKey` arguments and schema-1 condition fingerprint contents remain unchanged for the same effective inputs/environment. `-Mtp` without an external model remains an error. Explicit `-SpecType draft-mtp` without a draft selects embedded MTP; with a draft selects external MTP. `-SpecType draft-dflash2` requires an external draft and retains legacy MTP=false. New modes add discriminators to the condition fingerprint. Explicit external MTP and its legacy spelling are equivalent for hashing.
- Exactly one wrapper-controlled --spec-type. Managed speculative options in ExtraArgs and inherited model/type environment overrides are rejected instead of silently overriding conditions. Use the dedicated parameters; do not reuse the previous ExtraArgs workaround.
- Target and draft architecture/type/size are parsed separately from stderr, splitting at the draft-load marker and taking the first target metadata/context. No extra full model hash or inference. Unrecognized/missing draft metadata stays null. Preserve existing timing extraction and output fingerprint.
- SpecType/DraftSource/DraftMax/DraftPMin and SpeculativeEnabled in preview/conditions/result; appended summary and matrix columns (old columns retain order). Observed type/source/initialization and evidence status in result and summary. Missing observation is not inferred as OFF. Contradictory evidence fails; explicit enabled modes require matching evidence, otherwise CHECK_SPECULATIVE_EVIDENCE. Legacy MTP with absent evidence remains Unverified, not a new hard failure, to support older binaries. Zero accepted tokens is valid.
- Matrix comparison separates embedded/DFlash2 workload shapes from legacy OFF/external MTP. Existing safety rules and monitoring remain intact. The new evidence parser targets b13171 log messages; other builds may need additional validation.

## Local checks (no inference)

Use a clean repo and a separate worktree (do not change the existing HIP worktrees).

```powershell
git fetch origin experiment/benchmark-speculative-20261216
git worktree add --detach C:\llama-build\benchmark-spec-20261216 origin/experiment/benchmark-speculative-20261216
Set-Location C:\llama-build\benchmark-spec-20261216
git rev-parse HEAD
& .\tools\evox2\benchmark\tests\Test-SpeculativeCli.ps1
& .\tools\evox2\benchmark\tests\Test-MatrixComparison.ps1
# Optional: replay the supplied three-run ZIP on the local machine.
# & .\tools\evox2\benchmark\tests\Test-SpeculativeCli.ps1 -LogZip 'C:\path\20261216-110255-057-cli-vulkan-b13171-ctx8192-5e05405e2c3b.zip'
```

No PowerShell runtime available in ChatGPT's working container; test execution and exact legacy ConditionId equality still need Windows verification. The three supplied stderr logs were inspected independently: Q4 target 33.74 GiB, external BF16 3.49 GiB / Q8 1.86 GiB, embedded/external markers and initialization, zero accepted of two generated. DFlash2 evidence fixture is synthetic, not a measured result. Do not use any synthetic fixture as performance evidence.

## Manual smoke (Vulkan 8K, Q4)

Run the following definitions once, then **each command separately** after inspecting the previous result and recovery. Adjust draft file paths if necessary. Do not run unattended.

```powershell
$cli = '.\tools\evox2\benchmark\Measure-LlamaCli.ps1'
$draftDir = 'C:\llama\models\qwen4\MTP'
$bf16 = Join-Path $draftDir 'mtp-Qwen4-35B-A3B-BF16.gguf'
$q8 = Join-Path $draftDir 'mtp-Qwen4-35B-A3B-Q8_0.gguf'
$dflash = Join-Path $draftDir 'dflash-Qwen4-35B-A3B-Q8_0.gguf'
$common = @{
    LlamaCli = 'C:\llama-build\prebuilt\llama-b13171-vulkan\llama-cli.exe'
    ExpectedBackend = 'Vulkan'
    ModelFile = 'C:\llama\models\qwen4\UD-Q4_K_XL\Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf'
    Context = 8192
    KvType = 'f16'
    Batch = 1024
    UBatch = 1024
    ResourceMonitor = $true
    UmaLabel = '96GB'
    AllocationOnly = $true
}
# Compare old external Q8 ConditionId with 3669bcf2c2b3 if all effective inputs match.
& $cli @common -Mtp -DraftModel $q8 -DraftMax 2 -DryRun
& $cli @common -SpecType draft-mtp -DraftModel $q8 -DraftMax 2 -DryRun
& $cli @common -SpecType draft-mtp -DraftMax 2 -DryRun
& $cli @common -SpecType draft-dflash2 -DraftModel $dflash -DraftMax 4 -DryRun

# Add detailed RAM monitoring for actual smoke runs (changes condition ID).
$common.RamDetail = $true
# 1
& $cli @common -SpecType none
# 2
& $cli @common -SpecType draft-mtp -DraftMax 2
# 3
& $cli @common -SpecType draft-mtp -DraftModel $bf16 -DraftMax 2
# 4
& $cli @common -SpecType draft-mtp -DraftModel $q8 -DraftMax 2
# 5
& $cli @common -SpecType draft-dflash2 -DraftModel $dflash -DraftMax 4
```

Expected OFF: Mtp=false, SpecType=none, evidence NotRequested. Embedded: Mtp=true, DraftSource=embedded, no -md. External MTP: Mtp=true, DraftSource=external, correct independent draft metadata. DFlash2: Mtp=false, SpeculativeEnabled=true, type draft-dflash2, DraftSource=external. ON evidence Verified; status OK/exit0/actual ctx8192. Target model 33.74 GiB for all five; draft BF16 3.49 GiB / Q8 1.86 GiB, DFlash2 measured value unknown. Acceptance can be zero on the allocation prompt; validate counters and actual initialization, not speed. Save conditions/result/summary/stderr and monitor logs. Confirm no new GPU/driver failures, adequate RAM (4 GiB floor, prefer >=25 GiB before starting), P-MODE Performance, no leftover process and RAM/GPU recovery between runs. Stop if unexpected result. No auto retry. SafetyGate is not an in-run RAM stop.

## Matrix

Optional [5-run smoke plan](qwen4-speculative-smoke-20261216.psd1), using existing TempB13171Vulkan and TempQwen4_UD_Q4_K_XL keys; external draft paths match the manual commands. Verify them locally. Use the existing local overlay by absolute path.

```powershell
$runner = '.\tools\evox2\benchmark\Invoke-BenchmarkMatrix.ps1'
$plan = '.\tools\evox2\benchmark\configs\qwen4-speculative-smoke-20261216.psd1'
$local = 'C:\llama-build\evox2-local-qwen4-20261215.psd1'
& $runner -Plan $plan -LocalConfig $local -PlanOnly -MaxRuns 5
# Run only one condition at a time, instead of duplicating the manual smoke.
# & $runner -Plan $plan -LocalConfig $local -OnlyJob 'dflash2-q8' -MaxRuns 1
```

Review all changes and return offline test output, DryRun identifiers and smoke logs before main integration. 32K performance matrix (DraftMax sweep) is intentionally deferred until smoke passes. A legacy Gemma4/Qwen3.8 OFF/ON DryRun and existing PlanOnly regression are recommended before merge; no need to consume GPU time for those yet.

## Review checkpoint

The original smoke ZIP was independently inspected (SHA-256 `eb79ff3a00624c9d779eefbbc7f79032ebfaedbd3046e3dc4204b2757206b226`, CRC valid). A readback review found CRLF-sensitive draft-load markers and empty stderr binding; both are addressed, with explicit CRLF and empty stderr test cases. Windows PowerShell test execution is still pending.

## 2026-12-16 manual smoke validation

Tested candidate `515034073c2adf0423e37f708b3c11e3ab835b08` in a clean detached worktree. Operator reported regression tests and DryRun OK; console transcripts and individual DryRun IDs were not supplied. Independent inspection of the 5-run ZIP (CRC OK, SHA-256 `a417954a34be5679f96d8c90e659f191bdd68b532c0aeba3df40e0db2330183b`) confirms:

| Condition | RunId suffix | Spec evidence | Target GiB | Draft reported size | Generated/accepted draft | VRAM peak MiB | Min free RAM GiB |
|---|---|---|---:|---|---|---:|---:|
| OFF | 2ceb88fef9a1 | NotRequested | 33.74 | n/a | n/a | 23576 | 12.07 |
| Embedded MTP | 978b1a6eb5c6 | Verified | 33.74 | n/a | 2/0 | 24218 | 12.09 |
| External BF16 | 4ff2cc06d81e | Verified | 33.74 | 3.49 GiB | 2/0 | 27330 | 12.09 |
| External Q8 | bfb688961865 | Verified | 33.74 | 1.86 GiB | 2/0 | 26424 | 12.15 |
| DFlash2 Q8 | 7db7b8402bef | Verified | 33.74 | 400.71 MiB (stderr) | 4/0 | 25735 | 12.17 |

Run IDs are in ZIP `20261216-135738-250-cli-vulkan-b13171-ctx8192-2ceb88fef9a1.zip`. All five exit 0, Status=OK, ctx8192, same normalized output hash (bbcbdab942ae3c93e8a9e285ff98c199a38a0e9dd3a1d0cf6076863e91dbd357), one --spec-type per invocation, all required condition and evidence fields agree with stderr/summary. All P-MODE Performance, Resource/ADLX/RamDetail Complete, System/GPU recovery WithinTolerance, no residual PIDs. ADLX executable copied by operator from r6 (82432 bytes, SHA-256 8c5da580c05d8f7c2477865a48aa1b2cd24cbabd926dc599a6f6a1580dbcc487); identical logged identity for five runs. A fresh worktree does not include the ignored built monitor; supply the existing reviewed executable with `-AdlxMonitorExe` or place the verified copy at the normal path. No new Windows event-log evidence or full runtime/GGUF hash verification. No speed or acceptance-rate conclusions from the 29-token / 2-output-token allocation test.

One metadata-only defect: DFlash2 size is reported in MiB, whereas the parser accepted only GiB, so DraftModelFileSizeGiB was null. The follow-up patch recognizes both GiB and MiB and converts 400.71 MiB to approximately 0.391318359375 GiB. The file identity size (431124544 bytes) is separate from reported tensor size. The same parser handles target sizes. Updated offline test accepts either the original 3-run or new 5-run ZIP. Re-run on Windows (no GPU needed):

```powershell
& .\tools\evox2\benchmark\tests\Test-SpeculativeCli.ps1 -LogZip 'C:\path\20261216-135738-250-cli-vulkan-b13171-ctx8192-2ceb88fef9a1.zip'
```

Pending: PowerShell replay of the MiB patch, Matrix PlanOnly and any missing legacy checks; main integration remains held. No rerun of inference is necessary for the size parser fix if the replay succeeds.

## Final operator validation (2026-12-16)

Candidate `17b23c763298b9c3a8b5fb11759d66f03c987189` (MiB parser fix). Operator supplied console output:

```text
PASS: 5 real log replays
PASS: speculative modes, legacy arguments, conflict rejection, metadata separation and evidence fixtures
```

Matrix PlanOnly with the existing local overlay returned 5 jobs in the expected order: off, embedded, external-bf16, external-q8, dflash2-q8; all cli, TempB13171Vulkan, TempQwen4_UD_Q4_K_XL, allocation ctx8192. Cooldown45, ContinueOnError False; "PlanOnly: no benchmark processes were started." Earlier operator reported DryRun and initial regression OK. Five actual GPU smoke runs were at 5150340, the subsequent parser-only fix was replayed without GPU. Evidence supports integration of the measurement wrapper; not a claim of full legacy Gemma4/Qwen3.8 GPU regression, full Matrix execution, or validated speculative speedup. Exact historical ConditionId transcript, MatrixComparison separate console result, Windows events and full runtime manifests not supplied. Do not fabricate those results.

Decision: integrate candidate into main by fast-forward; no changes to inference backend, monitor or safety policy. Next: [32K 16-condition exploratory sweep](qwen4-q4-speculative-sweep-32k-20261216.md), representative jobs first.
