# CODE-PATHS: 現行 FAST HIP PP 経路と FAST Vulkan R5 経路の実装追跡

本書は、ソースコードから確認した事実（`main` `36913ed92a840b62c28ddece5c1702494c0047e8` 直接読取、および `HIP-5A` 検証済みトレース・`HIP-4` パッチ原文）を区別して記録する。

---

## 1. 現行 FAST HIP PP 演算経路（調査 A）

### 1.1 参照元

- HIP-2/3 累積実装: `ce6ce3646d7da98b028447b8f42697c78f26f897`（`tools/evox2/experiments/hip-5/static-pp/HIP-5A-SOURCE-TRACE.md`、および `tools/evox2/experiments/hip-4/direct-dot/hip-fast-tg-direct-dot.patch` / `tools/evox2/experiments/hip-4/diagnostics/v2/hip-fast-tg-profile.patch` の原文コンテキストから確認）
- PP-A0 実験ハーネス: `tools/evox2/experiments/hip-5/pp-a0-offline/pp-a0/gpu.cpp`（`36913ed` 直接読取）
- FAST ブロック定義: `ggml/rocmfp4/rocmfp4.h:21-46`（`36913ed` 直接読取）

### 1.2 上位 dispatch から FAST 演算までの呼び出し経路

```text
ggml_backend_cuda_graph_compute (ggml-cuda.cu:5959)
  └─ HIP Graph capture 判定 (ggml-cuda.cu:3694-3742, 5917-6045)
       ※ 非空 FAST MM/ID または FP3 GET_ROWS を含む split は明示除外
  └─ ggml_cuda_compute_forward (ggml-cuda.cu:3201)
       ├─ [1] host X/dst staging 判定 -> rocmfp4_fast_stage_host (ggml-cuda.cu:3031-3076)
       │      ※ 固定版は integrated=false のため host dst 分岐は不成立
       ├─ [2] (TG 直接 dot パッチ適用時) rocmfp4_fast_tg_try_direct_dot (patch L110-144)
       │      guard: GGML_HIP_FAST_TG_DIRECT_DOT=="1" && dst->ne[2]==1 && 固定形状
       │      -> PP (T>1) または env 未設定時は false で通常経路へフォールバック
       └─ [3] switch (dst->op) -> case GGML_OP_MUL_MAT_ID:
              ggml_cuda_mul_mat_id (ggml-cuda.cu:2758-3028)
                ├─ MMVQ / few-row MMQ / MMQ / MMF すべて迂回
                │  (GGML_TYPE_Q4_0_ROCMFP4_FAST=101 は未登録、
                │   ggml_cuda_mul_mat_id_needs_sync == true)
                ├─ [Step A] ID D2H + 同期 (ggml-cuda.cu:2899-2910)
                │    cudaMemcpyAsync(ids_host, ids->data, ggml_nbytes(ids), D2H, stream)
                │    cudaStreamSynchronize(stream)  <-- 明示同期 #1
                ├─ [Step B] CPU grouping (ggml-cuda.cu:2912-2949)
                │    for i02 in 0..ne02-1 (E=512):
                │      for i12 in 0..ne12-1 (T=1024):
                │        for iex in 0..n_expert_used-1 (S=10):
                │          forward map (ids_to_sorted_host), reverse map (ids_from_sorted_host),
                │          tokens_per_expert[i02] を構築 (-1 は共通ゼロ行)
                ├─ [Step C] map H2D + 同期 (ggml-cuda.cu:2949-2960)
                │    ids_to_sorted_host.insert(end, ids_from_sorted_host)
                │    cudaMemcpyAsync(ids_buf_dev, ..., 2*ne_get_rows*4, H2D, stream)
                │    cudaStreamSynchronize(stream)  <-- 明示同期 #2
                ├─ [Step D] 活性値 X gather (ggml-cuda.cu:2964-2970)
                │    get_rows_cuda(src1 -> src1_sorted, ids_to_sorted, stream)
                ├─ [Step E] 非空 expert ループ (ggml-cuda.cu:2972-3023)
                │    for i02 in 0..511 (tokens_per_expert[i02] > 0):
                │      ggml_cuda_mul_mat_cublas_impl<GGML_TYPE_F32>(ctx, &src0_slice, &src1_slice, &dst_slice)
                │        ├─ src0_alloc.alloc(K*M) (RAII, 6.25 MiB, legacy pool 再利用)
                │        ├─ FAST -> F32 展開カーネル (convert.cu / dequantize.cuh:4-30)
                │        ├─ hipblasSgemm(cublas_h, OP_T, OP_N, M=2560, N=n_e, K=640,
                │        │               alpha=1, src0_ptr, lda=640, src1_ptr, ldb=640,
                │        │               beta=0, dst_ptr, ldc=2560)
                │        └─ src0_alloc 解放 (pool 返却、同一 stream で次 expert が再利用)
                └─ [Step F] 出力 Y 逆 gather (scatter 相当) (ggml-cuda.cu:3025-3028)
                     get_rows_cuda(dst_sorted -> dst, ids_from_sorted, stream)
```

### 1.3 PP と TG の経路分岐・TG 直接 dot の guard 条件

- **現行ベースライン（`ce6ce3646` / `HIP-5C-1`）**: PP と TG の分岐はなく、どちらも `ggml_cuda_mul_mat_id` の F32 展開＋`hipblasSgemm` 経路を通る。
- **TG 直接 dot 候補（`hip-fast-tg-direct-dot.patch:65-133`）**:
  - 環境変数 `GGML_HIP_FAST_TG_DIRECT_DOT` が完全一致 `"1"`（既定 OFF）。
  - `physical_device_count == 1`、`!ggml_cuda_unified_memory_enabled()`、`rocmfp4_fast_supported(dst, device, true)`、`warp_size == 32`。
  - 形状固定: `W = [640, 2560, 512, 1]`（exact packed stride）、`dst->ne[1] == 10`、**`dst->ne[2] == 1`**、`x->ne[1] == 10`、`ids->nb[1..3] == 2048`、4 tensor 同一 device buffer、非重複出力。
  - したがって **`T > 1` の PP では expert 内が `n_e = 1` であっても guard は必ず false** となる。

### 1.4 `balanced512-fixed` における静的算出値

条件: `T=1024, E=512, K=640, M=2560, S=10, R=10,240, U=512, n_e=20/expert`, `ids` pitch `2048 B`（`ggml_nbytes(ids) = 1023 * 2048 + 40 = 2,095,144 B`）。

| 項目 | 静的算出値 | 根拠・備考 |
|---|---:|---|
| FAST→F32 展開カーネル起動回数 | **512 回** | 非空 expert `U = 512` ごとに 1 回 |
| `hipblasSgemm` API 呼出回数 | **512 回** | 各 `(M=2560, N=20, K=640)`。内部 Tensile カーネル起動回数は**静的未確定** |
| grouping 関連 GPU カーネル起動回数 | **2 回** | forward `get_rows_cuda` 1 回＋reverse `get_rows_cuda` 1 回 |
| 明示的 D2H / H2D コピー API 回数 | **2 回** | ID D2H `2,095,144 B` ＋ map H2D `81,920 B` |
| 明示的 `cudaStreamSynchronize` 回数 | **2 回** | ID D2H 後 1 回＋map H2D 後 1 回（PP-A0 側の op 終端同期 1 回は外数） |
| ホスト側 expert ループ回数 | **512 回** | うち CPU grouping 内側比較は `512 × 1024 × 10 = 5,242,880` 回 |
| 一時バッファ最大同時使用量（device 要求量） | **137,707,520 B (131.33 MiB)** | `src1_sorted` 25 MiB (`26,214,400 B`) ＋ `dst_sorted` 100 MiB (`104,857,600 B`) ＋ `ids_buf_dev` 80 KiB (`81,920 B`) ＋ 1 expert 分 F32 展開 `src0_alloc` 6.25 MiB (`6,553,600 B`) |
| 一時バッファ（host vector 要求量） | **2,220,072 B (2.12 MiB)** | `ids_host` `2,095,144 B` ＋ map `122,880 B` ＋ `tokens_per_expert` `2,048 B` |
| 論理重みデータ量（1 op） | packed `445.64 MB` / 展開書込 `3.355 GB` / SGEMM A 読取 `3.355 GB` | `HIP-5A-COST-MODEL.md` 算出値。実測 DRAM 転送量とは区別 |

### 1.5 PP-A0 が実モデル経路のどの部分を再現しているか

`tools/evox2/experiments/hip-5/pp-a0-offline/pp-a0/gpu.cpp:116-268` より確認:
- **再現対象**: Qwen3.8 MoE 1 層の `blk.*.ffn_down_exps.weight` に対する単独 `GGML_OP_MUL_MAT_ID`（2 ノードグラフ: `GGML_OP_VIEW` の pitched `ids` ＋ `GGML_OP_MUL_MAT_ID`）。全 4 tensor を単一 `ROCm0` device arena（128 B alignment）に配置し、`GGML_CUDA_DISABLE_GRAPHS=1`、`GGML_CUDA_CUBLAS_COMPUTE_TYPE=f32`、`GGML_HIP_FAST_TG_DIRECT_DOT` 未設定で `ggml_backend_graph_compute` を実行。
- **再現外（実モデルとの差分）**: 48 層分の連続実行、Attention / FA、dense 層、routed `gate/up`（Q4_K）、FP3 PLE16（16 `GET_ROWS` + 15 `CONCAT`）、出力 HC（通常 `MUL_MAT`）、`ROCm_Host compute buffer` 拡張（`435.07 MiB` 警告）、`sched_graph_realloc`（31/63 回）。

---

## 2. FAST Vulkan R5 との比較（調査 B）

### 2.1 R5 ソース revision と参照境界

- 保存済み原典（`docs/evox2/R5-QWEN38-TWO-BINARY-MODEL-COMPARISON-2026-10-23.md:9-10`、`HIP-5A-SOURCE-TRACE.md:10`）より特定:
  - **32k PP `422.08 tok/s`**: `b11588` / `1c3167fb6e0cf4ab16be49fe0b817fad0960cbdb`（`build-vulkan-r5-noop-rocmfpx`）
  - **64k PP `277.50 tok/s`**: `b11561` / `bddcbf2f1be06a5b8121e89fc28f7cbfc80fe451`（`build-vulkan-rocmfpx-stage5`）
- 本調査で直接読取した `main`（`36913ed`）の `ggml/src/ggml-vulkan/` と上記 2 版との照合結果（`HIP-5A-INPUTS.tsv` blob 比較）:
  - **Blob 完全一致**: `vulkan-shaders/dequant_funcs.glsl`、`mul_mat_vecq_funcs.glsl`、`mul_mm_funcs.glsl`、`types.glsl`。
  - **小差分あり（`HIP-5A-REPORT.md` §C6 で R5 実版を確認済み）**: `ggml-vulkan.cpp`、`count_experts.comp`、`mul_mmq.comp`、`mul_mmq_funcs.glsl`、`mul_mm_id_funcs.glsl`。

### 2.2 Vulkan R5 `MUL_MAT_ID` の演算構造

`ggml-vulkan.cpp:7552-7840, 8152-8163`、`count_experts.comp:1-152`、`mul_mmq.comp:1-250`、`mul_mmq_funcs.glsl:231-298`、`mul_mm_id_funcs.glsl:1-12` および `HIP-5A-REPORT.md` §C6 より確認:

1. **PP/TG 分岐**: `ggml_vk_mul_mat_id`（`L8152`）が `ggml_vk_use_mul_mat_vec_id`（token ≤ 8 相当）なら matvec、通常 PP は `ggml_vk_mul_mat_id_q_f16`（`L7552`）へ進む。
2. **MMQ 優先選択**: `integer_dot_product` 対応・連続 F32 活性値・`(ne11*ne10)%4==0`・`ggml_vk_src1_prec_allows_q8` を満たせば `y_kernel_type = GGML_TYPE_Q8_1`、`quantize_y = true`、`qx_needs_dequant = false` となり、**圧縮 FAST 重みのグローバル展開を完全に回避**する（`L7623-7644`）。
3. **GPU 上 expert grouping（`count_experts.comp`）**:
   - 単一 workgroup（`BLOCK_SIZE = 256`）が共有メモリ `vals[1024]` / `offsets[1024]` / `cursors[1024]` を用いて histogram → subgroup exclusive scan（`subgroupExclusiveAdd`）→ atomic scatter で `row_map`（`total_tiles`、各タイルの `(expert, valid_rows)`、packed `(token << 16) | slot`）を GPU 上で生成し、`-1` スキップ行の `dst` をゼロ初期化する。ホストへの D2H・同期は **0 回**。
4. **活性値 `Q8_1` 量子化**: `to_q8_1` パイプライン 1 回の dispatch で `X` を `prealloc_y` へ量子化。
5. **融合タイル演算（`mul_mmq.comp` + `mul_mmq_funcs.glsl:231-298`）**:
   - **単一 dispatch** で全アクティブタイル（`(M_tile, tile_idx)`）を起動。`tile_idx >= data_row_map[0]` の余剰 WG は即座に early return。
   - `load_row_ids` が当該タイルの `(slot, token)` を共有メモリへ読み込み、**`X` の事前 gather を不要化**。
   - `block_a_to_shmem`（`L234-267`）が 17 B の `block_rocmfp4_fast` を 1-byte load で読み、4-bit nibble を `kvalues_rocmfp4[16]`（signed `int8`）LUT 変換して `buf_a[buf_ib].qs[0..7]` に格納、スケール `e` を `ue4m3_to_fp32(e)` で 1 個の `d` に格納。
   - `mmq_dot_product`（`L290-296`）が 8 回の `dotPacked4x8EXT(cache_a.qs[iqs], cache_b.qs[iqs])` を 1 個の `int32_t q_sum` に累積し、`float(q_sum) * float(cache_a.d) * float(cache_b.ds.x)` を F32 アキュムレータに加算。
   - 完了後、`row_ids` を使って `dst` の元 `(token, slot)` 位置へ直接 writeback（**`dst_sorted` と逆 gather も不要**）。

### 2.3 現行 HIP vs Vulkan R5 比較表

| 観点 | 現行 FAST HIP (`ce6ce3646` / `HIP-5C-1`) | FAST Vulkan R5 (`1c3167fb` / `bddcbf2f` 設計) | `gfx1151` HIP への転用評価 |
|---|---|---|---|
| 重みの扱い | expert ごとにグローバル F32 展開（`3.355 GB/op` 書込＋読取） | 展開なし（17 B packed をタイル内共有メモリへ直接ロード） | **転用可**（既存 `mmq-load-tiles.cuh` の `MXFP4` 17 B ロード骨格がそのまま使える） |
| 活性値変換 | F32 のまま `get_rows_cuda` で `src1_sorted`（25 MiB）へ複製 | GPU 1 dispatch で `Q8_1` 量子化（gather 不要、約 11.3 MiB） | **転用可**（既存 `quantize_mmq_q8_1_cuda` が存在） |
| 行列積演算 | `hipblasSgemm`（F32）を expert ごとに 512 回呼出 | 単一 `mul_mmq` dispatch、`dotPacked4x8EXT`（int8×int8→int32）＋F32 累積 | **転用可**（HIP 側はさらに RDNA3.5 `int8` WMMA `16x16x16` を `mma.cuh` で利用可能） |
| Expert grouping | ID D2H → sync → CPU `O(E·R)` → map H2D → sync | GPU 単一 WG（`count_experts.comp`）で histogram/scan/scatter | **転用可**（既存 `mmid.cu` `mm_ids_helper` の拡張、または histogram/scan 型へ置換） |
| 出力配置 | `dst_sorted`（100 MiB）へ書込後、逆 `get_rows_cuda` で復元 | `row_ids` により `dst` へ直接 writeback | **転用可**（既存 `ggml_cuda_mmq_write_back_mma` が `ids_dst` 直接書込を実装済み） |
| 1 op の起動/同期数（`U=512`） | 512 dequant + 512 SGEMM + 2 gather + 2 copy + **2 sync** | **3 GPU dispatch**（count + quantize + mmq）＋ **0 sync** | 起動・同期オーバーヘッドを構造的に排除可能 |
| `-1` skip 処理 | CPU grouping で共通ゼロ行へ割当＋`memset` | `count_experts.comp` 内の `zero_skipped_rows()` で GPU ゼロ化 | **要対応**（既存 `mm_ids_helper` は負 ID を誤計数するため修正必須） |
| 数値契約 | F32 活性値・F32 累積（FP64 参照 `1e-7 + γ(2K)Σ\|wx\|`） | `Q8_1` 活性値量子化誤差を含む（R5 実モデル採用済み） | **要承認**（F32 契約とは別契約。`Q8_1` 参照＋実モデル品質検証が必要） |

> **注意**: 上記の Vulkan R5 経路は保存済みソースから確認した静的設計である。`b11588` / `b11561` の実機計測時にどの pipeline が実際に発火したかの GPU トレースは未取得であり、また実モデル速度差全体を `MUL_MAT_ID` のみに帰属させることはできない。
