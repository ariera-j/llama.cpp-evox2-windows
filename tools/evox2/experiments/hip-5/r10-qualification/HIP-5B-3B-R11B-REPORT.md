# HIP-5B-3B-R11B 報告書：SSH切断時の停止・回復・証跡保存の限定実装

## 1. PASS／HOLD

- **判定: R11B PASS（オフライン限定実装・検証完了）**
- 本判定は Linux コントローラ上のオフライン実装・検証に限定するものであり、R4 HOLD 解消、Windows 実機適格化 PASS、または HIP-5C 開始許可ではない。

## 2. 固定入力・R11A 成果の照合

| 対象 | 期待値 | 実測値 | 結果 |
| --- | --- | --- | --- |
| `rules-main` HEAD | `a111fd7d32ad23ac30c894899e129a31c4744535` | `a111fd7d32ad23ac30c894899e129a31c4744535` | 一致（clean・無変更） |
| `rules-main` Tree | `76b7231717e4db91ef59f39fce01cf3a322cc2ae` | `76b7231717e4db91ef59f39fce01cf3a322cc2ae` | 一致 |
| `HIP-5B-3B-R11A-REVIEW-20261209.zip` | `14086a3f6a84176479248264e270553744d850cb874d90218b0ccaf311aa8cc4` (181,524 B, 0640, `evox2-handover`, 49件) | 同値 | 一致 |
| `HIP-5B-3B-R10B-R4-RECOVERY-DESIGN-20261208.zip` | `eb12d36fab450bb286a177a68a69ef21961d7af42c01ac328dd3b373e1428512` (16,486 B) | 同値 | 一致 |
| R11A `pp-source/` (9ファイル) | R11A とバイト単位一致 | `mismatches: []` (9/9一致) | 完全保全 |

新規作業領域 `work/hip-5b-3b-r11b-20261209/` を使用し、R11A 成果物および `rules-main` は変更していない。

## 3. 採用した単発起動構成

- `RECOVERY-DESIGN` 方式 A（SSH 制御型単発実行）を採用。
- 6 層を明確に分離：
  1. 外側 SSH 制御セッション（有限の単発 `Invoke-PpConnection.ps1 -ExternalLease` 実行＋1秒周期 heartbeat）
  2. Windows 側単発起動入口（`Invoke-PpConnection.ps1`: Win32 `CreateProcessW` による独立プロセス生成・`launch-isolation.json` 記録）
  3. connector (`connect.py`) と R1 supervisor (`run_pp.py` / `supervisor.py`) 間の内部制御 pipe
  4. observer（`gpu-host`, `presence`, `events` — 既存実装・閾値・P-MODE 経路は無変更）
  5. PP-A0 worker（R11A `pp-source` 無変更）
  6. 停止・回復・ローカル証跡保存（`outcome.json`, `external-lease-summary.json`, `census-audit.json`, `journal.jsonl`, 両 lock 保全）
- 通常権限 `evox2-runner` のみを使用。新規サービス・常設 daemon・スケジュールタスク・管理者権限・権限緩和は一切採用していない。

## 4. 外側 SSH と Windows 内部監督の寿命分離方式

- `Invoke-PpConnection.ps1 -ExternalLease` が Win32 `CreateProcessW` を呼び出し、`bInheritHandles = false`、`DETACHED_PROCESS (0x00000008) | CREATE_NEW_PROCESS_GROUP (0x00000200)` に加えて `CREATE_BREAKAWAY_FROM_JOB (0x01000000)` を試行する。
- 親の SSH Job Object が breakaway を拒否した場合（`ERROR_ACCESS_DENIED` 等）は `launch-isolation.json` に `breakaway_succeeded=false` と Win32 エラー番号を正直に記録した上で `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP` でフォールバック起動する（単なるバックグラウンド起動で切断後生存を保証したとは扱わない）。
- detached モード時の `connect.py` は SSH 側ランチャー PowerShell を必須生存親にせず（`parent=None`）、ローカルの `connector` / `r1` / `gpu-host` / `presence` / `worker` の監視を維持する。

## 5. Lease の設計値、失効、停止契約

- 実装モジュール: `candidate-source/live/external_lease.py` (`pp-a0-external-lease-v1`)
- 設計値: **更新周期 `1,000 ms` (`EXTERNAL_LEASE_RENEW_MS`)、最大失効時間 `5,000 ms` (`EXTERNAL_LEASE_EXPIRY_MS`)**（Windows 単調時刻 `tick()` 基準）。既存の内部 R1 lease・observer 鮮度・worker wall (60 s) を置き換えない。
- 拘束と拒否:
  - `run_id`, `generation` (`[A-Za-z0-9_-]{8,64}`), `token`（32 B 乱数、環境変数 `PP_A0_EXTERNAL_LEASE_TOKEN` 経由・SHA-256 照合）に拘束。
  - 単調増加 `seq` を要求し、古い `seq`・再送・別 `run_id`・別世代・不正 token を拒否・計数。
  - 初回許可前の worker 起動を禁止。
  - クリーン終了時は `revoke.json` による明示的 EOF 通知、急断時は `5,000 ms` 期限失効で不可逆失効。
  - 一度失効・revoke した lease の復活を禁止。stop 後の新規 `start` を禁止。自動再接続・自動再実行なし。

## 6. 回復観測継続・HOLD・lock 保全

- 外側制御喪失と真の内部 pipe EOF (`connected=False`) を明確に分離：
  - 外側制御喪失時は `connect.py` が内部 pipe を閉じずに `{"kind": "external_stop", "reason": ..., "capture": now}` を送信し、`Gate.external_stop()` が不可逆 stop ラッチを発火する。
  - `pre` 中は即時 `hold`、`running` 中は所有 handle（必要に応じ複製 handle）で worker を停止して `post` へ遷移、`post` 中は `post` を維持して元の 30 秒窓内で生存 observer による 3 点連続回復（2.5 秒以上間隔・RAM/commit 16 GiB・GPU +128 MiB・P-MODE・boot・presence・イベント差分）を継続記録する。
  - 回復 3 点が成立しても `stop_tick is not None` のため `Gate` は必ず `hold` で終了し、決して `pass` にならない。`outcome.json` に `post_clean`, `recovery_points`, `external_control_lost` を記録し、`pp-a0-admission.lock` と `pp-a0-connection.lock` の両方を保全する。
  - 真の内部 pipe EOF (`connected=False`)、observer 喪失、回復期限超過では従来通り回復未確認 (`post_clean=false`) の `hold`＋両 lock 保全となる。

## 7. 変更ファイルと差分

R11A からの変更・追加は最小限の **5 ファイルのみ**（R11A `pp-source/` 9 ファイルは無変更）。

| ファイル | 区分 | 変更概要 |
| --- | --- | --- |
| `candidate-source/live/external_lease.py` | 新規 | 外側制御 lease (`ExternalLeaseController`, `FileLeaseChannel`, `write_lease_frame`) |
| `candidate-source/r1/supervisor.py` | 修正 | `external_stop_tick` と `Gate.external_stop()` を追加（真の内部 EOF 契約は無変更） |
| `candidate-source/r1/run_pp.py` | 修正 | `apply_frame` に `external_stop` 処理を追加、`outcome.json` に `post_clean` / `recovery_points` / `external_control_lost` を追加（R11A 内部証跡は完全維持） |
| `candidate-source/live/connect.py` | 修正 | `external_lease` ポーリング、`external_stop` 送信と内部 pipe 維持、`external-lease-summary.json`・`r1_recovery` 保存、切断時不可逆 HOLD・lock 保全、`--external-lease-dir` CLI オプション追加 |
| `candidate-source/live/Invoke-PpConnection.ps1` | 修正 | UTF-8 BOM 付き・`$input` 未使用。`-ExternalLease` 独立単発起動（Win32 `CreateProcessW`＋1秒 heartbeat＋`launch-isolation.json`＋`revoke.json`）を追加 |

差分ファイル: `diffs/candidate-source-r11a-to-r11b.diff`, `diffs/candidate-source-r4-to-r11b.diff`, `diffs/pp-source-r9-to-r11b.diff`

## 8. RECOVERY-DESIGN 15 件の対応結果

- 原本 `test_recovery.py`（真の内部 pipe EOF 経路）: **15/15 現行ベースライン一致**（`baseline_errors: 0`、真の内部 EOF 時の `cut_with_three_available_points` は引き続き `["hold", 0]` を維持）。
- 方式 A（外側制御喪失＋内部観測生存）対応試験 `r11b:option_a_cut_with_three_available_points`: **`["hold", 3]`, `post_clean=true`** を達成し、設計差 1 件を解決しつつ不可逆 HOLD・lock 保全を維持することを確認。

## 9. 新規故障注入試験

`tests/test_r11b_external_lease.py`（実行ログ `tests/r11b_external_lease.jsonl`）: **19/19 PASS**。

- 方式 A `cut_with_three_available_points` 解決 (`["hold", 3]`)、真の内部 EOF 不変 (`["hold", 0]`)、正常単発 PASS＋lock 解放、起動前 lease 失効、開始直前 revoke、実行中外側 EOF 通知（内部 pipe 維持）、急断時 5,000 ms 単調失効、回復中切断、古い/再送 `seq` 拒否、異 run ID/世代/token 拒否、stop 後 lease 復活禁止、stop 後新規 start 禁止、observer 欠測、30 秒回復期限超過、終了時監査不能、outcome 書込み失敗時 lock 保全、再接続 `recover` 元 run バイト不変＋再起動拒否、R11A `internal-census-v1` ゲート維持、`Invoke-PpConnection.ps1` 静的検査（UTF-8 BOM・`$input` 不在・Win32 フラグ）。

## 10. R11A 内部証跡関連回帰

`tests/run_all_r11b_regressions.py`（実行ログ `tests/r11b_regressions.log`）:

- R11A `pp-source/` 同一性検査: **9/9 ファイル SHA-256 完全一致**（C++ 単体試験 9/9 は R11A 証跡を再利用）
- R11A 内部証跡検証: **43/43 PASS**
- 旧 DLL 外部観測 17 件回帰: **17/17 ベースライン一致**（`baseline_errors: 0`）
- RECOVERY-DESIGN 15 件原本回帰: **15/15 ベースライン一致**（`baseline_errors: 0`）
- 既存監督・接続ユニット試験回帰: **41/41 PASS**

## 11. Windows 固有の未検証事項

- Windows OpenSSH (`sshd.exe`) 切断後の独立プロセス寿命および `CREATE_BREAKAWAY_FROM_JOB` の実挙動（OS Job Object 制約の有無）。
- Windows 実機での実 lease 失効時間・停止時間・所有 handle / 複製 handle 動作・ローカル回復観測と証跡保存。
- Windows PowerShell 5.1 パーサーおよび C# `Add-Type` P/Invoke の実機実行。
- R11A から継続する Windows SDK / AMD Clang ビルド、`K32EnumProcessModules` / QPC 実動作、`PinnedFileGuard` と Windows loader の互換性、実機 CRT/UCRT/OpenMP pin、および Windows Update 再起動後の現 boot 状態。

## 12. R11C／R11D への引き継ぎ手順

詳細は [handover/R11C-R11D-WINDOWS-HANDOVER.md](handover/R11C-R11D-WINDOWS-HANDOVER.md) を参照。現 boot 再確認 -> R11C 新規隔離 stage ビルド・静的検査・PS5.1 検査・閉包 pin 確定 -> R11D 前半 無害 CPU worker（正常単発＋単発接続のみの実 SSH 切断 1 回） -> R11D 後半 `small-2-valid` 単発の順で個別承認を得て実施する。

## 13. 実施しなかった作業

- EVO-X2 への SSH/SCP、Windows 実機操作、GPU probe / PP-A0 起動、EXE ビルド、性能計測。
- R9 / R11A 既存成果物・`pp-source` の変更、GPU 観測条件・P-MODE 経路・安全閾値の変更。
- 管理者権限取得、新規サービス・常設 daemon・スケジュールタスク追加、Windows 設定変更、汎用監視基盤開発、製品統合、GitHub push、R11C の自動開始。
