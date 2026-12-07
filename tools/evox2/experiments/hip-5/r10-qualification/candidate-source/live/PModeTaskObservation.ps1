$scheduler = New-Object -ComObject Schedule.Service
$scheduler.Connect()
$task = $scheduler.GetFolder('\Evox2').GetTask('PModeProbe')
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$statePath = 'C:\ProgramData\Evox2\PMode\state.json'
$reader = 'C:\Program Files\Evox2\PModeProbe\pmode\Read-Evox2PMode.ps1'
$library = 'C:\Program Files\Evox2\PModeProbe\lib\Evox2.Common.psm1'
function Get-TaskState {
    @{
        state = $task.State
        instances = $task.GetInstances(0).Count
        last_run = $task.LastRunTime.ToString('o')
        last_result = $task.LastTaskResult
    }
}
function Get-CheckedFile([string]$Path, [long]$Maximum) {
    $item = Get-Item -LiteralPath $Path
    if ($item.PSIsContainer -or $item.Length -gt $Maximum -or $item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw "Unexpected file size or attributes: $Path"
    }
    $item
}
function Get-PModeAdmission {
    $definition = $task.Definition
    $action = $definition.Actions.Item(1)
    $expect = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $reader + '" -OutputPath "' + $statePath + '"'
    $before = Get-TaskState
    if ($task.Path -ine '\Evox2\PModeProbe' -or !$task.Enabled -or $before.state -ne 3 -or
        $before.instances -ne 0 -or $definition.Settings.MultipleInstances -ne 2 -or
        $definition.Triggers.Count -ne 0 -or $definition.Actions.Count -ne 1 -or
        $action.Type -ne 0 -or $action.Path -ine 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe' -or
        $action.Arguments -cne $expect -or $action.WorkingDirectory -or
        $definition.Principal.UserId -ine 'ai' -or $definition.Principal.LogonType -ne 3 -or
        $definition.Principal.RunLevel -ne 1) {
        throw 'PModeProbe task configuration or idle state differs from expected'
    }
    $admin = [Security.Principal.WindowsPrincipal]::new($identity)
    if ($admin.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'PModeProbe caller unexpectedly elevated'
    }
    $pins = @{}
    foreach ($file in @{ $reader='b1084489b21c1925febd459e0dff2a2fee622182c7af699727f098d85db2d031'; $library='7c960bebff3607b065c0ff08d4f0f0dbd801ac3b453089c76e7c619e257593b9' }.GetEnumerator()) {
        $null = Get-CheckedFile $file.Key 65536
        $digest = (Get-FileHash -LiteralPath $file.Key -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($digest -cne $file.Value) { throw "Protected reader pin differs: $($file.Key)" }
        $pins[$file.Key] = $digest
    }
    $dacl = [Security.AccessControl.RawSecurityDescriptor]::new($task.GetSecurityDescriptor(4))
    $runner = @($dacl.DiscretionaryAcl | Where-Object {
        $_.SecurityIdentifier -eq $identity.User -and $_.AceQualifier -eq 'AccessAllowed'
    })
    if ($runner.Count -ne 1 -or $runner[0].AccessMask -ne 0x1200a9) { throw 'PModeProbe runner ACE differs from reviewed mask' }
    $oldFile = Get-CheckedFile $statePath 8192
    @{
        task = $before
        task_path = $task.Path
        caller = $identity.Name
        runner_ace = ('0x{0:x}' -f $runner[0].AccessMask)
        task_user = $definition.Principal.UserId
        logon_type = $definition.Principal.LogonType
        run_level = $definition.Principal.RunLevel
        multiple_instances = $definition.Settings.MultipleInstances
        task_action = @{path=$action.Path; arguments=$action.Arguments}
        protected_pins = $pins
        state_before = $oldFile.LastWriteTimeUtc.ToString('o')
    }
}

function Read-PModeTaskObservation {
    $admission = Get-PModeAdmission
    $global:R10BR2Trace = [ordered]@{}
    $utcStart = [DateTimeOffset]::UtcNow
    $qpcStart = [Diagnostics.Stopwatch]::GetTimestamp()
    $mode = Get-Evox2PModeMetadata -TaskTimeoutMs 5000
    $qpcEnd = [Diagnostics.Stopwatch]::GetTimestamp()
    $utcEnd = [DateTimeOffset]::UtcNow
    $trace = $global:R10BR2Trace
    $postWait = [Diagnostics.Stopwatch]::StartNew()
    $after = Get-TaskState
    while (($after.instances -ne 0 -or $after.state -ne 3) -and $postWait.ElapsedMilliseconds -lt 600) {
        Start-Sleep -Milliseconds 50
        $after = Get-TaskState
    }
    $file = Get-CheckedFile $statePath 8192
    $frequency = [Diagnostics.Stopwatch]::Frequency
    $elapsed = ($qpcEnd-$qpcStart)*1000.0/$frequency
    $captureOk = $false
    $writeOk = $false
    if ($mode.ProbeSucceeded -and $trace.Contains('fresh_file')) {
        $captured = [DateTimeOffset]::ParseExact($mode.CapturedAt, 'o', [Globalization.CultureInfo]::InvariantCulture)
        $requested = [DateTimeOffset]::Parse($trace.request_utc)
        $captureOk = $captured -ge $requested -and $captured -le $utcEnd
        $writeOk = $file.LastWriteTimeUtc.ToString('o') -ceq $trace.accepted_write_utc -and
                   $file.LastWriteTimeUtc -gt [DateTimeOffset]::Parse($admission.state_before).UtcDateTime -and
                   $file.LastWriteTimeUtc -ge $captured.UtcDateTime -and $file.LastWriteTimeUtc -le $utcEnd.UtcDateTime
    }
    $ok = $mode.ProbeSucceeded -and $mode.Transport -eq 'ScheduledTask' -and $mode.MethodId -eq 2 -and
          $mode.Elevated -and $mode.Mode -eq 'Performance' -and $mode.RawValue -eq 1 -and
          $mode.OpenResult -eq 0 -and $mode.ExecuteResult -eq 0 -and $mode.CloseResult -eq 0 -and
          $captureOk -and $writeOk -and [Math]::Abs(($utcEnd-$utcStart).TotalMilliseconds-$elapsed) -le 100 -and
          $after.state -eq 3 -and $after.instances -eq 0 -and $after.last_result -eq 0 -and
          [DateTime]::Parse($after.last_run) -gt [DateTime]::Parse($admission.task.last_run)
    @{
        ok=[bool]$ok; timings=$trace; mode=$mode; total_ms=$elapsed
        utc_start=$utcStart.ToString('o'); utc_end=$utcEnd.ToString('o')
        qpc_start=$qpcStart; qpc_end=$qpcEnd; frequency=$frequency
        task_before=$admission.task; task_after=$after; task_ready_ms=$postWait.Elapsed.TotalMilliseconds
        state_before=$admission.state_before; state_after=$file.LastWriteTimeUtc.ToString('o')
        capture_ok=$captureOk; write_ok=$writeOk
    }
}
