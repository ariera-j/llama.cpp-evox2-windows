# PRODUCT-PORTING-PLAN: HIP-2 / HIP-3 / HIP-5 FAST MMQ 現行製品移植計画（HIP-5C-2C-E-0）

- **工程**: `HIP-5C-2C-E-0`（現行製品への移植事前調査・設計）
- **作成日**: `2026-12-13`
- **作業範囲**: ThinkPad 上で完結するオフライン調査・設計のみ（EVO-X2 への SSH/SCP、実機確認、ビルド、GPU 起動、製品ソース変更、GitHub push は一切未実施）
- **重要前提**: 本書は **移植設計および判断材料の整理** であり、現在進行中の実モデル品質計測（Qwen4 / Qwen3.8 FAST MMQ OFF/ON、MH-128k・MH-Hard 合同 50 run）の結果を待たずに製品採用または既定 ON を確定するものではない。

---

## 1. 固定基準と参照リポジトリ状態

| 基準項目 | 固定値 / 観測値 | Tree / 備考 |
|---|---|---|
| **対象リポジトリ** | `https://github.com/ariera-j/llama.cpp-evox2-windows/` | 公開読み取り専用クローンで差分・blob を実照合 |
| **現行製品基準** (`codex/vulkan-manifest-cpu-variants-20261124`) | `a650d641ee99198543697e1e3913c593059721f7` | Tree `f4128aceb1c21881f8cb2ad1db07de11fad789c1`（`COMMON-001`・`ROCmFP4 Core/CPU/Vulkan`・`ROCM-002` 採用済み、b12651 系） |
| **HIP-2・HIP-3 実装基点** (`codex/b12651-rocmfp4-hip3a-20261129`) | `ce6ce3646d7da98b028447b8f42697c78f26f897` | Tree `1328d4e0afec26d294c5d0db3c3830efc5efaf47`（`a650d641` の直系子孫、9 コミット進み） |
| **FAST MMQ 実験版** (`experiment/hip-5c-2c-c3-fast-mmq-20261212`) | `c161aacf586d6c122795d955f48e7211e15bff12` | Tree `971522d7522d5081dec6ebbcffef4599229b95a6`（`ce6ce364` の直系子孫、2 コミット進み。`a650d641` から計 11 コミット） |
| **ローカル参照 `rules-main`** | `329bce65e4f5cf9033c577b5eb8ce0af8c7746d6` | `docs: record b13171 Qwen3.8 performance comparison and RAM safety observations` |
| **最新 GitHub `origin/main`** | `7c78766d708a57a5067298755237df86b663bd30` | `rules-main` より 1 コミット先：`tools/evox2/benchmark/configs/qwen4-qwen38-mh128k-mhh-fmmq-20261213.psd1` 追加 |
| **D1 終了記録** | `/srv/evox2-handover/HIP-5C-2C-D1-CLOSEOUT-20261213.zip` | 実測 SHA-256 `565bf39bf076a99138dfa0c596e0bd224190ba178cec68e152669eee0a65a5c9`（CRC OK） |
| **D2 終了記録** | `/srv/evox2-handover/HIP-5C-2C-D-2-CLOSEOUT-20261213.zip` | 実測 SHA-256 `529eed79329614ca22f372178d978b539e8165c1e422c7f4442ec59bff07fa1b`（指定値と一致、CRC OK） |

### 系統関係の確認結果（観測事実）

- `git merge-base a650d641... ce6ce364...` = `a650d641ee99198543697e1e3913c593059721f7`
- `git merge-base ce6ce364... c161aacf...` = `ce6ce3646d7da98b028447b8f42697c78f26f897`
- `git log c161aacf...a650d641...` = **0 コミット**（現行製品側に未取り込みの発散コミットは存在しない）
- `a650d641..c161aacf` の全差分は **11 コミット・25 ファイル** のみであり、**HIP-4 TG 直接 dot（`GGML_HIP_FAST_TG_DIRECT_DOT`）は 1 行も含まれていない** ことを差分全文検索で確認した。

---

## 2. 現在の検証状態と採用境界

| 検証領域 | 状態 | 観測事実（出典） |
|---|---|---|
| 単体 MMQ 性能 | **完了（PASS）** | `balanced512-fixed` `46.16050 -> 6.49930 ms`（**7.1024 倍**、HIP-5C-2C-B-5） |
| 実モデル 32k PP（探索） | **完了（探索）** | `C-4-R7`（29,557 tokens, MTP OFF）：OFF `268.68` -> ON `508.33 tok/s`（**1.891953 倍**、各 1 試行） |
| 再起動後 32k PP（D1-R2） | **中間 PASS（6 試行未完了）** | OFF `268.73`、ON `507.77 / 507.82 tok/s`（第 1 ペア 1.890 倍）。試行 4 は `transfer-heartbeat.json` 読み取り `Permission denied` により停止、試行 5・6 未実施（D1-CLOSEOUT） |
| 統合版 F1 正式 GPU 数値検証 | **完了（PASS）** | `D-2F`（`f1-d2f-20261213-01`）：Stage 1 `1066/1066` 一致（`max_bound_fraction=0.02662`）、全 `26,214,400` 要素有限、出力ハッシュ `d5ce68deba999aa0` が D-2E と一致、Stage 2 `cosine=0.9999933`、56 モジュール census PASS＋追加 26 System32 DLL 運用者承認済み（D2-F1-CLOSEOUT） |
| HIP-2 / HIP-3 累積 23 ケース | **完了（PASS）** | `ce6ce364` にて HIP-2 14/14、HIP-3 9/9 PASS。実モデル全 1,239 テンソル配置監査（`ROCm0` 1,238 / `CPU` 1 / `CPU_Mapped` 0）確認済み |
| 実モデル品質（MH-128k / MH-Hard） | **計測中** | EVO-X2 にて Qwen4 Vulkan ＋ Qwen3.8 ROCm FAST MMQ OFF/ON 合同計測実施中 |
| PPL / MTP ON / 長コンテキスト 64k+ / 製品累積回帰 | **未完了** | 現行製品移植前後での検証が必須（`CUMULATIVE-REGRESSION-PLAN.md` 参照） |

---

## 3. 移植対象 7 分類（`a650d641..c161aacf` 全 25 ファイル＋除外候補）

実験版との差分を一括マージせず、以下 7 分類に厳密選別する。ファイル単位の完全一覧は `FILE-CHANGE-MATRIX.tsv` を参照。

### 分類 1: HIP-2 ROCmFP4 FAST 対応に必須の変更（製品移植対象：`P1`）
- **対象ファイル（4 ファイル、製品コアのみ）**:
  - `ggml/src/ggml-cuda/common.cuh`（`+7` 行）：`ggml_hip_rocmfp4_fast_device(int device)`（`device_count == 1 && device == 0 && cc == GGML_CUDA_CC_OFFSET_AMD + 0x1151`）
  - `ggml/src/ggml-cuda/dequantize.cuh`（`+24` 行）：`rocmfp4.h` 参照、`static_assert`、`rocmfp4_fast_value`、`dequantize_rocmfp4_fast`
  - `ggml/src/ggml-cuda/convert.cu`（`+28` 行）：`ggml_get_to_{fp16,fp32,fp16_nc,fp32_nc}_cuda` の `GGML_TYPE_Q4_0_ROCMFP4_FAST` 分岐
  - `ggml/src/ggml-cuda/ggml-cuda.cu`（約 `+263` 行、テスト計装除外後）：
    - `#include "ggml-cpp.h"`
    - `ggml_cuda_should_fuse_mul_mat` / `ggml_cuda_should_fuse_mul_mat_vec_q` での FAST 融合抑止
    - `rocmfp4_fast_span` / `rocmfp4_fast_storage` / `rocmfp4_fast_supported`
    - `ggml_cuda_mul_mat` の FAST F32 cuBLAS/rocBLAS 経路
    - `ggml_cuda_mul_mat_id_needs_sync`（FAST で `true`）・`ggml_cuda_mul_mat_id`（MMQ/MMVQ バイパス、host `ids` 読取、`-1` sentinel ゼロ行処理、sorted slice F32 cuBLAS/rocBLAS 呼出）
    - `rocmfp4_fast_op` / `rocmfp4_fast_stage_host` および `ggml_cuda_compute_forward` の host staging フック
    - `ggml_cuda_graph_check_compability`（FAST の HIP Graph capture 除外）、`ggml_cuda_graph_evaluate_and_capture`（staged host input の assert 緩和）、`ggml_backend_cuda_device_supports_op`（`MUL_MAT` / `MUL_MAT_ID`）
- **特徴**: すべて `#if defined(GGML_USE_HIP) && defined(_WIN32)` ガード内に閉じており、CUDA / Linux ROCm / Vulkan / CPU へ一切影響しない。

### 分類 2: HIP-3 FP3 関連変更（製品移植対象：`P2`）
- **対象ファイル（4 ファイル、製品コアのみ）**:
  - `ggml/src/ggml-cuda/dequantize.cuh`（`+25` 行）：`rocmfpx.h` 参照、`static_assert`、`rocmfpx_fp3_value`、`dequantize_rocmfpx_fp3`
  - `ggml/src/ggml-cuda/getrows.cuh`（`+10` 行、テスト extern 除外後）：`ggml_hip_fp3_get_rows_width`（幅 `32` または `160` のみ許可）、`ggml_hip_fp3_get_rows_supported` 宣言
  - `ggml/src/ggml-cuda/getrows.cu`（`+31/-2` 行、テストカウンタ除外後）：`case GGML_TYPE_Q3_0_ROCMFPX:`（F32 出力のみ）、`get_rows_cuda_impl` 分離と `get_rows_cuda` の storage metadata 必須 assert、`ggml_cuda_op_get_rows` の実行時 support assert
  - `ggml/src/ggml-cuda/ggml-cuda.cu`（`+129` 行、`dfc49b218` の `(void)hipGetLastError()` 修正を含む）：`fp3_get_rows_span`、`fp3_get_rows_storage`（unified memory 時の `hipPointerGetAttributes` とエラークリア含む）、`ggml_hip_fp3_get_rows_supported`、`ggml_cuda_graph_check_compability`（FP3 `GET_ROWS` 除外）、`ggml_backend_cuda_device_supports_op`（`GGML_OP_GET_ROWS` の `GGML_TYPE_Q3_0_ROCMFPX`）
- **必要性**: Qwen3.8-Flash-Next ROCmFP4 FAST PLE16 の 16 個の FP3 head（PLE16 分割テンソル）を `ROCm0` 上で `GET_ROWS` 実行するために必須。

### 分類 3: HIP-5 FAST MMQ 本体（製品移植対象：`P3`、明示的 opt-in・既定 OFF）
- **対象ファイル（4 ファイル）**:
  - `ggml/src/ggml-cuda/rocmfp4-fast-mmq.cuh`（新規 `+7` 行）：`ggml_hip_rocmfp4_fast_pp_try_mmq` 宣言
  - `ggml/src/ggml-cuda/rocmfp4-fast-mmq.cu`（新規 `+336` 行）：
    - 環境変数 `GGML_HIP_FAST_PP_MMQ=1`（完全一致 `"1"`、未指定時ゼロオーバーヘッドで即 `false`）および任意ログ `GGML_HIP_FAST_PP_MMQ_LOG=1`
    - 厳格 guard：`GGML_CUDA_FORCE_CUBLAS` 未定義、`!unified()`、`ggml_hip_rocmfp4_fast_device`、`physical_device_count == 1`、`warp_size == 32`、`gcnArchName` が `"gfx1151"`、`16 <= T <= 2048`、`K=640, M=2560, E=512, S=10`、`ids->nb[1] == 40 || 2048`、全 4 テンソルが device buffer かつ非エイリアス、`rocmfp4_fast_supported(dst, ctx.device, true)`
    - `ctx.stream()` および `ggml_cuda_pool_alloc<uint8_t>` による 0 同期・RAII scratch 管理（`T=1024` で `11,891,968 B`）
    - 4 カーネル：`fast_mmq_group_ids_tiled` → `fast_mmq_zero_sentinels` → `fast_mmq_quantize_q8_1` → `fast_mmq_gemm_wmma`（`#if !__HIP_DEVICE_COMPILE__ || defined(__gfx1151__)`）
  - `ggml/src/ggml-cuda/ggml-cuda.cu`（`+5` 行）：`#include "rocmfp4-fast-mmq.cuh"` および `ggml_cuda_compute_forward` 先頭フック
  - `ggml/src/ggml-hip/CMakeLists.txt`（`+6` 行）：`if (WIN32)` 内で `rocmfp4-fast-mmq.cu` 単体のみに `-fno-fast-math -ffp-contract=off -fhip-fp32-correctly-rounded-divide-sqrt` を付与（`#if defined(__FAST_MATH__) #error` との契約および `Q8_1` 0.5 丸めタイ一致の維持に必須）

### 分類 4: 依存キャッシュ・ビルド監査に必要な変更（製品移植対象：`P4`）
- **対象ファイル（2 ファイル）**:
  - `tools/evox2/build/Evox2.DependencyCache.psm1`：`Assert-Evox2DependencyInputs` の `$reviewedCMakeExceptions` 配列化と、製品版 `ggml/src/ggml-hip/CMakeLists.txt` の正確な blob SHA 例外登録。
  - `tools/evox2/build/Test-Evox2DependencyInputs.ps1`：新規許可 CMake blob の正常通過・1 文字改ざん拒否・他ベースライン拒否・削除拒否のオフライン回帰テスト追加。
- **重要設計分岐（`CMakeLists.txt` blob SHA）**:
  - **推奨（案 A：純粋製品版）**: `ggml/src/ggml-hip/CMakeLists.txt` から `GGML_HIP_ROCMFP4_TEST` ブロック（5 行）を除外し、FAST MMQ の `WIN32` コンパイルオプション（6 行）のみを `a650d641` の `CMakeLists.txt`（blob `35a898e230914a97f43d92ce114ca06ae8057aa1`）へ追加する。この場合の正確な Git blob SHA は **`b34b2a4239ec9978c004e62b021c9c221c034336`** となる（オフライン計算で確認済み）。`Evox2.DependencyCache.psm1` にこの blob を登録する。
  - **代替（案 B：テストハーネス併載版）**: `GGML_HIP_ROCMFP4_TEST`（既定 OFF）を製品ツリーに残す場合、`CMakeLists.txt` の blob SHA は `c161aacf5` と同一の **`9a308d9276d1661d61402dd3afeef936f690a416`** となる。ただし実験ハーネス（`tools/evox2/hip2a/*`, `hip3a/*`）と `#ifdef GGML_HIP_ROCMFP4_TEST` が製品ブランチに混在するため、原則として **案 A を推奨** する。

### 分類 5: 既存 Vulkan／ROCm 最適化との共通部分・競合部分（調査結果：競合 0 件）
- **`COMMON-001`（PLE16 ローダー）**: `src/models/qwen4exp.cpp`, `src/llama-model-loader.cpp`, `src/models/models.h`, `src/llama-arch.*` は `a650d641` に既導入であり、`a650d641..c161aacf` で一切変更なし。
- **`ROCmFP4/ROCmFPx Core + CPU 経路`**: `ggml/rocmfp4/*`, `ggml/rocmfpx/*`, `ggml/src/ggml.c`, `ggml/src/ggml-quants.c`, `ggml/src/ggml-cpu/*`, `ggml/src/CMakeLists.txt`（blob `cfdb9a0ac0fe698592cf448657fc81bf7d247cdc`）は `a650d641` に既導入であり、HIP-2/3 はヘッダ参照のみ。一切変更なし。
- **`ROCmFP4 Vulkan`**: `ggml/src/ggml-vulkan/*` は `a650d641..c161aacf` で変更 0 行。Vulkan ビルド・シェーダー生成への影響なし。
- **`ROCM-002`（`IQ4_NL` `GET_ROWS`＋host 配置制限）**: 3 ファイル（`dequantize.cuh`, `getrows.cu`, `ggml-cuda.cu`）を共有するが、**行重複・論理競合は完全にゼロ**：
  - `dequantize.cuh`: ROCM-002 は L407-424（`IQ4_NL`）、HIP-2/3 はファイル先頭 L4-52（FAST/FP3）。
  - `getrows.cu`: ROCM-002 は `case GGML_TYPE_IQ4_NL:`、HIP-3 は直前の `case GGML_TYPE_Q3_0_ROCMFPX:` と `get_rows_cuda_impl` 分離のみ。
  - `ggml-cuda.cu`: ROCM-002 は `GGML_OP_GET_ROWS` の `case GGML_TYPE_IQ4_NL:`、HIP-3 は同 `switch` の `case GGML_TYPE_Q3_0_ROCMFPX:`。
- **ホスト staging と FAST MMQ の実行順序**: `ggml_cuda_compute_forward` では `ggml_hip_rocmfp4_fast_pp_try_mmq` が `rocmfp4_fast_stage_host` より先だが、`fast_pp::reject()` が全 4 テンソルに device buffer を要求するため、host buffer 時は必ず `reason="buffer"` で `false` を返し、`rocmfp4_fast_stage_host` へ安全にフォールバックする。

### 分類 6: 実験専用コード・監督・計測コード（製品移植から除外：`X1`〜`X3`）
- `tools/evox2/hip2a/{cases.inc,fixtures.py,harness.cpp}`（HIP-2 単体テストハーネス、787 行）
- `tools/evox2/hip3a/{README.md,cases.inc,fixtures.py,harness.cpp}`（HIP-3 単体テストハーネス、709 行）
- `tools/evox2/experiments/hip2e4/{run_hip2e4_suite.py,test_run_hip2e4_suite.py}`（HIP-2E4 遠隔監督スクリプト、1,619 行）
- `ggml/src/ggml-cuda/{ggml-cuda.cu,getrows.cu,getrows.cuh}` および `ggml/src/ggml-hip/CMakeLists.txt` 内の `#ifdef GGML_HIP_ROCMFP4_TEST` 計装・ハーネス組込（計約 38 行）
- `docs/evox2/B12651-ROCMFP4-HIP2*.md` および `docs/evox2/automation/{EVOX2-ENVIRONMENT.md,KNOWN-ISSUES.md}` の実験ブランチ旧同期（運用文書正本は GitHub `main` から別途ルールに従い同期）

### 分類 7: 未採用または保留中の変更（製品移植に絶対含めない：`X4`〜`X5`）
- **HIP-4 TG 直接 dot（`GGML_HIP_FAST_TG_DIRECT_DOT=1`）**: 未検証 6 項目残存のため非採用。`a650d641..c161aacf` に未混入を確認済み。
- **FAST MMQ 既定 ON への変更**: 品質計測・PPL・MTP ON・累積回帰完了まで禁止。既定 OFF（`GGML_HIP_FAST_PP_MMQ=1` opt-in）を維持。
- **上流 `b13171` への再ベース**: 現行製品（b12651 系）移植と完全分離。
- **r6 系最適化（`COMMON-005`, `VULKAN-002`, `MTP-DENSE/NOOP/Stage-B/flatten`）**: 今回スコープ外。
- **FAST MMQ カーネル追加最適化（VGPR 256/spill 3 改善・`T < 16` 拡張等）** および **新規遠隔監督システム開発**: 独立 BACKLOG。

---

## 4. 移植設計とパッチ適用順序

現行製品基準 `a650d641ee99198543697e1e3913c593059721f7` から新規作業ブランチ（例：`port/b12651-hip-fast-mmq-202612xx`）を作成し、以下の 4 パッチを **厳密な順序** で適用する。

| 順序 | パッチ ID | 内容 | 対象ファイル数 | 独立ビルド・検証単位 |
|---|---|---|---:|---|
| 1 | **`P1-HIP2-FAST-CORE`** | HIP-2 ROCmFP4 FAST F32 展開・SGEMM・host staging（テスト計装除外） | 4 | ROCm/Vulkan ビルド、FAST 4k/32k（FAST MMQ なし） |
| 2 | **`P2-HIP3-FP3-GETROWS`** | HIP-3 FP3 `GET_ROWS`（`dfc49b218` 修正込み、テスト計装除外） | 4 | ROCm/Vulkan ビルド、PLE16 全層 GPU 配置確認 |
| 3 | **`P3-HIP5-FAST-PP-MMQ`** | FAST PP MMQ 本体＋`CMakeLists.txt` 単一 TU 精度フラグ（既定 OFF） | 4 | CMake 再 configure 必須、FAST MMQ OFF/ON 切替・F1 検証 |
| 4 | **`P4-BUILD-DEPENDENCY-AUDIT`** | `Evox2.DependencyCache.psm1` 新規 CMake blob 例外登録＋監査テスト更新 | 2 | `Test-Evox2DependencyInputs.ps1`、`-PreflightOnly -Offline` |

### 設計上の不変条件（必須ガード）
1. **明示的 opt-in・既定 OFF**: `GGML_HIP_FAST_PP_MMQ=1` 未指定時は `ggml_hip_rocmfp4_fast_pp_try_mmq` が即 `false` を返し、既存の HIP-2 経路（F32 展開＋SGEMM）と完全同一動作とする。
2. **現行製品機能の完全維持**: Vulkan（`ROCmFP4 Vulkan`）、ROCm（`ROCM-002` `IQ4_NL` `GET_ROWS`）、CPU 経路、`COMMON-001`（PLE16／Original 両対応）、Gemma 4 の既存動作を一切変更しない。
3. **非対象コードの完全隔離**: `ggml-vulkan`、`ggml-cpu`、`mmq.cu`、`mmid.cu`、`quantize.cu`、`src/models/*` を 1 行も変更しない。
4. **C-1 設計書と C-2 実装のトークン下限差の明記**: C-1 設計書は `2 <= T <= 2048` と記載していたが、検証済み C-2 実装（`8f0a1a823`、`rocmfp4-fast-mmq.cu:68`）は **`16 <= T <= 2048`** である。これにより `T=1`（TG）だけでなく `T=2..15`（MTP ON 検証ステップ `T=2..3` を含む）も安全に既存経路へフォールバックする。移植時は検証済み実装 **`16 <= T <= 2048`** をそのまま維持し、変更しない。
5. **非有限値 / 不正 ID 時の `__trap()` の扱い**: `rocmfp4-fast-mmq.cu` の `fast_mmq_quantize_q8_1` は不正ルーティング ID または NaN/Inf 入力時に `__trap()` を呼ぶ設計である（`D-2F` 正常入力で 0 件確認済み）。異常入力時に GPU ハング・リセットを誘発し得るため、異常入力を流す広範テストを行わない現行安全規則を維持し、将来的な host/flag 報告化は独立検討項目として `OPEN-ITEMS-AND-QUALITY-GATES.md` に記録する。

---

## 5. 製品採用までのゲート順序

1. **品質ゲート（現在進行中）**: 50 run 合同品質計測（MH-128k / MH-Hard）の結果確定・評価
2. **移植実装（Astra 引継）**: 品質ゲート通過＋運用者承認後、`a650d641` 上に `P1`→`P4` を適用（案 A / 案 B は運用者確定）
3. **累積回帰検証**: `CUMULATIVE-REGRESSION-PLAN.md` の Gate 0〜Gate 5（Vulkan/ROCm ビルド、F1、PPL、MTP OFF/ON、長コンテキスト、Original/PLE16/Gemma 4、既存最適化退行確認）を運用者ローカル手動実行を基本として実施
4. **製品採用判断**: 全ゲート結果を踏まえて運用者が製品ブランチ採用を判断（FAST MMQ 既定値は opt-in 既定 OFF を維持し、既定 ON 変更は別途判断）
