# HIP-I3-C2-D4-A：Windows非モデル監督・controller全切断試験 報告書

- **実施日時**: 2026-11-30T00:28:10+09:00 〜 2026-11-30T00:31:00+09:00（約3分）
- **判定**: **予定された中間状態（`UNCONFIRMED` / `reason="requested local SSH disconnect; remote exit requires recovered evidence"` / controller exit `1`）**
  - D4の最終PASS/FAILは未確定。実機側確認・原ログ回収・独立`replay`はD4-B（別承認）で実施する。
  - 実モデルロードはHOLDを維持する。
- **run_id**: `1e10aae80eec46278a9e30f5a979251c`
- **対象リポジトリ**: `ariera-j/llama.cpp-evox2-windows`
  - `main`: `0a5fa586d352a690e45edbc9a5f6f5ce4de298a3`
  - 累積検証済みSHA: `ce6ce3646d7da98b028447b8f42697c78f26f897`
  - 製品SHA: `a650d641ee99198543697e1e3913c593059721f7`

## 1. 実施結果サマリー

| 項目 | 結果 |
|---|---|
| 事前監査（14ファイル・Python/DLL・SID・reparse・競合0・P-MODE・RAM） | PASS（14/14一致、`COMPETING_PROCS=0`、空きRAM `24.871 GiB`、`P-MODE=Performance`） |
| D4専用capsule (`disconnect-cooperative`) | `2ae7b80b1098ab32e27acceef629e4879a644368ff2a4c19fd69585afb95d307`（schema/契約通過、転送前後一致） |
| `windows_dummy_fault_harness.py controller` | `UNCONFIRMED monitor_source=synthetic`、終了コード `1`（所要約1.89秒） |
| `result.json` | `{"status":"UNCONFIRMED","reason":"requested local SSH disconnect; remote exit requires recovered evidence"}` |
| 切断後の自動再接続・追加SSH/SCP | **未実施**（D4-B承認待ち） |

## 2. 成果物とD4-B引き継ぎ

- [01-preaudit-and-capsule.md](01-preaudit-and-capsule.md)
- [02-disconnect-and-d4b-handoff.md](02-disconnect-and-d4b-handoff.md)
- [capsules/1e10aae80eec46278a9e30f5a979251c.json](capsules/1e10aae80eec46278a9e30f5a979251c.json)
- `runs/1e10aae80eec46278a9e30f5a979251c/`（`fault-capsule.json`, `result.json`, `ssh.stderr.log`, 空の `raw/`）

## 3. 作業統計

- **作業時間**: 約3分（2026-11-30 00:28:10 〜 00:31:00 JST）
- **controller実行時間**: 約1.89秒（`2026-11-30T00:29:53.19` 〜 `00:29:55.08`）
- **SSH/SCP回数**: SSH 3回（うちcontroller内部1回）、SCP 1回、計4回（切断後の追加SSH/SCPなし）
- **手動承認要求回数（`BypassSandbox: true`）**: 4回
- **失敗回数**: 0回（controller終了コード `1` は `UNCONFIRMED` 予定中間状態）
