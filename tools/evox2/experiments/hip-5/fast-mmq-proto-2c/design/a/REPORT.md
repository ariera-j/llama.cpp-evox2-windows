# HIP-5C-2C-A: ROCmFP4 FAST PLE16 FAST MMQ 限定試作 事前調査・方式選定報告書

- **工程**: `HIP-5C-2C-A`（オフライン調査・実装設計のみ）
- **実施日**: 2026-12-12
- **実機操作 / SSH / SCP / GPU 起動 / ビルド / 製品ソース変更 / GitHub push**: **各 0 件**
- **固定チェックポイント（照合済み）**:
  - Repository: `https://github.com/ariera-j/llama.cpp-evox2-windows/`
  - `main` HEAD: `1918224594fa7478199f06d6bbf11ab48f117905`（ローカル `./rules-main` および `./work/save-repo` で一致確認）
  - `main` Tree: `ed18ba32768c62c119537a7c6f70d50dc15ef5bd`（一致確認）
  - `HIP-5C-2B-SAVE`: `c1afcc2bf6ee1dd8fc917e0005a0fc73321b9921`（一致確認）

---

## 1. 結論と方式選定の要約

1. **第一候補（FAST MMQ）は既存 `MXFP4` MMQ・`Q8_1` 量子化・RDNA3.5 (`gfx1151`) `int8` WMMA 骨格を大幅流用して実装可能である。**
   - `block_rocmfp4_fast` と `block_mxfp4` は **17 B / 32 要素・4-bit nibble 配置（下位 nibble=0..15、上位 nibble=16..31）が一致**しており、`get_int_b1`・`get_int_from_table_16`（`v_perm_b32`）・RDNA3.5 `int8` WMMA `16x16x16`（`__builtin_amdgcn_wmma_i32_16x16x16_iu8_w32`）・`MMQ_Q8_1_DS_LAYOUT_D4`・`ids_dst` 直接 writeback を流用できる。
   - 一方で、**3 つの非互換点**がソース直接照合で確定した：
     1. **ブロック構造のフィールド順が逆**: `block_mxfp4` は `{ uint8_t e; uint8_t qs[16]; }`、`block_rocmfp4_fast` は `{ uint8_t qs[16]; uint8_t e; }`。
     2. **復号 LUT とスケール形式が異なる**: `kvalues_mxfp4`（最大絶対値 `12`）に対し `kvalues_rocmfp4`（最大絶対値 `10`、`ggml-common.h:1135` 定義済み）。スケール `e` は E8M0 ではなく **UE4M3 half-scale**（`0x00..0x7e` 有限、`0x7f..0xff -> 0.0f`）。
     3. **既存 `mm_ids_helper` (`mmid.cu`) はそのまま使えない**: `-1` sentinel を `expert_used < expert` で誤計数し、同一 token 内重複 expert（`small-edges`）でデータ競合・件数欠落を起こし、`-1` 出力行の `+0.0f` ゼロ化も行わない。
2. **初回試作の実装形態は「PP-A0 独立実験 EXE（隔離ステージ）への HIP カーネル直接追加」を選定する。**
   - 既存 `evox2-pp-a0.exe` は既に TheRock 10.0.0 の AMD `clang++.exe` で約 **6.0 秒** でビルドされており、`amdhip64_7.dll` も既存 16 DLL に含まれる。
   - 隔離ステージの PP-A0 後継 EXE に `fast_mmq_proto.hip` を追加し、`g.w->data`, `g.x->data`, `g.y->data`, `g.ids->data` を直接処理すれば、**`ggml-hip.dll` / `llama.cpp` 製品コード無変更・440 秒級再ビルド不要・既存 16 DLL ピンと `module-census.json` 完全維持** のまま、同一 fixture・同一計時境界で `balanced512-fixed` A/B 比較に到達できる。
   - 既存 baseline 経路（`ggml_backend_graph_compute`）はそのまま維持し、コンパイル時フラグ（`-DPP_A0_FAST_MMQ_PROTO=1`）で隔離ステージの `evox2-pp-a0.exe` として分離することで、**既存監督コード（`connect.py` / `run_pp.py` / `Observe-PpPresence.ps1`）の変更を最小化（実行起動・プロセス監視・census は無変更）**できる。
3. **数値検証は二段階分離とする（既存 F32 契約の無断緩和なし）。**
   - `Q8_1` 活性値量子化は要素あたり最大 `~0.00388`（`x in [-63/64, 63/64]`、`d = amax / 127`）の量子化誤差を生じるため、既存 F32 契約（`1e-7 + γ(2K)Σ|wx|`, `γ(1280) ≈ 7.63e-5`）とはビット一致・同閾値一致しない。
   - **Stage 1（実装正当性）**: CPU で同一 `Q8_1` 量子化を施した FP64 参照 `dot_q8_1_ref` と照合（ブロック丸め `1e-7 + γ(40)Σ|block_term|` 相当）。
   - **Stage 2（量子化誤差記録）**: 元の F32 FP64 参照 `dot` に対する誤差統計を別 JSON（`mmq-numeric.json`）に記録する。`fast-mmq` モードの PASS 判定に Stage 1 を使うことについては運用者の明示承認を求める。

---

## 2. 確定ベースラインと削減対象

`HIP-5C-2B` 正式 PASS（`balanced512-fixed`, `seed=1`, `T=1024`, `E=512`, `K=640`, `M=2560`, `slots/token=10`, `cold=1`, `warmup=5`, `steady=20`, `replay=1`, 独立 3 プロセス steady 計 60 点）：

| 指標 | 確定ベースライン値 | 備考 |
|---|---:|---|
| 代表値（プロセス中央値の中央値） | **`46.4916 ms`** | `R3-1`: `46.6083`, `R4-2`: `46.4916`, `R4-3`: `46.0527` |
| 実効演算性能 / スループット | **`721.73 GFLOP/s`** / **`220,255 routed slots/s`** | 1 op = `33,554,432,000 FLOP` |
| 全 60 点 CV | **`1.081%`** | median `46.45225 ms`, IQR `0.64745 ms` |
| 数値照合 | **FP64 `1,546 / 1,546`**、非有限 `0`、output hash `1cf617311d189595` | 既存 F32 展開＋`hipblasSgemm` 経路 |

現行 FAST 経路と FAST MMQ 試作の構造比較（いずれも設計上の静的算出値であり、実測 DRAM 転送量・高速化倍率は未実測）：

| 項目 | 現行ベースライン（F32 展開＋SGEMM） | FAST MMQ 限定試作（設計値） |
|---|---:|---:|
| 重みグローバル F32 展開書込＋読取（論理量） | `3.355 GB + 3.355 GB = 6.711 GB/op` | **`0 B/op`**（17 B packed を LDS へ直接復号） |
| 1 op の GPU 起動・API 呼出数（`U=512`） | `512` 展開 + `512` SGEMM + `2` gather/scatter + `2` copy | **`3` カーネル**（grouping + quantize + MMQ、`-1` 有り時のみ +1） |
| op 内ホスト同期（`cudaStreamSynchronize`） | `2` 回（ID D2H 後、map H2D 後） | **`0` 回**（終端の計時境界同期 1 回のみ） |
| 同時生存 GPU scratch 要求量 | `137,707,520 B`（`131.33 MiB`） | **`11,885,312 B`（`11.335 MiB`）**（91.4% 削減） |

---

## 3. 第一候補（FAST MMQ）の詳細調査結果

### 3.1 `block_rocmfp4_fast` と `block_mxfp4` の互換性照合

| 観点 | `block_mxfp4` (`ggml-common.h:214-219`) | `block_rocmfp4_fast` (`ggml/rocmfp4/rocmfp4.h:36-43`) | 互換性・対応 |
|---|---|---|---|
| ブロック要素数 `QK` / バイト数 | `32` 要素 / **`17 B`** | `32` 要素 / **`17 B`** | **一致**（`QR=2`, `QI=4` 共通） |
| フィールド配置 | `offset 0: e`, `offset 1..16: qs[16]` | **`offset 0..15: qs[16]`, `offset 16: e`** | **非互換**（専用構造体・ローダー必須） |
| Nibble 配置 | `qs[j] & 0x0f` = 要素 `j`、`qs[j] >> 4` = 要素 `j+16` | `qs[j] & 0x0f` = 要素 `j`、`qs[j] >> 4` = 要素 `j+16`（`rocmfp4.c:586-589`） | **完全一致**（`get_int_b1` + `get_int_from_table_16` 直接流用可） |
| 4-bit 復号 LUT (`int8_t[16]`) | `kvalues_mxfp4`: `{0,1,2,3,4,6,8,12, 0,-1,-2,-3,-4,-6,-8,-12}` | `kvalues_rocmfp4`: `{0,1,2,3,4,6,8,10, 0,-1,-2,-3,-4,-6,-8,-10}`（`ggml-common.h:1135-1137`） | **非互換**（`12` vs `10`。`kvalues_rocmfp4` を使用） |
| スケール `e` の復号 | E8M0: `ggml_cuda_e8m0_to_fp32(e) * 0.5f` | **UE4M3 half**: `e <= 0x7e ? rocmfp4_scale_ue4m3_half[e] : 0.0f`（`rocmfp4.c:50-121`） | **非互換**（127 要素 `__constant__` / `__device__` テーブルまたは計算式で復号。`e >= 0x7f` は `0.0f` で NaN/Inf なし） |
| K 末尾パディング (`K=640`) | `MMQ_ITER_K = 256`（8 ブロック/反復）。`K=640` は 20 ブロックのため第 3 反復 `kb0=16` でブロック `20..23`（+68 B）を読む | `fixture.cpp:144` および `ggml-cuda.cu:978-980` が `MATRIX_ROW_PADDING=512` により `W` 末尾へ **12 ブロック = 204 B** を追加確保済み | **範囲内安全**（204 B >= 68 B）。さらに `y` は `i0 >= 640` を 0 埋め、`ue4m3` は全 256 値有限のため `w*0 = 0.0f` で NaN 不発生。加えて試作ローダーで `kb0 + kbx < blocks_per_row` ガードも併用可能 |

### 3.2 `gfx1151`・wave32 における既存 WMMA 経路

`work/save-repo/ggml/src/ggml-cuda/`（`main` `19182245`）から直接確認した事項：

- **アーキテクチャ定義**（`vendors/hip.h:219-229`, `common.cuh:84-93, 280-282`）:
  - `--offload-arch=gfx1151` コンパイル時、AMD Clang が `__GFX11__` と `__gfx1151__` を定義 → `RDNA3`, `RDNA3_5`, `AMD_WMMA_AVAILABLE` が有効化される（wave size = 32）。
- **タイル設定**（`mmq-config-rdna3-5.cuh:263-274`, `mmq.cu:197-225`）:
  - `balanced512-fixed` では `ncols_opt = ceil(1024 * 10 / 512) = 20` → `J_best = 32` を選択。
  - `M = 2560` は `64`（および `128`）で割り切れるため `fallback = false`。
  - 採用構成: **`I = 64`, `J = 32`, `nthreads = 128`（4 wave32）, `occupancy = 2`, `sram_layout = GGML_CUDA_MMQ_SRAM_LAYOUT_Q8_1` (`sram_stride = 76` int), `ITER_K = 256`, `stream_k = false`**。
  - 必要 LDS: `ids_dst(128 B) + tile_x(64*76*4 = 19,456 B) + tile_y(32*144 = 4,608 B) = 24,192 B`（23.625 KiB）。64 KiB/CU で `occupancy = 2`（48,384 B <= 65,536 B）に収まる。
- **WMMA 命令**（`mma.cuh:90-96, 1467-1482`, `mmq-vec-dot.cuh:142-200`）:
  - `tile_A = tile<16, 8, int, DATA_LAYOUT_I_MAJOR_MIRRORED>`, `tile_B = tile<16, 8, int, DATA_LAYOUT_I_MAJOR_MIRRORED>`, `tile_C = tile<16, 16, int, DATA_LAYOUT_J_MAJOR>`。
  - 32 要素ブロックごとに `__builtin_amdgcn_wmma_i32_16x16x16_iu8_w32(true, a_vec[0/1], true, b_vec[0/1], acc[0], true)` を 2 回実行して厳密な `int32` 内積を得て、`sum[...] += C.x[l] * dA * dB` で F32 累積する。
  - 4-bit LUT 展開は `get_int_from_table_16`（`vecdotq.cuh:34-56`）が `ggml_hip_perm`（`__builtin_amdgcn_perm` / `v_perm_b32`, `vendors/hip.h:316-332`）を使用する。
- **未確認事項**: 上記 builtin が TheRock 10.0.0（AMD Clang `23.0.0git`）の Windows `gfx1151` ターゲットでエラーなく生成・実行されるか、および実際の VGPR/occupancy・実行時間は **実機ビルド・計測まで未確認** とする。

### 3.3 `MUL_MAT_ID` の Expert Grouping・Token/Slot 対応・Scatter

- **既存 `mm_ids_helper`（`mmid.cu:33-128`）の制約（重要発見）**:
  1. `nex_prev += expert_used < expert;`（`mmid.cu:52, 78`）により、`-1` skip sentinel を全 expert の下位として誤加算し、`expert_bounds` が破壊される。
  2. `warp_reduce_any<neu_padded>(iex_used != -1)`（`mmid.cu:81`）と `store[it_compact + it_compact_add_lower]`（`mmid.cu:94`）は「1 token 内で同一 expert は最大 1 回」を前提としており、`small-edges`（同一 token の slot 0 と slot 1 が同 expert）でデータ競合・欠落を起こす。
  3. `-1` sentinel 行の `dst` を `+0.0f` にゼロ初期化しない（`gpu.cpp:317, 335` は事前 `0xff` 埋めを行うため必須）。
- **試作の解決策**:
  - `mm_ids_helper` を流用せず、Vulkan `count_experts.comp` と同思想の **`O(E+R)` 単一ブロック GPU grouping カーネル `fast_mmq_group_ids`**（LDS 2 KiB で `E<=512` histogram → exclusive scan → atomic scatter）と、**条件付き sentinel ゼロ化カーネル `fast_mmq_zero_sentinels`** を新規実装する。
  - これにより、`balanced512-fixed`・`hot8`・`small-valid`・`small-edges`（重複 expert＋`-1`＋非ゼロ offset）・`small-sentinel`（全 `-1`）の全ケースを単一設計で安全に処理できる。
  - 出力 scatter は既存 `ggml_cuda_mmq_write_back_mma`（`mmq.cuh:473-521`）の `ids_dst` 直接書込方式をそのまま採用し、`dst_sorted`（100 MiB）と逆 `get_rows_cuda` を完全排除する。

### 3.4 `Q8_1` 入力量子化による追加近似誤差とゼロ除算ガード

- `quantize_mmq_q8_1`（`quantize.cu:457-555`）は 32 要素ごとに `amax = max|x|`, `d_inv = 127.0f / amax`, `q = roundf(x * d_inv)`, `d = 1.0f / d_inv` を計算し、`MMQ_Q8_1_DS_LAYOUT_D4` として 4 個の `float d` と 128 個の `int8_t qs` を `block_q8_1_mmq`（144 B）に格納する。
- **注意点（`amax == 0` ガード）**: 上流 `quantize.cu:514-520` は `amax == 0`（K 末尾パディング `i0 >= 640` や全ゼロ入力ブロック）で `127.0f / 0.0f = +Inf` → `0.0f * Inf = NaN` を生じる。試作カーネルでは `amax > 0.0f ? 127.0f / amax : 0.0f` と `amax > 0.0f ? 1.0f / d_inv : 0.0f` を明示し、NaN/Inf 発生を完全に防ぐ。
- PP-A0 の `make_activation`（`fixture.cpp:275-283`）は `x in [-63/64, +63/64]` のため、量子化ステップ `d ≈ 0.00775`、最大要素誤差 `~0.00388`。これは既存 F32 許容誤差（`~7.63e-5 * sum(|wx|)`）を大きく上回るため、**実装バグと量子化誤差を分離する二段階検証が必須**（詳細は `VALIDATION-PLAN.md`）。

---

## 4. 代替案との比較（第一候補に問題が出た場合の切替基準）

実測なしの高速化倍率は確定値として扱わない。以下はソース構造に基づく比較である：

| 比較項目 | 第一候補: FAST MMQ 限定試作（PP-A0 EXE 追加） | 代替案 1: F16 展開＋混合精度 `hipblasGemmEx` | 代替案 2: CPU grouping `O(E+R)` 化のみ |
|---|---|---|---|
| **実装場所・規模** | 中（PP-A0 隔離 EXE に `.hip` 1 ファイル追加、製品・DLL 無変更） | 中（`ggml-hip.dll` 再ビルド必要、FAST PP 専用 `GemmEx` 分岐＋活性値 F16 化） | 極小（`ggml-cuda.cu:2912-2949` のみ、`ggml-hip.dll` 再ビルド必要） |
| **中間データ削減（論理量）** | 重み展開 **`6.711 GB -> 0 B/op`**、scratch **`131.33 -> 11.34 MiB`**、同期 `2 -> 0`、起動 `1026+ -> 3` | 重み展開 **`6.711 -> 3.355 GB/op`**（半減）。512 起動・2 同期・sorted X/Y は残存 | 中間データ・展開・起動・同期は不変（CPU 比較 `5.24M -> 10.24k` のみ） |
| **数値精度リスク** | 中（`Q8_1` 活性値量子化誤差。二段階参照と実モデル品質確認が必須） | 低〜中（重みは binary16 厳密一致、活性値 F16 丸め誤差あり。既存 F16 traits は `gfx1151` で F16 累積のため流用不可） | なし（F32 契約 100% 維持） |
| **初回 A/B 計測までの工程** | **最短**（EXE 単体ビルド約 6–10 秒、既存 16 DLL ピン不変、大規模計測器追加不要） | 中〜長（ROCm フル/差分ビルド、新規 `ggml-hip.dll` ピン・ABI/census 更新、`GemmEx` F16/F32 の TheRock 対応確認） | 中（新規 `ggml-hip.dll` ビルド＋ピン更新が必要だが、効果上限が CPU grouping 区間のみ） |
| **切替条件** | 既定の第一候補 | TheRock 10.0.0 `gfx1151` で WMMA builtin コンパイル不可・異常動作、または `Q8_1` 誤差が実モデル品質上許容不可の場合 | FAST MMQ 試作の実測でも期待改善が出ず、ホスト側要因の切り分けが必要な場合 |

---

## 5. 未確定事項と実機参考情報の扱い

### 5.1 未確定事項（後続の実機ビルド・計測で確認する項目）

1. TheRock 10.0.0（AMD Clang `23.0.0git`）Windows 環境での `-x hip --offload-arch=gfx1151` による `__builtin_amdgcn_wmma_i32_16x16x16_iu8_w32` および `__builtin_amdgcn_perm` のコンパイル・リンク挙動（`amdhip64.lib` の所在パス含む）。
2. `gfx1151` 実機における FAST MMQ の実行時間、VGPR 使用量・occupancy、および `balanced512-fixed` での A/B 改善幅。
3. `balanced512-fixed` および実モデルにおける `Q8_1` 量子化誤差の実測分布（Stage 2 統計）と品質影響。
4. `mmq.cuh` の `ntx = ceil(T/32) = 32` による空タイル早期リターン（`jt >= 1`）のオーバーヘッド有無。

### 5.2 実機参考情報（2026-12-12 11:20 JST 運用者手動点検）の扱い

- 運用者手動点検により、`KB5143899` 適用後（OS build `26300.10253`、boot RecordID `75002`、boot FILETIME `134415142975000000`、LUID 末尾 `d86a`、GPU driver `32.0.32029.2010`、UMA `96GB`、P-MODE `Performance` Method ID 2、空き RAM `25.38 GiB`、Commit `7.98 GiB` / 余裕 `119.67 GiB`、最新日常用マニフェスト固定 `53/53` 一致、観測終了カーソル System `75187` / Application `49389`）が報告されている。
- **重要**: 手動点検は正式 clearance ではない。正式終了カーソル（HIP-5C-2B-R4: System `74533` / Application `48988`、旧 boot `74315`）から boot が変化しているため、後続の実機工程（`HIP-5C-2C-B` 以降）の開始前に、現 boot `75002` での B3-2 再適格化・正式 `EventAudit`・更新関連プロセスの最新確認を必須とする。
