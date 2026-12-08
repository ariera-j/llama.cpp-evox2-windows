#requires -Version 5.1
param(
    [Parameter(Mandatory=$true)][string]$Standard,
    [Parameter(Mandatory=$true)][string]$PdhSource,
    [Parameter(Mandatory=$true)][ValidateRange(1,96)][int]$PModeTaskLimit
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
$query = $null
$startupAudit = $null
$startupBoot = $null
$shutdownAudited = $false
try {
    Import-Module -Name (Join-Path $Standard 'Evox2.Common.psm1') -ErrorAction Stop
    . (Join-Path $PSScriptRoot 'PModeTaskObservation.ps1')
    $initialStart = Get-QpcMs
    Add-Type -Path $PdhSource
    $openStart = Get-QpcMs
    $query = [PpGpuPdh]::new()
    $init = @{compile_ms=$openStart-$initialStart; open_ms=(Get-QpcMs)-$openStart}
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
                id=$lastRequest; kind='ready'; pdh_init=$init; startup_audit=$startupAudit
            })))
            continue
        }
        if ($request.op -eq 'shutdown') {
            if ($null -eq $startupAudit) { throw 'GPU host shutdown requested before ready audit' }
            $shutdownStart = Get-QpcMs
            $shutdownAudit = Assert-PModeShutdownAudit
            $shutdownAudit.audit_ms = (Get-QpcMs) - $shutdownStart
            $shutdownAudited = $true
            [Console]::WriteLine((ConvertTo-Json -Depth 6 -Compress -InputObject ([ordered]@{
                id=$lastRequest; kind='closed'; shutdown_audit=$shutdownAudit
            })))
            exit 0
        }
        if ($request.op -ne 'sample') { throw 'Unexpected GPU host operation' }
        if ($null -eq $startupAudit -or $null -eq $startupBoot) { throw 'GPU host sample requested before ready audit' }
        if ($sampleCount -ge $PModeTaskLimit) { throw 'PModeProbe attempt limit reached' }
        ++$sampleCount
        $capture = Get-QpcMs
        $taskObservation = Read-PModeTaskObservation
        if (!$taskObservation.ok) {
            [Console]::Error.WriteLine((ConvertTo-Json -Compress -Depth 7 -InputObject $taskObservation))
            throw 'PModeProbe did not provide a fresh elevated Performance observation and clean task exit'
        }
        $mode = $taskObservation.mode
        $pdhStart = Get-QpcMs
        $utcStart = [DateTime]::UtcNow
        $samples = @($query.Read())
        $utcEnd = [DateTime]::UtcNow
        $pdhEnd = Get-QpcMs
        if ([Math]::Abs(($utcEnd - $utcStart).TotalMilliseconds - ($pdhEnd - $pdhStart)) -gt 100) {
            throw 'PDH UTC/QPC bracket discontinuity'
        }
        if ($samples.Count -eq 0 -or $samples.Count -gt 128) { throw 'Missing or oversize WDDM batch' }
        $counters = @($samples | ForEach-Object {
            $sampleUtc = [DateTimeOffset]::Parse($_.utc).UtcDateTime
            if ($sampleUtc -lt $utcStart.AddMilliseconds(-100) -or $sampleUtc -gt $utcEnd.AddMilliseconds(100)) {
                throw 'PDH sample timestamp outside query bracket'
            }
            @{ path=$_.path; status=$_.status; value=$_.value; utc=$sampleUtc.ToString('o'); counter_type=$_.counter_type }
        })
        $frame = [ordered]@{ id=$lastRequest; kind='gpu_host'; capture=$capture; end=(Get-QpcMs);
            boot=$startupBoot.filetime; boot_end=$startupBoot.filetime; boot_record=$startupBoot.record; boot_end_record=$startupBoot.record;
            segment='local'; pmode=$mode.Mode; counters=$counters;
            pmode_observation=$taskObservation; pdh_capture=$pdhStart; pdh_end=$pdhEnd;
            utc_start=$utcStart.ToString('o'); utc_end=$utcEnd.ToString('o') }
        [Console]::WriteLine((ConvertTo-Json -Depth 6 -Compress -InputObject $frame))
    }
    if (!$shutdownAudited) {
        throw 'GPU host closed on EOF without completed shutdown audit'
    }
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
} finally {
    if ($null -ne $query) { $query.Dispose() }
}
