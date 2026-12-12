# MODEL-SHAPE-AND-ROUTING: ROCmFP4 FAST PLE16 実モデル適用範囲・routing 分布調査

- **タスク**: `HIP-5C-2C-C-1`（オフライン調査・設計のみ）
- **作成日**: `2026-12-12`
- **目的**: `HIP-5C-2C-B` で `7.1024×` の高速化を確認した FAST MMQ 限定試作について、実モデル `Qwen3.8-Flash-Next ROCmFP4 FAST PLE16` で必要な `MUL_MAT_ID` 適用範囲・入力契約・routing 特性を確定し、観測事実と未取得情報を分離して記録する。

---

## 1. 参照 SHA と情報源の峻別

| 区分 | ref / 配置 | コミット SHA / 識別子 | ローカル直接読取可否と参照根拠 |
|---|---|---|---|
| **GitHub `main`（固定チェックポイント）** | `work/hip5c2c-b-save/repo` (`refs/heads/main` 相当) | `488f82991294752c56fc5a7b361bcd52814b8960`（Tree `39ba1432dc26529d0d2ef01c8d2b0304d4971e79`） | **直接読取済み（clean）**。`STATUS.md`, `ROADMAP.md`, `ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md`, `fast-mmq-proto-2c/`, `pp-optimization-2a/`, `static-pp/`, `hip-i3/.../tensors.csv`, `ggml/src/ggml-cuda/` 等を直接確認。 |
| **ローカル参照リポジトリ `./rules-main`** | `./rules-main` (`main`) | `1918224594fa7478199f06d6bbf11ab48f117905`（Tree `ed18ba32768c62c119537a7c6f70d50dc15ef5bd`） | **直接読取済み（無変更保全）**。`HIP-5C-2C-B-SAVE` 反映の 1 コミット前。必須運用文書 5 本 + `BENCHMARK-RULES.md` + `tools/evox2/README.md` を読了し、`488f8299...` との差分（`RUNBOOK.md`/`KNOWN-ISSUES.md` の 2C-B-SAVE 追記のみ）を確認。 |
| **固定製品ブランチ（未公開）** | `codex/vulkan-manifest-cpu-variants-20261124` | `a650d641ee99198543697e1e3913c593059721f7` | ローカル Git オブジェクトなし。正本文書（`STATUS.md`, `HIP-5A-SOURCE-TRACE.md`）より、`COMMON-001`・ROCmFP4 Vulkan・`ROCM-002` 採用済み・**HIP FP4 未統合**であることを確認。 |
| **実験 DLL ビルド元（HIP-2/3 累積）** | `codex/b12651-rocmfp4-hip3a-20261129` | `ce6ce3646d7da98b028447b8f42697c78f26f897` | ローカル Git オブジェクトなし。`488f8299...` 内の検証済みトレース（`HIP-5A-SOURCE-TRACE.md`, `pp-optimization-2a/CODE-PATHS.md`）および `hip-fast-tg-direct-dot.patch` の原文コンテキストから `ggml-cuda.cu` の関数・行・guard 契約を確認。 |
| **現在の試作ソース（固定比較基準）** | `tools/evox2/experiments/hip-5/fast-mmq-proto-2c/proto/` | `488f8299...` 内保存・無変更保全 | **直接読取済み**。`fast_mmq_proto.{h,hip}`, `NUMERIC-CONTRACT.md`, `REPORT.md`, `HANDOVER-HIP-5C-2C-C.md`。実機バイナリ `d53c2cb/runtime/evox2-pp-a0.exe`（SHA-256 `3e938a26e97a726e86c7a50d70abfb650ec814df3c6c9adb5bb73e506dffeadd`）。 |
| **既存 baseline EXE** | `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe` | SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5` | `ce6ce3646...` 無変更ベース。SAVE レビュー ZIP（SHA-256 `50ff8adab31226eb1672fab51d7367cc0f4bd1dac07cdfe248d36d7a98a19879`）と照合済み。 |

---

## 2. 対象モデルと量子化構成（実データ確定事項）

### 2.1 モデル概要
- **対象モデル**: `Qwen3.8-Flash-Next ROCmFP4 FAST PLE16`（ローカルキー `AgentionRocmFp4FastPle16`）
- **総テンソル数**: **1,239 本**（`tools/evox2/experiments/hip-i3/diagnostics/hip-i3b1-original/reference/tensors.csv` の `model == "FAST"` 全件集計、および `tools/evox2/experiments/hip-i3/design/hip-i3a/tensor-targets.csv` 66 件と一致）
- **実機配置実績（`HIP-I3-B1-2`）**: 約 `93.48 GB`、`ROCm0` に 1,238 テンソル、`CPU` に 1 テンソル、`CPU_Mapped` 0（`UMA96GB` で空き物理 RAM 約 `24.1–24.9 GiB`）。

### 2.2 全テンソルの型別内訳（1,239 本）

| `ggml_type` | `type_id` | 本数 | 主な用途 |
|---|---:|---:|---|
| `Q6_K` | 14 | 520 | 層内 HC down (`10240x320`), shared MoE gate/up (`2560x640`), `output.weight` (`2560x248320`) 等 |
| `F32` | 0 | 388 | norm / gate weight 等 |
| `Q8_0` | 8 | 144 | 層内 HC up (`320x10240`), shared MoE down (`640x2560`) 等 |
| `Q4_K` | 12 | 96 | **全 48 層の MoE `ffn_gate_exps.weight` (48) + `ffn_up_exps.weight` (48)** |
| **`Q4_0_ROCMFP4_FAST`** | **101** | **50** | **全 48 層の MoE `ffn_down_exps.weight` (48) + `output_hc_{down,up}.weight` (2)** |
| `BF16` | 30 | 24 | 一部層パラメータ |
| `Q3_0_ROCMFPX` | 104 | 16 | `ple_ngram_embd.0..15.weight` (`160 x 20,000,003..20,000,171`, `GET_ROWS`) |
| `F16` | 1 | 1 | 単一 F16 テンソル |

### 2.3 MoE up / gate / down および全 FAST テンソルの詳細

| テンソル群 | 層範囲 | 本数 | 実際の量子化型 (`id`) | GGML shape (`[ne0, ne1, ne2, ne3]` = `[K, M, E, 1]`) | byte stride (`nb`) | Payload / テンソル | 演算種別 | FAST MMQ 統合対象 |
|---|---|---:|---|---|---|---|---|---|
| `blk.*.ffn_gate_exps.weight` | `blk.0..47` | 48 | `Q4_K` (`12`) | `[2560, 640, 512, 1]` | Q4_K 標準 | `471,859,200 B` | `MUL_MAT_ID` | **対象外**（既存 HIP `mul_mat_q` が処理済み） |
| `blk.*.ffn_up_exps.weight` | `blk.0..47` | 48 | `Q4_K` (`12`) | `[2560, 640, 512, 1]` | Q4_K 標準 | `471,859,200 B` | `MUL_MAT_ID` | **対象外**（既存 HIP `mul_mat_q` が処理済み） |
| **`blk.*.ffn_down_exps.weight`** | **`blk.0..47`** | **48** | **`Q4_0_ROCMFP4_FAST` (`101`)** | **`[640, 2560, 512, 1]`** | **`[17, 340, 870400, 445644800]`** | **`445,644,800 B`** | **`MUL_MAT_ID`** | **★主対象（全 48 層 100% 一致）** |
| `output_hc_down.weight` | 出力部のみ | 1 | `Q4_0_ROCMFP4_FAST` (`101`) | `[10240, 320, 1, 1]` | `[17, 5440, 1740800, 1740800]` | `1,740,800 B` | 通常 `MUL_MAT` | 対象外（既存 F32+SGEMM 維持） |
| `output_hc_up.weight` | 出力部のみ | 1 | `Q4_0_ROCMFP4_FAST` (`101`) | `[320, 10240, 1, 1]` | `[17, 170, 1740800, 1740800]` | `1,740,800 B` | 通常 `MUL_MAT` | 対象外（既存 F32+SGEMM 維持） |

> **最重要発見**:
> 実モデル `Qwen3.8-Flash-Next ROCmFP4 FAST PLE16` において、`Q4_0_ROCMFP4_FAST` の `MUL_MAT_ID` は **全 48 層の `blk.0..47.ffn_down_exps.weight` のみ** であり、**48 層すべて例外なく `K=640, M=2560, E=512, S=10`** である。
> `ffn_gate_exps` と `ffn_up_exps` は 48 層すべて `Q4_K` であり、すでに上流 HIP MMQ (`ggml_cuda_mul_mat_q`) で動作している。
> したがって、**現在の FAST MMQ 試作の重み形状（`K=640, M=2560, E=512, S=10`）のまま汎用化せずに、実モデルの FAST `MUL_MAT_ID` を 48/48 層（100%）カバーできる。**

---

## 3. ubatch 設定と `MUL_MAT_ID` 入力契約（shape / stride / pitch / offset）

### 3.1 実運用 ubatch と実効トークン数 `T`
`tools/evox2/README.md`、`BENCHMARK-RULES.md`、`R6-COMMON005-MH128K-QUALITY-PLAN-2026-11-03.md`、`HIP-5A-REPORT.md` より確認された実運用 ubatch 条件：
- **標準実運用（32k / 64k CLI・bench）**: `batch = 2048`, **`ubatch = 1024`**（通常 ubatch は `T = 1024`）。
- **検索品質評価（MH-128K 等）**: `batch = 2048`, **`ubatch = 512`**（通常 ubatch は `T = 512`）。
- **端数 ubatch（PP 末尾）**: プロンプト長が `ubatch` の整数倍でない場合に発生。
  - 例（32k 実入力 `29,557 tok` / `ubatch=1024`）: `28 × 1024` + 端数 **`T = 885`**。
  - 例（64k 実入力 `61,789 tok` / `ubatch=1024`）: `60 × 1024` + 端数 **`T = 349`**。
  - 例（出力 crop により最終層 FFN のみ 1 token 化される場合）: **`T = 1`**（TG と同形状）。
- **生成（TG）**: MTP OFF では **`T = 1`**。MTP ON（`DraftMax = 2` 等）の検証ステップでは **`T = 2..3`** の小 batch になり得る。

### 3.2 `blk.*.ffn_down_exps.weight` の `MUL_MAT_ID` 4 テンソル契約
`src/models/qwen4exp.cpp`、`src/llama-graph.cpp`、`HIP-5A-SOURCE-TRACE.md` より確認：

| テンソル | 型 | GGML shape `[ne0, ne1, ne2, ne3]` | 標準 byte stride `[nb0, nb1, nb2, nb3]` | offset / view / 備考 |
|---|---|---|---|---|
| `src0` (`W`) | `Q4_0_ROCMFP4_FAST` (101) | `[640, 2560, 512, 1]` | `[17, 340, 870400, 445644800]` | 17 B / 32 要素（`640/32 = 20 blocks/row` → `340 B/row`、`2560*340 = 870,400 B/expert`）。厳密 packed。 |
| `src1` (`X`) | `F32` (0) | `[640, 10, T, 1]` | `[4, 2560, 25600, 25600*T]` | `ffn_gate * ffn_up` 活性化後の連続 F32。slot ごとに別値（`ne11 == 10 == S`、broadcast なし）。 |
| `src2` (`ids`) | `I32` (26) | `[10, T, 1, 1]` | 標準 view: `[4, 2048, 2048*T, 2048*T]`（`pitch = 512` int32）<br>compact: `[4, 40, 40*T, 40*T]`（`pitch = 10` int32） | `ggml_argsort_top_k` の非連続 view。各行の先頭 10 要素（40 B）が有効。`ids->data` はすでに `view_offs` 加算済み。 |
| `dst` (`Y`) | `F32` (0) | `[2560, 10, T, 1]` | `[4, 10240, 102400, 102400*T]` | 連続 F32。元 `(token, slot)` 順へ直接 writeback（`n = token * 10 + slot`）。 |

- **重要**: `src1` の `ne[1]` が `1`（broadcast、`gate/up` で使われる形式）のケースは `ffn_down_exps` では発生しないが、製品 guard では必ず `src1->ne[1] == 10` を検査し、`ne[1] != 10` や非連続 stride は既存経路へ fallback させる。
- `ids->nb[1]` については、試作の `pitch == 10 || pitch == 512` 限定よりも、`ids->nb[0] == sizeof(int32_t)` かつ `ids->nb[1] >= 10 * sizeof(int32_t)` かつ `ids->nb[1] % sizeof(int32_t) == 0` として `pitch = int(ids->nb[1] / sizeof(int32_t))` を受け入れる方が、標準 view (`2048 B`)・compact (`40 B`)・将来のアライメント変更すべてに安全に対応できる。

---

## 4. Expert 割当数の偏りと空 expert の発生（保存済み実測データ）

### 4.1 保存済み実測 routing 分布（`MOE-TOPK-1` / `MOE-TOPK-2`）
`docs/evox2/R6-ROCM-MOE-EXPERT-ROUTING-RGP-SUMMARY-2026-11-07.md`、`R6-ROCM-MOE-TOPK-64K-GATE-2026-11-07.md`、`R6-ROCM-MOE-TOPK-MULTI-UBATCH-2026-11-07.md` に記録された、同一ベースモデル（Qwen3.8-Flash-Next, `E=512, S=10`, `ubatch=1024`, `R=10,240`、ただし量子化は `Unsloth Ple16 IQ3_XXS`）の実測値：

| KV / 0-based UBatch | Layer | 入力 | 有効 expert 数 (`U / 512`) | 空 expert 数 (`512 - U`) | 単一 expert 最大割当 (`max_e`) | 必要 J32 タイル最大幅 (`ceil(max_e/32)`) | 総 J32 タイル数 `T32 = Σ ceil(m_e/32)` | Top-10 expert 集中率 |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| Smoke (u0) | 19 | Code | 416 | **96** (18.8%) | **591** | **19** | 614 | — |
| 16k (u15) | 19 | Code / Lit | 351 / 341 | **161 / 171** | 未記載 | — | 560 / 565 | 26.71% / 37.11% |
| 32k (u31) | 19 | Code / Lit | 392 / 321 | **120 / 191** | 未記載 | — | 592 / 549 | 23.73% / 36.55% |
| 48k (u47) | 19 | Code | 348 | **164** (32.0%) | **735** | **23** | 566 | **38.34%** |
| 48k (u47) | 19 | Lit | 357 | **155** (30.3%) | **671** | **21** | 566 | 31.82% |
| 16k (u15) | 23 | Code / Lit | 345 / 339 | **167 / 173** | 未記載 | — | 556 / 572 | 31.93% / 39.69% |
| 32k (u31) | 23 | Code / Lit | 380 / 352 | **132 / 160** | 未記載 | — | 572 / 573 | 23.87% / 37.59% |
| 48k (u47) | 23 | Code | 394 | **118** (23.0%) | **460** | **15** | 589 | 23.78% |
| 48k (u47) | 23 | Lit | 348 | **164** (32.0%) | **582** | **19** | 568 | 29.72% |
| （参考: 試作基準） | — | `balanced512-fixed` | 512 | **0** (0%) | **20** | **1** | 512 | 1.95% |

- 全 13 サンプルで `bad_ids = 0`、同一 token 内での 10 expert ID の重複なし、`-1` sentinel なし。

### 4.2 試作から製品統合への設計含意（極めて重要）
1. **空 expert の常時発生**: 実モデルでは 1 ubatch あたり **118〜191 個（約 23〜37%）の空 expert** が発生する。現行 F32+SGEMM は空 expert をホスト側で skip できるが、FAST MMQ 側も空 expert を無駄に起動しない構造が重要。
2. **単一 expert への強い集中（`max_expert_slots = 460..735`）**:
   - `balanced512-fixed` では全 expert が `20 <= 32` のため `grid.y = 1` だったが、実モデルでは `max_e = 735`（`23` タイル）に達する。
   - **現行試作 `fast_mmq_proto.hip` の制約**: 試作ではホストが fixture から `maximum` を事前取得し `nx = ceil(maximum / 32)` を `grid.y` に渡している。しかし**製品 `MUL_MAT_ID` ではホストは `max_expert_slots` を事前に知らない**。
   - もし単純に 3D grid `dim3(40, ceil(T/32), 512)` を使うと、`T=1024` で `40 × 32 × 512 = 655,360` ブロックを起動することになり、実際に仕事をする `~566 × 40 = 22,640` ブロック以外（**約 96.5%**）が空 return になる上、万一重複 ID で `count[e] > T` となると欠落する。
   - 一方、GPU grouping カーネルで **フラットな active tile table** を生成すれば、`T=1024, E=512, S=10` の任意の分布（全 10,240 件が 1 expert に集中する場合を含む）で総タイル数は数学的に `<= E + ceil(R/32) = 832` 以下となり、起動ブロック数は `40 × 832 = 33,280`（約 **20 分の 1**、有効率約 68%）に抑えられ、D2H 同期も `max_expert_slots` の事前知識も不要になる（詳細は `PRODUCT-INTEGRATION-PLAN.md` §3.3）。
3. **総タイル数の増加幅**: 実測 `T32 = 549〜614` は `balanced512-fixed` の `512` に対して **+7%〜+20%** 程度に収まっており、単体 7.10× の大部分が実モデル偏り分布でも維持される構造的見込みがある（ただし実測は未実施）。

---

## 5. TG と PP の dispatch 条件の違い

| 経路 | トークン軸 `T = dst->ne[2]` | 現行実験版 (`ce6ce3646` + TG direct dot) | 統合設計後の推奨 dispatch |
|---|---|---|---|
| **TG（1 token 生成 / 最終層 crop `T=1`）** | `T == 1` | `GGML_HIP_FAST_TG_DIRECT_DOT=1` なら `rocmfp4_fast_tg_direct_dot`（F32 積和、量子化なし）。OFF 時は既存 F32 展開＋SGEMM。 | **完全無変更**。FAST PP MMQ の guard は **`T >= 2`** を要求し、`T == 1` は絶対に進入させない。 |
| **PP（通常 ubatch / 端数 ubatch / MTP 小 batch）** | `2 <= T <= 2048` | TG 直接 dot は `dst->ne[2] == 1` 不成立で必ず不発。全件が既存 F32 展開＋SGEMM へ進む。 | `GGML_HIP_FAST_PP_MMQ=1` かつ全 guard 成立時のみ FAST PP MMQ を実行。未設定・0・条件外は既存 F32 展開＋SGEMM へ fallback。 |
| **大 batch（`T > 2048` 等）** | `T > 2048` | 既存 F32 展開＋SGEMM。 | 初回統合では `T <= 2048` 上限で guard 拒否し既存経路へ fallback（scratch 上限管理のため）。 |

> **補足（MTP ON 時の `T = 2..3` に関する注意）**:
> MTP ON（`DraftMax = 2`）の検証ステップでは `T = 2` または `3` の小 batch が発生する。`T = 2..3` では `Q8_1` 量子化＋3 dispatch 固定費に対して TG 相当の負荷になり得るため、初回統合の最小しきい値は **`T >= 2`（または `T >= 16` のような PP 専用下限）** を検討対象とする。本設計では既定下限を **`T >= 2`（ただし `T == 1` は厳格除外）** としつつ、MTP ON 検証（`MODEL-VALIDATION-PLAN.md` Gate 3）で `T = 2..3` の TG/検証速度と draft acceptance rate を確認し、必要なら下限を引き上げる設計とする（ハードコード定数 1 箇所で調整可能）。

---

## 6. 未取得データ・推測と事実の分離

以下は現時点でリポジトリ内に実測データが存在しない事項であり、推測を実測値として扱わない：
1. **ROCmFP4 FAST PLE16 モデル自身での全 48 層 routing 分布**: §4.1 の実測は同一モデル系列の `IQ3_XXS` 版（Layer 19/23, UBatch 0/15/31/47）であり、FAST 量子化・全 48 層・`ubatch=512/256` での実測分布は未取得。
2. **実モデル全体 PP における FAST `ffn_down_exps` の時間占有率**: Q4_K `gate/up`、Flash Attention、PLE16、`ROCm_Host` 拡張（`435.07 MiB`）、`sched_graph_realloc`（31/63 回）との相対比率は未計測。したがって、単体 `7.1024×` から実モデル全体の PP `tok/s` を断定しない。
3. **実モデルでの `T = 2..3`（MTP ON 検証ステップ）における FAST PP MMQ vs 既存 SGEMM の損益分岐点**: 未計測。
4. **`ce6ce3646...` および `a650d641...` の直接ソースコード全文**: 本コントローラ上のローカル Git オブジェクトに存在しないため、`HIP-5A-SOURCE-TRACE.md`、`pp-optimization-2a/CODE-PATHS.md`、`hip-fast-tg-direct-dot.patch` の検証済み抜粋に依拠している。次工程 `HIP-5C-2C-C-2` の実装着手時に、EVO-X2 または取得済み clone 上で対象ブランチの `ggml-cuda.cu` の該当行を最終照合すること。
