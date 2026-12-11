# PMODE-FRESHNESS-1：P-MODE LastRunTime 秒単位衝突の限定対策

## 1. 固定入力と確認結果

| 項目 | 値 |
|---|---|
| GitHub `main` SHA | `b22116588463ac76ea1238bfc5cfa5ba7a162802` |
| GitHub `main` Tree | `819ddb538288fdcd4434410402f49893efe3889a` |
| R3 レビュー ZIP | `/srv/evox2-handover/HIP-5C-2B-R3-REVIEW-20261211.zip` |
| R3 レビュー ZIP SHA-256 | `733babd6c0f448da90907ef2562c4ea95a3f9305142e4c37d446e00a6e6a9555`（一致・CRC 正常） |
| `PModeTaskObservation.ps1`（変更前） | `da8cdd613235f153fa823d70f0deb4fe69913f16f6ca7c9163a12ab910f8f8fd`（一致） |
| `connect.py`（変更前） | `9c29ef3e886136d9b00d9f5b36b7e64475dd2e66a7af9e7840012d9de6594f12`（一致） |

## 2. 根本原因の特定（R3 一次証拠に基づく）

R3 の `pp1`（第1プロセス）および `pp2`（第2プロセス）の `pmode.stdout` / `pmode.stderr`、ならびに `connect.py` の実装を照合した結果、直接原因と引き金が確定した。

1. **タスクスケジューラの `LastRunTime` 精度と基準時刻**:
   `pp1` / `pp2` の全レコードにおいて、`IRegisteredTask.LastRunTime` はタスク起動要求時刻（`request_utc` のローカル時刻）の秒未満を切り捨てた値（`floor(request_local)`）である（例：`pp2 id=2` は `20:53:26.980` 起動要求・`20:53:27.408` 書き込み完了に対し、`last_run = 20:53:26.0000000`）。
2. **`connect.py` のスケジューリング欠落**:
   `WindowsSources.confirm_host_before_probe()`（`connect.py` 294–334 行目）は `pmode_child.request("sample")` を発行するが、`self.due["pmode"]` を設定しない。そのため、`startup_checked = True` となった直後の最初の `sources.poll()`（440 行目）で `self.due.get("pmode", 0)` が `0` と評価され、`now >= 0` により **admission 観測完了直後に待機なしで次の観測が即時発行**される。
3. **`pp1` と `pp2` の実測比較**:
   - `pp1`（正式 PASS）: `id=3`（`admission-refresh`, `11:50:52.6059Z`）の **`509.66 ms` 後** に `id=4`（`11:50:53.1156Z`）が発行されたが、偶然秒境界（`52 -> 53`）を跨いだため通過した。以降の定常・回復観測（`id=5..12`）は `PMODE_POLL_INTERVAL_MS = 1400` ms 間隔で推移した。
   - `pp2`（HOLD）: `id=3`（`admission-refresh`, `11:53:32.1715Z`）の **`635.801 ms` 後** に `id=4`（`11:53:32.8073Z`）が発行され、両方が同一秒 `20:53:32` に収まったため、`task_before.last_run == task_after.last_run == 20:53:32.0000000` となり、`PModeTaskObservation.ps1` の `[DateTime]::Parse($after.last_run) -gt [DateTime]::Parse($pre.task.last_run)` が不成立となった。

## 3. 最小修正方針と変更点

既存の安全契約および `2,500 ms` 観測応答期限を維持しつつ再発を防止するため、以下の最小修正（2ファイル）を実施した。

### 3.1 `candidate-source/live/connect.py`（1行追加）
- `confirm_host_before_probe()` 内で `pmode_child.request("sample")` を発行した直後に `self.due["pmode"] = r1.tick() + PMODE_POLL_INTERVAL_MS`（`+1,400 ms`）を設定する。
- これにより、worker admission 前の連続観測間隔も通常運転・回復時と同じ `1,400 ms` となり、**構造的に同一秒衝突が発生しなくなる**。また待機は `request` 発行前に行われるため、`PMODE_RESPONSE_TIMEOUT_MS`（`2,500 ms`）および `PMODE_SPAN`（`2,500 ms`）の予算を 1 ms も消費しない。

### 3.2 `candidate-source/live/PModeTaskObservation.ps1`（防御的境界待機＋事前確認再取得）
`connect.py` 以外の呼び出し元（診断スクリプトや単体試験等）から同一秒内に連続呼び出しされた場合にも安全契約を壊さず防止するため、`Read-PModeTaskObservation` に以下の最小防御を追加した。
- `$pre = Get-PModeDynamicPreCheck` の後、`$nowLocal = [DateTime]::Now` が `$lastRunLocal -le $nowLocal -lt $lastRunLocal.AddSeconds(1)` を満たす**同一秒の場合のみ**、次の秒境界（`+20 ms` マージン）まで最小限待機する。
- 既に次秒以降（`1,400 ms` 間隔など通常運転・回復時）および時計巻き戻り時（`$nowLocal -lt $lastRunLocal`）は **待機 0 ms** とする。
- 待機により残りタイムアウト予算（`$TaskTimeoutMs - $sleepMs`）が `500 ms` 未満になる場合は待機せず例外で拒否し、合計時間が `$TaskTimeoutMs`（`2,500 ms`）を超過しないよう制限する。
- 待機後は必ず `$pre = Get-PModeDynamicPreCheck` を再実行し、タスクの `Ready` / `0 instance` および `state.json` 更新基準を取り直す。
- 出力に `boundary_wait_ms`（通常時は `0.0`）を追加する（`adapters.py` は既存キーのみ参照し互換性を維持）。

### 3.3 変更前後の SHA-256

| ファイル | 変更前 SHA-256 | 変更後 SHA-256 |
|---|---|---|
| `candidate-source/live/PModeTaskObservation.ps1` | `da8cdd613235f153fa823d70f0deb4fe69913f16f6ca7c9163a12ab910f8f8fd` | `8b21eb37e8483447f7c6ef3a3d51b1fd6cc4b7c8878c15af505be02d7da92b32` |
| `candidate-source/live/connect.py` | `9c29ef3e886136d9b00d9f5b36b7e64475dd2e66a7af9e7840012d9de6594f12` | `7143dc7af6d76cb78226f24b048c2a45b1405d05689664756ce68ce2c1e3b875` |

### 3.4 維持される安全条件
- Method ID 2、Performance、`RawValue=1`、`Elevated=true`、`Open/Execute/CloseResult=0`
- `CapturedAt` 鮮度、`state.json` 更新時刻と採用結果の整合、タスク `Ready`・`0 instance`・`last_result=0`
- 保護済み `Read-Evox2PMode.ps1` / `Evox2.Common.psm1` の SHA-256 pin、タスク定義・DACL・boot 監査
- QPC と UTC の整合（`<= 100 ms`）、`LastRunTime` 厳密不等号（`-gt`）、lease・`GAPS["pmode"]=4500 ms`・回復契約

## 4. 観測時間予算の評価

| 経路・条件 | 境界待機 | タスク実行（実測範囲） | 合計応答時間 | `2,500 ms` 期限との関係 |
|---|---:|---:|---:|---|
| `connect.py` 経由（通常・admission 後） | `0 ms`（発行前 `1,400 ms` 間隔） | `438–562 ms`（R3）／`~1,047 ms`（R11D-2） | `438–1,047 ms` | 余裕あり（予算消費 0） |
| `PModeTaskObservation.ps1` 単体（R3 相当 `.807` 秒開始） | `~213 ms` | `~492 ms` | `~705 ms` | `1,795 ms` 余裕 |
| `PModeTaskObservation.ps1` 単体（最悪 `.001` 秒開始＋R11D-2 遅延） | `~1,019 ms` | `~1,047 ms` | `~2,066 ms` | 収まる（残余 `~434 ms`） |
| `PModeTaskObservation.ps1` 単体（最悪待機＋タスク `> 1,500 ms` 遅延） | `~1,019 ms` | `> 1,500 ms` | `> 2,500 ms` 相当 | 残り予算 `< 500 ms` で事前拒否、または `$effectiveTimeoutMs` でタイムアウト |

`connect.py` の `self.due["pmode"]` 設定により実運用では境界待機が発火しないため、通常運転・admission 直後ともに `2,500 ms` 期限および `GAPS["pmode"] = 4,500 ms`・`PREPARATION_MS = 12,000 ms` との整合が保たれる。

## 5. オフライン検証結果

本環境は Linux（`pwsh` 非導入）であるため、検証種別を明確に区別して実施した。

| 検証種別 | 対象 | 結果 | ログ |
|---|---|---|---|
| 実 Python モジュール結合・既存回帰 | `test_r11d_2_r2a_plan_b.py`（16件） | **16/16 PASS** | `regression-plan-b-existing.log` |
| 実 Python モジュール検証＋R3 実ログ再現 | `TestConnectAdmissionScheduling`（2件） | **2/2 PASS** | `regression-pmode-freshness-1.log` |
| Python 状態機械シミュレーション（§4 全11条件） | `TestPModeObservationSimulation`（11件） | **11/11 PASS** | `regression-pmode-freshness-1.log` |
| 静的検証（UTF-8 BOM、`$input` 未使用、安全契約不変、無関係ファイル無変更） | `TestStaticVerification`（2件） | **2/2 PASS** | `regression-pmode-freshness-1.log` |
| Windows PowerShell 5.1 実機実行検証 | `PModeTaskObservation.ps1` / `\Evox2\PModeProbe` | **未実施（次回実機確認対象）** | — |

## 6. 次回実機検証案（GPU ワーカー起動なし）

GPU ワーカーおよび `ro_gpu_qual_probe.exe` を起動せず、Windows PowerShell 5.1 上で以下を確認する。

1. **事前確認**: 現行 boot、保護済み `Read-Evox2PMode.ps1` / `Evox2.Common.psm1` の SHA-256、タスク `\Evox2\PModeProbe` の Ready・0 instance、System/Application イベントカーソルを記録する。
2. **単体連続観測試験（`Read-PpPModeObserver.ps1` 直接呼び出し）**:
   - `ready` → 同一秒衝突条件を意図的に作る連続 `sample` 2回（2回目の `request` を1回目完了直後かつ同一秒内に送信、合計 3–4 回の `sample`）→ `shutdown`。
   - 確認項目：1回目と2回目が同一秒でも `boundary_wait_ms > 0` により `after.last_run > before.last_run` で PASS、3回目（`1,400 ms` 後）は `boundary_wait_ms == 0`、全応答が `2,500 ms` 以内、`shutdown_audit.ok == true`。
3. **`connect.py` 経由の admission〜初回 `poll()` 確認（GPU ワーカー未起動）**:
   - `confirm_host_before_probe()` 完了後、最初の `poll()` の `pmode` 要求が `>= 1,400 ms` 後に行われ、`boundary_wait_ms == 0` で通過することを確認する。
4. **終了監査**: タスク Ready・0 instance・`last_result=0`、イベントカーソル増分 0 を確認する。

## 7. 再適格化範囲・旧資格再利用・HIP-5C-2B 再開条件

- **固定監督候補の hash 変更に伴う再適格化範囲**:
  変更対象は監督候補の `live/connect.py` および `live/PModeTaskObservation.ps1` のみであり、保護済み `Read-Evox2PMode.ps1` / `Evox2.Common.psm1`、EXE、必須 16 DLL、メモリ計画、PP 演算ソースは一切無変更。したがって、監督候補ピン（`config.json` の `source_pins`）の更新と上記 GPU なし P-MODE 単体観測・終了監査のみで再適格化できる。
- **旧 B3-2 資格（R1 の 3 起動 PASS）の再利用可否**:
  現 boot（74315）・同一 binding・ハードウェア構成・`ro_gpu_qual_probe.exe` に変更がない限り、B3-2 資格自体は P-MODE 観測スクリプト変更の影響を受けないため再利用可能（ただし再実行時に boot 変化があれば新規 B3-2 が必要）。
- **第1プロセス 20 サンプルの保全と比較可能性**:
  第1プロセス（`pp1`）は PP 演算・EXE・DLL・メモリ計画・fixture が同一のまま正式 PASS しており、本修正は P-MODE 観測の開始間隔と秒境界待機のみに関するもので PP 演算・GPU 負荷・測定境界に影響しない。よって第1プロセスの steady 20/60 はそのまま保全し、修正後の残り2プロセス（第2・第3）と同一条件で比較可能である。
- **HIP-5C-2B 再開条件**:
  1. 本パッチのレビュー承認および監督候補ピン更新。
  2. 上記 GPU なし P-MODE 単体試験の PASS と終了監査確認。
  3. R3 第2の旧 HOLD 両 lock・System/Application 最新カーソル・commit/RAM/P-MODE の事前安全確認および新規 run の運用者承認。
