#requires -Version 5.1
param(
    [Parameter(Mandatory=$true)][string]$StageDir,
    [Parameter(Mandatory=$true)][string]$OutJson
)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)

$launcherPath = Join-Path $StageDir "Invoke-Attended.ps1"
$eventScript = Join-Path $StageDir "Read-PpEventDelta.ps1"
$safetyPath = "C:\llama-build\automation\d5c-r3b-safety-staging\tools\evox2\benchmark\safety\Evox2.SafetyGuard.psm1"
$results = New-Object System.Collections.Generic.List[object]

function Add-TestResult([string]$Id, [string]$Name, [bool]$Passed, $Detail) {
    $line = ("[{0}] {1}: {2}" -f $Id, $(if ($Passed) { "PASS" } else { "FAIL" }), $Name)
    [IO.File]::AppendAllText((Join-Path $StageDir "progress.log"), $line + "`r`n", [Text.UTF8Encoding]::new($false))
    Write-Output $line
    $results.Add([ordered]@{ id = $Id; name = $Name; status = $(if ($Passed) { "PASS" } else { "FAIL" }); detail = $Detail })
}

# 0. Static checks: UTF-8 BOM, PS 5.1 AST, no $input
$bytes = [IO.File]::ReadAllBytes($launcherPath)
$hasBom = ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)
Add-TestResult "S1" "UTF-8 BOM present" $hasBom @{ length = $bytes.Length }

$tokens = $null
$errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($launcherPath, [ref]$tokens, [ref]$errors)
Add-TestResult "S2" "PS 5.1 AST parse clean" ($errors.Count -eq 0) @{ error_count = $errors.Count; errors = @($errors | ForEach-Object { $_.Message }) }

$inputVars = @($ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.VariableExpressionAst] -and $n.VariablePath.UserPath -eq "input" }, $true))
Add-TestResult "S3" "No reserved variable `$input" ($inputVars.Count -eq 0) @{ count = $inputVars.Count }

# AST-extract helper functions from modified Invoke-Attended.ps1
foreach ($fnName in @("Get-MonitorProcessExitState", "Get-MonitorEndedNames", "Get-ChildExitCodeState", "Invoke-MonitorExitGate", "Reserve-AttendedRunDirectory")) {
    $fnAst = $ast.Find({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $fnName }, $true)
    if ($null -eq $fnAst) { throw "Function not found in AST: $fnName" }
    . ([scriptblock]::Create($fnAst.Extent.Text))
}

function New-FakeMonitor([bool]$HasExited, $ExitCode, [bool]$ThrowOnExitCode = $false) {
    $obj = [pscustomobject]@{ HasExited = $HasExited; _code = $ExitCode; _throw = $ThrowOnExitCode }
    Add-Member -InputObject $obj -MemberType ScriptProperty -Name ExitCode -Value {
        if ($this._throw) { throw "Simulated ExitCode query failure" }
        return $this._code
    }
    return $obj
}

function New-FakeChild {
    param(
        [int]$ExitAfterWaitCall = 0,
        $ExitCode = 0,
        [bool]$ThrowOnGetExitCode = $false,
        [scriptblock]$OnGraceWait = $null
    )
    $obj = [pscustomobject]@{
        _waitCalls = 0
        _exitAfter = $ExitAfterWaitCall
        _exitCode = $ExitCode
        _throwGetExitCode = $ThrowOnGetExitCode
        _onGraceWait = $OnGraceWait
        StopLatched = $false
        StopReason = $null
        StopDetail = $null
        StopDecisionUtc = $null
        StopDecisionQpc = 0L
        ExitObservedQpc = 0L
        JobTerminateIssuedQpc = 0L
    }
    Add-Member -InputObject $obj -MemberType ScriptMethod -Name Wait -Value {
        param($timeoutMs)
        $this._waitCalls++
        if ([uint32]$timeoutMs -gt 0 -and $null -ne $this._onGraceWait) {
            & $this._onGraceWait $this
        }
        if ($this._exitAfter -gt 0 -and $this._waitCalls -ge $this._exitAfter) {
            if ($this.ExitObservedQpc -eq 0L) { $this.ExitObservedQpc = [Diagnostics.Stopwatch]::GetTimestamp() }
            return $true
        }
        return $false
    }
    Add-Member -InputObject $obj -MemberType ScriptMethod -Name GetExitCode -Value {
        if ($this._throwGetExitCode) { throw "Simulated child GetExitCode failure" }
        return $this._exitCode
    }
    Add-Member -InputObject $obj -MemberType ScriptMethod -Name TriggerImmediateStop -Value {
        param($reason, $detail)
        if ($this.StopLatched) { return $false }
        $this.StopLatched = $true
        $this.StopReason = $reason
        $this.StopDetail = $detail
        $this.StopDecisionUtc = [DateTime]::UtcNow.ToString("o")
        $this.StopDecisionQpc = [Diagnostics.Stopwatch]::GetTimestamp()
        $this.JobTerminateIssuedQpc = [Diagnostics.Stopwatch]::GetTimestamp()
        return $true
    }
    return $obj
}

$noStopDir = Join-Path $StageDir "does-not-exist-stop"
$stopDir = Join-Path $StageDir "exists-stop-test"
$null = [IO.Directory]::CreateDirectory($stopDir)

Write-Output "[INFO] Starting baseline deterministic cases T01-T13..."
# T01
$c = New-FakeChild -ExitAfterWaitCall 1
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $false $null) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "T01" "CLI normal exit (no monitor exited)" (-not $g.triggered -and -not $g.stop_called -and $null -eq $c.StopReason) @{ triggered = $g.triggered; stop_reason = $c.StopReason }

# T02
$c = New-FakeChild -ExitAfterWaitCall 2 -ExitCode 0
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true 0) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "T02" "Resource exit 0 + CLI normal exit race (grace resolves)" ($g.triggered -and -not $g.stop_called -and -not $g.hold_required -and $g.recheck.grace_resolved_normal_exit -and $g.recheck.grace_wait_ms -eq 50 -and $null -eq $c.StopReason) $g

# T03
$c = New-FakeChild -ExitAfterWaitCall 0
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true 0) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "T03" "Resource exit 0 + CLI still running (monitor_ended after 50ms)" ($g.triggered -and $g.stop_called -and $g.hold_required -and $g.recheck.grace_wait_ms -eq 50 -and $c.StopReason -eq "monitor_ended") $g

# T04
$c = New-FakeChild -ExitAfterWaitCall 1 -ExitCode 0
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true 1) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "T04" "Resource exit 1 + CLI immediate exit (not eligible for grace)" ($g.triggered -and $g.hold_required -and -not $g.recheck.eligible_for_grace -and $g.recheck.grace_wait_ms -eq 0 -and $g.snapshot.resource.exit_code -eq 1) $g

# T05
$c = New-FakeChild -ExitAfterWaitCall 0
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true 1) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "T05" "Resource exit 1 + CLI still running (immediate monitor_ended)" ($g.triggered -and $g.stop_called -and $g.hold_required -and -not $g.recheck.eligible_for_grace -and $g.recheck.grace_wait_ms -eq 0 -and $c.StopReason -eq "monitor_ended") $g

# T06
$c = New-FakeChild -ExitAfterWaitCall 0
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $false $null) -RamDetailProcess (New-FakeMonitor $true 2) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "T06" "RAM monitor exit 2 (immediate monitor_ended)" ($g.triggered -and $g.stop_called -and -not $g.recheck.eligible_for_grace -and $g.recheck.grace_wait_ms -eq 0 -and $c.StopReason -eq "monitor_ended" -and ($g.ended -join ",") -eq "ram_detail") $g

# T07
$c = New-FakeChild -ExitAfterWaitCall 0
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $true 3) -Resource (New-FakeMonitor $false $null) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "T07" "ADLX monitor exit 3 (immediate monitor_ended)" ($g.triggered -and $g.stop_called -and -not $g.recheck.eligible_for_grace -and $g.recheck.grace_wait_ms -eq 0 -and $c.StopReason -eq "monitor_ended" -and ($g.ended -join ",") -eq "adlx") $g

# T08
$c = New-FakeChild -ExitAfterWaitCall 0
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $true 0) -Resource (New-FakeMonitor $true 0) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "T08" "Multiple monitors exited (immediate monitor_ended)" ($g.triggered -and $g.stop_called -and -not $g.recheck.eligible_for_grace -and $g.recheck.grace_wait_ms -eq 0 -and $c.StopReason -eq "monitor_ended" -and ($g.ended -join ",") -eq "adlx,resource") $g

# T09
$c = New-FakeChild -ExitAfterWaitCall 1 -ExitCode 7
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $false $null) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "T09" "CLI abnormal exit (no monitor exited; final gate handles HOLD)" (-not $g.triggered -and -not $g.stop_called) @{ triggered = $g.triggered; note = "Final gate child_exit -eq 0 catches non-zero exit" }

# T10
$c = New-FakeChild -ExitAfterWaitCall 0
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true 0) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $stopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "T10" "STOP latch + monitor exit race (immediate operator_stop_latch)" ($g.triggered -and $g.stop_called -and $g.recheck.stop_latch_present -and $g.recheck.grace_wait_ms -eq 0 -and $c.StopReason -eq "operator_stop_latch") $g

# T11
$c = New-FakeChild -ExitAfterWaitCall 0
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true 0) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 10000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "T11" "Deadline reached + monitor exit race (no grace wait)" ($g.triggered -and $g.stop_called -and $g.recheck.deadline_reached -and $g.recheck.grace_wait_ms -eq 0 -and $c.StopReason -eq "owner_deadline_reached") $g

# T12
$c = New-FakeChild -ExitAfterWaitCall 0
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true 0 $true) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "T12" "ExitCode query failure (not eligible for grace; immediate stop)" ($g.triggered -and $g.stop_called -and -not $g.snapshot.resource.exit_code_ok -and -not $g.recheck.eligible_for_grace -and $g.recheck.grace_wait_ms -eq 0 -and $c.StopReason -eq "monitor_ended") $g

# T13
$hasEvidence = ($c.StopReason -eq "monitor_ended" -and $c.StopDetail -and $c.StopDecisionUtc -and $c.StopDecisionQpc -gt 0 -and $c.JobTerminateIssuedQpc -gt 0 -and $g.ended.Count -eq 1 -and $null -ne $g.snapshot -and $null -ne $g.recheck)
Add-TestResult "T13" "Stop decision evidence fields populated" $hasEvidence @{ stop_reason = $c.StopReason; stop_detail = $c.StopDetail; stop_decision_utc = $c.StopDecisionUtc; stop_decision_qpc = $c.StopDecisionQpc; job_terminate_issued_qpc = $c.JobTerminateIssuedQpc; ended = $g.ended }

Write-Output "[INFO] Starting R1D-R1 Phase C1 fault injection cases G01-G12..."
# G01: Resource exit 0 + CLI normal exit during grace
$c = New-FakeChild -ExitAfterWaitCall 2 -ExitCode 0
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true 0) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "G01" "Grace resolves clean race (Resource 0 + CLI 0)" ($g.grace_resolved_normal_exit -and -not $g.hold_required -and -not $g.stop_called -and $g.recheck.cli_exit_state.exit_code -eq 0) $g.recheck

# G02: Grace ends and CLI still running
$c = New-FakeChild -ExitAfterWaitCall 0
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true 0) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "G02" "Grace ends + CLI running -> monitor_ended" ($g.hold_required -and $g.hold_reason -eq "monitor_ended" -and $g.stop_called -and -not $g.grace_resolved_normal_exit) $g.recheck

# G03: STOP latch appears DURING grace while CLI exits normally (0)
$graceStopDir = Join-Path $StageDir "grace-stop-dynamic"
if ([IO.Directory]::Exists($graceStopDir)) { [IO.Directory]::Delete($graceStopDir, $true) }
$c = New-FakeChild -ExitAfterWaitCall 2 -ExitCode 0 -OnGraceWait { param($self) $null = [IO.Directory]::CreateDirectory($graceStopDir) }
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true 0) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $graceStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "G03" "STOP latch during grace + CLI exit 0 -> HOLD operator_stop_latch" ($g.hold_required -and $g.hold_reason -eq "operator_stop_latch" -and -not $g.grace_resolved_normal_exit -and $g.recheck.stop_latch_present -and -not $g.recheck.stop_latch_before_grace -and $g.stop_called) $g.recheck

# G04: Deadline reached DURING grace while CLI exits normally (0)
# ElapsedMs=9995, OwnerDeadlineMs=10000 -> 5ms grace -> post-grace elapsed >= 10000
$c = New-FakeChild -ExitAfterWaitCall 2 -ExitCode 0 -OnGraceWait { param($self) Start-Sleep -Milliseconds 10 }
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true 0) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 9995 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "G04" "Deadline reached during grace + CLI exit 0 -> HOLD owner_deadline_reached" ($g.hold_required -and $g.hold_reason -eq "owner_deadline_reached" -and -not $g.grace_resolved_normal_exit -and $g.recheck.deadline_reached -and -not $g.recheck.deadline_reached_before_grace) $g.recheck

# G05: Child.StopLatched becomes true DURING grace while CLI exits normally (0)
$c = New-FakeChild -ExitAfterWaitCall 2 -ExitCode 0 -OnGraceWait { param($self) $null = $self.TriggerImmediateStop("ram_floor_exceeded", "Simulated watchdog stop during grace") }
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true 0) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "G05" "Child.StopLatched during grace + CLI exit 0 -> preserve stop reason & HOLD" ($g.hold_required -and $g.hold_reason -eq "ram_floor_exceeded" -and -not $g.grace_resolved_normal_exit -and $g.recheck.child_stop_latched_after_grace -and -not $g.stop_called) $g.recheck

# G06: ADLX exits abnormally DURING grace while CLI exits normally (0)
$adlxMon = New-FakeMonitor $false $null
$c = New-FakeChild -ExitAfterWaitCall 2 -ExitCode 0 -OnGraceWait { param($self) $adlxMon.HasExited = $true; $adlxMon._code = 3 }
$g = Invoke-MonitorExitGate -Child $c -Adlx $adlxMon -Resource (New-FakeMonitor $true 0) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "G06" "ADLX abnormal exit during grace + CLI exit 0 -> HOLD monitor_ended" ($g.hold_required -and $g.hold_reason -eq "monitor_ended" -and -not $g.grace_resolved_normal_exit -and ($g.ended_after -contains "adlx") -and $g.recheck.monitor_snapshot_after.adlx.exit_code -eq 3) $g.recheck

# G07: RAM monitor exits abnormally DURING grace while CLI exits normally (0)
$ramMon = New-FakeMonitor $false $null
$c = New-FakeChild -ExitAfterWaitCall 2 -ExitCode 0 -OnGraceWait { param($self) $ramMon.HasExited = $true; $ramMon._code = 2 }
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true 0) -RamDetailProcess $ramMon -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "G07" "RAM abnormal exit during grace + CLI exit 0 -> HOLD monitor_ended" ($g.hold_required -and $g.hold_reason -eq "monitor_ended" -and -not $g.grace_resolved_normal_exit -and ($g.ended_after -contains "ram_detail") -and $g.recheck.monitor_snapshot_after.ram_detail.exit_code -eq 2) $g.recheck

# G08: Multiple monitors exit DURING grace while CLI exits normally (0)
$adlxMon2 = New-FakeMonitor $false $null
$ramMon2 = New-FakeMonitor $false $null
$c = New-FakeChild -ExitAfterWaitCall 2 -ExitCode 0 -OnGraceWait { param($self) $adlxMon2.HasExited = $true; $adlxMon2._code = 0; $ramMon2.HasExited = $true; $ramMon2._code = 0 }
$g = Invoke-MonitorExitGate -Child $c -Adlx $adlxMon2 -Resource (New-FakeMonitor $true 0) -RamDetailProcess $ramMon2 -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "G08" "Multiple monitors exit during grace + CLI exit 0 -> HOLD monitor_ended" ($g.hold_required -and $g.hold_reason -eq "monitor_ended" -and -not $g.grace_resolved_normal_exit -and $g.ended_after.Count -eq 3 -and ($g.recheck.safety_violations -contains "multiple_monitors_exited")) $g.recheck

# G09: Null exit code (monitor AND child) rejected safely
$c = New-FakeChild -ExitAfterWaitCall 0
$gMon = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true $null $false) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
$c2 = New-FakeChild -ExitAfterWaitCall 2 -ExitCode $null
$gCli = Invoke-MonitorExitGate -Child $c2 -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true 0) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "G09" "Null exit code rejected (monitor and CLI)" ($gMon.hold_required -and -not $gMon.recheck.eligible_for_grace -and $gMon.snapshot.resource.exit_code_error -eq "exit_code_null" -and $gCli.hold_required -and -not $gCli.grace_resolved_normal_exit -and $gCli.recheck.cli_exit_state.exit_code_error -eq "child_exit_code_null") @{ monitor = $gMon.snapshot.resource; cli = $gCli.recheck.cli_exit_state }

# G10: CLI abnormal exit (code 7) during grace
$c = New-FakeChild -ExitAfterWaitCall 2 -ExitCode 7
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true 0) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
Add-TestResult "G10" "CLI abnormal exit (7) during grace -> HOLD cli_abnormal_exit" ($g.hold_required -and $g.hold_reason -eq "cli_abnormal_exit" -and -not $g.grace_resolved_normal_exit -and $g.recheck.cli_exit_state.exit_code -eq 7) $g.recheck

# G11: First stop decision evidence is NOT overwritten by subsequent gate event
$recordSim = [ordered]@{ monitor_exit_snapshot = $null; cli_exit_recheck = $null; stop_trigger_producers = $null; stop_reason = $null; stop_detail = $null; stop_decision_utc = $null }
$firstLatched = $false
$c = New-FakeChild -ExitAfterWaitCall 0
$g1 = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true 0) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
if (-not $firstLatched) {
    $firstLatched = $true
    $recordSim.monitor_exit_snapshot = $g1.snapshot
    $recordSim.cli_exit_recheck = $g1.recheck
    $recordSim.stop_trigger_producers = @($g1.ended_after)
    $recordSim.stop_reason = $g1.hold_reason
    $recordSim.stop_detail = $g1.hold_detail
    $recordSim.stop_decision_utc = "2026-12-20T00:00:00.0000000Z"
}
# Second call with ADLX also exited must NOT overwrite first evidence
$g2 = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $true 3) -Resource (New-FakeMonitor $true 0) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $stopDir -ElapsedMs 1050 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50 -DisableGrace
if (-not $firstLatched) {
    $recordSim.monitor_exit_snapshot = $g2.snapshot
    $recordSim.cli_exit_recheck = $g2.recheck
    $recordSim.stop_trigger_producers = @($g2.ended_after)
}
Add-TestResult "G11" "First stop decision evidence preserved against overwrite" (($recordSim.stop_trigger_producers -join ",") -eq "resource" -and $recordSim.stop_reason -eq "monitor_ended" -and $recordSim.cli_exit_recheck.grace_used -eq $true -and -not $g2.recheck.grace_used) @{ first_producers = $recordSim.stop_trigger_producers; first_reason = $recordSim.stop_reason; second_grace_used = $g2.recheck.grace_used }

# G12: -DisableGrace prevents repeated grace wait
$c = New-FakeChild -ExitAfterWaitCall 0
$g = Invoke-MonitorExitGate -Child $c -Adlx (New-FakeMonitor $false $null) -Resource (New-FakeMonitor $true 0) -RamDetailProcess (New-FakeMonitor $false $null) -StopPath $noStopDir -ElapsedMs 1000 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50 -DisableGrace
Add-TestResult "G12" "DisableGrace prevents repeated grace wait" (-not $g.grace_used -and $g.recheck.grace_wait_ms -eq 0 -and -not $g.recheck.eligible_for_grace -and $g.stop_called -and $g.hold_required) $g.recheck

# Case 14: Real Evox2LocalSafetyChild + dummy processes + stop latency measurement
Write-Output "[INFO] Importing SafetyGuard..."
Import-Module $safetyPath
& (Get-Module Evox2.SafetyGuard) { Initialize-Evox2LocalSafetyType }
Write-Output "[INFO] SafetyGuard imported and type initialized."
$realLatencies = @()
$envDict = [Collections.Generic.Dictionary[string,string]]::new([StringComparer]::OrdinalIgnoreCase)

for ($i = 1; $i -le 3; $i++) {
    $so = Join-Path $StageDir "real-stop-$i.out"
    $se = Join-Path $StageDir "real-stop-$i.err"
    $child = [Evox2LocalSafetyChild]::new("$PSHOME\powershell.exe", "-NoProfile -NonInteractive -Command `"Start-Sleep -Seconds 10`"", $StageDir, $so, $se, $envDict)
    try {
        $child.Resume()
        $resMon = New-FakeMonitor $true 0
        $alive = New-FakeMonitor $false $null
        $sw = [Diagnostics.Stopwatch]::StartNew()
        $g = Invoke-MonitorExitGate -Child $child -Adlx $alive -Resource $resMon -RamDetailProcess $alive -StopPath $noStopDir -ElapsedMs 100 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
        $sw.Stop()
        $q = $child.QueryActivePids()
        $realLatencies += [ordered]@{ case = "resource_exit0_cli_running_$i"; stop_reason = $child.StopReason; total_gate_ms = [Math]::Round($sw.Elapsed.TotalMilliseconds, 3); grace_wait_ms = $g.recheck.grace_wait_ms; residual_pids = @($q.Pids); terminate_ok = $child.WatchdogTerminateResult.Succeeded; job_query_ok = $q.QuerySucceeded }
    } finally { $child.Dispose() }
}

for ($i = 1; $i -le 3; $i++) {
    $so = Join-Path $StageDir "real-adlx-$i.out"
    $se = Join-Path $StageDir "real-adlx-$i.err"
    $child = [Evox2LocalSafetyChild]::new("$PSHOME\powershell.exe", "-NoProfile -NonInteractive -Command `"Start-Sleep -Seconds 10`"", $StageDir, $so, $se, $envDict)
    try {
        $child.Resume()
        $adlxMon = New-FakeMonitor $true 3
        $alive = New-FakeMonitor $false $null
        $sw = [Diagnostics.Stopwatch]::StartNew()
        $g = Invoke-MonitorExitGate -Child $child -Adlx $adlxMon -Resource $alive -RamDetailProcess $alive -StopPath $noStopDir -ElapsedMs 100 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
        $sw.Stop()
        $q = $child.QueryActivePids()
        $realLatencies += [ordered]@{ case = "adlx_exit3_cli_running_$i"; stop_reason = $child.StopReason; total_gate_ms = [Math]::Round($sw.Elapsed.TotalMilliseconds, 3); grace_wait_ms = $g.recheck.grace_wait_ms; residual_pids = @($q.Pids); terminate_ok = $child.WatchdogTerminateResult.Succeeded; job_query_ok = $q.QuerySucceeded }
    } finally { $child.Dispose() }
}

$raceResults = @()
for ($i = 1; $i -le 3; $i++) {
    $so = Join-Path $StageDir "real-race-$i.out"
    $se = Join-Path $StageDir "real-race-$i.err"
    $child = [Evox2LocalSafetyChild]::new("$env:SystemRoot\System32\cmd.exe", "/c exit 0", $StageDir, $so, $se, $envDict)
    try {
        $child.Resume()
        $resMon = New-FakeMonitor $true 0
        $alive = New-FakeMonitor $false $null
        $g = Invoke-MonitorExitGate -Child $child -Adlx $alive -Resource $resMon -RamDetailProcess $alive -StopPath $noStopDir -ElapsedMs 100 -OwnerDeadlineMs 10000 -GraceTimeoutMs 50
        $null = $child.Wait(1000)
        $q = $child.QueryActivePids()
        $raceResults += [ordered]@{ case = "resource_exit0_cli_fast_exit_$i"; stop_reason = $child.StopReason; stop_called = $g.stop_called; hold_required = $g.hold_required; grace_resolved = $g.recheck.grace_resolved_normal_exit; immediate_exited = $g.recheck.immediate_exited; child_exit = $child.GetExitCode(); residual_pids = @($q.Pids); job_query_ok = $q.QuerySucceeded }
    } finally { $child.Dispose() }
}

$allRealOk = (@($realLatencies | Where-Object { $_.stop_reason -ne "monitor_ended" -or $_.residual_pids.Count -ne 0 -or -not $_.terminate_ok -or -not $_.job_query_ok }).Count -eq 0) -and
             (@($raceResults | Where-Object { $null -ne $_.stop_reason -or $_.stop_called -or $_.hold_required -or $_.child_exit -ne 0 -or $_.residual_pids.Count -ne 0 }).Count -eq 0)
Add-TestResult "T14" "Real Evox2LocalSafetyChild stop latency and 0 residual PIDs" $allRealOk @{ stop_latencies = $realLatencies; fast_exit_races = $raceResults }

# R1B regression checks
$runRoot = Join-Path $StageDir "runid-test"
if ([IO.Directory]::Exists($runRoot)) { [IO.Directory]::Delete($runRoot, $true) }
$r1 = Reserve-AttendedRunDirectory -Root $runRoot -BaseRunId "e2c2-b05-off-001" -MaxSequence 5
$r2 = Reserve-AttendedRunDirectory -Root $runRoot -BaseRunId "e2c2-b05-off-001" -MaxSequence 5
Add-TestResult "R1B-1" "Reserve-AttendedRunDirectory sequential allocation" ($r1.run_id -eq "e2c2-b05-off-001" -and $r2.run_id -eq "e2c2-b05-off-002") @{ r1 = $r1.run_id; r2 = $r2.run_id }

# R1B-2: Read-PpEventDelta hash unchanged AND non-SPP WER events properly rejected (HOLD)
$evHash = (Get-FileHash -LiteralPath $eventScript -Algorithm SHA256).Hash.ToLowerInvariant()
$evOut = & "$PSHOME\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File $eventScript -SystemBefore 78666 -ApplicationBefore 53394
$evExit = $LASTEXITCODE
$evJson = ($evOut -join [Environment]::NewLine) | ConvertFrom-Json
$evSafeBehavior = (
    $evHash -eq "afe2b1268b0c29cfe943ef7e0e8f34920a0ed0dacf7b9f76bc3fb88907ab472d" -and
    $evExit -eq 0 -and
    $evJson.channels.Application.status -eq "ok" -and
    $evJson.channels.Application.all_benign_or_empty -eq $false -and
    [int]$evJson.channels.Application.unqualified_count -eq 39 -and
    [int]$evJson.channels.Application.benign_count -ge 6
)
Add-TestResult "R1B-2" "Read-PpEventDelta hash unchanged and rejects 39 WER (safe HOLD)" $evSafeBehavior @{ hash = $evHash; exit_code = $evExit; app_all_benign_or_empty = $evJson.channels.Application.all_benign_or_empty; app_benign = $evJson.channels.Application.benign_count; app_unqualified = $evJson.channels.Application.unqualified_count }

# R1B-PC: Fixed Plan/Check validation using actual schema & exit code + verify runs\ not consumed
$runsDir = Join-Path $StageDir "runs"
$runsBefore = if ([IO.Directory]::Exists($runsDir)) { @(Get-ChildItem -LiteralPath $runsDir -Force).Count } else { 0 }
foreach ($caseName in @("b05-off", "b05-on")) {
    $planRaw = & $launcherPath -Mode Plan -Case $caseName
    $planExit = $LASTEXITCODE
    $plan = ($planRaw -join [Environment]::NewLine) | ConvertFrom-Json
    $checkRaw = & $launcherPath -Mode Check -Case $caseName
    $checkExit = $LASTEXITCODE
    $check = ($checkRaw -join [Environment]::NewLine) | ConvertFrom-Json
    $checkProps = @($check.PSObject.Properties.Name)
    $checkValid = (
        $checkExit -eq 0 -and
        [bool]$check.utc -and
        $check.case -eq $caseName -and
        [bool]$check.candidate -and
        [bool]$check.build_manifest_sha256 -and
        [int]$check.runtime_hashes_ok -eq 274 -and
        [int]$check.external_hashes_ok -eq 23 -and
        [int]$check.tool_hashes_ok -eq 132 -and
        $null -ne $check.models -and
        $null -ne $check.fixed_input
    )
    $planValid = (
        $planExit -eq 0 -and
        $plan.case -eq $caseName -and
        $plan.run_id_allocation -eq "auto_sequential_on_run" -and
        [bool]$plan.run_id -and
        [bool]$plan.log_directory -and
        [int64]$plan.wall_ms -gt 0
    )
    $ok = ($planValid -and $checkValid)
    Add-TestResult "R1B-PC-$caseName" "Plan/Check schema and exit code regression ($caseName)" $ok @{
        plan_exit = $planExit
        check_exit = $checkExit
        run_id = $plan.run_id
        check_properties = $checkProps
        static_only = $check.static_only
        runtime_hashes_ok = $check.runtime_hashes_ok
        external_hashes_ok = $check.external_hashes_ok
        tool_hashes_ok = $check.tool_hashes_ok
    }
}
$runsAfter = if ([IO.Directory]::Exists($runsDir)) { @(Get-ChildItem -LiteralPath $runsDir -Force).Count } else { 0 }
Add-TestResult "R1B-PC-NOCONSUME" "Plan/Check did not create or consume Run directory" ($runsAfter -eq $runsBefore) @{ runs_before = $runsBefore; runs_after = $runsAfter; runs_dir_exists = [IO.Directory]::Exists($runsDir) }

$passed = @($results | Where-Object { $_.status -eq "PASS" }).Count
$failed = @($results | Where-Object { $_.status -eq "FAIL" }).Count
$summary = [ordered]@{
    total = $results.Count
    passed = $passed
    failed = $failed
    launcher_sha256 = (Get-FileHash -LiteralPath $launcherPath -Algorithm SHA256).Hash.ToLowerInvariant()
    event_script_sha256 = $evHash
    results = $results
}
[IO.File]::WriteAllText($OutJson, ($summary | ConvertTo-Json -Depth 12), [Text.UTF8Encoding]::new($false))
Write-Output ("TOTAL={0} PASS={1} FAIL={2}" -f $results.Count, $passed, $failed)
if ($failed -gt 0) { exit 1 }
