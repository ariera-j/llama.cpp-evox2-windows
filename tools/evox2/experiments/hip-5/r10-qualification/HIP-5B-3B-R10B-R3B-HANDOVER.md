# HIP-5B-3B-R10B-R3B Windows 実機適格化 引き継ぎ手順書

本書は、`HIP-5B-3B-R10B-R3A`（案 A の限定実装・オフライン適格化 PASS）の成果物を Codex が EVO-X2 Windows 実機へ引き継ぎ、実装をやり直すことなく最小構成で実機適格化（R3B）を実施するための手順・固定情報・承認条件・撤退条件をまとめたものである。

- **本手順書の範囲**: Windows PowerShell 5.1 構文検査、GPU なし host 連続観測、現 boot の GPU binding、B3-2 反復、停止・回復まで。
- **分離範囲**: PP-A0 最小 fixture（`small-2-valid`）の実機起動は後続 **R4** に分離する。R3B では PP-A0 独立 EXE を起動しない。
- **禁止事項**: EXE 再ビルド・再配置、既設タスク `\Evox2\PModeProbe`・保護ファイル・ACL・Windows 設定の変更、安全閾値・鮮度条件の緩和、HIP-5C 計測、案 B/案 C の自動実装、GitHub push。

---

## 1. 固定入力と再利用対象

### 1.1 基準リポジトリ・R9 独立 EXE（再ビルド・再配置不要）

- GitHub `main` SHA: `36183c2d5f2a368735282699fd9947bc354f57f4`
- Tree SHA: `a578136729691cd46feee96705f27ceb93dd08f5`
- R9 独立 EXE: `C:\llama-build\automation\d53r9c\runtime\evox2-pp-a0.exe`
  - サイズ: `147,456 B`
  - SHA-256: `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758`

### 1.2 前回 boot・イベントカーソル（無条件流用禁止）

- 前回 boot: Record `72183` / FILETIME `134411167505000000`
- 前回イベントカーソル: `System 72389` / `Application 47443`
- **重要**: R3B 開始時に `Kernel-General/12` の boot identity を必ず再取得すること。boot が `72183` から変化している場合、旧 boot の承認・GPU binding・イベントカーソルを無条件に再利用せず、現 boot の preflight・イベントカーソル取得・GPU binding（`single-probe.py --binding-only`）から再確認する。

### 1.3 保護済み PModeProbe 構成（読み取り専用・変更禁止）

- タスク: `\Evox2\PModeProbe`（User `ai`, LogonType `3` Interactive, RunLevel `1` Highest, MultipleInstances `2` IgnoreNew, Triggers `0`, Runner ACE `0x1200a9`）
- 保護ファイルピン:
  - `C:\Program Files\Evox2\PModeProbe\pmode\Read-Evox2PMode.ps1`: `b1084489b21c1925febd459e0dff2a2fee622182c7af699727f098d85db2d031`
  - `C:\Program Files\Evox2\PModeProbe\lib\Evox2.Common.psm1`: `7c960bebff3607b065c0ff08d4f0f0dbd801ac3b453089c76e7c619e257593b9`
- 状態ファイル: `C:\ProgramData\Evox2\PMode\state.json`

### 1.4 実機配置対象ファイル一覧

全 27 ファイルの正確なサイズ・SHA-256・由来・配置先パスは同梱の `SOURCE-MAPPING.tsv` を参照。うち R10B-R2 から変更されたのは以下の **8 ファイルのみ**（`supervisor.py` / `adapters.py` / `run_pp.py` / `events.py` / `run_limits.py` / `PpGpuPdh.cs` / `Observe-PpPresence.ps1` / `Invoke-PpConnection.ps1` は無変更）。

| 相対パス | 変更種別 | 主な変更内容 |
|---|---|---|
| `standard/Evox2.Common.psm1` | 候補ローカルコピーのみ限定修正 | `Get-Evox2PModeMetadata` に `-ScheduledTaskOnly` スイッチ追加（既定動作無変更）。製品用モジュールへは波及させない。 |
| `live/PModeTaskObservation.ps1` | 案 A 分離実装 | 起動時固定監査 (`Initialize-PModeHostAudit`)、初回直接 WMI 確認 (`Invoke-PModeDirectInitialCheck`, error 5 照合)、終了時再監査 (`Assert-PModeShutdownAudit`)、毎観測動的確認 (`Get-PModeDynamicPreCheck` + `Read-PModeTaskObservation -ScheduledTaskOnly`) に分離。 |
| `live/Read-PpGpuHost.ps1` | 案 A 実装 | `ready` 前固定・boot・初回直接 WMI 監査、boot 固定、毎 `sample` 新鮮 P-MODE + native PDH、`shutdown` 時固定・boot 再監査、未監査 EOF の exit 1 拒否、`PModeTaskLimit` 有界範囲 `1..96`。 |
| `live/transport.py` | QPC 診断追加 | 要求・応答ごとの有界 QPC 診断記録（`deque(maxlen=256)` + `{name}.qpc.jsonl` 上限 256 KiB）と個別違反分類（`issued_missing` / `clock_regression` / `response_timeout` / `queue_delay` / `exit_timeout`）、`shutdown` 応答用の `allow_exit=True` 対応。既存判定境界は無変更。 |
| `live/connect.py` | PP-A0 配線完了 | `pmode_task_option_a_approved` 必須化、`PModeTaskLimit` 必要回数検証（`required_pmode_task_limit(wall_ms)..96`）、`PModeTaskObservation.ps1` / `Read-PpGpuHost.ps1` / `Observe-PpPresence.ps1` ピン必須化、`ready` 起動時監査照合、`close` 終了時監査実行と `run_connection` 合否反映。 |
| `diagnostic/single-probe.py` | 案 A 整合 | `ready` 5000 ms 待機＋`startup_audit` 検証、`shutdown` 再監査検証、QPC 診断記録保存。`sample` 期限 1,000 ms は無変更。 |
| `diagnostic/host-task.py` | 案 A 整合 | `ready` 5000 ms 待機＋`startup_audit` 検証、`shutdown` 再監査検証、QPC 診断記録保存。 |
| `diagnostic/host-ready.py` | 案 A 整合 | `-PModeTaskLimit 1`、`ready` 起動時監査＋`shutdown` 終了時監査検証。 |

---

## 2. R3B 開始前に必要な明示的運用者承認項目

1. **案 A の実機適用承認（2 点）**:
   - 保護ファイル 2 本の SHA-256、タスク定義・Action・DACL、boot identity の監査を「毎観測」から「GPU host 起動時（`ready`）および終了時（`shutdown`）監査」へ移動すること（残留リスク：実行中の一時改ざん・復元は検知できない。適用条件：実行中は運用者がタスク定義・保護ファイル・権限を変更しないこと）。
   - 通常権限（`evox2-runner`）での直接 ACPI-WMI Method 2 試行を `ready` 時の初回確認（既知の `WmiOpenBlock` error 5 確認）のみに限定し、定常 `sample` では候補ローカル `Evox2.Common.psm1` の `-ScheduledTaskOnly` で既設 `\Evox2\PModeProbe` タスクを直接起動すること。
2. **現 boot での GPU probe / B3-2 反復起動の個別承認**（運用者が実機画面で Performance および Windows Update インストール・再起動待ちなしを確認した上で取得）。

---

## 3. R3B の最小実行手順

新規ステージ先例：`C:\llama-build\automation\d53r10br3b\`（既存ディレクトリを上書きしないこと）。配置後、必ず全ファイルの SHA-256 を `SOURCE-MAPPING.tsv` と照合する。

### 手順 1: Windows PowerShell 5.1 構文・BOM・`$input` 検査（GPU なし・タスク起動なし）

```powershell
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File C:\llama-build\automation\d53r10br3b\tests\Test-R3A-WindowsPS51Syntax.ps1 -CandidateRoot C:\llama-build\automation\d53r10br3b\candidate-source
```

- 合格条件: `ps_version` が `5.1.*`、`failed == 0`、全 `.ps1`/`.psm1` で `bom == true`, `parse_errors == []`, `dollar_input_count == 0`。

### 手順 2: GPU なし host 起動・終了監査確認 (`host-ready.py`)

```powershell
python.exe -B C:\llama-build\automation\d53r10br3b\candidate-source\diagnostic\host-ready.py
```

- 合格条件: exit 0、`ready.startup_audit.ok == true`、`direct_probe_check.open_result == 5`、`closed.shutdown_audit.ok == true`、`matched_startup == true`、残留プロセス 0、タスク `Ready` / 0 instance。

### 手順 3: GPU なし host 連続 3 点観測 (`host-task.py`)

```powershell
python.exe -B C:\llama-build\automation\d53r10br3b\candidate-source\diagnostic\host-task.py luid_0x00000000_0x0000d853
```

- 注意: boot が `72183` から変化している場合は、`host-task.py` / `single-probe.py` 内の期待 `boot` / `boot_record` を現 boot 実測値と照合・更新してから実行する（無条件流用禁止）。
- 合格条件: exit 0、3 点すべて `total_age_ms <= 1000`、`direct_skipped == true`、`pmode == "Performance"`、`shutdown_audit_ok == true`、`.qpc.jsonl` で全 3 点 `ok == true`、残留 0。

### 手順 4: 現 boot の GPU binding 確認 (`single-probe.py --binding-only`)

```powershell
python.exe -B C:\llama-build\automation\d53r10br3b\candidate-source\diagnostic\single-probe.py --binding-only
```

- 合格条件: exit 0、`wddm_physical_adapters == 1`、SetupAPI / WDDM / HIP BDF (`0000:c5:00.0`) および LUID (`luid_0x00000000_0x0000d853`) の一致。

### 手順 5: B3-2 限定反復試験 (`single-probe.py --repeat`)

- **実行条件**: 手順 1〜4 がすべて PASS、運用者の個別承認済み、空き RAM >= 16 GiB、commit 余裕 >= 16 GiB、イベントカーソル記録済み。
- **コマンド**:
  ```powershell
  python.exe -B C:\llama-build\automation\d53r10br3b\candidate-source\diagnostic\single-probe.py --repeat
  ```
- **停止条件**: 1,000 ms 応答期限超過、`WRITE_AGE` 250 ms 超過、P-MODE 非 Performance / 鮮度失敗、RAM/commit 4 GiB 床違反、GPU 回復失敗（128 MiB 超または 30 秒窓 3 点未成立）、終了時監査失敗、未処置重大イベント発生時は即座に停止して HOLD とする。自動再試行禁止。
- **合格条件**: exit 0、`state == "pass"`、3 回連続の GPU 合成幅 <= 1,000 ms・鮮度 < 4,500 ms・全点 `direct_skipped == true`、回復 3 点成立、元 handle / 複製 handle 解放確認、`host_shutdown_audit_ok == true`、残留プロセス 0、タスク `Ready` / 0 instance、新規重大イベント 0。

---

## 4. 既存 PASS 証跡の再利用範囲

- **再利用可**:
  - R10A-R2 の無害 CPU 4 試験（停止・回復・ロック・出力上限）。
  - R10B-R1 の CPU/GPU 閾値分離、native PDH 値一致、charge `707,146,056 B`。
  - R10B-R2 の既設 PModeProbe タスク 3 点取得実績および単発 GPU probe 実績（ただし現 boot が変化した場合は現 boot binding を再確認）。
- **再利用不可（R3B で再確認必須）**:
  - 案 A 修正後の Windows PowerShell 5.1 構文・COM 動作。
  - 案 A 修正後の GPU なし host 連続観測および B3-2 連続 3 点反復。
  - boot 変更時の旧 boot binding・旧イベントカーソル・旧承認。

---

## 5. 実機未検証事項（R3A オフライン検証との区別）

以下は Linux オフライン環境では実行不能であり、R3B 実機試験まで **未検証** とする：
1. Windows PowerShell 5.1 パーサーによる構文検証（`Test-R3A-WindowsPS51Syntax.ps1`）。
2. Windows Task Scheduler COM (`Schedule.Service`) の実起動および `Get-PModeFixedAudit` での再取得鮮度。
3. 通常権限 `evox2-runner` での初回 `Get-Evox2PModeMetadata -DirectOnly` (`WmiOpenBlock` error 5) および定常 `-ScheduledTaskOnly` の実測所要時間。
4. `PpGpuPdh.cs` の実機コンパイル・native PDH 取得・Dispose。
5. `Release` 時の Win32 所有 handle / 複製 handle 停止・解放および実機メモリ監視（コールド起動 128 MiB / 750 ms、定常 64 MiB 増分）。
6. B3-2 反復時の `\Evox2\PModeProbe` タスク本体ジッタが `GPU_SPAN = 1,000 ms` および `WRITE_AGE = 250 ms` 内に安定収束するか。

---

## 6. 案 A 不成立時の撤退条件

R3B の手順 3（`host-task.py`）または手順 5（`single-probe.py --repeat`）において、重複監査・直接 WMI 反復を除去したにもかかわらず、`\Evox2\PModeProbe` タスク本体（PowerShell プロセス起動＋Method 2＋`state.json` 原子的書込）のジッタによって 1,000 ms 応答期限超過または `WRITE_AGE` 250 ms 超過が再発した場合：
1. **閾値・鮮度条件（1,000 ms / 4,500 ms / 250 ms）を緩和しない。**
2. **無制限の再試行を行わない。**
3. **`.qpc.jsonl`、生 stdout/stderr、イベント差分を保全して HOLD とし、設計文書（`ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md`）の案 B（P-MODE / GPU メモリ観測の独立有界経路分離）へ撤退・移行する。**
