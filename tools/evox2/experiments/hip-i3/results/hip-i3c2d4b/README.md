# HIP-I3-C2-D4-B：全切断後の実機終了確認・原ログ回収・独立再判定 報告書

- **実施日時**: 2026-11-30T00:36:51+09:00 〜 2026-11-30T00:40:00+09:00（約3分）
- **D4最終判定**: **PASS（D4-A予定 `UNCONFIRMED` -> 回収・実機確認・独立 `replay` により `DUMMY_FAULT_PASS` / 実機終了・資源回復確認）**
- **HOLD維持**: 実資源監視ライブ接続、実モデルロードは未実施／HOLD維持
- **対象run_id**: `1e10aae80eec46278a9e30f5a979251c`
- **対象リポジトリ**: `ariera-j/llama.cpp-evox2-windows`
  - `main`: `0a5fa586d352a690e45edbc9a5f6f5ce4de298a3`
  - 累積検証済みSHA: `ce6ce3646d7da98b028447b8f42697c78f26f897`
  - 製品SHA: `a650d641ee99198543697e1e3913c593059721f7`

## 1. D4最終合格条件の達成状況

| 項目 | 結果 |
|---|---|
| D4-Aで予定された `UNCONFIRMED` 成立 | 確認済み（`reason="requested local SSH disconnect; remote exit requires recovered evidence"`、D4-A成果物未変更） |
| 実機側で対象dummyの `start` 成立 | 確認済み（`ticks_ms=132629000`、`driver_ready` 成立） |
| 停止理由が固定契約と一致 | 確認済み（`upstream disconnected`） |
| `stop` / `stop_set` / grace内協調終了 | 確認済み（`stop=132629937`, `stop_set=[132629937]`, `exit=132629953`, `stop->exit=16ms` < `grace_ms=5000`） |
| `child` 実終了コード `2`・`TerminateProcess` なし | 確認済み（`actual_exit=2`, `terminate=null`） |
| PID・creation FILETIME一致 | 確認済み（Supervisor `[3796, 134404397964295019]`、Child `[2712, 134404397966848476]`） |
| `supervisor_error` / `operator_required` なし | 確認済み（0件） |
| 対象supervisor・child終了確認・残留プロセスなし | 確認済み（`POST_PROCS=0`） |
| 実機資源回復 | 確認済み（空きRAM `24.894 GiB` >= 事前 `24.871 GiB`、Commit `8.980 GiB` <= 事前 `9.021 GiB`、P-MODE `Performance`） |
| 原ログ5/5完全回収・manifest・SHA-256一致 | 確認済み（実機 `.raw-manifest.json` SHA `4612cf...` と回収側完全一致） |
| 固定 `replay` 判定 | **PASS**（exit `0`、`DUMMY_FAULT_PASS`, `scenario=disconnect-cooperative`, `monitor_source=synthetic`, `verified_scope=dummy_fault_supervision`） |

## 2. 未取得・未確認項目

- **Supervisor自身の実終了コード**：SSH切断後の終了のため直接取得不可（**未取得**）。`POST_PROCS=0` によりプロセス終了は確認済み。
- **Namedイベント残存確認**：`OpenEventW` プローブは文字列内の二重バックスラッシュにより Win32 エラー `123`（`ERROR_INVALID_NAME`）を返したため **未確認**（Session 0 の `POST_PROCS=0` は確認済み）。

## 3. 詳細記録と成果物

- [01-post-disconnect-audit-and-recovery.md](01-post-disconnect-audit-and-recovery.md)
- [02-timeline-replay-and-verdict.md](02-timeline-replay-and-verdict.md)
- [remote-manifest.json](remote-manifest.json)、[independent-result.json](independent-result.json)
- `raw/`（`supervisor.jsonl`, `driver.jsonl`, `driver-config.json`, `child.stdout.log`, `child.stderr.log`）

## 4. 作業統計

- **作業時間**: 約3分（2026-11-30 00:36:51 〜 00:40:00 JST）
- **SSH/SCP回数**: SSH 1回、SCP 1回、計2回
- **手動承認回数（`BypassSandbox: true`）**: 2回
- **失敗回数**: 0回（`OpenEventW` プローブの Win32 `123` は未確認として記録）
