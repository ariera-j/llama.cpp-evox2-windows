# HIP-I3-B1-2E-B1 実施報告書（実モデルロード用 driver ビルド・現 boot 適格化・実行承認準備）

- 作成日時: 2026-12-05 10:17 JST
- 実行モデル: Gemini 4 Neon Medium
- 固定入力: `HIP-I3-B1-2E-A-MODEL-LOAD-REVIEW-20261205.zip`（`127,566 B`、外部 SHA-256 `eb666a94f9bf7f7aaf731615fd1400fa3e768ebe9f2639cd82c074360db9389b`、内部 `SHA256SUMS` 30/30 一致、`INPUT-SHA256SUMS` 8 ZIP 全件一致）
- ベース (`w68`): `ce6ce3646d7da98b028447b8f42697c78f26f897`（clean）、製品: `a650d641ee99198543697e1e3913c593059721f7`、C3-E commit: `9789d94975fea9dc849b97366a1d8f1004d13a95`
- 総合判定: **`B1_2E_B1_PREP_PASS`（A〜F 全項目成立・モデルロード承認待ちで停止）**
- 停止境界遵守: 実モデルファイル内容の読み取りなし（メタデータのみ確認）、新 driver 未起動 (`executed: false`)、GPU 明示割当なし、推論なし、既存 B-5・`hip-i3c3-b12da`・`w68`・`build-h3n`・`build-h3t`・R2・製品・GitHub 無改変、`approved: false` / `operator_present: false` / `UINT64_MAX` / `model exit 3` 維持。

---

## 1. ローカル回帰検証（実機準備前）

- **B1-2E-A 候補監督 累積 96 テスト**（`evidence/b1-2e-b1-96-tests.log`）: **Ran 96 tests — 95 PASS / 1 SKIP / 0 FAIL**（`ModelAuditTests` 2 件 + `ModelContractTests` 6 件含む、33.319 秒）。
- **B1-2 診断 audit 45 テスト**（`evidence/b1-2e-b1-diag-45-tests.log`）: **Ran 45 tests — 42 PASS / 3 SKIP / 0 FAIL**（6.490 秒）。
- **固定 stage pin 照合**: `WINDOWS-PINS.tsv` 固定 25 件すべてバイト・SHA-256 完全一致。

---

## 2. 現 boot・GPU 再適格化・保全確認

- **新 boot 検知とクリーン起動確認**（`evidence/precheck-events-and-model.json`）:
  - `boot_record_id`: **`71535`**（`BootType = 0`、クリーンコールドブート）
  - **`Kernel-General/12.StartTime`**: **`134409030025000000`**（`2026-12-05T00:10:02.5000000Z`）
  - 昨日（`134408486585000000`）とは別 boot であるため、旧 LUID（`0x0000d868`）を流用せず、非 CIM で新 boot GPU 再適格化を実施した。
  - 起動後イベント差分（System 311 件 / Application 181 件）に Display / amdkmdag / WHEA / BugCheck / Resource-Exhaustion は **0 件**。
  - 電源スキーム: `8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c (高パフォーマンス)`、競合プロセス `0` 件、`w68` clean (`ce6ce364...`)。
- **新 boot GPU identity・ADLX 時計・D3D12 node 実測**:
  - **DXGI LUID**: **`luid_0x00000000_0x0000d862`**（`high = 0`, `low = 55394`）
  - **3 経路 BDF 完全一致**: `hip_bdf = 0000:c5:00.0`, `setupapi_bdf = 0000:c5:00.0` (`SetupDiGetDeviceRegistryPropertyW` ネイティブ取得: bus=197, dev=0, fn=0), `wddm_bdf = 0000:c5:00.0`（NPU `0000:c6:00.1` と厳密分離）
  - **ADLX 時計適格化**（`evidence/new-boot-adlx-clock.csv`、10 秒 6 行）: `adlx_pnp_string = PCI\VEN_1002&DEV_1586&SUBSYS_801D2014&REV_C1\4&35FE04F8&0&0041`、boot tick 整合 `clock_ok = true`
  - **新 `adapter-binding.json`**（`C:\llama-build\automation\hip-i3c3-b12ea\standard\adapter-binding.json`）: `464 B`、SHA-256 **`e3c894ce569ce52cdc2a946a70b09a2dde3f8a72be9b83e6aa33efa8755001eb`**
  - **読み取り専用 GPU probe**（`ro_gpu_qual_probe.exe`, `200,192 B`, SHA-256 `e7fe46ed...` + 3 HIP DLL pin 一致）: `exit 0`、`hipRuntimeGetVersion = 71526333`、`gfx1151`、`integrated = 1`、`D3D12 GetNodeCount() = 1`（注: C++ 診断 driver 自身ではなく本独立 read-only probe の実測）。
  - **`boot-gpu-qualification.json`**（`C:\llama-build\automation\hip-i3c3-b12ea\boot-gpu-qualification.json`）: `3,354 B`、SHA-256 **`759ac871d0e8c284f48bdd888c7beb8963fcd8ba842e21801622a8d654a99310`**。

---

## 3. E-A 新 driver 隔離ビルド・静的検証

- 分離領域: `C:\llama-build\_logs\codex\b1-2e-b1-src` / `b1-2e-b1-build`（固定 base `ce6ce364...` に `hip-i3b1-2.patch` → `B1-2-R2-to-B1-2E-A-driver.patch` を順に `--check` / `apply`、R2 からの変更は `model-load-diag.cpp` 1 ファイルのみ）。
- ビルド時間: `127.037 秒`（`rc = 0`、ABI `static_assert` `sizeof=232 / offsets=56,120,184` PASS）。
- **新 `evox2-model-load-diag.exe`**（未起動 `executed: false`）:
  - サイズ: **`406,528 B`**
  - SHA-256: **`54978090cd85691f20f9d35bafb0aac09b1184fcfb006e244ae20dc40f1a26fe`**（R2 旧 SHA `4366857b...` からの更新確認）
  - `dumpbin /dependents` / `/imports`: **`amdhip64_7.dll` 直接インポートなし（PASS）**。
  - `amdhip64_7.dll` `/exports` 照合: 診断 driver が解決する 7 HIP API（`hipGetDeviceCount`, `hipGetDevice`, `hipGetDevicePropertiesR0600`, `hipRuntimeGetVersion`, `hipDeviceGetPCIBusId`, `hipMemGetInfo`, `hipPointerGetAttributes`）**7/7 存在確認（PASS）**。

---

## 4. 新規 stage (`hip-i3c3-b12ea`)・`model-bin`・rocBLAS 150 pin・PS 5.1 構文・モデルメタデータ

- **新規 stage**: `C:\llama-build\automation\hip-i3c3-b12ea`（ログ root: `C:\llama-build\_logs\codex\hip-i3c3-b12ea`）
- **`model-bin` 構成**（余分ファイル 0、reparse 0）:
  - 新 driver `evox2-model-load-diag.exe` (`406,528 B`, `54978090...`)
  - R2 固定 5 DLL (`ggml-base.dll`, `ggml-cpu.dll`, `ggml-hip.dll`, `ggml.dll`, `llama.dll` — R2 原本からバイト一致コピー)
  - `build-h3n` runtime 固定 8 DLL (`amd_comgr.dll`, `amdhip64_7.dll`, `hipblas.dll`, `libhipblaslt.dll`, `origami.dll`, `rocblas.dll`, `rocm_kpack.dll`, `rocsolver.dll`)
  - **`rocblas\library` 全 150 ファイル**: 合計 **`16,956,915 B`**、全 150 件の相対パス・個別サイズ・SHA-256 を `evidence/rocblas-library-manifest.json` に確定（reparse 0、元 `build-h3n` と全件バイト一致）。
- **PS 5.1 構文検査**（`evidence/ps51-syntax-check.json`）: 全 10 ファイル **`10/10` 構文エラー 0 件（PASS）**。
- **固定モデルメタデータ確認（内容読取なし）**: `C:\llama\models\agentionai\Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf` — サイズ **`93,484,237,760 B`**、`mtime_filetime_100ns = 134331204908906089`、`reparse = false`、ACL は `evox2-runner` 書き込み拒否・読み取り許可。

---

## 5. 現在のメモリ余裕・実行可能性・残存リスク

固定 arena 要求量: **`92,951,820,544 B`**（86.568 GiB）+ 4 GiB 床 = **`97,246,787,840 B`**（90.568 GiB）

| 指標 | 現 boot 実測値 | 開始条件 (`evox2-uma96-load-only-v1`) | 余裕 / 判定 |
|---|---:|---:|---|
| OS 空き物理 RAM (`avail_phys`) | `27,895,341,056 B` (25.98 GiB) | `>= 16.00 GiB` | **+9.98 GiB（充足）** |
| OS 空き Commit (`avail_commit`) | `128,940,916,736 B` (120.09 GiB) | `> 90.57 GiB` | **+29.52 GiB（充足）** |
| HIP `mem_free` | `115,659,599,872 B` (107.72 GiB) | `>= 90.57 GiB` | **+17.15 GiB（充足）** |
| DXGI `LOCAL` slack (`Budget - Usage`) | `118,922,328,064 B` (110.76 GiB) | `>= 90.57 GiB` | **+20.19 GiB（充足）** |
| DXGI `NON_LOCAL` (`Budget / Usage`) | `0 B / 0 B` | `0 / 0` | **一致（充足）** |

- **承認候補 `MODEL-CAPSULE-CANDIDATE.json` 検証**: 未承認状態（`approved: false`, `operator_present: false`, `physical_upper_bound_bytes: null`, `runtime_upper_bound_bytes: null`）では `capsule()` が正常に拒否し、メモリ内ドライランで承認項目を補完した場合は `capsule()` + `model_qualification()`（全 **195 pin**）を 100% PASS することを確認済み。
- **残存リスク**: 物理増分上界・runtime 内部増分上界は未確定（`null`）。単一 86.57 GiB `hipMalloc` の同期区間中の停止不能性、OS 物理 RAM 低下・異常再起動リスクが残るため、在宅中・運用者明示承認のもと 1 回限りで実施する。
