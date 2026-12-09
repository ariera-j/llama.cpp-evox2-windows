# R11B / R11C 引き継ぎ・Windows ビルドおよび静的検査計画

## 1. 後続工程への役割分担

- **R11A（本工程・完了）**: オフラインでの C++ 内部採取実装、監督側内部証跡監査・legacy 分離実装、オフライン検証（C++ 9件・内部証跡 43件・legacy 17件・recovery 15件・既存監督回帰）。
- **R11B（次工程）**: SSH 切断対策（`RECOVERY-DESIGN` の 1件差 `cut_recovery_continues` 対応）。**今回の R11A 内部証跡検証・`module_evidence_mode` 分離・`PinnedFileGuard`・`census-audit.json` 保全を維持すること**。
- **R11C（後続 Windows 実機工程）**: 新規隔離 stage での R9 後継 PP-A0 EXE ビルド、静的検査、無害 Windows worker による `K32EnumProcessModules` / QPC / `PinnedFileGuard` 互換性確認、実機 CRT/UCRT/OpenMP pin 確定、個別承認後の単発 `small-2-valid` 検証。

## 2. R9 後継 EXE の Windows ビルド計画（未実施・新規隔離 stage）

既存の R9 固定 EXE (`C:\llama-build\automation\d53r9c\runtime\evox2-pp-a0.exe`, SHA-256 `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758`) は変更・上書き禁止。

### 継承する固定条件（R9 `PP-A0-BUILD-MANIFEST.json` / `build.ps1` より）

- 新規隔離 stage 例: `C:\llama-build\automation\d53r11c\`（未使用ディレクトリ）
- ツールチェーン:
  - VS2022 Build Tools x64 (`VsDevCmd.bat -arch=x64 -host_arch=x64 -no_logo`), MSVC `14.44.35207`, Windows SDK `10.0.26100.0`
  - コンパイラ: `C:\TheRock\build\.venv\Lib\site-packages\_rocm_sdk_devel\lib\llvm\bin\clang++.exe` (`23.0.0git`)
  - リンカ: `lld-link.exe`
  - 静的検査: `dumpbin.exe` (`MSVC 14.44.35207`)
- コンパイルフラグ（R9 完全継承）:
  `--target=x86_64-pc-windows-msvc -std=c++17 -O2 -DNDEBUG -DGGML_SHARED -DPP_A0_WINDOWS_GPU -fms-runtime-lib=dll -ffp-contract=off`
- ソース一式: 本レビュー ZIP の `pp-source/`（R9 からの差分は `gpu.cpp`, `report.h`, `report.cpp` のみ）
- ABI ヘッダ 3 件 (`ggml.h`, `ggml-backend.h`, `ggml-alloc.h`)・import lib 2 件 (`ggml.lib`, `ggml-base.lib`)・`bcrypt.lib`・runtime 261 件 (`h3n-expected-runtime.tsv`): R9 と同一 SHA-256 を検証して継承。
- **ABI 検査の注意**: R8 で異常メモリ消費候補となった PowerShell ABI 正規表現反復処理は**再使用しない**。R9 と同様に既存の `static-b5-audit.json`（SHA-256 `dc2aceb001c8ae3571b485db543f44c502530a4b1336eae7cf8453c8e8c32e58`）を固定入力一致の範囲で再利用する。

### 静的検査チェック項目（ビルド後・起動前）

1. `-###` dry-run でターゲット・`msvcrt`・SDK `10.0.26100.0`・ライブラリ・出力先を確認し、EXE 未生成を確認。
2. `dumpbin /headers`: PE32+ (`8664 machine (x64)`, `20B magic`) を確認。
3. `dumpbin /imports` および `/dependents`:
   - `ggml.dll`, `ggml-base.dll`, `bcrypt.dll`, CRT (`VCRUNTIME140.dll`, `MSVCP140.dll`, `api-ms-win-crt-*`) の import を確認。
   - **新規追加 API**: `KERNEL32.dll` から `K32EnumProcessModules`, `GetModuleFileNameW`, `GetCurrentProcessId`, `GetProcessTimes`, `QueryPerformanceCounter`, `QueryPerformanceFrequency`, `WideCharToMultiByte` が解決されること（不要な `PSAPI.dll` 直接依存が増えていないことも確認）。
   - `ggml-hip.dll`, `amdhip64_7.dll`, `hipblas.dll`, `rocblas.dll` への直接 import が引き続き `false` であること。
   - Delay Import Directory が 0 であること。
4. 新規ビルド EXE のサイズ・SHA-256 を新規 `PP-A0-BUILD-MANIFEST.json` に記録。

## 3. Windows 実機で確認すべき項目（無害 worker -> 単発 PP-A0）

1. **無害 x64 Windows worker（GPU/HIP なし）**:
   - `K32EnumProcessModules` 2回列挙＋`GetModuleFileNameW`＋`WideCharToMultiByte(WC_ERR_INVALID_CHARS)` の実動作と処理時間。
   - QPC 4境界 `validate < begin <= end < teardown` が Windows 10 MHz QPC 下で安定成立すること。
   - `PinnedFileGuard` の `CreateFileW(..., GENERIC_READ, FILE_SHARE_READ, ...)` 保持中に Windows loader が EXE / DLL を正常ロードできること、`GetFileInformationByHandle` / `GetFinalPathNameByHandleW` が正常動作すること。
   - 短命即時退出・sidecar 欠測・未 rename `.tmp` での HOLD と lock 保全。
2. **実機 CRT / UCRT 実ホスト / OpenMP の pin 確定**:
   - 承認済み `proposed_runtime_env` 下で解決される `msvcp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`, `ucrtbase.dll`（実ホスト確認）, `libomp140.x86_64.dll` の正規絶対パス・由来・バージョン・サイズ・SHA-256 を実測採取。
3. **個別承認後の単発 `small-2-valid`（R11B 完了後・未処置イベント処置後）**:
   - 確定した新 EXE SHA-256 と閉包 pin で新規 capsule/config を作成・承認。
   - `module-census.json` / `census-audit.json` / `result.json` / `ops.csv` / `outcome.json` の整合、数値結果、回復3点、GPU host 終了監査を確認。
   - 後続で R9 と性能・capture コスト・回復開始時刻を比較。
