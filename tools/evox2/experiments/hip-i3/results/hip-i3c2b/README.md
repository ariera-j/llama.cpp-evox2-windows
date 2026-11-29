# HIP-I3-C2-B：Windowsネイティブイベント試験 報告書

- **実施日時**: 2026-11-29T23:09:54+09:00 〜 2026-11-29T23:14:00+09:00（約4分）
- **判定**: **PASS（WindowsNativeイベント試験 1件限定・実モデルロードはHOLD維持）**
- **対象リポジトリ**: `ariera-j/llama.cpp-evox2-windows`
  - `main`: `0a5fa586d352a690e45edbc9a5f6f5ce4de298a3`
  - 累積検証済みSHA: `ce6ce3646d7da98b028447b8f42697c78f26f897`
  - 製品SHA: `a650d641ee99198543697e1e3913c593059721f7`

## 1. 成果物・検証サマリー

| 項目 | 結果 | 詳細ファイル |
|---|---|---|
| C2-Aハッシュ記載不備の訂正記録 | 転記漏れ訂正（実機・B2-1原本は完全一致） | [01-c2a-hash-correction-and-reverify.md](01-c2a-hash-correction-and-reverify.md) |
| 実機14ファイル再照合・実行前監査 | PASS（14/14一致、Python/SID/reparse/競合0確認） | [01-c2a-hash-correction-and-reverify.md](01-c2a-hash-correction-and-reverify.md), [02-preaudit-ssh-and-postcheck.md](02-preaudit-ssh-and-postcheck.md) |
| `WindowsNative` 試験結果 | **1 PASS / 0 FAIL / 0 ERROR / 0 SKIP**（exit 0、0.003s） | [02-preaudit-ssh-and-postcheck.md](02-preaudit-ssh-and-postcheck.md), [windows-native-raw.log](windows-native-raw.log) |
| 終了後残留プロセス確認 | `POST_PROCS=0`（残留なし） | [02-preaudit-ssh-and-postcheck.md](02-preaudit-ssh-and-postcheck.md) |
| C2-C 通常dummy試験 実行条件案 | 作成済み（承認JSON未作成・未転送） | [03-c2c-normal-dummy-plan.md](03-c2c-normal-dummy-plan.md) |

## 2. 合格範囲の限定と未検証事項

- **今回の合格範囲**：`test_run_hip_i3_load.WindowsNative.test_native_manual_auto_and_collision` による、`Local\Evox2I3Load-*` 3イベント（`start`, `stop`, `heartbeat`）のunsignaled新規作成、manual-reset（`start`, `stop`）保持、auto-reset（`heartbeat`）1回消費、および同名衝突拒否の実機確認。
- **未検証（後続工程）**：DACLの全権限列挙・別ユーザーからのアクセス拒否、PID/creation FILETIME照合、通常dummy監督、OpenSSH EOF、lease失効、`TerminateProcess`、実資源監視、実モデルロード（**HOLD維持**）。
- C2-AのZIP（`251cf9a9eb2286da894a26ac6226563267871993f45746b782186c6743b88281`）および `SHA256SUMS` は上書きせず保持している。

## 3. 作業統計

- **作業時間**: 約4分（2026-11-29 23:09:54 〜 23:14:00 JST）
- **SSH回数**: 1回（事前監査・14ファイル再照合・`WindowsNative` 実行・事後プロセス確認を集約）
- **SCP回数**: 0回
- **手動承認回数（`BypassSandbox: true`）**: 1回
- **失敗回数**: 0回
