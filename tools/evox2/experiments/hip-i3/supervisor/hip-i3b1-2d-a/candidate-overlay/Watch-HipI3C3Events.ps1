#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$RunDirectory,
    [Parameter(Mandatory)][int]$ParentId,
    [Parameter(Mandatory)][ValidatePattern('\A[0-9a-f]{32}\z')][string]$RunId,
    [Parameter(Mandatory)][long]$SystemAfter,
    [Parameter(Mandatory)][long]$ApplicationAfter,
    [switch]$Once
)
$ErrorActionPreference = 'Stop'
if ($RunDirectory -ine (Join-Path 'C:\llama-build\_logs\codex\hip-i3c3-b12da' $RunId)) {
    throw 'Event worker run directory mismatch.'
}
if (![Diagnostics.Stopwatch]::IsHighResolution) { throw 'C3 requires QPC.' }

# I1 Get-EventAudit uses the oldest/latest and a complete bounded RecordID query.
# Keep the original XML for all rows so replay can classify each event independently.
function Get-C3EventAudit([string]$Channel, [long]$After) {
    $latest = (Get-WinEvent -LogName $Channel -MaxEvents 1 -ErrorAction Stop).RecordId
    $oldest = (Get-WinEvent -LogName $Channel -Oldest -MaxEvents 1 -ErrorAction Stop).RecordId
    if ($null -eq $latest -or $null -eq $oldest -or $latest -lt $After -or $oldest -gt $After) {
        throw "Event cursor regressed or unavailable: $Channel $After"
    }
    if ($latest - $After -gt 128) { throw "Event batch exceeds run bound: $Channel" }
    $records = @()
    if ($latest -gt $After) {
        $query = "*[System[(EventRecordID > $After) and (EventRecordID <= $latest)]]"
        $events = @(Get-WinEvent -LogName $Channel -FilterXPath $query -ErrorAction Stop | Sort-Object RecordId)
        if ($events.Count -ne ($latest - $After)) { throw "Incomplete event interval: $Channel" }
        foreach ($event in $events) { $records += [string]$event.ToXml() }
    }
    return @{ oldest = [long]$oldest; after = $After; latest = [long]$latest; xml = @($records) }
}

$parent = [Diagnostics.Process]::GetProcessById($ParentId)
$null = $parent.Handle
$path = Join-Path $RunDirectory 'events.jsonl'
$stopPath = Join-Path $RunDirectory 'events-stop'
$file = [IO.File]::Open($path, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::Read)
$writer = [IO.StreamWriter]::new($file, [Text.UTF8Encoding]::new($false))
try {
    while (!$parent.HasExited -and ![IO.File]::Exists($stopPath)) {
        $clock = [Diagnostics.Stopwatch]::StartNew()
        $begin = [Diagnostics.Stopwatch]::GetTimestamp()
        $system = Get-C3EventAudit 'System' $SystemAfter
        $application = Get-C3EventAudit 'Application' $ApplicationAfter
        $end = [Diagnostics.Stopwatch]::GetTimestamp()
        $writer.WriteLine((ConvertTo-Json -InputObject @{
            qpc_start = $begin; qpc_end = $end; system = $system; application = $application
        } -Compress -Depth 5))
        $writer.Flush()
        if ($Once) { break }
        $SystemAfter = $system.latest
        $ApplicationAfter = $application.latest
        $delay = 2000 - $clock.ElapsedMilliseconds
        if ($delay -gt 0) { Start-Sleep -Milliseconds $delay }
    }
} finally {
    $writer.Dispose()
    $parent.Dispose()
}
