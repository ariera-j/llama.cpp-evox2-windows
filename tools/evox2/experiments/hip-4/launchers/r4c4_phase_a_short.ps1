#requires -Version 5.1
$ErrorActionPreference = 'Stop'

Import-Module 'C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\lib\Evox2.Common.psm1' -Force
Import-Module 'C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\benchmark\Evox2.Memory.psm1' -Force

function Get-EventDelta {
    param([string]$Channel, [long]$Before, [long]$After)
    $oldest = [long](Get-WinEvent -LogName $Channel -Oldest -MaxEvents 1 -ErrorAction Stop).RecordId
    if ($oldest -le 0 -or $Before -lt $oldest -or $After -lt $Before) { throw "Invalid event cursor: $Channel" }
    if ($After -eq $Before) { return }
    $events = @(Get-WinEvent -LogName $Channel -FilterXPath "*[System[EventRecordID > $Before and EventRecordID <= $After]]" -ErrorAction Stop)
    if ($events.Count -eq 0 -or ($events | Measure-Object -Property RecordId -Maximum).Maximum -ne $After) {
        throw "Incomplete event delta: $Channel"
    }
    $events | Select-Object RecordId, TimeCreated, @{Name='Channel';Expression={$Channel}}, ProviderName, Id, Level, LevelDisplayName, Message
}

function Test-Evox2AllowedEvent {
    param($EventItem)
    if ($null -eq $EventItem) { return $false }
    if ($EventItem.Channel -ne 'Application') { return $false }
    if ($EventItem.ProviderName -ne 'Microsoft-Windows-Security-SPP') { return $false }
    if ($null -eq $EventItem.Id -or $null -eq $EventItem.Level -or [string]::IsNullOrWhiteSpace([string]$EventItem.Message)) { return $false }
    try {
        if ([int64]$EventItem.Id -ne 16384) { return $false }
        if ([int64]$EventItem.Level -ne 4) { return $false }
    } catch { return $false }
    $msg = [string]$EventItem.Message
    if ($msg -notmatch 'RulesEngine') { return $false }
    if (($msg -match 'ソフトウェア保護サービス.*再起動をスケジュールしました') -or
        ($msg -match 'Software Protection service.*scheduled.*restart')) {
        return $true
    }
    return $false
}

$sysPre = [int64](Get-WinEvent -LogName System -MaxEvents 1).RecordId
$appPre = [int64](Get-WinEvent -LogName Application -MaxEvents 1).RecordId
$pmodePre = Get-Evox2PModeMetadata
$memPre = Get-Evox2SystemMemory
if (-not $pmodePre.ProbeSucceeded -or $pmodePre.Mode -ne 'Performance') {
    throw "Pre-run P-MODE gate failed: $($pmodePre.Mode)"
}
if ($memPre.Available -lt 17179869184) {
    throw "Pre-run RAM gate failed: Available=$($memPre.Available) < 16 GiB"
}

$measureCli = 'C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\benchmark\Measure-LlamaCli.ps1'
$runRc = 0
$runErr = $null
try {
    $env:GGML_HIP_FAST_TG_DIRECT_DOT = '1'
    $env:GGML_HIP_FAST_TG_DIRECT_DOT_LOG = '1'
    & $measureCli `
        -LocalConfig 'C:\llama-build\_logs\codex\hip4c4-stage\r4c4_local_short.psd1' `
        -LlamaCli 'C:\llama-build\automation\r4c4\run\llama-cli.exe' `
        -ModelFile 'C:\llama\models\agentionai\Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf' `
        -InputFile 'C:\llama-build\_logs\codex\hip4c4-stage\b12ec_prompt.txt' `
        -ExpectedBackend 'ROCm' `
        -UmaLabel 'UMA96GB' `
        -Context 2048 `
        -KvType 'f16' `
        -Batch 2048 `
        -UBatch 1024 `
        -Threads 4 `
        -GpuLayers 999 `
        -CpuMoe 0 `
        -FlashAttn 'auto' `
        -Verbosity 4 `
        -GenerationTokens 32 `
        -PromptCacheMiB 0 `
        -Temperature 0.2 `
        -TopP 0.8 `
        -Reasoning 'off' `
        -Fit 'off' `
        -ResourceMonitor `
        -ResourceIntervalSeconds 2 `
        -AdlxMonitorExe 'C:\llama-build\automation\hip-i3c3-b3\standard\evox2-adlx-gpu-monitor.exe' `
        -AdlxIntervalMs 2000 `
        -AdlxGpuIndex 0 `
        -RamDetail `
        -RamDetailIntervalMs 250 `
        -RamDetailPreSeconds 3 `
        -RamDetailPostSeconds 6 `
        -RamDetailTimeoutSeconds 600 `
        -CapturePhaseMarkers `
        -ExtraArgs @('-tb', '4', '--load-mode', 'none', '--no-host', '-s', '42', '-dev', 'ROCm0')
} catch {
    $runRc = 1
    $runErr = $_.Exception.Message
} finally {
    Remove-Item Env:GGML_HIP_FAST_TG_DIRECT_DOT -ErrorAction SilentlyContinue
    Remove-Item Env:GGML_HIP_FAST_TG_DIRECT_DOT_LOG -ErrorAction SilentlyContinue
}

$postMemSamples = @()
for ($i = 0; $i -lt 5; $i++) {
    $postMemSamples += Get-Evox2SystemMemory
    if ($i -lt 4) { Start-Sleep -Seconds 1 }
}
$pmodePost = Get-Evox2PModeMetadata
$patterns = @('llama-cli','llama-bench','llama-server','evox2-adlx-gpu-monitor')
$residuals = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $patterns -contains $_.ProcessName.ToLower() } | Select-Object Id, ProcessName)

$sysPost = [int64](Get-WinEvent -LogName System -MaxEvents 1).RecordId
$appPost = [int64](Get-WinEvent -LogName Application -MaxEvents 1).RecordId
$sysDiff = @(Get-EventDelta -Channel System -Before $sysPre -After $sysPost)
$appDiff = @(Get-EventDelta -Channel Application -Before $appPre -After $appPost)
$appAllowed = @($appDiff | Where-Object { Test-Evox2AllowedEvent -EventItem $_ })
$appDisallowed = @($appDiff | Where-Object { -not (Test-Evox2AllowedEvent -EventItem $_) })

$runDirs = @(Get-ChildItem -LiteralPath 'C:\llama-build\_logs\codex\hip4c4-short' -Directory -ErrorAction SilentlyContinue | Sort-Object LastWriteTimeUtc -Descending)
$latestRunDir = if ($runDirs.Count -gt 0) { $runDirs[0].FullName } else { $null }

$summary = [ordered]@{
    run_rc = $runRc
    run_error = $runErr
    latest_run_dir = $latestRunDir
    pre = [ordered]@{ sys_cursor = $sysPre; app_cursor = $appPre; pmode = $pmodePre; memory = $memPre }
    post = [ordered]@{
        sys_cursor = $sysPost; app_cursor = $appPost
        sys_diff = $sysDiff; app_diff = $appDiff
        app_allowed = $appAllowed; app_disallowed = $appDisallowed
        pmode = $pmodePost; residuals = $residuals; memory_samples = $postMemSamples
    }
}
$summaryPath = 'C:\llama-build\_logs\codex\hip4c4-stage\phase_a_short_summary.json'
$summary | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $summaryPath -Encoding UTF8
Write-Host "PHASE_A_SUMMARY run_rc=$runRc latest_run_dir=$latestRunDir residuals=$($residuals.Count) sys_diff=$($sysDiff.Count) app_diff=$($appDiff.Count) app_allowed=$($appAllowed.Count) app_disallowed=$($appDisallowed.Count)"
if ($runRc -ne 0 -or $residuals.Count -gt 0 -or $sysDiff.Count -gt 0 -or $appDisallowed.Count -gt 0 -or -not $pmodePost.ProbeSucceeded -or $pmodePost.Mode -ne 'Performance') {
    exit 1
}
