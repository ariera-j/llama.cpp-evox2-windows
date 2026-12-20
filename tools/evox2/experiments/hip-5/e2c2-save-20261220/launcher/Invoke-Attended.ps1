#requires -Version 5.1
[CmdletBinding()]
param(
    [ValidateSet('Plan','Check','Run')][string]$Mode = 'Plan',
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-z0-9-]+$')][string]$Case,
    [ValidatePattern('^luid_0x[0-9a-f]{8}_0x[0-9a-f]{8}$')][string]$TargetLuid,
    [long]$ReviewedSystem,
    [long]$ReviewedApplication,
    [string]$ExpectedBootFileTime,
    [switch]$OperatorReady
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$runsPath = Join-Path $PSScriptRoot 'ATTENDED-RUNS.json'
if ((Get-FileHash -LiteralPath $runsPath -Algorithm SHA256).Hash -ne 'ccd099337e5a30f1083b013bb72b5ae21bef2a8037dc9ccce8e3689c43a16857') { throw 'Attended case definition hash mismatch' }
$runs = Get-Content -LiteralPath "$PSScriptRoot\ATTENDED-RUNS.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$entry = $runs.PSObject.Properties[$Case]
if (!$entry) { throw "Unknown case: $Case" }
$cell = $entry.Value
$PlannedRunId = $cell.run_id
$LogRoot = Join-Path $PSScriptRoot 'runs'
$preflightScript = Join-Path $PSScriptRoot 'Test-AttendedInputs.ps1'
$eventScript = Join-Path $PSScriptRoot 'Read-PpEventDelta.ps1'
$wallSeconds = [int]$cell.wall_seconds
$wallMs = [int64]$wallSeconds * 1000L
$ramTimeoutSeconds = $wallSeconds + 30
if ($Mode -eq 'Plan') {
    [ordered]@{
        case = $Case
        run_id = $PlannedRunId
        run_id_allocation = 'auto_sequential_on_run'
        log_directory = Join-Path $LogRoot $PlannedRunId
        stop_directory = Join-Path (Join-Path $LogRoot $PlannedRunId) "stop"
        wall_seconds = $wallSeconds
        wall_ms = $wallMs
        ram_timeout_seconds = $ramTimeoutSeconds
        owner_deadline_ms = $wallMs + 7000L
        invocation = $cell
    } | ConvertTo-Json -Depth 5
    return
}
if ((Get-FileHash -LiteralPath $preflightScript).Hash -ne 'e6241c520b84ccf7325138a18b74d2efb1acd3f3779ce564539ab69a713faa61' -or
    (Get-FileHash -LiteralPath $eventScript).Hash -ne 'afe2b1268b0c29cfe943ef7e0e8f34920a0ed0dacf7b9f76bc3fb88907ab472d') { throw 'Preflight or event reader hash mismatch.' }
if ($Mode -eq 'Check') {
    if ($TargetLuid) { & $preflightScript -Case $Case -TargetLuid $TargetLuid }
    else { & $preflightScript -Case $Case -StaticOnly }
    return
}
if ($cell.preparation_status -ne 'READY') { throw "HOLD: $($cell.hold_reason)" }
if ((Get-Process -Id $PID).SessionId -eq 0 -or $env:SSH_CONNECTION -or $env:USERNAME -ne 'ai') {
    throw 'Run requires the attended ai Windows session.'
}
if (!$OperatorReady -or !$TargetLuid -or !$ExpectedBootFileTime -or $ReviewedSystem -le 0 -or $ReviewedApplication -le 0) {
    throw 'Confirm the operator checks and supply current boot and reviewed event cursors.'
}
$automation = 'C:\llama-build\automation'
$tools = "$automation\d5c1-02650fdc\tools\evox2"
$safety = "$automation\d5c-r3b-safety-staging\tools\evox2\benchmark\safety\Evox2.SafetyGuard.psm1"
$adlxExe = "$automation\hip-i3c3-b3\standard\evox2-adlx-gpu-monitor.exe"
$pciExe = "$automation\wddm-id-b3-r1\wddm-adapter-address.exe"
$MaxEventCheckAttempts = 3
$MaxRunSequence = 999

function Reserve-AttendedRunDirectory {
    param(
        [Parameter(Mandatory=$true)][string]$Root,
        [Parameter(Mandatory=$true)][string]$BaseRunId,
        [int]$MaxSequence = 999
    )
    if ($BaseRunId -notmatch '^(.+)-(\d{3})$') {
        throw "Unexpected base run_id format: $BaseRunId"
    }
    $prefix = [string]$Matches[1]
    $startSeq = [int]$Matches[2]
    if ($startSeq -lt 1 -or $startSeq -gt $MaxSequence) {
        throw "Invalid starting sequence in base run_id: $BaseRunId"
    }
    $null = [IO.Directory]::CreateDirectory($Root)
    for ($seq = $startSeq; $seq -le $MaxSequence; $seq++) {
        $candidateId = '{0}-{1:D3}' -f $prefix, $seq
        $candidateDir = Join-Path $Root $candidateId
        if ([IO.Directory]::Exists($candidateDir) -or [IO.File]::Exists($candidateDir)) {
            continue
        }
        try {
            $null = New-Item -ItemType Directory -Path $candidateDir -ErrorAction Stop
            return [ordered]@{ run_id = $candidateId; directory = $candidateDir; sequence = $seq }
        } catch {
            $fqid = [string]$_.FullyQualifiedErrorId
            $hr = $_.Exception.HResult
            if ($fqid -like 'DirectoryExist*' -or $fqid -like 'PathAlreadyExists*' -or $hr -eq -2147024713 -or $hr -eq -2147024816) {
                continue
            }
            throw
        }
    }
    throw "RunId sequence limit ($MaxSequence) reached for prefix: $prefix"
}

function Get-EventWatermarks {
    $sysEv = Get-WinEvent -LogName System -MaxEvents 1
    $appEv = Get-WinEvent -LogName Application -MaxEvents 1
    if ($null -eq $sysEv -or $null -eq $appEv) {
        throw 'Failed to read latest event watermark from System or Application.'
    }
    return [ordered]@{
        System = [long]$sysEv.RecordId
        Application = [long]$appEv.RecordId
    }
}

function Invoke-EventDeltaRead {
    param(
        [long]$SystemBefore,
        [long]$ApplicationBefore,
        [string]$SaveFileName,
        [string]$ErrorFileName
    )
    $eventOutput = & "$PSHOME\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File $eventScript -SystemBefore $SystemBefore -ApplicationBefore $ApplicationBefore 2>&1
    $exitCode = $LASTEXITCODE
    $text = ($eventOutput | ForEach-Object { [string]$_ }) -join [Environment]::NewLine
    if ($exitCode -ne 0) {
        if ($ErrorFileName -and $dir) {
            [IO.File]::WriteAllText((Join-Path $dir $ErrorFileName), $text, [Text.UTF8Encoding]::new($false))
        }
        throw "Event delta acquisition failed: $text"
    }
    if ($SaveFileName -and $dir) {
        [IO.File]::WriteAllText((Join-Path $dir $SaveFileName), $text, [Text.UTF8Encoding]::new($false))
    }
    return ($text | ConvertFrom-Json)
}

function Test-EventDeltaClean {
    param($EventData, $ObservedAfter)
    if ($null -eq $EventData -or $null -eq $EventData.channels) { return $false }
    $sys = $EventData.channels.System
    $app = $EventData.channels.Application
    if ($null -eq $sys -or $null -eq $app) { return $false }
    $ok = ($sys.status -eq 'ok' -and $app.status -eq 'ok' -and
        $sys.all_benign_or_empty -eq $true -and $app.all_benign_or_empty -eq $true -and
        [int]$sys.unqualified_count -eq 0 -and [int]$app.unqualified_count -eq 0)
    if (-not $ok) { return $false }
    if ($null -ne $ObservedAfter) {
        if ([long]$sys.after -ne [long]$ObservedAfter.System -or [long]$app.after -ne [long]$ObservedAfter.Application) {
            return $false
        }
    }
    return $true
}

function Wait-BenignEventStability {
    param(
        [Parameter(Mandatory=$true)][string]$Stage,
        [Parameter(Mandatory=$true)][long]$StartSystem,
        [Parameter(Mandatory=$true)][long]$StartApplication,
        [int]$MaxAttempts = 3
    )
    $curSys = $StartSystem
    $curApp = $StartApplication
    $totalRaw = 0
    $totalBenign = 0
    $attemptFiles = @()
    for ($attempt = 1; $attempt -le $MaxAttempts; $attempt++) {
        $obs = Get-EventWatermarks
        $saveName = "events-$Stage-try$attempt.json"
        $errName = "events-$Stage-try$attempt-error.txt"
        $data = Invoke-EventDeltaRead -SystemBefore $curSys -ApplicationBefore $curApp -SaveFileName $saveName -ErrorFileName $errName
        $attemptFiles += $saveName
        $sys = $data.channels.System
        $app = $data.channels.Application
        if ($null -eq $sys -or $null -eq $app -or $sys.status -ne 'ok' -or $app.status -ne 'ok') {
            throw "Event delta status invalid during $Stage (attempt $attempt)."
        }
        $totalRaw += [int]$sys.count + [int]$app.count
        $totalBenign += [int]$sys.benign_count + [int]$app.benign_count
        if ($sys.all_benign_or_empty -ne $true -or $app.all_benign_or_empty -ne $true -or
            [int]$sys.unqualified_count -ne 0 -or [int]$app.unqualified_count -ne 0) {
            throw "Unqualified event detected during $Stage (attempt $attempt). Review $saveName"
        }
        $curSys = [long]$sys.after
        $curApp = [long]$app.after
        if ($curSys -eq [long]$obs.System -and $curApp -eq [long]$obs.Application) {
            $summary = [ordered]@{
                stage = $Stage
                status = 'ok'
                start_cursor = [ordered]@{ System = $StartSystem; Application = $StartApplication }
                observed = $obs
                effective_cursor = [ordered]@{ System = $curSys; Application = $curApp }
                attempts = $attempt
                raw_count = $totalRaw
                benign_count = $totalBenign
                auto_advanced = ($curSys -ne $StartSystem -or $curApp -ne $StartApplication)
                attempt_files = @($attemptFiles)
                final_attempt_file = $saveName
            }
            Save-Json $summary "events-$Stage-summary.json"
            return ($summary + [ordered]@{ data = $data })
        }
    }
    throw "Events kept changing during $Stage (bounded retry limit $MaxAttempts exceeded)."
}

function Get-MonitorProcessExitState {
    param($Process)
    $hasExited = $false
    $exitCode = $null
    $exitCodeOk = $false
    $exitCodeError = $null
    if ($null -eq $Process) {
        return [ordered]@{ has_exited = $true; exit_code = $null; exit_code_ok = $false; exit_code_error = "process_object_null" }
    }
    try {
        $hasExited = [bool]$Process.HasExited
    } catch {
        return [ordered]@{ has_exited = $true; exit_code = $null; exit_code_ok = $false; exit_code_error = "has_exited_query_failed: $($_.Exception.Message)" }
    }
    if ($hasExited) {
        try {
            $rawExitCode = $Process.ExitCode
            if ($null -eq $rawExitCode) {
                $exitCodeError = "exit_code_null"
            } else {
                $exitCode = [int]$rawExitCode
                $exitCodeOk = $true
            }
        } catch {
            $exitCodeError = $_.Exception.Message
        }
    }
    return [ordered]@{
        has_exited = $hasExited
        exit_code = $exitCode
        exit_code_ok = $exitCodeOk
        exit_code_error = $exitCodeError
    }
}

function Get-MonitorEndedNames {
    param($Snapshot)
    $names = @()
    foreach ($name in @("adlx", "resource", "ram_detail")) {
        if ($Snapshot[$name].has_exited) { $names += $name }
    }
    return @($names)
}

function Get-ChildExitCodeState {
    param($Child, [bool]$Exited)
    if (-not $Exited) {
        return [ordered]@{ exited = $false; exit_code = $null; exit_code_ok = $false; exit_code_error = $null }
    }
    try {
        $rawExitCode = $Child.GetExitCode()
        if ($null -eq $rawExitCode) {
            return [ordered]@{ exited = $true; exit_code = $null; exit_code_ok = $false; exit_code_error = "child_exit_code_null" }
        }
        return [ordered]@{ exited = $true; exit_code = [int]$rawExitCode; exit_code_ok = $true; exit_code_error = $null }
    } catch {
        return [ordered]@{ exited = $true; exit_code = $null; exit_code_ok = $false; exit_code_error = $_.Exception.Message }
    }
}

function Invoke-MonitorExitGate {
    param(
        $Child,
        $Adlx,
        $Resource,
        $RamDetailProcess,
        [string]$StopPath,
        [long]$ElapsedMs,
        [long]$OwnerDeadlineMs,
        [int]$GraceTimeoutMs = 50,
        [switch]$DisableGrace
    )
    $snapshot = [ordered]@{
        adlx = Get-MonitorProcessExitState -Process $Adlx
        resource = Get-MonitorProcessExitState -Process $Resource
        ram_detail = Get-MonitorProcessExitState -Process $RamDetailProcess
    }
    $ended = @(Get-MonitorEndedNames -Snapshot $snapshot)
    if ($ended.Count -eq 0) {
        return [ordered]@{
            triggered = $false
            grace_used = $false
            grace_resolved_normal_exit = $false
            hold_required = $false
            hold_reason = $null
            hold_detail = $null
            stop_called = $false
            ended = @()
            ended_after = @()
            snapshot = $snapshot
            snapshot_after = $snapshot
            recheck = $null
        }
    }
    $stopLatchBefore = [bool]($StopPath -and [IO.Directory]::Exists($StopPath))
    $deadlineReachedBefore = ($ElapsedMs -ge $OwnerDeadlineMs)
    $childStopLatchedBefore = [bool]$Child.StopLatched
    $immediateExited = [bool]$Child.Wait(0)
    $eligibleForGrace = (
        -not $DisableGrace -and
        $ended.Count -eq 1 -and
        $ended[0] -eq "resource" -and
        $snapshot.resource.exit_code_ok -and
        $snapshot.resource.exit_code -eq 0 -and
        -not $snapshot.adlx.has_exited -and
        -not $snapshot.ram_detail.has_exited -and
        -not $stopLatchBefore -and
        -not $deadlineReachedBefore -and
        -not $childStopLatchedBefore
    )
    $graceUsed = $false
    $graceWaitMs = 0
    $graceElapsedMs = 0.0
    $afterGraceExited = $null
    $finalExited = $immediateExited
    if (-not $immediateExited -and $eligibleForGrace) {
        $remainingMs = [Math]::Max(0L, $OwnerDeadlineMs - $ElapsedMs)
        $graceWaitMs = [int][Math]::Min([long]$GraceTimeoutMs, $remainingMs)
        if ($graceWaitMs -gt 0) {
            $graceUsed = $true
            $gsw = [Diagnostics.Stopwatch]::StartNew()
            $afterGraceExited = [bool]$Child.Wait([uint32]$graceWaitMs)
            $gsw.Stop()
            $graceElapsedMs = [Math]::Round($gsw.Elapsed.TotalMilliseconds, 3)
            $finalExited = $afterGraceExited
        }
    }
    if ($graceUsed) {
        $snapshotAfter = [ordered]@{
            adlx = Get-MonitorProcessExitState -Process $Adlx
            resource = Get-MonitorProcessExitState -Process $Resource
            ram_detail = Get-MonitorProcessExitState -Process $RamDetailProcess
        }
        $endedAfter = @(Get-MonitorEndedNames -Snapshot $snapshotAfter)
        $stopLatchAfter = [bool]($StopPath -and [IO.Directory]::Exists($StopPath))
        $elapsedAfterMs = $ElapsedMs + [long][Math]::Ceiling($graceElapsedMs)
        $deadlineReachedAfter = ($elapsedAfterMs -ge $OwnerDeadlineMs)
        $childStopLatchedAfter = [bool]$Child.StopLatched
    } else {
        $snapshotAfter = $snapshot
        $endedAfter = @($ended)
        $stopLatchAfter = $stopLatchBefore
        $deadlineReachedAfter = $deadlineReachedBefore
        $childStopLatchedAfter = $childStopLatchedBefore
    }
    $childExitState = Get-ChildExitCodeState -Child $Child -Exited $finalExited
    $monitorAnomalyAfter = (
        $endedAfter.Count -gt 1 -or
        $snapshotAfter.adlx.has_exited -or
        $snapshotAfter.ram_detail.has_exited -or
        ($snapshotAfter.resource.has_exited -and (-not $snapshotAfter.resource.exit_code_ok -or $snapshotAfter.resource.exit_code -ne 0))
    )
    $violations = @()
    if ($stopLatchAfter) { $violations += "operator_stop_latch" }
    if ($deadlineReachedAfter) { $violations += "owner_deadline_reached" }
    if ($childStopLatchedAfter) { $violations += "child_stop_latched" }
    if ($endedAfter.Count -gt 1) { $violations += "multiple_monitors_exited" }
    if ($snapshotAfter.adlx.has_exited) { $violations += "adlx_exited" }
    if ($snapshotAfter.ram_detail.has_exited) { $violations += "ram_detail_exited" }
    if ($snapshotAfter.resource.has_exited -and (-not $snapshotAfter.resource.exit_code_ok -or $snapshotAfter.resource.exit_code -ne 0)) {
        $violations += "resource_abnormal_or_unknown_exit"
    }
    if (-not $finalExited) { $violations += "cli_still_running" }
    if ($finalExited -and (-not $childExitState.exit_code_ok -or $childExitState.exit_code -ne 0)) {
        $violations += "cli_abnormal_or_unknown_exit"
    }
    $holdRequired = ($violations.Count -gt 0)
    $holdReason = $null
    $holdDetail = $null
    $stopCalled = $false
    if ($holdRequired) {
        if ($stopLatchAfter) {
            $holdReason = "operator_stop_latch"
            $holdDetail = "Manual STOP latch detected during monitor exit check: $($endedAfter -join ',')."
        } elseif ($deadlineReachedAfter) {
            $holdReason = "owner_deadline_reached"
            $holdDetail = "Owner deadline reached during monitor exit check: $($endedAfter -join ',')."
        } elseif ($childStopLatchedAfter) {
            $holdReason = if ($Child.StopReason) { [string]$Child.StopReason } else { "child_stop_latched" }
            $holdDetail = if ($Child.StopDetail) { [string]$Child.StopDetail } else { "Child stop latch was active during monitor exit check: $($endedAfter -join ',')." }
        } elseif ($monitorAnomalyAfter -or -not $finalExited) {
            $holdReason = "monitor_ended"
            $holdDetail = "A required producer exited during the workload: $($endedAfter -join ',')."
        } else {
            $holdReason = "cli_abnormal_exit"
            $holdDetail = "CLI exited abnormally or with unreadable exit code during monitor exit check."
        }
        if (-not $childStopLatchedAfter -and (-not $finalExited -or $stopLatchAfter -or $deadlineReachedAfter -or $monitorAnomalyAfter)) {
            $stopCalled = [bool]$Child.TriggerImmediateStop($holdReason, $holdDetail)
        }
    }
    $graceResolvedNormalExit = ([bool](-not $immediateExited -and $graceUsed -and $eligibleForGrace -and $finalExited -and -not $holdRequired -and $childExitState.exit_code_ok -and $childExitState.exit_code -eq 0))
    $recheck = [ordered]@{
        immediate_exited = $immediateExited
        eligible_for_grace = $eligibleForGrace
        grace_disabled = [bool]$DisableGrace
        grace_used = $graceUsed
        stop_latch_present = $stopLatchAfter
        stop_latch_before_grace = $stopLatchBefore
        deadline_reached = $deadlineReachedAfter
        deadline_reached_before_grace = $deadlineReachedBefore
        child_stop_latched_before_grace = $childStopLatchedBefore
        child_stop_latched_after_grace = $childStopLatchedAfter
        grace_wait_ms = $graceWaitMs
        grace_elapsed_ms = $graceElapsedMs
        after_grace_exited = $afterGraceExited
        final_exited = $finalExited
        cli_exit_state = $childExitState
        monitor_snapshot_after = $snapshotAfter
        ended_after = @($endedAfter)
        safety_violations = @($violations)
        hold_required = $holdRequired
        hold_reason = $holdReason
        hold_detail = $holdDetail
        grace_resolved_normal_exit = $graceResolvedNormalExit
        stop_called = $stopCalled
    }
    return [ordered]@{
        triggered = $true
        grace_used = $graceUsed
        grace_resolved_normal_exit = $graceResolvedNormalExit
        hold_required = $holdRequired
        hold_reason = $holdReason
        hold_detail = $holdDetail
        stop_called = $stopCalled
        ended = @($ended)
        ended_after = @($endedAfter)
        snapshot = $snapshot
        snapshot_after = $snapshotAfter
        recheck = $recheck
    }
}

$envOverrides = [Collections.Generic.Dictionary[string,string]]::new([StringComparer]::OrdinalIgnoreCase)
foreach ($item in $cell.environment.PSObject.Properties) {
    if ($null -eq $item.Value) { $envOverrides[$item.Name] = [NullString]::Value }
    else { $envOverrides[$item.Name] = [string]$item.Value }
}

$dir = $null
$RunId = $null
$record = [ordered]@{
    planned_run_id = $PlannedRunId
    attempt = $null
    run_id = $null
    case = $Case
    directory = $null
    wall_seconds = $wallSeconds
    ram_timeout_seconds = $ramTimeoutSeconds
    status = 'HOLD'
    event_cursor_reviewed = [ordered]@{ System = $ReviewedSystem; Application = $ReviewedApplication }
}

function Save-Json($Value, [string]$Name) {
    if (!$dir) { return }
    [IO.File]::WriteAllText((Join-Path $dir $Name), ($Value | ConvertTo-Json -Depth 12), [Text.UTF8Encoding]::new($false))
}
function Get-MemorySnapshot {
    $m = [Evox2LocalSafetyChild]::ReadMemory()
    return [ordered]@{ ram = $m.ullAvailPhys; commit = $m.ullAvailPageFile }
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
    $reserved = Reserve-AttendedRunDirectory -Root $LogRoot -BaseRunId $PlannedRunId -MaxSequence $MaxRunSequence
    $RunId = $reserved.run_id
    $dir = $reserved.directory
    $record.attempt = $RunId
    $record.run_id = $RunId
    $record.directory = $dir
    $stopPath = Join-Path $dir 'stop'
    $stdout = Join-Path $dir 'cli.stdout'
    $stderr = Join-Path $dir 'cli.stderr'
    $gpuCsv = Join-Path $dir 'adlx-gpu.csv'
    $resourceCsv = Join-Path $dir 'resources.csv'

    $exec = $cell.executable
    $argLine = $cell.argument_line
    $cwd = Split-Path -Parent $exec
    $preflight = & $preflightScript -Case $Case -TargetLuid $TargetLuid | ConvertFrom-Json
    Save-Json $preflight 'preflight.json'
    if ($preflight.restart_pending -or $preflight.competing_processes.Count -gt 0 -or
        ($preflight.boot.boot_time_filetime -ne $ExpectedBootFileTime) -or
        ($preflight.ram_available_gib -lt 18) -or ($preflight.commit_available_gib -lt 110) -or !$preflight.pmode.ProbeSucceeded -or $preflight.pmode.Mode -ne 'Performance' -or !$preflight.wddm_candidate.ok) {
        throw 'Check reboot, competing processes, P-MODE and the selected WDDM instance in preflight.json.'
    }
    $preflightEvents = Wait-BenignEventStability -Stage 'preflight' -StartSystem $ReviewedSystem -StartApplication $ReviewedApplication -MaxAttempts $MaxEventCheckAttempts
    $record.event_cursor_effective_preflight = $preflightEvents.effective_cursor
    $record.event_auto_advanced_preflight = $preflightEvents.auto_advanced
    $record.event_preflight_attempts = $preflightEvents.attempts
    $record.event_preflight_benign_count = $preflightEvents.benign_count

    foreach ($name in 'HIP_VISIBLE_DEVICES','ROCR_VISIBLE_DEVICES','CUDA_VISIBLE_DEVICES','GPU_DEVICE_ORDINAL') {
        if ([Environment]::GetEnvironmentVariable($name)) { throw "Review inherited device selection: $name" }
    }
    foreach ($name in [Environment]::GetEnvironmentVariables().Keys) {
        if ($name -match '^(LLAMA_ARG_|GGML_|HSA_OVERRIDE_GFX_VERSION|HIP_FORCE_|VK_ICD_FILENAMES|VK_DRIVER_FILES)' -and !$envOverrides.ContainsKey($name)) {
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
    $conditionsRecord = [ordered]@{}
    foreach ($prop in $cell.PSObject.Properties) {
        $conditionsRecord[$prop.Name] = $prop.Value
    }
    $conditionsRecord['run_id'] = $RunId
    $conditionsRecord['planned_run_id'] = $PlannedRunId
    $conditionsRecord['attempt'] = $RunId
    $conditionsRecord['case'] = $Case
    $conditionsRecord['directory'] = $dir
    $conditionsRecord['case_definition_unchanged'] = $true
    $conditionsRecord['fixed_case_definition'] = $cell
    Save-Json $conditionsRecord 'conditions.json'
    Write-Host "Run directory: $dir"
    Write-Host "Manual STOP directory: $stopPath"
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $record.started_utc = [DateTime]::UtcNow.ToString('o')
    $child = [Evox2LocalSafetyChild]::new($exec, $argLine, $cwd, $stdout, $stderr, $envOverrides)
    $record.child_pid = $child.Pid
    $record.child_creation_filetime = $child.CreationFiletime.ToString()
    Write-Host "Owned suspended PID: $($child.Pid)"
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
    $preReleaseEvents = Wait-BenignEventStability -Stage 'pre-release' -StartSystem $record.event_cursor_effective_preflight.System -StartApplication $record.event_cursor_effective_preflight.Application -MaxAttempts $MaxEventCheckAttempts
    $record.event_observed_before = $preReleaseEvents.observed
    $record.event_cursor_effective_before_release = $preReleaseEvents.effective_cursor
    $record.event_auto_advanced_before_release = ($preReleaseEvents.effective_cursor.System -ne $ReviewedSystem -or $preReleaseEvents.effective_cursor.Application -ne $ReviewedApplication)
    $record.event_pre_release_attempts = $preReleaseEvents.attempts
    $record.event_pre_release_benign_count = $preReleaseEvents.benign_count
    if (!$record.wddm_before.ok -or $record.boot_before.boot_time_filetime -ne $preflight.boot.boot_time_filetime -or
        $record.boot_before.boot_record_id -ne $preflight.boot.boot_record_id) { throw 'Boot or WDDM changed before release.' }
    Write-Evox2RamLaunch $detail
    Connect-Evox2RamTarget $detail $target
    $record.release_memory = Get-MemorySnapshot
    $remaining = $wallMs - $clock.ElapsedMilliseconds
    if ([IO.Directory]::Exists($stopPath)) {
        [void]$child.TriggerImmediateStop('pre_release_stop_latch','Manual STOP was present before Resume.')
    } elseif ($remaining -le 0 -or $record.release_memory.ram -lt 18GB -or $record.release_memory.commit -lt 110GB) {
        [void]$child.TriggerImmediateStop('pre_release_gate_failed','Deadline or native memory start floor.')
    } else {
        $child.Resume()
        $child.StartFastStopWatchdog($stopPath, [Math]::Max(1L, $wallMs - $clock.ElapsedMilliseconds), [uint64]16GB, [uint64]16GB, 0, 25)
    }
    $ownerDeadline = $wallMs + 7000L
    $graceUsedOnce = $false
    $firstStopDecisionLatched = $false
    $firstStopReason = $null
    $firstStopDetail = $null
    $firstStopDecisionUtc = $null
    while (!$child.Wait(100)) {
        $gate = Invoke-MonitorExitGate -Child $child -Adlx $adlx -Resource $resource -RamDetailProcess $detail.Process -StopPath $stopPath -ElapsedMs $clock.ElapsedMilliseconds -OwnerDeadlineMs $ownerDeadline -GraceTimeoutMs 50 -DisableGrace:$graceUsedOnce
        if ($gate.grace_used) { $graceUsedOnce = $true }
        if ($gate.triggered) {
            if ($gate.grace_resolved_normal_exit) {
                if (-not $record.grace_resolution_evidence) {
                    $record.grace_resolution_evidence = [ordered]@{
                        monitor_exit_snapshot = $gate.snapshot
                        cli_exit_recheck = $gate.recheck
                        ended = @($gate.ended_after)
                    }
                }
            } elseif (-not $firstStopDecisionLatched) {
                $firstStopDecisionLatched = $true
                $record.monitor_exit_snapshot = $gate.snapshot
                $record.cli_exit_recheck = $gate.recheck
                $record.stop_trigger_producers = @($gate.ended_after)
                $firstStopReason = $gate.hold_reason
                $firstStopDetail = $gate.hold_detail
                $firstStopDecisionUtc = [DateTime]::UtcNow.ToString('o')
            }
        }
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
                if (-not $record.stop_reason -and $child.StopReason) { $record.stop_reason = $child.StopReason }
                if (-not $record.stop_detail -and $child.StopDetail) { $record.stop_detail = $child.StopDetail }
                if (-not $record.stop_decision_utc -and $child.StopDecisionUtc) { $record.stop_decision_utc = $child.StopDecisionUtc }
                if ($null -eq $record.stop_decision_qpc -and $null -ne $child.StopDecisionQpc) { $record.stop_decision_qpc = $child.StopDecisionQpc }
                if ($null -eq $record.exit_observed_qpc -and $null -ne $child.ExitObservedQpc) { $record.exit_observed_qpc = $child.ExitObservedQpc }
                if ($null -eq $record.job_terminate_issued_qpc -and $null -ne $child.JobTerminateIssuedQpc) { $record.job_terminate_issued_qpc = $child.JobTerminateIssuedQpc }
                if ($firstStopDecisionLatched) {
                    if (-not $record.stop_reason -and $firstStopReason) { $record.stop_reason = $firstStopReason }
                    if (-not $record.stop_detail -and $firstStopDetail) { $record.stop_detail = $firstStopDetail }
                    if (-not $record.stop_decision_utc -and $firstStopDecisionUtc) { $record.stop_decision_utc = $firstStopDecisionUtc }
                }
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
        if ($record.released) {
            $record.finished_memory = Get-MemorySnapshot
            $record.wddm_after = Get-Evox2HostWddmSnapshot -TargetLuid $TargetLuid
            $record.boot_after = Get-Evox2LiveBootIdentity
            $record.event_observed_after = Get-EventWatermarks
            $eventData = Invoke-EventDeltaRead -SystemBefore $record.event_cursor_effective_before_release.System -ApplicationBefore $record.event_cursor_effective_before_release.Application -SaveFileName 'events.json' -ErrorFileName 'events-error.txt'
            $rawCount = [int]$eventData.channels.System.count + [int]$eventData.channels.Application.count
            $benignCount = [int]$eventData.channels.System.benign_count + [int]$eventData.channels.Application.benign_count
            $unqualifiedCount = [int]$eventData.channels.System.unqualified_count + [int]$eventData.channels.Application.unqualified_count
            $record.event_raw_count = $rawCount
            $record.event_benign_auto_classified_count = $benignCount
            $record.event_unqualified_count = $unqualifiedCount
            $record.event_clean = Test-EventDeltaClean -EventData $eventData -ObservedAfter $record.event_observed_after
            if ($record.event_clean) {
                $record.event_clean_mode = if ($rawCount -eq 0) { 'zero_delta' } else { 'benign_security_spp_only' }
                $record.event_cursor_effective_after = [ordered]@{
                    System = [long]$eventData.channels.System.after
                    Application = [long]$eventData.channels.Application.after
                }
            } else {
                $record.event_clean_mode = 'unqualified_or_error'
                $record.event_cursor_effective_after = $record.event_cursor_effective_before_release
            }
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
                $record.event_clean -and
                $record.ram_detail.Status -eq 'Complete' -and $record.ram_detail.NativeMissing -eq 0 -and
                $record.ram_detail.Monitor.ProcessFailures -eq 0 -and
                $record.ram_detail.SystemRecovery -eq 'WithinTolerance' -and
                $record.ram_detail.GpuRecovery.Status -eq 'WithinTolerance' -and
                @((Import-Csv -LiteralPath $resourceCsv)).Count -gt 0 -and
                $record.cli_metrics.ActualContext -eq [int]$cell.arguments[([Array]::IndexOf(@($cell.arguments),'-c')+1)] -and
                ($Case -notin 'b03-off','b03-on' -or $record.cli_metrics.GeneratedTokens -eq 256) -and
                ($null -eq $cell.expected_prompt -or $record.cli_metrics.PromptTokens -eq $cell.expected_prompt)) { $record.status = 'OPERATOR_REVIEW_REQUIRED' }
        }
    } catch {
        $record.cleanup_or_collection_error = $_.Exception.Message
    } finally {
        $record.finished_utc = [DateTime]::UtcNow.ToString('o')
        if ($locked) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
        if ($dir) {
            Save-Json $record 'result.json'
        }
    }
}
if ($dir -and (Test-Path -LiteralPath (Join-Path $dir 'result.json'))) {
    Get-Content -LiteralPath (Join-Path $dir 'result.json') -Raw -Encoding UTF8
}
if ($dir) {
    Write-Host "Run directory: $dir"
}
if ($record.status -eq 'HOLD') {
    if ($dir) { throw "Trial HOLD. Review $(Join-Path $dir 'result.json')" }
    throw "Trial HOLD. $($record.error)"
}
