# PHASE1-B-NON-GPU-TEST-PLAN.md — Windows PowerShell 5.1 実機非 GPU 検証計画（Phase 1 A4 改訂版）

- **対象スクリプト**: `tools/evox2/admin-preflight/Invoke-Evox2AdminPreflight.ps1`（Phase 1 A4）
- **対象テスト資産**:
  - `tools/evox2/admin-preflight/tests/Invoke-AdminPreflightOfflineTests.ps1`（AST 抽出・本番関数直接検証 **28 ユニークテスト ID**）
  - `tools/evox2/admin-preflight/tests/Invoke-AdminPreflightMutationTests.ps1`（隔離コピー mutation test **11 ケース**・6 分類厳密判定）
  - `tools/evox2/admin-preflight/tests/fixtures/offline_scenarios.json`
  - `tools/evox2/admin-preflight/tests/fixtures/test_registry.json`（期待テスト ID `28` 件・mutation `11` 件の単一参照元）
- **前提**: 本計画は Phase 1 A4 独立差分レビューおよび運用者の明示的な Phase 1-B 開始承認を前提とする。**本計画の作成自体は実機実行の承認を意味しない**。
- **非破壊・禁止事項**:
  - GPU 計測、モデルロード、製品ビルド、Windows Update 検索/適用、Windows Update / BITS / DO / W32Time 等の実サービス停止・設定変更、`w32tm /resync`、ACL 自動修正、公式イベントカーソル（`System 75226` / `Application 49460`）更新、`M-01`〜`M-03` A1/B01 領域への変更、Codex との並行実機操作を禁止する。
  - 実機での故障注入は隔離された試験資産のみを用い、実サービス・実設定を変更しない。

---

## 1. 実機での最初の管理者実行より前に必ず完了する順序（`FIND-01, 03, 04, 12` 反映）

1. **正式な実機検証承認の確認**: A4 独立差分レビュー結果と運用者の Phase 1-B 開始承認を記録する。
2. **B01 との非並行確認**: `M-01`〜`M-03` B01 や他エージェントによる実機操作が進行中でないことを確認する。
3. **配置候補の SHA-256 確認**: 承認済み A4 配布物 5 ファイル（本体 PS1・直接テスト・mutation・fixture・`test_registry.json`）の SHA-256 を照合する。
4. **通常権限での事前テスト完了（最初の管理者実行より前に必須）**:
   - 通常権限用の隔離テストディレクトリ（例: `%LOCALAPPDATA%\Evox2Temp\phase1b-offline-tests\` または `$env:TEMP\evox2-phase1b-tests\`）へ配布物 5 ファイルを配置し、`P1B-01`（`28/28 PASS`・`PS51_EXPECTED_TEST_IDS_VERIFIED=28/28` かつ `11/11 KILLED`）を完了してから管理者配置・管理者実行へ進む。
5. **管理者実行コードの保護配置（`ADMIN-DEPLOYMENT-PROCEDURE.md`）**:
   - 第一候補 `C:\llama-build\admin-tools` および祖先 `C:\llama-build`, `C:\` の所有者・DACL・継承・`DELETE_CHILD`・reparse point・`ai`/`evox2-runner` 変更不可を事前検査する。
   - 第一候補で安全性を確保できない場合は **`C:\llama-build` の ACL を広範囲に変更せず** 代替配置先 `C:\Program Files\Evox2\AdminTools` へ切り替え、**中間親 `C:\Program Files\Evox2` の所有者・ACL・継承・reparse も必ず確認・保護する**。
   - `C:\llama-build\automation` 配下からの管理者実行は禁止。配置前後の SHA-256 一致を確認する。
6. **出力先および親・祖先ディレクトリの保護作成・検査**:
   - `C:\ProgramData\Evox2`（親）と `C:\ProgramData\Evox2\AdminPreflight`（本体）を作成し、`/setowner "Administrators"`・継承無効・`Administrators`/`SYSTEM` 限定書込み・reparse 非存在を確認する。`icacls` 実出力を保存する。
7. **必要な Win32 P/Invoke 検証**（`Add-Type` 64-bit `csc.exe` コンパイル、`GetPerformanceInfo`、プロセス照合 API、Win32 Job Object API、`GetOEMCP()`、`$env:TEMP` 確認）。
8. **通常権限での拒否動作**（自動昇格なし、exit `1`、出力先への新規作成 `0` 件）。
9. **管理者権限での実取得・日本語 Windows 確認・異常系・時間上限/子孫停止/Job失敗/staging失敗・JSON サイズ実測**。

---

## 2. 検証ケース一覧（Phase 1-B）

| ケースID | 実行権限・対象 | 確認内容 | 合格基準 |
|---|---|---|---|
| `P1B-00` | 運用者手動（事前準備） | 承認確認、B01 非並行確認、保護配置先（第一候補または代替＋代替時は中間親 `C:\Program Files\Evox2`）と親・祖先の ACL/所有者/reparse/`ai`・`evox2-runner` 変更不可確認、全配布物 SHA-256 照合、出力ルート＋親 `Evox2` 作成・`icacls` 保存、`$env:TEMP` 確認 | 全検査項目 PASS、`C:\llama-build` 広範囲 ACL 変更なし、配置前後 SHA-256 完全一致 |
| `P1B-01` | Windows PS 5.1（通常権限・管理者実行前） | 通常権限隔離ディレクトリ（例: `%LOCALAPPDATA%\Evox2Temp\phase1b-offline-tests\`）で `Invoke-AdminPreflightOfflineTests.ps1` および `Invoke-AdminPreflightMutationTests.ps1` を実行 | `PS51_DIRECT_TESTS_TOTAL=28 PASS=28 FAIL=0`、`PS51_EXPECTED_TEST_IDS_VERIFIED=28/28`、かつ `PS51_MUTATION_TOTAL=11 KILLED=11 SURVIVED=0 INVALID_MUTATION=0 HARNESS_ERROR=0` |
| `P1B-02` | Windows PS 5.1（通常権限） | 保護配置先の `Invoke-Evox2AdminPreflight.ps1` を通常権限で実行 | 自動昇格せず exit `1` で安全終了、`C:\ProgramData\Evox2\AdminPreflight` 前後ディレクトリ件数一致（新規 `.staging` 作成 `0` 件） |
| `P1B-03` | 管理者 RDP PS 5.1 | ①不正 `-OutputRoot C:\Temp\x` 指定、②隔離試験フォルダでの上書き拒否・reparse 拒否・`.staging\INCOMPLETE.txt` 通知試験（実出力ルート ACL は無変更） | 不正ルートは書込み `0` バイトで exit `1` 拒否、ACL 無変更、`INCOMPLETE.txt` 生成または失敗時明示エラー確認 |
| `P1B-04` | 管理者 RDP PS 5.1 | 保護配置先から `-TargetPids` なし基本実行 | `Add-Type` 64-bit コンパイル成功、全項目取得、exit `0` または `2`、`admin-preflight.json <= 16 KiB`、`SUMMARY.md <= 16 KiB`、`MANIFEST.json`/`SHA256SUMS` 全一致、`.staging` 残留 `0` 件、`owner_account`・`CommandLine` 非混入 |
| `P1B-05` | 管理者 RDP PS 5.1 | 日本語 Windows 固有・コマンド型確認：`w32tm /query /status` 実バイト列/実エンコーディング（`[Console]::OutputEncoding=UTF8` 下での `GetOEMCP()` 挙動含む）・`last_sync_err` 原文・`Leap Indicator`、W32Time/WU イベント 0 件時の `NoMatchingEventsFound`、`DeliveryOptimization\Get-DeliveryOptimizationStatus` / `PerfSnap` の実 `CommandType`（`Cmdlet` か `Function` か）確認（`Function` だった場合は事前緩和せず、モジュール実体・パス・署名・ACL 確認後に別途対応検討） | 文字化けによる誤判定なし、0 件時に `error` (exit 3) へ誤転落しない、DO 実コマンド型と出力型を事実記録 |
| `P1B-06` | 管理者 RDP PS 5.1 | 異常系・境界系（実サービス非変更）：①実 PID（重複指定含む）の非 CIM 個体照合、②不在 PID（`999999` → `not_found` exit 2）、③PPL 保護プロセス（`MsMpEng` → `Read-UpdateWorkers` 全体クラッシュせず、`TargetPids` 指定時は安全分類）、④複数 PID（8〜16 PID）圧縮 JSON サイズ実測、⑤隔離テスト用無害子スクリプトでの **`child -> grandchild` 孫プロセス停止・残留 `0` 件** 実測、⑥隔離テストでの **Job 登録失敗時フォールバック・`job_assign_win32_error` 記録** 確認 | 各ケース期待終了コード・安全分類一致、16 PID 圧縮 JSON `<= 16,384 B`、強制タイムアウト後 `powershell.exe` 子・孫残留 `0` 件 |
| `P1B-07` | 通常権限 vs 管理者 PS 5.1 | `w32tm /query /status` 権限比較（`F-08` 検証） | 双方の終了コード・出力差異を事実記録 |
| `P1B-08` | 管理者 RDP PS 5.1 | 運用者手動確認結果（BITS/DO/更新ワーカー/再起動保留/`w32tm`/M-19）と `admin-preflight.json` の突合 | 取得値の一致・M-19 HOLD 非解除確認 |
| `P1B-09` | 管理者 RDP PS 5.1 | 非干渉・資源回復・後片付け確認 | 実行前後の空き RAM/commit 回復、子プロセス残留 `0` 件、既存保護ファイル・`M-01`〜`M-03` A1・公式カーソル無変更、試験出力の隔離保全 |

---

## 3. 停止条件

以下のいずれかに該当した場合は即時停止して証跡を保全する:
- `residual_process_suspected=true` または終了確認不能な子/孫プロセス残留
- 配置先・出力先・親/祖先の ACL 異常、出力ルート外への書込み、既存ファイル変更
- `Add-Type` コンパイルエラー・未ハンドル例外・全体時間上限超過ハング
- `M-01`〜`M-03` B01 または他セッションとの競合兆候

---

## 4. AI 利用枠削減効果の評価指標（`F-09` 継続）

Phase 1-B および導入後セッションで従来手動確認（R1/R2/B01 ベースライン）と比較するため、①管理者手動コマンド回数、②運用者-AI 往復回数、③AI 提示文字数/バイト数、④点検実行時間（内訳含む）、⑤未確認項目数、⑥再確認回数、⑦利用枠表示変化（実測可能時のみ）を記録し、同時に「取得失敗の 0 件誤認 0 件・見落とし 0 件・公式カーソル/M-19 HOLD 無変更」を確認する。
