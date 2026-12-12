# HIP-5C-2C-B HOLD・安全監督記録と保全先

B-3〜B-5 で発生した HOLD および初期手順不整合の記録。旧 HOLD 原本・lock は変更せずそのまま保全している。

## 1. B-3 で発生した HOLD・初期手順不整合

| 事象 | 発生箇所 | 原因・観測事実 | 保全先 | 再開・解消条件 |
|---|---|---|---|---|
| **B3-2 適格化初回〜3回目 HOLD** | B-3 `b3-2` | 新規 EXE/probe の初回起動遅延に伴う `resource sample missing` および `required producer stale`（OS/Defender 初回スキャンは推定要因であり直接因果は未確定）、初期手順時の `runtime_env` 不一致、`ExternalLease` heartbeat 接続不整合、SSH 起動時の環境変数未設定 | `/srv/evox2-handover/HIP-5C-2C-B-3-REVIEW-20261212.zip` (`b3-2/b3-2-attempt{1..3}-hold.json`) および実機保全領域 | 既存監督・安全閾値・期限を変更せず、確立済み 6 環境変数・`ssh_control_driver.py`・`ExternalLease`・`check/recover` 正式手順で再実行し 4 回目 (`d53c2cb3r3`) で B3-2 PASS |
| **診断版・通常試作版の初回起動 HOLD** | B-3 `diag-small-valid-r2`, `norm-small-valid` | 新規ビルド EXE 初回起動時の遅延（推定要因: OS/Defender 初回スキャン、因果未確定）により監督タイムアウト/HOLD | `/srv/evox2-handover/HIP-5C-2C-B-3-REVIEW-20261212.zip` (`holds/diag-first-launch-hold/`, `holds/norm-first-launch-hold/`) および実機原本・両 lock 保全 | 既存閾値無変更のまま、旧 HOLD 原本・lock を保全した上で新規 run ID・個別承認により再開し 7/7 PASS |

## 2. B-4 / B-5 で発生した HOLD・補助確認不整合

| 事象 | 発生箇所 | 原因・観測事実 | 保全先 | 再開・解消条件 |
|---|---|---|---|---|
| **B-4 初回 baseline スキャン HOLD** | B-4 `ab-a-baseline` | 初回起動時のスキャン遅延による HOLD（その後 WER 再掲 39 件 `Application 49420–49458` を `EventAudit` 39/39 一致で承認処置し `75226 / 49458` へ拘束） | `/srv/evox2-handover/HIP-5C-2C-B-5-REVIEW-20261212.zip` (`history/ab-a-baseline-r1/`, `executable-and-hold-locks-*.txt`) および実機 | 承認処置後に新規 run ID で再実行し A1/B1 PASS |
| **B-5 B2 起動前補助 P-MODE 読取り失敗** | B-5 B2 起動前 | 直接モジュール読み込みが既定のスクリプトポリシーで拒否され、`RemoteSigned` 読み込み後の単独呼び出しもトレース変数未初期化で停止 | B-5 `REPORT.md` および実機ログ | 既存の正式 P-MODE observer (`ready/sample/shutdown`) で確認を完了し、正式 `check` に続けて承認済み B2 を 1 回起動して PASS |

## 3. 再利用可能な正式手順（今回監督ツール追加開発なし）

- 確立済みの 6 環境変数設定、`ssh_control_driver.py`、`ExternalLease`、`check` / `recover` の実行手順をそのまま維持する。
- 既存監督コード（`d53c2cb3r3/candidate-source`）、安全閾値、期限は一切変更しない。
