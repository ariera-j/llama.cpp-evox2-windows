# STARTUP-CHECK-1〜R3B 累積記録・通常権限版採用記録（2026-12-11）

## 1. 基準コミットと保存境界

- **開発基準コミット**: `b22116588463ac76ea1238bfc5cfa5ba7a162802`（tree `819ddb538288fdcd4434410402f49893efe3889a`）
- **保存先親コミット（`HIP-5C-2B-SAVE` 完了後 `main`）**: `c1afcc2bf6ee1dd8fc917e0005a0fc73321b9921`（tree `325643a7af7f016f6a1121b141d29d2db5706c8d`）
- **採用範囲**: `tools/evox2/startup-check/`（R3B 通常権限の手動情報収集補助ツール）。正式 GPU 監督の代替、管理者 WER 一括読み取り（`Read-Evox2WerLimited.ps1` は HOLD 維持）、正式 `EventAudit` への自動接続は採用範囲外。

## 2. 改訂経緯（STARTUP-CHECK-1 → R3B）

| 版 | レビュー ZIP SHA-256 | 主な変更・修正内容 |
|---|---|---|
| `STARTUP-CHECK-1` | `5da880ab6a12901cc318e5ca9c0611a0d3241b4869f509ff2d3227d75ebcbf36` | 非 CIM 経路優先の起動時点検スクリプト・補助モジュール・マニフェスト仕様・オフライン 15 テスト作成 |
| `R1` | `233a50bbe58012db36bb5d2e5e10393632a9cadce36cf7dbb6e474e7cae05dff` | 通常権限実行強制（昇格拒否）、`tool_paths` pin 照合、子プロセス実効タイムアウト、KB/Defender/Store/SSH 補完、WER 追加証跡パッケージ分離、53 ファイル生成補助、20 テスト |
| `R2` | `48952c99139a9b931c8c39642e6a0721649c70e5fc5df1b819ae3ac99a079ae5` | `official_previous_cursors` (`PASS`) と `observed_prior_state` (`HOLD`) 分離、Windows 側 `ReportId` 単独除外廃止、`Kill()` 失敗検証、`Import-Module` 前昇格拒否、22 テスト |
| `R3` | `040737816572864808f8f4284143e763b3cfbff23a6c32c654614eded1164ec0` | 初回 Windows 実機障害修正：`[AllowEmptyString()]`、LF 原本 3 モジュール `deps/` 同梱、Git `dubious ownership` の `skipped_ownership_mismatch` 化、`fixed_files` 256 MiB 上限、`not_evaluated` 化、25 テスト |
| `R3A` | `7c29cf03cc4e91e03279dd367a546bc44cc917ddf2e44ab943e6f8de437111f4` | `deps/Evox2.Common.psm1` の推移的依存 `Evox2.RuntimeDependencies.psm1`（SHA-256 `1af296d0...`）同梱および Import 前 pin 照合 |
| `R3B` | `22c49d0d9719c3c5cf6849f63d9bbc02b6d33d778282fe80ba12e5a5d140906b` | 実機 WER `StorePath` 修正：`\\?\C:\...` 正規化、`"NULL"` 欠測扱い＋照合、`Join-Path` 前置廃止、個別 `try/catch` 隔離、`missing_msg_records` 出力、27 テスト |

## 3. Windows PowerShell 5.1 実機検証結果（R3B、出典区分付き）

- **出典**: 運用者報告および独立レビュー確認済みサマリ（実機結果 ZIP `startup-check-20261211-214526-7128-aded8c87.zip`・SHA-256 `55eeb69026ba4b786b58bfcdc2cd29a7062b389aadd077b5c9b35e7ac9068633` 自体は共有先未配置のため原本未取得）。
- **確認項目**:
  - 通常権限ユーザー `ai` / Windows PowerShell 5.1、R3B ZIP 内部 23/23 ハッシュ一致、構文 8/8 PASS、`Test-StartupCheck.ps1` PASS（exit 0）、`Invoke-Evox2StartupCheck.ps1` exit 0（約 10 秒）。
  - 固定 53/53 一致、OS/boot/DXGI/P-MODE/更新/SSH/RAM/commit/イベント取得成功、Git は意図的な `skipped_ownership_mismatch`。
  - イベント: System `750/750`（欠測 0・完全性 `true`）、Application `420/420`（メッセージ欠測 6 件 `48938–48943`・完全性 `false`）、XML 欠測 0、取得中新規イベント 0。
  - WER 候補: Event ID 1001 `281` 件 → 原報告候補 `43` 件（`43/43` パス検証成功、NULL 照合候補 `4` 件、RecordID 重複計上 `0`）。ただし独立レビューで `43` 候補すべて `event_type` が `null` であることを確認（原 XML の `EventName` 抽出改善は BACKLOG 管理）。

## 4. 日常運用用マニフェスト（`HIP-5C-2B-R4` 基準）

- **ファイル**: `tools/evox2/startup-check/configs/startup-manifest.hip5c2b-r4-daily.json`（SHA-256 `355f0532b173c5cdb15b8a2b6e290d530a2e1014ba82f1f1b55aee2d929cfecf`）
- **根拠**: `HIP-5C-2B-R4-REVIEW-20261211.zip`（SHA-256 `cda5edceed35137b980c3cbd653883c1fcb018e40cf891ece0e1c799a255de8b`）および `PMODE-FRESHNESS-2` 採用後固定入力（`System 74533`, `Application 48988`, `boot 74315`, `FILETIME 134414579665000000`, `LUID ...d880`, `d53pmf2` `connect.py` / `PModeTaskObservation.ps1` 等 53 ファイル）。
- **未検証注記**: 本日常運用マニフェストでの 53 ファイル全照合の Windows 実機実行は、次回 EVO-X2 起動時に確認する。
