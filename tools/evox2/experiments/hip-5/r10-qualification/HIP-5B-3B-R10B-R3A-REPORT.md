# HIP-5B-3B-R10B-R3A レビュー報告（案 A 限定実装・オフライン適格化）

## 1. 総合判定

- **R3A オフライン判定**: **PASS**
- **重要注記**: 本 PASS は Linux 上でのオフライン限定実装・検証・実機引き継ぎ準備の判定であり、**Windows 実機適格化 PASS ではない**。Windows PowerShell 5.1 構文検査・COM/WMI/PDH/handle 実動作確認・B3-2 反復は後続 **R3B** で実施する。
- **禁止事項遵守**: EVO-X2 への SSH 接続、実機配置、実機試験、既設タスク起動、GPU probe / PP-A0 起動、HIP-5C 計測、EXE 再ビルド、GitHub push はすべて **0 件**。

## 2. 固定入力の照合結果

| 固定入力 | 期待値 | 実測値 | 判定 |
|---|---|---|---|
| `rules-main` HEAD SHA | `36183c2d5f2a368735282699fd9947bc354f57f4` | `36183c2d5f2a368735282699fd9947bc354f57f4` | 一致 |
| `rules-main` Tree SHA | `a578136729691cd46feee96705f27ceb93dd08f5` | `a578136729691cd46feee96705f27ceb93dd08f5` | 一致 |
| `HIP-5B-3-R10-SAVE-REVIEW-20261207.zip` | 357,784 B / `0640` / `471c9d35...46ef` / 71件 | 357,784 B / `0640` / `471c9d35...46ef` / 71/71 OK | 一致 |
| `HIP-5B-3B-R10B-R2-REVIEW-20261207.zip` | 261,350 B / `0640` / `886d65dc...b6fd` / 211件 | 261,350 B / `0640` / `886d65dc...b6fd` / 211/211 OK | 一致 |
| `candidate-source` 基準一致 | `rules-main` == R10B-R2 ZIP | `diff -rq` 差分 0 件（27 ファイル完全一致） | 一致 |

## 3. 変更ファイル一覧と実装内容

`candidate-source/` 全 27 ファイルのうち **8 ファイルのみ**を限定修正し、`r1/supervisor.py`、`live/adapters.py`、`r1/run_pp.py`、`r1/events.py`、`r1/run_limits.py`、`live/PpGpuPdh.cs`、`live/Observe-PpPresence.ps1`、`live/Invoke-PpConnection.ps1` はバイト単位で無変更を維持した（詳細は `R2-to-R3A.patch` および `SOURCE-MAPPING.tsv`）。

1. `standard/Evox2.Common.psm1`（候補ローカルコピーのみ）: `Get-Evox2PModeMetadata` に `[switch]$ScheduledTaskOnly` を追加（`-DirectOnly` との併用は拒否、既定動作は無変更）。定常観測で直接 WMI をスキップし、`R10BR2Trace.direct_skipped = $true` を記録。製品用モジュールへは波及させない。
2. `live/PModeTaskObservation.ps1`: 固定監査 (`Get-PModeFixedAudit` / `Initialize-PModeHostAudit` / `Assert-PModeShutdownAudit`)、初回直接 WMI 確認 (`Invoke-PModeDirectInitialCheck`)、毎観測動的確認 (`Get-PModeDynamicPreCheck` / `Read-PModeTaskObservation`) に分離。
3. `live/Read-PpGpuHost.ps1`: `ready` 前の固定・boot・初回直接 WMI 監査、プロセス内 boot 固定、毎 `sample` の新鮮 P-MODE＋native PDH、`shutdown` 時の固定・boot 再監査、未監査 EOF の `exit 1` 拒否、`PModeTaskLimit` 有界範囲 `1..96`。
4. `live/transport.py`: 要求・応答ごとの有界 QPC 診断記録と個別違反分類、`shutdown` 応答用の `allow_exit=True` 対応。
5. `live/connect.py`: PP-A0 用 `WindowsSources` への案 A P-MODE タスク経路配線（`pmode_task_option_a_approved`、`pmode_task_limit`、スクリプトピン、起動時・終了時監査検証および `run_connection` 最終判定への反映）。
6. `diagnostic/single-probe.py` / `diagnostic/host-task.py` / `diagnostic/host-ready.py`: 案 A `Read-PpGpuHost.ps1` の `ready` / `shutdown` 監査契約・5000 ms `ready` 待機（`sample` 1000 ms は無変更）・QPC 診断記録に整合。

## 4. 固定監査と動的観測の分離結果

- **起動時（`ready` 前）および終了時（`shutdown` 時）の固定監査**:
  - 毎回 `Schedule.Service` COM から `\Evox2\PModeProbe` を再取得し、パス・Enabled・Action・固定引数・WorkingDirectory 空・実行ユーザー `ai`・LogonType 3・RunLevel 1・MultipleInstances 2・Triggers 0・呼出しユーザー非昇格・runner ACE `0x1200a9`・保護ファイル 2 本の SHA-256 / サイズ (<= 65536) / 属性 / reparse point 拒否・`state.json` サイズ (<= 8192) / reparse point 拒否・boot identity (`Kernel-General/12` `StartTime`) を検証。
  - 監査結果は当該 GPU host プロセス内メモリのみに保持し、終了時監査で起動時スナップショットとの完全一致およびタスク待機状態 (`Ready` / 0 instance) を再照合。不一致・失敗・未実施（強制停止や EOF）の場合は `closed` / `exit 0` を返さず、`connect.py` 側でも `shutdown_audit_ok` 未成立として run を **HOLD** とする。
- **毎観測（`sample`）で維持する動的確認**:
  - 起動前 `Ready` / 0 instance / `LastRunTime` / `state.json` 更新時刻・サイズ・属性・reparse point、タスク要求時刻、新規 `state.json`・`CapturedAt`・更新時刻整合、`ScheduledTask` / `MethodId 2` / `Elevated` / `Performance` / `RawValue 1` / `OpenResult=ExecuteResult=CloseResult=0`、UTC/QPC bracket (<= 100 ms)、終了後 `Ready` & 0 instance（最大 600 ms 待機）、`LastTaskResult 0`、`LastRunTime` 更新、`PModeTaskLimit` 上限、`direct_skipped == true`。前回値再利用・古い `state.json` 受理・フォールバックは禁止。

## 5. 直接 WMI 反復除去の方式

- `ready` 時に `Invoke-PModeDirectInitialCheck` が `Get-Evox2PModeMetadata -DirectOnly` を **1 回だけ**実行し、既知の非昇格失敗（`ProbeSucceeded=False`, `Transport='Direct'`, `MethodId=2`, `Elevated=False`, `OpenResult=5`）であることを厳格照合する。想定外の結果（予期せぬ成功や error 5 以外）は例外送出して即停止する。
- 定常 `sample` では `Read-PModeTaskObservation` が候補ローカル `Evox2.Common.psm1` の `Get-Evox2PModeMetadata -ScheduledTaskOnly -TaskTimeoutMs 5000` を呼び出し、既存のタスク起動・鮮度照合処理を再利用しつつ直接 WMI を再実行しない（`direct_skipped == true` を毎観測で検証）。

## 6. transport QPC 診断

- `transport.py` の `Child` に有界インメモリリングバッファ（`MAX_DIAGNOSTICS = 256`）および有界 JSONL ログ（`{name}.qpc.jsonl`, `MAX_DIAGNOSTIC_BYTES = 262,144 B`）を追加。
- 記録項目：`observer`, `request_id`, `op`, `issued`, `received`, `now`, `caller_now`, `timeout`, `received_minus_issued`, `now_minus_received`, `write_age`, `ok`, `violations`。
- 個別違反分類：`issued_missing`（unsolicited）、`clock_regression`（`received < issued`）、`response_timeout`（`received - issued >= timeout` または空キュー期限超過）、`queue_delay`（`now - received >= WRITE_AGE`）、`exit_timeout`。複数抵触時は全件を配列記録し、エラー文字列にも併記する。既存の判定境界・停止ラッチ・応答順序検証は無変更。

## 7. PP-A0 connector 配線

- `live/connect.py` の `WindowsSources` を案 A の `Read-PpGpuHost.ps1` に正式配線：
  - `pmode_task_option_a_approved is True` を要求（旧 `pmode_direct_only_approved` では通過不可）。
  - `pmode_task_limit` が `required_pmode_task_limit(wall_ms) = 1 + ceil((wall_ms + RECOVERY + 12000) / 1400)` 以上かつ `<= 96`（有界上限）であることを検証（`wall_ms=15s` で 42、`30s` で 53、`60s` で 74）。
  - `PModeTaskObservation.ps1` / `Read-PpGpuHost.ps1` / `Observe-PpPresence.ps1` / `PpGpuPdh.cs` / 標準 3 モジュール / probe DLL 3 本をすべて `source_pins` で SHA-256 必須ピン留め。
  - `ready` 時に `startup_audit` を検証・保存（`gpu-host-startup-audit.json`）、`close` 時に `shutdown` 再監査を実行・保存（`gpu-host-shutdown-audit.json`）し、`run_connection` で `gpu-host` の `shutdown_audit_ok is True` を `pass` の必須条件に追加。
- 診断経路（`single-probe.py`, `host-task.py`, `host-ready.py`）と PP-A0 本番候補（`connect.py`）が同一の `live/Read-PpGpuHost.ps1` と同一の起動・終了監査契約を使用する。

## 8. オフライン回帰・故障注入結果

- **既存回帰テスト（`tests/run_existing_regression.py` → `evidence/existing-regression-41.log`）**: **41 / 41 PASS**（31.910 s）。
  - 注記：旧 3A-R1 由来の `test_closure_lock.py` L297 のみ、R10A 以降追加された `run_connection(..., qualification=False)` シグネチャと整合させるためテストランナーの一時ステージ上でキーワード重複回避シムを適用（本番ソースは無変更）。
- **新規案 A オフラインテスト・故障注入（`tests/test_r3a_option_a.py` → `evidence/r3a-option-a-17.log`）**: **17 / 17 PASS**（23.856 s）。
  - 検証内訳：不変ファイル照合・安全閾値保持・CPU/GPU コールド起動分離（3件）、transport QPC 診断（正常/unsolicited/時刻逆転/timeout 境界/WRITE_AGE 境界/同時違反/有界上限、7件）、connector 配線・PModeTaskLimit 計算・ピン検証・`run_connection` での終了時監査成功/失敗/boot 不一致/強制停止 HOLD 検証・診断経路整合（4件）、PowerShell UTF-8 BOM/`$input`/PS5.1 構文ガード静的検証＋案 A 状態機械の固定監査・毎観測動的故障 20 パターン網羅（3件）。
- **合計**: **58 / 58 PASS**（Linux オフライン環境）。

## 9. 維持した安全条件と残留リスク

- **無変更で維持した安全条件**: `GPU_SPAN = 1,000 ms`、GPU 観測鮮度 `< 4,500 ms`、admission/B3-2 応答期限 `1,000 ms`、`WRITE_AGE = 250 ms`、毎 GPU 観測の新鮮な P-MODE `Performance`、RAM/commit `4 GiB` 安全床、`16 GiB` 開始・回復床、`128 MiB` GPU 回復条件、30 秒窓 3 点連続回復、元 handle・複製 handle 停止、所有プロセス同一性・残留確認、メモリ監視（PS コールド起動 128 MiB/750 ms・定常 64 MiB 増分）、stdout/stderr 1 MiB 上限、入力長 4,096 B 上限、イベント監査、GPU 起動承認条件。
- **残留リスク（明記）**: 保護ファイル SHA-256・タスク定義・DACL・boot の監査を毎観測から起動時・終了時監査へ移動したため、実行中に管理者権限等で一時的に改ざんされ終了前に復元された変更は検出できない。適用条件として、実行中は運用者がタスク定義・保護ファイル・権限を変更しないことを前提とする。

## 10. Windows 実機で未検証の事項

1. Windows PowerShell 5.1 パーサーによる構文検証（`tests/Test-R3A-WindowsPS51Syntax.ps1` を同梱済み）。
2. Task Scheduler COM (`Schedule.Service`) の実起動および `Get-PModeFixedAudit` 再取得動作。
3. 実機 `evox2-runner` での初回 `WmiOpenBlock` error 5 確認および定常 `-ScheduledTaskOnly` の実測所要時間。
4. `PpGpuPdh.cs` の実機コンパイル・native PDH 取得・解放。
5. Win32 所有 handle / 複製 handle の停止・解放および実機メモリ上限動作。
6. B3-2 反復時のタスク本体ジッタの 1,000 ms 収束性（超過時は案 B へ撤退）。

## 11. R3B の最小試験構成と開始可否

- **開始可否**: 運用者による案 A 適用 2 点承認および現 boot での GPU 起動個別承認を取得後、**R3B 開始可**（R3A からは自動開始せず終了）。
- **最小試験構成（詳細は `R3B-HANDOVER.md`）**:
  1. `Test-R3A-WindowsPS51Syntax.ps1`（PS 5.1 構文・BOM・`$input` 検査）
  2. `host-ready.py`（GPU なし起動・終了監査確認）
  3. `host-task.py`（GPU なし連続 3 点観測・`<= 1,000 ms` 確認）
  4. `single-probe.py --binding-only`（現 boot の GPU binding 確認）
  5. `single-probe.py --repeat`（B3-2 限定反復・停止・回復 3 点確認）
  - PP-A0 最小 fixture（`small-2-valid`）は後続 R4 に分離。
