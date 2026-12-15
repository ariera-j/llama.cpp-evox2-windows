# NUMERICAL-REVIEW: 演算式・量子化誤差・GPU 実装・F1 検証の独立評価

本資料は、実験版 `c161aacf586d6c122795d955f48e7211e15bff12`（および同一カーネル blob `dc0c9479` を持つ製品候補 `119aeaaab1ad07490f0c1d499a34c42d2ef0bbed`）のソースコードから演算式を直接導出し、ローカル CPU 数値検証（`scratch/verify_review_a.cpp`）と合わせてレビュー A・B・C の技術的根拠をまとめたものである。

---

## 1. レビュー A：数学的同等性と追加量子化誤差

### 1.1 従来経路（OFF）と FAST MMQ 経路（ON）の演算式比較

固定形状：`K = 640`（20 ブロック × 32 要素）、`M = 2560`、`E = 512`、`S = 10`。

1. **従来経路（OFF: `ggml-cuda.cu:2818-3029`）**:
   - `GGML_TYPE_Q4_0_ROCMFP4_FAST` は `mmvq`/`mmq`/`mmf` をスキップし、ホスト側 grouping → `get_rows_cuda`（F32 活性値収集）→ 非空 expert ごとに `ggml_cuda_mul_mat_cublas_impl<GGML_TYPE_F32>` を実行。
   - 重みは `dequantize_rocmfp4_fast`（`dequantize.cuh:16-30`）で F32 展開され、F32 活性値と rocBLAS `cublasSgemm`（FP32 入力・FP32 出力）で積和される：
     $$y_{\text{OFF}}[n, m] = \text{SGEMM}_{\text{FP32}}\!\left(\sum_{b=0}^{19}\sum_{j=0}^{31} \left(\text{lut}[c_{m,b,j}] \cdot s_{m,b}\right) \cdot x_{n,32b+j}\right)$$
   - `-1` sentinel スロットはゼロ行（`+0.0f`）を返す（`ggml-cuda.cu:2934-2947`）。

2. **FAST MMQ 経路（ON: `rocmfp4-fast-mmq.cu:142-274`）**:
   - **活性化 `Q8_1` 量子化（`fast_mmq_quantize_q8_1`, L142-169）**: 32 要素ブロック $b \in \{0,\dots,19\}$ ごとに、
     $$a_{n,b} = \max_{0 \le j < 32} |x_{n,32b+j}|$$
     $a_{n,b} > 0$ のとき FP32 正確丸め除算（`-fhip-fp32-correctly-rounded-divide-sqrt`, `__fdiv_rn`）により、
     $$\text{inv}_{n,b} = \text{RN}\!\left(\frac{127.0\text{f}}{a_{n,b}}\right), \quad d_{n,b} = \text{RN}\!\left(\frac{1.0\text{f}}{\text{inv}_{n,b}}\right), \quad q_{n,b,j} = \text{int8}\!\left(\text{roundf}\!\left(\text{RN}(x_{n,32b+j} \cdot \text{inv}_{n,b})\right)\right)$$
     $a_{n,b} = 0$ のとき $d_{n,b} = 0$, $q_{n,b,j} = 0$。scale $d_{n,b}$ は **FP32**（`struct d4 { float d[4]; int8_t q[128]; }`）で格納。sum 項は不要（重みコードブックが 0 対称でゼロ点オフセットを持たないため）。
   - **重み復号（`load_tiles_rocmfp4_fast` + `lookup4`, L171-219）**:
     - `lut[16] = {0,1,2,3,4,6,8,10, 0,-1,-2,-3,-4,-6,-8,-10}`（低 nibble = 要素 0..15、高 nibble = 要素 16..31）。
     - `ue4m3_half[127]`（`s > 126` は `0.0f`）。
   - **WMMA 積和と累積（`fast_mmq_gemm_wmma`, L230-274）**:
     - ブロック $b$ につき 2 回の signed INT8 WMMA（`__builtin_amdgcn_wmma_i32_16x16x16_iu8_w32`, `clamp=true`）で 32 要素の厳密 int32 内積 $z_{n,m,b} = \sum_{j=0}^{31} \text{lut}[c_{m,b,j}] \cdot q_{n,b,j}$ を算出（$|z| \le 32 \times 10 \times 127 = 40,640 < 2^{16}$ のため飽和・オーバーフローなし）。
     - ブロック累積（L263, `-ffp-contract=off` により FMA 縮約なし）：
       $$y_{\text{FAST}}[n, m] = \bigoplus_{b=0}^{19} \text{RN}\!\left(\underbrace{\text{RN}(\text{float}(z_{n,m,b}) \cdot s_{m,b})}_{\text{FP32 で厳密（}\le 16+4=20\text{ bit）}} \cdot d_{n,b}\right)$$
     - K 末尾パディング（$b=20..23$）は重み・活性値とも 0 初期化されており、`+ 0.0f` のみ加算される。

### 1.2 ローカル CPU オフライン検証結果（`scratch/verify_review_a.cpp`）

コンパイル条件：`g++ -O2 -fno-fast-math -ffp-contract=off -std=c++20`

1. **UE4M3 スケール照合（0..255 全値）**: `dequantize_rocmfp4_fast` 式 vs `ue4m3_half[127]` のビット不一致 **`0 / 256`**。
2. **`lookup4` (`v_perm_b32`) 照合（全 256 バイト × 4 レーン）**: `kvalues_rocmfp4` との不一致 **`0 / 1,024`**。
3. **全 $2^{23}$ 仮数部での `roundf(a * RN(127/a))` 飽和検証**:
   - `a * RN(127.0f / a)` の範囲は `[126.999992371, 127.000007629]`。
   - `roundf > 127` は **`0` 件**、`roundf < 127` も **`0` 件**。clamp なしでの `int8_t` キャストは正規非オーバーフロー領域でオーバーフローしない。
4. **二重除算 `d = 1 / (127 / a)` vs `a / 127`（全 $2^{23}$ 仮数部）**:
   - 最大差 **`1 ULP`**、差が生じる仮数部割合 `29.04%`。相対 RMS 寄与は `~3.5e-8`（無視可能）。
5. **【指摘 F-A01】有限極小活性値での `__trap()` 境界**:
   - `inv = 127.0f / a` が `+Inf` へオーバーフローし L164 `if (!__builtin_isfinite(inv)) { __trap(); return; }` を発火する最大値：
     - **`a = 3.732194564e-37f`（`0x02fe0000`）** — `FLT_MIN`（`1.175494351e-38f`）の **`31.75` 倍** の正当な有限正規化 FP32。
   - `0 < a <= 3.732194564e-37f` の全有限入力（正規化数の一部および全サブノーマル数）で GPU カーネルが異常終了する。従来 SGEMM 経路との明確な仕様非互換であり、意図しない実装上の欠陥である。
6. **誤差要因分離（`K=640`, 4,000 内積, FP64 厳密参照に対する相対 RMS 誤差）**:

| 活性値分布 | OFF (FP32) | 純 Q8_1 (FP64 scale/sum) | 二重除算 `d` 寄与 | FP32 累積寄与 | FAST 合計 | FAST Cosine |
|---|---:|---:|---:|---:|---:|---:|
| `Uniform[-1, 1]`（F1 相当） | `4.32e-7` | `3.8324e-3` | `3.83e-8` | `9.01e-8` | **`3.8324e-3`** | `0.99999266` |
| `Normal(0, 1)` | `4.52e-7` | `5.3367e-3` | `3.54e-8` | `8.72e-8` | **`5.3367e-3`** | `0.99998576` |
| `Student-t(df=3)` (heavy-tail) | `4.32e-7` | `8.3584e-3` | `3.50e-8` | `8.77e-8` | **`8.3584e-3`** | `0.99996507` |
| `Normal + 1x 20x外れ値/32` | `4.34e-7` | `1.2137e-2` | `3.59e-8` | `8.88e-8` | **`1.2137e-2`** | `0.99992638` |
| `Normal + 1x 100x外れ値/32` | `4.27e-7` | `1.2531e-2` | `3.56e-8` | `8.49e-8` | **`1.2531e-2`** | `0.99992154` |

- **結論**: 意図された近似（`Q8_1` 量子化そのもの）が全誤差の **99.997% 以上** を占める。scale 格納精度（FP32）・二重除算・累積順序の寄与は 5 桁小さく、品質差の主因ではない。一方、外れ値を含む分布では F1 一様分布の **約 3.2 倍** まで誤差が増大する。

---

## 2. レビュー B：GPU 実装の正しさ（静的監査）

対象：`rocmfp4-fast-mmq.cu`（336 行）、`rocmfp4-fast-mmq.cuh`、`ggml-cuda.cu`、`ggml-hip/CMakeLists.txt`、`mma.cuh`。

| 確認項目 | 検証結果 | 根拠・ソース箇所 |
|---|---|---|
| gfx1151 wave32 WMMA lane 配置 | **正常** | 上流 `mma.cuh:91-96, 204-211, 1476-1482`（`AMD_WMMA_256B_AVAILABLE`）と照合。A/B ミラー入力（`lane % 16`）、D 出力行 `2*l + lane/16`・列 `lane % 16` が `rocmfp4-fast-mmq.cu:253-273` と完全一致。 |
| K/M 方向 tile mapping | **正常** | `grid.x = 40` × 64 行 = 2560 行、4 wave × 16 行。K ループ `base = 0, 8, 16`（各 8 ブロック = 256 要素）、`base+b >= 20` は重み・活性値とも 0 パディング。 |
| expert grouping・token/slot 対応 | **正常** | `n = 0..10T-1`（`tok = n/10, slot = n%10`）。`x->ne[1] == 10`（非 broadcast）を L66 で強制しているため `b.src[pos] = b.dst[pos] = n` が 1:1 対応。 |
| 空 expert / 高頻度 expert / 重複 ID | **正常** | 空 expert はタイル発行 0。鳩の巣原理により任意分布の最大タイル数は `min(r, 512 + (r+31)/32) = capacity` 以下（単一 expert 全 20,480 集中でも 640 <= 1152）。同一トークン重複 ID も別スロット `n1 != n2` のため出力先が競合しない。 |
| 出力順序・scatter・境界 padding | **正常** | 端数タイル（`first+j >= end`）は `b.q` 読取りを安全な `first` へリダイレクトし、writeback（L271）を `if (first+j < end)` で抑止。全 `-1` sentinel 時も `bounds[512]=0, meta->count=0` で安全帰還。 |
| 整数 overflow・範囲外・alias | **正常** | 最大重みオフセット `(511*2560+2496)*340 = 445,623,040 < INT32_MAX`。`reject()` L70-84 で stride・span・4B alignment（`w` は `memcpy` で 1B 許容）・全ペア非重複を検査。 |
| 同期・stream ordering・scratch 生存期間 | **正常** | LDS `a[]`/`x[]`/`dst[]` の `__syncthreads()` は均一制御フロー下に配置されレース・デッドロックなし。4 カーネルは同一 `ctx.stream()` に順次投入。`ggml_cuda_pool_alloc` は 128B アライン（`ggml-cuda.cu:701`）で同一ストリーム上のプール再利用順序が保たれる。 |
| `T=16..2048` ガード・`T=1` fallback | **正常** | `layout::init` L40 で `tokens < 16 || tokens > 2048` を拒否し従来経路へフォールバック。 |
| 既定 OFF 時の従来経路への影響 | **正常** | L285-287：`static const bool` 2 個の判定のみで即 `return false`（確保 0・起動 0・同期 0・ログ 0）。 |
| コンパイルオプション | **正常** | `ggml-hip/CMakeLists.txt:152-156` で Windows の `rocmfp4-fast-mmq.cu` 単体のみに `-fno-fast-math -ffp-contract=off -fhip-fp32-correctly-rounded-divide-sqrt` を付与。`ISA-REVIEW.md` にて正確丸め除算・非 FMA・32 個の signed INT8 WMMA を確認済み。 |
| エラー処理・極小値 | **要修正（F-A01, F-B01）** | F-A01（`0 < a <= 3.732e-37` で `__trap()`）。また `quantize` 内 `__trap()` 時は `zero_sentinels` 通過後のため `y` の NaN poison は行われない（F-B01、HIP ストリームエラー伝播依存）。 |

---

## 3. レビュー C：既存数値検証（正式 F1）の十分性

1. **参照計算の独立性（F-C01）**:
   - Stage 1（`dot_q8_1_ref`, `fixture.cpp:476-507`）は GPU カーネルと独立した CPU スカラー実装だが、`quant32` が GPU と同一の `inv=127/a; d=1/inv` 式を使うため、「Q8_1 仕様通りの実装か」のみを検証し、仕様側の境界問題（F-A01）や量子化劣化自体は検出しない。
   - Stage 2（`dot`, `fixture.cpp:285-301`）は完全独立の元 F32 参照だが合否閾値を持たない。
2. **誤差境界の妥当性**:
   - `1e-7 + gamma(80) * sum|term|` は 20 ブロック × 2 演算（乗算＋加算）の Higham 丸め上界に 2 倍の余裕を持たせた妥当な境界。D-2F 実測 `max_bound_fraction = 0.02662`（2.66%）は理論通り。
3. **1,066 点抽出範囲 vs 全出力ハッシュ一致（F-C02）**:
   - `comparison_indices`（`fixture.cpp:303-335`）が FP64 比較するのは全 `26,214,400` 要素中の **`1,066` 点（`0.00407%`）** のみであり、hot expert（23 タイル）の中間タイル等は直接 FP64 比較されていない。
   - **重要な裏付け**: しかし、C-2 オフラインの独立 CPU スカラーモデル `model_full`（WMMA も `v_perm_b32` も不使用、`evidence/c2/tests/model.cpp:165-190`）の F1 全出力ハッシュ `d5ce68deba999aa0`（`evidence/c2/offline.log:50`）が、実機 EVO-X2 GPU の D-2F 出力ハッシュ `d5ce68deba999aa0`（`worker.stdout:8`）と **全 26,214,400 要素でビット完全一致**している。これにより F1 条件での GPU 実装の誤動作は事実上排除される。
4. **残存する未検証ギャップ（F-C03）**:
   - 活性値が離散一様分布 `[-63/64, +63/64]` に限定されており、実モデル MoE の heavy-tail/外れ値分布を代表しない（Stage 2 誤差が最大 ~3.2 倍過小評価される）。
   - 実機 GPU での正式検証は F1（`T=1024, sentinel=0, pitch=2048B`）の 1 ケースのみで、`-1` sentinel ゼロ化、`pitch=40B`、端数 `T`、極小活性値（F-A01）は実 GPU 未検証。
