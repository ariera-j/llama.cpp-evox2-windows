#requires -Version 5.1
[CmdletBinding()]
param(
    [ValidateSet('Plan','Run','CpuSmoke')][string]$Mode = 'Plan',
    [ValidateSet('64k-unsloth-mtp-off','64k-unsloth-mtp-dense','64k-unsloth-mtp-qsa','short-unsloth-mtp-off','short-unsloth-mtp-dense','short-unsloth-mtp-qsa','short-rocmfp4-fast-mtp-qsa')][string]$Case = '64k-unsloth-mtp-off',
    [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$')][string]$RunId,
    [ValidatePattern('^luid_0x[0-9a-f]{8}_0x[0-9a-f]{8}$')][string]$TargetLuid,
    [string]$LogRoot = (Join-Path $env:LOCALAPPDATA 'Evox2\D5D-B')
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$runsPath = Join-Path $PSScriptRoot 'ATTENDED-RUNS.json'
if ((Get-FileHash -LiteralPath $runsPath -Algorithm SHA256).Hash -ne '9d068f45a4c2eac9559d73ff8c9958d248846812e8b0aef6ebc3ff46b4234fd1') { throw 'Attended case definition hash mismatch' }
$runs = Get-Content -LiteralPath "$PSScriptRoot\ATTENDED-RUNS.json" -Raw | ConvertFrom-Json
$cell = $runs.PSObject.Properties[$Case].Value
$wallSeconds = [int]$cell.wall_seconds
$wallMs = [int64]$wallSeconds * 1000L
$ramTimeoutSeconds = $wallSeconds + 30
if ($Mode -eq 'Plan') {
    [ordered]@{
        case = $Case
        wall_seconds = $wallSeconds
        wall_ms = $wallMs
        ram_timeout_seconds = $ramTimeoutSeconds
        owner_deadline_ms = $wallMs + 7000L
        invocation = $cell
    } | ConvertTo-Json -Depth 5
    return
}
$cpu = $Mode -eq 'CpuSmoke'
if (!$cpu -and $cell.preparation_status -eq 'HOLD') { throw "Trial HOLD. $($cell.hold_reason)" }
if (!$cpu -and !$TargetLuid) { throw 'Specify the current Radeon -TargetLuid from the preflight.' }
if (!$cpu -and ((Get-Process -Id $PID).SessionId -eq 0 -or $env:SSH_CONNECTION)) {
    throw 'Launch Run at the attended Windows console.'
}
if (!$RunId) { throw 'Specify a distinct -RunId for this trial.' }

$automation = 'C:\llama-build\automation'
$tools = "$automation\d5c1-02650fdc\tools\evox2"
$safety = "$automation\d5c-r3b-safety-staging\tools\evox2\benchmark\safety\Evox2.SafetyGuard.psm1"
$adlxExe = "$automation\hip-i3c3-b3\standard\evox2-adlx-gpu-monitor.exe"
$pciExe = "$automation\wddm-id-b3-r1\wddm-adapter-address.exe"
$null = [IO.Directory]::CreateDirectory($LogRoot)
$dir = Join-Path $LogRoot $RunId
$null = New-Item -ItemType Directory -Path $dir
$stopPath = Join-Path $dir 'stop'
$stdout = Join-Path $dir 'cli.stdout'
$stderr = Join-Path $dir 'cli.stderr'
$gpuCsv = Join-Path $dir 'adlx-gpu.csv'
$resourceCsv = Join-Path $dir 'resources.csv'
$record = [ordered]@{ attempt = $RunId; case = $Case; directory = $dir; cpu_smoke = $cpu; wall_seconds = $wallSeconds; ram_timeout_seconds = $ramTimeoutSeconds; status = 'HOLD' }
$envOverrides = [Collections.Generic.Dictionary[string,string]]::new([StringComparer]::OrdinalIgnoreCase)
foreach ($item in $cell.environment.PSObject.Properties) {
    if ($null -eq $item.Value) { $envOverrides[$item.Name] = [NullString]::Value }
    else { $envOverrides[$item.Name] = [string]$item.Value }
}
function Save-Json($Value, [string]$Name) {
    [IO.File]::WriteAllText((Join-Path $dir $Name), ($Value | ConvertTo-Json -Depth 12), [Text.UTF8Encoding]::new($false))
}
function Get-MemorySnapshot {
    $m = [Evox2LocalSafetyChild]::ReadMemory()
    return [ordered]@{ ram = $m.ullAvailPhys; commit = $m.ullAvailPageFile }
}
function Get-EventWatermarks {
    return [ordered]@{
        System = (Get-WinEvent -LogName System -MaxEvents 1).RecordId
        Application = (Get-WinEvent -LogName Application -MaxEvents 1).RecordId
    }
}

$mutex = [Threading.Mutex]::new($false, 'Local\Evox2-D5C-2A')
$locked = $false
$child = $null
$target = $null
$detail = $null
$adlx = $null
$resource = $null
try {
    try { $locked = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $locked = $true }
    if (!$locked) { throw 'Another attended trial owns this Windows session.' }
    if (!$cpu) {
        $exec = $cell.executable
        $argLine = $cell.argument_line
        $cwd = Split-Path -Parent $exec
        $preflight = & "$PSScriptRoot\Test-D5DBAttendedInputs.ps1" -TargetLuid $TargetLuid | ConvertFrom-Json
        Save-Json $preflight 'preflight.json'
        if ($preflight.restart_pending -or $preflight.competing_processes.Count -gt 0 -or
            !$preflight.pmode.ProbeSucceeded -or $preflight.pmode.Mode -ne 'Performance' -or !$preflight.wddm_candidate.ok) {
            throw 'Check reboot, competing processes, P-MODE and the selected WDDM instance in preflight.json.'
        }
        foreach ($name in 'HIP_VISIBLE_DEVICES','ROCR_VISIBLE_DEVICES','CUDA_VISIBLE_DEVICES','GPU_DEVICE_ORDINAL') {
            if ([Environment]::GetEnvironmentVariable($name)) { throw "Review inherited device selection: $name" }
        }
        foreach ($name in [Environment]::GetEnvironmentVariables().Keys) {
            if ($name -like 'LLAMA_ARG_*' -and !$envOverrides.ContainsKey($name)) {
                throw "Review inherited CLI override: $name"
            }
        }
        $pciRaw = & $pciExe $TargetLuid
        if ($LASTEXITCODE -ne 0) { throw 'WDDM-to-PCI lookup failed' }
        $pci = $pciRaw | ConvertFrom-Json
        Save-Json $pci 'wddm-pci.json'
        if ($pci.bus -ne 197 -or $pci.device -ne 0 -or $pci.function -ne 0) { throw 'WDDM PCI differs from the pinned Radeon/ROCm0 match (197:0:0 decimal).' }
        Import-Module $safety
        Import-Module "$tools\lib\Evox2.Common.psm1"
        Import-Module "$tools\benchmark\Evox2.Benchmark.psm1"
        Import-Module "$tools\benchmark\Evox2.RamDetail.psm1"
        Save-Json $cell 'conditions.json'
    } else {
        if ((Get-FileHash -LiteralPath $safety -Algorithm SHA256).Hash -ne '1c8d9b80e006aa53eb650e2e4f077e290414efc974cc2b810f4a6b1d3768d9fb') { throw 'Native module hash mismatch' }
        Import-Module $safety
        Initialize-Evox2LocalSafetyType
        $exec = "$PSHOME\powershell.exe"
        $cwd = $dir
        $argLine = '-NoProfile -NonInteractive -Command "Set-Content -LiteralPath ''cpu-running'' -Value ''started''; Start-Sleep -Seconds 20"'
    }
    Write-Host "Run directory: $dir"
    Write-Host "Manual STOP directory: $stopPath"
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $record.started_utc = [DateTime]::UtcNow.ToString('o')
    $child = [Evox2LocalSafetyChild]::new($exec, $argLine, $cwd, $stdout, $stderr, $envOverrides)
    $record.child_pid = $child.Pid
    $record.child_creation_filetime = $child.CreationFiletime.ToString()
    Write-Host "Owned suspended PID: $($child.Pid)"
    if (!$cpu) {
        $target = [Diagnostics.Process]::GetProcessById($child.Pid)
        $null = $target.Handle
        $settings = @{
            IntervalMs = 250; PreSeconds = 3; PostSeconds = 5; ReadyTimeoutSeconds = 10
            TimeoutSeconds = $ramTimeoutSeconds; PeakThresholdMiB = 64; RecoveryToleranceMiB = 128
        }
        $detail = New-Evox2RamDetail $dir $RunId $settings $stdout $stderr
        Start-Evox2RamDetail $detail
        Wait-Evox2RamDetailReady $detail
        $adlx = Start-Evox2AdlxGpuMonitor -Executable $adlxExe -TargetProcessId $detail.Process.Id -IntervalMs 2000 -GpuIndex 0 -OutputPath $gpuCsv -StdOutPath "$dir\adlx.stdout" -StdErrPath "$dir\adlx.stderr"
        $null = $adlx.Handle
        $resourceArgs = @('-NoProfile','-NonInteractive','-ExecutionPolicy','RemoteSigned','-File',
            "$tools\benchmark\Monitor-LlamaProcess.ps1",'-TargetProcessId',[string]$child.Pid,
            '-LogPath',$resourceCsv,'-RunId',$RunId,'-IntervalSeconds','2')
        $resource = Start-Process -FilePath "$PSHOME\powershell.exe" -ArgumentList (
            ($resourceArgs | ForEach-Object { ConvertTo-Evox2WindowsArgument -Value $_ }) -join ' '
        ) -RedirectStandardError "$dir\resource.stderr" -NoNewWindow -PassThru
        $null = $resource.Handle
        Wait-Evox2RamBaseline $detail
        $ready = [Diagnostics.Stopwatch]::StartNew()
        while (!$adlx.HasExited -and (Get-Evox2AdlxCsvSampleCount $gpuCsv) -lt 1 -and
               !$child.StopLatched -and ![IO.Directory]::Exists($stopPath) -and $ready.ElapsedMilliseconds -lt 10000) {
            Start-Sleep -Milliseconds 100
        }
        if ($adlx.HasExited -or (Get-Evox2AdlxCsvSampleCount $gpuCsv) -lt 1 -or $resource.HasExited) { throw 'Telemetry did not start. Check ADLX and Resource logs.' }
        $record.boot_before = Get-Evox2LiveBootIdentity
        $record.wddm_before = Get-Evox2HostWddmSnapshot -TargetLuid $TargetLuid
        $record.event_observed_before = Get-EventWatermarks
        if (!$record.wddm_before.ok -or $record.boot_before.boot_time_filetime -ne $preflight.boot.boot_time_filetime -or
            $record.boot_before.boot_record_id -ne $preflight.boot.boot_record_id) { throw 'Boot or WDDM changed before release.' }
        Write-Evox2RamLaunch $detail
        Connect-Evox2RamTarget $detail $target
    } elseif ($Case -eq '64k-unsloth-mtp-off') {
        [void][IO.Directory]::CreateDirectory($stopPath)
    }
    $record.release_memory = Get-MemorySnapshot
    $remaining = $wallMs - $clock.ElapsedMilliseconds
    if ([IO.Directory]::Exists($stopPath)) {
        [void]$child.TriggerImmediateStop('pre_release_stop_latch','Manual STOP was present before Resume.')
    } elseif ($remaining -le 0 -or $record.release_memory.ram -lt 18GB -or $record.release_memory.commit -lt 110GB) {
        [void]$child.TriggerImmediateStop('pre_release_gate_failed','Deadline or native memory start floor.')
    } else {
        $child.Resume()
        $child.StartFastStopWatchdog($stopPath, [Math]::Max(1L, $wallMs - $clock.ElapsedMilliseconds), [uint64]16GB, [uint64]16GB, 0, 25)
        if ($cpu) {
            while (!(Test-Path -LiteralPath "$dir\cpu-running") -and $clock.ElapsedMilliseconds -lt 8000 -and !$child.Wait(50)) {}
            if (!(Test-Path -LiteralPath "$dir\cpu-running")) { throw 'CPU child did not reach its startup marker.' }
            [void][IO.Directory]::CreateDirectory($stopPath)
        }
    }
    $ownerDeadline = if ($cpu) { 12000 } else { $wallMs + 7000L }
    while (!$child.Wait(100)) {
        if ($clock.ElapsedMilliseconds -ge $ownerDeadline) { throw 'Job did not exit by its deadline.' }
    }
} catch {
    $record.error = $_.Exception.Message
} finally {
    try {
        if ($child) {
            try {
                if (!$child.Wait(0)) { [void]$child.TriggerImmediateStop('owner_cleanup','Attended runner cleanup.') }
                $child.StopWatchdog()
                $query = $child.QueryActivePids()
                $record.released = $child.Released
                $record.stop_reason = $child.StopReason
                $record.terminate_ok = $child.WatchdogTerminateResult.Succeeded
                $record.job_query_ok = $query.QuerySucceeded
                $record.residual_pids = @($query.Pids)
                if ($child.Wait(0)) { $record.child_exit = $child.GetExitCode() }
            } finally { $child.Dispose() }
        }
        if ($detail) {
            Stop-Evox2RamDetail $detail $target
            $record.ram_detail_error = $detail.Error
        }
        foreach ($entry in @{ adlx = $adlx; resource = $resource }.GetEnumerator()) {
            if (!$entry.Value) { continue }
            if (!$entry.Value.WaitForExit(5000)) {
                $entry.Value.Kill()
                $record["$($entry.Key)_forced_cleanup"] = $true
                [void]$entry.Value.WaitForExit(2000)
            }
            $record["$($entry.Key)_exited"] = $entry.Value.HasExited
            if ($entry.Value.HasExited) { $record["$($entry.Key)_exit"] = $entry.Value.ExitCode }
        }
        if ($cpu) {
            $expected = if ($Case -eq '64k-unsloth-mtp-off') { 'pre_release_stop_latch' } else { 'operator_stop_latch' }
            if (!$record.error -and $record.stop_reason -eq $expected -and
                $record.released -eq ($Case -ne '64k-unsloth-mtp-off') -and $record.terminate_ok -and
                $record.job_query_ok -and $record.residual_pids.Count -eq 0) { $record.status = 'CPU_SMOKE_PASS' }
        } elseif ($record.released) {
            $record.finished_memory = Get-MemorySnapshot
            $record.wddm_after = Get-Evox2HostWddmSnapshot -TargetLuid $TargetLuid
            $record.boot_after = Get-Evox2LiveBootIdentity
            $record.event_observed_after = Get-EventWatermarks
            $record.pmode_after = Get-Evox2PModeMetadata
            $record.adlx_samples = Get-Evox2AdlxCsvSampleCount $gpuCsv
            if ($detail) { $record.ram_detail = Get-Evox2RamDetailResult $detail $gpuCsv }
            if ((Test-Path -LiteralPath $stderr) -and (Test-Path -LiteralPath $stdout)) {
                $output = [IO.File]::ReadAllText($stdout) + "`n" + [IO.File]::ReadAllText($stderr)
                $record.cli_metrics = ConvertFrom-Evox2LlamaCliResult -Text $output
            }
            if (!$record.error -and !$record.stop_reason -and $record.child_exit -eq 0 -and
                $record.job_query_ok -and $record.residual_pids.Count -eq 0 -and
                $record.finished_memory.ram -ge 16GB -and $record.finished_memory.commit -ge 16GB -and
                $record.pmode_after.ProbeSucceeded -and $record.pmode_after.Mode -eq 'Performance' -and
                $record.wddm_after.ok -and $record.wddm_after.instance_name -eq $record.wddm_before.instance_name -and
                $record.wddm_after.dedicated_bytes - $record.wddm_before.dedicated_bytes -le 4GB -and
                $record.wddm_after.shared_bytes - $record.wddm_before.shared_bytes -le 4GB -and
                $record.boot_after.boot_time_filetime -eq $record.boot_before.boot_time_filetime -and
                $record.boot_after.boot_record_id -eq $record.boot_before.boot_record_id -and
                !$record.ram_detail_error -and $record.adlx_samples -gt 0 -and
                $record.adlx_exited -and $record.adlx_exit -eq 0 -and !$record.adlx_forced_cleanup -and
                $record.resource_exited -and $record.resource_exit -eq 0 -and !$record.resource_forced_cleanup -and
                (Test-Path -LiteralPath $resourceCsv)) { $record.status = 'OPERATOR_REVIEW_REQUIRED' }
        }
    } catch {
        $record.cleanup_or_collection_error = $_.Exception.Message
    } finally {
        $record.finished_utc = [DateTime]::UtcNow.ToString('o')
        if ($locked) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
        Save-Json $record 'result.json'
    }
}
Get-Content -LiteralPath "$dir\result.json" -Raw -Encoding UTF8
if ($record.status -eq 'HOLD') { throw "Trial HOLD. Review $dir\result.json" }
