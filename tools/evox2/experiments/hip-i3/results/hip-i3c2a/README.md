# HIP-I3-C2-A：Windows非モデル監督試験 準備・固定成果物配置 報告書

- **実施日時**: 2026-11-29T22:43:46+09:00 〜 2026-11-29T22:56:00+09:00（約12分）
- **判定**: **GO（準備完了・非モデル実機試験および実モデルロードは未実施/HOLD）**
- **対象リポジトリ**: `ariera-j/llama.cpp-evox2-windows`
  - `main`: `0a5fa586d352a690e45edbc9a5f6f5ce4de298a3`（`rules-main` HEADおよびGitHub `refs/heads/main`と一致）
  - 累積検証済みSHA（`codex/b12651-rocmfp4-hip3a-20261129`）: `ce6ce3646d7da98b028447b8f42697c78f26f897`
  - 製品SHA（`codex/vulkan-manifest-cpu-variants-20261124`、変更禁止）: `a650d641ee99198543697e1e3913c593059721f7`

## 1. 成果物・検証サマリー

| 項目 | 結果 | 詳細ファイル |
|---|---|---|
| レビュー済みZIP展開・SHA-256照合 | PASS（B2-1: 27/27、B1-1: 21/21） | [01-zip-and-file-sha256-verification.md](01-zip-and-file-sha256-verification.md) |
| Python構文検査・オフラインテスト | PASS（57 PASS / 1 SKIP、model入口exit 3拒否） | [02-offline-mock-verification.md](02-offline-mock-verification.md) |
| EVO-X2 Python・PS5.1・SID確認 | PASS（CPython 3.14.9 64-bit、SHA一致） | [03-evox2-runtime-and-ssh-check.md](03-evox2-runtime-and-ssh-check.md) |
| Staging・出力先 ACL・reparse監査 | PASS（reparseなし、既存成果物上書きなし） | [04-staging-acl-and-reparse-audit.md](04-staging-acl-and-reparse-audit.md) |
| 固定ツール転送（14ファイル）・前後SHA | PASS（全14件の転送前後SHA-256一致） | [05-transfer-manifest-and-sha256.md](05-transfer-manifest-and-sha256.md) |
| 実機健全性・固定リポジトリ確認 | PASS（`w68`/`h3n`/`h3t`/P-MODE=Performance） | [06-host-health-and-fixed-refs.md](06-host-health-and-fixed-refs.md) |
| C2-B〜C2-D4 実行条件案 | 作成済み（承認JSON未作成・未転送） | [07-c2b-to-c2d4-test-plan.md](07-c2b-to-c2d4-test-plan.md) |
| 未確認事項・HOLD範囲 | 明記済み | [08-unverified-items-and-hold-scope.md](08-unverified-items-and-hold-scope.md) |

## 2. 非変更・禁止事項遵守の確認

- 既存worktree `C:\llama-build\automation\w68`（HEAD `ce6ce3646d7da98b028447b8f42697c78f26f897`、clean）および `llama.cpp-evox2-windows`（HEAD `a8b8a6ffd4e74f50de9d9d9a1704c47f38c3f959`、clean）は未変更。
- 既存ビルド `build-h3n`、`build-h3t`、製品ref、実験ref、GitHubリモート、OS/SSH設定、ACL、sandbox設定はすべて未変更。
- `WindowsNative` unittest、supervisor/dummy実機起動、故障注入、`Get-HipI3PreAudit.ps1` 実行、GPU演算/割当、モデルロード、ビルド、pushは一切実施していない。

## 3. 作業統計

- **作業時間**: 約12分（2026-11-29 22:43:46 〜 22:56:00 JST）
- **SSH回数**: 8回
- **SCP回数**: 1回（14ファイルを明示指定で一括転送）
- **SSH/SCP合計**: 9回
- **手動承認回数（`BypassSandbox: true`）**: 9回
- **失敗回数**:
  - 外側コマンド非ゼロ終了: 2回（読み取り確認時の `-ExecutionPolicy RemoteSigned` 未指定1回、`Get-Evox2PModeMetadata` のモジュール参照先違い1回）
  - 内側コマンド構文エラー: 2回（OpenSSH経由PowerShell平文内の `python -c` 二重引用符剥離によるSyntaxError、いずれも後続の読み取り確認で解消）
  - 成果物照合・オフラインテスト・ディレクトリ作成・SCP転送・転送後SHA照合の失敗: 0回
