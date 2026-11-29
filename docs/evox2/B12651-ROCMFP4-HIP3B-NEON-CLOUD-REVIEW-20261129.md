# HIP-3B：FP3 GET_ROWS 実装 独立コードレビュー報告（Cloud版）

## 1. 取得・確認した SHA、文書、ソースの範囲

### 1.1 固定 SHA 照合結果
対象リポジトリ：`https://github.com/ariera-j/llama.cpp-evox2-windows/`

| 区分 | 固定 SHA | 取得・照合状態 | コミット要約 |
|---|---|---|---|
| 文書 `main` | [`6e3c20e8673acd3d08483296278ab59f06584727`](https://github.com/ariera-j/llama.cpp-evox2-windows/commit/6e3c20e8673acd3d08483296278ab59f06584727) | 確認済（ローカル HEAD 一致） | `docs(evox2): record HIP-2E-4C..4D validation, HIP-2 completion, and HIP-3 handoff` |
| HIP-2 最終限定検証済 | [`04962bb45a0a933245404ae76311e7e4ee11e67d`](https://github.com/ariera-j/llama.cpp-evox2-windows/commit/04962bb45a0a933245404ae76311e7e4ee11e67d) | 確認済（origin より取得） | `test(hip): validate ROCmFP4 scheduler copies and pinned output rejection` |
| HIP-3A 実装 | [`3febb7e8929c60703a839a5f38aece85250a560d`](https://github.com/ariera-j/llama.cpp-evox2-windows/commit/3febb7e8929c60703a839a5f38aece85250a560d) | 確認済（`codex/b12651-rocmfp4-hip3a-20261129` 先頭、直親は `04962bb4...`） | `hip: add ROCmFPX FP3 GET_ROWS for gfx1151` |
| 製品基準 | [`a650d641ee99198543697e1e3913c593059721f7`](https://github.com/ariera-j/llama.cpp-evox2-windows/commit/a650d641ee99198543697e1e3913c593059721f7) | 確認済（origin より取得） | `ggml-cuda: keep non-aligned IQ4_NL get-rows weights out of host buffers` |

### 1.2 確認した必読文書（文書 `main`：`6e3c20e8...`）
すべて取得・全文確認済み：
- `docs/evox2/automation/AGENT-RULES.md`, `EVOX2-ENVIRONMENT.md`, `RUNBOOK.md`, `KNOWN-ISSUES.md`
- `docs/evox2/B12651-ROCMFP4-HIP1-DESIGN-20261128.md`
- `docs/evox2/B12651-ROCMFP4-HIP-VALIDATION-PLAN-20261128.md`
- `docs/evox2/B12651-ROCMFP4-HIP1-INDEPENDENT-REVIEW-20261128.md`
- `docs/evox2/B12651-ROCMFP4-HIP2E4D-VALIDATION-20261129.md`
- `docs/evox2/B12651-ROCM002-FINAL-REGRESSION-20261128.md`
- `tools/evox2/experiments/hip2e4/README.md`, `run_hip2e4_suite.unpinned.py`, `test_run_hip2e4_suite.py`

### 1.3 確認したレビュー対象差分・関連ソース（HIP-3A：`3febb7e8...`）
差分 [`04962bb4...3febb7e8`](https://github.com/ariera-j/llama.cpp-evox2-windows/compare/04962bb45a0a933245404ae76311e7e4ee11e67d...3febb7e8929c60703a839a5f38aece85250a560d) は 1 コミット・9 ファイル（`+817 / -3`）：
- 変更 5 ファイル：`ggml/src/ggml-cuda/dequantize.cuh`, `getrows.cu`, `getrows.cuh`, `ggml-cuda.cu`, `ggml/src/ggml-hip/CMakeLists.txt`
- 新規 4 ファイル：`tools/evox2/hip3a/README.md`, `cases.inc`, `fixtures.py`, `harness.cpp`
- 追跡した周辺実装（すべて `3febb7e8...`）：`ggml/rocmfpx/rocmfpx.h`, `ggml/rocmfpx/rocmfpx.c`, `ggml/src/ggml-cuda/common.cuh`, `ggml/src/ggml-backend.cpp`, `ggml/src/ggml.c`, `ggml/CMakeLists.txt`, `ggml/src/CMakeLists.txt`, `src/models/qwen4exp.cpp`, `src/llama-model-loader.cpp`, `src/llama-arch.cpp`, `tools/evox2/hip2a/harness.cpp`, `LICENSE`
- 参照した公式資料：AMD ROCm 7.0 統合 Changelog / HIP 7.x Doxygen（`hipPointerAttribute_t` の `memoryType` → `type` 改名確認）

---

## 2. 最終判定

**判定：GO（HIP-3C ビルド工程へ進行可能）**

- **Critical：0 件 / High：0 件 / Medium：3 件 / Low：4 件**
- HIP-3C ビルド開始前に必須の修正事項（ブロッカー）はない。
- CPU 正本（`rocmfpx_dequantize_row_fp3`）を用いた独立参照検証で、`README.md` 記載の数値 6 ケースの SHA-256 と完全一致、かつ `dequantize_rocmfpx_fp3` の全 256 scale × 8 code（符号付きゼロ含む）の bitwise 一致を Cloud 一時環境内で確認した。
- **限定検証 9 ケースの採否**：**変更なしで採用可能**（ただし `N-FP3-BUF` のテスト強化候補および HIP-3D 監督ツール派生時の必須事項をセクション 4・5 に整理）。

---

## 3. 指摘事項一覧（Critical / High / Medium / Low）

### Critical / High
該当なし（0 件）。

---

### Medium

#### M-1: `hipPointerGetAttributes` 失敗時に HIP のスティッキーエラー状態がクリアされない
- **対象**：[`ggml/src/ggml-cuda/ggml-cuda.cu` L3152-L3159](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/src/ggml-cuda/ggml-cuda.cu#L3152-L3159)（`fp3_get_rows_storage`）
- **発生条件**：`GGML_CUDA_ENABLE_UNIFIED_MEMORY` が有効で、`hipPointerGetAttributes` が非 `hipSuccess`（例：`hipErrorInvalidValue`）を返した場合。
- **ソース上の根拠**：`fp3_get_rows_storage` は `hipPointerGetAttributes(...) != hipSuccess` の際に `(void)hipGetLastError();` を呼ばず `return false;` する。同ファイルの [`ggml_cuda_device_malloc` L213](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/src/ggml-cuda/ggml-cuda.cu#L213) や [`ggml_backend_cuda_device_get_memory` L6647](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/src/ggml-cuda/ggml-cuda.cu#L6647) では非致命エラー後にエラー状態をクリアしている。未クリアのまま後続の `CUDA_CHECK(cudaGetLastError())` に到達すると、無関係な演算で異常終了する可能性がある。
- **既存テストで検出可能か**：不可（`GGML_CUDA_ENABLE_UNIFIED_MEMORY` 無効条件のみ実行のため）。
- **修正案**：
  ```cpp
  const hipError_t err = hipPointerGetAttributes(&attr, reinterpret_cast<const void *>(base));
  if (err != hipSuccess) {
      (void) hipGetLastError();
      return false;
  }
  if (attr.type != hipMemoryTypeDevice || attr.isManaged || attr.device != ggml_cuda_info().devices[device].physical_device) {
      return false;
  }
  ```
- **HIP-3C ビルド開始前に修正必須か**：**不要**（標準構成では `GGML_CUDA_ENABLE_UNIFIED_MEMORY` 無効のため HIP-3C/3D を阻害しない。製品統合前に反映推奨）。

#### M-2: 将来 `integrated=true` が有効化された場合、`ROCm_Host` index の支持判定と実行時 assert が不整合になる
- **対象**：[`ggml/src/ggml-cuda/ggml-cuda.cu` L3130-L3133](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/src/ggml-cuda/ggml-cuda.cu#L3130-L3133)（`fp3_get_rows_storage`）、[`ggml/src/ggml-cuda/ggml-cuda.cu` L7280-L7284](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/src/ggml-cuda/ggml-cuda.cu#L7280-L7284)（`ggml_backend_cuda_device_supports_buft`）
- **発生条件**：`info.devices[device].integrated` が `true` に変更され、かつ `ids` が `ROCm_Host` に配置された場合。
- **ソース上の根拠**：
  - 現行コードでは [`ggml-cuda.cu` L412](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/src/ggml-cuda/ggml-cuda.cu#L412) で `info.devices[id].integrated = false;` が固定されているため**現状は発火しない**。
  - しかし将来 `integrated=true` になった場合、`ggml_backend_cuda_device_supports_buft(ROCm0, ROCm_Host)` が `true` を返すため、[`ggml_backend_sched_split_graph` L1805](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/src/ggml-backend.cpp#L1805) は `ROCm_Host` 上の `ids` を `ROCm0` へコピーしない。一方 `fp3_get_rows_storage` は `executing=false` で `ROCm_Host` `ids` を受理しつつ `executing=true` で拒否するため、[`ggml_cuda_op_get_rows` L488](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/src/ggml-cuda/getrows.cu#L488) の `GGML_ASSERT` で異常終了する。
- **既存テストで検出可能か**：不可（`integrated=false` 固定のため）。
- **修正案**：`ggml_hip_fp3_get_rows_supported` に `!info.devices[device].integrated` を明示条件として加えるか、`!device_buffer` 分岐で `integrated && ggml_backend_buft_is_cuda_host(buf->buft)` の `ids` を `executing=false` 時点でも拒否する。
- **HIP-3C ビルド開始前に修正必須か**：**不要**（HIP-3A 方針で `integrated=false` 維持が前提のため）。

#### M-3: `N-FP3-BUF` のバッファ末尾超過プローブが `w.data` 未追従であり、かつ入出力 alias 負例が未収録
- **対象**：[`tools/evox2/hip3a/harness.cpp` L177-L198](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/tools/evox2/hip3a/harness.cpp#L177-L198)（`check_buffers`）
- **発生条件**：
  1. L178-L180 で `root.data` をバッファ末尾 1 byte 超過位置へ動かしているが、`w.data` を `root.data + w.view_offs` に更新していない（L186 の `index_root.data = UINTPTR_MAX - 3` も `ids.data` 未更新）。現状の実装では L3145 の境界検査が L3149 の `t->data != addr + t->view_offs` より先に走るため L3145 で拒否されるが、仮に L3145 の境界検査が退行しても L3149 で拒否されテストが通ってしまう。
  2. [`ggml-cuda.cu` L3180-L3188](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/src/ggml-cuda/ggml-cuda.cu#L3180-L3188) の `overlaps_dst`（`dst` と `w`/`ids` のアドレス重複拒否）を直接検証する負例が `check_buffers` にない。
- **ソース上の根拠**：`harness.cpp` L170-L198 全文で確認。
- **既存テストで検出可能か**：テスト自体の検出漏れ（実装側の `fp3_get_rows_storage` および `overlaps_dst` の式自体は静的解析上正当）。
- **修正案**：`root.data` 変更時に `w.data = (uint8_t*)root.data + w.view_offs` も同時更新し、さらに `dst` と `w`／`ids` が完全一致および部分重複する alias 負例（加えて `t->buffer != root->buffer`、nested view）を `check_buffers` に追加する。
- **HIP-3C ビルド開始前に修正必須か**：**不要**（現行 9 ケースはそのまま HIP-3C/3D に採用可能。次期テスト強化項目として記録）。

---

### Low

#### L-1: `ggml_cuda_graph_check_compability` で FP3 `GET_ROWS` を一律 capture 除外している
- **対象**：[`ggml/src/ggml-cuda/ggml-cuda.cu` L3714-L3717](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/src/ggml-cuda/ggml-cuda.cu#L3714-L3717)
- **内容**：`GGML_HIP_GRAPHS` は [`ggml/CMakeLists.txt` L217](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/CMakeLists.txt#L217) で既定 `ON`。FP3 `GET_ROWS` は host 同期を行わない単一カーネル起動だが、安全側に倒してグラフ全体を capture 対象外にしている。対象モデル（ROCmFP4 FAST PLE16）では `rocmfp4_fast_op(node)` により既に capture 対象外のため現行性能影響はないが、将来 FP3 のみを含むグラフや HIP-4 で graph capture を評価する際は解除検討が必要。
- **HIP-3C 前必須か**：**不要**。

#### L-2: `dequantize_rocmfpx_fp3` が偶数 `j` を暗黙前提としている
- **対象**：[`ggml/src/ggml-cuda/dequantize.cuh` L39-L50](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/src/ggml-cuda/dequantize.cuh#L39-L50)
- **内容**：`k_get_rows`（`QR=1`）からは常に偶数 `j`（`0, 2, ..., 30`）が渡されるため完全に安全であり、コメントでも明記されている。将来 `dequantize_rocmfpx_fp3` を別カーネルから再利用する場合は偶数制約に注意が必要。
- **HIP-3C 前必須か**：**不要**。

#### L-3: `harness.cpp` のスレッドローカルカウンタ未リセットと `FP3_REJECT` のリテラル `0` 出力
- **対象**：[`tools/evox2/hip3a/harness.cpp` L232, L239-L240, L291-L292](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/tools/evox2/hip3a/harness.cpp#L232)
- **内容**：1 プロセス 1 ケース実行前提では `fp3_test_get_rows_calls`/`launches` は常に 0 開始で問題ないが、同一スレッドでの連続呼出しには非対応。また `FP3_REJECT` は直前の `check_no_dispatch()` で 0 を assert した後にリテラル `ops=0 kernels=0` を印字している（実変数を `%d` 出力する方が `FP3_ROUTE` と整合する）。
- **HIP-3C 前必須か**：**不要**。

#### L-4: 配布物レベルの donor `NOTICE` / `THIRD_PARTY_NOTICES.md` 未配置
- **対象**：[`LICENSE`](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/LICENSE), [`ggml/rocmfpx/rocmfpx.h` L1-L7](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/rocmfpx/rocmfpx.h#L1-L7), [`tools/evox2/hip3a/README.md` L23](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/tools/evox2/hip3a/README.md#L23)
- **内容**：FP3 デコーダはフォーク自身の `rocmfpx_dequantize_row_fp3` を踏襲したクリーン実装であり、`rocmfpx.h`/`.c` の既存帰属表示と `hip3a/README.md` の donor 記載は適切。一方、HIP-1 設計書 L34 が言及する配布物向け `NOTICE` / `THIRD_PARTY_NOTICES.md` はリポジトリルートにはまだ存在しないため、製品統合・配布時に整備要否を確認すること。
- **HIP-3C 前必須か**：**不要**。

---

## 4. レビュー項目別 静的・CPU 検証結果（A〜F）

### A. FP3 decoder（[`dequantize.cuh` L6-L50](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/src/ggml-cuda/dequantize.cuh#L6-L50)）
- **CPU 正本一致・全 256 scale × 8 code・符号付きゼロ**：
  - `rocmfpx_fp3_value` は `mag = code & 3`、`mag == 3 ? 4 : mag` に `scale` を掛け、`code > 4`（5, 6, 7 の負の非ゼロコードのみ）で符号ビット `0x80000000u` を OR する。
  - `code == 0` および `code == 4` は常に `+0.0f`、`code ∈ {5,6,7}` かつ `scale == 0.0f`（`b == 0` または `b > 126`）では `-0.0f` を保持する。CPU 正本 [`rocmfpx_dequantize_row_fp3`](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/rocmfpx/rocmfpx.c#L1053-L1076) の `(float)rocmfpx_decode_fp3_code(codes[i]) * scale` と完全に一致。
  - Cloud 一時環境で `dequantize_rocmfpx_fp3` の式を C++ 再現し、全 256 scale × 8 code × 4 グループ（計 8,192 要素、うち `+0.0f` 3,608 件、`-0.0f` 1,560 件）を `rocmfpx_dequantize_row_fp3` と bitwise 比較し、**不一致 0 件**を確認。
- **24bit little-endian stream・scale 切替・末尾読み越し・未整列アクセス**：
  - 偶数 `j ∈ {0,2,...,30}` に対し `qs = block.qs + 3*(j/8)` は最大 `qs + 9`（アクセス範囲 `qs[0..11]`）。`e[j/16]` は `j=0..14` で `e[0]`、`j=16..30` で `e[1]`。最終ブロック・末尾行でも scale や次行へ読み越さない。
  - `block_rocmfp3` は `uint8_t qs[12]; uint8_t e[2];` のみで構成され、`static_assert(sizeof == 14 && alignof == 1 && offsetof(e) == 12)` で host/device 双方を静的検査。全ロードが byte 単位のため、stride 73 / offset 73 でも未整列アクセス UB は発生しない。
- **コンパイラ最適化・fast-math・intrinsic 互換性**：
  - `ggml/src/ggml-hip/CMakeLists.txt` に `-ffast-math` 指定なし。
  - `ldexpf(float(8 + m), (b >> 3) - 11)` は HIP-2E-4D 実機検証済みの `dequantize_rocmfp4_fast`（L26）と同一式。`__float_as_uint` / `__uint_as_float` も既存 `top-k.cu` 等で使用される標準 HIP device intrinsic（実機 TheRock 10.0.0 コンパイルは HIP-3C ゲート）。

### B. GET_ROWS 実行経路（[`getrows.cu` L399-L508](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/src/ggml-cuda/getrows.cu#L399-L508), [`getrows.cuh` L6-L18](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/src/ggml-cuda/getrows.cuh#L6-L18)）
- **QR=1 と書込み一意性**：`block_dims=(256,1,1)`、`block_num_y = (ne00 + 511)/512 = 1`。`i00 = 2*threadIdx.x` は幅 32（スレッド 0..15）および幅 160（スレッド 0..79）で 1 パスのみ実行（次反復 `i00 + 256 >= ne00`）。`iybs + iqs + 0/1` は `[2t, 2t+1]` へ互いに素に書き込む。
- **幅 288 ほか未対応幅・非 F32 出力の拒否**：`ggml_hip_fp3_get_rows_width` が `32 || 160` のみ許可し、`supports_op`・`ggml_cuda_op_get_rows`・`ggml_cuda_get_rows_switch_src0_type` の 3 段階で防御。`if constexpr (std::is_same_v<dst_t, float>)` 以外は `GGML_ABORT`。
- **`get_rows_cuda_impl` と `get_rows_cuda`**：内部呼出し元（`ggml-cuda.cu` L2958/L3025 の `MUL_MAT_ID` ソート用 `get_rows_cuda`）では FP3 を `GGML_ASSERT(src0_type != GGML_TYPE_Q3_0_ROCMFPX)` で明示拒否し、`ggml_cuda_op_get_rows` のみ `ggml_hip_fp3_get_rows_supported(dst, ctx.device, true)` 検証後に `get_rows_cuda_impl` を呼ぶ設計は堅牢。
- **ROCM-002 / HIP-2 / 既存型への副作用**：`GGML_TYPE_IQ4_NL` 両経路（`getrows.cu` L412-L420）および host 配置制限（`ggml-cuda.cu` L6918-L6921）、HIP-2 の `rocmfp4_fast_*` 経路・`convert.cu`・CPU/Vulkan codec は一切変更なし。

### C. `supports_op` と storage 判定（[`ggml-cuda.cu` L3079-L3191, L6880-L6883](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/src/ggml-cuda/ggml-cuda.cu#L3079-L3191)）
- **shape・stride・overflow**：`ne[0]/ne[1] ∈ [1, INT32_MAX]`、`ne[2]==ne[3]==1`、`nb[0]==14(weight)/4(I32/F32)`、`weight` は `nb[1] >= row_bytes`、非 weight は `ne[1]>1` で `nb[1]==row_bytes`、`span` 加算前の `SIZE_MAX` 除算ガード、`ids->ne[0] <= UINT32_MAX / 256` すべてオーバーフロー安全。
- **親 tensor・view_offs・行境界・実割当範囲**：nested view（`root->view_src != nullptr`）や `root->view_offs != 0` を拒否。weight view は `col = view_offs % root->nb[1]`（`root->nb[1] >= 14` 保証済みでゼロ除算なし）で 14 byte 整列・行末超過なし・`ne[1]>1` 時の `nb[1]==root->nb[1]` を確認。stride 73 / weight offset 73 および非ゼロ offset 付き連続 I32 view を正当に受理。
- **scheduler コピー後の状態（[`ggml-backend.cpp` L1805-L1831, L2110-L2160](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/ggml/src/ggml-backend.cpp#L1805-L1831)）**：`integrated=false` 下では `CPU`/`ROCm_Host` の `ids` view は `ggml_dup_tensor_layout` により `ROCm0` 上の非 view 連続テンソル（`view_src=NULL, view_offs=0, buffer=ROCm0`）へコピーされ、`dst->src[1]` が差し替わる。`executing=false` で host `I32` を許可し、`executing=true` で `ROCm0` 実割当を必須とする二段階契約は scheduler 実装と完全に整合する（将来の `integrated=true` 時の注意は **M-2**）。
- **重み配置制限・0-byte dummy・managed memory・alias**：
  - `weight`/`dst` は `ROCm0` 通常 device buft のみ許可（`CPU` / `ROCm_Host` / 別 device / split は拒否）。
  - loader の 0-byte dummy（`!buf->size`）は `device_buffer` チェック後に `!executing && !root->data && !t->data` を返すため、候補照会のみ通し実行時は確実に拒否。
  - `hipPointerGetAttributes`（`attr.type != hipMemoryTypeDevice || attr.isManaged || attr.device != physical_device`）は ROCm 7.0 / TheRock 10.0.0 の `hipPointerAttribute_t` フィールド名（`type`）と整合（エラークリア漏れは **M-1**）。
  - `overlaps_dst` の区間重複判定（`d <= s ? s - d < dst_span : d - s < in_span`）は符号なしオーバーフローなく正確。

### D. 実モデルのグラフと配置（[`qwen4exp.cpp` L229-L240, L1312-L1452](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/src/models/qwen4exp.cpp#L229-L240), [`llama-model-loader.cpp` L1032-L1189](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/src/llama-model-loader.cpp#L1032-L1189), [`llama-arch.cpp` L1210](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3febb7e8929c60703a839a5f38aece85250a560d/src/llama-arch.cpp#L1210)）
- `LLM_TENSOR_PLE_NGRAM_EMBD` は `LLM_TENSOR_LAYER_REPEATING` + `GGML_OP_GET_ROWS` に登録されており、`qwen4exp.cpp` L230-L239 が 16 head それぞれに `create_tensor(head, {160, tensor->ne[1]}, 0)` を呼ぶ。
- `weight_buft_supported` は `I32 [512]` の代表 index と 0-byte dummy buffer を用いて `ggml_get_rows` を照会。全 16 head（幅 160、行数 `20,000,003..20,000,171 <= INT32_MAX`）が `ROCm0` device buft で `true` となり、`ROCm_Host`/`CPU` は拒否される。
- 実行グラフ（`build_inp_ple` L1428-L1447）では `rows`（`I32 [16 * n_tokens]`）から各 head 用に `idx = ggml_view_1d(ctx0, rows, n_tokens, h * n_tokens * 4)` を切り出して `ggml_get_rows(ctx0, heads[h], idx)` を構築。`view_offs` は 4 の倍数、連続 1D `I32`、`n_tokens` に対する `dst` は `[160, n_tokens]` F32 連続であり、`ggml_hip_fp3_get_rows_supported` と完全整合する。
- index 範囲は `set_input`（L1369）で `mixed % hparams.ple_head_vocab_sizes[h_i]` かつロード時（L233）に `tensor->ne[1] >= ple_head_vocab_sizes[h]` を検証しているため、`[0, ne[1])` が保証される。
- **意図しない CPU fallback の可能性**：静的経路では 16 head すべて `ROCm0` に配置され、`rows` が host 側にあっても scheduler コピーで `ROCm0` 実行となるため、意図しない CPU fallback 要因は見当たらない（実モデルのメモリ容量余裕と実配置は後続の実機配置確認ゲートで確認必須）。

### E. 限定検証ハーネス（[`tools/evox2/hip3a/`](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/3febb7e8929c60703a839a5f38aece85250a560d/tools/evox2/hip3a)）
- **独立参照検証（実施済み）**：`ggml/rocmfpx/rocmfpx.c` のみを `-fno-fast-math -O2` で共有ライブラリ化し、`fixtures.py enumerate`（9 件）および `fixtures.py reference --codec`（6 件）を実行。全 6 ケースの SHA-256 が `README.md` と完全一致した：
  - `3`: `0693cf78b3b6fa966ecad22937900dbd21e390c00acba198f35d80cb9ebdc24a`
  - `3-X`: `07fcc077e308a91928559cd1d834a26ec0d4de4053d0cb4db85cb2c1a8d86f26`
  - `4`, `4-V`, `S-FP3-ID-CPU`, `S-FP3-ID-PIN`: `6e5a0a0fae91e6bcfe5744e327ecd6149b30aacb64a59132541e29a1b1f307df`
- **検証強度**：
  - `fixtures.py` は全出力バイトの bitwise 比較（NaN/Inf・符号付きゼロ検出）、`3-X` での全 256 scale × `rocmfpx_validate_row_data_fp3`（`scale < 127`）独立確認、prefix/padding 毒値 `0xA5`、index 範囲外毒値 `-99` を検査。
  - `harness.cpp` は `guarded_tensor` による前後 canary 検査、`fp3_test_get_rows_calls == 1 && fp3_test_get_rows_launches == 1` による実 GPU dispatch 証明、scheduler ケースでのコピー先テンソルの非 view・`ROCm0` 配置・`ne`/`nb` 一致・`0xff` 事前汚染後の eval callback 前後バイト一致確認を実装。
  - allocation-only 3 ケース（`N-FP3-META`, `N-FP3-BUF`, `S-FP3-PIN-REJECT`）は `compute` を呼ばず `check_no_dispatch()` で起動 0 を確認。
  - 模擬 buffer（`mock-peer`, `mock-split`）は `ggml_backend_buft_alloc_buffer(&type, 0)` の 0-byte dummy 経路を利用しており安全に動作する一方、実マルチ GPU の P2P や split 実割当の挙動そのものは単一 ROCm0 環境では検証できない（`README.md` に限界として明記済み）。
- **テスト export 隔離・通常ビルド影響・Windows HIP コンパイル**：
  - `ggml/src/ggml-hip/CMakeLists.txt` L146-L150 の `if (WIN32 AND GGML_HIP_ROCMFP4_TEST)` で完全に隔離され、通常ビルドに `evox2_hip3a_case` や `fp3_test_get_rows_*` は混入しない。
  - `harness.cpp` のヘッダ・型（`ggml-cpp.h` の各 `*_ptr`、`ggml_backend_cpu_buffer_type()` 等）・`ggml-base` へのリンク依存（`rocmfpx.c` は `ggml/src/CMakeLists.txt` L205 で `ggml-base` に含まれ `GGML_API` 付き）に静的コンパイル阻害要因は見当たらない（最終確認は HIP-3C 実機ビルド）。
- **限定検証 9 ケースの判定**：**変更なしで採用可能**（`N-FP3-BUF` の強化提案は **M-3** 参照）。

### F. 直列監督ツール引き継ぎ（HIP-3D）
`tools/evox2/experiments/hip2e4/run_hip2e4_suite.unpinned.py` から HIP-3D 監督ツールを派生する際、誤った PASS 判定を防ぐため以下を必須実装とすること：

1. **9 ケース catalog と集計分離**：
   - 順序固定 9 件：`["3", "3-X", "4", "4-V", "S-FP3-ID-CPU", "S-FP3-ID-PIN", "N-FP3-META", "N-FP3-BUF", "S-FP3-PIN-REJECT"]`。
   - 数値 GPU 検証 6 件（`numerical_passed_count == 6`）と非数値／allocation-only 3 件（`non_numerical_passed_count == 3`）を summary 上で明確に分離し、非数値ケースを GPU 数値成功数に合算しない。
2. **pre-audit の `fixtures.py reference` 形式差と DLL export 検査**：
   - HIP-3A の `fixtures.py reference` は **`--codec <ggml-base.dll>` が必須**であり、出力形式は `PASS ...` ではなく **`REFERENCE <ID> SHA256 <digest>`**（`gpu` モードのみ `PASS <ID> reference SHA256 <digest>`）。正規表現の取り違えに注意。
   - `dumpbin /exports` で `ggml-hip.dll` の `evox2_hip3a_case`（1 件）に加え、`ggml-base.dll` の `rocmfpx_dequantize_row_fp3` と `rocmfpx_validate_row_data_fp3` を確認し、`cases.inc` および `fixtures.py` の SHA-256 も pin する。
3. **全 9 ケースの stderr 経路ログ厳密照合（交差汚染防止含む）**：
   - 数値 6 件：`FP3_ROUTE <ID> ...` が厳密に 1 行、かつ `FP3_REJECT` が **0 行**であること。期待値（`index`, `split_copy`, `weight_offset`, `index_offset`, `index_span`, `compute=1`, `ops=1`, `kernels=1`）をケース別完全一致で検証：
     - `3`: `ROCm0->ROCm0`, `split_copy=0`, `weight_offset=0`, `index_offset=0`, `index_span=12`
     - `3-X`: `ROCm0->ROCm0`, `split_copy=0`, `weight_offset=0`, `index_offset=0`, `index_span=512`
     - `4`: `ROCm0->ROCm0`, `split_copy=0`, `weight_offset=73`, `index_offset=0`, `index_span=12`
     - `4-V`: `ROCm0->ROCm0`, `split_copy=0`, `weight_offset=73`, `index_offset=12`, `index_span=12`
     - `S-FP3-ID-CPU`: `CPU->ROCm0`, `split_copy=1`, `weight_offset=73`, `index_offset=12`, `index_span=12`
     - `S-FP3-ID-PIN`: `ROCm_Host->ROCm0`, `split_copy=1`, `weight_offset=73`, `index_offset=12`, `index_span=12`
   - 非数値 3 件：`FP3_REJECT <ID> ...` が厳密に 1 行、かつ `FP3_ROUTE` が **0 行**、stdout に `PASS <ID> allocation-only` のみ（`reference SHA256` 混入禁止）、`compute=0 ops=0 kernels=0` であること。
     - `N-FP3-META`: `kind=metadata probe=ROCm0 hip_op=0 compute=0 ops=0 kernels=0`
     - `N-FP3-BUF`: `kind=buffers probe=ROCm0 hip_op=0 compute=0 ops=0 kernels=0`
     - `S-FP3-PIN-REJECT`: `kind=scheduler backend=CPU dst=ROCm_Host hip_buft=0 hip_op=0 cpu_buft=1 cpu_op=1 alloc=1 compute=0 ops=0 kernels=0`
4. **原ログ 36 ファイル回収・安全停止・SSH 鍵**：
   - 9 ケース × 4 ファイル（`stdout.log`, `stderr.log`, `report.json`, `state.json`）＝ **36 ファイル**の厳密一致と `SHA256SUMS` 36 行照合。
   - 60 秒上限、PID + `ProcessStartUtc` 照合、空き RAM 16 GiB 以上、Commit / WDDM Dedicated 増加 4 GiB 以内、新規重大イベント 0、残留プロセス 0、異常時即停止（自動再試行・再接続なし）を継承。
   - `run_hip2e4_suite.unpinned.py` L26 のマシン固有 `SSH_KEY` パスは派生版で環境に合わせて差し替えること。
5. **必要な追加 mock テスト項目**：
   - `FP3_ROUTE` / `FP3_REJECT` の欠落・重複・相互混入（数値ケースに `FP3_REJECT`、負例に `FP3_ROUTE`）、`weight_offset`/`index_offset`/`index_span` 不一致、負例で `compute=1`/`ops=1`/`kernels=1` の拒否、数値 6 件／非数値 3 件の集計分離、36 ファイル回収と欠損／改ざん検出、途中停止時の `NOT RUN` 保持。

---

## 5. 確認済み事項・未確認事項・実機でのみ確認可能な事項の区別

| 区分 | 項目 |
|---|---|
| **確認済み（本レビューで実施）** | 固定 SHA 4 件と差分（`+817/-3`）の完全照合；必読文書 12 ファイル読了；`dequantize_rocmfpx_fp3` の全 256 scale × 8 code（符号付きゼロ含む）の CPU 正本 bitwise 一致検証（不一致 0）；`fixtures.py enumerate`（9 件）と `fixtures.py reference`（6 件）の独立実行および SHA-256 完全一致；`k_get_rows` 書込み一意性と幅 288 拒否；`fp3_get_rows_span`/`storage`/`ggml_hip_fp3_get_rows_supported` 静的解析；`ggml-backend.cpp` scheduler コピー経路および `qwen4exp.cpp`/`llama-model-loader.cpp` の整合性確認；HIP-2E-4 監督ツールとの引き継ぎ差分整理。 |
| **未確認（本レビュー範囲外）** | 外部 donor リポジトリ（`ROCmFPX 120141f1...` 等）の生ソース全文直接照合（フォーク内 `rocmfpx.c/h` および HIP-1 設計書記載の照合記録のみ参照）；HIP-3D 派生監督ツール本体（未作成のため設計要件レビューのみ）。 |
| **実機でのみ確認可能（HIP-3C/3D 以降のゲート）** | Windows 11 + VS2022 MSVC 14.44 + TheRock 10.0.0（AMD Clang 23.0.0git / `gfx1151`）での実際のコンパイル・リンク成否（`__float_as_uint`/`__uint_as_float`/`ldexpf`/`hipPointerGetAttributes` 含む）；`ggml-hip.dll`（テスト版／通常版）と `ggml-base.dll` の実 `dumpbin /exports` 結果；Radeon 8060S 実 GPU での 9 ケース直列実行・数値 bitwise 一致・資源回復・イベントログ監査；実モデル（ROCmFP4 FAST PLE16）ロード時の 16 head 実配置・メモリピーク・ROCM-002 回帰。 |

---

## 6. 作業実績メトリクス

- **作業時間**：約 10 分（UTC `2026-11-29T03:45:06Z` 〜 `2026-11-29T03:54:26Z` + 報告作成）
- **コマンド実行回数（`run_command`）**：40 回
- **コマンド失敗回数**：1 回（初回の `git cat-file` で未 fetch の 3 SHA を確認した際の exit code 128。直後の `git fetch origin ... --no-tags` で全 4 SHA を取得完了）
- **その他読み取りツール実行**：`view_file` 13 回、`google_search` 1 回（サブエージェント起動：0 回、リポジトリ書込み／変更：0 回、`git status -s` クリーン確認済み）
- **参照できなかった資料**：必読指定文書・固定 SHA ソースはすべて取得・確認済み（未取得なし）。