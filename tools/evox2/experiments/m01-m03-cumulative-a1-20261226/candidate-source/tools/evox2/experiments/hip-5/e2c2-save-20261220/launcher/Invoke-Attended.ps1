#requires -Version 5.1
[CmdletBinding()]
param(
    [ValidateSet('Plan','Check','Run')][string]$Mode = 'Plan',
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-z0-9-]+$')][string]$Case,
    [ValidatePattern('^luid_0x[0-9a-f]{8}_0x[0-9a-f]{8}$')][string]$TargetLuid,
    [long]$ReviewedSystem,
    [long]$ReviewedApplication,
    [string]$ExpectedBootFileTime,
    [switch]$OperatorReady,
    [switch]$ExclusiveSessionConfirmed,
    [string]$ApprovedSequenceHash,
    [string]$DispatchToken,
    [int]$SupervisorId,
    [string]$ParentBatchId,
    [int]$SlotIndex = -1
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
if ((Get-FileHash -LiteralPath $preflightScript).Hash -ne 'eb97b108eae11a6d8f29f3700bf4ace9ea4e44cd231d159c478404e726f32fad' -or
    (Get-FileHash -LiteralPath $eventScript).Hash -ne 'a2d3d3c9594cccdd04362bf75885da88699b22eff9344c0b20415205bba99a1f') { throw 'Preflight or event reader hash mismatch.' }
if ((Get-FileHash -LiteralPath (Join-Path $PSScriptRoot 'Evox2.AttendedGate.ps1')).Hash -ne '85baf48d129553162aede3c60511686cb690f419edc405a924f6fa7d57d22b2b') { throw 'A1 pin: Evox2.AttendedGate.ps1' }
if ((Get-FileHash -LiteralPath (Join-Path $PSScriptRoot 'APPROVED-SEQUENCE.json')).Hash -ne 'aebe1455df41408e15327acb49c0603133a265be2ef4efe541b9ebbd2f0d1bf9') { throw 'A1 pin: APPROVED-SEQUENCE.json' }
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
$tools = Join-Path (Split-Path -Parent $PSScriptRoot) 'tools\evox2'
$safety = "$tools\benchmark\safety\Evox2.SafetyGuard.psm1"
$adlxExe = "$automation\hip-i3c3-b3\standard\evox2-adlx-gpu-monitor.exe"
$pciExe = "$automation\wddm-id-b3-r1\wddm-adapter-address.exe"
$resourceMonitorScript = "$tools\benchmark\Monitor-LlamaProcess.M01.ps1"
$resourceMonitorHash = 'f77292f7907e624b94ae72014ca5f05da50555c8854eacf8a600a38a634e7423'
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
        return [ordered]@{ has_exited = $true; wait_ok = $false; exit_code = $null; exit_code_ok = $false; exit_code_error = "process_object_null" }
    }
    try {
        $hasExited = [bool]$Process.WaitForExit(0)
    } catch {
        return [ordered]@{ has_exited = $true; wait_ok = $false; exit_code = $null; exit_code_ok = $false; exit_code_error = "wait_query_failed: $($_.Exception.Message)" }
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
        wait_ok = $true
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
    param($Child)
    $state = [ordered]@{ exited = $false; wait_ok = $false; exit_code = $null; exit_code_ok = $false; exit_code_error = $null }
    try {
        $state.exited = [bool]$Child.Wait(0)
        $state.wait_ok = $true
        if ($state.exited) {
            $rawExitCode = $Child.GetExitCode()
            if ($null -eq $rawExitCode) { $state.exit_code_error = 'child_exit_code_null' }
            else {
                $state.exit_code = [int]$rawExitCode
                $state.exit_code_ok = $true
            }
        }
    } catch { $state.exit_code_error = $_.Exception.Message }
    return $state
}

function Read-ResourceCompletion {
    param([string]$CsvPath, [string]$RunId, [int]$MonitorPid, [int]$ChildPid,
        [string]$ChildPath, [long]$CreationFiletime, [int]$ChildExit)
    try {
        $reader = [IO.StreamReader]::new("$CsvPath.complete.json", [Text.UTF8Encoding]::new($false, $true))
        try {
            $buffer = New-Object char[] 4097
            $length = $reader.ReadBlock($buffer, 0, $buffer.Length)
            if ($length -eq 0 -or $length -eq $buffer.Length) { throw 'Invalid resource completion size.' }
            $receipt = [string]::new($buffer, 0, $length) | ConvertFrom-Json
        } finally { $reader.Dispose() }

        if ($receipt.run_id -cne $RunId -or $receipt.monitor_pid -ne $MonitorPid -or
            $receipt.child_pid -ne $ChildPid -or $receipt.child_path -ine $ChildPath -or
            $receipt.child_creation_filetime -cne $CreationFiletime.ToString() -or
            $null -eq $receipt.child_exit -or $receipt.child_exit -ne $ChildExit -or
            ($receipt.samples_written -isnot [int] -and $receipt.samples_written -isnot [long]) -or
            $receipt.samples_written -lt 1) {
            throw 'Resource completion identity, exit code or sample count does not match.'
        }
        return [ordered]@{ ok = $true; receipt = $receipt; error = $null }
    } catch {
        return [ordered]@{ ok = $false; receipt = $null; error = $_.Exception.Message }
    }
}

function Test-ResourceCompletionCsv {
    param([string]$CsvPath, $Receipt)
    $file = Get-Item -LiteralPath $CsvPath -ErrorAction Stop
    if ($file.Length -gt 8MB) { throw 'Resource CSV exceeds the attended verification size limit.' }
    $count = 0
    Import-Csv -LiteralPath $CsvPath -ErrorAction Stop | ForEach-Object {
        $count++
        if ($_.RunId -cne $Receipt.run_id -or $_.TargetPID -ne [string]$Receipt.child_pid -or
            $_.SampleIndex -ne [string]$count -or !$_.Timestamp -or $count -gt $Receipt.samples_written) {
            throw 'Resource CSV contains a missing or mismatched sample.'
        }
    }
    return ($count -gt 0 -and $count -eq $Receipt.samples_written)
}

function Invoke-MonitorExitGate {
    param($Child, $Adlx, $Resource, $RamDetailProcess, [string]$StopPath,
        [long]$ElapsedMs, [long]$OwnerDeadlineMs, [string]$ResourceCsv,
        [string]$RunId, [string]$ChildPath)
    $snapshot = [ordered]@{
        adlx = Get-MonitorProcessExitState $Adlx
        resource = Get-MonitorProcessExitState $Resource
        ram_detail = Get-MonitorProcessExitState $RamDetailProcess
    }
    $ended = @(Get-MonitorEndedNames $snapshot)
    # Observe the owned child after the monitor snapshot, even if a prior wait timed out.
    $cli = Get-ChildExitCodeState $Child
    $completion = $null
    $reason = $null
    $detail = $null
    foreach ($name in $ended) {
        $state = $snapshot[$name]
        if (!$state.exit_code_ok) {
            $reason = 'monitor_evidence_missing'
            $detail = "Required producer exit state unavailable: $name."
            break
        }
        if ($state.exit_code -ne 0 -or !$cli.exited) {
            $reason = 'monitor_ended'
            $detail = "Required producer ended outside normal shutdown: $name."
            break
        }
        if ($name -eq 'resource' -and $cli.exit_code_ok) {
            $completion = Read-ResourceCompletion $ResourceCsv $RunId $Resource.Id $Child.Pid $ChildPath $Child.CreationFiletime $cli.exit_code
            if (!$completion.ok) {
                $reason = 'monitor_evidence_missing'
                $detail = $completion.error
            }
        }
    }
    if (!$reason -and (!$cli.wait_ok -or ($cli.exited -and !$cli.exit_code_ok))) {
        $reason = 'cli_exit_unverified'
        $detail = $cli.exit_code_error
    } elseif (!$reason -and $cli.exited -and $cli.exit_code -ne 0) {
        $reason = 'cli_abnormal_exit'
        $detail = "CLI exit code $($cli.exit_code)."
    }

    if ($Child.StopLatched) {
        $reason = if ($Child.StopReason) { $Child.StopReason } else { 'child_stop_latched' }
        $detail = $Child.StopDetail
    } elseif ([IO.Directory]::Exists($StopPath)) {
        $reason = 'operator_stop_latch'
        $detail = 'Manual STOP latch detected during monitor exit check.'
    } elseif ($ElapsedMs -ge $OwnerDeadlineMs) {
        $reason = 'owner_deadline_reached'
        $detail = 'Job did not exit by its deadline.'
    }
    if ($reason -and !$Child.StopLatched -and (!$cli.exited -or $reason -eq 'operator_stop_latch')) {
        [void]$Child.TriggerImmediateStop($reason, $detail)
    }
    return [ordered]@{
        snapshot = $snapshot
        ended = $ended
        cli = $cli
        completion = $completion
        hold_reason = $reason
        hold_detail = $detail
    }
}

function Complete-AttendedMonitor {
    param($Process)
    $timedOut = $false
    $errorText = $null
    try {
        if (!$Process.WaitForExit(5000)) {
            $timedOut = $true
            try { $Process.Kill() }
            catch { if (!$Process.WaitForExit(0)) { throw } }
            [void]$Process.WaitForExit(2000)
        }
    } catch { $errorText = $_.Exception.Message }
    return [ordered]@{
        timed_out = $timedOut
        cleanup_error = $errorText
        exit_state = Get-MonitorProcessExitState $Process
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

$trialOwner = $null
$supervisor = $null
$ownerOutcome = 'HOLD'
try {
$mutex = [Threading.Mutex]::new($false, 'Local\Evox2-D5C-2A')
$locked = $false
$child = $null
$target = $null
$detail = $null
$adlx = $null
$resource = $null
try {
    . (Join-Path $PSScriptRoot 'Evox2.AttendedGate.ps1')
    Assert-A1 $ExclusiveSessionConfirmed 'Exclusive operator confirmation missing'
    if ($DispatchToken) {
        Assert-A1Location $PSScriptRoot
        $approvalPath = Join-Path $PSScriptRoot 'APPROVED-SEQUENCE.json'
        Assert-A1 ((Get-A1Hash $approvalPath) -ceq $ApprovedSequenceHash) 'Slot approval mismatch'
        $policy = Get-Content -LiteralPath $approvalPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $sequence = @($policy.cases | ForEach-Object { $_.case })
        Assert-A1Order $sequence $runs $policy 'Batch' $ApprovedSequenceHash
        Assert-A1 ($SlotIndex -ge 0 -and $SlotIndex -lt $sequence.Count -and $sequence[$SlotIndex] -ceq $Case) 'Unapproved slot'
        $supervisor = Receive-A1Grant $SupervisorId $DispatchToken $ParentBatchId $SlotIndex $Case $ExpectedBootFileTime $TargetLuid $ReviewedSystem $ReviewedApplication $ApprovedSequenceHash
    } else {
        Assert-A1 (!$SupervisorId -and !$ParentBatchId -and $SlotIndex -eq -1) 'Missing child grant'
        Assert-A1Release $PSScriptRoot @($Case) 'Single' $ApprovedSequenceHash
        $trialOwner = Open-A1Owner 'Single' $ApprovedSequenceHash ''
        Assert-A1 (!(Test-Path -LiteralPath (Join-Path $PSScriptRoot 'batches\active'))) 'Unresolved batch'
    }
    try { $locked = $mutex.WaitOne(0) }
    catch [Threading.AbandonedMutexException] { $locked=$true; throw 'ABANDONED local trial' }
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
    if ((Get-FileHash -LiteralPath $resourceMonitorScript).Hash -ne $resourceMonitorHash) {
        throw 'M-01 resource monitor hash mismatch.'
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
        $resourceMonitorScript,'-TargetProcessId',[string]$child.Pid,
        '-ExpectedTargetPath',$exec,'-ExpectedCreationFiletime',$child.CreationFiletime.ToString(),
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
    if ($adlx.HasExited -or (Get-Evox2AdlxCsvSampleCount $gpuCsv) -lt 1 -or $resource.WaitForExit(0)) { throw 'Telemetry did not start. Check ADLX and Resource logs.' }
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
        if ($supervisor -and $supervisor.HasExited) { throw 'Lost supervisor before release' }
        $child.Resume()
        $child.StartFastStopWatchdog($stopPath, [Math]::Max(1L, $wallMs - $clock.ElapsedMilliseconds), [uint64]16GB, [uint64]16GB, 0, 25)
    }
    $ownerDeadline = $wallMs + 7000L
    do {
        if ($supervisor -and $supervisor.HasExited -and !$child.StopLatched) {
            [void]$child.TriggerImmediateStop('supervisor_lost','Owner exited. M-19 required.')
        }
        [void]$child.Wait(100)
        $gate = Invoke-MonitorExitGate -Child $child -Adlx $adlx -Resource $resource -RamDetailProcess $detail.Process `
            -StopPath $stopPath -ElapsedMs $clock.ElapsedMilliseconds -OwnerDeadlineMs $ownerDeadline `
            -ResourceCsv $resourceCsv -RunId $RunId -ChildPath $exec
        if ($gate.completion) { $record.resource_completion = $gate.completion }
        if ($gate.hold_reason -and !$record.stop_reason) {
            $record.stop_reason = if ($child.StopReason) { $child.StopReason } else { $gate.hold_reason }
            $record.stop_detail = if ($child.StopReason) { $child.StopDetail } else { $gate.hold_detail }
            $record.stop_decision_utc = if ($child.StopDecisionUtc) { $child.StopDecisionUtc } else { [DateTime]::UtcNow.ToString('o') }
            if ($gate.ended.Count -gt 0) {
                $record.monitor_exit_snapshot = $gate.snapshot
                $record.stop_trigger_producers = $gate.ended
                $record.cli_exit_recheck = [ordered]@{
                    final_exited = $gate.cli.exited
                    cli_exit_state = $gate.cli
                    grace_used = $false
                    grace_wait_ms = 0
                    hold_required = $true
                    hold_reason = $record.stop_reason
                }
            }
        }
        if (!$gate.cli.exited -and $clock.ElapsedMilliseconds -ge $ownerDeadline) {
            throw 'Job did not exit by its deadline.'
        }
    } until ($gate.cli.exited)
} catch {
    $record.error = $_.Exception.Message
} finally {
    try {
        if ($child) {
            try {
                $exitState = Get-ChildExitCodeState $child
                if (!$exitState.exited) {
                    if ($exitState.wait_ok) { [void]$child.TriggerImmediateStop('owner_cleanup','Attended runner cleanup.') }
                    else { [void]$child.TriggerImmediateStop('cli_exit_unverified',$exitState.exit_code_error) }
                    $exitState = Get-ChildExitCodeState $child
                }
                $child.StopWatchdog()
                $query = $child.QueryActivePids()
                $record.released = $child.Released
                if (-not $record.stop_reason -and $child.StopReason) { $record.stop_reason = $child.StopReason }
                if (-not $record.stop_detail -and $child.StopDetail) { $record.stop_detail = $child.StopDetail }
                if (-not $record.stop_decision_utc -and $child.StopDecisionUtc) { $record.stop_decision_utc = $child.StopDecisionUtc }
                if ($null -eq $record.stop_decision_qpc -and $null -ne $child.StopDecisionQpc) { $record.stop_decision_qpc = $child.StopDecisionQpc }
                if ($null -eq $record.exit_observed_qpc -and $null -ne $child.ExitObservedQpc) { $record.exit_observed_qpc = $child.ExitObservedQpc }
                if ($null -eq $record.job_terminate_issued_qpc -and $null -ne $child.JobTerminateIssuedQpc) { $record.job_terminate_issued_qpc = $child.JobTerminateIssuedQpc }
                $record.terminate_ok = $child.WatchdogTerminateResult.Succeeded
                $record.job_query_ok = $query.QuerySucceeded
                $record.residual_pids = @($query.Pids)
                $record.child_exit = $exitState.exit_code
                $record.child_exit_verified = $exitState.exit_code_ok
                if (!$exitState.exit_code_ok -and !$record.stop_reason) {
                    $record.stop_reason = 'cli_exit_unverified'
                    $record.stop_detail = $exitState.exit_code_error
                }
            } catch {
                $record.cleanup_or_collection_error = $_.Exception.Message
            } finally { $child.Dispose() }
        }
        if ($detail) {
            try { Stop-Evox2RamDetail $detail $target }
            catch { if (!$detail.Error) { $detail.Error = $_.Exception.Message } }
            $record.ram_detail_error = $detail.Error
            $record.ram_detail_exit_state = Get-MonitorProcessExitState $detail.Process
            if ($detail.Error -eq 'RAM monitor exceeded its stop deadline.' -and !$record.stop_reason) {
                $record.stop_reason = 'monitor_shutdown_timeout'
                $record.stop_detail = 'RAM detail did not exit by its cleanup deadline.'
            } elseif (!$record.stop_reason -and (!$record.ram_detail_exit_state.exit_code_ok -or $record.ram_detail_exit_state.exit_code -ne 0)) {
                $record.stop_reason = if (!$record.ram_detail_exit_state.exit_code_ok) { 'monitor_evidence_missing' } else { 'monitor_ended' }
                $record.stop_detail = 'RAM detail failed shutdown verification.'
            }
        }
        foreach ($name in 'adlx', 'resource') {
            $process = if ($name -eq 'adlx') { $adlx } else { $resource }
            if (!$process) { continue }
            $monitor = Complete-AttendedMonitor $process
            $exitState = $monitor.exit_state
            $record["${name}_exited"] = ($exitState.wait_ok -and $exitState.has_exited)
            $record["${name}_exit"] = $exitState.exit_code
            if ($monitor.cleanup_error) { $record["${name}_cleanup_error"] = $monitor.cleanup_error }
            if ($monitor.timed_out) {
                $record["${name}_forced_cleanup"] = $true
                if (!$record.stop_reason) {
                    $record.stop_reason = 'monitor_shutdown_timeout'
                    $record.stop_detail = "$name did not exit by its cleanup deadline."
                }
            } elseif (!$record.stop_reason -and ($monitor.cleanup_error -or !$exitState.exit_code_ok -or $exitState.exit_code -ne 0)) {
                $record.stop_reason = if (!$exitState.exit_code_ok -or $monitor.cleanup_error) { 'monitor_evidence_missing' } else { 'monitor_ended' }
                $record.stop_detail = "$name failed shutdown verification."
            }
        }
        if ($record.released -and $record.child_exit_verified -and $record.resource_exited -and
            $record.resource_exit -eq 0 -and !$record.resource_forced_cleanup) {
            if (!$record.resource_completion) {
                $record.resource_completion = Read-ResourceCompletion $resourceCsv $RunId $resource.Id $record.child_pid $exec $record.child_creation_filetime $record.child_exit
            }
            $record.resource_samples_verified = $false
            if ($record.resource_completion.ok) {
                try { $record.resource_samples_verified = Test-ResourceCompletionCsv $resourceCsv $record.resource_completion.receipt }
                catch { $record.resource_completion.error = $_.Exception.Message }
            }
            if (!$record.resource_samples_verified -and !$record.stop_reason) {
                $record.stop_reason = 'monitor_evidence_missing'
                $record.stop_detail = if ($record.resource_completion.error) { $record.resource_completion.error } else { 'Resource CSV sample count does not match completion.' }
            }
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
                $record.event_clean_mode = if ($rawCount -eq 0) { 'zero_delta' }
                elseif ($eventData.channels.Application.records.classification -ccontains 'benign_known_m02') { 'benign_known_only' }
                else { 'benign_security_spp_only' }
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
            $record.ram_detail_target_exit_verified = ($detail -and $detail.TargetStartUtc -and
                $record.ram_detail.Monitor.StopReason -eq 'PostWindowComplete' -and
                $record.ram_detail.Monitor.TargetId -eq $record.child_pid -and
                $record.ram_detail.Monitor.TargetStartUtc -ceq $detail.TargetStartUtc)
            $adlxLog = Get-Item -LiteralPath "$dir\adlx.stdout" -ErrorAction SilentlyContinue
            $record.adlx_target_exit_verified = ($detail -and $detail.Process -and $adlxLog -and $adlxLog.Length -le 64KB -and
                ([IO.File]::ReadAllLines($adlxLog.FullName) -ccontains "Target PID $($detail.Process.Id) exited; stopping monitor."))
            if ((!$record.ram_detail_target_exit_verified -or !$record.adlx_target_exit_verified) -and !$record.stop_reason) {
                $record.stop_reason = 'monitor_evidence_missing'
                $record.stop_detail = 'RAM detail or ADLX did not prove target completion.'
            }
            if ((Test-Path -LiteralPath $stderr) -and (Test-Path -LiteralPath $stdout)) {
                $output = [IO.File]::ReadAllText($stdout) + "`n" + [IO.File]::ReadAllText($stderr)
                $record.cli_metrics = ConvertFrom-Evox2LlamaCliResult -Text $output
            }
            if ([IO.Directory]::Exists($stopPath) -and !$record.stop_reason) {
                $record.stop_reason = 'operator_stop_latch'
                $record.stop_detail = 'Manual STOP latch detected during final collection.'
                $record.stop_decision_utc = [DateTime]::UtcNow.ToString('o')
            }
            if (!$record.error -and !$record.stop_reason -and !$record.cleanup_or_collection_error -and $record.child_exit_verified -and $record.child_exit -eq 0 -and
                $record.job_query_ok -and $record.residual_pids.Count -eq 0 -and
                $record.finished_memory.ram -ge 16GB -and $record.finished_memory.commit -ge 16GB -and
                $record.pmode_after.ProbeSucceeded -and $record.pmode_after.Mode -eq 'Performance' -and
                $record.wddm_after.ok -and $record.wddm_after.instance_name -eq $record.wddm_before.instance_name -and
                $record.wddm_after.dedicated_bytes - $record.wddm_before.dedicated_bytes -le 4GB -and
                $record.wddm_after.shared_bytes - $record.wddm_before.shared_bytes -le 4GB -and
                $record.boot_after.boot_time_filetime -eq $record.boot_before.boot_time_filetime -and
                $record.boot_after.boot_record_id -eq $record.boot_before.boot_record_id -and
                !$record.ram_detail_error -and $record.ram_detail_exit_state.exit_code_ok -and
                $record.ram_detail_exit_state.exit_code -eq 0 -and $record.adlx_samples -gt 0 -and
                $record.adlx_exited -and $record.adlx_exit -eq 0 -and !$record.adlx_forced_cleanup -and $record.adlx_target_exit_verified -and
                $record.resource_exited -and $record.resource_exit -eq 0 -and !$record.resource_forced_cleanup -and
                $record.event_clean -and
                $record.ram_detail_target_exit_verified -and $record.ram_detail.Status -eq 'Complete' -and $record.ram_detail.NativeMissing -eq 0 -and
                $record.ram_detail.Monitor.ProcessFailures -eq 0 -and
                $record.ram_detail.SystemRecovery -eq 'WithinTolerance' -and
                $record.ram_detail.GpuRecovery.Status -eq 'WithinTolerance' -and
                $record.resource_samples_verified -and
                $record.cli_metrics.ActualContext -eq [int]$cell.arguments[([Array]::IndexOf(@($cell.arguments),'-c')+1)] -and
                ($Case -notin 'b03-off','b03-on' -or $record.cli_metrics.GeneratedTokens -eq 256) -and
                ($null -eq $cell.expected_prompt -or $record.cli_metrics.PromptTokens -eq $cell.expected_prompt)) { $record.status = 'OPERATOR_REVIEW_REQUIRED' }
        }
    } catch {
        if (!$record.cleanup_or_collection_error) { $record.cleanup_or_collection_error = $_.Exception.Message }
    } finally {
        if ($target) { $target.Dispose() }
        if ($resource) { $resource.Dispose() }
        if ($adlx) { $adlx.Dispose() }
        if ($detail -and $detail.Process) { $detail.Process.Dispose() }
        $record.finished_utc = [DateTime]::UtcNow.ToString('o')
        if ($locked) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
        if ($dir) {
            Save-Json $record 'result.json'
        }
    }
}
    if ($record.status -ceq 'OPERATOR_REVIEW_REQUIRED' -and $dir) {
        $ownerOutcome = 'COMPLETED_REVIEW_REQUIRED'
    }
} finally {
    if ($supervisor) { $supervisor.Dispose() }
    if ($trialOwner) { Close-A1Owner $trialOwner $ownerOutcome '' }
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
