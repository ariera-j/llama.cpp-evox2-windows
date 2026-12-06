# Evo-X2 upstream-refresh overview

> **HIP-4C-5 累積検証・BACKLOG 記録（2026-12-06）:**
> ROCmFP4 FAST PLE16 TG 直接 dot 検証（`32k TG 2.099x` / `64k TG 2.000x`, 既定 OFF 採用候補）は [ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md](ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md)、計測・監視改善 BACKLOG は [BENCHMARK-AND-MONITORING-BACKLOG-20261206.md](BENCHMARK-AND-MONITORING-BACKLOG-20261206.md)、次工程 PP 調査・全体文書棚卸し引き継ぎは [ROCMFP4-FAST-PLE16-HIP-PERFORMANCE-NEXT-20261206.md](ROCMFP4-FAST-PLE16-HIP-PERFORMANCE-NEXT-20261206.md)、実験ソース・パッチ・ツールは [tools/evox2/experiments/hip-4/README.md](../../tools/evox2/experiments/hip-4/README.md) を参照。

> **共通文書と確定記録（2026-11-25）**
> 作業前は [AGENT-RULES.md](automation/AGENT-RULES.md)、[実機のビルド環境](automation/EVOX2-ENVIRONMENT.md)、[RUNBOOK.md](automation/RUNBOOK.md)、[既知の問題](automation/KNOWN-ISSUES.md) を参照する。
> b12651 ベースライン、COMMON-001、ROCmFP4 FAST Vulkan、PR #30904 移植前調査、IQ2_S MatVec 実験の確定記録は [基準計測・検証記録の索引](BASELINE.md) を参照する。移植前調査と IQ2_S 実験の実装・採否は各記録を参照する。

> **文書ファイル名の整理（2026-11-24）:** バージョン固有の実験・計測・調査は `R2-` ～ `R6-` / `V1-` を先頭に付ける。旧ファイル名との対応、履歴ブランチとの比較方法は [DOCUMENT-NAMING.md](DOCUMENT-NAMING.md) を参照。汎用ビルド手順・運用ルール・横断ログは従来の名前を維持する。ベースラインの横断入口は [BASELINE.md](BASELINE.md)。

> **2026-11-23 の作業状況:** [文書・ブランチ差分の統合状況と作業ステータス](DOCUMENTATION-RECONCILIATION-2026-11-23.md)を優先して読む。r6のS8/S9・COMMON-005・PP調査、MH-Hard、Strata、Gemma4 TG/PP調査はその後進展済み。当時は Codex/EVO-X2 推論接続テスト中で、その後にブランチ整理と高速化候補の個別検証を予定していた。**下の2026-10-25「Current execution order」等は歴史的チェックポイントであり、11/23現在のToDoではない。**

> **Current r6 execution order — 2026-10-25 (supersedes the historical r5/V1 'next' notice):** r6 is bootstrapped on locked upstream b11870. Follow [the fixed r6 patch and measurement-gate plan](R6-INTEGRATION-EXECUTION-PLAN-2026-10-25.md): clean Vulkan/ROCm → COMMON-001 → ROCmFPx Vulkan → MTP compatibility → VULKAN-002 → DENSE → NOOP → Stage-B → flatten → final Qwen/Gemma checks. IQ3 original is measured only around PLE16 migration; IQ3 split PLE16 and, after support, ROCmFP4 are primary benchmarks. IQ4/huihui/Gemma4 are deferred until the integrated candidate, except a necessary clean-build compatibility probe. r5 research documents remain historical evidence; no new optimization experiments enter this first r6 integration.

> **r6 S4 complete / S5 in progress (2026-10-26):** [S4 Vulkan QSA grouped-union audit and full Windows results](R6-QSA-UNION-S4-IMPLEMENTATION-2026-10-25.md) are **12/12 PASS**, with approximately **+6% PP at 64k and +22% at 128k** across IQ3 PLE16 and ROCmFP4 FAST PLE16, and minimal TG change. Keep union **opt-in/default OFF** until S7. Next: [S5 MTP-DENSE-001 upstream audit, isolated implementation and Windows acceptance plan](R6-MTP-DENSE-S5-IMPLEMENTATION-2026-10-26.md). S5 is not yet Windows-validated, and NOOP/Stage-B/flatten are not included.

> **Output-content comparison (2026-10-24):** The planned Qwen3.8 quantization/abliteration comparison was completed as a five-model summary study; its results and run index are in [evox2-llm-experiments / summary-prompt-variation](https://github.com/ariera-j/evox2-llm-experiments/tree/main/benchmarks/summary-prompt-variation). This implementation repository retains only the reference and historical plan.

> **2026-10-24 huihui UD-IQ4_XS PLE16 128k PASS:** [actual Windows log-backed results and four-model next steps](R5-HUIHUI-IQ4XS-PLE16-VALIDATION-2026-10-24.md) — 87.24 GiB model, Vulkan COMMON-001 b11521 full-GPU 4k–128k allocation gates, 126,253-token paper input + 256-token generation, PP 183.26/TG 22.73 tok/s and no truncation; ROCm retains ~26.82 GiB PLE on CPU. User's next comparison: Unsloth UD-IQ4_XS original PLE16 smoke, four-model output-detail/v1 tests on ROCmFPx-capable r5 build, then exact-input recheck after the future integrated candidate. Existing integration order unchanged.

> **2026-10-24 PLE16 converter tools restored:** [model conversion README](../../tools/evox2/model/README.md) covers the r2-derived Python head splitter adapted to r5 gguf-py, r3-style PowerShell wrapper, metadata/payload verification and non-writing preflight for the huihui IQ4_XS GGUF. These are **model preparation tools only**: no model was converted or tested on Windows by this commit; stable r5 inference source is unchanged. Converted split heads need COMMON-001 or equivalent loader support, not b11517 clean.



> **2026-10-21 post-integration optimization research:** [R5-POST-INTEGRATION-OPTIMIZATION-PLAN-2026-10-21.md](R5-POST-INTEGRATION-OPTIMIZATION-PLAN-2026-10-21.md) is the canonical point-in-time priority document for **after** the next integrated build is complete. It consolidates s1/Strata plus halo-box, tetherto, Gufo Windows, pwilkin and wider upstream/fork research. The current integration plan remains authoritative first; re-check upstream/fork/PR state when post-integration optimization actually begins.

> **2026-10-20 docs + tools staging only — integration target ~2026-10-25/26:** [r5 collected investigation reports and 26 diagnostic scripts/plans/tests](R5-RESEARCH-ASSET-INVENTORY-2026-10-20.md) are now indexed centrally. Earlier reports were already synced; 5 missing reports and 26 opt-in research assets were added with no inference-source or existing benchmark-tool changes. The latest-upstream integration is **deferred** until around Oct 25–26 and requires a separate user go-ahead; stable r5 is **not** an integrated Stage-B/flatten runtime. P-MODE/ADLX local uncommitted work is a separate sync check.

**Current handoff (2026-10-19):** [Research and new-upstream integration plan, flatten RGP procedure, external s1/Strata watch](R5-RESEARCH-AND-INTEGRATION-PLAN-2026-10-19.md). Authoritative 10/16 flatten ABBA, RGP plan and build provenance remain [on the dedicated investigation branch](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/22e4b1f09ce35509ad2d1da0d613546676e69435/docs/evox2/R5-MTP-EH-PROJ-FLATTEN-IMPLEMENTATION-2026-10-16.md). **This stable branch has documentation only for Stage B / flatten; the source remains experimental.**


This directory contains downstream documentation for the Windows Evo-X2 work in this repository.

## Completed research documentation and sync rule — 2026-10-12

**`r5/upstream-refresh-20261009` is the canonical home for completed r5 research documents**, but is **not an integrated optimized runtime**. A report in `docs/evox2/` does *not* by itself imply that its experimental inference source, tests, flags, or build configuration are in stable; explicitly integrated measurement tooling (for example ADLX/P-MODE) is called out separately. [PATCHES.md](PATCHES.md) explicitly separates pinned stable source from experiment-branch source and the scope of validation.

Find research results here:

- **Source and verification matrix:** [PATCHES.md](PATCHES.md); **current integration order:** [R5-INTEGRATION-PLAN-2026-10-21.md](R5-INTEGRATION-PLAN-2026-10-21.md); **post-integration optimization priority snapshot:** [R5-POST-INTEGRATION-OPTIMIZATION-PLAN-2026-10-21.md](R5-POST-INTEGRATION-OPTIMIZATION-PLAN-2026-10-21.md). [ROADMAP.md](ROADMAP.md) remains the chronological roadmap/index.
- **MTP-DENSE-001:** [r5 candidate implementation and 64k–256k Vulkan/ROCm measurements](R5-MTP-DENSE-INDEXER-PORT-2026-10-11.md); actual source stays on `investigation/r5-mtp-dense-indexer-20261011`.
- **MTP-NOOP-001:** [implementation + correctness gates](R5-MTP-NOOP-IMPLEMENTATION-2026-10-12.md), [Vulkan 64k–256k](R5-MTP-NOOP-VULKAN-VALIDATION-2026-10-12.md), [ROCm 64k–256k](R5-MTP-NOOP-ROCM-VALIDATION-2026-10-12.md), [ROCm 128k detail](R5-MTP-NOOP-ROCM-128K-2026-10-12.md); source/tests/scripts stay on `investigation/r5-mtp-noop-20261012`.
- **MTP ON PP investigation (2026-10-13):** [source trace, 64k/128k OFF/ON baselines, opt-in phase-tracing plan and r2 MTP-QSA no-port decision](R5-MTP-PP-INVESTIGATION-PLAN-2026-10-13.md). Source diagnostics belong only to `investigation/r5-mtp-pp-trace-20261013`; stable r5 carries **documentation only**.
- **MTP Stage-B K/V-only Draft FA-bypass (2026-10-14, b11618 64k ABBA / 128k A/B + MTP-OFF control pass):** [Stage-B implementation, exact K/V cache-write transforms, v2 active-graph diagnostic and Windows stop gates](R5-MTP-PP-KV-CROP-STAGE1-IMPLEMENTATION-2026-10-14.md#stage-b-implementation-dense-draft-kv-only-no-fa-graph-root--2026-10-14). Implementation and tests exist only on `investigation/r5-mtp-pp-kv-crop-stage1-20261014`; use the new `R5MtpKvOnlyVulkan` BuildKey, and b11618 active graph validates ON fa=0 and K/V writes 1/1 with identical short output; 64k ABBA with diagnostics disabled also passed: PP +3.63%, TG +2.38%, exact output bytes/acceptance, increasing PP benefit at long KV. 128k A/B additionally passes with PP +6.68%, TG +1.36% inconclusive and exact output/acceptance parity. Historical b11560 MTP OFF is faster but NOT a same-binary baseline; measure MTP OFF on b11618 before declaring full MTP PP overhead fixed. Same-build MTP OFF128k=305.98 PP /23.74 TG vs Stage B ON296.63/23.79, a remaining 13.01s PP penalty. Historical b11560 OFF335.455 PP is 8.79% faster than current OFF: prioritize old-binary contemporary rerun to isolate drift. Draft KV numeric parity/RGP still unverified. Stable r5 inference source unchanged.
- **MTP Stage-A Draft KV prefill graph crop (2026-10-14, 64k functional smoke passed; crop active but FA still present):** [opt-in implementation report, future upstream/Vision caveats, Windows build and A/B instructions](R5-MTP-PP-KV-CROP-STAGE1-IMPLEMENTATION-2026-10-14.md); source/tests/plan live **only** on [`investigation/r5-mtp-pp-kv-crop-stage1-20261014`](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/df74d2f221d651ce3916973819f92d37fff94ab3). Stable inference source unchanged. A dedicated active-Draft-graph diagnostic was added subsequently on the experiment branch (`LLAMA_MTP_KV_CROP_DIAG=1` and `stage1-diag-short`); Vulkan b11608 was built and run: active graph 133→44 nodes, but Flash Attention remains 1 node. K/V-name matching needs correction; the next experiment should bypass `build_attn_mha()` while preserving K/V writes.
- **ADLX / display / power / P-MODE instrumentation (2026-10-15):** [automatic ADLX validation, overhead ABBA, P-MODE performance split, ACPI-WMI raw/event mapping, ImagesShow analysis and end-to-end benchmark validation](R5-ADLX-PMODE-VALIDATION-2026-10-15.md). The validated ADLX/P-MODE measurement tooling is now included in canonical r5; inference optimization source remains unchanged.
- **Earlier MTP controls and compatibility:** [Unsloth sidecar](R5-COMMON002-DENSE-MTP-COMPAT-2026-10-11.md), [Vulkan](R5-MTP-VULKAN-64K128K-ABBA-2026-10-11.md) and [ROCm](R5-MTP-ROCM-64K128K-ABBA-2026-10-11.md) baseline measurements, [r2–r5 recheck](R5-MTP-TG-R2-R5-RECHECK-2026-10-11.md), [Agention FP4 risks](R5-MTP-AGENTION-FP4-INTERACTION-2026-10-11.md).

**Repeatable documentation sync:** finish the experiment report with the branch name, actual *compiled* commit/build/binary fingerprint, conditions and raw log ZIP checksums; at a test milestone, copy the **finalized documentation files only** onto this docs home. Merge **content** of PATCHES/ROADMAP/README rather than replacing canonical indices blindly. **Do not merge/cherry-pick a source experiment into stable simply to sync docs**, and do not overwrite stable-specific investigation logs or upstream pins. Keep original raw ZIPs external to Git, linked by file name/sha. Time-stamped historical “NEXT” messages are snapshots, not current instructions. Choose the next stable docs home explicitly at a future refresh instead of implicitly scattering new reports.

## Current refresh

r5 began as a clean upstream-first refresh pinned at `de7fa0a3c6a2e1b4cd9f22eb8d6bf5b12dbdb63b`. Documentation/tooling were imported from r4 `bddf73442c24545879c9acadc078ba5b2c3cb7d8`. Since the clean baseline, r5 has selectively added COMMON-001, real-prompt llama-bench and opt-in Vulkan QSA grouped union/statistics. **Windows Vulkan/ROCm builds, model-loading and the 64k/128k corpus PP comparison were validated by 2026-10-10**; read the dated r5 reports for exact builds and gates.

The durable current identity is [CURRENT-REFRESH.json](CURRENT-REFRESH.json). Start with [R5-REFRESH-2026-10-09.md](R5-REFRESH-2026-10-09.md) and follow [UPSTREAM-REFRESH.md](UPSTREAM-REFRESH.md) for the next refresh cycle.

The validated r3 comparison branch and the [r4 checkpoint](R4-CHECKPOINT-2026-10-09.md) remain available. Their implemented patches and results do not describe the initial r5 source.

Use the same source revision for Vulkan and ROCm. Re-port only downstream changes justified by the clean baseline and the roadmap.

### Research lane and planned integrated lane (2026-10-11)

This is a hobby research project: pinned research branches are allowed to run until a hypothesis is closed even if upstream refreshes weekly. On each research branch, COMMON-001 is restored to compare PLE16 models; additional downstream patches are applied only when relevant to that particular investigation. A separate future integration session will evaluate the recorded beneficial candidates on a selected newer upstream, approximately every 4–6 weeks if convenient or at a natural stopping point.

**No integrated snapshot has been created yet.** The first is planned for a future checkpoint; do not treat r5 or a current measurement as an all-patches integrated build. The proposed integrated branch/tag convention and acceptance procedure are in [INTEGRATION-POLICY.md](INTEGRATION-POLICY.md); pending and accepted snapshots are tracked in [INTEGRATED-RELEASES.md](INTEGRATED-RELEASES.md). The [PATCHES.md cross-branch matrix](PATCHES.md) distinguishes implemented, validated, upstream-covered, and merely proposed candidates.

## Target machine

Primary validation machine:

```text
GMKtec Evo-X2
AMD Ryzen AI Max+ 395
Radeon 8060S
GPU architecture: gfx1151
System memory: 128 GB unified memory
Typical BIOS UMA allocation used for long-context tests: 96 GB
Windows 11
```

The manual `96GB` label used in benchmark files describes the configured test condition. Benchmark scripts should not pretend to detect the BIOS setting automatically unless they actually do so.

## Current toolchains

### Vulkan

```text
LLVM/Clang 20.1.8
Vulkan SDK 1.4.357.0
CMake 4.3.1
Ninja 1.13.2
```

### ROCm

```text
ROCm 10.0.0 / TheRock
ROCm compiler: Clang 23.0.0
Visual Studio 2022 Build Tools
MSVC 14.44.35207
GPU target: gfx1151
```

ROCm 10.0 requires the `device-gfx1151` package for the rocBLAS/Tensile runtime data used by real model inference.

## Repository policy for downstream files

The normal upstream source tree and documentation are kept as intact as practical.

Downstream-specific material is concentrated in:

```text
docs/evox2/
tools/evox2/
```

The root `README.md` is downstream-specific.

Upstream instruction files are retained unchanged. The pinned upstream AGENTS.md explicitly excludes another repository or fork from its contribution rules. Re-check its actual scope at each refresh; this downstream repository uses the Evo-X2 procedures here.

## Tooling layout

The build/benchmark tooling began from the pinned r4 checkpoint and now also includes r5 measurement additions validated through 2026-10-15:

```text
tools/evox2/
├─ adlx-gpu-monitor/       # native ADLX GPU telemetry helper
├─ pmode/                  # read-only P-MODE probe + scheduled-task setup
├─ build/
│  ├─ Build-Vulkan.ps1
│  ├─ Build-ROCm.ps1
│  ├─ Evox2.Build.psm1
│  ├─ Evox2.DependencyCache.psm1
│  └─ README.md
├─ benchmark/
│  ├─ Evox2.Benchmark.psm1
│  ├─ Measure-LlamaCli.ps1
│  ├─ Measure-LlamaBench.ps1
│  ├─ Monitor-LlamaProcess.ps1
│  ├─ Invoke-BenchmarkMatrix.ps1
│  └─ configs/
└─ lib/
   └─ Evox2.Common.psm1
```

The clean plan is `benchmark/configs/qwen38-clean.psd1`; dated r3/r4 plans are historical references. Copy `local.clean.example.psd1` to ignored `local.psd1`, point `CleanVulkan` / `CleanROCm` at the new binaries, and reuse the actual model/input paths. Leave `LogRoot` empty for logs in the new worktree.

Use explicit `-BuildDir .\build-vulkan-clean` / `.\build-rocm-clean`; imported wrappers retain historical r4 defaults. See the dated r5 handoff before running imported experimental tests.

Build wrappers write `evox2-build.json` manifests and can reuse a shared
dependency cache outside the repository. Benchmark wrappers consume detected
runtime/build facts rather than trusting lookup-key labels.

## Documentation map

- [CURRENT-REFRESH.json](CURRENT-REFRESH.json): current research branch and pinned source identities
- [INTEGRATION-POLICY.md](INTEGRATION-POLICY.md): optional upstream intake, selective porting and future integrated-snapshot gates
- [INTEGRATED-RELEASES.md](INTEGRATED-RELEASES.md): integrated snapshot index (first release not yet created)
- [R5-REFRESH-2026-10-09.md](R5-REFRESH-2026-10-09.md): r5 bootstrap and pending validation gates
- [UPSTREAM-REFRESH.md](UPSTREAM-REFRESH.md): reusable branch/import/verification procedure
- [R4-CHECKPOINT-2026-10-09.md](R4-CHECKPOINT-2026-10-09.md): current r4 implementation state, open gates, investigation heads and r5 validation decision
- [PERFORMANCE-RESEARCH-LOG.md](PERFORMANCE-RESEARCH-LOG.md): upstream/model/engine research and the latest priority rationale
- [ROADMAP.md](ROADMAP.md): current optimization order and upstream-refresh policy
- [R4-R5-BASELINE.md](R4-R5-BASELINE.md): current pending validation gates and preserved r4/r3 measurements
- [BUILD-VULKAN-WINDOWS.md](BUILD-VULKAN-WINDOWS.md): Vulkan build procedure
- [BUILD-ROCM-WINDOWS.md](BUILD-ROCM-WINDOWS.md): ROCm 10.0 / TheRock build and runtime procedure
- [BENCHMARK-RULES.md](automation/BENCHMARK-RULES.md) — required policy for planning, running, monitoring and recording performance measurements
- [BENCHMARK-MATRIX-B12651.md](automation/BENCHMARK-MATRIX-B12651.md) — b12651 Matrix port, local configuration and non-inference validation
- [BENCHMARK-MONITORING-B12651.md](automation/BENCHMARK-MONITORING-B12651.md) — partial telemetry, output compatibility and SSH verification
- [BENCHMARK-RAM-DETAIL-B12651.md](automation/BENCHMARK-RAM-DETAIL-B12651.md) — pre/post memory sampling, phase markers and pulse capture validation
- [BENCHMARK-MATRIX-ROUNDS-B12651.md](automation/BENCHMARK-MATRIX-ROUNDS-B12651.md) — independent rounds, matched comparisons and monitoring overhead
- [BENCHMARK-INTEGRATION.md](automation/BENCHMARK-INTEGRATION.md) — standard benchmark tools and current integration status
- [BUILD-INTEGRATION.md](automation/BUILD-INTEGRATION.md) — standard build tools and Vulkan/ROCm release verification
- [BUILD-VALIDATION-20261126.md](automation/BUILD-VALIDATION-20261126.md) — current standard build and manifest validation
- [BUILD-IMPROVEMENTS-20261126.md](automation/BUILD-IMPROVEMENTS-20261126.md) — worktree, runtime dependencies and build state design
- [BENCHMARKING.md](BENCHMARKING.md) — historical long-context workload, throughput metrics and baseline references
- [R5-ADLX-PMODE-VALIDATION-2026-10-15.md](R5-ADLX-PMODE-VALIDATION-2026-10-15.md): ADLX benchmark integration/overhead, display/power-state validation and Evo-X2 P-MODE performance + WMI/event mapping
- [PATCHES.md](PATCHES.md): downstream patch registry and status
- [R5-MTP-PP-INVESTIGATION-PLAN-2026-10-13.md](R5-MTP-PP-INVESTIGATION-PLAN-2026-10-13.md): MTP ON prompt-wall slowdown breakdown plan and historical r2 QSA re-evaluation
- [R5-MTP-PP-TRACE-VULKAN-64K-2026-10-13.md](R5-MTP-PP-TRACE-VULKAN-64K-2026-10-13.md): verified b11569 Windows short/64k MTP PP phase diagnostic, draft depth trend and resource I/O caveat\n- [R5-MTP-PP-TRACE-IMPLEMENTATION-2026-10-13.md](R5-MTP-PP-TRACE-IMPLEMENTATION-2026-10-13.md): isolated phase-tracing implementation, source/measurement boundaries and Windows validation gates; experimental source remains outside stable inference code.
- [R5-MTP-PP-TRACE-VULKAN-128K-2026-10-13.md](R5-MTP-PP-TRACE-VULKAN-128K-2026-10-13.md): same-binary b11569 128k Vulkan OFF/ON trace, stage/NextN wait depth trends and GPU-attribution boundary
- [R5-MTP-PP-VULKAN-SOURCE-RGP-PLAN-2026-10-13.md](R5-MTP-PP-VULKAN-SOURCE-RGP-PLAN-2026-10-13.md): pinned r5 target NextN final-layer crop, draft dense FA, Vulkan pinned-host readback/fallback, and bounded RGP evidence gate
- [2026-10-14 Draft K/V-only follow-up](R5-MTP-PP-VULKAN-OPTIMIZATION-SOURCE-REVIEW-2026-10-14.md#continuation-checkpoint--2026-10-14-outputfalse-is-not-a-kv-only-execution-mode): confirms zero Draft catch-up output flags do not suppress full-row FA/FFN; records implementation/correctness gates and keeps RGP evidence provenance.
- [R5-MTP-PP-VULKAN-OPTIMIZATION-SOURCE-REVIEW-2026-10-14.md](R5-MTP-PP-VULKAN-OPTIMIZATION-SOURCE-REVIEW-2026-10-14.md): RGP-grounded Vulkan PP candidate ranking, one-layer Draft KV-only graph dependency review and ROCm-before-implementation decision
- [R5-MTP-PP-RGP-MARKERS-IMPLEMENTATION-2026-10-14.md](R5-MTP-PP-RGP-MARKERS-IMPLEMENTATION-2026-10-14.md): Vulkan debug labels b11577 validated; extended b11587 captured both Target and Draft FA/MoE GPU events. Experimental source remains on the investigation branch.
- [R5-MTP-PP-RGP-DISPATCH-CALIBRATION-2026-10-14.md](R5-MTP-PP-RGP-DISPATCH-CALIBRATION-2026-10-14.md): opt-in dispatch ordinal logger; **b11587 RGP confirms Draft dense FA 139.918/139.159ms GPU per 1024 queries at KV=50176/51200, mask ~1.1ms, plus separate draft projection ~57ms**.
- [R4-BUILD-LOAD-VALIDATION-2026-10-03.md](R4-BUILD-LOAD-VALIDATION-2026-10-03.md): build/load results and ROCm test discrepancy

### ROCmFP4 / ROCmFPX HIP records

- [HIP-2E-4A scheduler placement investigation and preservation status](B12651-ROCMFP4-HIP2E4A-INVESTIGATION-STATUS-20261129.md)
- [HIP-3A FP3 GET_ROWS implementation](B12651-ROCMFP4-HIP3A-IMPLEMENTATION-20261129.md)
- [HIP-3B independent reviews](B12651-ROCMFP4-HIP3B-INDEPENDENT-REVIEW-20261129.md) ([Neon Cloud full review](B12651-ROCMFP4-HIP3B-NEON-CLOUD-REVIEW-20261129.md))
- [HIP-3B-1 fixes and HIP-3C / HIP-3D handoff](B12651-ROCMFP4-HIP3B1-REVIEW-FIXES-20261129.md)
- [HIP-3C-1 preflight stop and HIP-3C-1A dependency audit exception](B12651-ROCMFP4-HIP3C1-PREFLIGHT-AUDIT-20261129.md)
- [HIP-3C FP3 GET_ROWS Windows HIP Release build](B12651-ROCMFP4-HIP3C-BUILD-20261129.md)
- [HIP-3D/E FP3 GET_ROWS limited serial GPU validation](B12651-ROCMFP4-HIP3DE-VALIDATION-20261129.md) ([supervisor tools and 36 raw logs](../../tools/evox2/experiments/hip3d/README.md))
- [HIP-I1/I2 HIP-2/3 cumulative 23-case GPU validation](B12651-ROCMFP4-HIP-I1-I2-CUMULATIVE-VALIDATION-20261129.md) ([supervisor tools, pre-audit, and 92 raw logs](../../tools/evox2/experiments/hip-i/README.md))
- [HIP-I3-A..C2 model-load diagnostic design, external supervisor, and Windows non-model validation](B12651-ROCMFP4-HIP-I3ABC2-VALIDATION-20261130.md) ([design, B1/B1-1, B2/B2-1, C2-A..D4-B artifacts and 25 raw logs](../../tools/evox2/experiments/hip-i3/README.md)) — HIP-2/3 cumulative 23-case regression: PASS; HIP-I3 diagnostics: source-implemented & offline-verified, unbuilt; Windows non-model supervision: PASS; live monitoring & model supervision wiring: unimplemented; real model load: HOLD; product integration: not performed.

## Historical investigation documents imported from r4 (2026-10-10)

These records were copied from the two now-superseded `investigation/` branches **with the original experiment narrative preserved**. Their opening/closing annotations describe the later r5 ports and point to the current comparisons. The original investigations refer to older b11427/b11433 code, environment flags, and some different source-text slices; do not reuse them as current r5 settings.

- [R4-LLAMA-BENCH-REAL-PROMPT-2026-10-07.md](R4-LLAMA-BENCH-REAL-PROMPT-2026-10-07.md): real-file llama-bench semantics, r4 64k/256k real-vs-random PP comparisons, b11433 OFF rank reversal and related MoE tile caveats
- [R4-VULKAN002-QSA-UNION-STATS-2026-10-08.md](R4-VULKAN002-QSA-UNION-STATS-2026-10-08.md): original diagnostic design, CSV column meanings, group-weighted aggregation, 64k/256k union figures and error/overhead caveats

Original fixed investigation heads: `investigation/llama-bench-real-prompt-20261007` `e3466e8fa769928140f81c93c84889860732ff82` and `investigation/vulkan-qsa-union-stats-20261008` `979ef17eeff14440a58c866a966b355a1b63b17e`.

Both donor investigations were **selectively ported to r5** rather than merge-committed: real-prompt llama-bench is documented in [R5-LLAMA-BENCH-REAL-PROMPT-PORT-2026-10-09.md](R5-LLAMA-BENCH-REAL-PROMPT-PORT-2026-10-09.md), and optional union statistics in [R5-VULKAN002-UNION-STATS-IMPLEMENTATION-2026-10-09.md](R5-VULKAN002-UNION-STATS-IMPLEMENTATION-2026-10-09.md). Their old branches are superseded despite divergent ancestry. The stats investigation head contains the real-prompt head in its history, so preserving a tag at the stats head retains both histories before deleting branch names. Confirm no unpublished local changes and verify the pinned head SHAs before any deletion.

## Historical documents

Older r1/r2/r3 Evo-X2 documents are historical records. They may refer to:

- a LaurentZuijdwijk-based source tree
- selected upstream backports
- older build directories
- older patch names
- PLE16-converted models
- r2 QSA grouped-union experiments

Use the current build guides for commands on this refresh. The dated r3 validation/profiling documents and R3-BASELINE.md are retained as historical comparison evidence.

## Current performance decisions

r5 completed baseline and follow-up PP measurements by 2026-10-10; the old checklist below is historical decision context, **not a current pending-validation status**. For active evidence see [r5 Vulkan 64k/128k real-document A/B](R5-QSA-UNION-CORPUS-AB-64K-128K-2026-10-10.md), [Vulkan 64k seven-corpus union statistics](R5-QSA-UNION-SEVEN-CORPORA-64K-2026-10-10.md), [Vulkan 128k union statistics](R5-QSA-UNION-128K-THREE-CORPUS-STATS-2026-10-10.md), and [ROCm vs Vulkan 64k/128k](R5-ROCM-VULKAN-CORPUS-PP-64K-128K-2026-10-10.md). The Vulkan OFF FA dispatch **diagnostic source** is isolated in [`investigation/r5-vulkan-off-fa-dispatch-20261010`](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/investigation/r5-vulkan-off-fa-dispatch-20261010), **not merged into stable r5**. Its complete [Vulkan FA / mask-tile investigation report](R5-VULKAN-OFF-FA-DISPATCH-DIAGNOSTICS-2026-10-10.md) is archived here on r5 for durable reference. The repeated late-KV result is ~4.1x FA-main GPU time (literature/code), while the completely skippable mask-tile share is 35.68%/75.03% respectively. **Next priority: verify ROCm HIP FA actual kernel/mask-scan/Stream-K runtime and FA time attribution, before attempting any Vulkan optimization or wholesale import of experimental diagnostics.**

- [R4-CHECKPOINT-2026-10-09.md](R4-CHECKPOINT-2026-10-09.md) and [ROADMAP.md](ROADMAP.md): current r4 checkpoint and next r5 validation order.
- [PERFORMANCE-RESEARCH-LOG.md](PERFORMANCE-RESEARCH-LOG.md): 2026-10-09 research, real/random PP findings and refresh priorities.
- [R4-R5-BASELINE.md](R4-R5-BASELINE.md): completed six-run clean baseline through 256k.
- [R4-PATCH-PRIORITIES-2026-10-03.md](R4-PATCH-PRIORITIES-2026-10-03.md): source audit, historical comparisons, and Vulkan diagnosis before optimization ports.
- [R4-PERFORMANCE-CANDIDATES-2026-10-03.md](R4-PERFORMANCE-CANDIDATES-2026-10-03.md): external engine survey and additional candidates, after the existing patch decisions.
