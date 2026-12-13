# Astra 向け実装引継書：HIP-2 / HIP-3 / HIP-5 FAST MMQ 現行製品移植（HIP-5C-2C-E-0）

- **発行工程**: `HIP-5C-2C-E-0`（2026-12-13）
- **対象担当**: Astra（実装フェーズ担当）
- **参照資料**:
  - `PRODUCT-PORTING-PLAN.md`（全体設計・7 分類）
  - `PATCH-DEPENDENCY-MATRIX.md`（パッチ依存・CMake blob 連動・非競合証明）
  - `FILE-CHANGE-MATRIX.tsv`（全 25 ファイル＋除外対象マトリクス）
  - `CUMULATIVE-REGRESSION-PLAN.md`（Gate 0〜Gate 5 累積回帰計画）
  - `OPEN-ITEMS-AND-QUALITY-GATES.md`（未確定事項・品質結果待ち事項）

---

## 1. 着手前ゲート（必読・厳守）

以下 **3 条件がすべて揃うまで製品ソースの変更を開始しないこと**：

1. **品質ゲート確定**: 現在 EVO-X2 で進行中の 50 run 合同品質計測（Qwen4 Vulkan ＋ Qwen3.8 ROCm FAST MMQ OFF/ON、MH-128k・MH-Hard）の結果が確定し、運用者から移植着手 GO が発行されていること。
2. **CMake ハーネス方針の確定**: 運用者から **案 A（推奨：純粋製品版、`GGML_HIP_ROCMFP4_TEST` 除外）** または **案 B（テストハーネス併載版）** の選択承認を得ていること。
3. **固定 SHA の照合**: 作業開始前に GitHub 上の固定基準とローカル作業ツリーが以下と一致していること：
   - 現行製品基準：`a650d641ee99198543697e1e3913c593059721f7`（Tree `f4128aceb1c21881f8cb2ad1db07de11fad789c1`）
   - HIP-2/3 実装基点：`ce6ce3646d7da98b028447b8f42697c78f26f897`（Tree `1328d4e0afec26d294c5d0db3c3830efc5efaf47`）
   - FAST MMQ 実験版：`c161aacf586d6c122795d955f48e7211e15bff12`（Tree `971522d7522d5081dec6ebbcffef4599229b95a6`）

---

## 2. 厳守すべき禁止事項（Do NOT）

1. **実験版からの一括 merge / cherry-pick 禁止**: `c161aacf5` をそのままマージすると、実験専用ハーネス（`tools/evox2/hip2a/*`, `hip3a/*`）、遠隔監督スクリプト（`tools/evox2/experiments/hip2e4/*`）、旧版運用文書（`docs/evox2/automation/*`）が混入する。必ずパッチ `P1`〜`P4` 単位で選別適用する。
2. **TG 直接 dot の混入禁止**: `GGML_HIP_FAST_TG_DIRECT_DOT`（`tools/evox2/experiments/hip-4/direct-dot/hip-fast-tg-direct-dot.patch`）は絶対に混入させない。
3. **FAST MMQ 既定 ON 変更禁止**: `GGML_HIP_FAST_PP_MMQ=1`（完全一致 `"1"`）の明示的 opt-in・既定 OFF を厳守する。`layout::init()` のトークン下限 `16 <= tokens <= 2048` も変更しない。
4. **上流 `b13171` との混在禁止**: 現行製品（`b12651` 系 `a650d641`）への移植に限定し、upstream 再ベースや r6 最適化（`COMMON-005`, `VULKAN-002`, `MTP-*`）を混ぜない。
5. **非対象コードの非改変**: `ggml/src/ggml-vulkan/*`、`ggml/src/ggml-cpu/*`、`ggml/src/ggml-cuda/{mmq.cu,mmid.cu,quantize.cu}`、`src/models/*`、`src/llama-*` は 1 行も変更しない。
6. **実機安全・Git 規則**: 自動 backend-op テスト・`-RunBackendTest` 実行禁止。`git reset --hard` / `git clean` / force push / 無断 push 禁止。

---

## 3. パッチ適用手順（案 A：純粋製品版の場合）

`a650d641ee99198543697e1e3913c593059721f7` から専用作業ブランチ（例：`port/b12651-hip-fast-mmq-202612xx`）を作成し、以下の 4 コミット（または 4 パッチ）を順に適用する。

### Step 1: `P1-HIP2-FAST-CORE`（4 ファイル）
- `ggml/src/ggml-cuda/common.cuh`: `ce6ce364` と同一（`+7` 行、`ggml_hip_rocmfp4_fast_device`）。
- `ggml/src/ggml-cuda/convert.cu`: `ce6ce364` と同一（`+28` 行、4 つの `ggml_get_to_*_cuda` 関数）。
- `ggml/src/ggml-cuda/dequantize.cuh`: `ce6ce364` のうち HIP-2 FAST 部分（`+24` 行：`rocmfp4.h` include、`static_assert`、`rocmfp4_fast_value`、`dequantize_rocmfp4_fast`）。
- `ggml/src/ggml-cuda/ggml-cuda.cu`: `ce6ce364` の HIP-2 部分から以下 5 箇所の `#ifdef GGML_HIP_ROCMFP4_TEST` ブロックのみを除去して適用：
  1. `thread_local int rocmfp4_test_sgemms = 0; ...`（5 行）
  2. `ggml_cuda_mul_mat_cublas_impl` 内の `++rocmfp4_test_sgemms;`（5 行）
  3. `ggml_cuda_mul_mat_id` 内の `++rocmfp4_test_host_reads;` 記録（5 行）
  4. `ggml_cuda_mul_mat_id` 内の `GGML_ASSERT(expert_to_use >= -1 && expert_to_use < ne02);`（テスト限定ガード 5 行）
  5. `rocmfp4_fast_stage_host` 内の `++rocmfp4_test_h2d;` / `++rocmfp4_test_d2h;`（各 3 行）
  - **確認**: `ROCM-002` の `case GGML_TYPE_IQ4_NL:` には一切触れないこと。

### Step 2: `P2-HIP3-FP3-GETROWS`（4 ファイル）
- `ggml/src/ggml-cuda/dequantize.cuh`: `ce6ce364` の HIP-3 FP3 部分（`+25` 行：`rocmfpx.h` include、`static_assert`、`rocmfpx_fp3_value`、`dequantize_rocmfpx_fp3`）。これにより `dequantize.cuh` の最終 blob は `747691f3279e...`（`ce6ce364` と完全一致）となる。
- `ggml/src/ggml-cuda/getrows.cuh`: `ce6ce364` から `#ifdef GGML_HIP_ROCMFP4_TEST` の `extern thread_local` 宣言 4 行を除去した `+10` 行を適用。
- `ggml/src/ggml-cuda/getrows.cu`: `ce6ce364` から `#ifdef GGML_HIP_ROCMFP4_TEST` の 3 箇所（`++fp3_test_get_rows_launches`, `thread_local` 定義, `++fp3_test_get_rows_calls`、計 13 行）を除去した `+31/-2` 行を適用。`case GGML_TYPE_IQ4_NL:` は無変更維持。
- `ggml/src/ggml-cuda/ggml-cuda.cu`: `ce6ce364` の HIP-3 部分（`fp3_get_rows_span`, `fp3_get_rows_storage` [※**`dfc49b218` の `(void)hipGetLastError()` を必ず含めること**], `ggml_hip_fp3_get_rows_supported`, `ggml_cuda_graph_check_compability` の FP3 除外, `ggml_backend_cuda_device_supports_op` の `GGML_TYPE_Q3_0_ROCMFPX`）を適用。

### Step 3: `P3-HIP5-FAST-PP-MMQ`（4 ファイル）
- `ggml/src/ggml-cuda/rocmfp4-fast-mmq.cuh`: `c161aacf5` の blob `9cdad7e61fbd9aa61d1c0f1f032fcc35ed8c6ea5` を完全コピー（`+7` 行）。
- `ggml/src/ggml-cuda/rocmfp4-fast-mmq.cu`: `c161aacf5` の blob `dc0c947998b56decbc3479ea6989167608fe9087` を完全コピー（`+336` 行）。
- `ggml/src/ggml-cuda/ggml-cuda.cu`: `8f0a1a823` と同一の `+5` 行（`#include "rocmfp4-fast-mmq.cuh"` および `ggml_cuda_compute_forward` 先頭の `ggml_hip_rocmfp4_fast_pp_try_mmq` フック）。
- `ggml/src/ggml-hip/CMakeLists.txt`: `a650d641`（blob `35a898e230914a97f43d92ce114ca06ae8057aa1`）の末尾へ、`8f0a1a823` の `if (WIN32)` 6 行のみを追加：
  ```cmake
  if (WIN32)
      # Preserve Q8_1 tie rounding only in the opt-in FAST PP translation unit.
      set_property(SOURCE "${CMAKE_CURRENT_SOURCE_DIR}/../ggml-cuda/rocmfp4-fast-mmq.cu"
          APPEND PROPERTY COMPILE_OPTIONS -fno-fast-math -ffp-contract=off -fhip-fp32-correctly-rounded-divide-sqrt)
  endif()
  ```
  - **必須照合**: `git hash-object --path=ggml/src/ggml-hip/CMakeLists.txt -- ggml/src/ggml-hip/CMakeLists.txt` が **`b34b2a4239ec9978c004e62b021c9c221c034336`** であることを確認する（改行コード LF 厳守）。

### Step 4: `P4-BUILD-DEPENDENCY-AUDIT`（2 ファイル）
- `tools/evox2/build/Evox2.DependencyCache.psm1`:
  - `c161aacf5` の `$reviewedCMakeExceptions` 配列構造を取り込み、`ggml/src/ggml-hip/CMakeLists.txt` の製品版 blob **`b34b2a4239ec9978c004e62b021c9c221c034336`** を許可リストに追加する。
  - 固定上流基準 `$reviewedB12651Baseline = 'f5e6915c28f10330885fcb9243a93ae98d3115ab'` および `ggml/src/CMakeLists.txt` 例外（`cfdb9a0ac0fe698592cf448657fc81bf7d247cdc`）は無変更維持。
  - UTF-8 BOM 付き・予約変数 `$input` 非使用を維持。
- `tools/evox2/build/Test-Evox2DependencyInputs.ps1`:
  - 製品版 `CMakeLists.txt` blob（`b34b2a4239ec9978c004e62b021c9c221c034336`）に対し、①正常通過、②`-ffp-contract=off` → `-ffp-contract=fast` 1 箇所改ざん拒否、③別ベースライン拒否、④未レビュー `CMakeLists.txt` 追加拒否、⑤削除拒否のオフライン回帰テストを追加する。
  - UTF-8 BOM 付き・PowerShell 5.1 互換を維持。

*(※もし運用者が **案 B** を選択した場合は、Step 1〜2 で `#ifdef GGML_HIP_ROCMFP4_TEST` を残し、`tools/evox2/hip2a/*` と `hip3a/*` も移植した上で、`ggml/src/ggml-hip/CMakeLists.txt` の blob `9a308d9276d1661d61402dd3afeef936f690a416` を `c161aacf5` と同一のまま登録する。)*

---

## 4. 実装完了時の静的検証チェックリスト（レビュー提出前）

Astra はコードレビュー提出前に以下すべてを実行・記録すること：

- [ ] `git status --short` がクリーン（意図した 10 ファイルのみ変更・追加）
- [ ] `git diff --check a650d641..HEAD` が 0 エラー（末尾空白・コンフリクトマーカーなし）
- [ ] `git diff a650d641..HEAD` に対する grep で以下すべてが **0 件**：
  - `GGML_HIP_FAST_TG_DIRECT_DOT` / `direct_dot`
  - `GGML_HIP_ROCMFP4_TEST`（案 A の場合）
- [ ] `git diff --name-only a650d641..HEAD` に `ggml/src/ggml-vulkan/`, `ggml/src/ggml-cpu/`, `src/models/`, `docs/evox2/automation/` が **1 件も含まれない**
- [ ] `ggml/src/ggml-hip/CMakeLists.txt` の blob SHA が `b34b2a4239ec9978c004e62b021c9c221c034336`（案 A）と一致
- [ ] `ggml/src/ggml-cuda/rocmfp4-fast-mmq.cu` の blob SHA が `dc0c947998b56decbc3479ea6989167608fe9087` と一致
- [ ] `tools/evox2/build/Evox2.DependencyCache.psm1` および `Test-Evox2DependencyInputs.ps1` の UTF-8 BOM・PowerShell 5.1 構文・`$input` 非使用・単体テスト通過を確認
- [ ] 独立レビュー用アーカイブ（patch、diff、blob 一覧、チェック結果）を作成し、実機ビルド・累積回帰（`CUMULATIVE-REGRESSION-PLAN.md` Gate 1〜5）の着手承認を仰ぐ
