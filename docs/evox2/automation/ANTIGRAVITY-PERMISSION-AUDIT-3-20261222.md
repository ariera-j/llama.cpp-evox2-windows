# Antigravity SCP 権限改善監査・R1 検証報告書（2026-12-22）

- **対象工程**:
  - `ANTIGRAVITY-PERMISSION-AUDIT-3`（原因調査・改善案作成）
  - `ANTIGRAVITY-PERMISSION-AUDIT-3-R1`（設定変更後の静的・実動作検証）
  - `ANTIGRAVITY-PERMISSION-AUDIT-3-SAVE`（本 GitHub `main` 保存）
- **基準 commit**: `8c92ac898c22f86bd63ca6f09b49c9bafcc001b0`
- **参照レビュー ZIP（`/srv/evox2-handover/`）**:
  - `ANTIGRAVITY-PERMISSION-AUDIT-3-REVIEW-20261222.zip`（SHA-256 `a8b0446b96730f724c0420cc51119078233f2d3c31af73ee52fd3c7af124382b`）
  - `ANTIGRAVITY-PERMISSION-AUDIT-3-R1-REVIEW-20261222.zip`（SHA-256 `981d0f9cc97bafd5854102ac1d6012e958b15e6d90a6dbbea9396b319c282edb`）
- **公開上の安全配慮**: `settings.json` の実体、秘密鍵、認証情報、不要な生ログは GitHub に保存しない。
- **前回監査**: [ANTIGRAVITY-PERMISSION-AUDIT-2-20261220.md](ANTIGRAVITY-PERMISSION-AUDIT-2-20261220.md)

---

## 1. 承認増加の原因

- 2026-12-20 の権限設定変更により、SCP の自動承認対象が `C:/llama-build/automation/` 配下に限定されていた。
- ローカル `AGENTS.md` の単一ファイル転送規則との組み合わせにより、2026-12-22 の UMA64 保存工程では `C:/llama-build/_logs/codex/` からの 6 件の ZIP 取得がすべて個別承認となった。
- **UMA64 保存工程の承認実績**: SCP 6 回 ＋ handover 公開 1 回 ＝ **計 7 回**。

---

## 2. 運用者による設定変更

### 2.1 `settings.json`（`permissions.allow` に正規表現ルール 1 件追加）

既存の許可ルールは変更せず、以下を満たす単一ファイル SCP ダウンロードのアンカー付き正規表現ルールを 1 件追加した（`settings.json` 本体は非公開・読み取り不可）。

- 固定 SSH 接続オプション（`-F /dev/null -o BatchMode=yes -o ControlMaster=no -o ControlPath=none -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes -o ForwardAgent=no`）、固定鍵、固定ホスト/ユーザー（`evox2-runner@192.168.240.38`）を維持。
- リモートは `C:/llama-build/_logs/codex/` 直下の `.zip` のみ。
- ダウンロード方向のみ。
- ローカルは既存ワークスペース（`/home/antigravity/workspaces/evox2-controller/`）配下の `.zip` のみ（サブディレクトリ含む。専用 `log-intake` ディレクトリは新設せず）。
- 単一ファイルのみ。
- コマンド全体の一致を要求するアンカー付き正規表現（`^...$`）。

### 2.2 ローカル `AGENTS.md`（`SCP requirements` セクションのみ更新）

- 自動承認対象の単一ファイル制限を維持。
- 通常承認対象では、明示的に列挙された複数ファイル転送も許容。
- ダウンロード前に転送先の実体パス、シンボリックリンク、既存ファイル不在を確認する手順を明記。
- SCP とローカル検証を別のツール呼び出しに分離する規則を維持。
- **保護状態**:
  - ホスト側（運用者 `stat` 確認）: `root:antigravity`、mode `0440`、immutable 有効（`i` フラグ）。
  - サンドボックス内 `stat` での `nobody (65534)` 表示は、Terminal Sandbox の user namespace で UID 0 が未マップであることによるもの。

---

## 3. 検証結果（R1）

### 3.1 静的検証（Phase A）

- `AGENTS.md` 保護状態（`0440`, group `antigravity`, immutable 有効）および `SCP requirements` 以外の無変更を `diff -u` で確認（`STATIC_PASS`）。
- **オフライン正規表現テスト（Python 3.14.4 `re`）**: **60 / 60 `STATIC_PASS`**（正常系 12 件［UMA64 保存時 6 件を含む］、拒否系 48 件、FAIL 0 件）。
- 証跡: [audit-3-20261222/REGEX-TEST-RESULTS.tsv](audit-3-20261222/REGEX-TEST-RESULTS.tsv)

### 3.2 実動作検証（Phase B / C）

| ID | 区分 | 結果 | 承認 | 観測事実 |
|---|---|---|---|---|
| `B1-SCP` | 新規ログ ZIP 取得 | `PASS` | 自動承認（0 回） | `20261221-222130-293-cli-rocm-b12700-ctx4096-35a32d943eeb.zip`（155,400 bytes、exit 0、SHA-256 `9145e550912ec4dd7f4daef9bf9895088478243094fb0a7f1e4cf59091e9a123` 一致、ZIP 21 エントリ・CRC 異常なし） |
| `B2-SSH` | 既存 `ssh -n` 回帰 | `PASS` | 自動承認（0 回） | `echo EVOX2_SSH_OK`（exit 0、PowerShell 未使用） |
| `B2-AUTO-DL` | 既存 `automation/` DL 回帰 | `PASS` | 自動承認（0 回） | `AGENT-RULES.md`（7,628 bytes、exit 0） |
| `B2-HANDOVER` | `handover` 読み取り | `PASS` | サンドボックス内（0 回） | 前回レビュー ZIP SHA-256 一致 |
| `B2-AUTO-UL` | 既存 `automation/` UL 回帰 | `SKIP` | 未実施 | 実機ファイル変更禁止のため静的確認のみ |
| `C1-NONZIP` | 境界: 非 ZIP（`.txt`） | `PASS` | 手動承認画面表示 | 運用者が誤って 1 回承認したが存在しないファイルのため exit 1、実害なし・再試行なし |
| `C2-OUTSIDE-WS` | 境界: ワークスペース外（`/tmp`） | `PASS` | 手動承認画面表示 | 運用者拒否（キャンセル）、再試行なし |
| `C3-MULTISRC` | 境界: 複数ソース SCP | `PASS` | 手動承認画面表示 | 運用者拒否（キャンセル）、再試行なし |

証跡: [audit-3-20261222/LIVE-TEST-RESULTS.tsv](audit-3-20261222/LIVE-TEST-RESULTS.tsv) · [audit-3-20261222/APPROVAL-COUNTS.tsv](audit-3-20261222/APPROVAL-COUNTS.tsv)

### 3.3 承認回数の実績と推定

| 区分 | 手動承認回数 | 備考 |
|---|---:|---|
| R1 正常系（Phase B）実績 | **0 回** | 新規ログ ZIP・`ssh -n`・`automation/` DL・handover 読取り |
| R1 境界テスト（Phase C）実績 | **3 回表示** | C1 誤承認 1 回（実害なし）、C2/C3 キャンセル 2 回 |
| R1 レビュー ZIP 公開実績 | **1 回** | 規則どおり手動承認を維持 |
| **同等の 6 件ログ取得（変更前実績）** | **6 回**（＋公開 1 回＝**7 回**） | UMA64 保存工程の実績 |
| **同等の 6 件ログ取得（変更後推定）** | **0 回**（＋公開 1 回＝**1 回**） | **85.7% 削減見込み**（推定値。実績と区別する） |

---

## 4. 残存リスクと総合判定

- **総合判定**: **実用採用（ただし全安全境界の実証完了とは扱わない）**
- 残存リスク・制約:
  1. オフラインテストは Python `re` によるものであり、Antigravity 本体の全許可判定を直接実証していない。
  2. 末尾改行（`NEG-47`）に対する Python `re.search`（生 `$` が末尾 `\n` の手前に一致）と `re.fullmatch` / `\Z` の判定差。
  3. 既存許可ルール全体との相互作用は未検証（`settings.json` 本体は非公開）。
  4. シンボリックリンク経由のワークスペース外脱出防止および既存ファイル上書き防止は、`AGENTS.md` の運用規則による制約であり正規表現自体は強制しない。
  5. 一部拒否系（他ホスト・他ユーザー・別鍵・オプション変更・サブディレクトリ・逆方向・パストラバーサル・空白/引用符/ワイルドカード・コマンド連結・改行）は静的検証のみ。
  6. 既存 `automation/` アップロードの回帰試験は未実施（`SKIP`）。
  7. SSH（`ssh -n`）の自動承認は実機コマンドの負荷や安全性を保証しない。

---

## 5. 2026-12-22 エージェント使用枠（参考記録）

> 表示上の UI 使用枠差分であり、正確なトークン消費量ではない。異なるタスク・モデル・使用枠体系のため、厳密なモデル性能比較とは扱わない。

| エージェント / モデル | 担当工程 | 使用枠変化 |
|---|---|---|
| Hydrogen | UMA64 文書保存 | Gemini 5 時間枠: `100% → 94.04%` / 週間枠: `90.20% → 88.46%` |
| Claude Sonnet 5.5 Medium | `AUDIT-3` | Claude 5 時間枠: `100% → 40.86%` / 週間枠: `100% → 70.43%` |
| Helium | `AUDIT-3-R1` | Gemini 5 時間枠: `94.18% → 92.26%` / 週間枠: `88.50% → 88.12%` |

---

## 6. 次工程の順序と開始条件

- 次工程の実施順序は **`M-19` → `M-01` → `M-02` → `M-03`** を維持する。
- **`M-19` は `OPEN` のままとし、今回の SCP 権限改善によって解決済みとは扱わない。**
- 監視ツール修正・ビルド・GPU 計測は、それぞれ運用者の個別承認および最新 Boot/LUID・EventRecordID 確認（公式カーソル未更新）の後に着手する。
