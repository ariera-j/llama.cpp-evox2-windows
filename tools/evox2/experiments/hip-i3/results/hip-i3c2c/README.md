# HIP-I3-C2-C：Windows通常dummy監督試験 報告書

- **実施日時**: 2026-11-30T00:01:06+09:00 〜 2026-11-30T00:06:00+09:00（約5分、日付またぎのため2026-11-30実施）
- **判定**: **PASS（`NON_MODEL_PASS monitor_source=synthetic verified_scope=dummy_supervision`・実モデルロードはHOLD維持）**
- **run_id**: `e255b38bedab46d4b1af0805dc2a716b`
- **対象リポジトリ**: `ariera-j/llama.cpp-evox2-windows`
  - `main`: `0a5fa586d352a690e45edbc9a5f6f5ce4de298a3`
  - 累積検証済みSHA: `ce6ce3646d7da98b028447b8f42697c78f26f897`
  - 製品SHA: `a650d641ee99198543697e1e3913c593059721f7`

## 1. 合格条件の達成状況

| 項目 | 結果 |
|---|---|
| SSH認証条件の事前確認 | PASS（既存 `ssh-agent` + 固定 `SSH_OPTIONS` で接続成功、設定変更なし） |
| 実行前監査（14ファイル・Python・SID・reparse・競合0） | PASS（14/14一致、`COMPETING_PROCS=0`） |
| 承認JSON（`scope=non-model`, `runs=1`） | `90c4839ea60d4ea72e7ad48057583ff45884c3099eb66535da60b45b654ac843`（schema/契約通過、転送前後一致） |
| Controller終了コード | `0`（所要約2.54秒） |
| `behavior=normal` / dummy実終了コード | `0`（`dummy start\r\n`、`elapsed_ms=250`） |
| PID・creation FILETIME一致 | Supervisor `[13128, 134404382426816157]`、Child `[6244, 134404382427897771]` |
| `stop` / `escalation` / `TerminateProcess` | なし（`stop=null`, `terminate=null`, `faults=[]`） |
| 原ログ5ファイル回収・両端SHA-256一致 | PASS（`remote-manifest.json` および実機 `.raw-manifest.json` と全件一致） |
| 独立再判定（`audit_hip_i3_load.py`） | PASS（exit `0`、`result.json` と完全一致） |
| 事後残留プロセス・資源状態 | `POST_PROCS=0`、空きRAM `24.917 GiB`、P-MODE `Performance` |

## 2. 合格範囲の限定

- 本 `NON_MODEL_PASS` は `monitor_source=synthetic`、`verified_scope=dummy_supervision` であり、非モデル監督・SSH/SCP通信・Win32イベント・子プロセス管理の合格に限定する。
- 合成監視値を実機RAM/WDDM/ADLXの実測として扱わない。実モデルの容量判定・故障注入（C2-D1〜D4）・実モデルロードは未検証/HOLDを維持する。

## 3. 詳細記録と成果物

- [01-preaudit-ssh-and-approval.md](01-preaudit-ssh-and-approval.md)
- [02-execution-timeline-and-postcheck.md](02-execution-timeline-and-postcheck.md)
- [e255b38bedab46d4b1af0805dc2a716b.approval.json](e255b38bedab46d4b1af0805dc2a716b.approval.json)
- `runs/e255b38bedab46d4b1af0805dc2a716b/`（`approval.json`, `remote-manifest.json`, `result.json`, `independent-result.json`, `ssh.stderr.log`, `scp.stderr.log`, `raw/{supervisor.jsonl,driver.jsonl,driver-config.json,child.stdout.log,child.stderr.log}`）

## 4. 作業統計

- **作業時間**: 約5分（2026-11-30 00:01:06 〜 00:06:00 JST）
- **controller実行時間**: 約2.54秒（`2026-11-30T00:03:59.58` 〜 `2026-11-30T00:04:02.12`）
- **dummy実行時間**: `250 ms`（`spawn_ms=131075031` 〜 `exit_ms=131075281`）
- **SSH/SCP回数**: SSH 5回（うちcontroller内部1回）、SCP 2回（うちcontroller内部1回）、計7回
- **手動承認回数（`BypassSandbox: true`）**: 6回
- **失敗回数**: 0回（`BypassSandbox: false` 環境で `SSH_AUTH_SOCK` 未公開のため `ssh-add -L` を `BypassSandbox: true` で再実行）
