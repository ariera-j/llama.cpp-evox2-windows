# HIP-5C-2A: FAST HIP PP 高速化候補の静的調査・次工程選定 報告書

- **工程**: `HIP-5C-2A`（オフライン静的調査・設計案作成）
- **正式判定**: **PASS**（オフライン静的調査として完了条件をすべて充足）
- **実施日**: 2026-12-10
- **実機操作 / GPU起動 / ビルド / ソース変更 / GitHub push**: **各 0 件**

---

## 1. 固定入力の照合結果

| 項目 | 期待値 | 確認結果 |
|---|---|---|
| 対象リポジトリ | `ariera-j/llama.cpp-evox2-windows` | ローカル既存クローン `work/hip5c-1-save-20261210/repo` を再利用（作業ツリー clean） |
| GitHub `main` Commit | `36913ed92a840b62c28ddece5c1702494c0047e8` | **一致**（`git rev-parse HEAD`） |
| GitHub `main` Tree | `c31b61933b87763b1932828844a79a57e1b9635a` | **一致**（`git rev-parse HEAD^{tree}`） |
| 一次証跡 | `main` 保存済み証跡を優先 | `docs/evox2/ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md`、`HIP-5A` 静的分析一式、`HIP-5C-1` 報告・`performance-metrics.json` 等を直接参照（不要な共有 ZIP 再展開なし） |
| ローカル `rules-main` 補足 | 参照専用（未変更） | `317d2b25f92fd430e08bd7b8ddaf8c59ab97cd50`（Tree `0f40ab70e9494a5b6a8fe172ffbeba82e19061cd`、1 save コミット前）。運用規則の原典照合に使用し、更新・変更は未実施 |

### 参照ソース版の制約（明示）

- 本オフライン環境で直接読み取ったソースは `main`（`36913ed`）配下の `ggml/rocmfp4/`、`ggml/src/ggml-cuda/`、`ggml/src/ggml-vulkan/`、`tools/evox2/experiments/hip-4/`（`hip-fast-tg-direct-dot.patch` / `hip-fast-tg-profile.patch`）、および `tools/evox2/experiments/hip-5/`（`HIP-5A` 静的分析・`PP-A0` 実装・`HIP-5C-1` 証跡）である。
- HIP-2/3 累積実装ブランチ（`ce6ce3646d7da98b028447b8f42697c78f26f897`）および Vulkan R5 計測版（32k `b11588`: `1c3167fb6e0cf4ab16be49fe0b817fad0960cbdb`、64k `b11561`: `bddcbf2f1be06a5b8121e89fc28f7cbfc80fe451`）はローカルに独立チェックアウトが存在しないため、`main`（`36913ed`）内で blob 完全一致を確認したファイル（Vulkan `dequant_funcs.glsl` / `mul_mat_vecq_funcs.glsl` / `mul_mm_funcs.glsl` / `types.glsl`、CUDA `vecdotq.cuh`）、`HIP-4` パッチ内の `ce6ce3646` 原文コンテキスト、および `HIP-5A` 検証済みトレース（`HIP-5A-SOURCE-TRACE.md` / `HIP-5A-INPUTS.tsv`）を組み合わせて根拠を固定した。未確認箇所は各節に明記する。

---

## 2. 調査要約

### 2.1 現行 FAST HIP PP 演算経路（調査 A）

詳細は [CODE-PATHS.md](CODE-PATHS.md) を参照。

- **経路確定**: `T > 1` の FAST `GGML_OP_MUL_MAT_ID` は、`rocmfp4_fast_tg_try_direct_dot` の guard（`dst->ne[2] == 1` かつ環境変数 `GGML_HIP_FAST_TG_DIRECT_DOT=1`）で不成立となり、`ggml_cuda_mul_mat_id` へ進む。FAST 型（101）は MMVQ/MMQ/MMF に未登録であり、`ggml_cuda_mul_mat_id_needs_sync == true` として以下の逐次経路を実行する。
  1. `ids`（2,095,144 B pitched）を D2H 転送＋`cudaStreamSynchronize`（1回目）
  2. CPU 三重ループ `O(E·R)`（`balanced512-fixed` で 5,242,880 回比較）で expert ごとの順・逆 map を構築
  3. map（81,920 B）を H2D 転送＋`cudaStreamSynchronize`（2回目）
  4. `get_rows_cuda` で活性値 `X` を `src1_sorted`（25 MiB）へ gather
  5. 非空 expert ごとにループ（`U = 512` 回）し、`ggml_cuda_mul_mat_cublas_impl<GGML_TYPE_F32>` 内で **FAST→F32 展開カーネル 1 回（6.25 MiB 書込）＋ `hipblasSgemm` 1 回（6.25 MiB 読取, `M=2560, N=20, K=640`）** を発行
  6. `get_rows_cuda` で `dst_sorted`（100 MiB）を元の slot 配置へ逆 gather
- **`balanced512-fixed` 静的算出値**:
  - 展開カーネル起動: **512 回**、SGEMM API 呼出: **512 回**（内部 Tensile カーネル数は静的未確定）
  - grouping 関連 GPU カーネル: **2 回**（`get_rows_cuda` ×2）、コピー API: **2 回**（D2H/H2D）、明示的 `cudaStreamSynchronize`: **2 回**（PP-A0 外周同期は別）
  - ホスト側 expert ループ: **512 回**、同時生存 device scratch 要求量: **137,707,520 B（約 131.33 MiB）**
- **HIP-5C-1 初回単発ベースライン（保存済み実測値）**:
  - `Cold op`: `187.2162 ms`、`Steady 欄単発 op`: **`46.5488 ms`**（実効 `720.84 GFLOP/s`）、検証 replay: `46.9705 ms`（`warmup=0, samples=1` のため定常性能・ばらつきは未確定）。

### 2.2 FAST Vulkan R5 との比較（調査 B）

詳細は [CODE-PATHS.md](CODE-PATHS.md) §2 を参照。

- **R5 固定版**: 32k（`422.08 tok/s`）は `b11588`（`1c3167fb6`）、64k（`277.50 tok/s`）は `b11561`（`bddcbf2f1`）。
- **決定的な構造差**:
  1. **重みのグローバル展開なし**: `mul_mmq.comp` / `mul_mmq_funcs.glsl` が 17 B の `block_rocmfp4_fast` を 1-byte load で直接読み、タイル単位で共有メモリ（`buf_a`）へ `int8` LUT（`kvalues_rocmfp4[16]`）＋単一スケール `ue4m3_to_fp32(e)` 展開する。
  2. **活性値 `Q8_1` 量子化＋整数 dot 融合**: `X` を GPU で 1 回だけ `Q8_1` 量子化し、`dotPacked4x8EXT`（8 回の packed `int8x4` dot → 1 個の `int32` 累積 `q_sum`）に `d_a * d_b` を掛けて F32 累積する。
  3. **完全 GPU 上 grouping・単一 GEMM dispatch**: `count_experts.comp`（単一 WG 256 thread、shared histogram + subgroup exclusive scan + atomic scatter + `-1` 行ゼロ化）で `row_map` を生成し、**単一の `mul_mmq` dispatch** で全 expert のタイルを処理して `dst` へ直接 writeback する。
  4. **合計 dispatch / 同期**: **GPU 3 dispatch、ホスト同期 0 回、重み展開 0 B、sorted X/Y バッファ 0 B**（現行 HIP は 1,026+ launch/API、同期 2 回、論理重み展開往復 6.711 GB/op、scratch 131.33 MiB）。
- **解釈の境界**: 実モデル 32k PP の差（Vulkan `422.08` vs HIP `260.62 tok/s`）は FA・gate/up・`ROCm_Host`（`435.07 MiB`）・`graph reallocs`（`31/63` 回）等の寄与も含み得るため、`ffn_down_exps` 単体のみに帰属させない。

### 2.3 既存 HIP コードの流用可能性と高速化候補（調査 C）

詳細は [OPTIMIZATION-CANDIDATES.md](OPTIMIZATION-CANDIDATES.md) を参照。

- **最重要の発見**: `ggml/src/ggml-cuda/` には **17 B / 32 要素 / 1 scale byte の `GGML_TYPE_MXFP4` 向け MMQ 実装**（`ggml_cuda_mmq_load_tiles_mxfp4`、`mmq.cuh`、`mmq-config-rdna3-5.cuh`、`mmq.cu`、`mma.cuh` の RDNA3.5 `gfx1151` 向け `int8` WMMA `16x16x16` builtin `__builtin_amdgcn_wmma_i32_16x16x16_iu8_w32`）が既に完備されている。さらに `mmq.cu:446-452` は RDNA3 に対して `n_experts >= 64` で MMQ を優先選択する設計になっている。
- **`block_rocmfp4_fast` は `block_mxfp4` と構造が極めて近く**（32 値・17 B・1-byte load `get_int_b1`・16 値 `int8` LUT `get_int_from_table_16`・1 スケール `ue4m3_to_fp32`）、完全新規カーネルを一から書かずに既存 MMQ 骨格へ型追加できる。ただし `mm_ids_helper` の `-1` sentinel 処理修正と、`Q8_1` 活性値量子化に伴う別数値契約・品質検証が必要。

---

## 3. 優先順位と次工程の結論

1. **最優先の計測（実装前）**:
   - **Step 1 (`HIP-5C-2B`)**: 無変更の既存 `evox2-pp-a0.exe` で `balanced512-fixed` (`warmup=5, samples=20`, 独立 3 プロセス) を計測し、**定常性能ベースライン**を確定する（ビルド不要）。
   - **Step 2 (`HIP-5C-2C`)**: 最小限の粗粒度計測版 DLL（CPU 段階別タイマー＋12 HIP Events/op、expert ループ内同期追加なし）で、`46.5 ms` の内訳（ID D2H / CPU grouping / map H2D / gather / 512 expert 展開＋SGEMM / inverse）を確定する。
2. **最初に試す高速化候補（条件付き第 1 候補）**:
   - **C-4（C-5 統合）: 既存 HIP MMQ への `GGML_TYPE_Q4_0_ROCMFP4_FAST` 追加（`Q8_1`＋RDNA3.5 `int8` WMMA＋GPU grouping）**。
   - 理由: 論理重み展開往復（6.711 GB/op）、512×2 の launch/API 発行、2 回のホスト同期、131.33 MiB scratch を**同時に解消**でき、かつ `MXFP4` 実装の骨格を大幅流用できるため。
3. **代替候補（第 2 候補）**:
   - **C-1: F16 展開＋混合精度 `hipblasGemmEx`（F16 A/B, F32 acc/out）**。
   - 採用切替条件: 区間計測で **dequant＋SGEMM が支配的** かつ **C-4 の `Q8_1` 数値精度・実装負荷を避けて F32 に近い契約を優先**したい場合、または C-4 実装前の低リスク対照として選択。
   - ※もし区間計測で **CPU `O(E·R)` grouping や ID D2H 転送が想定以上に支配的** だった場合は、**C-2 の最小構成（CPU `O(E+R)` 化）** を先行パッチとして切り出す。
4. **優先度を下げる候補**:
   - **C-3（F32 デコード単体最適化）**: 展開書込＋SGEMM 読取（6.711 GB/op）と 512 回の SGEMM 起動・2 回同期が残るため単独効果の上限が狭い。
   - **C-2 の全 expert 一括 F32 batched GEMM**: 全 512 expert 同時展開で 3.2 GiB 以上の追加 VRAM が必要となり、実モデルの不均一 `n_e` にも適合しない。

詳細は [MEASUREMENT-PLAN.md](MEASUREMENT-PLAN.md) および [HANDOVER-HIP-5C-2B.md](HANDOVER-HIP-5C-2B.md) を参照。

---

## 4. 未確認事項と判断上の限界

1. **区間別実測時間の欠如**: `46.5488 ms` における ID D2H / CPU grouping / map H2D / gather / F32 展開 / SGEMM / inverse の実測割合は未計測（`HIP-5C-2C` で確定予定）。
2. **定常性能・ばらつき**: `HIP-5C-1` は `warmup=0, samples=1` の単発値であり、定常中央値・分散は未確定（`HIP-5C-2B` で確定予定）。
3. **実測 DRAM 転送量・キャッシュヒット率**: `3.355 GB/op`（往復 `6.711 GB/op`）は静的論理量であり、L2/MALL ヒットを含む実測 DRAM 転送量は未計測。
4. **TheRock 10.0.0 / `gfx1151` の実機ランタイム挙動**: `hipblasGemmEx`（F16 A/B, F32 C/compute）の対応・Tensile 選択、および MMQ `int8` WMMA カーネルの `gfx1151` での実測性能・占有率は実機検証が必要。
5. **実モデル構成比と残余課題**: PP 全体における MoE down（FAST）の割合、実モデルの expert 分布（不均一性・hot expert）、`ROCm_Host compute buffer` 警告（`435.07 MiB`）および `graph reallocs`（`31/63` 回）の寄与は未計測。
