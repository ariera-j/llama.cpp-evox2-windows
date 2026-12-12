# HIP-5C-2C-A: FAST MMQ 限定試作 数値・性能検証計画（VALIDATION-PLAN）

本書は、FAST MMQ 限定試作（`HIP-5C-2C-B` 以降）の数値検証方針と A/B 性能検証計画を定義する。既存 baseline の F32 数値契約および既存安全監督契約は一切緩和しない。

---

## 1. 数値検証方針（二段階分離）

FAST MMQ は活性値 `X` に `Q8_1`（32 要素単位 `int8`＋`float` scale）量子化を導入するため、現行 F32 展開＋`hipblasSgemm` とのビット一致および F32 許容誤差（`1e-7 + γ(2K)Σ|wx|`, `γ(1280) ≈ 7.63e-5`）一致を前提にできない。
そこで、**実装不具合の検出**と**量子化誤差の評価**を以下の二段階に分離する。

### 1.1 Stage 1: 実装正当性検証（厳密 `Q8_1` 参照 `dot_q8_1_ref`）

CPU 側で GPU の `fast_mmq_quantize_q8_1` と同一の `Q8_1` 量子化式を実行し、ブロック単位の整数内積を厳密に計算したうえで FP64 累積する参照関数 `dot_q8_1_ref(cfg, x, expert, row)` を定義する：

1. `expert == -1` のとき `{ value = 0.0, bound = 0.0 }`（ビット厳密 `+0.0f` 要求）。
2. 各ブロック `b = 0..19`（`K / 32 = 20` ブロック）について：
   - `amax = max_{0..31} |x[32*b + j]|`
   - `amax > 0` なら `d_inv = 127.0f / amax`, `d_x = 1.0f / d_inv`, `q_x[j] = (int8_t) roundf(x[32*b + j] * d_inv)`；`amax == 0` なら `d_x = 0.0f`, `q_x[j] = 0`。
   - `d_w = rocmfp4_ue4m3_to_fp32_half(block[16])`
   - `sumi = Σ_{j=0..31} int32_t(kvalues_rocmfp4[nibble_j]) * int32_t(q_x[j])`（整数厳密、オーバーフローなし：`|sumi| <= 32 * 10 * 127 = 40,640`）
   - `term_b = double(sumi) * double(d_w) * double(d_x)`
   - `sum += term_b`, `sum_abs += |term_b|`
3. **許容誤差**:
   - ブロック内の整数内積は GPU（`int8` WMMA `int32` 累積）と CPU で**完全一致**する。残る差は 20 ブロックの F32 乗算・累積丸めのみ（`d_w * d_x * sumi` の 20 項和）。
   - したがって `nu_q8 = 4 * (K / 32) * 2^-24 = 80 * 2^-24 ≈ 4.77e-6` とし、**`bound_q8 = 1e-7 + nu_q8 / (1 - nu_q8) * sum_abs`** を Stage 1 許容誤差とする（`float` の `roundf` tie-breaking が GPU/CPU で 1 ULP ずれるケースはオフライン CPU テストで事前に有無を確認し、万一 tie が発生する場合は `fixture.cpp` 入力値と GPU 結果から実測確認する）。
4. **必須不変条件（既存と同一）**:
   - 全出力要素の有限性確認（`balanced512-fixed` で `26,214,400 / 26,214,400`、`nonfinite == 0`）。
   - `-1` sentinel 全要素のビット一致（`float_bits(y[i]) == 0x00000000`、`sentinel_mismatch == 0`）。
   - `small-*` は全出力要素、`balanced512-fixed` は既存と同一の `1,546` 点（各 expert 先頭/末尾/内部行＋最終 token 境界行）を照合。

### 1.2 Stage 2: 量子化誤差評価（元 F32 FP64 参照 `dot` との比較）

- 既存 `fixture.cpp:285-301` の `dot()` を無変更で維持し、同じ `1,546` 点（`small-*` は全点）について元 F32 参照との差分を算出し、sidecar ファイル **`mmq-numeric.json`** へ記録する：
  - `f32_ref_max_abs`, `f32_ref_max_rel_nonzero`, `f32_ref_rms`, `f32_ref_p99_rel`, `f32_ref_cosine_similarity`
  - `q8_ref_compared`, `q8_ref_mismatch`, `q8_ref_max_abs`, `q8_ref_max_bound_fraction`
  - `output_hash`（FAST MMQ 固有の決定論的ハッシュ確認用。baseline の `1cf617311d189595` とは異なることを明記）

### 1.3 運用者承認を求める事項（重要）

既存 `pp_a0_io.py:284-288` は `result.json` の `numeric` 欄が `mismatch == 0 && max_bound_fraction <= 1` であることを `PASS` 条件としている。
FAST MMQ 試作 EXE（`-DPP_A0_FAST_MMQ_PROTO=1`）に限り、以下を適用することについて **次工程の実行前に運用者の明示承認を求める**：
1. `result.json` の `numeric` 欄には **Stage 1（`dot_q8_1_ref`）の照合結果** を格納して `PASS/FAIL` 判定を行うこと。
2. 元 F32 参照との差分統計は **既存許容誤差を緩和せず**、別ファイル `mmq-numeric.json` に全数値を保全すること。
3. 既存 baseline EXE（`d53r11c`、および `-DPP_A0_FAST_MMQ_PROTO=0`）の F32 数値契約は一切変更しないこと。

---

## 2. 段階的検証ゲート

### Gate 0: オフライン CPU 検証（実機接続不要）
- CPU ビルドで `dot_q8_1_ref` と `dot`（元 F32）を `small-valid`, `small-edges`, `small-sentinel`, `balanced512-fixed` に対して実行し、量子化誤差の事前分布（`max_abs`, `rms`, `cosine_sim`）および `roundf` tie の有無を確認する。

### Gate 1: 実機ビルド・静的監査（GPU 起動なし）
- 隔離ステージ（例: `C:\llama-build\automation\d53c2cb\`）で `evox2-pp-a0.exe` をビルド。
- `dumpbin /dependents` 等で DLL 依存が既存 16 DLL 閉包（`ggml.dll`, `ggml-base.dll`, `amdhip64_7.dll`, CRT, Windows system DLL）に収まることを確認。

### Gate 2: 現 boot (`75002`) 実機安全適格化（GPU 本計測前）
- 2026-12-12 11:20 JST 手動点検は正式 clearance ではないため、既存運用手順どおり現 boot `75002` の B3-2 再適格化、正式 `EventAudit`（前回正式カーソル System `74533` / Application `48988` からの全差分確認・更新関連プロセス確認）を完了する。

### Gate 3: 小規模 GPU 数値・境界検証（`verify` モード）
以下の 3 ケースを既存監督経由で 1 件ずつ実行し、全ケース `Stage 1 mismatch == 0`, `nonfinite == 0`, `sentinel_mismatch == 0`, 実行中新規イベント `0`, 回復 3 点 PASS を確認する：
1. `small-valid`（`T=2` または `16`, `E=32`, `pitch=2048/40`, `offset=0`）: 基本 WMMA・LUT・UE4M3・`ids_dst` writeback 検証。
2. `small-edges`（重複 expert ID、`-1` sentinel、非ゼロ `offset`、両 `pitch`、`scale` 境界値 `0,1,7,8,...,126,127,128,255`）: `fast_mmq_group_ids` の重複・sentinel 処理と `ue4m3` 境界値検証。
3. `small-sentinel`（全 slot `-1`）: 空 expert・全行 `+0.0f` ゼロ化検証。

### Gate 4: `balanced512-fixed` A/B 性能検証
- **比較条件**:
  - 同一 boot（`75002`）、同一監督版（`PMODE-FRESHNESS-2` 採用版）、同一 P-MODE（`Performance` Method ID 2）、同一 fixture（`balanced512-fixed`, `seed=1`, `T=1024, E=512, K=640, M=2560, slots=10`）、同一計時境界（`input_ready_to_backend_stream_sync_return`）、同一実行条件（`cold=1, warmup=5, steady=20, replay=1`）。
  - **ペア構成**: Baseline（無変更 `d53r11c\runtime\evox2-pp-a0.exe`）と Prototype（新ステージ `evox2-pp-a0.exe`）を交互（例: B-P-B-P-B-P の各 3 独立プロセス、各 60 steady サンプル）で実行する。
  - **判定基準**:
    - 数値: 全 3 プロセスで Stage 1 `1,546 / 1,546` 一致、`26,214,400` 要素全有限、Stage 2 量子化誤差統計を記録。
    - 安全: 全プロセスで `safety_hold=0`, 新規イベント `0`, 回復 3 点, 内部 census PASS, 両 lock 解放。
    - 性能: プロセス中央値の中央値、全 60 点 median/mean/IQR/CV、および同一 boot Baseline 対比の改善率を算出する（PP-A0 単 op 改善率を実モデル全体 PP `tok/s` と混同しない）。

### Gate 5（後続・初回 PASS 後の拡張）
- `hot8`（極端な不均衡 expert 分布: `n_e = 1024/773/.../1`）と `balanced-rotate` での数値・性能確認。
- 十分な改善が確認できた場合のみ、次工程（`HIP-5C-3` / `HIP-5D`）で `ggml-hip.dll` への統合および実モデル（Qwen3.8-Flash-Next ROCmFP4 FAST PLE16）32k/64k 品質・速度検証へ進む。
