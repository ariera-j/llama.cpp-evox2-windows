#requires -Version 5.1
[CmdletBinding()]
param([string]$ScratchRoot = [IO.Path]::GetTempPath())

$ErrorActionPreference = 'Stop'
$launcher = Join-Path (Split-Path -Parent $PSScriptRoot) 'Invoke-Attended.ps1'
$ast = [System.Management.Automation.Language.Parser]::ParseFile($launcher, [ref]$null, [ref]$null)
foreach ($name in 'Get-MonitorProcessExitState','Get-MonitorEndedNames','Get-ChildExitCodeState',
    'Read-ResourceCompletion','Test-ResourceCompletionCsv','Invoke-MonitorExitGate',
    'Complete-AttendedMonitor','Reserve-AttendedRunDirectory','Test-EventDeltaClean') {
    $definition = $ast.Find({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $name }, $true)
    if (!$definition) { throw "Function not found: $name" }
    . ([scriptblock]::Create($definition.Extent.Text))
}
$reviewGate = $ast.Find({ param($node)
    $node -is [System.Management.Automation.Language.IfStatementAst] -and
    $node.Extent.Text.StartsWith('if (!$record.error -and !$record.stop_reason')
}, $true)
if (!$reviewGate) { throw 'Production review gate was not found.' }
$qualify = [scriptblock]::Create($reviewGate.Extent.Text)

function Assert-Case([string]$Name, [bool]$Condition) {
    if (!$Condition) { throw "FAIL $Name" }
    Write-Output "PASS $Name"
}

# The wait callbacks make delivery order explicit. They never sleep.
function New-FakeMonitor([bool]$Exited, $Code, [scriptblock]$OnWait, [switch]$Hang) {
    $process = [pscustomobject]@{
        Id = 50; ExitCode = $Code; Exited = $Exited; Hang = [bool]$Hang; Killed = $false
        Waits = [Collections.Generic.List[int]]::new(); OnWait = $OnWait
    }
    $process | Add-Member ScriptMethod WaitForExit {
        param([int]$Timeout)
        $this.Waits.Add($Timeout)
        if ($this.OnWait) { & $this.OnWait }
        return ($this.Exited -or ($this.Killed -and !$this.Hang))
    }
    $process | Add-Member ScriptMethod Kill { $this.Killed = $true }
    $process
}

function New-FakeChild([bool]$Exited, $Code = 0) {
    $child = [pscustomobject]@{
        Pid = 72; CreationFiletime = 134424140155000001L; Exited = $Exited
        Code = $Code; FailRead = $false; FailWait = $false; StopLatched = $false; StopReason = $null; StopDetail = $null
        StopCount = 0; Waits = [Collections.Generic.List[int]]::new()
    }
    $child | Add-Member ScriptMethod Wait {
        param($Timeout)
        $this.Waits.Add($Timeout)
        if ($this.FailWait) { throw 'Handle wait failed' }
        return $this.Exited
    }
    $child | Add-Member ScriptMethod GetExitCode {
        if ($this.FailRead) { throw 'Exit code denied' }
        return $this.Code
    }
    $child | Add-Member ScriptMethod TriggerImmediateStop {
        param($Reason, $Detail)
        if ($this.StopLatched) { return $false }
        $this.StopLatched = $true
        $this.StopReason = $Reason
        $this.StopDetail = $Detail
        $this.StopCount++
        return $true
    }
    $child
}

function Test-Gate($Child, $Monitor, [long]$Elapsed = 1000, $Adlx = $alive, $Ram = $alive) {
    Invoke-MonitorExitGate $Child $Adlx $Monitor $Ram $stop $Elapsed 10000 $csv 'fixture' 'C:\fixtures\dummy.exe'
}

$work = Join-Path $ScratchRoot ('evox2-m01-' + [guid]::NewGuid())
[void][IO.Directory]::CreateDirectory($work)
$stop = Join-Path $work 'stop'
$csv = Join-Path $work 'resources.csv'
$receiptPath = "$csv.complete.json"
$receipt = [ordered]@{
    run_id = 'fixture'; monitor_pid = 50; child_pid = 72; child_path = 'C:\fixtures\dummy.exe'
    child_creation_filetime = '134424140155000001'; child_exit = 0; samples_written = 2
}
$completeCsv = "Timestamp,RunId,SampleIndex,TargetPID`nnow,fixture,1,72`nnow,fixture,2,72`n"
function Write-Receipt {
    [IO.File]::WriteAllText($receiptPath, ($receipt | ConvertTo-Json -Compress))
}
try {
    $alive = New-FakeMonitor $false $null
    $ended = New-FakeMonitor $true 0
    [IO.File]::WriteAllText($csv, $completeCsv)
    Write-Receipt

    $child = New-FakeChild $true
    $gate = Test-Gate $child $alive
    Assert-Case '01a child observed before producer (begin drain)' ($gate.cli.exited -and !$gate.hold_reason)
    $shutdown = Complete-AttendedMonitor $ended
    $gate = Test-Gate $child $ended
    Assert-Case '01b monitor completion plus CSV (end drain)' (!$shutdown.timed_out -and $gate.completion.ok -and
        (Test-ResourceCompletionCsv $csv $gate.completion.receipt))

    $child = New-FakeChild $false
    $initialWait = $child.Wait(100)
    $notify = { $child.Exited = $true }.GetNewClosure()
    $gate = Test-Gate $child (New-FakeMonitor $true 0 $notify)
    Assert-Case '02 old wait timed out, resource notice delivered before child exit observation' (
        !$initialWait -and $gate.cli.exited -and $gate.completion.ok -and !$gate.hold_reason -and
        $child.StopCount -eq 0 -and ($child.Waits -join ',') -eq '100,0')

    $child = New-FakeChild $false
    $earlyStatus = New-FakeMonitor $false 0
    $earlyStatus | Add-Member NoteProperty HasExited $true
    $gate = Test-Gate $child $earlyStatus
    Assert-Case '02b reported exit status without a process signal keeps collecting' (
        !$gate.hold_reason -and $gate.ended.Count -eq 0 -and $child.StopCount -eq 0)

    $child = New-FakeChild $false
    $gate = Test-Gate $child $ended
    Assert-Case '03a exit 0/resource receipt cannot clear live child monitor failure' (
        $gate.hold_reason -eq 'monitor_ended' -and $child.StopCount -eq 1 -and ($child.Waits -join ',') -eq '0')
    $child.Exited = $true
    $gate = Test-Gate $child $ended
    Assert-Case '03b first stop retained when both later report normal' (
        $gate.hold_reason -eq 'monitor_ended' -and $child.StopCount -eq 1)
    $child = New-FakeChild $false
    $gate = Test-Gate $child $alive 1000 (New-FakeMonitor $true 3)
    Assert-Case '03c ADLX failure while running stops child' ($gate.hold_reason -eq 'monitor_ended' -and $child.StopCount -eq 1)

    $child = New-FakeChild $true 9
    $gate = Test-Gate $child $alive
    Assert-Case '04 abnormal child exit' ($gate.hold_reason -eq 'cli_abnormal_exit' -and $gate.cli.exit_code -eq 9)

    $hung = New-FakeMonitor $false $null -Hang
    $shutdown = Complete-AttendedMonitor $hung
    Assert-Case '05a monitor hang bounded, unreaped remains observable' (
        $shutdown.timed_out -and $hung.Killed -and !$shutdown.exit_state.has_exited -and
        ($hung.Waits -join ',') -eq '5000,2000,0')
    $slow = New-FakeMonitor $false 0
    $shutdown = Complete-AttendedMonitor $slow
    Assert-Case '05b forced cleanup stays a timeout even if late exit is zero' (
        $shutdown.timed_out -and $shutdown.exit_state.exit_code_ok -and $shutdown.exit_state.exit_code -eq 0)

    $child = New-FakeChild $false
    $gate = Test-Gate $child $alive 10000
    Assert-Case '06 child hang reaches owner deadline' (
        $gate.hold_reason -eq 'owner_deadline_reached' -and $child.StopCount -eq 1 -and ($child.Waits -join ',') -eq '0')

    foreach ($reason in 'wall_deadline_exceeded','ram_floor_reached','commit_floor_reached','memory_query_failed') {
        $child = New-FakeChild $true
        [void]$child.TriggerImmediateStop($reason,'fixture watchdog')
        $gate = Test-Gate $child $ended
        Assert-Case "07 watchdog latch $reason" ($gate.hold_reason -eq $reason -and $child.StopCount -eq 1)
    }
    [void][IO.Directory]::CreateDirectory($stop)
    $child = New-FakeChild $true
    $gate = Test-Gate $child $ended
    Assert-Case '07 manual STOP dominates successful shutdown' ($gate.hold_reason -eq 'operator_stop_latch' -and $child.StopCount -eq 1)
    [IO.Directory]::Delete($stop)

    $child = New-FakeChild $true
    $gate = Test-Gate $child $ended
    Assert-Case '08a near-simultaneous valid child and resource' ($gate.completion.ok -and !$gate.hold_reason)
    $gate = Test-Gate $child $ended 1000 $alive (New-FakeMonitor $true 0)
    Assert-Case '08b completed RAM exit is deferred to post-window evidence' (!$gate.hold_reason)
    $gate = Test-Gate $child $ended 1000 (New-FakeMonitor $true 3) (New-FakeMonitor $true 0)
    Assert-Case '08c ADLX nonzero exit remains HOLD after child exit' ($gate.hold_reason -eq 'monitor_ended')

    $unknown = New-FakeChild $false
    $unknown.FailWait = $true
    $gate = Test-Gate $unknown $alive
    Assert-Case '09f unreadable child wait fails closed and stops owned Job' (
        $gate.hold_reason -eq 'cli_exit_unverified' -and $unknown.StopCount -eq 1)

    $child.FailRead = $true
    $gate = Test-Gate $child $ended
    Assert-Case '09a child code unreadable' ($gate.hold_reason -eq 'cli_exit_unverified')
    $child.FailRead = $false
    $gate = Test-Gate $child (New-FakeMonitor $true $null)
    Assert-Case '09b monitor code unavailable' ($gate.hold_reason -eq 'monitor_evidence_missing')
    $gate = Test-Gate $child (New-FakeMonitor $true 1)
    Assert-Case '09c nonzero monitor exit beside child 0' ($gate.hold_reason -eq 'monitor_ended')
    [IO.File]::Delete($receiptPath)
    $gate = Test-Gate $child $ended
    Assert-Case '09d completion file absent' ($gate.hold_reason -eq 'monitor_evidence_missing')
    [IO.File]::WriteAllText($receiptPath, ('x' * 4097))
    $gate = Test-Gate $child $ended
    Assert-Case '09e completion size capped' ($gate.hold_reason -eq 'monitor_evidence_missing' -and $gate.completion.error -like '*size*')

    foreach ($key in 'run_id','monitor_pid','child_pid','child_path','child_creation_filetime','child_exit','samples_written') {
        $original = $receipt[$key]
        $receipt[$key] = switch ($key) {
            samples_written { $true }
            child_creation_filetime { '134424140155000002' }
            default { 1 }
        }
        Write-Receipt
        $gate = Test-Gate $child $ended
        Assert-Case "10 mismatched completion $key" ($gate.hold_reason -eq 'monitor_evidence_missing')
        $receipt[$key] = $original
    }
    Write-Receipt
    $gate = Test-Gate $child $ended
    [IO.File]::WriteAllText($csv, "Timestamp,RunId,SampleIndex,TargetPID`nnow,fixture,1,72`n")
    Assert-Case '12a truncated last sample' (!(Test-ResourceCompletionCsv $csv $gate.completion.receipt))
    [IO.File]::WriteAllText($csv, $completeCsv.Replace('fixture,2,72','fixture,3,72'))
    $rejected = $false
    try { $null = Test-ResourceCompletionCsv $csv $gate.completion.receipt } catch { $rejected = $true }
    Assert-Case '12b discontinuous sample index' $rejected

    $cell = @{ arguments = @('-c', '4096'); expected_prompt = $null }
    $Case = 'fixture'
    $record = @{
        child_exit_verified = $true; child_exit = 0; job_query_ok = $true; residual_pids = @()
        finished_memory = @{ ram = 16GB; commit = 16GB }; pmode_after = @{ ProbeSucceeded = $true; Mode = 'Performance' }
        wddm_before = @{ instance_name = 'gpu'; dedicated_bytes = 0; shared_bytes = 0 }
        wddm_after = @{ ok = $true; instance_name = 'gpu'; dedicated_bytes = 0; shared_bytes = 0 }
        boot_before = @{ boot_time_filetime = '1'; boot_record_id = 1 }
        boot_after = @{ boot_time_filetime = '1'; boot_record_id = 1 }
        ram_detail_exit_state = @{ exit_code_ok = $true; exit_code = 0 }; adlx_samples = 1
        adlx_exited = $true; adlx_exit = 0; adlx_target_exit_verified = $true; ram_detail_target_exit_verified = $true; resource_exited = $true; resource_exit = 0
        event_clean = $true; resource_samples_verified = $true
        ram_detail = @{ Status = 'Complete'; NativeMissing = 0; Monitor = @{ ProcessFailures = 0 }
            SystemRecovery = 'WithinTolerance'; GpuRecovery = @{ Status = 'WithinTolerance' } }
        cli_metrics = @{ ActualContext = 4096 }; status = 'HOLD'
    }
    . $qualify
    Assert-Case 'review gate requires subsequent operator review' ($record.status -eq 'OPERATOR_REVIEW_REQUIRED')
    foreach ($fault in @(
        @($record.finished_memory,'ram', 15GB), @($record.finished_memory,'commit',15GB),
        @($record.ram_detail,'SystemRecovery','AboveTolerance'),
        @($record.ram_detail.GpuRecovery,'Status','AboveTolerance'), @($record.wddm_after,'shared_bytes',5GB),
        @($record,'resource_samples_verified',$false), @($record,'adlx_samples',0),
        @($record,'adlx_target_exit_verified',$false), @($record,'ram_detail_target_exit_verified',$false),
        @($record.ram_detail,'NativeMissing',1), @($record,'event_clean',$false),
        @($record,'child_exit_verified',$false), @($record,'resource_forced_cleanup',$true),
        @($record,'stop_reason','ram_floor_reached'), @($record,'cleanup_or_collection_error','Job query failed')
    )) {
        $object, $key, $replacement = $fault
        $previous = $object[$key]
        $object[$key] = $replacement
        $record.status = 'HOLD'
        . $qualify
        Assert-Case "11/12 review gate rejects $key" ($record.status -eq 'HOLD')
        $object[$key] = $previous
    }
    $events = @{ channels = @{
        System = @{ status = 'ok'; after = 10; all_benign_or_empty = $true; unqualified_count = 0 }
        Application = @{ status = 'ok'; after = 20; all_benign_or_empty = $true; unqualified_count = 0 }
    } }
    $observed = @{ System = 10; Application = 20 }
    Assert-Case 'EventAudit clean known watermarks' (Test-EventDeltaClean $events $observed)
    $events.channels.Application.unqualified_count = 1
    Assert-Case 'EventAudit rejects unqualified event' (!(Test-EventDeltaClean $events $observed))
    $events.channels.Application.unqualified_count = 0
    $observed.Application = 21
    Assert-Case 'EventAudit rejects incomplete watermark' (!(Test-EventDeltaClean $events $observed))
    $r1 = Reserve-AttendedRunDirectory -Root (Join-Path $work 'runs') -BaseRunId 'fixture-001' -MaxSequence 5
    $r2 = Reserve-AttendedRunDirectory -Root (Join-Path $work 'runs') -BaseRunId 'fixture-001' -MaxSequence 5
    Assert-Case 'R1B run ID allocation retained' ($r1.run_id -eq 'fixture-001' -and $r2.run_id -eq 'fixture-002')
} finally {
    [IO.Directory]::Delete($work, $true)
}
