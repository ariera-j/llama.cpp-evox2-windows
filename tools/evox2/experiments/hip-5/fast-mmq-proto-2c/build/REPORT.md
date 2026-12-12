# HIP-5C-2C-B-2：FAST MMQ 試作の Windows ビルド・静的適格化 報告書

- **判定**: **Windows ビルド（診断版・通常試作版）および実行前静的検査・runtime 閉包配置 PASS**
- **実施範囲**: Phase A〜F（実機状態確認、新規隔離配置、ツールチェーン照合・dry run、診断版→通常版の個別コンパイル／リンク、dumpbin・埋込 `gfx1151` ISA 検査、runtime 262 ファイル配置と閉包照合）
- **未実施（制約順守）**: `evox2-pp-a0.exe` の起動なし、GPU probe・GPU 数値検証なし、正式 A/B 計測なし、数値契約の運用者承認・適用なし、GitHub commit/push なし、既存 baseline・DLL・製品・監督コード・旧 HOLD の変更なし。

---

## 1. 固定入力の照合結果

| 項目 | 確認値 | 照合 |
|---|---|---|
| `rules-main` HEAD | `1918224594fa7478199f06d6bbf11ab48f117905` | 一致 |
| `rules-main` Tree | `ed18ba32768c62c119537a7c6f70d50dc15ef5bd` | 一致 |
| 設計 ZIP (`HIP-5C-2C-A-REVIEW-20261212.zip`) | `9f5a37fed800317add8e1459ef1ef8eb12c875f611f6aab89c48c41b81b8aaf9` | 一致 |
| 設計レビュー ZIP (`HIP-5C-2C-A-OPUS-REVIEW-20261212.zip`) | `5746887d1efbfd0000c30566df7cc3474e834e4c3db98f2f915762ca0f232dd5` | 一致 |
| 実装 ZIP (`HIP-5C-2C-B-1-REVIEW-20261212.zip`) | `871dfe978a1b1cb00d1547b423669bf4870472a4a74dcb8fa2216d5fb0adfd85` | 一致（内部 `SHA256SUMS` 30/30 一致） |
| 既存 baseline EXE (`C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`) | `162,304 B` / `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5` | 作業前後とも一致（無変更） |

---

## 2. Phase A：実機状態の観測結果（履歴ではなく最新実測値）

観測時刻: `2026-12-12T03:45:21.2055405Z`（`phase-ac-check.json`）

- **OS**: `CurrentBuild=26300`, `UBR=10253`, `DisplayVersion=26H2`（レジストリ `ProductName` は既知仕様により `Windows 10 Pro`）
- **Boot / イベントカーソル**:
  - `Kernel-General` ID 12: RecordID `75002`（`2026-12-12T01:58:17.9423523Z`）
  - System 最新 RecordID: `75225`（`2026-12-12T03:00:00.0776643Z`）
  - Application 最新 RecordID: `49415`（`2026-12-12T03:37:43.4338971Z`）
- **再起動待ち・競合プロセス**:
  - `CBS_RebootPending=false`, `WU_RebootRequired=false`, `PendingFileRename=true`（Windows 一時ファイルリネーム保留を観測）
  - 競合・更新プロセス（`clang`, `lld-link`, `cl`, `link`, `ninja`, `cmake`, `evox2-pp-a0`, `llama-*`, `TiWorker`, `TrustedInstaller`, `msiexec`, `wuauclt`, `UsoClient`, `MoUsoCoreWorker`, `python`）: **0 件**
- **メモリ**: 物理総量 `33,981,009,920 B`（31.65 GiB、UMA 96 GB 構成と整合）、空き物理 `27,348,910,080 B`（25.47 GiB）、コミット使用 `8,502,255,616 B`（7.92 GiB）
- **リモート clone**: `C:\llama-build\automation\llama.cpp-evox2-windows`（branch `codex/b12651-rocmfp4-hip2-20261128`, HEAD `a8b8a6ffd4e74f50de9d9d9a1704c47f38c3f959`, `git status --porcelain` 0 件、読み取りのみ）
- **注意**: CPU ビルド工程の安全条件は充足。後続 GPU 正式計測に必要な B3-2 再適格化、正式 EventAudit（System `74533` / Application `48988` 以降の未監査差分全体）、P-MODE 鮮度確認は次工程（B-3）へ引き継ぐ。

---

## 3. Phase B：新規隔離配置と転送前後ハッシュ照合

両ルートとも配置前に存在しないことを確認したうえで、B-1 展開物から `pp-source/`（11 ファイル）、`MANIFEST.json`、`SHA256SUMS` の計 13 ファイルを ZIP 化し（`b1-stage-payload.zip`, `44,088 B`, SHA-256 `43797a341250c158e903c79301be8cb3a0708264422af32c3095396a10b8b109`）、LF/CRLF 変換なしで EVO-X2 へ転送・展開した（`phase-b-transfer-verify.json`）。

| 種別 | 隔離ルート | 転送・展開ファイル数 | サイズ・SHA-256 一致 |
|---|---|---:|---|
| 診断版 (`PP_A0_MMQ_DIAG=1`) | `C:\llama-build\automation\d53c2cbd` | 13 / 13 | 全件一致 |
| 通常試作版 (`PP_A0_MMQ_DIAG` なし) | `C:\llama-build\automation\d53c2cb` | 13 / 13 | 全件一致 |

---

## 4. Phase C：ビルド前確認（ツールチェーン・SDK・dry run）

- **VS2022 x64**: `VsDevCmd.bat -arch=x64 -host_arch=x64 -no_logo` により `VSCMD_VER=17.14.41`, `VCToolsVersion=14.44.35207`, `WindowsSDKVersion=10.0.26100.0\` を確認。
- **TheRock 10.0.0 SDK**:
  - `rocm-sdk version` = `10.0.0`、`rocm-sdk path --root` = `C:\TheRock\build\.venv\Lib\site-packages\_rocm_sdk_devel`（`phase-c2-sdk-check.json`）。
  - 補足事実: `site-packages` 全体再帰検索では `_rocm_sdk_core` と `_rocm_sdk_devel` の双方に `amdhip64.lib` と `hip\hip_runtime.h` が存在するが、両者はバイト単位・SHA-256 完全一致であり、`rocm-sdk path --root`（`_rocm_sdk_devel`）配下では各 1 件に一意特定される。
  - `amdhip64.lib`: `C:\TheRock\build\.venv\Lib\site-packages\_rocm_sdk_devel\lib\amdhip64.lib`（`167,150 B`, SHA-256 `1776377bb0aa4455ab9f8dbdc7967eab93cc23a4b31e95b08fb6777d140d39a4`）。`dumpbin /headers`・`/exports` で `Machine: 8664 (x64)`、参照 DLL `amdhip64_7.dll` のみ、必要 HIP API 17/17 の存在を確認。
  - `hip/hip_runtime.h`: `1,870 B`, SHA-256 `d8f2980c757faef2045c58d36774a1af26a93c9de8be5558c616fa9231f01cd2`。
  - Device library bitcode: `_rocm_sdk_devel\lib\llvm\amdgcn\bitcode` に 70 個の `.bc` を確認（`oclc_isa_version_1151.bc`, `oclc_wavefrontsize64_off.bc`, `oclc_unsafe_math_off.bc`, `oclc_finite_only_off.bc` を含む）。
  - `clang++.exe`: `AMD clang version 23.0.0git (8f497e0992fb7513f7f78a6f6b6f1056c375e961)`, SHA-256 `812397316720f03d66425d660f4e861c620125ce3d9c5447035062a442c5ab29`（既存 pin と一致）。
  - 既存 `ggml.lib` / `ggml-base.lib` / `ggml*.h` / `bcrypt.lib` / `lld-link.exe` / `dumpbin.exe`: 全件既存 pin と一致。
- **Dry run (`-###`)**:
  - 初回試行で `link-dryrun` を `hip-compile` 前に実行したため `fast_mmq_proto.obj` 不在により exit 1 となった。実行順を `hip-dryrun` → `hip-compile` → `link-dryrun` → `host-link` へ調整し（演算コード・ビルドフラグ無変更）、全ステップ exit 0 を確認。
  - `hip-dryrun.stderr` で `-triple amdgcn-amd-amdhsa`, `-target-cpu gfx1151`, `-ffp-contract=off`, `oclc_isa_version_1151.bc`, `oclc_wavefrontsize64_off.bc`, `oclc_unsafe_math_off.bc`, `oclc_finite_only_off.bc`, ホスト側 `-D_MT -D_DLL --dependent-lib=msvcrt`（CRT `/MD`）を確認。

---

## 5. Phase D：診断版・通常試作版ビルド結果

`BUILD-WINDOWS.md` の指定引数どおり、共通フラグ（`--target=x86_64-pc-windows-msvc -std=c++17 -O2 -DNDEBUG -fms-runtime-lib=dll -fno-fast-math -ffp-contract=off -DPP_A0_FAST_MMQ_PROTO=1`、HIP TU は `-x hip --offload-arch=gfx1151 -DGGML_USE_HIP -D__HIP_PLATFORM_AMD__ -fhip-fp32-correctly-rounded-divide-sqrt`）で診断版（`-DPP_A0_MMQ_DIAG=1` 追加）を先行ビルドし、成功後に通常版をビルドした。

| 項目 | 診断版 (`d53c2cbd`) | 通常試作版 (`d53c2cb`) |
|---|---|---|
| `hip-compile` 終了コード / 所要時間 / stderr | `0` / `7,558.76 ms` / `0 B`（警告 0） | `0` / `7,351.23 ms` / `0 B`（警告 0） |
| `host-link` 終了コード / 所要時間 / stderr | `0` / `4,988.31 ms` / `6,423 B`（既存 `getenv` 警告のみ） | `0` / `4,987.35 ms` / `6,418 B`（既存 `getenv` 警告のみ） |
| `fast_mmq_proto.obj` | `124,043 B` / `c67cc693e3cf1c4b95825a3761e2d8f8adef39a426bc66bc9caf982e997d53af` | `110,940 B` / `b4cc9f267b241d409f1dd803b30ec6cd3822c1aff99ec71b1388802e9f371ab6` |
| `evox2-pp-a0.exe`（build / runtime 一致） | `224,256 B` / `9c822bd7389140588daa0b17aa3a3cd316e57ebdc5a992b33ffae9be03e2a31a` | `219,648 B` / `3e938a26e97a726e86c7a50d70abfb650ec814df3c6c9adb5bb73e506dffeadd` |

各工程の `argv`, `pid`, `creation_filetime`, CPU 時間, peak working set, stdout/stderr は `diag/logs/`・`normal/logs/` に保全。

---

## 6. Phase E：静的検査結果

### 6.1 PE ヘッダ・依存 DLL・HIP runtime 登録シンボル
- 両 EXE とも **PE32+ x64**（`exe-headers.stdout`）。
- 直接依存 DLL は既存 baseline の 14 DLL に **`amdhip64_7.dll` の 1 件のみが追加**（計 15 DLL、別版 HIP DLL や追加 DLL なし）。
- `amdhip64_7.dll` からのインポート 17 シンボル（両版共通）:
  `__hipPopCallConfiguration`, `__hipPushCallConfiguration`, `__hipRegisterFatBinary`, `__hipRegisterFunction`, `__hipRegisterVar`, `__hipUnregisterFatBinary`, `hipFree`, `hipGetDevice`, `hipGetDevicePropertiesR0600`, `hipGetLastError`, `hipLaunchKernel`, `hipMalloc`, `hipMemcpy`, `hipMemsetAsync`, `hipStreamCreateWithFlags`, `hipStreamDestroy`, `hipStreamSynchronize`。

### 6.2 埋込 `gfx1151` コード・ISA・レジスタ・LDS・spill
EXE 内の `__CLANG_OFFLOAD_BUNDLE__` から `clang-offload-bundler --unbundle --targets=hipv4-amdgcn-amd-amdhsa--gfx1151` で HSACO（`17,936 B`）を抽出し、`llvm-readobj --notes --sections --symbols` および `llvm-objdump --disassemble --mcpu=gfx1151` を実行した。

- `amdhsa.target`: `amdgcn-amd-amdhsa--gfx1151`
- 診断版・通常版のデバイス側逆アセンブリは**命令列完全一致**。

| カーネル | wave | LDS (B) | private/scratch (B) | VGPR | SGPR | VGPR spill | SGPR spill | max_flat_wg |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `fast_mmq_group_ids` | 32 | 4,096 | 0 | 9 | 26 | 0 | 0 | 1,024 |
| `fast_mmq_zero_sentinels` | 32 | 0 | 0 | 5 | 10 | 0 | 0 | 1,024 |
| `fast_mmq_quantize_q8_1` | 32 | 0 | 0 | 16 | 14 | 0 | 0 | 1,024 |
| `fast_mmq_gemm_wmma` | 32 | 24,192 | 16 | 256 | 28 | 3 | 0 | 128 |

- **INT8 WMMA 命令と符号付き operand**: `fast_mmq_gemm_wmma` 内に `v_wmma_i32_16x16x16_iu8` が **32 命令**存在し、**32/32 すべて `neg_lo:[1,1,0] clamp`**（`gfx1151` VOP3P 仕様で `src0`/`src1` 両方の符号付き INT8 指定）。
- **正確丸め FP32 除算**: `fast_mmq_quantize_q8_1` 内の `127.0f / a`（`0x42fe0000`）および `1.0f / inv`（`1.0`）の双方が、`v_div_scale_f32` → `v_rcp_f32_e32` → `v_fma_f32`/`v_fmac_f32_e32` 反復 → `v_div_fmas_f32` → `v_div_fixup_f32` の IEEE-754 正確丸めシーケンスへ展開されていることを確認。
- **`v_perm_b32`**: `fast_mmq_gemm_wmma` 内に 6 命令確認（LUT 展開用）。
- **静的所見（性能・最適化メモ）**: `fast_mmq_gemm_wmma` は `VGPR=256`, `private_segment_fixed_size=16 B`, `vgpr_spill_count=3` を使用（`sgpr_spill_count=0`）。今回は演算コード無変更のまま次工程の計測・評価へ引き継ぐ。

### 6.3 診断有無の分離
- `diag` の `fast_mmq_proto.obj` にのみ `diagnostic bounds`, `diagnostic count`, `diagnostic map`, `Q8 diagnostic` 文字列定数および `std::vector<pp::d4>` 読み戻し関連シンボルが存在し、`normal` には含まれないことを確認（EXE サイズ差 `4,608 B`）。

---

## 7. Phase F：runtime 配置と閉包確認

`pp-source/h3n-expected-runtime.tsv`（261 件）に基づき、既存 `C:\llama-build\automation\d53r11c\runtime` からコピー前後に全件サイズ・SHA-256 を照合して複製し、新規 `evox2-pp-a0.exe` のみを追加した。

- **診断版 runtime**: `C:\llama-build\automation\d53c2cbd\runtime` — 合計 **262 ファイル**（DLL 11、data 250、EXE 1、余分ファイル 0）
- **通常試作版 runtime**: `C:\llama-build\automation\d53c2cb\runtime` — 合計 **262 ファイル**（DLL 11、data 250、EXE 1、余分ファイル 0）
- **`amdhip64_7.dll`**: 既存 261 ファイル閉包内に存在（`16,555,520 B`, SHA-256 `546fb3d6e2d2194a9526fb94ec2fd3aa5b92a48a7595f04efece80162047ef69`、`_rocm_sdk_devel\bin\amdhip64_7.dll` と一致）。
- **外部 5 DLL**: `C:\windows\system32\` 配下の `msvcp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`, `ucrtbase.dll`, `libomp140.x86_64.dll` は既存 pin と完全一致・配置無変更。
- **マニフェスト契約**: `amdhip64.lib` は両版の `PP-A0-BUILD-MANIFEST.json` に記録し、`capsule.build_pins` の厳密 6 キー契約（`exe`, `ggml.lib`, `ggml-base.lib`, `ggml.h`, `ggml-backend.h`, `ggml-alloc.h`）は変更していない。`PP-A0-BUILD-MANIFEST.json` は各 `build\` 配下（`runtime` 外）にも配置済み。

---

## 8. 数値契約の状態と未確認事項

### 数値契約の状態
- B-1 `NUMERIC-CONTRACT.md` の Stage 1 / Stage 2 はソース実装済みだが、**正式実機適用は運用者承認待ち**。本ビルド完了をもって数値契約の採用確定とは扱わない。
- 元 F32 baseline（`d53r11c`）の数値条件は無変更。

### 未確認事項（次工程 B-3 へ引継ぎ）
1. **実機 GPU 実行・数値照合**: `evox2-pp-a0.exe` は未起動のため、実 GPU 上のカーネル起動、CPU/GPU q 値・scale bits 直接照合（診断版）、Stage 1 / Stage 2 数値結果、sticky bit 挙動は未確認。
2. **実行時 DLL census（遅延ロード DLL）**: 本試作は rocBLAS / hipBLASLt 演算を通らないため、静的依存関係と実行時実ロード（`H3N_ALL 11/11`）の挙動差は未確認（次工程で実測確認。強制ロードや監査緩和は禁止）。
3. **実機性能と VGPR spill の影響**: `fast_mmq_gemm_wmma` の `VGPR=256 / vspill=3` による占有率・実測レイテンシへの影響は未計測。
4. **GPU 正式計測前の適格化**: 現 boot (`75002`) での B3-2 再適格化、正式 EventAudit（System `74533` / Application `48988` 以降の全差分）、P-MODE（Performance / Method ID 2）最新確認、LUID 再取得は次工程で実施する。

---

## 9. 実機保全先一覧（ZIP 非収録の大容量ファイル）

| 成果物 | 実機パス | サイズ (B) | SHA-256 |
|---|---|---:|---|
| 診断版 EXE (build / runtime) | `C:\llama-build\automation\d53c2cbd\runtime\evox2-pp-a0.exe` | 224,256 | `9c822bd7389140588daa0b17aa3a3cd316e57ebdc5a992b33ffae9be03e2a31a` |
| 診断版 OBJ | `C:\llama-build\automation\d53c2cbd\build\fast_mmq_proto.obj` | 124,043 | `c67cc693e3cf1c4b95825a3761e2d8f8adef39a426bc66bc9caf982e997d53af` |
| 通常試作版 EXE (build / runtime) | `C:\llama-build\automation\d53c2cb\runtime\evox2-pp-a0.exe` | 219,648 | `3e938a26e97a726e86c7a50d70abfb650ec814df3c6c9adb5bb73e506dffeadd` |
| 通常試作版 OBJ | `C:\llama-build\automation\d53c2cb\build\fast_mmq_proto.obj` | 110,940 | `b4cc9f267b241d409f1dd803b30ec6cd3822c1aff99ec71b1388802e9f371ab6` |
| 既存 baseline EXE（無変更） | `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe` | 162,304 | `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5` |
| 生ログ一式 | `C:\llama-build\_logs\codex\hip5c2cb2-20261212\` | — | テキスト・JSON・TSV 一式は本レビュー ZIP にも収録 |
