# HIP-5B-3B-R11A 報告書：PP-A0 内部DLL採取の限定実装とオフライン検証

## 1. 判定

- **判定: R11A PASS（オフライン限定実装・検証完了）**
- 本判定は Linux コントローラ上でのオフライン実装・検証に対するものであり、Windows 実機適格化 PASS、R4 HOLD 解消、または HIP-5C 開始許可ではない。

## 2. 固定入力の照合結果

| 固定入力 | 期待値 | 実測値 | 結果 |
| --- | --- | --- | --- |
| `rules-main` HEAD | `a111fd7d32ad23ac30c894899e129a31c4744535` | `a111fd7d32ad23ac30c894899e129a31c4744535` | 一致 |
| `rules-main` Tree | `76b7231717e4db91ef59f39fce01cf3a322cc2ae` | `76b7231717e4db91ef59f39fce01cf3a322cc2ae` | 一致 |
| `HIP-5B-3-R11-SAVE-REVIEW-20261208.zip` | `e2aadf719ca844d2d93a59bba6cccadeee332a0576ed438cff8b7c2a706f477b` (10,009 B, 0640, `evox2-handover`) | 同値 (10,009 B, 0640, `evox2-handover`) | 一致 |
| `HIP-5B-3B-R10B-R4-INTERNAL-CENSUS-DESIGN-20261208.zip` | `87d571771f384f954feb7078c92562541b8e9cc7f2a663c64527a9d9d002ee13` | 同値 (8,288 B, 0640, `evox2-handover`) | 一致 |
| `HIP-5B-3B-R10B-R4-DLL-DESIGN-20261208.zip` | `bfde6f25cb76da78fc36fcbbaee2cd31116f8f6539ffe7a16ae11f9b80307946` | 同値 (11,855 B, 0640, `evox2-handover`) | 一致 |
| `HIP-5B-3B-R10B-R4-RECOVERY-DESIGN-20261208.zip` | `eb12d36fab450bb286a177a68a69ef21961d7af42c01ac328dd3b373e1428512` | 同値 (16,486 B, 0640, `evox2-handover`) | 一致 |

R9 固定 EXE (`C:\llama-build\automation\d53r9c\runtime\evox2-pp-a0.exe`, SHA-256 `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758`, 147,456 B) は未起動・無変更。新規作業領域 `work/hip-5b-3b-r11a-20261209/` を使用し、`rules-main` は変更していない。

## 3. 変更ファイルと実装内容

変更対象は最小限の **5 ファイルのみ**（`supervisor.py`, `adapters.py`, `Observe-PpPresence.ps1`, `Read-PpGpuHost.ps1`, `PModeTaskObservation.ps1`, `fixture.*`, `main.cpp`, `pp_a0_io.py` は無変更）。

| ファイル | 由来 | 変更内容 |
| --- | --- | --- |
| `pp-source/report.h` | R9 `r9-stage/pp-source/report.h` | `module_census` 構造体・設計上限（512 module / 32,768 UTF-16 / 256 KiB / 2-pass）・`validate_module_census` / `serialize_module_census` / `write_module_census` 宣言を追加 |
| `pp-source/report.cpp` | R9 `r9-stage/pp-source/report.cpp` | UTF-8 検証＋UTF-16 単位カウント・厳密 JSON エスケープ・QPC 順序検証・256 KiB 上限検査・`.tmp` からの排他的 rename 保存を実装。既存 `write_report()` と `result.json` / `ops.csv` schema・`files_ms` は無変更 |
| `pp-source/gpu.cpp` | R9 `r9-stage/pp-source/gpu.cpp` | `PSAPI_VERSION=2` / `K32EnumProcessModules` 2回列挙（ハンドル集合一致確認・合成なし）・`GetModuleFileNameW` 再利用バッファ・`WideCharToMultiByte(WC_ERR_INVALID_CHARS)`・`QueryPerformanceCounter` / `QueryPerformanceFrequency`・`validate`/`backend_teardown` マーカーへの `qpc=` 付与・RAII 解放後の sidecar 先行確定を実装 |
| `candidate-source/r1/run_pp.py` | R4 `candidate-source/r1/run_pp.py` | `module_evidence_mode` (`internal-census-v1` / `legacy-external-v1`)・`module_closure` 検証・`PinnedFileGuard`（reparse/symlink 拒否・読取り専用ハンドル保持・終了時 file identity 再照合）・`PHASE` の任意 `qpc=` 解析・`audit_internal_census` / `audit_worker_detailed`（`evidence_fail` / `numeric_fail` / `monitor_fail` 区分・`census-audit.json` 保全）を実装 |
| `candidate-source/live/connect.py` | R4 `candidate-source/live/connect.py` | 承認済み `internal-census-v1` に限り外部 `modules` observer 起動・50 ms 要求・外部 `image_evidence` 待ちを除外。`internal-census-v1` での外部 `image_evidence` 混在および legacy 自動フォールバックを禁止。`run_connection()` で `outcome.json` の `internal_census_verified == true` と `census_sha256` を接続 PASS の必須条件に追加。legacy 経路は `legacy_module_observer_explicitly_approved == true` 明示時のみ許可 |

## 4. 内部採取位置・既存タイマー境界

- `gpu.cpp::measure()` において、`validate` マーカー直前に `validate_qpc` を取得し、検証 replay（timing 時）・readback・CPU 照合・`out.reference_ms = ms(ref)` 確定の直後に `capture_module_census(validate_qpc)` を 1 回だけ実行する。
- 採取直後に `teardown_qpc` を取得し、`validate_module_census(out.census)` で厳密順序を検査した上で `backend_teardown` マーカーを出力し、`return out;` の RAII で GPU 資源（`buffer`, `backend`）を解放する。
- 既存の `ops` wall・`validation_replay_ms`・`readback_ms`・`cpu_reference_ms`・`files_ms` に採取・sidecar 保存時間は混入しない。採取所要時間は sidecar 内の `capture_ms` に独立記録する。
- 成功・数値不一致を問わず到達時に 1 回採取し、GPU 資源解放後の `file_output` フェーズで `write_module_census()` -> `write_report()` -> 終端マーカー (`complete` / `numeric_fail`) の順に確定する。

## 5. 証跡 Schema・Identity・順序保証

詳細は [handover/INTERNAL-CENSUS-SCHEMA.md](handover/INTERNAL-CENSUS-SCHEMA.md) を参照。

- ファイル名: `module-census.json`（テンポラリ `module-census.json.tmp` からの排他 rename。`.tmp` 残留は拒否）
- Schema: `pp-a0-module-census-v1`（厳密キー一致・重複キー拒否・256 KiB 上限・512 module 上限・32,768 UTF-16 上限・`enumeration_passes == 2`）
- Identity: `run_id`, `process_index`, `pid`, `creation_filetime`（10進 uint64 文字列）を R1 元 handle (`owned.identity`)・capsule・`result.json` と照合。
- 順序保証: 同一 worker スレッドの同一 QPC 軸で `validate_qpc < capture_begin_qpc <= capture_end_qpc < teardown_qpc` を要求し、`validate` / `backend_teardown` の stdout マーカー `qpc=<uint64>` と完全一致を検証。境界同 tick やマーカー欠落・不一致は拒否。

## 6. 必須DLL閉包・TOCTOU 対策

詳細は [handover/DLL-CLOSURE-MATRIX.md](handover/DLL-CLOSURE-MATRIX.md) を参照。

- 同一 snapshot で h3n 11 DLL（CORE 6 + 残り 5）と承認済み外部 DLL（MSVC CRT 3 本 + UCRT 実ホスト + OpenMP 1 本）の完備・正規パス一致を要求。複数 snapshot の合成および API-set 名（`api-ms-win-*`, `ext-ms-*`）の実ファイル証跡扱いを禁止。
- `PinnedFileGuard` により、起動前から post-run 監査まで EXE・h3n 11 DLL・外部必須 DLL の symlink/reparse を拒否し、読取り専用ハンドルで file identity と SHA-256 を拘束・終了時再照合する。
- Windows 実機での CRT/UCRT/OpenMP 実ファイル pin および `FILE_SHARE_READ` 保持と Windows loader の互換性は未確認であり、未確定 pin の capsule は `approved()` で起動前に拒否される。

## 7. 監督側の採否判定と Legacy の扱い

- `internal-census-v1` では、worker 終了＋stdout drain＋回復3点完了後の R1 正式監査 (`audit_worker_detailed`) で sidecar を厳密検証し、`census-audit.json` と `outcome.json` に結果・SHA-256・失敗分類 (`evidence_fail` / `numeric_fail` / `monitor_fail`) を保全する。
- `connect.py` は `outcome.json` の `internal_census_verified == true`・有効 `census_sha256`・`audit_failure_class == null`・observer 終了監査成立・lock 整合をすべて確認するまで接続 PASS を確定しない。
- `internal-census-v1` での外部 `image_evidence` 送信や欠落時の legacy 自動フォールバックは禁止。legacy 経路は `legacy_module_observer_explicitly_approved == true` の明示がない限り `WindowsSources` 起動時に拒否される。

## 8. 既存 17 件・15 件との試験対応

- **DLL-DESIGN 17 件（legacy 回帰）**: 既存 `test_census.py` を変更後 `candidate-source` に対してそのまま実行し、**17/17 現行ベースライン一致（baseline_errors 0、既存設計差 9 件維持）**を確認。legacy を新方式 PASS と誤記していない。
- **DLL-DESIGN 17 件 -> 内部証跡対応（`test_internal_census.py`）**: 17 件すべてを新内部証跡経路に対応付け、**17/17 期待一致**を確認。旧外部方式の応答順競合 2 件 (`queued_reply_overtaken_by_exit`, `reply_delivered_after_exit`) は、内部方式で終端マーカー前に sidecar を確定し退出後監査する構造により競合自体が解消されることを確認。
- **RECOVERY-DESIGN 15 件（回帰）**: 既存 `test_recovery.py` を変更後 `candidate-source` に対してそのまま実行し、**15/15 現行ベースライン一致（baseline_errors 0）**を確認。SSH 切断対策未実装による既知の 1 件差 (`cut_with_three_available_points`) は R11B 対象としてそのまま維持。
- **既存監督・接続ユニット試験回帰**: `test_supervisor`, `test_recovery_r1`, `test_live`, `test_closure_lock` の **41/41 PASS** を確認。

## 9. 新規試験と結果

| 試験スイート | 件数 | 結果 | ログ |
| --- | --- | --- | --- |
| C++ オフライン単体試験 (`test_cpp_census.cpp`, `g++ -std=c++17 -O2 -Wall -Wextra -Werror`) | 9 件 | **9/9 PASS** | `tests/cpp_census.log` |
| 内部証跡検証試験 (`test_internal_census.py`: DLL-DESIGN 17件対応 + 追加 26 件) | 43 件 | **43/43 PASS** | `tests/internal_census.jsonl` |
| 回帰スイート (`run_regressions.py`: Legacy DLL 17件 / Recovery 15件 / 既存監督 41件) | 73 件 | **全スイート PASS** | `tests/regressions.log` |

追加 26 件には JSON 破損・重複キー・未知項目・256 KiB 超過・512 module 超過・32,768 文字長超過・QPC 周波数 0・uint64 精度 (>2^53)・マーカー不一致・`enumeration_passes != 2`・API-set 名拒否・同名別パス拒否・`\\?\` alias 拒否・symlink/reparse 拒否・TOCTOU 置換検出・数値 FAIL 時の census 保全・`internal`/`legacy` 混在拒否・`internal_census_verified` 未成立時の接続 HOLD＋lock 保全を含む。

## 10. Windows 実機未検証事項

- Windows SDK `10.0.26100.0` / AMD Clang `23.0.0git` / `lld-link` による `gpu.cpp` 実コンパイル・リンク・`dumpbin` 静的検査。
- 実 Windows 上での `K32EnumProcessModules` 2回列挙・`GetModuleFileNameW`・`WideCharToMultiByte(WC_ERR_INVALID_CHARS)`・10 MHz QPC 4境界の実動作と所要時間。
- `PinnedFileGuard` の `CreateFileW(..., GENERIC_READ, FILE_SHARE_READ, ...)` 保持と Windows loader (`CreateProcess` / `LoadLibrary` / `ggml_backend_load`) の互換性。
- EVO-X2 実機における MSVC CRT (3本)・UCRT 実ホスト・OpenMP (`libomp140.x86_64.dll`) の実解決パス・由来・バージョン・サイズ・SHA-256。
- `small-2-valid` 実実行時の遅延 import（`SHELL32.dll`, `ole32.dll` 等）および R9 固定 EXE との性能比較。

## 11. R11B 引き継ぎ事項

- 本レビュー ZIP 内の `candidate-source/`（R4 差分 `diffs/candidate-source-r4-to-r11a.diff`）を基準として R11B（SSH 切断対策）を実装する。
- R11B では `module_evidence_mode` 分離・`audit_internal_census`・`PinnedFileGuard`・`census-audit.json` 保全・`outcome.json` の `internal_census_verified` ゲートを維持すること。
- 実機起動可能な承認済み capsule / config は本工程では作成していない（R11C の Windows ビルド・pin 確定後に作成）。

## 12. Windows ビルド・静的検査計画

詳細は [handover/WINDOWS-BUILD-AND-STATIC-PLAN.md](handover/WINDOWS-BUILD-AND-STATIC-PLAN.md) を参照。新規隔離 stage を使用し、R9 のツールチェーン・コンパイル条件・ABI 根拠 (`static-b5-audit.json`)・runtime 261 件を継承し、R8 の PowerShell ABI 正規表現処理は再使用しない。

## 13. 実施しなかった作業

- EVO-X2 への SSH / SCP、Windows 実機操作、GPU probe / PP-A0 起動、Windows EXE ビルド、性能計測。
- 既存 R9 成果物の上書き、SSH 切断対策（R11B 対象）の実装、汎用監視基盤の追加開発。
- P-MODE 経路・GPU 観測閾値の変更、安全条件緩和、Windows 設定・権限変更、製品統合、GitHub push、承認済み実機 capsule の作成。
- R11B の自動開始。
