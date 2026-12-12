# HIP-5C-2C-A: 参照 SHA とソース位置一覧（SOURCE-REFERENCES）

本書は、本調査・設計で参照した製品ソース、実験ソース、上流由来ソース、および文書正本の SHA とソース位置を明確に区別して記録する。

---

## 1. 参照 SHA の区別

| 区分 | リポジトリ / ブランチ | Commit SHA | Tree SHA | 本調査での直接読取可否・所在 |
|---|---|---|---|---|
| **文書・ツール正本（固定チェックポイント）** | `ariera-j/llama.cpp-evox2-windows` `main` | `1918224594fa7478199f06d6bbf11ab48f117905` | `ed18ba32768c62c119537a7c6f70d50dc15ef5bd` | **直接読取済み**（ローカル `./rules-main`［sparse: `docs/evox2`, `tools/evox2`］および `./work/save-repo`［full tree］、いずれも clean・無変更） |
| **HIP-5C-2B-SAVE 完了点** | `main`（1 コミット前） | `c1afcc2bf6ee1dd8fc917e0005a0fc73321b9921` | — | **直接読取済み**（`19182245` の親コミットとして `git log` 確認） |
| **製品ソース（固定製品ブランチ）** | `codex/vulkan-manifest-cpu-variants-20261124` | `a650d641ee99198543697e1e3913c593059721f7` | — | ローカル未チェックアウト（`STATUS.md` より固定 SHA 確認。HIP FP4 未統合） |
| **実験ソース（HIP-2/3 累積、PP-A0 `h3n` DLL ビルド元）** | 実験ブランチ（`w68/build-h3n` 基準） | `ce6ce3646d7da98b028447b8f42697c78f26f897` | — | ローカル未チェックアウト（`fixture.h:15`, `HIP-5A-REPORT.md`, `HIP-5C-2A/CODE-PATHS.md`, `hip-fast-tg-direct-dot.patch` 内の原文コンテキストで照合） |
| **Vulkan R5 参考版（異バックエンド履歴）** | R5 `b11588` (32k) / `b11561` (64k) | `1c3167fb6e0cf4ab16be49fe0b817fad0960cbdb` / `bddcbf2f1be06a5b8121e89fc28f7cbfc80fe451` | — | ローカル未チェックアウト（`HIP-5A-REPORT.md` §C6 および `HIP-5C-2A/CODE-PATHS.md` §2 の照合結果を参照） |

※ 本調査で直接コード確認した `ggml/rocmfp4/` および `ggml/src/ggml-cuda/` はすべて `main`（`1918224594fa7478199f06d6bbf11ab48f117905`）のソースである。将来の製品統合（`ggml-hip.dll` 変更）を行う場合は、対象ブランチ（`ce6ce3646` または新製品ブランチ）との差分照合が別途必要。

---

## 2. 直接読取済みソース位置一覧（`main` `1918224594fa7478199f06d6bbf11ab48f117905`）

### 2.1 ROCmFP4 FAST ブロック定義・復号仕様

| ファイルパス | 行範囲 | シンボル / 内容 |
|---|---|---|
| `ggml/rocmfp4/rocmfp4.h` | `L21-L47` | `QK_ROCMFP4=32`, `QR_ROCMFP4=2`, `QI_ROCMFP4=4`, `block_rocmfp4_fast { uint8_t qs[16]; uint8_t e; }`（17 B） |
| `ggml/rocmfp4/rocmfp4.c` | `L31-L45` | `rocmfp4_codebook[16]`（`0,±1,±2,±3,±4,±6,±8,±10`）, `rocmfp4_decode` |
| `ggml/rocmfp4/rocmfp4.c` | `L50-L121` | `rocmfp4_scale_ue4m3_half[127]`, `rocmfp4_ue4m3_to_fp32_half(uint8_t e)`（`e <= 0x7e` 有限、`>= 0x7f -> 0.0f`） |
| `ggml/rocmfp4/rocmfp4.c` | `L579-L591` | `rocmfp4_dequantize_row_q4_0_fast`（下位 nibble = `0..15`, 上位 nibble = `16..31` の確定根拠） |
| `ggml/rocmfp4/rocmfp4.c` | `L768-L805` | `rocmfp4_vec_dot_q4_0_fast_q8_0`（CPU Q8_0 内積参照） |
| `ggml/src/ggml-common.h` | `L214-L219` | `block_mxfp4 { uint8_t e; uint8_t qs[16]; }`（フィールド順が FAST と逆であることの根拠） |
| `ggml/src/ggml-common.h` | `L258-L269` | `block_q8_1` 定義 |
| `ggml/src/ggml-common.h` | `L1124-L1137` | `kvalues_fp4` / `kvalues_mxfp4`（最大 `12`）vs `kvalues_rocmfp4`（最大 `10`） |

### 2.2 既存 HIP / CUDA MMQ・WMMA・量子化・Grouping

| ファイルパス | 行範囲 | シンボル / 内容 |
|---|---|---|
| `ggml/src/ggml-cuda/vendors/hip.h` | `L219-L229` | `__GFX11__ -> RDNA3`, `__gfx1151__ -> RDNA3_5` 定義 |
| `ggml/src/ggml-cuda/vendors/hip.h` | `L315-L332` | `ggml_hip_perm`（`__builtin_amdgcn_perm` / `v_perm_b32`） |
| `ggml/src/ggml-cuda/common.cuh` | `L84-L93, L187, L280-L282` | `GGML_CUDA_CC_RDNA3_5`, `MATRIX_ROW_PADDING=512`, `AMD_WMMA_AVAILABLE` |
| `ggml/src/ggml-cuda/vecdotq.cuh` | `L7-L16, L34-L56` | `get_int_b1`（非整列安全 1-byte load）, `get_int_from_table_16`（HIP `ggml_hip_perm` 版 4-bit LUT 展開） |
| `ggml/src/ggml-cuda/mma.cuh` | `L74-L96, L182-L222, L1455-L1487` | `DATA_LAYOUT_I_MAJOR_MIRRORED`, `DATA_LAYOUT_J_MAJOR`, RDNA3 `int8` WMMA `__builtin_amdgcn_wmma_i32_16x16x16_iu8_w32` |
| `ggml/src/ggml-cuda/mmq-config-rdna3-5.cuh` | `L263-L274` | `GGML_TYPE_MXFP4` RDNA3.5 タイル設定（`J=32 -> I=64, nthreads=128, occ=2, SRAM_LAYOUT_Q8_1`） |
| `ggml/src/ggml-cuda/mmq-load-tiles.cuh` | `L1584-L1649` | `ggml_cuda_mmq_load_tiles_mxfp4`（17 B タイルローダーの流用元） |
| `ggml/src/ggml-cuda/mmq-vec-dot.cuh` | `L142-L200` | `ggml_cuda_mmq_vec_dot_q8_0_q8_1_mma`（`AMD_WMMA_AVAILABLE` 分岐、`MMQ_Q8_1_DS_LAYOUT_D4`） |
| `ggml/src/ggml-cuda/mmq.cuh` | `L9-L58, L115-L160, L473-L521` | `MMQ_ITER_K=256`, `block_q8_1_mmq`（144 B）, `sram_stride=76`, `ggml_cuda_mmq_write_back_mma`（`ids_dst` 直接書込） |
| `ggml/src/ggml-cuda/mmq.cuh` | `L834-L839, L880-L1062, L1389-L1430` | `MXFP4` 結線、`mul_mat_q_process_tile`、`mul_mat_q`、`mmq_get_nbytes_shared`（`24,192 B`） |
| `ggml/src/ggml-cuda/mmq.cu` | `L172-L353, L445-L472` | `ggml_cuda_mul_mat_q`（`ids` 経路、`ncols_opt` 計算、buffer サイズ）、`ggml_cuda_should_use_mmq`（RDNA3 `n_experts >= 64`） |
| `ggml/src/ggml-cuda/quantize.cu` | `L457-L600` | `quantize_mmq_q8_1`, `quantize_mmq_q8_1_cuda`（`amax==0` 未ガード箇所は `L514-L520`） |
| `ggml/src/ggml-cuda/mmid.cu` | `L33-L128` | `mm_ids_helper`（`-1` 誤計数 `L52,L78`・重複 expert 競合 `L81,L94` を確認し、新規 `O(E+R)` 化を決定） |
| `ggml/src/ggml-cuda/ggml-cuda.cu` | `L978-L980` | `MATRIX_ROW_PADDING` の `get_alloc_size` 末尾余白付与 |

### 2.3 PP-A0 独立実験 EXE・ビルド・監督契約

| ファイルパス | 行範囲 | 内容 |
|---|---|---|
| `tools/evox2/experiments/hip-5/r10-qualification/pp-source/main.cpp` | `L1-L151` | CLI 引数解析（18 引数 `run` 契約） |
| `tools/evox2/experiments/hip-5/r10-qualification/pp-source/fixture.h` | `L1-L109` | 定数（`k=640, m=2560, slots=10, block_bytes=17`）、`hip_sha`、`source_sha`、`plan`、`numeric` |
| `tools/evox2/experiments/hip-5/r10-qualification/pp-source/fixture.cpp` | `L130-L396` | `weight_alloc`（+204 B `L144`）、`make_schedule`（`small-edges` 重複 expert `L212-L218`）、`make_activation`（`L275-L283`）、`dot`（`L285-L301`）、`compare`（`L339-L396`） |
| `tools/evox2/experiments/hip-5/r10-qualification/pp-source/gpu.cpp` | `L72-L97, L193-L372` | `verify_backend`（3 DLL ピン）、`graph`、`check_storage`、`compute`（計時境界 `L249-L257`）、`measure`、`run_gpu` |
| `tools/evox2/experiments/hip-5/r10-qualification/pp-source/report.h` / `report.cpp` | 全行 | `module-census.json` / `result.json`（`pp-a0-result-v1`） / `ops.csv` / `schedules.json` 出力 |
| `tools/evox2/experiments/hip-5/r10-qualification/pp-build/compile-process.json` | `L1` | 既存ビルドコマンド（TheRock 10.0.0 `clang++.exe`、6.008 秒） |
| `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/live/Observe-PpPresence.ps1` | `L76` | `ProcessName -ne 'evox2-pp-a0'` 契約 |
| `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/r1/run_pp.py` | `L46-L62, L420-L428` | `H3N_CORE`（`amdhip64_7.dll` 含む）、`ENV_REQUIRED` / `ENV_ABSENT`、18 引数検証 |
| `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/r1/pp-a0/pp_a0_io.py` | `L205-L297` | `result.json` 厳密キー監査、`numeric` 14 キー、`max_bound_fraction <= 1` 検証 |
| `tools/evox2/experiments/hip-4/direct-dot/hip-fast-tg-direct-dot.patch` | `L1-L120` | `ce6ce3646` 側の TG 直接 dot 実装・guard 参照 |

### 2.4 参照済み運用規則・先行報告書

- `AGENTS.md`（ワークスペースおよび `rules-main`）
- `docs/evox2/automation/{AGENT-RULES,EVOX2-ENVIRONMENT,RUNBOOK,KNOWN-ISSUES,BENCHMARK-RULES}.md`
- `docs/evox2/{ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210,STATUS,ROADMAP}.md`
- `tools/evox2/experiments/hip-5/r10-qualification/HIP-5C-2B-REPORT.md`
- `tools/evox2/experiments/hip-5/r10-qualification/handover/HIP-5C-2B-HANDOVER-HIP-5C-2C.md`
- `tools/evox2/experiments/hip-5/pp-optimization-2a/{REPORT,CODE-PATHS,OPTIMIZATION-CANDIDATES}.md`
- `tools/evox2/experiments/hip-5/static-pp/HIP-5A-REPORT.md`
