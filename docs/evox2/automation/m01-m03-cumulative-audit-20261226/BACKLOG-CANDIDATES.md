# バックログ候補一覧（年明け以降・今回未実施）

> 以下の項目はすべて **将来の検討候補** であり、今回の R2 では実装・設定変更・自動除外ルール追加を一切行っていない。

| ID | 区分 | 候補内容 | 背景（A0/R1/R2 根拠） | 制約・注意事項 |
|---|---|---|---|---|
| `BL-TIME-01` | 時刻同期 | `SpecialPollInterval`（現在 `16384` 秒）や `W32Time` 起動方式（現在 `Manual`）、または計測開始前の定型同期手順の見直し検討 | 12/21 以降未同期・対 ThinkPad 約 `+11 秒` 進み。計測中の突発負方向ステップ（`-10〜-20 秒`）防止 | 強制同期・設定変更は別途運用者承認が必要 |
| `BL-TIME-02` | 時刻同期 | `startup-check`（起動時点検）への直近 Event `35`・`Kernel-General 1`・対コントローラー時刻差の読み取り専用表示追加 | 運用者の目視確認だけでは秒〜十数秒単位のドリフトを検知しにくい | 読み取り専用表示のみ |
| `BL-TIME-03` | イベント監査 | `Microsoft-Windows-Time-Service 158`（`VMICTimeProvider`）の厳密 XML 条件分類と、NTP 同期健全性確認の分離設計 | 現行厳格 EventAudit では仕様ログ `158` で毎回 HOLD 誘発。NTP 未同期問題と混同しやすい | 一括除外・`VMICTimeProvider` 無効化は別途レビューなしに禁止 |
| `BL-M19-R1-01` | M-19 / 監視 | 有人対話セッション（Session 1 同一ユーザー）での M-19 同一性取得率確認、および AMD 常駐親子系譜（`cmd -> AMDRSServ -> AMDRSSrcExt/amdow`）の照合確認手順定型化 | Session 0 の `evox2-runner` からは Session 1 のパス・開始時刻・所有者が `ACCESS_DENIED` | `cmd.exe` 全体除外・AMD 全体除外・汎用ホワイトリスト追加は禁止 |
| `BL-AUDIT-R1-01` | 調査ツール | 通常権限 SSH 調査からの BITS COM 呼出排除と `UNKNOWN` 明示の徹底 | `System 80097` および `80678`（`DCOM 10016` BITS 拒否）の再発防止 | ACL 緩和は禁止 |
| `BL-AUDIT-R1-02` | イベント監査 | 起動・シャットダウン境界イベント（`User32 1074` 後、`Kernel-General 12` 直後）および同一 `ReportId` WER ペアのタイムライン補助表示 | `OpenSSH 7034`、`VmSwitch 63`（110 件）、`BitLocker 24641`、`Firewall 2042`、`EdgeUpdate WER` ペア等のレビュー負担軽減 | **自動除外・無害化は禁止**。補助表示と承認判断を分離 |
| `BL-AUDIT-R1-03` | イベント監査 | 計測中の背景 `VSS 8231` スナップショット監視、および `AppXDeploymentServer/Operational 2562` 本文欠落時の原 XML 構造分離読取検討 | `VSS 8231` の I/O 外乱監視、`AppX 2562` 31 件の `Convert-Evox2StartupEvents.py` 拒否制約 | 本文の推測補間・M-02 自動無害化は禁止 |
| `BL-HIST-R2-01` | 障害台帳 | `EVOX2-UNEXPECTED-WINDOWS-RESTART-INCIDENT-LOG.md` への `2026-12-19 23:31〜12-20 01:07 JST`（D-1: `77498/77519`, `52906`, `77959/77980`）追記およびディスプレイエミュレータ常時接続運用の記録化 | 現行 `main` 障害台帳の最終更新は `12/06` のまま | 因果関係（非接続・ドライバ・Qwen4）の断定禁止 |
| `BL-HIST-R2-02` | ストレージ履歴 | 外付けバックアップディスク着脱時の USB/Storage デバイス識別ログ補助照合検討 | `disk 11`（`Harddisk1\DR1`）全 5 件と Veeam/VDS/VSS の時刻相関は確認済みだが、当時デバイス同一性が未確定 | 負荷試験・修復・デバイス着脱試験は別途承認なしに禁止 |
| `BL-HIST-R2-03` | 実験記録 | 過去の `b13171` Qwen4 ROCm 失敗 RunId 一覧の保全・`RESULTS.md` 相互参照整理 | `49654, 49730, 49732` の生 ZIP/RunId が `manual` 直下に不在（秒単位時刻一致のみ） | 再現試験は不要・禁止 |
