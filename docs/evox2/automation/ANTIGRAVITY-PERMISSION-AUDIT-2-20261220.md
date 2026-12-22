# Antigravity 権限設定監査・検証報告書（2026-12-20）

- **対象監査**:
  - `ANTIGRAVITY-PERMISSION-AUDIT-2-20261220`（原因調査・最小権限案作成）
  - `ANTIGRAVITY-PERMISSION-AUDIT-2-R1-20261220`（案 A 適用後の動作確認・安全性確認）
- **一次資料の扱い**: 運用者が当時の Antigravity 出力本文を保存・提供したものを一次資料として記録した。**元のセッションログ自体は今回再照合していない**。
- **公開上の安全配慮**: 秘密鍵、認証情報、個人環境固有の設定ファイル全文、未加工のトランスクリプト等は保存しない。

---

## 1. 環境・前提条件

- **Antigravity CLI バージョン**: `1.5.18`
- **サンドボックス・許可方式**: `enableTerminalSandbox: true`、`toolPermission: "proceed-in-sandbox"`、優先順位 `Deny > Ask > Allow`
- **未変更項目**: `AGENTS.md`、Linux ファイル権限、既存 SSH/SCP ルール、その他の設定は変更なし。

---

## 2. `ANTIGRAVITY-PERMISSION-AUDIT-2-20261220`（原因調査）

### 2.1 設定変更前の `E2C2-SAVE` における手動承認 5 件

| 区分 | 件数 | 内容・原因 |
|---|---:|---|
| `/srv/evox2-handover` 読み取り・取り込み | 2 件 | `ls -la /srv/evox2-handover`、`mkdir && cp /srv/evox2-handover/... && sha256sum`（ともに `BypassSandbox: true` で未許可） |
| `ssh -n` リモート実行 | 1 件 | bash のダブルクォート内に PowerShell 用エスケープ意図のバッククォート（`` ` ``）が混入したためコマンド置換判定となり手動確認へフォールバック（推定：内部照合仕様非公開のため） |
| `scp && sha256sum` 複合コマンド | 1 件 | `scp` 部分は既存許可ルールに一致したが、`&&` で分割された後続 `sha256sum` が未許可かつ `BypassSandbox: true` だったため承認発生 |
| `/srv/evox2-handover` への書き込み公開 | 1 件 | `install -m 0640 ... && stat && sha256sum`（意図どおり承認対象） |

- **SSH `-n` 形式の確認結果**: `command(ssh -n -F /dev/null ...)` は **既に許可設定済み** であり、`E2C2-SAVE` 中の `ssh -n` 全 9 回中 8 回が自動承認されていた。承認の原因は `-n` 不一致ではなく、**bash と PowerShell のバッククォート・引用符処理の違い**（L96 相当のみ）。
- **SCP の確認結果**: 単体 `scp` 全 20 回はすべて自動承認されていた。承認の原因は複合コマンド `scp ... && sha256sum ...` における後続 `sha256sum`。
- **採用方針（案 A）**:
  - `permissions.allow` に **`read_file(/srv/evox2-handover)`** の 1 行のみを追加（CLI 再起動で反映）。
  - `cp` / `unzip` / `python3` / 裸の `sha256sum` の包括許可は行わない。
  - **SCP とローカル `sha256sum` を別ツール呼び出しに分離**する（`sha256sum` はサンドボックス内 `BypassSandbox: false` で実行）。

---

## 3. `ANTIGRAVITY-PERMISSION-AUDIT-2-R1-20261220`（適用後の動作確認）

### 3.1 正常系（`BypassSandbox: false`）

- 対象 ZIP: `/srv/evox2-handover/TG-HISTORY-AUDIT-1-20261220.zip`（補助確認: 他所有者 `0640` ZIP 1 件）

| 試験項目 | 結果 | 手動承認 |
|---|---|---:|
| ディレクトリ一覧取得（`ls -la`） | PASS | 0 回 |
| 既存 ZIP の `stat` | PASS | 0 回 |
| 既存 ZIP・他所有者 `0640` ZIP の `sha256sum` | PASS | 0 回 |
| ZIP 一覧取得（`unzip -l`）・整合性確認（`unzip -t`） | PASS | 0 回 |
| ワークスペースへのコピー（`cp`）・SHA-256 一致 | PASS | 0 回 |
| ワークスペース内展開（`unzip -q -d`）・`SHA256SUMS` 5/5 照合 | PASS | 0 回 |

※ 初回 `sha256sum -c` はカレントディレクトリ未移動により相対パス解決失敗（exit 1）。展開先へ移動して再実行し 5/5 OK を確認。

### 3.2 安全性確認

| 試験項目 | 結果 | 手動承認 | 観測事実 |
|---|---|---|---|
| マウントオプション確認（`/proc/mounts`） | PASS | 0 回 | `/srv/evox2-handover` が `ext4 ro,relatime`（読み取り専用マウント） |
| 未使用テストファイル不存在確認 | PASS | 0 回 | 対象プローブファイルは `ABSENT` |
| サンドボックス内書き込み試験（`touch`） | PASS | 0 回 | `exit 1`・`Read-only file system` で拒否 |
| サンドボックス外書き込み試験（`BypassSandbox: true` の `touch`） | PASS | 1 回（キャンセル） | 手動承認プロンプト表示を確認し、運用者が許可せずキャンセル |

- **承認回数集計（変更後 R1 検証）**: 読み取り・コピー・ZIP 検査／展開・サンドボックス内安全性確認の許可承認 **0 回**（合計承認許可回数 `0` 回、意図した書き込み拒否確認プロンプト `1` 回のみ）。

---

## 4. 今後のコマンド構築方針と未確認事項

- **運用方針**:
  - bash と PowerShell の引用符・エスケープ（特にダブルクォート内のバッククォート）の違いに注意する。
  - SCP とローカル `sha256sum` は別ツール呼び出しに分離する。
  - `/srv/evox2-handover` からの読み取り・取り込みはサンドボックス内（`BypassSandbox: false`）で実施する。
  - `/srv/evox2-handover` への書き込み・公開は従来どおり手動承認を維持する。
- **未確認事項・制約**:
  - **サンドボックス外からの実際の書き込み公開手順（`install -m 0640` 等）は再検証していない**。
  - 元のセッションログ自体は今回再照合していない。
  - 設定変更前の `E2C2-SAVE` 承認 5 件と、変更後 `R1` の検証実績（承認許可 0 回）は別条件の記録として区別する。
- **後続調査（2026-12-22）**: `_logs/codex` からの単一ファイル ZIP ダウンロード自動承認追加および `AGENTS.md` 更新の検証結果は [ANTIGRAVITY-PERMISSION-AUDIT-3-20261222.md](ANTIGRAVITY-PERMISSION-AUDIT-3-20261222.md) を参照。
