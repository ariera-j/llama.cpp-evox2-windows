# M-01〜M-03 累積監査記録（A0 / R1 / R2、2026-12-26）

- **基準 `main`（監査実施時）**: `b4f8949635992b6d45ec50b99882c547ba86cea0`（Tree `494cb22f0158384ebfcb8fba2762f2d65bee7aaf`）
- **位置付け**: 本ディレクトリは `M-01-M-03-CUMULATIVE-A0`、`AUDIT-R1`、`AUDIT-R2` の公開用サニタイズ済み監査記録の保存チェックポイントであり、**累積正式配置・正式採用ではない**。
- **現行状態**: `M-03` は **`OPEN`**、正式配置・有人 GPU 検証は **`HOLD`** 維持。Codex 側で `A1` オフライン実装が別工程で進行中（完了未確認）。
- **公式イベントカーソル（未更新）**: **`System 75226` / `Application 49460`**（R2 最終観測水位は `System 80684` / `Application 55106` であり公式カーソルではない）。

## 収録ファイル

| ファイル | 内容 |
|---|---|
| [OPERATOR-DECISIONS-R2.md](OPERATOR-DECISIONS-R2.md) | A0・R1・R2 統合運用者判断票（全項目未決・個別決裁用） |
| [CONSOLIDATED-OPERATOR-DECISIONS.tsv](CONSOLIDATED-OPERATOR-DECISIONS.tsv) | 判断 ID 別・16 項目の構造化一覧（事実/説明/推定/未確認/承認可否/HOLD/影響/バックログ） |
| [CRASH-CORRELATION.tsv](CRASH-CORRELATION.tsv) | `2026-12-19〜20` 異常終了 2 回・`atieclxx.exe` 1000・`qwen4-32k-20261220-005500.log` 照合表 |
| [ROCM-FAILURE-AND-WORKAROUND.tsv](ROCM-FAILURE-AND-WORKAROUND.tsv) | `b13171` ROCm `llama-cli.exe` 異常終了 5 件と `--no-host` 回避ログ照合表 |
| [PROCESS-IDENTITY-R2.tsv](PROCESS-IDENTITY-R2.tsv) | AMD 常駐 4 PID（Boot `80475`）・R2 新規観測 `powershell.exe` PID `14264` の同一性照合表 |
| [TIME-SYNC-FINDINGS-R1.md](TIME-SYNC-FINDINGS-R1.md) / [TIME-SYNC-FINDINGS-R2.md](TIME-SYNC-FINDINGS-R2.md) | `VMICTimeProvider 158` と NTP 未同期・`16384` 秒周期・対 ThinkPad 相対差約 `+10.5〜+11.3 秒` |
| [BACKLOG-CANDIDATES.md](BACKLOG-CANDIDATES.md) | 年明け以降の改善候補（`BL-TIME-01〜03`, `BL-M19-R1-01`, `BL-AUDIT-R1-01〜03`, `BL-HIST-R2-01〜03`） |
| [A0-REPORT.md](A0-REPORT.md) / [A0-EVENT-REVIEW.md](A0-EVENT-REVIEW.md) / [A0-EVENT-AUDIT-SUMMARY.tsv](A0-EVENT-AUDIT-SUMMARY.tsv) / [A0-EVENT-PAGES.tsv](A0-EVENT-PAGES.tsv) | A0 監査報告・イベント範囲・集計表 |
| [R1-REPORT.md](R1-REPORT.md) / [R1-EVENT-REVIEW.tsv](R1-EVENT-REVIEW.tsv) | R1 追加監査報告・15 区分レビュー表 |
| [R2-REPORT.md](R2-REPORT.md) | R2 統合調査報告（R1 `Get-Disk` 待機整合確認含む） |

## 公開境界とサニタイズ

- 個別 WER 原本、`ReportId`/`StorePath` の個別値、マシン SID、秘密情報、写真個人情報、ローカル作業者ホームパス（`<codex-workspace>/`, `<antigravity-workspace>/` へ置換）、ホスト修飾アカウント名（`<interactive-user>`, `<runner-user>` へ置換）、DVR レジストリ GUID（`<dvr-instance-guid>` へ置換）を除外・マスクしている。
- 関連する A0 `tree.txt` 誤作成・復旧（個別承認で 1 件削除・clean 確認）および R1 `Get-Disk` 待機（SSH タイムアウトではなく 17 秒自然終了 exit 1、`kill` 未実行）は各報告書に記録済み。
