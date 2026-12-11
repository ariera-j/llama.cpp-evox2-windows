#requires -Version 5.1
<#
.SYNOPSIS
    Windows PowerShell 5.1 unit & synthetic tests for STARTUP-CHECK-1-R2 (no GPU execution).
    Run manually by the operator on EVO-X2 non-elevated PowerShell 5.1 during initial verification.
#>
$ErrorActionPreference = 'Stop'
$pkgRoot = Split-Path -Parent $PSScriptRoot
Import-Module (Join-Path $pkgRoot 'Evox2.StartupCheck.psm1') -Force

function Assert-True($Cond, [string]$Msg) {
    if (-not $Cond) { throw "Assertion failed: $Msg" }
}

# 1. Regression: 48804/48805 EventTime 134414579308324074 vs boot 134414579665000000 -> 35.6675926s before_boot
$ftRes = ConvertFrom-Evox2FileTimeInt64 -RawFileTime '134414579308324074' -BootFileTime '134414579665000000'
Assert-True ($ftRes.valid -and $ftRes.relation_to_boot -eq 'before_boot' -and $ftRes.abs_delta_sec_exact -eq '35.6675926') '48804/48805 delta'

# 2. Regression: 48866/48867 EventTime 134414581024398576 vs boot 134414579665000000 -> 135.9398576s after_boot
$ftAfter = ConvertFrom-Evox2FileTimeInt64 -RawFileTime '134414581024398576' -BootFileTime '134414579665000000'
Assert-True ($ftAfter.valid -and $ftAfter.relation_to_boot -eq 'after_boot' -and $ftAfter.abs_delta_sec_exact -eq '135.9398576') '48866/48867 delta'

# 3. Actual child-process timeout kills child and confirms exit
$psExe = Join-Path $PSHOME 'powershell.exe'
$toRes = Invoke-Evox2TimedProcess -FilePath $psExe -ArgumentList @('-NoProfile', '-NonInteractive', '-Command', 'Start-Sleep -Seconds 10') -TimeoutSec 1
Assert-True ($toRes.timed_out -and (-not $toRes.kill_failed)) 'child process killed on timeout'

# 4. External file SHA-256 pin mismatch throws
$tmpFile = Join-Path $env:TEMP ("pin-test-{0}.txt" -f $PID)
[System.IO.File]::WriteAllText($tmpFile, 'hello')
$pinFailed = $false
try {
    $null = Test-Evox2PinnedFile -Path $tmpFile -ExpectedSha256 ('0' * 64)
} catch { $pinFailed = $true } finally { Remove-Item -LiteralPath $tmpFile -Force -ErrorAction SilentlyContinue }
Assert-True $pinFailed 'pin mismatch rejected'

# 5. Manifest rejects non-PASS official_verdict
$badManifest = [pscustomobject]@{
    schema_version = 'evox2-startup-manifest-v1'
    repo_root = 'C:\llama-build\automation\llama.cpp-evox2-windows'
    official_previous_cursors = [pscustomobject]@{ System = 74505; Application = 48928; official_verdict = 'HOLD'; source_evidence_ref = 'x' }
    services_to_check = @('wuauserv')
    fixed_files = @([pscustomobject]@{ path = 'C:\x.txt'; expected_sha256 = ('a' * 64) })
}
$verdictRejected = $false
try { $null = Test-Evox2StartupManifest -Manifest $badManifest } catch { $verdictRejected = $true }
Assert-True $verdictRejected 'non-PASS official_verdict rejected'

# 6. WER same ReportId with different StorePath not merged, and no ReportId-only known exclusion
$werConflict = Resolve-Evox2WerTargets -WerEvents @(
    [ordered]@{ record = 101; report_id = 'aaaaaaaa-1111-2222-3333-444444444444'; store_path = 'C:\ProgramData\Microsoft\Windows\WER\ReportArchive\AppCrash_A'; event_type = 'crashpad_log'; p1 = 'a.exe'; p2 = '1.0' },
    [ordered]@{ record = 102; report_id = 'aaaaaaaa-1111-2222-3333-444444444444'; store_path = 'C:\ProgramData\Microsoft\Windows\WER\ReportArchive\AppCrash_B'; event_type = 'crashpad_log'; p1 = 'a.exe'; p2 = '1.0' }
)
Assert-True ($werConflict.Count -eq 2 -and $werConflict[0].conflict_detected -and $werConflict[0].needs_event_audit_check) 'WER conflict & EventAudit pending'

# 7. Pre-import elevation check ordering in Invoke-Evox2StartupCheck.ps1
$invText = [System.IO.File]::ReadAllText((Join-Path $pkgRoot 'Invoke-Evox2StartupCheck.ps1'))
$idxGuard = $invText.IndexOf('IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)')
$idxImport = $invText.IndexOf("Import-Module (Join-Path `$scriptDir 'Evox2.StartupCheck.psm1')")
Assert-True ($idxGuard -gt 0 -and $idxImport -gt $idxGuard) 'elevation check precedes Import-Module'

# 8. Empty string file creation & JSONL append (R3 regression)
$emptyJsonl = Join-Path $env:TEMP ("empty-jsonl-{0}.jsonl" -f $PID)
try {
    Write-Evox2Utf8NoBomText -Path $emptyJsonl -Text ''
    Assert-True ((Get-Item -LiteralPath $emptyJsonl).Length -eq 0) 'empty file created with 0 bytes'
    Append-Evox2JsonLine -Path $emptyJsonl -RecordObject ([ordered]@{ channel = 'System'; record = 1; message = 'テスト' })
    $lines = [System.IO.File]::ReadAllLines($emptyJsonl, (New-Object System.Text.UTF8Encoding($false)))
    Assert-True ($lines.Count -eq 1) 'JSONL has 1 appended line'
} finally {
    Remove-Item -LiteralPath $emptyJsonl -Force -ErrorAction SilentlyContinue
}

# 9. Bundled deps modules SHA-256 verification (including transitive Evox2.RuntimeDependencies.psm1)
$mExample = ConvertFrom-Json -InputObject ([System.IO.File]::ReadAllText((Join-Path $pkgRoot 'configs\startup-manifest.example.json')))
foreach ($k in @('runtime_dependencies_module', 'common_module', 'memory_module', 'os_startup_module')) {
    $entry = $mExample.tool_paths.$k
    $depPath = Join-Path $pkgRoot ([string]$entry.path)
    $checked = Test-Evox2PinnedFile -Path $depPath -ExpectedSha256 ([string]$entry.expected_sha256)
    Assert-True $checked.ok "bundled $k pin ok"
}

# 10. Transitive dependency missing or hash mismatch rejected before Import-Module
$missingDepRejected = $false
try { $null = Test-Evox2PinnedFile -Path (Join-Path $pkgRoot 'deps\NonExistent.psm1') -ExpectedSha256 ('a' * 64) } catch { $missingDepRejected = $true }
Assert-True $missingDepRejected 'missing transitive dependency rejected'

$badHashDepRejected = $false
try { $null = Test-Evox2PinnedFile -Path (Join-Path $pkgRoot 'deps\Evox2.RuntimeDependencies.psm1') -ExpectedSha256 ('0' * 64) } catch { $badHashDepRejected = $true }
Assert-True $badHashDepRejected 'hash-mismatched transitive dependency rejected'

# 11. WER StorePath normalization & isolation (R3B live-fix regressions)
$nLocal = Normalize-Evox2WerStorePath -RawStorePath 'C:\ProgramData\Microsoft\Windows\WER\ReportArchive\AppCrash_A'
Assert-True ($nLocal.valid -and $nLocal.normalized_store_path -eq 'C:\ProgramData\Microsoft\Windows\WER\ReportArchive\AppCrash_A') 'normal local path'

$extRaw = '\\?\C:\ProgramData\Microsoft\Windows\WER\ReportQueue\AppCrash_Ext'
$nExt = Normalize-Evox2WerStorePath -RawStorePath $extRaw
Assert-True ($nExt.valid -and $nExt.normalized_store_path -eq 'C:\ProgramData\Microsoft\Windows\WER\ReportQueue\AppCrash_Ext' -and $nExt.raw_store_path -eq $extRaw) 'extended local path normalized'

$nNull = Normalize-Evox2WerStorePath -RawStorePath 'NULL'
Assert-True (-not $nNull.valid -and $nNull.reason -eq 'literal_null_store_path') 'literal NULL rejected'

Assert-True (-not (Normalize-Evox2WerStorePath -RawStorePath '\\server\share\ReportArchive\x').valid) 'UNC rejected'
Assert-True (-not (Normalize-Evox2WerStorePath -RawStorePath '\\?\UNC\server\share\ReportArchive\x').valid) 'extended UNC rejected'
Assert-True (-not (Normalize-Evox2WerStorePath -RawStorePath '\\.\PhysicalDrive0').valid) 'device path rejected'
Assert-True (-not (Normalize-Evox2WerStorePath -RawStorePath '\\?\Volume{1234}\WER').valid) 'non-drive namespace rejected'

$werMixed = Resolve-Evox2WerTargets -WerEvents @(
    [ordered]@{ record = 48719; report_id = '6ee5f33e-c349-4822-b66e-4179b82a471a'; store_path = '\\?\C:\ProgramData\Microsoft\Windows\WER\ReportArchive\AppCrash_Edge'; event_type = 'crashpad_log'; p1 = 'MicrosoftEdgeUpdate.exe'; p2 = '1.0' },
    [ordered]@{ record = 48720; report_id = '6ee5f33e-c349-4822-b66e-4179b82a471a'; store_path = 'NULL'; event_type = 'crashpad_log'; p1 = 'MicrosoftEdgeUpdate.exe'; p2 = '1.0' },
    [ordered]@{ record = 99999; report_id = '11111111-1111-1111-1111-111111111111'; store_path = '\\?\UNC\bad\share\x'; event_type = 'crashpad_log'; p1 = 'bad.exe'; p2 = '1.0' }
)
Assert-True ($werMixed.Count -eq 2) 'invalid record did not abort valid target'
Assert-True ($werMixed[0].record_ids.Count -eq 2 -and $werMixed[0].raw_store_paths -contains 'NULL' -and $werMixed[0].raw_store_paths -contains '\\?\C:\ProgramData\Microsoft\Windows\WER\ReportArchive\AppCrash_Edge') 'raw StorePaths preserved and NULL corroborated'
Assert-True (-not $werMixed[1].path_validation.valid) 'extended UNC target marked invalid'

Write-Output 'PASS: All Windows PowerShell 5.1 R3B assertions succeeded.'
exit 0
