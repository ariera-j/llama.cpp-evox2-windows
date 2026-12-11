# STARTUP-CHECK-1-R3B WER 対象抽出実機不具合修正報告書 (`REPORT.md`)

## 1. 固定入力と R3A 実機確認結果

- **GitHub `main`**: `b22116588463ac76ea1238bfc5cfa5ba7a162802` / **Tree**: `819ddb538288fdcd4434410402f49893efe3889a`
- **R3A レビュー ZIP**: `/srv/evox2-handover/STARTUP-CHECK-1-R3A-REVIEW-20261211.zip`（SHA-256: `7c29cf03cc4e91e03279dd367a546bc44cc917ddf2e44ab943e6f8de437111f4`）
- **R3A 実機結果**: Windows PowerShell 5.1（通常権限 `ai`）で構文 8/8 PASS、`Test-StartupCheck.ps1` PASS、`Invoke-Evox2StartupCheck.ps1` exit 0（約 9 秒）、固定 53/53 一致、OS/boot/DXGI/P-MODE/RAM/commit/更新/SSH 取得成功。唯一残ったエラーが `wer_targets`（`Join-Path` の `drive` が `null`）。

## 2. R3B 修正内容

1. **WER `StorePath` 正規化とエラー耐性 ([Evox2.StartupCheck.psm1](Evox2.StartupCheck.psm1))**:
   - `Normalize-Evox2WerStorePath` を追加。`StorePath` 原文を `raw_store_paths` に保持し、`"NULL"`・空文字列・空白を明示的欠測（`literal_null_store_path` / `missing_or_empty_store_path`）として扱う。
   - 正規の拡張長ローカルパス（`\\?\C:\...`）のみドライブ絶対パスへ正規化し、UNC（`\\...`）・拡張 UNC（`\\?\UNC\...`）・デバイス名前空間（`\\.\...`, `\\?\Volume{...}`）・トラバーサル・ワイルドカード・許可ルート外は拒否。
   - 正規化前の `Join-Path` 呼出しを廃止し、正規化・検証成功後に `[IO.Path]::Combine` で `Report.wer` パスを組み立てる。
   - `Resolve-Evox2WerTargets` の各レコード処理を個別 `try/catch` で隔離し、1 件の不正パスで全体が中断しないように修正。`"NULL"` レコードは一致する他レコード（`ReportId` + `EventType` + `P1`）と照合して `store_path_corroborations` を記録する。
2. **イベント取得状態表示・欠測メッセージ一覧・OS 表示名注記 ([Invoke-Evox2StartupCheck.ps1](Invoke-Evox2StartupCheck.ps1))**:
   - `SUMMARY.md` に `Event Deltas and Completeness` 表を追加し、取得件数とメッセージ完全性を区別表示。
   - `events-cursors.json` に `missing_msg_records`（最大 64 件の `{ record, provider, id, xml_status }`）を記録し、`is_complete_clean_delta = false` を維持。`Convert-Evox2StartupEvents.py` の不完全入力拒否契約は維持。
   - `environment.json` の `ProductName` 原値を保持したまま `ProductNameNote` を追記。
3. **回帰テスト追加**:
   - [test_startup_check.py](tests/test_startup_check.py) **27/27 PASS**（R3B 追加 2 件含む）。
   - [Test-StartupCheck.ps1](tests/Test-StartupCheck.ps1) に通常ローカルパス、拡張長ローカルパス、`NULL`、UNC/拡張 UNC/デバイスパス拒否、不正パス混在時の継続取得、原 `StorePath` 保全テストを追加（Windows 実機未実行）。

## 3. 次回通常権限 Windows 手動確認コマンド（EVO-X2 ユーザー `ai`）

> 管理者 WER 一括読み取り（`Read-Evox2WerLimited.ps1`）は引き続き実機使用 **HOLD**。

```powershell
# 1. 同梱 deps を含む全 ps1/psm1 構文検査
$psFiles = @(
    '.\Invoke-Evox2StartupCheck.ps1', '.\Evox2.StartupCheck.psm1', '.\Read-Evox2WerLimited.ps1', '.\tests\Test-StartupCheck.ps1',
    '.\deps\Evox2.Common.psm1', '.\deps\Evox2.Memory.psm1', '.\deps\Evox2.OsStartup.psm1', '.\deps\Evox2.RuntimeDependencies.psm1'
)
Get-FileHash -Algorithm SHA256 $psFiles
foreach ($f in $psFiles) {
    $errs = $null
    $null = [System.Management.Automation.Language.Parser]::ParseFile((Resolve-Path $f).Path, [ref]$null, [ref]$errs)
    if ($errs.Count -gt 0) { throw "Parse error in $f" } else { Write-Output "SYNTAX OK: $f" }
}
# 2. 合成テスト（GPU起動なし）
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File .\tests\Test-StartupCheck.ps1
# 3. 起動時点検（53ファイルマニフェスト）
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File .\Invoke-Evox2StartupCheck.ps1 -ManifestPath .\configs\startup-manifest.hip5c2b-53files.example.json
# 4. 結果検証・表示
python -B .\Verify-Evox2StartupPackage.py --verify-dir <output_dir>
Get-Content -Encoding UTF8 (Join-Path <output_dir> 'SUMMARY.md')
```
