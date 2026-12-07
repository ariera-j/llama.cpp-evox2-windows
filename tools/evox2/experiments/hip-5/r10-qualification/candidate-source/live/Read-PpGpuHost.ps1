#requires -Version 5.1
param(
    [Parameter(Mandatory=$true)][string]$Standard,
    [Parameter(Mandatory=$true)][string]$PdhSource,
    [Parameter(Mandatory=$true)][ValidateRange(1,64)][int]$PModeTaskLimit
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
function Get-BootIdentity {
    $event = Get-WinEvent -FilterHashtable @{
        LogName='System'; ProviderName='Microsoft-Windows-Kernel-General'; Id=12
    } -MaxEvents 1
    $xml = [xml]$event.ToXml()
    $start = @($xml.Event.EventData.Data | Where-Object Name -eq 'StartTime')
    if ($start.Count -ne 1 -or !$start[0].'#text') { throw 'Native boot identity unavailable' }
    $stamp = [DateTimeOffset]::Parse($start[0].'#text', [Globalization.CultureInfo]::InvariantCulture)
    @{ record=$event.RecordId; filetime=[string]$stamp.UtcDateTime.ToFileTimeUtc() }
}
$query = $null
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
            [Console]::WriteLine((ConvertTo-Json -Compress -InputObject @{id=$lastRequest;kind='ready';pdh_init=$init}))
            continue
        }
        if ($request.op -eq 'shutdown') {
            [Console]::WriteLine((ConvertTo-Json -Compress -InputObject @{id=$lastRequest;kind='closed'}))
            exit 0
        }
        if ($request.op -ne 'sample') { throw 'Unexpected GPU host operation' }
        $capture = Get-QpcMs
        $boot = Get-BootIdentity
        if ($sampleCount -ge $PModeTaskLimit) { throw 'PModeProbe attempt limit reached' }
        ++$sampleCount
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
        $bootEnd = Get-BootIdentity
        $frame = [ordered]@{ id=$lastRequest; kind='gpu_host'; capture=$capture; end=(Get-QpcMs);
            boot=$boot.filetime; boot_end=$bootEnd.filetime; boot_record=$boot.record; boot_end_record=$bootEnd.record; segment='local'; pmode=$mode.Mode; counters=$counters;
            pmode_observation=$taskObservation; pdh_capture=$pdhStart; pdh_end=$pdhEnd; utc_start=$utcStart.ToString('o'); utc_end=$utcEnd.ToString('o') }
        [Console]::WriteLine((ConvertTo-Json -Depth 5 -Compress -InputObject $frame))
    }
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
} finally {
    if ($null -ne $query) { $query.Dispose() }
}
