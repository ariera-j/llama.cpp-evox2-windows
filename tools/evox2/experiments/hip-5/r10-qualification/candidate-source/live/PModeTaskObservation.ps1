$scheduler = New-Object -ComObject Schedule.Service
$scheduler.Connect()
$task = $scheduler.GetFolder('\Evox2').GetTask('PModeProbe')
$statePath = 'C:\ProgramData\Evox2\PMode\state.json'
$reader = 'C:\Program Files\Evox2\PModeProbe\pmode\Read-Evox2PMode.ps1'
$library = 'C:\Program Files\Evox2\PModeProbe\lib\Evox2.Common.psm1'
$script:PModeFixedAudit = $null
$script:PModeDirectChecked = $false

function Get-BootIdentity {
    $event = Get-WinEvent -FilterHashtable @{
        LogName='System'; ProviderName='Microsoft-Windows-Kernel-General'; Id=12
    } -MaxEvents 1
    $xml = [xml]$event.ToXml()
    $start = @($xml.Event.EventData.Data | Where-Object Name -eq 'StartTime')
    if ($start.Count -ne 1 -or !$start[0].'#text') { throw 'Native boot identity unavailable' }
    $stamp = [DateTimeOffset]::Parse($start[0].'#text', [Globalization.CultureInfo]::InvariantCulture)
    [ordered]@{ record=$event.RecordId; filetime=[string]$stamp.UtcDateTime.ToFileTimeUtc() }
}

function Get-TaskState {
    [ordered]@{
        state = $task.State
        instances = $task.GetInstances(0).Count
        last_run = $task.LastRunTime.ToString('o')
        last_result = $task.LastTaskResult
    }
}

function Get-CheckedFile([string]$Path, [long]$Maximum) {
    $item = Get-Item -LiteralPath $Path
    if ($item.PSIsContainer -or $item.Length -gt $Maximum -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Unexpected file size or attributes: $Path"
    }
    $item
}

function Get-PModeFixedAudit {
    $freshTask = $scheduler.GetFolder('\Evox2').GetTask('PModeProbe')
    $definition = $freshTask.Definition
    $action = $definition.Actions.Item(1)
    $expect = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $reader + '" -OutputPath "' + $statePath + '"'
    $before = [ordered]@{
        state = $freshTask.State
        instances = $freshTask.GetInstances(0).Count
        last_run = $freshTask.LastRunTime.ToString('o')
        last_result = $freshTask.LastTaskResult
    }
    if ($freshTask.Path -ine '\Evox2\PModeProbe' -or !$freshTask.Enabled -or $before.state -ne 3 -or
        $before.instances -ne 0 -or $definition.Settings.MultipleInstances -ne 2 -or
        $definition.Triggers.Count -ne 0 -or $definition.Actions.Count -ne 1 -or
        $action.Type -ne 0 -or $action.Path -ine 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe' -or
        $action.Arguments -cne $expect -or $action.WorkingDirectory -or
        $definition.Principal.UserId -ine 'ai' -or $definition.Principal.LogonType -ne 3 -or
        $definition.Principal.RunLevel -ne 1) {
        throw 'PModeProbe task configuration or idle state differs from expected'
    }
    $currentIdentity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $admin = [Security.Principal.WindowsPrincipal]::new($currentIdentity)
    if ($admin.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'PModeProbe caller unexpectedly elevated'
    }
    $pins = [ordered]@{}
    $expectedPins = [ordered]@{
        $reader  = 'b1084489b21c1925febd459e0dff2a2fee622182c7af699727f098d85db2d031'
        $library = '7c960bebff3607b065c0ff08d4f0f0dbd801ac3b453089c76e7c619e257593b9'
    }
    foreach ($file in $expectedPins.GetEnumerator()) {
        $null = Get-CheckedFile $file.Key 65536
        $digest = (Get-FileHash -LiteralPath $file.Key -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($digest -cne $file.Value) { throw "Protected reader pin differs: $($file.Key)" }
        $pins[$file.Key] = $digest
    }
    $dacl = [Security.AccessControl.RawSecurityDescriptor]::new($freshTask.GetSecurityDescriptor(4))
    $runner = @($dacl.DiscretionaryAcl | Where-Object {
        $_.SecurityIdentifier -eq $currentIdentity.User -and $_.AceQualifier -eq 'AccessAllowed'
    })
    if ($runner.Count -ne 1 -or $runner[0].AccessMask -ne 0x1200a9) {
        throw 'PModeProbe runner ACE differs from reviewed mask'
    }
    $oldFile = Get-CheckedFile $statePath 8192
    $boot = Get-BootIdentity
    [ordered]@{
        ok = $true
        audited_utc = [DateTimeOffset]::UtcNow.ToString('o')
        task = $before
        task_path = $freshTask.Path
        caller = $currentIdentity.Name
        caller_sid = $currentIdentity.User.Value
        runner_ace = ('0x{0:x}' -f $runner[0].AccessMask)
        task_user = $definition.Principal.UserId
        logon_type = $definition.Principal.LogonType
        run_level = $definition.Principal.RunLevel
        multiple_instances = $definition.Settings.MultipleInstances
        triggers_count = $definition.Triggers.Count
        task_action = [ordered]@{ path=$action.Path; arguments=$action.Arguments }
        protected_pins = $pins
        state_checked = $oldFile.LastWriteTimeUtc.ToString('o')
        boot = $boot
    }
}

function Invoke-PModeDirectInitialCheck {
    $global:R10BR2Trace = [ordered]@{}
    $qpcStart = [Diagnostics.Stopwatch]::GetTimestamp()
    $direct = Get-Evox2PModeMetadata -DirectOnly
    $qpcEnd = [Diagnostics.Stopwatch]::GetTimestamp()
    $elapsed = ($qpcEnd - $qpcStart) * 1000.0 / [Diagnostics.Stopwatch]::Frequency
    $expectedFailure = ($direct.ProbeSucceeded -is [bool] -and !$direct.ProbeSucceeded) -and
                       ($direct.Transport -ceq 'Direct') -and
                       ($direct.MethodId -eq 2) -and
                       ($direct.Elevated -is [bool] -and !$direct.Elevated) -and
                       ($direct.OpenResult -eq 5)
    if (!$expectedFailure) {
        $detail = ConvertTo-Json -Compress -Depth 4 -InputObject $direct
        throw "Unexpected initial direct ACPI-WMI result (expected non-elevated WmiOpenBlock error 5): $detail"
    }
    [ordered]@{
        checked = $true
        probe_succeeded = $false
        transport = $direct.Transport
        method_id = $direct.MethodId
        elevated = $direct.Elevated
        open_result = $direct.OpenResult
        error = $direct.Error
        elapsed_ms = $elapsed
    }
}

function Initialize-PModeHostAudit {
    $fixed = Get-PModeFixedAudit
    $directCheck = Invoke-PModeDirectInitialCheck
    $script:PModeFixedAudit = $fixed
    $script:PModeDirectChecked = $true
    [ordered]@{
        ok = $true
        fixed = $fixed
        boot = $fixed.boot
        direct_probe_check = $directCheck
        residual_risk = 'Fixed task/file/DACL/boot audit runs at host startup and shutdown; transient modification and restoration during the run is not detected.'
    }
}

function Assert-PModeShutdownAudit {
    if ($null -eq $script:PModeFixedAudit -or !$script:PModeDirectChecked) {
        throw 'PModeProbe shutdown audit requested without completed startup audit'
    }
    $current = Get-PModeFixedAudit
    $start = $script:PModeFixedAudit
    $mismatches = New-Object System.Collections.ArrayList
    if ($current.task_path -ine $start.task_path) { $null = $mismatches.Add('task_path') }
    if ($current.caller -cne $start.caller -or $current.caller_sid -cne $start.caller_sid) { $null = $mismatches.Add('caller') }
    if ($current.runner_ace -cne $start.runner_ace) { $null = $mismatches.Add('runner_ace') }
    if ($current.task_user -ine $start.task_user) { $null = $mismatches.Add('task_user') }
    if ($current.logon_type -ne $start.logon_type) { $null = $mismatches.Add('logon_type') }
    if ($current.run_level -ne $start.run_level) { $null = $mismatches.Add('run_level') }
    if ($current.multiple_instances -ne $start.multiple_instances) { $null = $mismatches.Add('multiple_instances') }
    if ($current.task_action.path -ine $start.task_action.path -or $current.task_action.arguments -cne $start.task_action.arguments) {
        $null = $mismatches.Add('task_action')
    }
    foreach ($key in @($reader, $library)) {
        if ($current.protected_pins[$key] -cne $start.protected_pins[$key]) {
            $null = $mismatches.Add("protected_pin:$key")
        }
    }
    if ($current.boot.record -ne $start.boot.record -or $current.boot.filetime -cne $start.boot.filetime) {
        $null = $mismatches.Add('boot_identity')
    }
    if ($mismatches.Count -gt 0) {
        throw ("PModeProbe shutdown audit mismatch: " + ($mismatches -join ', '))
    }
    [ordered]@{
        ok = $true
        matched_startup = $true
        audited_utc = $current.audited_utc
        boot = $current.boot
        task = $current.task
        runner_ace = $current.runner_ace
        protected_pins = $current.protected_pins
    }
}

function Get-PModeDynamicPreCheck {
    if ($null -eq $script:PModeFixedAudit -or !$script:PModeDirectChecked) {
        throw 'PModeProbe dynamic observation requires completed startup fixed audit and initial direct check'
    }
    $before = Get-TaskState
    if ($before.state -ne 3 -or $before.instances -ne 0) {
        throw "PModeProbe task not Ready/idle before sample: state=$($before.state) instances=$($before.instances)"
    }
    $oldFile = Get-CheckedFile $statePath 8192
    [ordered]@{
        task = $before
        state_before = $oldFile.LastWriteTimeUtc.ToString('o')
        state_before_size = $oldFile.Length
    }
}

function Read-PModeTaskObservation {
    param(
        [ValidateRange(500, 7500)][int]$TaskTimeoutMs = 2500
    )
    $pre = Get-PModeDynamicPreCheck
    $boundaryWaitMs = 0.0
    $effectiveTimeoutMs = $TaskTimeoutMs
    $lastRunLocal = [DateTime]::Parse($pre.task.last_run)
    $nextSecondLocal = $lastRunLocal.AddSeconds(1)
    $nowLocal = [DateTime]::Now
    if ($nowLocal -ge $lastRunLocal -and $nowLocal -lt $nextSecondLocal) {
        $remainingMs = ($nextSecondLocal - $nowLocal).TotalMilliseconds
        $sleepMs = [int][Math]::Ceiling($remainingMs) + 20
        $effectiveTimeoutMs = $TaskTimeoutMs - $sleepMs
        if ($effectiveTimeoutMs -lt 500) {
            throw "Insufficient P-MODE timeout budget (${TaskTimeoutMs}ms) for second-boundary wait (${sleepMs}ms)"
        }
        $boundaryWatch = [Diagnostics.Stopwatch]::StartNew()
        Start-Sleep -Milliseconds $sleepMs
        while ([DateTime]::Now -lt $nextSecondLocal -and $boundaryWatch.ElapsedMilliseconds -lt ($sleepMs + 100)) {
            Start-Sleep -Milliseconds 10
        }
        $boundaryWatch.Stop()
        $boundaryWaitMs = $boundaryWatch.Elapsed.TotalMilliseconds
        $effectiveTimeoutMs = $TaskTimeoutMs - [int][Math]::Ceiling($boundaryWaitMs)
        if ($effectiveTimeoutMs -lt 500) {
            throw "Insufficient P-MODE timeout budget (${TaskTimeoutMs}ms) after second-boundary wait ($([int][Math]::Ceiling($boundaryWaitMs))ms)"
        }
        $pre = Get-PModeDynamicPreCheck
    }
    $global:R10BR2Trace = [ordered]@{}
    $utcStart = [DateTimeOffset]::UtcNow
    $qpcStart = [Diagnostics.Stopwatch]::GetTimestamp()
    $mode = Get-Evox2PModeMetadata -ScheduledTaskOnly -TaskTimeoutMs $effectiveTimeoutMs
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
    $elapsed = ($qpcEnd - $qpcStart) * 1000.0 / $frequency
    $captureOk = $false
    $writeOk = $false
    $directSkipped = $trace.Contains('direct_skipped') -and ($trace.direct_skipped -eq $true)
    if ($mode.ProbeSucceeded -and $trace.Contains('fresh_file')) {
        $captured = [DateTimeOffset]::ParseExact($mode.CapturedAt, 'o', [Globalization.CultureInfo]::InvariantCulture)
        $requested = [DateTimeOffset]::Parse($trace.request_utc)
        $captureOk = $captured -ge $requested -and $captured -le $utcEnd
        $writeOk = $file.LastWriteTimeUtc.ToString('o') -ceq $trace.accepted_write_utc -and
                   $file.LastWriteTimeUtc -gt [DateTimeOffset]::Parse($pre.state_before).UtcDateTime -and
                   $file.LastWriteTimeUtc -ge $captured.UtcDateTime -and $file.LastWriteTimeUtc -le $utcEnd.UtcDateTime
    }
    $ok = $directSkipped -and
          $mode.ProbeSucceeded -and $mode.Transport -ceq 'ScheduledTask' -and $mode.MethodId -eq 2 -and
          ($mode.Elevated -is [bool] -and $mode.Elevated) -and $mode.Mode -ceq 'Performance' -and $mode.RawValue -eq 1 -and
          $mode.OpenResult -eq 0 -and $mode.ExecuteResult -eq 0 -and $mode.CloseResult -eq 0 -and
          $captureOk -and $writeOk -and [Math]::Abs(($utcEnd - $utcStart).TotalMilliseconds - $elapsed) -le 100 -and
          $after.state -eq 3 -and $after.instances -eq 0 -and $after.last_result -eq 0 -and
          [DateTime]::Parse($after.last_run) -gt [DateTime]::Parse($pre.task.last_run)
    [ordered]@{
        ok=[bool]$ok; direct_skipped=[bool]$directSkipped; timings=$trace; mode=$mode; total_ms=$elapsed
        utc_start=$utcStart.ToString('o'); utc_end=$utcEnd.ToString('o')
        qpc_start=$qpcStart; qpc_end=$qpcEnd; frequency=$frequency
        task_before=$pre.task; task_after=$after; task_ready_ms=$postWait.Elapsed.TotalMilliseconds
        state_before=$pre.state_before; state_after=$file.LastWriteTimeUtc.ToString('o')
        capture_ok=$captureOk; write_ok=$writeOk; boundary_wait_ms=$boundaryWaitMs
    }
}
