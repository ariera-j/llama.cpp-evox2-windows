# OPTIMIZATION-CANDIDATES: 既存 HIP コード流用調査と高速化候補の比較・優先順位

本書は、`main`（`36913ed92a840b62c28ddece5c1702494c0047e8`）の `ggml/src/ggml-cuda/` および `HIP-5A` 検証済みソースに基づき、5 候補（C-1〜C-5）の流用可能性・リスク・優先順位を整理する。未計測のボトルネック割合や改善倍率は断定しない。

---

## 1. 既存 HIP コードの流用可能性（調査 C）

### C-1. F16 展開＋混合精度 GEMM

- **既存コード**:
  - FAST F16 変換カーネル: `HIP-5A-SOURCE-TRACE.md` より `ce6ce3646` の `convert.cu` に連続・非連続ともに登録済み。
  - BLAS 実装: `ggml-cuda.cu:1464-1690`（`36913ed`、`ce6ce3646` 同系統）の `batched_mul_mat_traits<GGML_TYPE_F16>` および `ggml_cuda_mul_mat_cublas_impl<GGML_TYPE_F16>`。
  - HIP マッピング: `vendors/hip.h:14-48` で `cublasGemmEx -> hipblasGemmEx`、`CUDA_R_16F -> HIPBLAS_R_16F`、`CUDA_R_32F -> HIPBLAS_R_32F`。
- **重要な制約（ソース確認済み）**:
  - 既存の `batched_mul_mat_traits<GGML_TYPE_F16>` は `compute_type = CUBLAS_COMPUTE_16F` であり、さらに `prefer_f32_output`（`ggml-cuda.cu:1581-1582`）は `VOLTA || RDNA4 || CDNA` のみ true で、**RDNA3 / RDNA3.5（`gfx1151`）では false** となる。そのまま使うと F16 累積＋F16 一時出力（`dst_temp`）＋F32 変換になり、F32 累積契約から外れる。
  - F16 A / F16 B / F32 累積 / F32 出力（`hipblasGemmEx`）を使うには FAST PP 専用の呼び出し分岐が必要。また活性値 `X` も F16 化が必要（`src1` を `get_rows_cuda` 時に F16 変換するか、別変換する）。
- **数値精度**:
  - FAST 重み復号値（4,096 通り、最小非ゼロ `2^-10`、最大 `2240`）は binary16 で厳密表現可能（`HIP-5A-REPORT.md` 検証済み）。
  - 一方、活性値 `X` の F16 丸め・overflow/subnormal・積和順差は誤差源となり、既存 PP-A0 の厳密 F32 契約はそのままでは通らない（F16 入力丸め参照の別定義が必要）。
- **論理データ量**: 重みの展開書込＋GEMM A 読取は `6.711 GB/op -> 3.355 GB/op` へ半減（論理量であり実測 2 倍化を意味しない）。512 回の展開・512 回の GEMM 呼出・2 回の同期は残存する。
- **要実機確認**: TheRock 10.0.0（`hipblas.dll 3.6.0.0`）`gfx1151` で `hipblasGemmEx(F16, F16 -> F32, compute F32)` が正常動作し、`N=20` 等の小 N で `hipblasSgemm` より高速な Tensile カーネルが選ばれるか。

### C-2. Batched / Grouped GEMM・Expert Grouping 改善

- **既存コード**:
  - `ggml-cuda.cu:1629-1683`: `cublasGemmStridedBatchedEx` / `cublasGemmBatchedEx`（`k_compute_batched_ptrs` でポインタ配列生成）。
  - `mmid.cu:27-128`: `mm_ids_helper`（GPU 上で expert ごと 1 warp が `ids` を走査して `ids_src1`, `ids_dst`, `expert_bounds` を生成）。
- **評価**:
  - **CPU grouping の `O(E·R) -> O(E+R)` 化**: 実装規模「極小」、既存 F32 数値契約を 100% 維持。`balanced512-fixed` の 5,242,880 回比較を約 10,240 回（512 分の 1）へ削減可能。ただしホスト同期 2 回と 512 GEMM 呼出は残る。
  - **Batched GEMM（`hipblasSgemmBatched` / `hipblasGemmBatchedEx`）**: 同一 `N` のみバッチ化できるため、`balanced512-fixed`（全 512 expert が `N=20`）では成立するが、**実モデルの不均一な `n_e` 分布**（`hot8` の `1024/773/1` 等）ではバケット化やパディングが必要になる。
  - **メモリとのトレードオフ**: バッチ数 `B` 個の expert を同時展開するため、F32 重み一時領域が `6.25 MiB × B` へ増大する（`B=16` で `100 MiB`、`B=512` 全一括では `3.2 GiB` となり PP-A0 2 GiB 予算を超過・L2/MALL 圧迫）。

### C-3. FAST F32 デコード高速化

- **既存コード**: `convert.cu` / `dequantize.cuh:4-30`（`ce6ce3646`）、`hip-fast-tg-direct-dot.patch:51-58`（`dequantize_rocmfp4_fast`）。
- **評価**:
  - 現行は 1 thread が nibble pair を復号し F32 2 値を store。同一 32 要素ブロック内でスケール `e`（byte 16）の復号を重複評価している点や、17 B stride のベクトル化・wave32 協調ロードに改善余地がある。
  - ただし、展開書込 `3.355 GB/op`・SGEMM A 読取 `3.355 GB/op`・512 SGEMM API・2 回同期は一切減らないため、単独での改善上限は限定的。

### C-4. FAST 専用 MMQ / WMMA 等の融合演算

- **既存コード（`36913ed` 直接確認）**:
  - **RDNA3 / RDNA3.5 MMQ 選択ゲート**: `mmq.cu:445-472` — `amd_wmma_available(cc)` かつ `GGML_CUDA_CC_IS_RDNA3(cc)` で **`n_experts >= 64` なら無条件で MMQ を選択**（コメント明記: *"High expert counts are almost always better on MMQ due to the synchronization overhead in the cuBLAS/hipBLAS path"*）。
  - **RDNA3.5 タイル最適化**: `mmq.cu:197-202` — `ncols_opt = ceil(ne12 * n_expert_used / ne02)` で平均列数（`balanced512-fixed` では `20`）に合わせてタイル幅 `J_best` を選択。`mmq-config-rdna3-5.cuh:263-274` の `MXFP4` 設定では `I=64, J=32, nthreads=128, occupancy=2` が選ばれる。
  - **17 B ブロックの既存タイルローダー**: `mmq-load-tiles.cuh:1584-1649` の `ggml_cuda_mmq_load_tiles_mxfp4`。`block_mxfp4`（17 B, 32 値, 1 scale byte）は `block_rocmfp4_fast`（17 B, 32 値, `uint8_t qs[16]; uint8_t e;`）と同一サイズ・同一 `QK=32, QR=2, QI=4` であり、`get_int_b1(bxi->qs, kqsx)`（非整列安全 1-byte load）と `get_int_from_table_16(aux_q4, kvalues_*)`（4-bit → signed `int8` LUT）、`x_df[...] = scale_to_fp32(bxi->e)` の骨格をそのまま流用可能。
  - **RDNA3.5 `int8` WMMA 演算と直接 writeback**: `mmq.cuh:834-839` が `ggml_cuda_mmq_vec_dot_q8_0_q8_1_mma<..., MMQ_Q8_1_DS_LAYOUT_D4>`（`mma.cuh:1467-1484` の `__builtin_amdgcn_wmma_i32_16x16x16_iu8_w32` を使用）と `ggml_cuda_mmq_write_back_mma` を結線済み。
  - **GPU grouping と `Q8_1` 量子化**: `mmq.cu:284-352` が `ggml_cuda_launch_mm_ids_helper` → `quantize_mmq_q8_1_cuda` → `ggml_cuda_mul_mat_q_switch_type` の **3 カーネル・0 ホスト同期** で完結。
- **新規追加・修正が必要な箇所（明確な境界）**:
  1. `GGML_TYPE_Q4_0_ROCMFP4_FAST` の MMQ 型登録（`mmq.cu`, `mmq.cuh`, `mmq-config-rdna3-5.cuh`, `CMakeLists.txt` の template 展開、`ggml-cuda.cu` の早期分岐・`needs_sync` 解除）。
  2. `ggml_cuda_mmq_load_tiles_rocmfp4_fast`（`load_tiles_mxfp4` からの派生、`kvalues_rocmfp4` と `ue4m3_to_fp32` を使用、`K` 末尾境界安全確認）。
  3. **`mm_ids_helper`（`mmid.cu:52,78`）の `-1` skip sentinel 対応**（現行は `expert_used < expert` で `-1` を誤加算するため、FAST 専用の sentinel 除外とスキップ行のゼロ初期化が必要）。
  4. 数値契約: `Q8_1` 活性値量子化（32 要素単位 `int8`＋scale）へ変わるため、既存 FP64 F32 参照とは別に `Q8_1` 参照と実モデル品質検証が必要。

### C-5. Vulkan R5 高速経路の移植

- 調査 B のとおり、Vulkan R5 の高速化の核心（GPU grouping＋`Q8_1` 活性値＋17 B packed タイル内 `int8` LUT 復号＋整数 dot 融合＋直接 writeback）は、**HIP 側では C-4（既存 MMQ 骨格への型追加）と機能的に一致**する。
- **転用できる要素**: `kvalues_rocmfp4`（`int8`）＋単一 `ue4m3_to_fp32` スケールの融合設計、`count_experts.comp` の `O(E+R)` GPU histogram/scan 発想（`mm_ids_helper` の `O(E·R)` 走査がボトルネックになった場合の改善案として有用）。
- **転用困難・不要な要素**: GLSL / SPIR-V 固有の descriptor set・`dotPacked4x8EXT` 記述（HIP 側はより高スループットな RDNA3.5 `int8` WMMA を使う方が自然）。
- よって **C-5 は独立候補とせず C-4 に統合評価**する。

---

## 2. 高速化候補の比較表

| 評価項目 | C-4（C-5 統合）: FAST MMQ (`Q8_1`+WMMA) | C-1: F16 展開＋混合精度 `hipblasGemmEx` | C-2: Grouping 改善＋Batched GEMM | C-3: F32 デコード単体最適化 |
|---|---|---|---|---|
| **実装規模** | **中〜大**（`MXFP4` 骨格流用で完全新規より小、但し `mm_ids_helper` `-1` 対応と template 登録要） | **中**（既存 F16 converter 流用、F32 acc/out 用 `GemmEx` 分岐＋活性値 F16 化） | **小**（CPU `O(E+R)` のみ）〜**中**（小バッチ化/GPU grouping） | **小**（`convert.cu` / `dequantize.cuh` 局所修正） |
| **流用可能な既存コード** | `mmq.cu`, `mmq.cuh`, `mmq-load-tiles.cuh` (`MXFP4`), `mmq-config-rdna3-5.cuh`, `mma.cuh`, `mmid.cu`, `quantize.cu` (`36913ed`) | `convert.cu` (FAST F16), `ggml-cuda.cu:1464-1690`, `vendors/hip.h` | `ggml-cuda.cu:1629-1683, 2912-2956`, `mmid.cu` | `convert.cu`, `dequantize.cuh`, `hip-fast-tg-direct-dot.patch` |
| **対象処理（削減対象）** | **グローバル重み展開（6.711 GB/op）、512×2 起動、2 回ホスト同期、sorted X/Y（125 MiB）すべて** | 論理重み展開書込＋読取を半減（`6.711 -> 3.355 GB/op`） | CPU 比較 `5.24M -> 10k`（小構成）、起動数削減（バッチ化時） | F32 展開カーネル内部の演算・ロード効率のみ |
| **期待効果（構造・論理根拠）** | **最大**（Vulkan R5 と同等の 3 dispatch・展開 0 B 構造＋RDNA3.5 WMMA） | **中**（重み帯域半減＋F16 WMMA 利用可能性。但し 512 起動・2 同期残存） | **限定的〜中**（ホスト律速時のみ有効。重み展開 6.711 GB/op は不変） | **小**（展開書込・SGEMM・起動・同期は不変） |
| **数値精度リスク** | **中**（`Q8_1` 活性値量子化誤差。別参照契約と実モデル品質検証が必須） | **低〜中**（重みは binary16 厳密一致、活性値 F16 丸め誤差あり） | **なし**（CPU `O(E+R)` は F32 完全一致。バッチ化は加算順差の確認要） | **極低**（F32 契約維持、bit 検証可能） |
| **メモリ使用量（1 op scratch）** | **大幅減**（`131.33 MiB -> ~11.3 MiB`、`Q8_1` + map のみ） | **微減〜同等**（重み `6.25 -> 3.125 MiB`、但し F16 X/dst 変換領域に注意） | CPU 改善は不変。バッチ化は `6.25 MiB × B` 増加（全一括は `3.2 GiB` で不可） | 不変（`131.33 MiB`） |
| **gfx1151 適合性** | `RDNA3_5` config・WMMA builtin はソース確認済み。**実機発火・性能は要実測** | `hipblasGemmEx` F16/F32 の Tensile 選択・速度は**要実測** | CPU 改善は依存なし。Batched GEMM 性能は**要実測** | wave32 最適化は**要実測** |
| **検証負荷** | 中〜高（新規 DLL ビルド、`Q8_1` 参照検証、PP-A0 `balanced`+`hot8`、実モデル品質） | 中（新規 DLL ビルド、F16 参照検証、PP-A0 比較） | 低（CPU 改善のみなら既存 PP-A0 契約そのまま） | 低（既存 PP-A0 契約そのまま） |
| **製品統合リスク** | `GGML_TYPE_Q4_0_ROCMFP4_FAST` 専用ガード＋`mm_ids_helper` 分離で他型への非干渉を維持可能 | FAST PP 専用分岐に限定すれば他型への影響なし | FAST PP 専用に限定すれば他型への影響なし | 共有 converter 変更時は TG 等への影響確認要 |

---

## 3. 最終選定（条件付き優先順位）

1. **最優先の区間計測**: 実装に着手する前に、`HIP-5C-2B`（定常ベースライン確定）と `HIP-5C-2C`（最小限の粗粒度区間計測）で `46.5 ms` の支配項を確定する。
2. **最初に試す高速化候補（第 1 候補）**: **C-4（C-5 統合）: 既存 HIP MMQ への `GGML_TYPE_Q4_0_ROCMFP4_FAST` 追加**
   - 選定理由: 32k PP を `260 -> 350〜422 tok/s` 級へ引き上げるには、F32 展開往復（6.711 GB/op）・512×2 起動・2 回同期のいずれか 1 つだけでは不十分な可能性が高く、C-4 はこれらを構造的に一括解消できる唯一の候補であり、かつ既存 `MXFP4` MMQ + RDNA3.5 WMMA 実装の大部分を流用できるため。
3. **代替候補（第 2 候補）**: **C-1: F16 展開＋混合精度 `hipblasGemmEx`（F16 A/B, F32 acc/out）**
   - 選定理由: C-4 より実装変更範囲が小さく、FAST 重みの binary16 厳密性を活かせる。
4. **優先度を下げる候補**:
   - **C-3（F32 デコード単体最適化）**: 展開以外の支配要因が残るため。
   - **C-2 の全 expert Batched GEMM**: VRAM 膨張と不均一 `n_e` 非適合のため。
5. **区間計測結果による優先順位変更条件**:
   - **条件 A**: `cpu_group_ns`（CPU `O(E·R)` ループ）または `id_d2h` が op 全体の **15% 以上** を占める場合 → C-4 の前に **C-2（CPU `O(E+R)` 化）** を最小先行パッチとして独立適用・計測する（実装小・F32 完全互換）。
   - **条件 B**: `512 expert の dequant + SGEMM` が支配的で、かつ C-4 の `Q8_1` 精度検証を後回しにして短期で F32 近似の比較値を得たい場合 → **C-1（F16 展開＋`GemmEx`）** を先行試作する。
   - **条件 C**: `512 expert` 区間が支配的で、かつ `dequant` より `SGEMM`＋launch gap が大きい場合 → 予定どおり **C-4（FAST MMQ）** を最優先で進める。
