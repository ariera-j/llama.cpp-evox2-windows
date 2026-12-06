# Evo-X2 integrated snapshots

> **現行状態（2026-11-23、古い準備段階の記載より優先）:** `evox2-integrated-2026-10-29`タグは**2026-10-29に実際に公開済み**。配布した実験用ZIPは**Vulkan b11908のみ**（新しいmainで再ビルドしたものではない）。S8/S9は限定検証完了、Vulkan router35応答とROCm router16応答は後追いで限定PASS。MTP内部Draft K/Vの数値一致、Vision品質、長期連続運用などは未検証。11月以降のCOMMON-005／Strata／Gemma4研究・Codexビルド運用を新たな公開リリースと混同しない。[11/23時点の現行ステータス](DOCUMENTATION-RECONCILIATION-2026-11-23.md)。以下の2026-10-11〜29の「planned」「not released」「next Strata」「未実施」は各日付の歴史的記録。

> **2026-10-29 build-tool provenance clarification (post-tag):** The verified b11908 **Vulkan and ROCm** `evox2-build.json` manifests included in `g8-6-review-20261028-210806.zip` both report **Visual Studio 2022 Build Tools CMake `3.31.6-msvc6`**; the separately provided b11908 Vulkan manifest agrees. The prior post-tag tooling guard expecting CMake 4.3.1 came from the old r3 build instructions, not r6 measured provenance. The Vulkan build wrapper's default has now been corrected to **3.31.6-msvc6** (without rebuilding); it also records the actual selected CMake executable when using `-CMakeExe`. Source tag and distributed ZIP stay unchanged. See [Vulkan build wrapper](../../tools/evox2/build/README.md) for preflight instructions.

> **2026-10-29 r6 bounded acceptance CLOSED (post-tag):** [ROCm MTP-ON router report](R6-S9-GATE5-ROCM-ROUTER-RESULTS-2026-10-29.md) adds Qwen3.8 IQ3 (8 responses), Gemma4 31B (4), and Gemma4 26B (4), **16 completed with clean child exits**, to the existing [Vulkan router 35-response scoped PASS](R6-S9-GATE5-ROUTER-OPENWEBUI-RESULTS-2026-10-29.md). The single 23,190/16,384 Web-search context rejection is a request-size limitation. S8/S9 candidate/release acceptance gates are **closed in their explicitly bounded scope**; numerical Draft K/V parity, memory recovery, long-term stability, vision quality and ROCm long-context optimization remain DEFER. Existing immutable tag and b11908 binaries unchanged; **public ZIP stays Vulkan-only**. Historic paragraphs below describe earlier checkpoints.

> **2026-10-29 G9-5 measured after publication:** [Vulkan router / Open WebUI three-model test](R6-S9-GATE5-ROUTER-OPENWEBUI-RESULTS-2026-10-29.md) **SCOPED PASS** for 35 completed MTP-ON responses (Gemma4 31B=17, Gemma4 26B=9, Qwen3.8 IQ3 PLE16=9) and clean child model exits under `--models-max 1`. Qwen image path produced 24 positional warnings; correctness remains DEFER. GPU memory return, ROCm server, built-in WebUI and long-running stability untested. The b11908 binary and immutable source tag `evox2-integrated-2026-10-29` were not modified. Earlier notes saying router-mode is "pending" describe the state **before this post-tag test**.

> **2026-10-29 published status:** The immutable annotated tag [`evox2-integrated-2026-10-29`](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/evox2-integrated-2026-10-29) points to source/docs publication merge commit `4479767e5fc7fcf1cd3705c91a321b3d410a06e7`. GitHub `main` is the default branch, while the old r4 history is preserved as the merge's first parent. [README.en.md](../../README.en.md) was added in a **later documentation commit on `main`**, not retroactively to the tag. S8/S9 bounded validation remains as recorded; the later Vulkan router sub-gate is now a **scoped post-tag PASS**, while ROCm MTP-ON server and numerical Draft K/V parity remain deferred. **This is a source checkpoint, not a binary distribution.** The older preparation notices below are retained for provenance only.

> **2026-10-29 publication preparation:** [R6/b11908 source checkpoint release notes](R6-INTEGRATED-PUBLIC-CHECKPOINT-2026-10-29.md) and a fork-specific [README](../../README.md) are prepared on `r6/combined-20261028`; the original upstream README is preserved at [README.upstream.md](../../README.upstream.md). Proposed annotated public tag: `evox2-integrated-2026-10-29`, to be created at the final publication commit after `main` adopts the r6 tree. **GitHub tag creation is separate from committing these documents**; do not claim it exists without verifying `refs/tags`. All prior measured binary SHA and scope caveats stay authoritative.

> 2026-10-29 update: **R6 combined b11908 candidate is measured and source-frozen; public release/tag/default-branch switch remain pending.** S8 G8-0–G8-6 and S9 G9-0–G9-4 pass within documented limits; 21 additional speed runs + one ROCm all-five CLI smoke completed. Router-mode/G9-5 and ROCm MTP-ON server are **deliberately deferred**, S7 Draft K/V numerical parity is unverified and source defaults stay OFF. See [current branch inventory and publication preparation](R5-R6-BRANCH-INVENTORY-AND-PRE-RELEASE-CHECKLIST-2026-10-29.md), [consolidated measurements](R6-S9-GAPFILL-AND-ROCM-LONG-CONTEXT-PRIORITY-2026-10-29.md), and [frozen flag sheet](R6-S8-SUPPORTED-FLAG-PROFILES-2026-10-28.md). Earlier date-stamped "planned / not run" paragraphs are historical, not current status.

> **Checkpoint state:** **candidate / validated for tested S8/S9 scope; no public tag or release yet**. Tested source `b82243bf0d1d6cd995bec2952e03c9fb61a5ff1f` (b11908); documentation-only commits have moved `r6/combined-20261028` since then. Preserve backend-specific binaries/DLL hashes and b10919 Gemma4 fallback; no production-wide support implied.


> **Checkpoint intent updated 2026-10-19:** [User-selected candidate build and acceptance plan](R5-RESEARCH-AND-INTEGRATION-PLAN-2026-10-19.md): after the current flatten RGP and Draft correctness gate, create an **independent new-upstream integration candidate**, evaluate all beneficial patches by dependency and backend, and perform ROCm toolchain-vs-loaded-runtime version checks. Tentative prior target “10/18–19” is not an accepted release or a deadline; if targeting the next weekend it is Oct 24–25. **No branch, build, accepted release, or tag has been created by this update.**


**Historical status as of 2026-10-11 JST (superseded on 2026-10-29): PLANNED / NOT CREATED.**

No integrated release branch, validated all-patches snapshot, final binary, release tag or integrated benchmark has been produced under this policy yet. Do not infer a release from the existence of the r3/r4/r5 research branches. The first integration checkpoint is intended for a convenient upcoming research break; the approximate 4–6 week cadence is a guideline, not a booked date. **The first checkpoint is intended to include a separate ROCmFP4 compatibility port and correctness gate (COMMON-003) before the integrated release is accepted.** VULKAN-001 remains conditional on the target model/backend.

See [INTEGRATION-POLICY.md](INTEGRATION-POLICY.md) for selection, upstream pinning, execution gates and acceptance policy; see [PATCHES.md](PATCHES.md) for candidates and tested historical improvements.

## Release/attempt index

| Snapshot | State | Upstream SHA | Integration ref/tag | Notes |
| --- | --- | --- | --- | --- |
| **b12651 active product branch (2026-11-27/28)** | **Active product branch (unreleased / no public tag or ZIP)** | upstream `b12651` | `codex/vulkan-manifest-cpu-variants-20261124` (`a650d641...`) | `COMMON-001`, `ROCmFP4 Vulkan`, `ROCM-002` (11/28 final regression 4/4 PASS); HIP FP4 unintegrated; see [STATUS.md](STATUS.md) and [PATCHES.md](PATCHES.md) |
| **r6 publication / post-tag gate closure (2026-10-29)** | **Public tag and Vulkan-only preview published; router gates closed in scoped PASS (Vulkan 35 / ROCm 16)** | b11870 integration base; measured b11908 | `evox2-integrated-2026-10-29` tag (source); b11908 measured binary source `b82243bf0` | Publication and later scoped validation; no new ZIP or universal support implied |
| **r6 first combined candidate (2026-10-29) — historical pre-publication row** | **Candidate; S8/G8-0–6 and S9/G9-0–4 bounded PASS, G9-5/router deferred; not tagged/released** | b11870 `74bca395` (S0 b11875 source-equivalent tools/docs only) | `r6/combined-20261028` (**docs HEAD advances**, measured b11908 source `b82243bf0`) | [S8 closure](R6-S8-COMBINED-RESULTS-2026-10-28.md), [S9 Qwen/Gemma](R6-S9-FINAL-MODELS-RUNBOOK-2026-10-28.md), [21+1 gap fill](R6-S9-GAPFILL-AND-ROCM-LONG-CONTEXT-PRIORITY-2026-10-29.md), [branch inventory](R5-R6-BRANCH-INVENTORY-AND-PRE-RELEASE-CHECKLIST-2026-10-29.md); five local `.psd1` remain untracked until Windows-side commit; no release tag | 
| Historical initial plan (2026-10-11) | Planned at that time; superseded by r6 candidate | Not selected at that time | None at that time | Retained only to preserve the original decision history |

Only append an **accepted** row after passing the combined integration gate. If an attempt stalls, record it distinctly as `candidate / incomplete`; never label it the latest validated build.

## Historical follow-up plan (2026-10-11; superseded by later tests)

After the integrated stack passes and is tagged, trial **Strata on Evo-X2** independently of the llama.cpp integration gate. This is planned, **not yet attempted**; record Strata version, operating system/backend and required model conversions if successful.

A separate later study will reuse the long-context test prompts originally generated for Qwen3.5, testing the **answer-key accuracy of different Qwen3.8-Flash-Next quantizations**, not automatically treating Qwen3.5 and Qwen3.8 as the same model. Hold prompt tokens, scoring rules, model revision and decoding settings constant; separate engine effects if Strata is included. Neither quantization accuracy nor Strata feasibility has been established.

## Template for an eventual checkpoint

- Date / name / state: `candidate`, `validated`, or `incomplete`
- Branch HEAD, immutable tag (if validated), chosen clean upstream SHA and included upstream commits/cherry-picks
- Machine, Windows build, driver, compiler/SDK/HIP runtime, actual compiled GPU target
- Model source, PLE layout, quantization, KV type, prompt hashes/context, runtime switches, MTP/cache conditions
- Clean upstream → COMMON-001 acceptance, tested binaries and their SHA256 hashes
- Per-candidate disposition: `included` / `covered by upstream` / `excluded` / `failed` / `deferred`, reason and source/test link
- Correctness: backend ops, short/long model runs, any output-equivalence or rollback checks
- Combined Vulkan/ROCm PP/TG (64k/128k/256k where feasible), repetition/ABBA scope, total time/memory and differences from clean control
- Limitations, untested combinations, raw archive identities, next research-only issues
- Explicit go/no-go for tagging and whether the last accepted integrated snapshot remains the recommended stable one

Historical r5 results (including Vulkan grouped-union measurements) remain **research-series** results until retested and admitted to an integrated checkpoint.
