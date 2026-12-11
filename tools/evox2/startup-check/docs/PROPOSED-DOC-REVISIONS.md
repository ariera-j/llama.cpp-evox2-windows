# KNOWN-ISSUES.md / RUNBOOK.md 最小改訂案（未承認・レビュー用提案）

> **重要**: 以下はレビュー用の改訂案であり、本工程では `rules-main`（GitHub `main`）への反映は行っていない。実機での新 WER 一括読み取り方式の運用は、運用者のレビューおよび明示承認後にのみ開始する。

## 1. `docs/evox2/automation/KNOWN-ISSUES.md` への追記・改訂案

### 節: `通常権限で取得できない WER 情報の運用者による読み取り専用補完手順`（改訂候補）

- **現行維持事項**:
  - WER フォルダの ACL 変更、`evox2-runner` への管理者権限付与、WER 設定・サービス変更、ファイル削除は禁止を維持する。
  - 読み取り承認はイベント個別処置承認ではない。
- **限定一括読み取り候補（承認後有効化）**:
  1. 事前点検で Event ID 1001 原 XML から `ReportId`、`StorePath`、`RecordID` を抽出し、既存台帳照合後の対象を同一 `ReportId`/`StorePath` 単位で重複排除して固定一覧（`wer-targets.json`）を生成する。
  2. 運用者に全対象ファイルの絶対パスと対応 `RecordID` を提示し、明示的な承認（`-InteractiveConfirm` または対象一覧 SHA-256 一致）を得た固定一覧のみを `Read-Evox2WerLimited.ps1` で読み取る。
  3. 読み取り直前にパストラバーサル、UNC、reparse point、ワイルドカード、許可ルート外を拒否し、必要項目のみ抽出する。`IntegratorReportIdentifier` 等の欠測は `null` として保持し、別識別子で補完しない。

## 2. `docs/evox2/automation/RUNBOOK.md` への追記案

### 節: `無人計測の run 単位の停止手順` / `事前確認`

- 日々の開発再開時は、運用者が手動で `Invoke-Evox2StartupCheck.ps1 -ManifestPath <manifest.json>` を実行し、事前情報（OS/boot、更新状態、RAM/GPU、DXGI/LUID、P-MODE、SSH、競合プロセス、イベント差分、WER 対象、固定入力 SHA-256、Git 状態）を収集した上で、サニタイズ済みレビューコピーを Codex へ渡す運用を選択できる。
- 本ツールは情報収集専用であり、既存の `EventAudit`、B3-2 適格化、正式 `check`、`lease`、回復監視、終端監査を代替しない。
