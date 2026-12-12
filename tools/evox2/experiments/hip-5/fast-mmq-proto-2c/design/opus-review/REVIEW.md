# HIP-5C-2C-A 独立設計レビュー報告書（REVIEW）

- **対象設計**: `HIP-5C-2C-A-REVIEW-20261212.zip`（SHA-256: `9f5a37fed800317add8e1459ef1ef8eb12c875f611f6aab89c48c41b81b8aaf9`、内部 6 ファイル・`SHA256SUMS` 5/5 一致）
- **固定参照正本**: `ariera-j/llama.cpp-evox2-windows` `main`
  - Commit SHA: `1918224594fa7478199f06d6bbf11ab48f117905`（ローカル `./rules-main` および `./work/save-repo` で一致確認）
  - Tree SHA: `ed18ba32768c62c119537a7c6f70d50dc15ef5bd`（一致確認）
  - 製品ブランチ固定 SHA（`a650d641ee99198543697e1e3913c593059721f7`）および実験ブランチ固定 SHA（`ce6ce3646d7da98b028447b8f42697c78f26f897`）との区別を維持
- **実施条件**: オフライン読み取り専用レビュー（SSH/SCP・実機ビルド・GPU 起動・ソース変更・GitHub push・権限変更 各 0 件）
- **レビュー実施経緯**: Claude Opus 5.5 (Medium) で固定入力・5 文書・運用正本・PP-A0/監督/MMQ ソースの照合を実施後、Opus リミット到達により Gemini 4 Neon (Medium) へ途中引き継ぎして残余ソース照合・定量的検証・成果物作成を完了。
- **総合判定**: **条件付き GO（BLOCKER 3 件および REQUIRED 6 件の反映を条件に `HIP-5C-2C-B` 限定試作へ着手可）**

---

## 1. 総評

設計の基本方針（隔離ステージの独立実験 EXE `evox2-pp-a0.exe` へ FAST MMQ 試作を直接追加し、`ggml-hip.dll`・製品ソース・既存監督を無変更で維持する構成）は妥当であり、既存 `MXFP4` MMQ / `Q8_1` / `gfx1151` wave32 INT8 WMMA 骨格からの流用判断および 3 つの非互換点（`block_rocmfp4_fast` フィールド順、`kvalues_rocmfp4` + UE4M3 half-scale、`mm_ids_helper` の `-1`・重複 expert 不具合）の特定も `main` `19182245` ソースと整合している。

一方で、そのまま次工程（Codex 実装）へ進めると **初回ビルド・小規模検証・A/B 計測で確実に手戻りを生む BLOCKER 3 件** と、**実装時に必ず反映すべき REQUIRED 6 件** を検出した。全面再設計は不要であり、`REQUIRED-CHANGES.md` の最小修正を反映すれば限定試作へ安全に進める。

| 分類 | 件数 | ID 一覧 |
|---|---:|---|
| **BLOCKER**（実装開始前に解決必須） | **3** | `BLK-01`, `BLK-02`, `BLK-03` |
| **REQUIRED**（実装時に対応必須） | **6** | `REQ-01` .. `REQ-06` |
| **VALIDATION**（実機・コンパイルで確認） | **5** | `VAL-01` .. `VAL-05` |
| **BACKLOG**（初回試作後でよい） | **4** | `BKL-01` .. `BKL-04` |

---

## 2. 重点レビュー項目別の検証結果

### A. GPU Grid とタイル利用効率

#### 観測事実（設計書および `fixture.cpp` / `mmq.cuh` 照合）
1. `IMPLEMENTATION-PLAN.md` §4.4 は `fast_mmq_gemm_wmma` の Grid を `grid(40, ntx, E)`、`ntx = (T + 31) / 32` としている。`balanced512-fixed`（`T=1024, E=512`）では **`(40, 32, 512) = 655,360` ブロック**が起動される。
2. `fixture.cpp:202-204` より、`balanced-fixed` / `balanced-rotate`（`T=1024, S=10, active=512`）は全 expert 厳密均等で **`20 slots/expert`** であり、`J=32` なら `1` 列タイル/expert で足りる。現設計では実演算 `20,480` ブロックに対し **空ブロックが `634,880`（96.875%）** となる。
3. さらに流用元 `mmq.cuh:977-1021` では、空タイル早期リターン `if (jt*J >= col_diff) return;` の**前**に `ids_dst_shared[j] = j` と `__syncthreads()` が実行される。各ブロックが 24,192 B の LDS を確保して起動・同期・破棄されるため、RDNA3.5（40 CU、occupancy=2 で同時 80 WG）では約 7,936 ウェーブ分の空 WG スケジューリング負荷が発生する。
4. **上限成立と重複 expert・sentinel の確認（`fixture.cpp:195-221`）**:
   - `balanced-fixed` / `balanced-rotate`: `T=1024` で `max_count=20`、`T=2048` で `40`、`T=349/512/885` で `7/10/18`（すべて `<= T`）。
   - `subset-fixed` (`U=10, T=1024`): `max_count=1024` (`ntx=32`)。`subset-*` (`U=128, T=1024`): `max_count=80` (`ntx=3`)。
   - `hot8` (`T=1024`): expert `0..7` が各 `1024` (`ntx=32`)、他は `<= 4`。
   - `small-valid` (`T=2/16, E=32`): `max_count=1` / `5` (`ntx=1`)。
   - `small-sentinel` (`T=2/16, E=32`): `max_count=0` (`ntx=1` で全タイル早期リターン)。
   - `small-edges` (`T=2/16, E=32`): `s==1` が `s==0` と同一 expert を重複指定する。`T=2` で `max_count <= 2`、`T=16` で `max_count <= 10`（いずれも `<= 32` なので `ntx=1` で収まる）。ただし一般論として同一 token 内重複がある場合 `max_count` は `T` を超え得るため、**`ntx = (T+31)/32` でも `ntx` 縮小案でも、GPU 側 fail-closed 上限検査が不可欠**である。
5. 現設計には `counts[e] > ntx * 32` を検出する fail-closed 機構がなく、上限超過時は未起動タイル分の出力 `y` が事前 `0xff`（NaN）のまま残る。

#### 判定・対応（`BLK-01`）
- **初回試作の最小変更案（大規模 work queue 不要）**:
  1. `measure()` の setup 段階（計時ループ外）で既生成の `out.routes` から各 route の `max_expert_slots = max(route.counts)` を算出しておき（`balanced512-fixed` は全 op で `20`）、`ntx = std::max(1u, (max_expert_slots + 31u) / 32u)` とする。これにより `balanced512-fixed` は **`grid(40, 1, 512) = 20,480` ブロック（実効稼働率 100%、ブロック数 32 分の 1）** となり、計時区間内の D2H 同期・ホスト計算オーバーヘッドは `0` のまま空ブロック 634,880 個を完全に除去できる。
  2. `fast_mmq_group_ids` に `max_cols_per_expert = ntx * 32` を渡し、Pass 2 の `for (int e = 0; e < E; ++e)` 内で `if (counts[e] > max_cols_per_expert) atomicOr(invalid_flag, 2);` を実行する（**fail-closed 保証**）。
  3. `fast_mmq_gemm_wmma` で `if (jt * 32 >= col_diff) return;` を `ids_dst_shared` 初期化および `__syncthreads()` の**直前**へ移動する（`hot8`・`small-sentinel` での空タイル負荷を低減）。
  4. 性能報告時は、`ntx=1` が fixture の `max_expert_slots` 上限に基づく試作設定であり、極端な偏り分布（`hot8` 等）では `ntx=32` となる（または将来の work queue が必要）旨を明記する。

---

### B. WMMA・データ配置・メモリ安全性

`work/save-repo/ggml/src/ggml-cuda/`（`main` `19182245`）の `mma.cuh`, `mmq-load-tiles.cuh`, `mmq-vec-dot.cuh`, `mmq.cuh`, `vecdotq.cuh`, `vendors/hip.h`, `quantize.cu` および `ggml/rocmfp4/rocmfp4.{h,c}` と直接照合した。

#### 既存 MXFP4 経路から安全に再利用できる範囲（照合確認済み）
- **Signed INT8 WMMA 指定（`mma.cuh:1476-1482`）**: `__builtin_amdgcn_wmma_i32_16x16x16_iu8_w32(true, a_vec[0/1], true, b_vec[0/1], acc[0], true)`。第 1/3 引数 `true` = signed `int8`（重み `[-10..10]`、活性値 `[-127..127]` と一致）、第 6 引数 `clamp=true` も 32 要素最大内積 `32 * 10 * 127 = 40,640 << INT32_MAX` のため飽和発生なし。
- **Lane 配置・Mirroring・Accumulator・Writeback 対応（`mma.cuh:193-210, 520-569, 865-870`, `mmq-vec-dot.cuh:142-199`, `mmq.cuh:179-185, 473-521`）**:
  - `I=64, J=32, nthreads=128 (block(32,4,1))`, `rows_per_warp=16`, `ntx_warp = 16/16 = 1`。
  - `tile_A`, `tile_B`: `tile<16, 8, int, DATA_LAYOUT_I_MAJOR_MIRRORED>`（`ne=8` int = 32 `int8`/lane、`get_i = threadIdx.x % 16` で半 wave 0..15 / 16..31 が同一行をミラー保持、`load_ldmatrix` は 16B×2 ロード）。
  - `tile_C`: `tile<16, 16, int, DATA_LAYOUT_J_MAJOR>`（`ne=8` int、`get_i(l) = 2*l + (threadIdx.x / 16)`、`get_j(l) = threadIdx.x % 16`）。`dA` は行 `i`、`dB` は列 `j` に対応し、`write_back` で `y[ids_dst_shared[j] * 2560 + i]` へ正しく書き戻される。
  - `sum[16]`（`j0 = 0, 16` × `ne = 8`）のサイズと添字 `(j0/16) * 8 + l` は完全一致。
- **LDS 整列（`mmq.cuh:886-888`）**: `ids_dst_shared` (offset `0`, `128 B`) → `tile_y` (offset `128 B`, `4,608 B`, 列ストライド `36 int = 144 B` は 16B 倍数、`y_qs = tile_y + 4` も 16B 整列) → `tile_x` (offset `4,736 B`, `19,456 B`, 行ストライド `76 int = 304 B` は 16B 倍数)。計 `24,192 B` で全 `load_ldmatrix` 16B ロードが整列安全。
- **LUT・Nibble 順・UE4M3 half-scale・17B 非整列ロード**:
  - `get_int_b1`（`vecdotq.cuh:7-16`）は byte 単位ロードのため 17 B 非整列アクセスでも安全。
  - `get_int_from_table_16`（`vecdotq.cuh:34-56`）は `v.x` に下位 nibble（要素 `0..15`）、`v.y` に上位 nibble（要素 `16..31`）を出力し、`rocmfp4_dequantize_row_q4_0_fast`（`rocmfp4.c:586-589`）と完全一致。
  - `rocmfp4_scale_ue4m3_half[127]`（`rocmfp4.c:50-121`）と `fixture.cpp:240-246`（`decode_value`）は全 256 値（`0..126` 有限、`127..255 -> 0.0f`）でビット一致。
- **Q8_1 D4 配置**: `block_q8_1_mmq`（`144 B = float d4[4] + int8_t qs[128]`）および `ib = k_block * R + blockIdx.x` は `mmq.cuh:906` と整合。`ne10_padded = 1024`（`k_block = 0..7`）に対し `K=640` は `kb0 = 0, 8, 16` で `k_block = 0..5` まで参照し、`+ 4,608 B` パディングと合わせて範囲内。
- **Atomic scatter の順序非決定性と出力決定性**:
  - `fast_mmq_group_ids` Pass 3 の `atomicAdd(&offsets[id], 1)` により、同一 expert 内の列順序は非決定となる。
  - しかし各列 `j`（slot `n`）は量子化・WMMA・writeback のすべてで他列と独立に計算され、書き戻し先 `y[n * 2560 + i]` は全 slot（`small-edges` の同一 token 内重複 expert を含む）で互いに素である。したがって **出力 `y` および `output_hash` はビット単位で完全に決定的** である。

#### 発見した問題点（`REQ-01`, `REQ-03`, `REQ-04`, `REQ-06`）
1. **`REQ-01`（`invalid_flag` の複数 op 間リセットバグ）**:
   - `IMPLEMENTATION-PLAN.md` §4.1（L75）で `fast_mmq_group_ids` が毎 op 冒頭に `*invalid_flag = 0;` を書き戻す一方、§6（L204）では全 op 終了後に 1 回だけ `invalid_flag` を D2H 確認している。これでは `cold` / `warmup` / `steady` 途中で発生した異常が後続 op や `validation replay` で消去される。
   - **修正**: `fast_mmq_init()` で `invalid_flag` を 1 回だけ `0` 初期化し、`fast_mmq_group_ids` 内では**絶対にリセットしない（sticky/latched）**。異常時は `atomicOr(invalid_flag, 1)`（不正 ID）または `atomicOr(invalid_flag, 2)`（`counts[e] > max_cols_per_expert`）でビット OR 蓄積する。
2. **`REQ-03`（境界ガード・整列・未使用領域のゼロ初期化）**:
   - `load_tiles_rocmfp4_fast` の `kb0 + kbx < 20` ガードは `x_qs` ループだけでなく `x_df` ループ（`kb0 + kbxd < 20`）にも両方明示し、ブロック 20..23 を一切ロードしないこと。
   - `kvalues_rocmfp4[16]` は `get_int_from_table_16` 内で `const uint32_t *` にキャストされるため `alignas(4)` を必須とする。
   - 単一 `hipMalloc` プール内の全サブバッファ（`src1_q8_1`, `ids_src1`, `ids_dst`, `expert_bounds`, `flags`）は `R` や `E` の値によらず 128 B 整列でオフセット計算すること。また `small-edges`（`expert_bounds[E] < R`）等で末尾の未書き込領域を読んでもゴミ値・NaN を踏まないよう、`fast_mmq_init()` で `ids_dst` と `src1_q8_1` を `hipMemset(..., 0, ...)` でゼロ初期化しておくこと。
3. **`REQ-04`（`fast_mmq_zero_sentinels` の起動方針不整合と HIP warp shuffle）**:
   - `REPORT.md` §2（L49）は「3 カーネル（`-1` 有り時のみ +1）」と記述しているのに対し、`IMPLEMENTATION-PLAN.md` §6（L196）は常時 4 カーネル起動になっている。`route.valid < R` のときのみ起動するか、常時起動なら 4 カーネルと統一記載すること（`balanced512-fixed` は `valid == R` のため条件起動なら 10,240 空ブロック起動を削減できる）。
   - 独立 `.hip` ファイルでは `ggml-cuda/vendors/hip.h` を含まないため、`quantize.cu` の `__shfl_xor_sync(0xFFFFFFFF, ...)` をそのまま書くと TheRock 10.0.0 の HIP ヘッダとマスク型が衝突する恐れがある。標準 HIP wave32 の `__shfl_xor(amax, offset, 32)` を使用すること。
4. **`REQ-06`（`fast_mmq_init` の入力形状 fail-closed 検査）**:
   - `fast_mmq_init()` は `E <= 0 || E > 512 || K != 640 || M != 2560 || S != 10 || R <= 0` を即座に `pp::require(false, ...)` で拒否すること。

---

### C. 数値検証契約

#### 重大発見（`BLK-02`）: `roundf` 半整数タイによる CPU/GPU 量子化不一致リスク
- `fixture.cpp:275-283`（`make_activation`）の `x[i] = code * 0x1p-6f`（`code in [-63, 63]`）をオフラインで 2,000 ブロック（64,000 要素）サンプリング解析した結果、**厳密な `0.5` タイが 259 個、`0.5` から `1e-5` 以内の近傍値が 375 個**発生することを確認した（例: `amax = 62/64` かつ `|x| = 31/64` のとき `|x| * 127 / amax = 63.5`）。`balanced512-fixed` 全体（204,800 ブロック）では **約 26,000 件超の厳密タイ** が存在する。
- AMD Clang HIP の既定 FP32 除算は近似逆数（最大 1 ULP 誤差）を用いるため、`d_inv = 127.0f / amax` が CPU（IEEE-754 正確丸め 0.5 ULP）と 1 ULP ずれるだけで `roundf(x * d_inv)` が `±1` 反転する。`int8` の `±1` 差は `kvalues_rocmfp4` 最大 `10` 倍され、`bound_q8`（`~4.77e-6 * sum_abs`）の **100〜1,000 倍の誤差** を生じ、WMMA カーネルが正常でも Stage 1 が確実に FAIL する。
- **必須対策（`BLK-02`）**:
  - GPU 側 `fast_mmq_quantize_q8_1` で IEEE-754 正確丸め除算 `__fdiv_rn(127.0f, amax)` および `__fdiv_rn(1.0f, d_inv)` を使用し、かつコンパイルフラグに `-ffp-contract=off` と `-fhip-fp32-correctly-rounded-divide-sqrt` を明示する。
  - CPU 側 `dot_q8_1_ref` も `-ffp-contract=off` 下で同一の IEEE-754 `float` 演算 `127.0f / amax`, `1.0f / d_inv`, `roundf(x * d_inv)` を実行する。これにより CPU/GPU 間で `d_inv`, `d_x`, `q_x` がビット一致する。
  - 万一 Stage 1 不一致が生じた場合は、`small-valid`（`T=2`）で `src1_q8_1` と CPU `Q8_1` の一致確認を行うことで「量子化不具合」と「WMMA 実装不具合」を即座に切り分けられる。

#### `bound_q8` の妥当性検証
- `VALIDATION-PLAN.md` §1.1 の `nu_q8 = 4 * (K / 32) * 2^-24 = 80 * 2^-24 ≈ 4.77e-6`、`bound_q8 = 1e-7 + nu_q8 / (1 - nu_q8) * sum_abs` を検証した。
- ブロック内整数内積 `|C.x[l]| <= 40,640 < 2^24` のため `float(C.x[l])` 変換は無誤差。各ブロックで乗算 2 回（`<= 2u`）＋ 20 ブロック加算（`<= 20u`）= 最大 `22u` の丸め誤差に対し `80u` は十分な安全余裕を持ちつつ、`±1` の `q_x` ズレや LUT/scale/WMMA 不具合（`1e-3` 以上）を確実に検出できるため**妥当**。

#### 発見した問題点（`REQ-02`）: `mmq-numeric.json` の紐付け・ゼロ参照安全化・事後検証
1. **ゼロ参照（`small-sentinel`）での JSON `NaN` 生成バグ**:
   - `small-sentinel` では全参照値・全出力値が `0.0` となるため、`f32_ref_cosine_similarity = 0 / 0 = NaN` が出力され、厳密 JSON（`allow_nan=False`）を破壊する。`f32_ref_p99_rel` も非ゼロ参照 0 件時の定義が未記載。
   - **修正**: `ref_norm_l2 == 0.0 || actual_norm_l2 == 0.0` のとき `cosine_similarity: null`、`nonzero_ref_count == 0` のとき `p99_rel_nonzero_ref: null`（および `max_rel_nonzero_ref: 0.0`）とし、`NaN`/`Inf` 出力を一切禁止する。
2. **試作版 `result.json` の識別と `mmq-numeric.json` の厳密紐付け**:
   - `pp_a0_io.py:209, 260` は `result.json` と `numeric` のキー集合を厳密一致（14 キー）で検査するため、`result.json` 自体へのキー追加は既存監督を壊す。
   - したがって、`result.json` の `numeric` 欄を Stage 1 に使用する運用（運用者承認前提）を採る場合、**`mmq-numeric.json` に以下の紐付け項目を必須化**し、既存監督は無変更のまま **限定的なオフライン事後検証スクリプト（`verify_mmq_sidecar.py`）** で正式監査を補完する：
     - `schema: "pp-a0-mmq-numeric-v1"`, `numeric_contract: "stage1-q8_1-proto-only"`, `quality_gate_status: "not_evaluated_proto_only"`
     - `run_id`, `process_index`, `pid`, `creation_filetime`（`result.json`・`module-census.json` と一致）
     - `exe_sha256`（既存の `gpu.cpp:44,65` の `sha256(module_path(nullptr))` で自プロセス EXE ハッシュを算出し、`capsule["build_pins"]["exe"]["sha256"]` と照合）
     - `fixture`（`distribution`, `tokens`, `active`, `pitch`, `offset`, `seed`, `mode`, `step`）、`weights_hash`, `activation_hash`, `output_hash`
     - `stage1_q8_1`（`result.json["numeric"]` の全主要値と完全一致）および `stage2_f32_ref`（元 F32 参照統計）
   - 事後検証で `mmq-numeric.json` の欠落・`.tmp` 残留・JSON 不正・いずれかの紐付け不一致があれば、監督側 `result.json` が `PASS` でも **試作判定を FAIL（無効）** とする。
   - 既存 F32 baseline（`d53r11c` および `-DPP_A0_FAST_MMQ_PROTO=0`）の許容誤差は一切変更しない。また Stage 1 PASS は「カーネル実装の正当性」のみを示し、実モデル品質 PASS とは厳密に区別する。

---

### D. 既存監督・ビルドとの接続

`candidate-source/r1/run_pp.py`, `pp-a0/pp_a0_io.py`, `supervisor.py`, `pp-build/compile-process.json`, `exe-dependents.stdout`, `handover/DLL-CLOSURE-MATRIX.md` と照合した。

1. **既存監督の無変更接続可否**:
   - **監督コードの修正は不要**。以下を確認した：
     - `Observe-PpPresence.ps1:76`: EXE 名 `evox2-pp-a0.exe` 維持で適合。
     - `run_pp.py:423-426`: 18 引数契約維持で適合。
     - `run_pp.py:409-410`: `runtime_check` は `exe.parent`（`runtime\`）のみを厳密検査し、worker 出力ディレクトリ（`work`）内の `mmq-numeric.json` は拒否しない。
     - `DLL-CLOSURE-MATRIX.md:13-17` および `run_pp.py:46-48, 388`: `H3N_REMAINING` 5 DLL（`amd_comgr`, `rocm_kpack`, `rocsolver`, `libhipblaslt`, `origami`）はすべて `amdhip64_7.dll` / `hipblas.dll` / `libhipblaslt.dll` の通常 static import であるため、`ggml_backend_load("ggml-hip.dll")` の時点で 11/11 全数がロードされる（ただし `ggml_backend_graph_compute` 未呼出時の実機確認は `VAL-02` とする）。
     - **既存メモリ計画**: FAST MMQ scratch は全 PP-A0 構成で既存 `plan::scratch()` の 9% 未満（`T=1024`: `11.34 MiB << 131.33 MiB`、`T=2`: `27.8 KiB << 6.49 MiB`、`T=2048`: `22.66 MiB << 256.4 MiB`）であり、既存メモリ計画を保守的上限として無変更で維持可能。
     - **計時境界・UTC/QPC 証跡**: ステップ 4 の `ggml_backend_synchronize(backend)` → ステップ 5〜9 の `proto_stream` 実行＋`hipStreamSynchronize(proto_stream)` は既存 `input_ready_to_backend_stream_sync_return` と一致し、UTC/QPC マーカー順も維持可能。
2. **発見した問題点（`BLK-03`, `REQ-05`）**:
   - **`BLK-03`（`#ifdef` と `#if` の混用バグ）**: `IMPLEMENTATION-PLAN.md` §1 は `-DPP_A0_FAST_MMQ_PROTO=0` を baseline としているが、§2（`gpu.cpp`）に `#ifdef PP_A0_FAST_MMQ_PROTO` と記載しており、`=0` 指定時に FAST MMQ 経路が誤有効化される。全ファイルで `#if PP_A0_FAST_MMQ_PROTO` に統一必須。
   - **`REQ-05`（RAII 解放順序・`runtime\` 汚染防止・`build_pins` 6 キー制約）**:
     - `fast_mmq_workspace` は `measure()` 内で `buffer` の直後に RAII オブジェクトとして宣言し、`marker_qpc("backend_teardown", teardown_qpc)` の**後**かつ `ggml_backend_free(backend)` の**前**に `proto_stream` と `scratch` を確実に解放する（例外送出時もリークなし）。また `hipGetDevice` で `ggml_backend` と同一デバイスに生成すること。
     - `d53c2cb\runtime\` には `evox2-pp-a0.exe` と固定 261 ファイル以外（`.obj`, `.pdb`, `.lib`, `.exp` 等）を一切置かないこと（`run_pp.py:410` で即 FAIL する）。
     - `run_pp.py:432-433` は `capsule["build_pins"]` の厳密 6 キーを要求するため、`amdhip64.lib` は `capsule["build_pins"]` には入れず `PP-A0-BUILD-MANIFEST.json` に記録すること。

---

## 3. 分類別サマリー

### BLOCKER（実装開始前に解決必須）
- **`BLK-01`**: `grid(40, 32, 512)` の空ブロック 96.875% 負荷と `counts[e] > ntx * 32` 未検査 → `max_expert_slots` に基づく `ntx` 縮小（`balanced512-fixed` で `ntx=1`）＋ `fast_mmq_group_ids` の fail-closed 上限検査 ＋ 空タイル早期リターンの `ids_dst_shared` 初期化前移動。
- **`BLK-02`**: `make_activation` の ~26,000+ 件の厳密 `0.5` タイと HIP 既定近似除算による Stage 1 誤不一致 → `__fdiv_rn` および `-fhip-fp32-correctly-rounded-divide-sqrt` + `-ffp-contract=off` の必須化。
- **`BLK-03`**: `#ifdef PP_A0_FAST_MMQ_PROTO` と `-DPP_A0_FAST_MMQ_PROTO=0` の衝突 → 全箇所 `#if PP_A0_FAST_MMQ_PROTO` へ統一。

### REQUIRED（実装時に対応必須）
- **`REQ-01`**: `invalid_flag` を `fast_mmq_init()` で 1 回のみゼロ化し、全 op 通算の sticky フラグ（`atomicOr`）化。
- **`REQ-02`**: `mmq-numeric.json` の厳密紐付け項目追加（`exe_sha256` 含む）、`small-sentinel` ゼロ参照の `null` 安全化、原子書込（`.tmp` + rename）、および限定事後検証スクリプト（`verify_mmq_sidecar.py`）による欠落/不整合時 FAIL 判定。
- **`REQ-03`**: `load_tiles_rocmfp4_fast` の `x_qs`/`x_df` 両ループの `< blocks_per_row` ガード、`kvalues_rocmfp4` の `alignas(4)`、単一 `hipMalloc` プール内全サブバッファ 128 B 整列、および `ids_dst`/`src1_q8_1` の初期ゼロ化。
- **`REQ-04`**: `fast_mmq_zero_sentinels` の条件起動/常時起動方針の統一、および standalone `.hip` での `__shfl_xor(amax, offset, 32)` 使用。
- **`REQ-05`**: `fast_mmq_workspace` の RAII 解放順序（`teardown_qpc` 後・`backend` 解放前）、`runtime\` の厳密 262 ファイル維持、`amdhip64.lib` の `PP-A0-BUILD-MANIFEST.json` 記録。
- **`REQ-06`**: `fast_mmq_init()` での形状パラメータ（`E<=512, K==640, M==2560, S==10, R>0`）fail-closed 検査。

### VALIDATION（実機・コンパイルで確認）
- **`VAL-01`**: TheRock 10.0.0（AMD Clang `23.0.0git`）Windows `gfx1151` での `-x hip` / `__builtin_amdgcn_wmma_i32_16x16x16_iu8_w32` / `__builtin_amdgcn_perm` / `__fdiv_rn` / `__shfl_xor` ビルドと `amdhip64.lib` パス確認。
- **`VAL-02`**: `dumpbin /dependents` および `module-census.json` による 16 DLL 閉包・`H3N_ALL` 11/11 ロード確認。
- **`VAL-03`**: Gate 3（`small-valid`, `small-edges`, `small-sentinel`）の Stage 1 全点一致、`small-sentinel` の `mmq-numeric.json` 厳密 JSON 検証、`verify_mmq_sidecar.py` PASS。
- **`VAL-04`**: 現 boot `75002` の正式安全適格化・`EventAudit` 完了後の Gate 4（`balanced512-fixed` A/B）で、3 独立プロセス間の決定的 `output_hash`、VGPR/occupancy、および確定 baseline `46.4916 ms` 対比の実測時間確認。
- **`VAL-05`**: Stage 2（元 F32 参照）の量子化誤差分布確認（実用品質評価は後続の実モデル工程で分離実施）。

### BACKLOG（初回試作後でよい）
- **`BKL-01`**: `hot8` 等の極端な偏り分布向け動的 work queue / persistent kernel。
- **`BKL-02`**: `fast_mmq_group_ids` Pass 2 の wave32 並列 prefix scan 化。
- **`BKL-03`**: `ne10_padded` の `1024 -> 768` 縮小（`src1_q8_1` 25% 削減）。
- **`BKL-04`**: `ggml-hip.dll` 統合（`ce6ce3646` / `a650d641e` との差分照合含む）および実モデル 32k/64k 品質・速度評価。
