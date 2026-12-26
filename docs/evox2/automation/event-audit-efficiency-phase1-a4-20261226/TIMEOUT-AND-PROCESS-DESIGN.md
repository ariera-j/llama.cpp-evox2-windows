# タイムアウト・子プロセス・残留対策設計書（`TIMEOUT-AND-PROCESS-DESIGN.md`）

対象指摘: `FIND-06`（HIGH）, `FIND-07`（HIGH）

---

## 1. A1 の課題と 4 方式の比較評価

A1 では最大 18 回の管理者権限での自己再起動（BITS + DO + 最大 16 PID の CIM）を行い、さらにスクリプト全体時間上限がなく、インプロセス `Get-WinEvent`/`Get-Service` にタイムアウト保護がなかった。A2 では CommandLine 取得（最大 16 回の CIM 子プロセス）を削除した上で、以下の 4 方式を比較した:

| 方式 | 管理者 PS 子起動回数 | ハング保護 | 冷起動負荷 | 評価・採否 |
|---|---:|---|---|---|
| 1. 直接取得のみ | 0 回 | なし（BITS/DO/EventLog/SCM で無期限ハング） | 最小 | **不採用**（安全性不足） |
| 2. ハング候補を 1 隔離子プロセスへ統合 + 全体上限 | **1 回**（+ `w32tm.exe` 1 回） | 全ハング候補を保護（内部は項目別 `try/catch`） | 最小限（冷起動 1 回のみ） | **採用（A2 最小十分構成）** |
| 3. ハング候補を項目ごとに個別隔離 | 4〜6 回（EventLog/SCM/BITS/DO 個別） | 全ハング候補を保護 | 高（PS 5.1 冷起動×4〜6 回） | 不採用（過剰な起動回数・時間増） |
| 4. 全体監視のみで個別隔離なし | 0 回 | 親自身がハングした場合に停止不可 | 最小 | **不採用**（自己停止不能） |

### 採用構成（方式 2）の責務分担
- **親プロセス直接実行（ミリ秒級・Win32/Registry のみ）**:
  - 昇格判定、スクリプト/出力先/親・祖先 ACL & reparse 検査、既存 `.staging` 走査
  - 再起動保留 4 キー読取り（`Read-PendingRebootState`）
  - 更新ワーカー取得（`Read-UpdateWorkers`, プロセス・プロパティ個別 `try/catch`）
  - RAM/commit 参考値（`Win32.GetPerformanceInfo`）
  - 指定 PID 非 CIM 個体照合（`OpenProcess` / `GetProcessTimes` / `QueryFullProcessImageNameW` / `ProcessIdToSessionId` / `OpenProcessToken` / `NtQueryInformationProcess`）
- **隔離子プロセス 1: `system_queries`（管理者 PS 5.1 自己再起動・1 回のみ）**:
  - `Get-WinEvent`（Boot `Kernel-General/12`、`WindowsUpdateClient`、`Time-Service/35,158`、`Kernel-General/1`）
  - `Get-Service`（WU 7 サービス + `W32Time`）
  - `BitsTransfer\Get-BitsTransfer -AllUsers`
  - `DeliveryOptimization\Get-DeliveryOptimizationStatus` + `Get-DeliveryOptimizationPerfSnap`
  - 内部の各取得処理は個別に `try/catch` と `Stopwatch` を持ち、1 項目のエラーで他項目の結果を失わない。タイムアウト時は fail-closed（exit 3 `INCOMPLETE_FAIL_CLOSED`）となるため、1 子プロセスへの統合による安全性の劣化はない。
- **隔離子プロセス 2: `w32tm.exe /query /status`（ネイティブバイナリ・1 回のみ）**:
  - 生バイト取得（`-CaptureRawBytes`）＋ OEM コードページ（CP932）厳密デコード。

---

## 2. 時間上限設計と選定理由

| 予算項目 | 既定値 | 許容範囲 | 選定理由 |
|---|---:|---:|---|
| **全体実行時間上限 (`-OverallTimeoutSeconds`)** | **`30` 秒** | `10`〜`60` 秒 | 既存運用（手動確認の代替）で 30 秒超のハングを許容せず、各子起動前に残余予算を計算して超過起動を防止するため。 |
| **`system_queries` 子プロセス予算 (`-ItemTimeoutSeconds`)** | **`15` 秒** | `5`〜`30` 秒 | PS 5.1 冷起動（~0.5–1.5s）+ 7 サービス + 4 EventLog クエリ + BITS + DO を余裕を持って収めつつ、ハング時に 15 秒以内で停止確認まで完了させるため。 |
| **`w32tm.exe` 子プロセス予算** | **`5` 秒** | 固定 `5,000 ms` | ローカル状態照会（`/query /status`、ネットワーク再同期なし）は通常 100 ms 未満。5 秒超はサービスハングと判断。 |
| **停止・終了確認予約時間 (`CHILD_KILL_CONFIRM_MS`)** | **`2` 秒** | 予算に**内包** | A1 のように「3s 待機 + 2s Kill 待機 = 5s 超」とならないよう、`waitBudgetMs = TotalBudgetMs - killReserveMs` として起動・待機・停止・終了確認の合計が宣言予算内に収まる設計とした。 |

---

## 3. 子・孫プロセス停止・出力上限・残存制約（`A2-FIND-05` 反映）

1. **子プロセス標準出力/エラー上限（64 KiB 実強制・デッドロック防止）**:
   - `Evox2AdminPreflightNative.ReadStreamBoundedAsync` により `stdout` (`MAX_CHILD_STDOUT_BYTES = 65536`) および `stderr` (`MAX_CHILD_STDERR_BYTES = 65536`) を 4 KiB 単位で非同期読取りし、上限到達後は保存を打ち切りつつパイプをドレインすることでパイプ閉塞デッドロックを防止し、`MemoryStream` を確実に `Dispose()` する。
   - 上限超過時は `output_limit_exceeded = $true` として `status = 'error'`（exit 3 `INCOMPLETE_FAIL_CLOSED`）を返す。
2. **Win32 Job Object (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`) と失敗記録**:
   - `Invoke-BoundedChildProcess` は子プロセス起動直後に無名 Win32 Job Object を作成・割り当て、失敗時は `job_assign_win32_error` を記録して JSON へ伝播する。タイムアウト時は `TerminateJobObject` で子・孫プロセスツリー停止を試行する（不可時は `$proc.Kill()` へフォールバック）。
   - **禁止事項**: 既存プロセスの一括停止、プロセス名だけによる終了操作は一切実装しない。
3. **終了確認・一時ファイル削除失敗の fail-closed（HOLD 相当）**:
   - `Evaluate-TimeoutAndResidual` により、タイムアウト後に終了が確認できない場合、または Job 割当済みで `TerminateJobObject` が失敗した場合は `residual_process_suspected = $true` とし、必ず `INCOMPLETE_FAIL_CLOSED`（exit `3`）を返す。
   - 子一時ファイル削除失敗（`temp_cleanup_failed = $true`）も死コードを解消し、`child_temp_file_cleanup_failed` として `INCOMPLETE_FAIL_CLOSED`（exit `3`）へ反映する。
4. **明示すべき残存制約（保証されない範囲）**:
   - **30 秒上限の性質**: `-OverallTimeoutSeconds`（既定 30 秒）は**処理予算（各子起動前および各対象 PID 処理前の残余予算判定）**であり、厳密な 30.0 秒ハード強制終了ではない。起動前 ACL 検査、親プロセス内の同期処理（レジストリ・`GetProcesses()`・初回 `Add-Type` コンパイル・確定出力 I/O）は強制中断できない。
   - **Process.Start〜Job 登録間の競合窓**: `.NET Process.Start()` は `CREATE_SUSPENDED` 非対応のため、起動直後から `AssignProcessToJobObject` 完了までの極短時間に孫プロセスが生成される理論上の競合窓が残る。
   - **Job 外の既存 COM サービス本体**: BITS/DO 等の外部 Windows サービス（`svchost.exe` 内 COM サーバー）は Job 外であり停止対象外。
   - **Job 登録失敗時の残留可能性**: 上位 Job 制約等で `AssignProcessToJobObject` が失敗した場合は `$proc.Kill()`（直接の子のみ）へフォールバックするため、孫プロセスが残留する可能性がある（`job_assigned=false`・`job_assign_win32_error` を JSON へ記録し、Phase 1-B 実機検証で確認する）。
5. **Phase 1-B 実機検証必須事項**:
   - Windows 11 管理者 RDP セッションにおける Win32 Job Object 4 API の実動作、隔離テストによる `child -> grandchild` 停止・残留 `0` 件、および Job 登録失敗時の挙動確認。
