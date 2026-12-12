# REPORT: HIP-5C-2C-C-1 FAST MMQ 実モデル適用範囲調査・限定製品統合設計

- **工程**: `HIP-5C-2C-C-1`（オフライン調査・設計のみ）
- **作成日**: `2026-12-12`
- **制約遵守**: EVO-X2 への SSH/SCP なし、GPU 起動・ビルドなし、製品・試作・監督コード変更なし、既存数値境界・安全閾値変更なし、起動時点検ツール追加開発なし、GitHub commit/push なし。

---

## 1. エグゼクティブサマリー

`HIP-5C-2C-B` で単体演算 **`7.1024×`**（`46.16050 ms` → `6.49930 ms`、steady 120 点、GPU 数値検証 7/7 PASS）を確認した FAST MMQ 限定試作について、実モデル `Qwen3.8-Flash-Next ROCmFP4 FAST PLE16` への最短かつ安全な製品統合設計を完了した。

### 最重要結論（3 点）

1. **実モデルの FAST `MUL_MAT_ID` は全 48 層 100% が試作と同一形状（`K=640, M=2560, E=512, S=10`）**:
   - 保存済み全テンソル表（1,239 テンソル）から、`ffn_gate_exps` / `ffn_up_exps` は全 48 層が **`Q4_K`**（既存 HIP MMQ 処理済み）であり、`Q4_0_ROCMFP4_FAST` (type 101) の `MUL_MAT_ID` は **全 48 層の `blk.0..47.ffn_down_exps.weight` (`[640, 2560, 512, 1]`) のみ** であることを確認した。
   - 残る FAST テンソル 2 本（`output_hc_down` / `output_hc_up`）はモデル出力部の通常 `MUL_MAT`（各 1.74 MB）であり、初回統合では既存 F32+SGEMM に維持できる。
   - **結果として、WMMA カーネルの `K/M/E/S` 汎用化を行わずに、実モデルの FAST `MUL_MAT_ID` を 48/48 層（100%）カバー可能である。**
2. **試作から製品統合への実質的ギャップは「routing 偏りへの 0 同期対応」と「backend context 統合」の 2 点**:
   - 既存 `MOE-TOPK-1/2` 実測データ（同一モデル系列 `T=1024, E=512, S=10`）より、実モデルでは **空 expert 118〜191 個** と **単一 hot expert 最大 735 割当（23 タイル）** が発生する。
   - 試作の「ホスト側 `maximum` 事前指定 + 3D grid」を、GPU grouping カーネル内で構築する **フラット active tile table（最大 `832` タイル、約 6.7 KiB）** へ置換することで、ホスト同期 0 回・`max_expert_slots` 未知対応・空ブロック約 20 分の 1 削減を実現する。
   - 独自 stream / `hipMalloc` / 末尾 sync を廃止し、製品標準の `ctx.stream()`・`ggml_cuda_pool_alloc(ctx.pool())`（`T=1024` で約 `11.34 MiB`、現行 SGEMM 比約 `120 MiB` 削減）へ統合する。
3. **最小侵襲の限定 opt-in 統合（新規 2 ファイル + `ggml-cuda.cu` 約 10 行）で最短実モデル検証へ接続**:
   - 環境変数 `GGML_HIP_FAST_PP_MMQ=1`（既定 OFF）、`2 <= T <= 2048`（`T=1` を厳格除外して TG 直接 dot を完全保護）、`gfx1151` Windows HIP 限定、guard 不成立時は既存 SGEMM へ fallback、演算開始後の HIP エラーは `CUDA_CHECK` で非隠蔽。
   - 既存 `mmq.cu` / `mmid.cu` / `quantize.cu` / `ggml-vulkan` / `ggml-cpu` は **一切変更しない**。

---

## 2. 固定チェックポイントと SHA 確認結果

| 対象 | 確認結果 |
|---|---|
| `main` チェックポイント (`work/hip5c2c-b-save/repo`) | HEAD `488f82991294752c56fc5a7b361bcd52814b8960` / Tree `39ba1432dc26529d0d2ef01c8d2b0304d4971e79`（clean 一致） |
| SAVE レビュー ZIP (`HIP-5C-2C-B-SAVE-REVIEW-20261212.zip`) | SHA-256 `50ff8adab31226eb1672fab51d7367cc0f4bd1dac07cdfe248d36d7a98a19879` 一致 |
| ローカル `./rules-main` | HEAD `1918224594fa7478199f06d6bbf11ab48f117905`（Tree `ed18ba32768c62c119537a7c6f70d50dc15ef5bd`、無変更保全。`488f8299...` との運用文書差分は `RUNBOOK.md`/`KNOWN-ISSUES.md` の 2C-B-SAVE 追記のみ） |
| 固定製品ブランチ (`a650d641...`) | ローカル Git オブジェクトなし。正本文書より HIP FP4 未統合を確認 |
| 実験 DLL 元 (`ce6ce3646...`) | ローカル Git オブジェクトなし。`HIP-5A-SOURCE-TRACE.md`・`CODE-PATHS.md`・`hip-fast-tg-direct-dot.patch` より `ggml-cuda.cu` 経路を確認 |
| 試作ソース・EXE (`d53c2cb`, `d53r11c`) | 無変更保全（`3e938a26...`, `b7f6ccbc...`） |

---

## 3. 観測事実・前提・未確認事項・制約の分離

### 3.1 観測事実（直接検証済み）
- `AgentionRocmFp4FastPle16`（1,239 テンソル）の全 `Q4_0_ROCMFP4_FAST` テンソルは 50 本（`blk.0..47.ffn_down_exps.weight` `[640, 2560, 512]` × 48 + `output_hc_{down,up}.weight` × 2）。`ffn_gate/up_exps` は 48 層すべて `Q4_K`。
- `MOE-TOPK-1/2` 実測（同一ベースモデル IQ3_XXS, `T=1024, E=512, S=10`）では、空 expert `96〜191` 個、`max_expert_slots` 最大 `735`、`T32 = 549〜614`、`bad_ids = 0`。
- `ggml/src/ggml-hip/CMakeLists.txt` は `../ggml-cuda/*.cu` と `*.cuh` を `GLOB` で自動編入する。
- 試作 `fast_mmq_proto.hip` は `K=640, M=2560, S=10, E<=512, T<=2048` 固定で、`balanced512-fixed` において `7.1024×`・`11,885,440 B` scratch・Stage 1 `1,546/1,546` PASS・Stage 2 `cosine=0.99999343` を達成済み。

### 3.2 前提・設計判断
- 初回統合は `K=640, M=2560, E=512, S=10` 固定・`2 <= T <= 2048`・`GGML_HIP_FAST_PP_MMQ=1` opt-in・HIP Graph capture 除外維持とする。
- VGPR 削減（現在 `VGPR=256, vspill=3, LDS=24,192 B`）、タイル最適化、F16 展開代替案は初回製品統合後の BACKLOG として明確に後回しにする。
- 追加 fixture（F1〜F4）の検証は、**Linux オフライン CPU 模擬試験で全 4 ケースを通過させた上で、狭い適用条件での製品 opt-in 統合を先行するルート 1** を最短合理案として推奨する（単体 GPU 事前確認を優先する場合は F1/F2 のみ実施するルート 2 も提示）。

### 3.3 未確認事項（推測禁止）
- ROCmFP4 FAST PLE16 モデル自身での全 48 層 routing 分布実測。
- 実モデル全体 PP における `ffn_down_exps` の時間占有率および実モデル PP `tok/s` 改善率。
- 実モデルにおける `Q8_1` 追加量子化の PPL・検索正答率・要約品質・MTP 受理率。
- `T = 2..3`（MTP ON 検証ステップ）における FAST PP MMQ と既存 SGEMM の損益分岐点。
- 対象ブランチ（`ce6ce3646...` 等）実ツリー上での `ggml-cuda.cu` 行番号・コンテキストの最終照合（次工程実装開始時に必須）。

---

## 4. 成果物一覧

| ファイル | 内容 |
|---|---|
| `REPORT.md` | 本総括報告書 |
| `MODEL-SHAPE-AND-ROUTING.md` | 実モデル全テンソル構成、MoE 形状・型、ubatch・stride/pitch、実測 routing 分布、TG/PP 分岐 |
| `MINIMAL-FIXTURE-PLAN.md` | 既存 shape で検証可能な最小追加 fixture 4 ケース（F1〜F4）、メモリ/数値/時間適合性、先行統合ルート比較 |
| `PRODUCT-INTEGRATION-PLAN.md` | ファイル・関数単位の限定 opt-in 統合設計（guard、pool/stream、フラット tile table、エラー非隠蔽） |
| `MODEL-VALIDATION-PLAN.md` | 実モデル性能評価ゲート（Gate 0〜4）および事前固定の製品品質判定基準（Stage 1/2 分離） |
| `HANDOVER-HIP-5C-2C-C-2.md` | 次工程実装担当向けの着手順・意思決定項目・実機再開チェックポイント |
| `SHA256SUMS` | 上記 6 ファイルの SHA-256 チェックサム一覧 |
