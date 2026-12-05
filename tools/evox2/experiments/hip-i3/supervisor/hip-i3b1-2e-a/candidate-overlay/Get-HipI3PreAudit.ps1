#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)][int]$SupervisorId,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-f]{32}$')][string]$RunId,
    [Parameter(Mandatory)][ValidateSet('pre', 'post', 'c0')][string]$AuditRole,
    [switch]$SkipPerfMon,
    [switch]$NoCim
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
if ($AuditRole -eq 'c0' -and $SupervisorId -ne $PID) { throw 'C0-A-2 auditor identity mismatch.' }
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)

$standard = Join-Path $PSScriptRoot 'standard'
Import-Module -Name (Join-Path $standard 'Evox2.Memory.psm1') -Force -ErrorAction Stop
Import-Module -Name (Join-Path $standard 'Evox2.OsStartup.psm1') -Force -ErrorAction Stop
Import-Module -Name (Join-Path $standard 'Evox2.Common.psm1') -Force -ErrorAction Stop
$memory = Get-Evox2SystemMemory
$startup = Get-Evox2OsStartup -NoCim:$NoCim
$pmode = Get-Evox2PModeMetadata
if ($NoCim -and $startup.LastBootUpTimeSource -ne 'Kernel-General/12.StartTime') {
    throw 'No native event boot identity.'
}
if (!$startup.LastBootUpTimeUtc -or $null -eq $startup.UptimeSeconds -or !$pmode.ProbeSucceeded) {
    throw 'Required boot or P-MODE channel is unavailable.'
}

$cursors = @{}
foreach ($channel in @('System', 'Application')) {
    $last = (Get-WinEvent -LogName $channel -MaxEvents 1 -ErrorAction Stop).RecordId
    $first = (Get-WinEvent -LogName $channel -Oldest -MaxEvents 1 -ErrorAction Stop).RecordId
    if ($null -eq $first -or $null -eq $last -or $first -gt $last) { throw 'Event cursor unavailable.' }
    $cursors[$channel] = @{ Oldest = $first; Latest = $last }
}

$metrics = @()
if (!$SkipPerfMon) {
    $paths = @('\GPU Adapter Memory(*)\Dedicated Usage', '\GPU Adapter Memory(*)\Shared Usage',
        '\Memory\Pages Input/sec', '\Memory\Page Reads/sec', '\Memory\Page Faults/sec',
        '\PhysicalDisk(_Total)\Disk Read Bytes/sec', '\PhysicalDisk(_Total)\Disk Write Bytes/sec')
    $metrics = foreach ($metricPath in $paths) {
        $rows = @((Get-Counter -Counter $metricPath -ErrorAction Stop).CounterSamples)
        if ($rows.Count -eq 0) { throw ('Missing PerfMon counter: ' + $metricPath) }
        foreach ($row in $rows) {
            if ($row.Status -ne 0 -or [double]::IsNaN($row.CookedValue) -or
                    [double]::IsInfinity($row.CookedValue) -or $row.CookedValue -lt 0) {
                throw ('Invalid PerfMon counter: ' + $metricPath)
            }
            @{ Path = $row.Path; Value = $row.CookedValue; Status = $row.Status }
        }
    }
}

$bios = Get-ItemProperty -LiteralPath 'HKLM:\HARDWARE\DESCRIPTION\System\BIOS'
$conflicts = @(Get-Process | Where-Object {
    $_.ProcessName -match '^(llama-.*|evox2-(model-load-diag|limited-gpu-probe|adlx-gpu-monitor)|ninja|cmake|clang|clang\+\+|cl|test-backend-ops)$'
} | Select-Object ProcessName, Id)
$drive = [IO.DriveInfo]::new('C:\')
$pagefiles = if ($NoCim) {
    @{ Status = "NotRequested" }
} else {
    try {
        @{ Status = 'OK'; Values = @(Get-CimInstance Win32_PageFileUsage -OperationTimeoutSec 3 |
            Select-Object Name, AllocatedBaseSize, CurrentUsage, PeakUsage) }
    } catch {
        @{ Status = 'Unavailable'; ErrorId = $_.FullyQualifiedErrorId }
    }
}
$collector = Join-Path $PSScriptRoot 'hip_i3_process_audit.py'
$censusJson = & 'C:\Python314\python.exe' -I -B $collector --run-id $RunId --role $AuditRole --audit-pid $PID
$censusExit = $LASTEXITCODE
if ($censusExit -ne 0 -or @($censusJson).Count -ne 1) { throw 'UNKNOWN / HOLD: native census unavailable.' }
$result = [ordered]@{
    SampleUtc = [DateTime]::UtcNow.ToString('o')
    Memory = $memory
    Startup = $startup
    PMode = $pmode
    EventCursors = $cursors
    Metrics = @($metrics)
    Conflicts = $conflicts
    BiosVersion = $bios.BIOSVersion
    DiskAvailableBytes = $drive.AvailableFreeSpace
    Pagefiles = $pagefiles
    UmaConfirmation = 'Operator confirmation required'
    DxgiHipProbe = 'Separate approval required'
}
$hostJson = ConvertTo-Json -InputObject $result -Depth 10 -Compress
# Preserve the collector's JSON arrays and integer FILETIMEs byte-for-byte inside the host snapshot.
Write-Output ($hostJson.Substring(0, $hostJson.Length - 1) + ',"C3Audit":' + $censusJson + '}')
