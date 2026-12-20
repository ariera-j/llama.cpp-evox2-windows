# HIP-5C-2C-E2C-2-R1D-R1 報告書（Final minimal correction and benchmark readiness）

## 1. 概要と基準ハッシュ

- **参照リポジトリ `rules-main` HEAD**: `55fa94f8b979fbf9f1e9c4fa95ef55733f2018e7`（期待値一致）
- **入力 R1C ZIP**: `/srv/evox2-handover/HIP-5C-2C-E2C-2-R1C-20261220.zip`
  - SHA-256: `e57f5df4d69df7222a2894a6a158d0af72bbf696a4391e66a2de983c5c062f66`（一致）
- **入力 R1D ZIP**: `/srv/evox2-handover/HIP-5C-2C-E2C-2-R1D-20261220.zip`
  - SHA-256: `b9f3755ece4aac669dd4d957e6bb1b0d1b224aed6f7ef15bf084c58f28938d9e`（一致）
- **実運用ディレクトリ（未変更）**: `C:\llama-build\automation\e2c2-20261220`
  - R1B `Invoke-Attended.ps1`: `6329632921a284ba887c3601f94d0f58c84ae4e2c4b8dc1d30a272153be71ac1`（一致）
  - `Read-PpEventDelta.ps1`: `afe2b1268b0c29cfe943ef7e0e8f34920a0ed0dacf7b9f76bc3fb88907ab472d`（一致）
  - `runs\e2c2-b05-off-001\result.json`: `e81ac7c8375c82a429396107f5d4e86a4ba691f0fdf2f613621b71c66d514883`（保全）
- **R1D 隔離ステージ（未変更保全）**: `C:\llama-build\automation\e2c2-20261220-r1d-stage`
  - R1D `Invoke-Attended.ps1`: `6e51f3d0d7506e9ee2f3eee32df04f575e8a0cc934948da25643dc1cb8a665d4`（一致）
- **R1D-R1 新規隔離ステージ**: `C:\llama-build\automation\e2c2-20261220-r1d-r1-stage`
  - R1D-R1 `Invoke-Attended.ps1`: `f4082d7ed8c4ec563353a4fdf86fa42362309520dbe12a273e374315406a45e1`
  - `Test-R1DR1MonitorRace.ps1`: `0fc87f8d39b9829df1dc032b77b0bf3faa934bc251c404f5b6ecf3d426c459ca`

## 2. Phase A — 実機状態・残留プロセス・WER 39件の確認

### A1. 残留プロセスと実機状態

詳細は [residual-process-check.md](residual-process-check.md) を参照。

- Boot (`Kernel-General 12`): RecordID `78479`, `StartTime = 2026-12-20T03:04:12.5000000Z`（`2026-12-20 12:04:12.500 JST`）
- メモリ (`GlobalMemoryStatusEx`): 空き物理 RAM **`25.102 GiB`** / 31.647 GiB（load 20%）、空きコミット **`118.559 GiB`** / 127.647 GiB
- 観測された対象名プロセス 6 件:
  - `pid 5464 (cmd.exe)` / `pid 3440 (powershell.exe)`: 今回の SSH 読み取りコマンド自身（開始 `2026-12-20T09:21:53Z`）
  - `pid 17964 (cmd.exe)` / `pid 2552, 4896, 9560 (powershell.exe)`: `start_utc=null`, `path=null`（別セッション所有で `evox2-runner` から詳細不可視。R1D 残留と断定不可のため終了せず報告）
  - `llama-cli` / `llama-server` / `adlx` / `python`: **0 件**
- CIM `Win32_Process` クエリは既知制約（`KNOWN-ISSUES.md`）どおり 5 秒タイムアウト。
- P-MODE / LUID: 本 Phase A は非 GPU・軽量読み取り専用確認のため `\Evox2\PModeProbe` タスクは未起動（B05 ON 開始前に `Test-AttendedInputs.ps1` / 有人 preflight で再確認必須）。

### A2. WER 39件および追加イベント個別照合

カーソル差分（`System > 78667` / `Application > 53398`、取得時刻 `2026-12-20T09:21:58Z`）:

- `System`: `78667 -> 78667`（**差分 0 件**）
- `Application`: `53398 -> 53443`（**45 件**）
  - `Microsoft-Windows-Security-SPP 16394/16384`: **6 件**（`53399, 53400` および R1D 後の `53440, 53441, 53442, 53443` — すべて既知定常イベント）
  - `Windows Error Reporting 1001`: **39 件**（`53401–53439`, 発生時刻 `2026-12-20 17:37:28.867–17:37:29.524 JST` の 0.657 秒バースト）

`rules-main/tools/evox2/experiments/hip-5/r10-qualification/evidence/r11d-2-r2e/wer-historical-match.json`（前 boot `Application 47400–47438`, `2026-12-07`）と **XML 生値ベースで 39 件すべてを個別照合**した結果（[wer-39-comparison.tsv](wer-39-comparison.tsv) / [wer-39-comparison.json](wer-39-comparison.json)）:

- **既知障害報告の再掲（`ReportId`・`StorePath`・`EventName`・`P1` 完全一致）**: **39 / 39 件**（一意 `ReportId` 39 件）
  - `LiveKernelEvent`: 33 件
  - `BlueScreen`: 5 件（`133`×2, `19c`×1, `d1`×2）
  - `AppTermFailureEvent`: 1 件（`53402`, `prior_record=47401`）
- **新規障害**: **0 件**
- **同一性確認不能**: **0 件**（ただし `evox2-runner` 権限制約により `Report.wer` 本体の再読取り・原発生 FILETIME 再取得は未実施。過去レビュー済み XML 識別子一致と区別して記録）
- **R1D テストおよび GPU 障害との関連**: 全 39 件は `17:37:28–29 JST` に一括記録されており、R1D 編集・テスト（`17:45–17:59 JST`）より前の過去レポート再掲バーストであり、R1D テスト起因・新規 GPU 障害のいずれでもない。

イベント削除・分類緩和・カーソル無断更新はいずれも未実施。

## 3. Phase B — R1D の最小修正（`Invoke-Attended.ps1` のみ）

差分: [Invoke-Attended.r1d-r1.diff](Invoke-Attended.r1d-r1.diff)（R1D からの変更のみ）。

1. **猶予待機後の安全条件再確認（B1）**:
   - 補助関数 `Get-MonitorEndedNames` および `Get-ChildExitCodeState` を追加。
   - 最大 50 ms の猶予待機後、**CLI 終了有無にかかわらず** ADLX/RAM/Resource の終了状態・終了コード、STOP latch、deadline（`ElapsedMs + Ceiling(graceElapsedMs) >= OwnerDeadlineMs`）、`Child.StopLatched`、複数監視終了、CLI 終了状態・終了コードをすべて再確認。
   - 猶予中に安全違反が発生した場合は、CLI が正常終了（0）していても `grace_resolved_normal_exit = $false`・`hold_required = $true` とし、優先順位（`operator_stop_latch` > `owner_deadline_reached` > 既存 `Child.StopReason` / `child_stop_latched` > `monitor_ended` > `cli_abnormal_exit`）に従って停止理由を保持。
   - **テスト時に検出・修正した PS 5.1 不具合**: `Get-MonitorEndedNames` が要素 1 件の配列を返すと PowerShell 5.1 がスカラー文字列 `"resource"` にアンロールし、`$ended[0]` が `'r'` になる問題を発見。呼び出し側を `@(Get-MonitorEndedNames -Snapshot ...)` に修正し解消。
2. **停止判断証跡の保全・猶予の繰り返し防止（B2）**:
   - `$graceUsedOnce` と `-DisableGrace:$graceUsedOnce` により、猶予待機は 1 run あたり最大 1 回・50 ms 以下に厳密制限。
   - `$firstStopDecisionLatched` により、初回停止判断の `monitor_exit_snapshot` / `cli_exit_recheck` / `stop_trigger_producers` / `stop_reason` / `stop_detail` / `stop_decision_utc` が後続ループで上書きされないよう保全。
   - 正常終了競合の解消証跡は `grace_resolution_evidence` に分離し、安全停止証跡と混同しない。
   - `finally` で `$record.stop_reason` / `stop_detail` / `stop_decision_utc` / `stop_decision_qpc` / `exit_observed_qpc` / `job_terminate_issued_qpc` の既存値を上書きせず補完。猶予中に CLI が終了して `$child.StopReason` が空でも `$firstStopReason` で HOLD を保証。
3. **テストコードの誤判定修正（B3）**:
   - `Test-R1DR1MonitorRace.ps1` の `R1B-PC-*` を存在しない `.ok` / `.static_only` 参照から、実際の Plan/Check 出力スキーマ（`utc`, `case`, `candidate`, `build_manifest_sha256`, `runtime_hashes_ok=274`, `external_hashes_ok=23`, `tool_hashes_ok=132`, `models`, `fixed_input`）および終了コード 0 の厳密検証へ修正。
4. **変更禁止範囲の遵守（B4）**:
   - `Read-PpEventDelta.ps1`（SHA-256 `afe2b126...` 不変）、SPP 分類条件、イベントカーソル処理、`Reserve-AttendedRunDirectory`、固定ケース定義、モデル/引数、監視ツール本体、閾値、deadline、回復判定、最終判定条件、ログ表示はいずれも無変更。

## 4. Phase C — 非 GPU 回帰テスト結果（Windows PowerShell 5.1）

結果原本: [r1d-r1-test-results.json](r1d-r1-test-results.json) / 停止遅延詳細: [stop-latency-summary.md](stop-latency-summary.md)

**合計: `TOTAL=34 PASS=34 FAIL=0`**

- 静的検証（`S1–S3`）: **3/3 PASS**（UTF-8 BOM、PS 5.1 AST エラー 0、`$input` 不使用）
- R1D 既存回帰（`T01–T13`）: **13/13 PASS**
- R1D-R1 追加故障注入（`G01–G12`）: **12/12 PASS**（猶予中の STOP、deadline、`Child.StopLatched`、ADLX 終了、RAM 終了、複数監視終了、null/取得失敗、CLI 異常終了、証跡非上書き、`-DisableGrace` 非繰り返し）
- 実プロセス確認（`T14`, `Evox2LocalSafetyChild` + ダミー子）: **PASS**（全回 `residual_pids = []`、`job_query_ok = true`、`terminate_ok = true`）
- R1B 回帰:
  - `R1B-1`（RunId 連番採番）: **PASS**
  - `R1B-2`（`Read-PpEventDelta.ps1` ハッシュ不変・WER 39 件を `all_benign_or_empty=false` として拒否＝安全 HOLD 動作）: **PASS**
  - `R1B-PC-b05-off` / `R1B-PC-b05-on`（実際の Plan/Check スキーマ + exit 0）: **2/2 PASS**
  - `R1B-PC-NOCONSUME`（Plan/Check が `runs\` を作成・消費しない）: **PASS**

## 5. Phase D — B05 OFF 保全と B05 ON 再開可否

詳細は [B05-ON-READINESS-CHECKLIST.md](B05-ON-READINESS-CHECKLIST.md) を参照。

- **B05 OFF**（`runs\e2c2-b05-off-001`）: 元 `result.json`（`HOLD`、SHA-256 `e81ac7c8...`）と全ログを無変更保全。操作者レビューによる条件付き採用候補。
- **B05 ON**:
  - **案 A（推奨）**: 本 R1D-R1 `Invoke-Attended.ps1`（`f4082d7e...`）を操作者承認・バックアップ後に反映し、確認済みカーソル（`ReviewedSystem=78667`, `ReviewedApplication=53443`）および `ai` セッション preflight（P-MODE / LUID / 残留確認）を済ませてから再開可能。
  - **案 B（代替）**: 既存 R1B（`63296329...`）のまま継続も可能だが、`monitor_ended` による不要な HOLD が再発する可能性が残る。

## 6. 禁止事項遵守

GPU 計測・モデルロード・推論・ビルド・`w74` 変更・実運用ディレクトリへの反映・既存ログ/HOLD 変更・安全条件/イベント判定の緩和・無断プロセス終了・GitHub push・権限/AGENTS.md 変更はいずれも **未実施**。
