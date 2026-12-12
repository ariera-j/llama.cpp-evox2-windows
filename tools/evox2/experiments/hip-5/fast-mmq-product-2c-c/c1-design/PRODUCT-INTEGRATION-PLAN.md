# PRODUCT-INTEGRATION-PLAN: 製品 `MUL_MAT_ID` への限定 opt-in 統合設計

- **タスク**: `HIP-5C-2C-C-1`（オフライン調査・設計のみ、ソース変更なし）
- **作成日**: `2026-12-12`
- **対象ベース**: HIP-2/3 累積実験系（`ce6ce3646d7da98b028447b8f42697c78f26f897` + 必要に応じ `hip-fast-tg-direct-dot.patch` 併存）。将来、固定製品ブランチ（`a650d641ee99198543697e1e3913c593059721f7`）へ HIP FP4 基盤ごと採用する際にも同一構造で適用可能。

---

## 1. 統合原則（不変条件）

1. **明示的 opt-in・既定 OFF**: 環境変数 `GGML_HIP_FAST_PP_MMQ=1`（完全一致 `"1"`）のときのみ有効。未指定・`"0"`・その他値では既定動作（既存 FAST F32 展開＋SGEMM）を一切変更しない。
2. **適用範囲外は既存経路へ完全 fallback**: guard 条件を満たさない場合は GPU 割当・カーネル起動を一切行わず `false` を返し、既存の `ggml_cuda_mul_mat_id`（FAST 展開＋SGEMM）へフォールバックする。
3. **TG 直接 dot 経路の完全保護**: `GGML_HIP_FAST_TG_DIRECT_DOT=1` の `rocmfp4_fast_tg_try_direct_dot`（`dst->ne[2] == 1`）には一切手を加えず、本経路も `dst->ne[2] >= 2` を必須条件とすることで `T == 1` との完全排他性を保証する。
4. **他バックエンド・他量子化への影響ゼロ**: `ggml-vulkan`、`ggml-cpu`、既存 `mmq.cu` / `mmid.cu` / `quantize.cu` を一切変更しない。
5. **ターゲット限定**: Windows HIP (`defined(GGML_USE_HIP) && defined(_WIN32)`) かつ `gfx1151` (wave32) のみ。非対象アーキテクチャではコンパイル時・実行時の双方で無効化する。
6. **演算開始後の HIP エラー非隠蔽**: guard 通過後に pool 確保やカーネル起動を開始した後は、いかなる HIP エラーも `return false` で fallback して隠さず、`CUDA_CHECK` で即座に失敗停止する。

---

## 2. ファイル・関数単位の変更案

変更対象は **新規 2 ファイル + 既存 1 ファイル（約 10 行追記）のみ** に最小化する。

| ファイル | 操作 | 変更概要 |
|---|---|---|
| `ggml/src/ggml-cuda/rocmfp4-fast-mmq.cuh` | **新規追加** | `ggml_hip_rocmfp4_fast_pp_try_mmq(ggml_backend_cuda_context & ctx, ggml_tensor * dst)` の宣言のみ（`#if defined(GGML_USE_HIP) && defined(_WIN32)` ガード）。 |
| `ggml/src/ggml-cuda/rocmfp4-fast-mmq.cu` | **新規追加** | dispatch guard、pool scratch 確保、フラット active tile table 付き GPU grouping、sentinel ゼロ化、`Q8_1` 量子化、`gfx1151` INT8 WMMA カーネル、発火ログ。`ggml/src/ggml-hip/CMakeLists.txt` の `file(GLOB "../ggml-cuda/*.cu")` により自動編入される（**`CMakeLists.txt` 変更不要、ただし初回は CMake 再 configure 必須**）。 |
| `ggml/src/ggml-cuda/ggml-cuda.cu` | **最小変更（~10 行）** | ① `#include "rocmfp4-fast-mmq.cuh"` 追加（`#if defined(GGML_USE_HIP) && defined(_WIN32)`）。<br>② `ggml_cuda_compute_forward` 内の `rocmfp4_fast_tg_try_direct_dot` 呼び出し直後に `ggml_hip_rocmfp4_fast_pp_try_mmq(ctx, dst)` フックを追加。<br>③ `rocmfp4_fast_supported` を共有利用するため、必要に応じ `ggml_hip_rocmfp4_fast_pp_try_mmq` へ `rocmfp4_fast_supported(dst, ctx.device, true)` の結果（または `bool fast_supported`）を引数渡しし、既存 `static` 関数の重複実装を避ける。 |

### 2.1 `ggml-cuda.cu` の呼び出し位置（関数フロー）

```cpp
// ggml/src/ggml-cuda/ggml-cuda.cu : ggml_cuda_compute_forward()
#if defined(GGML_USE_HIP) && defined(_WIN32)
    if (rocmfp4_fast_needs_host_staging(dst)) {
        rocmfp4_fast_stage_host(ctx, dst);
        return true;
    }
    if (dst->op == GGML_OP_MUL_MAT_ID && dst->src[0]->type == GGML_TYPE_Q4_0_ROCMFP4_FAST) {
        if (rocmfp4_fast_tg_try_direct_dot(ctx, dst)) {
            return true; // T == 1 (TG): 既存実験パッチを完全維持
        }
        if (rocmfp4_fast_supported(dst, ctx.device, true) &&
                ggml_hip_rocmfp4_fast_pp_try_mmq(ctx, dst)) {
            return true; // 2 <= T <= 2048 (PP): 新規限定 opt-in FAST MMQ
        }
    }
#endif
    switch (dst->op) {
        ...
        case GGML_OP_MUL_MAT_ID:
            ggml_cuda_mul_mat_id(ctx, dst); // 既存 FAST F32 展開 + SGEMM fallback
            break;
```

- **利点**:
  - `rocmfp4_fast_stage_host` が先にあるため、host X/dst の特殊ケースは既存ロジックで処理される。
  - `rocmfp4_fast_tg_try_direct_dot` が先にあるため、TG 直接 dot の動作・ログ・優先順は一切変わらない。
  - `ggml_cuda_mul_mat_id`・`mmq.cu`・`mmid.cu`・`quantize.cu` に一切触れず、既存量子化（`Q4_K` の `ffn_gate/up` や `IQ2_S`/`IQ4_NL` 等）のコードパスに 1 行の差分も生じない。

---

## 3. 各サブシステムの詳細設計

### 3.1 Dispatch Guard（`rocmfp4_fast_pp_mmq_supported`）

すべての条件を **HIP API / pool alloc の実行前** に検査し、1 つでも不成立なら即座に `return false`（fallback）する：

| 区分 | チェック項目 | 許容条件 | 不成立時の動作 |
|---|---|---|---|
| **opt-in** | 環境変数 `GGML_HIP_FAST_PP_MMQ` | 完全一致 `"1"`（初回 `static const bool` キャッシュ、既定 OFF） | 即 `false`（ゼロオーバーヘッド） |
| **ビルド条件** | `GGML_CUDA_FORCE_CUBLAS` | 未定義（定義時は `false` で BLAS 強制を尊重） | `false` |
| **デバイス** | device / arch / wave | `info.physical_device_count == 1`、`!ggml_cuda_unified_memory_enabled()`、`ctx.device == 0`、`info.devices[0].warp_size == 32`、かつ初回キャッシュ済みの `hipGetDeviceProperties` で `gcnArchName` 先頭 7 文字が `"gfx1151"` | `false` |
| **重み `src0`** | 型・shape・stride | `type == GGML_TYPE_Q4_0_ROCMFP4_FAST`、`ne == {640, 2560, 512, 1}`、`nb == {17, 340, 870400, 445644800}` | `false` |
| **ID `ids`** | 型・shape・pitch | `type == GGML_TYPE_I32`、`ne[0] == 10`、`ne[1] == T`、`ne[2] == 1`、`ne[3] == 1`、`nb[0] == 4`、`nb[1] >= 40 && nb[1] % 4 == 0`、`nb[1] / 4 <= INT_MAX` | `false` |
| **トークン数 `T`** | `T = dst->ne[2]` | **`2 <= T && T <= 2048`**（`T == 1` を明示除外） | `false` |
| **活性値 `src1`** | 型・shape・連続性 | `type == GGML_TYPE_F32`、`ne == {640, 10, T, 1}`、`ggml_is_contiguous(src1)`（`nb == {4, 2560, 25600, 25600*T}`、`ne[1] == 1` broadcast は除外） | `false` |
| **出力 `dst`** | 型・shape・連続性 | `type == GGML_TYPE_F32`、`ne == {2560, 10, T, 1}`、`ggml_is_contiguous(dst)`（`nb == {4, 10240, 102400, 102400*T}`） | `false` |
| **メモリ配置** | 4 テンソルの buffer | `src0, src1, ids, dst` すべてが `ctx.device` の標準 CUDA/HIP device buffer（`buft == ggml_backend_cuda_buffer_type(ctx.device)`、`rocmfp4_fast_tg_direct_dot_supported` と同一検査） | `false` |
| **エイリアス** | 出力非重複 | `dst` の `[data, data + ggml_nbytes(dst))` が `src0`, `src1`, `ids` のいずれとも重複しないこと | `false` |

### 3.2 HIP stream・backend context・scratch allocator と寿命管理
- **Stream**: 試作の独自 `hipStreamCreateWithFlags` / 末尾 `hipStreamSynchronize` を廃止し、**`cudaStream_t stream = ctx.stream();`** を使用する。これにより、前後のグラフノード（`ffn_gate/up` → `swiglu` → `ffn_down` → `moe_weighted_reduction`）と同一 stream 上で完全に非同期パイプライン化され、**op ごとのホスト同期回数は 0 回**になる。
- **Scratch Allocator**: 試作の独自 `hipMalloc` / `hipFree` を廃止し、製品標準の **`ggml_cuda_pool_alloc<uint8_t> scratch(ctx.pool(), total_bytes)`** を使用する。
  - `total_bytes` 計算（全サブバッファ 128 B 整列、`R = 10 * T`, `E = 512`, `max_tiles = std::min(R, E + (R + 31) / 32)`）：
    1. `q` (`d4[8 * R + 32]`): `aligned128((8 * R + 32) * 144)`（`T=1024` で `11,801,088 B`）
    2. `src` (`int32_t[R]`): `aligned128(4 * R)`（`40,960 B`）
    3. `dst` (`int32_t[R + 31]`): `aligned128(4 * (R + 31))`（`41,088 B`）
    4. `bounds` (`int32_t[E + 1]`): `aligned128(4 * (E + 1))`（`2,048 B`）
    5. `tiles` (`fast_mmq_tile[max_tiles]`, 8 B/entry = `{int32_t expert, int32_t first}`): `aligned128(8 * max_tiles)`（`T=1024` で `max_tiles = 832` → `6,656 B`）
    6. `meta` (`int32_t[4]` = `{total_tiles, has_sentinel, invalid_flag, reserved}`): `128 B`
  - **合計要求量**: `T=1024` で **`11,891,968 B`（`11.34 MiB`）**、`T=2048` で **`23,777,408 B`（`22.68 MiB`）**。
  - 現行 SGEMM 経路の同時 scratch（`T=1024` で `137,707,520 B` = `131.33 MiB`）比で **約 120 MiB 削減**。
  - **寿命管理**: `ggml_cuda_pool_alloc` の RAII により `ggml_hip_rocmfp4_fast_pp_try_mmq` 抜出時に `ctx.pool()` へ返却され、同一 stream 上の次層 `ffn_down_exps`（48 層連続）で同一メモリ領域が再確保なしで再利用される。
  - **ゼロ初期化範囲の最小化**:
    - 試作ではプール全体（11.88 MB）を初期化時 1 回だけ `hipMemsetAsync` していたが、製品では `ctx.pool()` 再利用メモリのため毎 op で前内容が残る。
    - ただし **毎 op で 11.88 MB 全体を `memset` する必要はない**：
      - `meta[0..3]`（16 B）は `fast_mmq_group_ids_tiled` の先頭（`threadIdx.x == 0`）で初期化。
      - `b.q` のうち `k_block = 20..31`（K=640..1023 のパディング領域）は `fast_mmq_quantize_q8_1` が毎 op で `0` を書き込むため事前 `memset` 不要！
      - `b.q` の末尾 +32 要素（範囲外保護パディング）も、`fast_mmq_gemm_wmma` は `first + j < end ? first + j : first` で常に有効列 `first` を読む（`fast_mmq_proto.hip:148`）ため、そもそも未初期化領域を読まない！
      - 結果として、**毎 op の `hipMemsetAsync` は 0 回** で安全に動作する。

### 3.3 GPU Grouping・`ids` 処理・フラット Active Tile Table（核心変更）

試作 `fast_mmq_proto.hip` からの唯一のアルゴリズム拡張点である。ホスト側で `max_expert_slots` を知らずに、任意の routing 分布（空 expert 多数・hot 集中 `735+`・重複 ID 含む）を 0 同期で処理する：

```cpp
struct fast_mmq_tile {
    int32_t expert;
    int32_t first; // compact array 内の開始列 (end は bounds[expert + 1])
};
```

1. **`fast_mmq_group_ids_tiled<<<1, 256, 0, stream>>>`**:
   - Pass 1: `count[0..511] = 0`, `if (t == 0) meta[0..3] = 0;` → `__syncthreads()` → `n = t; n < R; n += 256` で `e = ids[(n / 10) * pitch + (n % 10)]` を読む。
     - `0 <= e < 512`: `atomicAdd(&count[e], 1)`
     - `e == -1`: `atomicOr(&meta[1], 1)`（`has_sentinel = 1`）
     - その他（範囲外不正 ID）: `atomicOr(&meta[2], 1)`（`invalid_flag` 記録、重み参照はしない）
   - Prefix sum + Tile table 構築（`if (t == 0)`、512 反復のみ、~数 µs）：
     ```cpp
     int total = 0, ntiles = 0;
     for (int e = 0; e < 512; ++e) {
         bounds[e] = cursor[e] = total;
         const int c = count[e];
         for (int off = 0; off < c; off += 32) {
             tiles[ntiles++] = { e, total + off };
         }
         total += c;
     }
     bounds[512] = total;
     meta[0] = ntiles; // total_tiles <= min(R, 512 + (R + 31) / 32)
     ```
   - Pass 2: `__syncthreads()` → `n = t; n < R; n += 256` で `0 <= e < 512` に対し `pos = atomicAdd(&cursor[e], 1); src[pos] = dst[pos] = n;`。
2. **`fast_mmq_zero_sentinels<<<R, 256, 0, stream>>>`**:
   - カーネル先頭で **`if (!meta[1]) return;`** を実行。通常推論（`-1` なし）では 1 回のスカラー読取のみで全 block が即 return し、実質オーバーヘッドを最小化。
   - `meta[1] != 0` のときのみ `expert(ids, n, pitch) == -1` の行へ `+0.0f`（`0x00000000`）を書込み。
   - ※ 将来最適化として、sentinel がある場合も `fast_mmq_zero_sentinels` を `grid(T * 10)` のまま維持するか、`invalid_flag`（範囲外 ID）の扱い（`qNaN` 毒化 vs 既存 `assert` 相当）を契約統一する。初回統合では既存 TG 直接 dot と同じく、`-1` は `+0.0f`、その他範囲外 ID は安全のため重みアクセスせず `+0.0f`（または `qNaN`、要実装時確認）とする。

### 3.4 Q8_1 量子化・WMMA カーネル・Writeback（試作コア 100% 再利用）
- **`fast_mmq_quantize_q8_1<<<dim3(R, 2), 128, 0, stream>>>`**:
  - 試作 `fast_mmq_proto.hip:56-73` と **完全同一**（`col >= bounds[512]` 早期 return、4 要素/thread、XOR `4, 2, 1` の 8 lane 縮約、`__fdiv_rn(127.f, a)` / `__fdiv_rn(1.f, inv)`、`roundf(v[j] * inv)`、`i >= 640` ゼロ詰め）。
  - 試作 B-3 で CPU/GPU の 0.5 丸めタイ 26,416 件を含む全件一致が実証済み。
- **`fast_mmq_gemm_wmma<<<dim3(40, max_tiles, 1), dim3(32, 4), 0, stream>>>`**:
  - 試作 `fast_mmq_proto.hip:134-176` の冒頭 2 行のみをフラット tile table 参照へ変更：
    ```cpp
    const int tile_idx = blockIdx.y;
    if (tile_idx >= b.meta[0]) return;
    const fast_mmq_tile ti = b.tiles[tile_idx];
    const int e = ti.expert, first = ti.first, end = b.bounds[e + 1];
    ```
  - 以降の LDS 構成（`a[64]`, `x[32]`, `dst[32]`, 静的 `24,192 B`）、`load_tiles_rocmfp4_fast`、`__builtin_amdgcn_wmma_i32_16x16x16_iu8_w32` 2 回累積、F32 スケール乗算、および `y[dst[j] * 2560 + row0 + wave * 16 + 2 * l + lane / 16] = sum[h][l]` 直接 writeback は **試作と完全に同一**。
  - デバイスコンパイルガード: `#if defined(__HIP_DEVICE_COMPILE__) && defined(__gfx1151__)` 内でのみ WMMA 組み込みを実体化し、非 `gfx1151` ターゲットでは空カーネル（かつホスト guard が `gfx1151` 以外を必ず拒否）としてビルド互換性を保つ。

### 3.5 Graph Capture 等への影響
- `HIP-5A-SOURCE-TRACE.md` より、`ce6ce3646...` の `ggml_cuda_graph_check_compability` はすでに「非空の FAST `MUL_MAT`/`MUL_MAT_ID` または FP3 `GET_ROWS` を含む split」を HIP Graph capture から明示除外している。
- 初回統合では **`ggml_cuda_graph_check_compability` および `ggml_cuda_mul_mat_id_needs_sync` を変更しない**（capture 除外を維持）。
  - 理由: PP の各 ubatch は KV 長や mask 形状が変化するため graph capture の恩恵が小さく、capture 除外を維持することで capture 中の動的 pool 割当や状態不整合リスクをゼロにできる。

### 3.6 エラー処理と観測ログ
- **エラー非隠蔽**: `ctx.pool()` 確保後の各カーネル起動直後に `CUDA_CHECK(cudaGetLastError())` を実行する。`CUDA_CHECK` はエラー時に `ggml_cuda_error` で即時異常終了し、fallback へすり抜けない。
- **任意発火ログ**: `GGML_HIP_FAST_PP_MMQ_LOG=1` のときのみ、`std::call_once` で初回 1 回だけ
  `ggml_hip: FAST PP MMQ dispatched (K=640 M=2560 E=512 slots=10 T=<T> pitch=<pitch>)`
  を `GGML_LOG_INFO` 出力する（通常計測では OFF にしてログ外乱を防ぐ）。

---

## 4. 既存コード再利用範囲の整理

| コンポーネント | 再利用元 | 再利用形態 |
|---|---|---|
| `lut[16]`, `ue4m3_half[127]`, `lookup4`, `load_tiles_rocmfp4_fast` | `fast-mmq-proto-2c/proto/pp-source/fast_mmq_proto.hip:75-123` | **そのまま移植**（試作原本は無変更保全） |
| `fast_mmq_quantize_q8_1` | `fast_mmq_proto.hip:56-73` | **そのまま移植** |
| `fast_mmq_gemm_wmma` 演算・writeback 本体 | `fast_mmq_proto.hip:134-176` | 冒頭 2 行の `blockIdx.z/y` → `tile_table[blockIdx.y]` 読取のみ変更、演算本体は **そのまま移植** |
| `rocmfp4_fast_supported`・buffer/非重複検査パターン | `ce6ce3646` `ggml-cuda.cu`・`hip-fast-tg-direct-dot.patch:65-103` | 既存関数呼び出し + 同一検査パターン踏襲 |
| `ctx.stream()` / `ggml_cuda_pool_alloc` / `CUDA_CHECK` | 既存 `ggml-cuda` 基盤 | 製品標準インフラをそのまま使用 |
| `mmq.cu` / `mmid.cu` / `quantize.cu` | — | **非改変**（回帰リスク遮断のため独立 TU へ隔離） |
