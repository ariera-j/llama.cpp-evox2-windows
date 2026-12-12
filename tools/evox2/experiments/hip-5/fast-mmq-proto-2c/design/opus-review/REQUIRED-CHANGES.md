# HIP-5C-2C-A 必須修正指示書（REQUIRED-CHANGES）

本書は、次工程（`HIP-5C-2C-B`）の実装担当者（Codex）がそのまま実装に適用できる粒度で、BLOCKER 3 件および REQUIRED 6 件の修正内容をファイル名・関数名・条件とともに定義する。

---

## 1. BLOCKER 修正指示（実装開始前に設計反映必須）

### `BLK-01`: Grid 縮小（空ブロック 96.875% 除去）＋ GPU fail-closed 上限検査 ＋ 空タイル早期リターン位置修正

- **対象ファイル・関数**:
  - `fast_mmq_proto.h`: `fast_mmq_run(...)`
  - `fast_mmq_proto.hip`: `fast_mmq_group_ids(...)`, `fast_mmq_gemm_wmma(...)`, `fast_mmq_run(...)`
  - `gpu.cpp`: `measure(...)`, `compute(...)`
- **修正内容**:
  1. `gpu.cpp` の `measure()` で `out.routes` 生成時（計時ループ外）に各 route の `max_expert_slots = *std::max_element(route.counts.begin(), route.counts.end())` を保持し、`compute()` から `fast_mmq_run(..., max_expert_slots, route.valid < R)` へ渡す。
  2. `fast_mmq_run()` で `const unsigned ntx = std::max(1u, (max_expert_slots + 31u) / 32u);` および `const int max_cols_per_expert = int(ntx * 32u);` を算出する（`balanced512-fixed` は `max_expert_slots = 20 -> ntx = 1`, `grid(40, 1, 512) = 20,480` ブロック）。
  3. `fast_mmq_group_ids()` の引数に `int max_cols_per_expert` を追加し、Pass 2（`tid == 0` ループ）内で以下を検査する：
     ```cpp
     if (counts[e] > max_cols_per_expert) {
         atomicOr(invalid_flag, 2);
     }
     ```
  4. `fast_mmq_gemm_wmma()` では、先頭で `col_low = expert_bounds[zt]`, `col_high = expert_bounds[zt + 1]`, `col_diff = col_high - col_low` を読み、**`ids_dst_shared` 初期化および `__syncthreads()` の前に**以下を実行する：
     ```cpp
     if (jt * 32 >= col_diff) {
         return;
     }
     ```
- **完了条件**:
  - `balanced512-fixed` の WMMA grid が `(40, 1, 512)` であること。
  - `max_expert_slots` を意図的に小さく渡した場合に `invalid_flag & 2` で fail-closed 停止すること（単体確認可）。

---

### `BLK-02`: CPU/GPU `Q8_1` 量子化除算の IEEE-754 正確丸め統一（`roundf` 厳密 0.5 タイ対策）

- **対象ファイル・関数・ビルド**:
  - `fast_mmq_proto.hip`: `fast_mmq_quantize_q8_1(...)`
  - `fixture.cpp`: `dot_q8_1_ref(...)`
  - ビルドコマンド（`fast_mmq_proto.hip` コンパイル時）
- **修正内容**:
  1. `fast_mmq_proto.hip` の `fast_mmq_quantize_q8_1` で近似逆数を使わず、IEEE-754 正確丸め FP32 除算を明示する：
     ```cpp
     const float d_inv = amax > 0.0f ? __fdiv_rn(127.0f, amax) : 0.0f;
     const float d     = amax > 0.0f ? __fdiv_rn(1.0f, d_inv)  : 0.0f;
     ```
  2. `fast_mmq_proto.hip` のコンパイルコマンドに `-ffp-contract=off` に加えて **`-fhip-fp32-correctly-rounded-divide-sqrt`** を付与する（既存 `.cpp` も `-ffp-contract=off` 維持）。
  3. `fixture.cpp` の `dot_q8_1_ref` でも完全に同一の式 `d_inv = amax > 0.0f ? 127.0f / amax : 0.0f;`, `d_x = amax > 0.0f ? 1.0f / d_inv : 0.0f;`, `q_x[j] = amax > 0.0f ? int8_t(std::roundf(x[32*b + j] * d_inv)) : 0;` を `float` 精度で実行する。
- **完了条件**:
  - `small-valid` / `small-edges` / `balanced512-fixed` の全照合点で Stage 1 `mismatch == 0` かつ `max_bound_fraction <= 1.0` となること。

---

### `BLK-03`: プリプロセッサガードを `#if PP_A0_FAST_MMQ_PROTO` へ全面統一

- **対象ファイル**: `fixture.h`, `fixture.cpp`, `gpu.cpp`, `report.h`, `report.cpp`, `main.cpp`
- **修正内容**:
  1. `fixture.h` の先頭付近に以下を定義する：
     ```cpp
     #ifndef PP_A0_FAST_MMQ_PROTO
     #define PP_A0_FAST_MMQ_PROTO 0
     #endif
     ```
  2. 全ソースファイルで **`#ifdef PP_A0_FAST_MMQ_PROTO` を禁止**し、必ず **`#if PP_A0_FAST_MMQ_PROTO`** を使用する。
- **完了条件**:
  - `-DPP_A0_FAST_MMQ_PROTO=0` 指定時に既存 baseline 経路（`ggml_backend_graph_compute`）のみがコンパイルされ、`fast_mmq_proto.h` / `amdhip64.lib` に依存しないこと。

---

## 2. REQUIRED 修正指示（実装時に対応必須）

### `REQ-01`: `invalid_flag` の sticky（latched）化

- **対象ファイル・関数**: `fast_mmq_proto.hip`（`fast_mmq_init`, `fast_mmq_group_ids`, `fast_mmq_check_invalid`）
- **修正内容**:
  - `fast_mmq_init()` で `hipMemset(ws->invalid_flag, 0, sizeof(int32_t))` を 1 回だけ実行する。
  - `fast_mmq_group_ids()` から `*invalid_flag = 0;` を**削除**する（複数 op 間で異常を保全）。
  - 不正 expert ID（`id < -1 || id >= E`）は `atomicOr(invalid_flag, 1)`、grid 上限超過（`counts[e] > max_cols_per_expert`）は `atomicOr(invalid_flag, 2)` とする。
  - `gpu.cpp` の validation 後に `invalid_flag` を 1 回 D2H 読出し、`!= 0` なら即 `pp::require(false, ...)` で fail-closed 終了する。

### `REQ-02`: `mmq-numeric.json` の厳密紐付け・ゼロ参照安全化・限定事後検証

- **対象ファイル・関数**: `fixture.h`, `fixture.cpp`（`compare_q8_1`）, `report.h`, `report.cpp`（`write_mmq_numeric_sidecar`）, `gpu.cpp`（`run_gpu`）, 新規オフライン検証スクリプト `verify_mmq_sidecar.py`
- **修正内容**:
  1. `gpu.cpp` の `run_gpu()` で既存の `sha256(module_path(nullptr))` を呼び、`exe_sha256` を取得する。
  2. `write_mmq_numeric_sidecar()` は `marker("file_output")` 後・`result.json` rename 前に `mmq-numeric.json.tmp` → `fs::rename(..., "mmq-numeric.json")` で原子出力する。
  3. 必須フィールド（厳密 JSON、`NaN`/`Inf` 禁止）:
     - `schema`: `"pp-a0-mmq-numeric-v1"`
     - `numeric_contract`: `"stage1-q8_1-proto-only"`
     - `quality_gate_status`: `"not_evaluated_proto_only"`
     - `run_id`, `process_index`, `pid`, `creation_filetime`（文字列）, `exe_sha256`
     - `fixture`: `{ "distribution", "tokens", "active", "pitch", "offset", "seed", "mode", "step" }`
     - `weights_hash`, `activation_hash`, `output_hash`
     - `stage1_q8_1`: `{ "compared", "mismatch", "nonfinite", "sentinel_mismatch", "max_abs", "max_bound_fraction", "rms", "passed" }`
     - `stage2_f32_ref`: `{ "compared", "nonzero_ref_count", "max_abs", "max_rel_nonzero_ref", "p99_rel_nonzero_ref", "rms", "cosine_similarity", "ref_norm_l2", "actual_norm_l2" }`
  4. **ゼロ参照安全化（`small-sentinel` 対策）**:
     - `ref_norm_l2 == 0.0 || actual_norm_l2 == 0.0` のとき `cosine_similarity` は `null`。
     - `nonzero_ref_count == 0` のとき `p99_rel_nonzero_ref` は `null`、`max_rel_nonzero_ref` は `0.0`。
     - 全出力数値に `std::isfinite(...)` 検査を入れ、非有限なら例外送出する。
  5. **限定事後検証スクリプト（`verify_mmq_sidecar.py`、既存監督無変更）**:
     - 入力: `capsule.json`, `worker/<run_id>/result.json`, `worker/<run_id>/mmq-numeric.json`。
     - 検証: `mmq-numeric.json.tmp` 不在、厳密 JSON パース（`parse_constant` 拒否）、`schema == "pp-a0-mmq-numeric-v1"`、`numeric_contract == "stage1-q8_1-proto-only"`、`run_id`/`process_index`/`pid`/`creation_filetime`/`weights_hash`/`activation_hash`/`output_hash`/`fixture`/`stage1_q8_1` が `result.json` と完全一致、`exe_sha256 == capsule["build_pins"]["exe"]["sha256"]`、`stage1_q8_1.passed == True`。
     - 1 項目でも欠落・不一致があれば非ゼロ終了とし、試作 PASS として扱わない。

### `REQ-03`: 境界ガード・LUT 整列・128 B プール整列・初期ゼロ化

- **対象ファイル・関数**: `fast_mmq_proto.hip`（`fast_mmq_init`, `load_tiles_rocmfp4_fast`）
- **修正内容**:
  1. `load_tiles_rocmfp4_fast` の `x_qs` ループ（`kb0 + kbx < 20`）と `x_df` ループ（`kb0 + kbxd < 20`）の**両方**に境界ガードを入れ、`>= 20` 時はグローバルロードせず `0` / `0.0f` を書き込む。
  2. `kvalues_rocmfp4[16]` を `alignas(4)` で宣言する。
  3. 単一 `hipMalloc` プール内の全サブバッファ先頭を `align128(offset)` で整列する。
  4. `fast_mmq_init()` で `ids_dst` および `src1_q8_1` 全体を `hipMemset(..., 0, ...)` で初期ゼロ化する。

### `REQ-04`: `fast_mmq_zero_sentinels` 起動方針の統一と HIP `__shfl_xor`

- **対象ファイル・関数**: `fast_mmq_proto.hip`（`fast_mmq_run`, `fast_mmq_quantize_q8_1`）
- **修正内容**:
  1. `fast_mmq_run` に `bool has_sentinels`（`route.valid < R`）を渡し、`has_sentinels` が真のときのみ `fast_mmq_zero_sentinels` を起動する（`REPORT.md` §2 の「`-1` 有り時のみ +1」と完全一致）。
  2. `fast_mmq_quantize_q8_1` の warp reduction は CUDA 形式の `__shfl_xor_sync(0xFFFFFFFF, ...)` ではなく、標準 HIP wave32 の `__shfl_xor(amax, offset, 32)` を使用する。

### `REQ-05`: RAII 解放順序・`runtime\` 厳密 262 ファイル維持・`build_pins` 契約遵守

- **対象ファイル・運用**: `gpu.cpp`（`measure`）, ビルド/ステージ配置手順
- **修正内容**:
  1. `measure()` 内で `fast_mmq_workspace` の RAII ガードを `buffer` 宣言の**直後**に配置し、`hipGetDevice` で `ggml_backend` と同一デバイス上に `proto_stream` と `scratch` を確保する。これにより `fast_mmq_free()` は `marker_qpc("backend_teardown", teardown_qpc)` の後かつ `ggml_backend_buffer_free` / `ggml_backend_free` の前に必ず実行される。
  2. 隔離ステージ `d53c2cb\runtime\` には `evox2-pp-a0.exe` と固定 261 ファイルのみ配置し、`.obj`/`.pdb`/`.lib` 等の中間生成物は別ディレクトリ（`d53c2cb\build\`）へ分離する。
  3. `capsule["build_pins"]` は既存 6 キー厳密維持とし、`amdhip64.lib` のパス・サイズ・SHA-256 は `PP-A0-BUILD-MANIFEST.json` へ記録する。

### `REQ-06`: `fast_mmq_init` の形状 fail-closed 検査

- **対象ファイル・関数**: `fast_mmq_proto.hip`（`fast_mmq_init`）
- **修正内容**:
  - `E <= 0 || E > 512 || K != 640 || M != 2560 || S != 10 || T <= 0 || R <= 0` のいずれかを満たす場合は即エラーコードを返し、`gpu.cpp` 側で `pp::require(false, ...)` により fail-closed 終了する。
