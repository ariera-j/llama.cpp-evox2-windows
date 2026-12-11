# 運用者によるWERの限定読み取り

## Application 48719・48720

| 項目 | 証跡 |
|---|---|
| イベント | Event ID 1001、`crashpad_log`、`MicrosoftEdgeUpdate.exe`、`OnLogonLaunchError\|edge-stable`、`0x80070002` |
| イベント側ReportId | `6ee5f33e-c349-4822-b66e-4179b82a471a`（両レコード同一） |
| 原報告ReportIdentifier | `6ee5f33e-c349-4822-b66e-4179b82a471a`（イベント側ReportIdと保存先末尾に一致） |
| 原報告IntegratorReportIdentifier | 運用者の出力に含まれず、欠測 |
| 原報告EventTime | `134414574412669732`（2026-12-11 19:10:41.2669732 JST）、現boot 19:19:26.500 JSTより前 |
| 原報告EXE | `C:\Program Files (x86)\Microsoft\EdgeUpdate\MicrosoftEdgeUpdate.exe` |
| 運用者による出力 | 対象ファイルのTest-PathはTrue。EventType、OriginalFilename、署名項目、AppName/AppPathを報告 |
| 処置 | 現bootより前の同一報告を示す照合結果。Integrator項目は欠測のまま。既存分類を保持し、個別処置承認待ち |

## Application 48727・48728

運用者の対象ファイル確認はTrue。EventTypeは `crashpad_log`、ReportIdentifierは `36124a49-4ddb-4323-864d-49124879e061`（両イベントのReportIdと保存先末尾に一致）。EventTime `134414575535949643` は2026-12-11 19:12:33.5949643 JSTで現bootより前。Microsoft Edge Installer、`setup.exe` 159.0.4402.55、`EdgeInstallerError|msedge`、`0x21f` がイベントの署名と一致。IntegratorReportIdentifierは欠測。既存分類を保持し、個別処置承認待ち。

## Application 48804・48805

運用者の対象ファイル確認はTrue。EventTypeは `crashpad_log`、ReportIdentifierは `72bc9f60-6a51-4596-862b-a776aa33dd91`（両イベントのReportIdと保存先末尾に一致）。EventTime `134414579308324074` は2026-12-11 19:18:50.8324074 JSTで現bootの約35.67秒前。Microsoft Edge Update、`MicrosoftEdgeUpdate.exe`、`OnLogonLaunchError|edge-stable`、`0x80070002` がイベントの署名と一致。IntegratorReportIdentifierは欠測。既存分類を保持し、個別処置承認待ち。

## 出所

運用者提示値を利用。原ファイルの独立読み取りとハッシュ照合は未実施。Application 48866・48867の原報告は限定読み取り依頼中。
