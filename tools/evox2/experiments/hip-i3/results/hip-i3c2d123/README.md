# HIP-I3-C2-D1〜D3：Windows非モデル監督・故障注入試験 報告書

- **実施日時**: 2026-11-30T00:14:18+09:00 〜 2026-11-30T00:20:00+09:00（約6分）
- **総合判定**: **PASS（D1・D2・D3 全3件 `DUMMY_FAULT_PASS` / `monitor_source=synthetic` / `verified_scope=dummy_fault_supervision`）**
- **HOLD維持**: D4（`disconnect-cooperative`）、実資源監視ライブ接続、実モデルロードは未実施／HOLD維持
- **対象リポジトリ**: `ariera-j/llama.cpp-evox2-windows`
  - `main`: `0a5fa586d352a690e45edbc9a5f6f5ce4de298a3`
  - 累積検証済みSHA: `ce6ce3646d7da98b028447b8f42697c78f26f897`
  - 製品SHA: `a650d641ee99198543697e1e3913c593059721f7`

## 1. ケース別判定サマリー

| ケース | scenario | run_id | controller終了 | 実終了コード | stop理由 | terminate | 独立replay | 事後残留 |
|---|---|---|---:|---:|---|---|---|---|
| **D1** | `eof-cooperative` | `8756ba181b134a1aa62ee2333bcfb4f2` | `0`（3.36s） | `2` | `upstream disconnected` | なし | 一致（`DUMMY_FAULT_PASS`） | `POST_PROCS=0` |
| **D2** | `lease-cooperative` | `04a042e8aa3548b6867a8491a97f8fd8` | `0`（7.34s） | `2` | `upstream lease expired` | なし | 一致（`DUMMY_FAULT_PASS`） | `POST_PROCS=0` |
| **D3** | `lease-hang` | `78888c506c5c4d909f9624c06736c397` | `0`（12.34s） | `125` | `upstream lease expired` | あり（`grace_to_term=0ms`） | 一致（`DUMMY_FAULT_PASS`） | `POST_PROCS=0` |

## 2. 総合合格条件の確認

- D1・D2・D3を承認順に各1回のみ直列実行し、各ケースで事後監査通過後に次ケースへ進んだ。
- 全3ケースで `DUMMY_FAULT_PASS`、`monitor_source=synthetic`、`verified_scope=dummy_fault_supervision`、独立 `replay` 結果JSONバイト一致を確認。
- 全3ケースの原ログ15/15ファイル（各5ファイル）を完全回収し、`remote-manifest.json` および実機 `.raw-manifest.json` とのサイズ・SHA-256一致を確認。
- 既存worktree（`w68`）、ビルド（`build-h3n`, `build-h3t`）、製品ref、実験ref、GitHub、認証・ACL・sandboxは未変更。

## 3. 詳細記録と成果物

- [01-preaudit-and-capsules.md](01-preaudit-and-capsules.md)（事前監査・3 capsule原本情報・転送前後SHA-256）
- [02-execution-timeline-and-postaudit.md](02-execution-timeline-and-postaudit.md)（実行コマンド・時系列集計・事後監査）
- `capsules/`（3 capsule JSON原本）
- `runs/<run_id>/`（各ケースの `fault-capsule.json`, `remote-manifest.json`, `result.json`, `independent-result.json`, `ssh.stderr.log`, `scp.stderr.log`, `raw/*`）

## 4. 承認集約と作業統計

- **承認集約方法**：事前監査1回、3 capsuleの一括SCP転送1回、転送後3件一括SHA-256確認1回、各ケース実行（内部SSH+SCP含む）各1回、各ケース事後監査各1回に集約。
- **作業時間**: 約6分（2026-11-30 00:14:18 〜 00:20:00 JST）
- **ケース別controller実行時間**: D1 約3.36秒 / D2 約7.34秒 / D3 約12.34秒
- **SSH/SCP回数**: SSH 8回（うちcontroller内部3回）、SCP 4回（うちcontroller内部3回）、計12回
- **手動承認回数（`BypassSandbox: true`）**: 9回
- **失敗回数**: 0回（実機・テスト・replay・監査の失敗0回；ローカル集計スクリプト初回で `driver_end` 不在による `StopIteration` 1回のみ修正）
