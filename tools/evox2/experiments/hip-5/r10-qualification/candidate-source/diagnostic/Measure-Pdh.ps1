#requires -Version 5.1
param([ValidatePattern('^luid_0x[0-9a-f]{8}_0x[0-9a-f]{8}$')][string]$Luid)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$clock = [Diagnostics.Stopwatch]::StartNew()
$routes = @('\GPU Adapter Memory(*)\Dedicated Usage', '\GPU Adapter Memory(*)\Shared Usage')
function Select-Adapter($Rows) {
    $target = @($Rows | Where-Object { $_.path -match ('\(' + $Luid + '_') })
    if ($target.Count -ne 2) { throw 'Wrong number of bound adapter counters' }
    foreach ($metric in 'Dedicated Usage', 'Shared Usage') {
        $matchesForMetric = @($target | Where-Object {
            $_.path.EndsWith("($($Luid)_phys_0)\$metric", [StringComparison]::OrdinalIgnoreCase)
        })
        if ($matchesForMetric.Count -ne 1) { throw 'Missing or ambiguous phys_0 counter' }
        $row = $matchesForMetric[0]
        if ($row.status -notin 0,1 -or $row.value -lt 0 -or [math]::Truncate($row.value) -ne $row.value) {
            throw 'Invalid counter status or value'
        }
        $row
    }
}
function Read-Sample($Query, [int]$Interval=0) {
    $start = $clock.Elapsed.TotalMilliseconds
    $utcStart = [DateTime]::UtcNow
    $rows = if ($null -eq $Query) {
        $options = @{Counter=$routes; ErrorAction='Stop'}
        if ($Interval -gt 0) { $options.SampleInterval = $Interval }
        (Get-Counter @options).CounterSamples | ForEach-Object {
            @{path=$_.Path; status=$_.Status; value=$_.CookedValue; utc=$_.Timestamp.ToUniversalTime().ToString('o')}
        }
    } else {
        $Query.Read()
    }
    $utcEnd = [DateTime]::UtcNow
    $end = $clock.Elapsed.TotalMilliseconds
    if (!$script:Luid) {
        $names = @($rows | ForEach-Object {
            if ($_.path -match '\((luid_0x[0-9a-f]{8}_0x[0-9a-f]{8})_phys_0\)') { $Matches[1] }
        } | Sort-Object -Unique)
        if ($names.Count -ne 1) { throw 'PDH-only diagnostic requires one unambiguous phys_0 LUID' }
        $script:Luid = $names[0]
    }
    $selected = @(Select-Adapter $rows)
    if ([Math]::Abs(($utcEnd - $utcStart).TotalMilliseconds - ($end - $start)) -gt 100) {
        throw 'PDH UTC/QPC bracket discontinuity'
    }
    foreach ($row in $selected) {
        $sampleUtc = [DateTimeOffset]::Parse($row.utc).UtcDateTime
        if ($sampleUtc -lt $utcStart.AddMilliseconds(-100) -or $sampleUtc -gt $utcEnd.AddMilliseconds(100)) {
            throw ('Counter timestamp outside bracket: native={0} value={1:o} begin={2:o} end={3:o}' -f
                ($null -ne $Query), $sampleUtc, $utcStart, $utcEnd)
        }
    }
    @{duration_ms=$end-$start; utc_start=$utcStart.ToString('o'); utc_end=$utcEnd.ToString('o'); counters=$selected}
}
$baseline = Read-Sample $null
$baselineTwoSeconds = Read-Sample $null 2
$buildStart = $clock.Elapsed.TotalMilliseconds
Add-Type -Path (Join-Path $PSScriptRoot '..\live\PpGpuPdh.cs')
$openStart = $clock.Elapsed.TotalMilliseconds
$query = [PpGpuPdh]::new()
try {
    $openMs = $clock.Elapsed.TotalMilliseconds - $openStart
    $samples = @(for ($i=0; $i -lt 4; ++$i) {
        Read-Sample $query
        if ($i -lt 3) { Start-Sleep -Milliseconds 250 }
    })
} finally {
    $query.Dispose()
}
$json = ConvertTo-Json -Compress -Depth 8 -InputObject @{
    luid=$Luid; baseline=$baseline; baseline_explicit_2s=$baselineTwoSeconds; add_type_ms=$openStart-$buildStart; query_open_ms=$openMs; samples=$samples; query_closed=$true
}
if ($json.Length -gt 16384) { throw 'PDH diagnostic output limit' }
[Console]::WriteLine($json)
