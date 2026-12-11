# 運用者向け実行手順 (`OPERATOR-RUNBOOK.md`, SAVE)

## 1. 初回配置・版更新時の確認（毎回は不要）

新規配置またはツール更新時のみ、通常権限 PowerShell 5.1 で SHA-256・構文・合成テストを確認する。

```powershell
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
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File .\tests\Test-StartupCheck.ps1
```

## 2. 毎日の起動時点検（通常権限 PowerShell 5.1・手動実行）

> **注意**: Codex の正式監督中や P-MODE 観測試験中に手動点検を並行実行しない。管理者 WER 一括読み取り（`Read-Evox2WerLimited.ps1`）は引き続き実機使用 **HOLD**。

1. 日常運用用マニフェスト（`configs\startup-manifest.hip5c2b-r4-daily.json`）を指定して実行する（初回起動時に 53 ファイル全照合を確認）。

```powershell
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned `
  -File .\Invoke-Evox2StartupCheck.ps1 `
  -ManifestPath .\configs\startup-manifest.hip5c2b-r4-daily.json
```

2. 出力された `startup-check-...` ディレクトリの `SUMMARY.md` を UTF-8 で確認し、必要なら結果 ZIP を作成する。

```powershell
Get-Content -Encoding UTF8 (Join-Path <output_dir> 'SUMMARY.md')
Compress-Archive -Path (Join-Path <output_dir> '*') -DestinationPath "<output_dir>.zip"
Get-FileHash -Algorithm SHA256 "<output_dir>.zip"
```

## 3. Codex への引き継ぎと判定境界

- 原本出力は運用者手元で保全し、通常権限ユーザーへ無条件公開しない。
- Codex へはサニタイズ済みレビュー用コピー（または承認済み結果 ZIP）を渡す。
- Codex は点検結果を事前情報収集証跡として再利用するが、**正式 `check`、最新安全状態確認、既存 `EventAudit`、個別処置承認、開始カーソル拘束を省略しない**。
- 不完全デルタ（例: `missing_msg_count > 0`）時は、`Convert-Evox2StartupEvents.py` は正式変換を拒否するため、正式 `EventAudit` に必要な不足分は既存の `evox2-runner` / `Read-PpEventDelta.ps1` 経路で補完する。
