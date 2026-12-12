# HIP-5C-2C-A: FAST MMQ 限定試作 実装設計書（IMPLEMENTATION-PLAN）

本書は、次工程（`HIP-5C-2C-B`）の実装担当者が再調査なしで着手できる粒度で、PP-A0 独立実験 EXE への FAST MMQ 限定試作追加を設計する。今回は設計のみであり、ソースファイルは一切変更していない。

---

## 1. 全体方針と隔離構成

- **実装形態**: 既存 `d53r11c`（確定ベースライン EXE）および `w68/build-h3n`（`ggml-hip.dll`, `ggml.dll`, `ggml-base.dll`）には**一切手を加えない**。
- 新規隔離ステージ（例: `C:\llama-build\automation\d53c2cb\`）へ `tools/evox2/experiments/hip-5/r10-qualification/pp-source/` を複製し、FAST MMQ 試作コードを追加して `runtime\evox2-pp-a0.exe` をビルドする。
- **baseline 維持と切替方式**:
  - 同一ソースから `-DPP_A0_FAST_MMQ_PROTO=0`（既定: 既存 `ggml_backend_graph_compute` 経路）と `-DPP_A0_FAST_MMQ_PROTO=1`（FAST MMQ 試作経路）をビルド可能にする。
  - これにより、既存監督（`run_pp.py` が固定 18 引数・EXE 名 `evox2-pp-a0.exe`・SHA-256 ピンを要求）と衝突せず、EXE の SHA-256 単位で baseline と prototype を厳密に識別・比較できる。

---

## 2. 実装ファイル一覧

| ファイル（隔離ステージ `pp-source/` 配下） | 種別 | 役割・主な変更点 |
|---|---|---|
| `fast_mmq_proto.h` | **新規** | C++ から呼ぶ純粋 C ABI ラッパー宣言（`fast_mmq_workspace`, `fast_mmq_init`, `fast_mmq_run`, `fast_mmq_free`, `fast_mmq_q8_1_ref_dot` 宣言） |
| `fast_mmq_proto.hip` | **新規** | 4 つの HIP デバイスカーネル（`fast_mmq_group_ids`, `fast_mmq_zero_sentinels`, `fast_mmq_quantize_q8_1`, `fast_mmq_gemm_wmma`）とホスト起動・workspace 管理 |
| `fixture.h` | 変更（小） | `numeric_q8` 構造体（Stage 1 `Q8_1` 参照と Stage 2 元 F32 参照の分離結果）および `dot_q8_1_ref` / `compare_q8_1` 宣言を追加 |
| `fixture.cpp` | 変更（小） | CPU `Q8_1` 量子化参照 `dot_q8_1_ref` と `compare_q8_1` を追加（既存 `dot` / `compare` は無変更） |
| `gpu.cpp` | 変更（中） | `#ifdef PP_A0_FAST_MMQ_PROTO` 時に `fast_mmq_workspace` を初期化・解放し、`compute()` 内で `fast_mmq_run(...)` を呼び出し、`compare_q8_1` を実行 |
| `report.h` / `report.cpp` | 変更（小） | 既存 `result.json`（厳密 14 キー `pp-a0-result-v1`）の互換を維持しつつ、FAST MMQ 時のみ sidecar `mmq-numeric.json`（Stage 1/Stage 2 両統計）を出力 |
| `main.cpp` | 変更（極小） | CPU ビルド時の `reference-q8` コマンド（任意・オフライン単体テスト用）を追加。既存の `plan` / `run` 18 引数契約は無変更 |

※ 製品コード（`ggml/` 配下）および既存監督（`candidate-source/live/`, `candidate-source/r1/`）は初回試作では変更しない（監督接続時の制約は §8 参照）。

---

## 3. 最小変更の実装順序

1. **Step 1（CPU 参照・オフライン単体検証）**: `fixture.h` / `fixture.cpp` に `dot_q8_1_ref` と `compare_q8_1` を追加し、CPU ビルドで `balanced512-fixed` および `small-*` の `Q8_1` 参照値と元 F32 参照値との差分分布をオフライン確認する。
2. **Step 2（HIP カーネル単体実装）**: `fast_mmq_proto.h` / `fast_mmq_proto.hip` に 4 カーネル＋workspace 管理を実装する。
3. **Step 3（`gpu.cpp`・`report.cpp` 結線）**: `#if PP_A0_FAST_MMQ_PROTO` ガードで `fast_mmq_init` → `fast_mmq_run` → `fast_mmq_free` と `mmq-numeric.json` 出力を結線する。
4. **Step 4（隔離ステージビルド・静的検査）**: TheRock 10.0.0 `clang++.exe` で `fast_mmq_proto.hip` を `-x hip --offload-arch=gfx1151` コンパイルし、`evox2-pp-a0.exe` をリンク。インポート DLL が既存 16 DLL 閉包内（`amdhip64_7.dll` 追加のみ、`H3N_CORE` 既存）であることを確認する。
5. **Step 5（小規模数値検証）**: `small-valid` → `small-edges`（重複 expert＋`-1`＋非ゼロ offset）→ `small-sentinel`（全 `-1`）で Stage 1 全点一致＋sentinel `+0.0f` を確認。
6. **Step 6（`balanced512-fixed` A/B 計測）**: 同一 boot・同一監督版で `d53r11c`（baseline）と新ステージ（FAST MMQ）を計測比較する。

---

## 4. カーネル入出力と擬似コード設計

対象形状（`balanced512-fixed`）: `E=512`（`small-*` は `32`）, `M=2560`, `K=640`, `S=10`, `T=1024`（`small-*` は `2`/`16`）, `R = T * S = 10,240`。
入力ポインタはすべて `ggml_backend_alloc_ctx_tensors` 済みの `ROCm0` デバイスポインタ：
- `w`: `const block_rocmfp4_fast *`（`g.w->data`、連続 `[K/32, M, E]`, 末尾に `MATRIX_ROW_PADDING` 204 B 確保済み）
- `x`: `const float *`（`g.x->data`、連続 `[K, S, T]`、`s11 = K = 640`, `s12 = S * K = 6400`）
- `ids`: `const int32_t *`（`g.ids->data`、view offset 適用済み、`si1 = ids->nb[1] / 4`、`2048/4 = 512` または `40/4 = 10`）
- `y`: `float *`（`g.y->data`、連続 `[M, S, T]`、`stride_col_dst = M = 2560`）

### 4.1 Kernel 1: `fast_mmq_group_ids`（`O(E+R)` GPU grouping）

- **Grid / Block**: `grid(1, 1, 1)`, `block(256, 1, 1)`、静的 LDS `int32_t counts[512]` + `int32_t offsets[512]`（計 4 KiB、`E <= 512` 前提）。
- **入出力**:
  - 入力: `ids`, `E`, `T`, `S=10`, `si1`
  - 出力: `ids_src1[R]`, `ids_dst[R + J - 1]`（末尾 `J-1` は 0 初期化）, `expert_bounds[E + 1]`, `invalid_flag[1]`（`id < -1 || id >= E` 検出時 `1`）, `sentinel_count[1]`（`id == -1` 件数）
- **擬似コード**:
```cpp
__global__ void fast_mmq_group_ids(
    const int32_t * __restrict__ ids,
    int32_t * __restrict__ ids_src1,
    int32_t * __restrict__ ids_dst,
    int32_t * __restrict__ expert_bounds,
    int32_t * __restrict__ invalid_flag,
    int32_t * __restrict__ sentinel_count,
    int E, int T, int S, int si1) {
    __shared__ int32_t counts[512];
    __shared__ int32_t offsets[512];
    const int tid = threadIdx.x;
    const int R = T * S;

    for (int e = tid; e < E; e += 256) counts[e] = 0;
    if (tid == 0) { *invalid_flag = 0; *sentinel_count = 0; }
    __syncthreads();

    // Pass 1: histogram (O(R))
    for (int n = tid; n < R; n += 256) {
        const int t = n / S, s = n % S;
        const int32_t id = ids[t * si1 + s];
        if (id >= 0 && id < E) {
            atomicAdd(&counts[id], 1);
        } else if (id == -1) {
            atomicAdd(sentinel_count, 1);
        } else {
            atomicExch(invalid_flag, 1);
        }
    }
    __syncthreads();

    // Pass 2: exclusive prefix scan over E <= 512 (single thread or Blelloch scan in LDS)
    if (tid == 0) {
        int acc = 0;
        for (int e = 0; e < E; ++e) {
            offsets[e] = acc;
            expert_bounds[e] = acc;
            acc += counts[e];
        }
        expert_bounds[E] = acc;
    }
    __syncthreads();

    // Pass 3: scatter to compact indices (handles duplicate experts within same token)
    for (int n = tid; n < R; n += 256) {
        const int t = n / S, s = n % S;
        const int32_t id = ids[t * si1 + s];
        if (id >= 0 && id < E) {
            const int pos = atomicAdd(&offsets[id], 1);
            ids_src1[pos] = n; // flat slot index in x: x + n * K
            ids_dst[pos]  = n; // flat slot index in y: y + n * M
        }
    }
    // Zero-pad tail of ids_dst for safe unconditional load in mul_mat_q
    if (tid < 31) {
        ids_dst[R + tid] = 0;
    }
}
```
※ Pass 2 の `E=512` 走査は LDS 上 512 加算（数マイクロ秒未満）のため初回試作は単一スレッドで十分単純・バグフリー。必要なら wave32 並列 scan へ後日置換可能。

### 4.2 Kernel 2: `fast_mmq_zero_sentinels`（`-1` 行の `+0.0f` ゼロ化）

- **Grid / Block**: `grid(R, 1, 1)`, `block(256, 1, 1)`。
- **動作**: 各 block `n = blockIdx.x` が `ids[(n/S)*si1 + (n%S)]` を 1 回読み、`!= -1` なら即 `return`（`balanced512-fixed` では全 10,240 block が 1 命令で即終了、VRAM 書込 0 B）。`== -1` なら `y[n*M + i] = 0.0f`（`float4` で 640 回 store、`+0.0f` ビット `0x00000000` 保証）。

### 4.3 Kernel 3: `fast_mmq_quantize_q8_1`（活性値 `Q8_1` 量子化＋compact 並べ替え）

- **流用元**: `work/save-repo/ggml/src/ggml-cuda/quantize.cu:457-555`（`quantize_mmq_q8_1<MMQ_Q8_1_DS_LAYOUT_D4, false>`）。
- **Grid / Block**:
  - `ne10 = K = 640`, `ne10_padded = 1024`（`MATRIX_ROW_PADDING = 512` 整合）。
  - `block(128, 1, 1)`（1 スレッド 4 float 処理 → 1 block で 512 要素）、`grid(R, 2, 1)`（`blockIdx.y = 0, 1` で `i0 = 0..1023`）。
- **重要修正（2 点）**:
  1. `blockIdx.x >= expert_bounds[E]` なら即 `return`（`-1` sentinel で有効列数 `< R` の場合に未初期化 `ids_src1` を読まない）。
  2. `amax == 0.0f` ガード：
     ```cpp
     const float d_inv = amax > 0.0f ? 127.0f / amax : 0.0f;
     const float d     = amax > 0.0f ? 1.0f / d_inv  : 0.0f;
     char4 q;
     q.x = amax > 0.0f ? (int8_t) roundf(xi.x * d_inv) : 0;
     q.y = amax > 0.0f ? (int8_t) roundf(xi.y * d_inv) : 0;
     q.z = amax > 0.0f ? (int8_t) roundf(xi.z * d_inv) : 0;
     q.w = amax > 0.0f ? (int8_t) roundf(xi.w * d_inv) : 0;
     ```
- **出力配置**: `block_q8_1_mmq`（144 B = `float d4[4]` + `int8_t qs[128]`）、`ib = k_block * R + blockIdx.x`（`mmq.cuh:912` の `y + ncols_y * (kb0*qk/128) * sz` と完全一致、`ncols_y = R`）。

### 4.4 Kernel 4: `fast_mmq_gemm_wmma`（FAST MMQ + RDNA3.5 `int8` WMMA）

- **流用元**: `mmq-load-tiles.cuh:1584-1649`（`MXFP4` ローダー）、`mmq-vec-dot.cuh:142-200`（`q8_0_q8_1_mma`）、`mma.cuh:1467-1482`（RDNA3 `int8` WMMA）、`mmq.cuh:473-521, 880-1062`（`write_back_mma`, `mul_mat_q`）。
- **固定タイル構成（RDNA3.5 `gfx1151`, wave32, `M=2560`, `fallback=false`）**:
  - `I = 64`, `J = 32`, `nthreads = 128`（`block(32, 4, 1)`）, `occupancy = 2`, `ITER_K = 256`（`blocks_per_iter = 8`）, `sram_stride = 76` int, `MMQ_TILE_NE_K = 32`, `MMQ_TILE_Y_K = 36` int。
  - **LDS サイズ**: `32*4 (ids_dst) + 32*144 (tile_y) + 64*76*4 (tile_x) = 24,192 B`（23.625 KiB）。
  - **Grid**: `nty = 2560 / 64 = 40`, `ntx = (T + 31) / 32`（`T=1024` で `32`、`T=2/16` で `1`）, `ntzw = E`（`512` または `32`）→ `grid(40, ntx, E)`。
  - `col_low = expert_bounds[zt]`, `col_high = expert_bounds[zt + 1]`, `col_diff = col_high - col_low`。`jt * 32 >= col_diff` の空タイルは即 `return`。
- **FAST 固有タイルローダー（`load_tiles_rocmfp4_fast`）**:
  - `kvalues_rocmfp4[16]` = `{0, 1, 2, 3, 4, 6, 8, 10, 0, -1, -2, -3, -4, -6, -8, -10}`（`__device__ constexpr alignas(4) int8_t`）。
  - `rocmfp4_ue4m3_to_fp32_half(uint8_t e)`: `e <= 0x7e ? c_ue4m3_half[e] : 0.0f`（127 要素 `__constant__ float`、508 B）。
  - `bxi = (const block_rocmfp4_fast *) w + (expert * M + row) * 20 + kb0 + kbx`（`stride_row_x = 20` ブロック、`stride_channel_x = 2560 * 20 = 51,200` ブロック）。
  - 安全ガード: `kb0 + kbx < 20` なら `get_int_b1(bxi->qs, kqsx)` → `get_int_from_table_16(aux_q4, kvalues_rocmfp4)`、`>= 20` なら `v = {0, 0}`・`x_df = 0.0f`（`MATRIX_ROW_PADDING` で範囲内だが、明示ゼロでさらに安全）。
- **WMMA 積和と直接 writeback**:
  - `kb0 = 0, 8, 16` の 3 反復。各反復で `tile_y` を前半 128 要素（`MMQ_TILE_NE_K=32` int）と後半 128 要素に分けて 2 回ロードし、`vec_dot`（`__builtin_amdgcn_wmma_i32_16x16x16_iu8_w32` × 2 / 32 要素ブロック）を実行。
  - 完了後、`ids_dst_shared[j]` を用いて `y[ids_dst_shared[j] * 2560 + i] = sum[...]` へ直接書込（`j <= tile_y_max_j` のみ）。

---

## 5. 中間バッファと必要メモリ

`balanced512-fixed`（`T=1024, E=512, K=640, M=2560, S=10, R=10,240, J=32, ne10_padded=1024`）：

| バッファ | 型・要素数 | 要求サイズ (B) | 備考 |
|---|---|---:|---|
| `src1_q8_1` | `block_q8_1_mmq` × `10,240 * 8` + pad `4,608 B` | `11,801,088` | `11.254 MiB`（`144 B/128 要素`） |
| `ids_src1` | `int32_t[10,240]` | `40,960` | `40.0 KiB` |
| `ids_dst` | `int32_t[10,240 + 31]`（128 B 整列） | `41,088` | `40.1 KiB`（末尾 31 要素は 0 埋め） |
| `expert_bounds` | `int32_t[513]`（128 B 整列） | `2,176` | `2.1 KiB` |
| `flags` (`invalid_flag`, `sentinel_count`) | `int32_t[2]`（128 B 整列） | `128` | `128 B` |
| **FAST MMQ scratch 合計** | **単一 `hipMalloc` プール** | **`11,885,440`** | **約 `11.335 MiB`**（現行 `131.33 MiB` から 91.4% 削減） |

- `fast_mmq_init()` で起動時（`measure()` の setup 段階）に一括確保し、全 op（cold / warmup / steady / replay）で再利用、teardown 時に `hipFree` する。
- 既存 2 GiB デバイス予算に対して余裕は十分（約 `11.34 MiB` のみ）。

---

## 6. 処理順序と計時境界

```text
[Setup]
  1. 既存と同じ graph 構築・ggml_backend_load(ggml-hip.dll)・ROCm0 arena 確保（g.w, g.x, g.y, g.root）
  2. fast_mmq_init(ws, E, T, S, K, M): hipStreamCreateWithFlags(&proto_stream, hipStreamNonBlocking) + scratch 一括 hipMalloc
  3. 既存と同じ fixture 生成・upload (g.w, g.x, g.y=0xff) + ggml_backend_synchronize(backend)

[Per-Op Loop (cold / warmup / steady / validation replay)]
  4. ggml_backend_tensor_set(g.root, route.storage) + ggml_backend_synchronize(backend)
  --- 計時開始 (clock::now(), boundary = "input_ready_to_backend_stream_sync_return") ---
  5. fast_mmq_group_ids       <<<1, 256, 0, proto_stream>>>
  6. fast_mmq_zero_sentinels  <<<R, 256, 0, proto_stream>>>
  7. fast_mmq_quantize_q8_1   <<<dim3(R, 2), 128, 0, proto_stream>>>
  8. fast_mmq_gemm_wmma       <<<dim3(40, ntx, E), dim3(32, 4), 24192, proto_stream>>>
  9. hipStreamSynchronize(proto_stream)
  --- 計時終了 (ms(begin)) ---

[Validation & Teardown]
 10. ggml_backend_tensor_get(g.y, actual)
 11. invalid_flag の D2H 確認（!= 0 なら fail-closed）
 12. 2 段階数値検証（Stage 1: compare_q8_1 + Stage 2: compare F32）
 13. capture_module_census → fast_mmq_free(ws) → write_report + write_mmq_numeric_sidecar
```

- **計時境界の同一性**: ステップ 4 で入力準備・stream 同期が完了しており、ステップ 5〜9 が「入力準備完了〜同一ストリーム同期復帰」となるため、既存 baseline（`ggml_backend_graph_compute`）と厳密に同一の計時境界となる。

---

## 7. エラー時の扱い（Fail-Closed）

- 全 HIP ランタイム呼出（`hipMalloc`, `hipStreamCreateWithFlags`, `hipStreamSynchronize`, `hipMemcpy`, `hipFree`）および各カーネル起動直後の `hipGetLastError()` を検査し、`hipSuccess` 以外は即座に `pp::require(false, ...)` で例外送出・非ゼロ終了する。
- `invalid_flag != 0`（`-1` 以外の負値または `>= E` の expert ID）は即 `FAIL`。
- 既存の数値異常（`nonfinite > 0`, `sentinel_mismatch > 0`, Stage 1 `mismatch > 0`）はすべて `FAIL` とし、自動再試行は行わない。
- `fast_mmq_workspace` は RAII デストラクタで `proto_stream` と `scratch` を確実に解放する。

---

## 8. 既存監督との接続・変更要否

`tools/evox2/experiments/hip-5/r10-qualification/candidate-source/`（`live/` および `r1/`）を直接照合した結果：

| 監督要素 | 現行契約（ソース確認済み） | FAST MMQ 試作での変更要否 |
|---|---|---|
| プロセス名（`Observe-PpPresence.ps1:76`） | `$target.ProcessName -ne 'evox2-pp-a0'` | **無変更**（新隔離ステージ内でも EXE 名を `evox2-pp-a0.exe` に維持） |
| 起動引数（`run_pp.py:420-426`） | 固定 18 引数（`argv == capsule["argv"]`） | **無変更**（`-DPP_A0_FAST_MMQ_PROTO=1` コンパイル時切替＋新 EXE SHA-256 を capsule に登録） |
| 環境変数（`run_pp.py:55-62`） | `ENV_REQUIRED` / `ENV_ABSENT` / `RUNTIME_ENV` | **無変更** |
| DLL 閉包・内部 census（`run_pp.py:46-52`） | `H3N_CORE` に `amdhip64_7.dll` が既登録、16 DLL 固定 | **無変更**（`ggml-hip.dll` 無変更、新規 DLL 追加なし） |
| `result.json` 監査（`pp_a0_io.py:209-297`） | `pp-a0-result-v1` 厳密キー集合、`numeric` 14 キー、`max_bound_fraction <= 1` 必須 | **無変更で接続可能**（`fast-mmq` EXE が `result.json` の `numeric` 欄に **Stage 1 `Q8_1` 参照結果** を出力し、Stage 2 の元 F32 比較統計を同ディレクトリの sidecar `mmq-numeric.json` へ保存する場合。**ただしこの数値判定基準の適用には運用者の事前承認が必須**） |

---

## 9. ビルド手順の最小差分（参考設計）

既存 `pp-build/compile-process.json` のコマンドに対する最小差分（実機ビルドは次工程で別途承認後に実施）：

1. HIP カーネルのオブジェクト化（`gfx1151` 固定）:
   ```text
   clang++.exe --target=x86_64-pc-windows-msvc -x hip --offload-arch=gfx1151 -std=c++17 -O2 -DNDEBUG -DGGML_USE_HIP -D__HIP_PLATFORM_AMD__ -fms-runtime-lib=dll -ffp-contract=off -I<TheRockRoot>\include -c fast_mmq_proto.hip -o fast_mmq_proto.obj
   ```
2. 既存 4 `.cpp` のコンパイル＋リンク（`-DPP_A0_FAST_MMQ_PROTO=1` + `fast_mmq_proto.obj` + `<TheRockRoot>\lib\amdhip64.lib` を追加、既存の `ggml.lib`, `ggml-base.lib`, `bcrypt.lib` は不変）。
   ※ Windows TheRock 10.0.0 における `amdhip64.lib` の正確な相対パスおよび `clang++ -x hip` のリンクフラグは、次工程の build preflight（実機）で確認する。
