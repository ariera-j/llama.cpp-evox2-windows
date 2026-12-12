# HANDOVER-HIP-5C-2C-C-2: 次工程（限定 opt-in 製品統合実装・検証）への引き継ぎ

- **前工程**: `HIP-5C-2C-C-1`（オフライン調査・設計完了、2026-12-12）
- **固定比較基準**:
  - `main`: `488f82991294752c56fc5a7b361bcd52814b8960`（Tree `39ba1432dc26529d0d2ef01c8d2b0304d4971e79`）
  - 既存 baseline EXE: `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`（SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`）— **無変更保全**
  - FAST MMQ 通常試作版: `C:\llama-build\automation\d53c2cb\runtime\evox2-pp-a0.exe`（SHA-256 `3e938a26e97a726e86c7a50d70abfb650ec814df3c6c9adb5bb73e506dffeadd`）— **無変更保全**
  - 試作ソース: `tools/evox2/experiments/hip-5/fast-mmq-proto-2c/proto/` — **無変更保全**

---

## 1. 次工程開始前に運用者へ確認する意思決定事項（3 点）

1. **進行ルート選択（`MINIMAL-FIXTURE-PLAN.md` §4）**:
   - **ルート 1（推奨・最短）**: Linux オフライン模擬で F1〜F4（空 expert、`31/32/33/63/64/65` 境界、hot `735`、端数 `T=349` + sentinel、compact pitch）を検証後、直接 `ggml-hip` 限定 opt-in 製品統合へ進む。
   - **ルート 2（慎重）**: `d53c2cb` とは別の隔離ステージで F1/F2 のみ単体 GPU 検証してから製品統合へ進む。
2. **実装ベースブランチ / SHA の確定**:
   - 現行 HIP-2/3 累積実験系 `ce6ce3646d7da98b028447b8f42697c78f26f897`（+ `hip-fast-tg-direct-dot.patch` 併存ブランチ）を基準として作業ブランチを切るか、別統合ブランチを切るかを確定する。
3. **事前固定の製品品質判定条件の承認（`MODEL-VALIDATION-PLAN.md` §4）**:
   - ハードゲート（非有限/崩壊 0 件、PPL 相対劣化 `<= +0.5%`）、検索ゲート（平均正答率低下 `< 1 問相当`、再現的退行 0 件）、要約スクリーニング（重大欠陥 0 件）、MTP 受理率低下 `<= 2.0% pt` を実測前に承認固定する。

---

## 2. `HIP-5C-2C-C-2` 実装・検証チェックリスト（全面再調査不要）

### Phase 1: オフライン実装・検証（Linux）
1. 対象ベース SHA の `ggml/src/ggml-cuda/ggml-cuda.cu` で以下 3 箇所の正確な行・シグネチャを照合する：
   - `rocmfp4_fast_supported(dst, device, true)`
   - `rocmfp4_fast_stage_host(ctx, dst)` および `rocmfp4_fast_tg_try_direct_dot(ctx, dst)`（存在する場合）
   - `ggml_cuda_compute_forward` と `ggml_cuda_graph_check_compability`
2. `PRODUCT-INTEGRATION-PLAN.md` §2〜§3 に従い、以下を実装する：
   - 新規 `ggml/src/ggml-cuda/rocmfp4-fast-mmq.cuh`
   - 新規 `ggml/src/ggml-cuda/rocmfp4-fast-mmq.cu`（`fast_mmq_proto.hip` の `lut`, `ue4m3_half`, `lookup4`, `load_tiles_rocmfp4_fast`, `fast_mmq_quantize_q8_1`, `fast_mmq_gemm_wmma` を移植 + フラット `fast_mmq_tile` テーブル + `ctx.stream()` / `ggml_cuda_pool_alloc(ctx.pool())` + `CUDA_CHECK` 非隠蔽 + `GGML_HIP_FAST_PP_MMQ=1` 既定 OFF + `2 <= T <= 2048` ガード）
   - `ggml/src/ggml-cuda/ggml-cuda.cu` へ約 10 行のフック追加（`mmq.cu` / `mmid.cu` / `quantize.cu` / `ggml-vulkan` / `ggml-cpu` / `CMakeLists.txt` は無変更）
3. Linux オフライン CPU 模擬試験（ASan/UBSan）で F1〜F4 および異常系を全件 PASS させる：
   - `F1 skew-hot-empty-1024`（空 160、hot `735`、`31/32/33/63/64/65` 境界）
   - `F2 ubatch512-skew`（`T=512`, hot `368`, 空 ~220）
   - `F3 ubatch256-tail-sentinel`（`T=349`, `-1` sentinel 5%, hot `129`）
   - `F4 boundary-compact-64`（`T=64`, `pitch=40 B`, 重複 ID 含む）
   - ガード拒否試験（`T=1`, `T=2049`, `src1->ne[1]==1`, `PP_MMQ` 未設定/0, `dst` 重複, 非 `gfx1151`）

### Phase 2: Windows 実機ビルド・スモーク（個別承認後）
1. 実機再開時の必須確認（`RUNBOOK.md` 準拠）：
   - 前回 B-5 終了時点の過去カーソル（**現在値として流用禁止・必ず再取得**）：
     - `OS`: `26300.10253`, `boot RecordID`: `75002` (`134415142975000000`), `LUID`: `luid_0x00000000_0x0000d86a`, `System`: `75226`, `Application`: `49460`
   - `tools/evox2/startup-check/configs/startup-manifest.hip5c2c-b5-daily.json` 等で boot・binding・P-MODE・イベント差分を確認。
   - 旧 HOLD 原本と両 lock は変更しない。
2. 未使用の短いディレクトリ（例: `build-r-fmmq1`）で TheRock 10.0.0 / `gfx1151` / VS2022 x64 ビルドを実行（`LLAMA_BUILD_UI=OFF`, `LLAMA_USE_PREBUILT_UI=OFF`、`GLOB` 新規ファイル反映のため必ず新規 configure）。
3. `llama-cli.exe --version`, `--list-devices`, `evox2-build.json` (`BuildIdentity=Verified`), DLL ハッシュ照合を確認。**`test-backend-ops.exe` 自動実行および `-RunBackendTest` は禁止**。

### Phase 3: 実モデル検証（`MODEL-VALIDATION-PLAN.md` 準拠・個別承認後）
1. **Gate 0**: 4k 短文スモーク（`PP_MMQ=0/1`, `PP_MMQ_LOG=1` で初回発火確認、`T=1` 非発火確認）。
2. **Gate 1 / Gate 2**: 32k / 64k 実入力 PP/TG ABBA 3 ラウンド（`MTP=OFF`, `ubatch=1024`, P-MODE `Performance`, 通常監視 2 秒 + ADLX 2,000 ms）。
3. **品質評価（Stage 2）**: 事前承認済みゲートで PPL 比較・MH-128K/MH-Hard（OFF/ON 各 3 反復）・日本語要約スクリーニングを実施。
4. **Gate 3 / Gate 4**: 実運用 `MTP=ON` 確認（`T=2..3` の影響確認）および `UnslothPle16`（IQ3_XXS）非干渉確認（`UnslothOriginal` UMA96GB `--load-mode none` 無人再計測禁止）。

---

## 3. 後回し事項（今回および C-2 初回統合に含めない BACKLOG）
- `fast_mmq_gemm_wmma` の VGPR 削減（現在 `VGPR=256`, `vspill=3`, `LDS=24,192 B`）およびタイル最適化
- F16 展開＋`hipblasGemmEx` 代替案
- `output_hc_down/up`（通常 `MUL_MAT`）の MMQ 化
- `K != 640 / M != 2560 / E != 512 / S != 10` の汎用カーネル化
- FAST `MUL_MAT_ID` の HIP Graph capture 対応
- `ROCm_Host compute buffer` 拡張（`435.07 MiB`）および `sched_graph_realloc`（31/63 回）の独立調査
