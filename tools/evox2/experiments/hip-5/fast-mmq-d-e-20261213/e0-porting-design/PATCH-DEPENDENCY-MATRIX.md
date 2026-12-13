# PATCH-DEPENDENCY-MATRIX: パッチ依存関係・適用順序・既存最適化非競合マトリクス

- **工程**: `HIP-5C-2C-E-0`（オフライン事前調査・設計）
- **対象ベース**: `a650d641ee99198543697e1e3913c593059721f7`（現行製品基準、`b12651` 系）
- **参照実験版**: `c161aacf586d6c122795d955f48e7211e15bff12`（Tree `971522d7522d5081dec6ebbcffef4599229b95a6`）

---

## 1. パッチ依存グラフ

```mermaid
flowchart TD
    BASE["現行製品基準 a650d641\nCOMMON-001 + ROCmFP4 Core/CPU/Vulkan + ROCM-002"]
    P1["P1-HIP2-FAST-CORE\ncommon.cuh, dequantize.cuh, convert.cu, ggml-cuda.cu"]
    P2["P2-HIP3-FP3-GETROWS\ndequantize.cuh, getrows.cuh, getrows.cu, ggml-cuda.cu"]
    P3["P3-HIP5-FAST-PP-MMQ\nrocmfp4-fast-mmq.cuh/.cu, ggml-cuda.cu, ggml-hip/CMakeLists.txt"]
    P4["P4-BUILD-DEPENDENCY-AUDIT\nEvox2.DependencyCache.psm1, Test-Evox2DependencyInputs.ps1"]
    GATE["累積回帰ゲート\nGate 0..5 (Vulkan/ROCm/F1/品質/MTP/長文/既存回帰)"]

    BASE --> P1
    P1 --> P2
    P1 --> P3
    P2 --> P3
    P3 --> P4
    P4 --> GATE
```

> **依存の根拠**:
> - `P2` は `P1` が `common.cuh` に定義する `ggml_hip_rocmfp4_fast_device(int device)` に依存し、`ggml-cuda.cu` の `ggml_cuda_graph_check_compability` で `rocmfp4_fast_op(node)` と同一 `if` ブロックを共有する。
> - `P3` は `P1` が定義する `ggml_hip_rocmfp4_fast_device` および `rocmfp4_fast_supported`（関数ポインタ渡し）、ならびに `P1` の `rocmfp4_fast_stage_host` フォールバック契約に依存する。
> - `P4` は `P3` 適用後の `ggml/src/ggml-hip/CMakeLists.txt` の最終確定 Git blob SHA を `Assert-Evox2DependencyInputs` へ完全一致登録するため、必ず `P3` の後に適用する。

---

## 2. 移植対象パッチ詳細マトリクス

| パッチ ID | 元コミット（`a650d641..c161aacf`） | 変更ファイル | 前提パッチ | ビルド・ツール依存 | Rollback 影響範囲 |
|---|---|---|---|---|---|
| **`P1-HIP2-FAST-CORE`** | `f19d5c75f`, `a8b8a6ffd`, `5cc54b8c0`（製品コア部のみ、`#ifdef GGML_HIP_ROCMFP4_TEST` 除外） | `ggml/src/ggml-cuda/common.cuh`<br>`ggml/src/ggml-cuda/dequantize.cuh`<br>`ggml/src/ggml-cuda/convert.cu`<br>`ggml/src/ggml-cuda/ggml-cuda.cu` | `a650d641`（`ggml/rocmfp4/rocmfp4.h` 既導入） | CMake 変更なし。`Evox2.DependencyCache.psm1` 変更不要。Windows HIP (`GGML_USE_HIP && _WIN32`) のみ有効 | `P2`, `P3` を先に revert する必要あり |
| **`P2-HIP3-FP3-GETROWS`** | `3febb7e89`, `dfc49b218`（製品コア部のみ、`#ifdef GGML_HIP_ROCMFP4_TEST` 除外） | `ggml/src/ggml-cuda/dequantize.cuh`<br>`ggml/src/ggml-cuda/getrows.cuh`<br>`ggml/src/ggml-cuda/getrows.cu`<br>`ggml/src/ggml-cuda/ggml-cuda.cu` | `P1`（`ggml_hip_rocmfp4_fast_device`、`ggml/rocmfpx/rocmfpx.h` 既導入） | CMake 変更なし。`Evox2.DependencyCache.psm1` 変更不要。Windows HIP のみ有効 | `P3` の `ggml-cuda.cu` コンテキストに影響なし（独立 revert 可） |
| **`P3-HIP5-FAST-PP-MMQ`** | `8f0a1a823`（全 4 ファイル、ただし `CMakeLists.txt` は案 A では `GGML_HIP_ROCMFP4_TEST` 抜き） | `ggml/src/ggml-cuda/rocmfp4-fast-mmq.cuh`<br>`ggml/src/ggml-cuda/rocmfp4-fast-mmq.cu`<br>`ggml/src/ggml-cuda/ggml-cuda.cu`<br>`ggml/src/ggml-hip/CMakeLists.txt` | `P1`（`ggml_hip_rocmfp4_fast_device`, `rocmfp4_fast_supported`）、`P2`（PLE16 実モデル動作前提） | **CMake 再 configure 必須**（`file(GLOB "../ggml-cuda/*.cu")` による新規 `.cu` 検出＋単一 TU 精度フラグ反映）。`P4` なしでは `Invoke-CodexBuild.ps1` の依存監査で停止する | `P4` とセットで単独 revert 可（`P1`/`P2` へ影響なし） |
| **`P4-BUILD-DEPENDENCY-AUDIT`** | `56e4f6dc7`, `ce6ce3646`, `c161aacf5` の監査構造を製品版 blob 向けに統合 | `tools/evox2/build/Evox2.DependencyCache.psm1`<br>`tools/evox2/build/Test-Evox2DependencyInputs.ps1` | `P3`（`ggml/src/ggml-hip/CMakeLists.txt` blob 確定後） | 固定基準 `f5e6915c28f10330885fcb9243a93ae98d3115ab` を維持。`Test-Evox2DependencyInputs.ps1` の alternates テストが参照するコミット SHA に注意 | `P3` なしでも無害（完全 blob 一致時のみ許可）だが、通常は `P3` と対で管理 |

---

## 3. `ggml/src/ggml-hip/CMakeLists.txt` Blob SHA 連動マトリクス

`Invoke-CodexBuild.ps1` が呼び出す `Assert-Evox2DependencyInputs` は、固定上流基準 `f5e6915c28f10330885fcb9243a93ae98d3115ab` に対する `CMakeLists.txt` の差分を **パス＋Git blob SHA 完全一致** で監査する。

| 状態 / 構成 | `ggml/src/ggml-hip/CMakeLists.txt` Git Blob SHA | 内容 | `Evox2.DependencyCache.psm1` の扱い |
|---|---|---|---|
| `a650d641`（現行製品基準） | `35a898e230914a97f43d92ce114ca06ae8057aa1` | 上流 `f5e6915c` と同一（差分 0） | 例外登録不要 |
| `f19d5c75f`（HIP-2A 実験） | `b683a1d32fd8cf8e3bf15a788b16b1f2c083bd76` | `+GGML_HIP_ROCMFP4_TEST`（`hip2a/harness.cpp`） | 実験履歴 blob（互換維持可） |
| `ce6ce3646`（HIP-3 実験） | `aa9d2956cee703af4e7821532a1055f396b3d0ff` | `+hip3a/harness.cpp` | 実験履歴 blob（互換維持可） |
| `c161aacf5`（FAST MMQ 実験 / 案 B） | `9a308d9276d1661d61402dd3afeef936f690a416` | `+hip2a/hip3a` + `WIN32` FAST MMQ 6 行 | 案 B 採用時に必須 |
| **推奨製品版（案 A：純粋製品版）** | **`b34b2a4239ec9978c004e62b021c9c221c034336`** | `a650d641` + `WIN32` FAST MMQ 6 行のみ（`GGML_HIP_ROCMFP4_TEST` 除外） | **案 A 採用時に新規登録が必須** |

> **注意（`Test-Evox2DependencyInputs.ps1`）**: 実験版の `Test-Evox2DependencyInputs.ps1` は、固定コミット `f19d5c75f`, `dfc49b218`, `8f0a1a823` をローカル Git alternates からチェックアウトしてテストする構造を持つ。案 A を採用する場合は、新規製品コミット（またはテスト内生成 fixture）で `b34b2a4239ec9978c004e62b021c9c221c034336` の正常通過・`-ffp-contract=fast` 改ざん拒否・他ベースライン拒否・削除拒否を検証するよう更新する。

---

## 4. 既存製品最適化との接触・非競合マトリクス

| 既存採用済み機能（`a650d641`） | 担当ファイル | `P1`〜`P4` とのファイル重複 | 行・論理競合 | 維持条件・確認観点 |
|---|---|---|---|---|
| **COMMON-001**（分割 PLE16 ローダー） | `src/llama-arch.*`, `src/llama-model-loader.cpp`, `src/models/models.h`, `src/models/qwen4exp.cpp` | **なし（0 ファイル）** | なし | Original / PLE16 両モデルでロード・層配置が不変であること |
| **ROCmFP4/ROCmFPx Core + CPU 経路** | `ggml/rocmfp4/*`, `ggml/rocmfpx/*`, `ggml/include/ggml.h`, `ggml/src/ggml.c`, `ggml/src/ggml-quants.c`, `ggml/src/ggml-cpu/*`, `ggml/src/CMakeLists.txt` | **なし（0 ファイル）**（`dequantize.cuh` がヘッダを `#include` するのみ） | なし | `ggml/src/CMakeLists.txt` blob `cfdb9a0a...` 不変、CPU 経路回帰なし |
| **ROCmFP4 Vulkan** | `ggml/src/ggml-vulkan/*` | **なし（0 ファイル）** | なし | Windows Vulkan Release ビルド成功・`Vulkan0` 列挙・既存 Vulkan 推論不変 |
| **ROCM-002**（`IQ4_NL` `GET_ROWS`＋host 配置制限） | `ggml/src/ggml-cuda/dequantize.cuh`<br>`ggml/src/ggml-cuda/getrows.cu`<br>`ggml/src/ggml-cuda/ggml-cuda.cu` | **3 ファイル共有** | **なし（完全分離）** | `IQ4_NL` 32 要素経路・host 配置拒否・Original `token_embd`/joined PLE の CPU 配置維持・PLE16/Gemma 4 の既存速度維持 |
| **標準ビルド・計測ツール** | `tools/evox2/build/*`, `tools/evox2/automation/*`, `tools/evox2/benchmark/*` | `Evox2.DependencyCache.psm1`, `Test-Evox2DependencyInputs.ps1` のみ | なし（追記・配列化のみ） | `Build-Vulkan.ps1`, `Build-ROCm.ps1`, `Invoke-CodexBuild.ps1`, `Measure-*`, `Invoke-BenchmarkMatrix.ps1` 非改変 |

---

## 5. 明示的除外項目マトリクス（製品移植へ混入禁止）

| 除外 ID | 対象 | 所在 / 状態 | 除外理由 |
|---|---|---|---|
| **`X1-TEST-HARNESS`** | `tools/evox2/hip2a/*`, `tools/evox2/hip3a/*`, および `ggml-cuda.cu`/`getrows.cu`/`getrows.cuh`/`CMakeLists.txt` の `GGML_HIP_ROCMFP4_TEST` | `a650d641..c161aacf` に存在 | 実験単体テスト専用ハーネス・計装カウンタ。製品コードから分離する（案 A 推奨） |
| **`X2-SUPERVISOR-SCRIPTS`** | `tools/evox2/experiments/hip2e4/run_hip2e4_suite.py`, `test_run_hip2e4_suite.py` | `a650d641..c161aacf` に存在 | 実験専用遠隔監督スクリプト。新規遠隔監督は計画に含めない |
| **`X3-DOCS-SYNC`** | `docs/evox2/B12651-ROCMFP4-HIP2*.md`, `docs/evox2/automation/{EVOX2-ENVIRONMENT,KNOWN-ISSUES}.md` | `a650d641..c161aacf` に存在（11/28-29 時点の旧版） | 運用文書正本は GitHub `main`（`7c78766d`）。実験ブランチの旧文書で上書きしてはならない |
| **`X4-DEFERRED-TG-DIRECT-DOT`** | `GGML_HIP_FAST_TG_DIRECT_DOT=1`（`tools/evox2/experiments/hip-4/direct-dot/hip-fast-tg-direct-dot.patch`） | `a650d641..c161aacf` に **未混入**（確認済み） | 未採用（未検証 6 項目残存）。誤混入を厳禁 |
| **`X5-DEFERRED-B13171-REBASE`** | upstream `b13171` 以降への再ベース・r6 最適化群（`COMMON-005`, `VULKAN-002`, `MTP-*`） | `a650d641` 外 | 今回の `b12651` 製品移植と混在させない |
