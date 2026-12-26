#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$SafetyModule,
    [Parameter(Mandatory = $true)][string]$OutputRoot,
    [ValidateSet('Normal','AbnormalChild','IdentityMismatch')][string]$Scenario = 'Normal'
)
$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSEdition -ne 'Desktop' -or $PSVersionTable.PSVersion.Major -ne 5) {
    throw 'This fixture requires Windows PowerShell 5.1.'
}
if ((Get-FileHash -LiteralPath $SafetyModule).Hash -ne '1c8d9b80e006aa53eb650e2e4f077e290414efc974cc2b810f4a6b1d3768d9fb') {
    throw 'The attended SafetyGuard module hash differs from the fixed E2C2 pin.'
}
Import-Module $SafetyModule
& (Get-Module Evox2.SafetyGuard) { Initialize-Evox2LocalSafetyType }

$dir = Join-Path (Get-Item -LiteralPath $OutputRoot).FullName ('m01-' + $Scenario + '-' + [guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($dir)
Write-Output "Evidence directory $dir"
$evox2 = $PSScriptRoot
for ($level = 0; $level -lt 5; $level++) { $evox2 = Split-Path -Parent $evox2 }
$resourceScript = Join-Path $evox2 'benchmark\Monitor-LlamaProcess.ps1'
$dummy = Join-Path $dir 'Wait-Dummy.ps1'
$release = Join-Path $dir 'release'
$stop = Join-Path $dir 'stop'
$csv = Join-Path $dir 'resources.csv'
$exe = Join-Path $PSHOME 'powershell.exe'
$dummyCode = if ($Scenario -eq 'AbnormalChild') { 9 } else { 0 }
[IO.File]::WriteAllText($dummy, @'
param([int]$ExitValue)
$clock = [Diagnostics.Stopwatch]::StartNew()
while (![IO.File]::Exists((Join-Path $PSScriptRoot 'release')) -and $clock.ElapsedMilliseconds -lt 12000) {
    Start-Sleep -Milliseconds 50
}
if (![IO.File]::Exists((Join-Path $PSScriptRoot 'release'))) { exit 88 }
exit $ExitValue
'@, [Text.UTF8Encoding]::new($true))

# No GPU or real PerfMon probe. The second collection releases the dummy naturally.
$counterState = @{ calls = 0 }
function Get-Counter {
    [CmdletBinding()]
    param([string[]]$Counter)
    $counterState.calls++
    if ($counterState.calls -eq 2) {
        [IO.File]::WriteAllText($release, '')
        if (!$child.Wait(4000)) { throw 'Dummy natural-exit deadline.' }
    }
    [pscustomobject]@{ CounterSamples = @(foreach ($path in $Counter) {
        [pscustomobject]@{ Path = '\fixture' + $path.Replace('*', 'dummy'); Status = 0; CookedValue = 0.0 }
    }) }
}

$child = $null
$record = [ordered]@{ scenario = $Scenario; status = 'HOLD'; runner_pid = $PID; child_path = $exe }
try {
    $envOverrides = [Collections.Generic.Dictionary[string,string]]::new([StringComparer]::OrdinalIgnoreCase)
    $child = [Evox2LocalSafetyChild]::new($exe, "-NoProfile -NonInteractive -File `"$dummy`" -ExitValue $dummyCode",
        $dir, (Join-Path $dir 'dummy.stdout'), (Join-Path $dir 'dummy.stderr'), $envOverrides)
    $record.child_pid = $child.Pid
    $record.child_creation_filetime = $child.CreationFiletime.ToString()
    $memory = [Evox2LocalSafetyChild]::ReadMemory()
    if ($memory.ullAvailPhys -lt 18GB -or $memory.ullAvailPageFile -lt 110GB) { throw 'Attended start memory floor was not met.' }
    $identity = $child.CreationFiletime
    if ($Scenario -eq 'IdentityMismatch') { $identity++ }
    else {
        $child.Resume()
        $child.StartFastStopWatchdog($stop, 16000, [uint64]16GB, [uint64]16GB, 0, 25)
    }
    $monitorError = $null
    try {
        & $resourceScript -TargetProcessId $child.Pid -LogPath $csv -RunId 'm01-native' -IntervalSeconds 2 `
            -ExpectedTargetPath $exe -ExpectedCreationFiletime $identity
    } catch { $monitorError = $_.Exception.Message }
    $record.resource_error = $monitorError
    $record.counter_calls = $counterState.calls
    if ($Scenario -eq 'IdentityMismatch') {
        if ($monitorError -notlike '*identity mismatch*' -or [IO.File]::Exists("$csv.complete.json") -or $counterState.calls -ne 0) {
            throw 'Mismatched suspended target was not rejected before sampling.'
        }
        [void]$child.TriggerImmediateStop('fixture_identity_rejected','Owned suspended dummy cleanup.')
    } else {
        if ($monitorError -or !$child.Wait(0) -or $child.StopLatched -or $child.GetExitCode() -ne $dummyCode) {
            throw 'Failed to observe the expected natural child exit.'
        }
        $record.child_exit = $child.GetExitCode()
        $receipt = Get-Content -LiteralPath "$csv.complete.json" -Raw | ConvertFrom-Json
        $rows = @(Import-Csv -LiteralPath $csv)
        if ($receipt.monitor_pid -ne $PID -or $receipt.child_pid -ne $child.Pid -or $receipt.child_path -ine $exe -or
            $receipt.child_creation_filetime -cne $record.child_creation_filetime -or $receipt.child_exit -ne $dummyCode -or
            $receipt.samples_written -ne 1 -or $rows.Count -ne 1 -or $rows[0].SampleIndex -ne '1' -or $counterState.calls -ne 2) {
            throw 'Native resource receipt and last committed sample mismatch.'
        }
    }
    $query = $child.QueryActivePids()
    $record.residual_pids = @($query.Pids)
    $record.job_query_ok = $query.QuerySucceeded
    if (!$query.QuerySucceeded -or $record.residual_pids.Count -ne 0) { throw 'Dummy Job did not empty.' }
    $record.status = 'FIXTURE_PASS'
} finally {
    if ($child) {
        if (!$child.Wait(0)) { [void]$child.TriggerImmediateStop('fixture_cleanup','Owned dummy cleanup.') }
        $record.stop_reason = $child.StopReason
        $child.Dispose()
    }
    [IO.File]::WriteAllText((Join-Path $dir 'fixture.json'), ($record | ConvertTo-Json -Depth 4), [Text.UTF8Encoding]::new($false))
}
Write-Output "PASS native resource fixture $Scenario"
