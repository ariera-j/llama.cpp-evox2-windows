#requires -Version 5.1
param([Parameter(Mandatory=$true)][string]$Standard)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
function Get-QpcMs {
    [long][Math]::Floor(1000.0 * [Diagnostics.Stopwatch]::GetTimestamp() / [Diagnostics.Stopwatch]::Frequency)
}
function Get-BootFileTime {
    $startup = Get-Evox2OsStartup -NoCim
    if ($startup.LastBootUpTimeSource -ne 'Kernel-General/12.StartTime' -or !$startup.LastBootUpTimeUtc) {
        throw 'Native boot identity unavailable'
    }
    [string]([DateTimeOffset]::Parse($startup.LastBootUpTimeUtc).UtcDateTime.ToFileTimeUtc())
}
try {
    Import-Module -Name (Join-Path $Standard 'Evox2.OsStartup.psm1') -ErrorAction Stop
    Import-Module -Name (Join-Path $Standard 'Evox2.Common.psm1') -ErrorAction Stop
    $lastRequest = 0
    while ($null -ne ($line = [Console]::ReadLine())) {
        if ($line.Length -gt 4096) { throw 'Oversized request' }
        $request = ConvertFrom-Json -InputObject $line
        if ($request.id -ne ($lastRequest + 1)) { throw 'Unexpected request id' }
        $lastRequest = $request.id
        if ($request.op -eq 'shutdown') {
            [Console]::WriteLine((ConvertTo-Json -Compress -InputObject @{id=$lastRequest;kind='closed'}))
            exit 0
        }
        if ($request.op -ne 'sample') { throw 'Unexpected GPU host operation' }
        $capture = Get-QpcMs
        $boot = Get-BootFileTime
        $mode = Get-Evox2PModeMetadata
        if (!$mode.ProbeSucceeded -or !$mode.Mode) { throw 'P-MODE unavailable' }
        $routes = @('\GPU Adapter Memory(*)\Dedicated Usage', '\GPU Adapter Memory(*)\Shared Usage')
        $pdhStart = Get-QpcMs
        $utcStart = [DateTime]::UtcNow
        $samples = @((Get-Counter -Counter $routes -ErrorAction Stop).CounterSamples)
        $utcEnd = [DateTime]::UtcNow
        $pdhEnd = Get-QpcMs
        if ([Math]::Abs(($utcEnd - $utcStart).TotalMilliseconds - ($pdhEnd - $pdhStart)) -gt 100) {
            throw 'PDH UTC/QPC bracket discontinuity'
        }
        if ($samples.Count -eq 0 -or $samples.Count -gt 128) { throw 'Missing or oversize WDDM batch' }
        $counters = @($samples | ForEach-Object {
            $sampleUtc = $_.Timestamp.ToUniversalTime()
            if ($sampleUtc -lt $utcStart.AddMilliseconds(-100) -or $sampleUtc -gt $utcEnd.AddMilliseconds(100)) {
                throw 'PDH sample timestamp outside query bracket'
            }
            @{ path=$_.Path; status=$_.Status; value=$_.CookedValue; utc=$sampleUtc.ToString('o') }
        })
        $bootEnd = Get-BootFileTime
        $frame = [ordered]@{ id=$lastRequest; kind='gpu_host'; capture=$capture; end=(Get-QpcMs);
            boot=$boot; boot_end=$bootEnd; segment='local'; pmode=$mode.Mode; counters=$counters;
            pdh_capture=$pdhStart; pdh_end=$pdhEnd; utc_start=$utcStart.ToString('o'); utc_end=$utcEnd.ToString('o') }
        [Console]::WriteLine((ConvertTo-Json -Depth 5 -Compress -InputObject $frame))
    }
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
