#requires -Version 5.1
param(
    [Parameter(Mandatory=$true)][string]$Standard,
    [Parameter(Mandatory=$true)][ValidateRange(1,96)][int]$PModeTaskLimit,
    [ValidateRange(500,7500)][int]$TaskTimeoutMs = 2500
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
function Get-QpcMs {
    [long][Math]::Floor(1000.0 * [Diagnostics.Stopwatch]::GetTimestamp() / [Diagnostics.Stopwatch]::Frequency)
}
function Read-BoundedRequest {
    $buffer = New-Object Text.StringBuilder
    while (($character = [Console]::In.Read()) -ge 0 -and $character -ne 10) {
        if ($buffer.Length -ge 4096) { throw 'Oversized request' }
        $null = $buffer.Append([char]$character)
    }
    if ($character -eq -1) {
        if ($buffer.Length -ne 0) { throw 'Truncated request' }
        return $null
    }
    return $buffer.ToString()
}
$startupAudit = $null
$startupBoot = $null
$shutdownAudited = $false
try {
    Import-Module -Name (Join-Path $Standard 'Evox2.Common.psm1') -ErrorAction Stop
    . (Join-Path $PSScriptRoot 'PModeTaskObservation.ps1')
    $lastRequest = 0
    $sampleCount = 0
    while ($null -ne ($line = Read-BoundedRequest)) {
        $request = ConvertFrom-Json -InputObject $line
        if ($request.id -ne ($lastRequest + 1)) { throw 'Unexpected request id' }
        $lastRequest = $request.id
        if ($request.op -eq 'ready' -and $lastRequest -eq 1) {
            $auditStart = Get-QpcMs
            $startupAudit = Initialize-PModeHostAudit
            $startupBoot = $startupAudit.boot
            $startupAudit.audit_ms = (Get-QpcMs) - $auditStart
            [Console]::WriteLine((ConvertTo-Json -Depth 6 -Compress -InputObject ([ordered]@{
                id=$lastRequest; kind='ready'; startup_audit=$startupAudit
            })))
            continue
        }
        if ($request.op -eq 'shutdown') {
            if ($null -eq $startupAudit) { throw 'P-MODE observer shutdown requested before ready audit' }
            $shutdownStart = Get-QpcMs
            $shutdownAudit = Assert-PModeShutdownAudit
            $shutdownAudit.audit_ms = (Get-QpcMs) - $shutdownStart
            $shutdownAudited = $true
            [Console]::WriteLine((ConvertTo-Json -Depth 6 -Compress -InputObject ([ordered]@{
                id=$lastRequest; kind='closed'; shutdown_audit=$shutdownAudit
            })))
            exit 0
        }
        if ($request.op -ne 'sample') { throw 'Unexpected P-MODE observer operation' }
        if ($null -eq $startupAudit -or $null -eq $startupBoot) { throw 'P-MODE sample requested before ready audit' }
        if ($sampleCount -ge $PModeTaskLimit) { throw 'PModeProbe attempt limit reached' }
        ++$sampleCount
        $capture = Get-QpcMs
        $taskObservation = Read-PModeTaskObservation -TaskTimeoutMs $TaskTimeoutMs
        if (!$taskObservation.ok) {
            [Console]::Error.WriteLine((ConvertTo-Json -Compress -Depth 7 -InputObject $taskObservation))
            throw 'PModeProbe did not provide a fresh elevated Performance observation and clean task exit'
        }
        $mode = $taskObservation.mode
        $frame = [ordered]@{
            id=$lastRequest; kind='pmode_observation'; capture=$capture; end=(Get-QpcMs)
            boot=$startupBoot.filetime; boot_end=$startupBoot.filetime
            boot_record=$startupBoot.record; boot_end_record=$startupBoot.record
            pmode=$mode.Mode; pmode_observation=$taskObservation
        }
        [Console]::WriteLine((ConvertTo-Json -Depth 7 -Compress -InputObject $frame))
    }
    if (!$shutdownAudited) {
        throw 'P-MODE observer closed on EOF without completed shutdown audit'
    }
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
