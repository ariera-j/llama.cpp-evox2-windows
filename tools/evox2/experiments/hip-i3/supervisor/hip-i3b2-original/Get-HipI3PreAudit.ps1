#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$MemoryModule,
    [Parameter(Mandatory)][string]$StartupModule,
    [Parameter(Mandatory)][string]$CommonModule
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)

Import-Module -Name $MemoryModule -ErrorAction Stop
Import-Module -Name $StartupModule -ErrorAction Stop
Import-Module -Name $CommonModule -ErrorAction Stop
$memory = Get-Evox2SystemMemory
$startup = Get-Evox2OsStartup
$pmode = Get-Evox2PModeMetadata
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

$bios = Get-ItemProperty -LiteralPath 'HKLM:\HARDWARE\DESCRIPTION\System\BIOS'
$conflicts = @(Get-Process | Where-Object {
    $_.ProcessName -match '^(llama-.*|evox2-(model-load-diag|adlx-gpu-monitor)|ninja|cmake|clang|clang\+\+|cl|test-backend-ops)$'
} | Select-Object ProcessName, Id)
$drive = [IO.DriveInfo]::new('C:\')
$pagefiles = try {
    @{ Status = 'OK'; Values = @(Get-CimInstance Win32_PageFileUsage -OperationTimeoutSec 3 |
        Select-Object Name, AllocatedBaseSize, CurrentUsage, PeakUsage) }
} catch {
    @{ Status = 'Unavailable'; ErrorId = $_.FullyQualifiedErrorId }
}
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
[Console]::WriteLine(($result | ConvertTo-Json -Depth 10 -Compress))
