#requires -Version 5.1
[CmdletBinding()]
param(
    [ValidateSet('Plan','Run','Resume')][string]$Mode='Plan',
    [Parameter(Mandatory=$true)][string[]]$Cases,
    [ValidateRange(1,50)][int]$MaxRuns=20,
    [switch]$AllowDuplicateCases,
    [ValidatePattern('\A(?:0|[1-9][0-9]{0,3})\z')][string]$PauseSeconds='0',
    [string]$TargetLuid, [string]$ExpectedBootFileTime,
    [long]$ReviewedSystem, [long]$ReviewedApplication,
    [switch]$OperatorReady, [switch]$ExclusiveSessionConfirmed,
    [string]$ApprovedSequenceHash,
    [string]$BatchId, [switch]$ApproveResume, [switch]$ConfirmReviewedCursorAdvance,
    [ValidateLength(1,256)][string]$AdvanceReason
)
$ErrorActionPreference = 'Stop'
$launcher = Join-Path $PSScriptRoot 'Invoke-Attended.ps1'
$runs = Join-Path $PSScriptRoot 'runs'
$root = Join-Path $PSScriptRoot 'batches'
$active = Join-Path $root 'active'
$definition = Join-Path $PSScriptRoot 'ATTENDED-RUNS.json'
$utf = [Text.UTF8Encoding]::new($false,$true)
$engine = Join-Path $PSHOME 'powershell.exe'

function Require($condition,[string]$reason) {
    if ($condition -isnot [bool] -or !$condition) { throw $reason }
}
function Digest($path) {
    return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
}
function Read-ObjectFile($path) {
    $file = Get-Item -Force -LiteralPath $path
    Require (!$file.PSIsContainer -and !($file.Attributes -band [IO.FileAttributes]::ReparsePoint) -and
        $file.Length -gt 0 -and $file.Length -le 2MB) "Invalid file: $path"
    $raw = $utf.GetString([IO.File]::ReadAllBytes($path)).TrimStart([char]0xfeff)
    Require ($raw.TrimStart().StartsWith('{') -and $raw.TrimEnd().EndsWith('}')) 'Expected object'
    # The producer emits plain JSON keys. Reject ambiguous fields even when
    # ConvertFrom-Json would silently keep only the last value.
    $frames = [Collections.Stack]::new()
    foreach ($match in [regex]::Matches($raw,'"(?:[^"\\]|\\.)*"\s*:|"(?:[^"\\]|\\.)*"|[{}]')) {
        $token = $match.Value
        if ($token -eq '{') { $frames.Push(@{}) }
        elseif ($token -eq '}') { $null = $frames.Pop() }
        elseif ($token.EndsWith(':')) {
            $key = $token.Substring(1,$token.LastIndexOf('"')-1)
            $frame = $frames.Peek()
            Require (!$key.Contains('\') -and !$frame.ContainsKey($key)) 'Ambiguous JSON key'
            $frame[$key] = $true
        }
    }
    $value = ConvertFrom-Json -InputObject $raw
    Require ($value -is [pscustomobject]) 'Invalid object'
    return $value
}
function Publish-File($path,$value) {
    $tmp = "$path.tmp.$([guid]::NewGuid().ToString('N'))"
    $bytes = $utf.GetBytes((ConvertTo-Json -InputObject $value -Depth 16))
    $stream = [IO.File]::Open($tmp,'CreateNew','Write','None')
    try {
        $stream.Write($bytes,0,$bytes.Length)
        $stream.Flush($true)
    } finally { $stream.Dispose() }
    if ([IO.File]::Exists($path)) { [IO.File]::Replace($tmp,$path,"$path.bak") }
    else { [IO.File]::Move($tmp,$path) }
}
function Check-Session {
    Require ($env:OS -eq 'Windows_NT' -and [Environment]::Is64BitProcess -and
        $PSVersionTable.PSVersion.Major -eq 5 -and $env:USERNAME -eq 'ai' -and
        !$env:SSH_CONNECTION -and (Get-Process -Id $PID).SessionId -gt 0) 'Attended ai desktop required'
}
function Check-Assets {
    foreach ($name in $pins.Keys) {
        $file = Get-Item -LiteralPath (Join-Path $PSScriptRoot $name)
        Require (!($file.Attributes -band [IO.FileAttributes]::ReparsePoint) -and
            (Digest $file.FullName) -eq $pins[$name]) "Asset changed: $name"
    }
}
function Acquire($name) {
    $lock = [Threading.Mutex]::new($false,$name)
    try {
        if (!$lock.WaitOne(0)) { throw "Busy: $name" }
        return $lock
    } catch [Threading.AbandonedMutexException] {
        $lock.ReleaseMutex()
        $lock.Dispose()
        throw "ABANDONED $name"
    } catch {
        $lock.Dispose()
        throw
    }
}
function Probe-Child {
    $probe = Acquire 'Local\Evox2-D5C-2A'
    $probe.ReleaseMutex()
    $probe.Dispose()
}
function Natural($number) {
    return (($number -is [long] -or $number -is [int]) -and $number -ge 0)
}
function Check-Cursor($previous,$next,[bool]$equal) {
    foreach ($key in 'System','Application') {
        Require ((Natural $next.$key) -and $next.$key -gt 0 -and
            $next.$key -ge $previous.$key -and (!$equal -or $next.$key -eq $previous.$key)) "Invalid cursor $key"
    }
}
function Check-Result($r,$cell,$cursor,$directory) {
    Require ($r.status -ceq 'OPERATOR_REVIEW_REQUIRED' -and $r.case -ceq $cell.case -and $r.case -is [string] -and
        $r.status -is [string] -and $r.run_id -is [string] -and $r.directory -is [string] -and
        $r.planned_run_id -ceq $cell.run_id -and $r.run_id -cmatch ('\A'+[regex]::Escape($cell.run_id.Substring(0,$cell.run_id.Length-3))+'[0-9]{3}\z') -and $r.run_id -ceq $directory.Name -and
        $r.attempt -ceq $r.run_id -and $r.directory -ceq $directory.FullName -and
        $r.wall_seconds -eq $cell.wall_seconds) 'Result identity or status'
    foreach ($key in 'error','stop_reason','stop_detail','cleanup_or_collection_error','ram_detail_error',
        'resource_cleanup_error','adlx_cleanup_error','adlx_forced_cleanup','resource_forced_cleanup') {
        Require (!$r.$key) "Unsafe $key"
    }
    foreach ($key in 'released','child_exit_verified','job_query_ok','adlx_exited','resource_exited',
        'resource_samples_verified','adlx_target_exit_verified','ram_detail_target_exit_verified','event_clean') {
        Require ($r.$key -is [bool] -and $r.$key) "Missing proof: $key"
    }
    Require ((Natural $r.wall_seconds) -and (Natural $r.ram_detail.Monitor.TargetId) -and
        $r.child_creation_filetime -is [string] -and $r.child_creation_filetime -cmatch '\A[1-9][0-9]{0,18}\z' -and
        $r.ram_detail.Monitor.TargetStartUtc -and $r.finished_utc) 'Target lifecycle'
    $ram = $r.ram_detail
    $receipt = $r.resource_completion.receipt
    foreach ($n in @($r.child_exit,$r.adlx_exit,$r.resource_exit,$r.ram_detail_exit_state.exit_code,
        $ram.NativeMissing,$ram.Monitor.ProcessFailures,$r.event_unqualified_count,$receipt.child_exit)) {
        Require ((Natural $n) -and $n -eq 0) 'Nonzero or missing counter'
    }
    Require ($r.residual_pids -is [array] -and !$r.residual_pids.Count -and
        $r.ram_detail_exit_state.exit_code_ok -is [bool] -and $r.ram_detail_exit_state.exit_code_ok -and
        $r.resource_completion.ok -is [bool] -and $r.resource_completion.ok -and
        $receipt.run_id -ceq $r.run_id -and (Natural $r.child_pid) -and $r.child_pid -gt 0 -and
        $r.child_pid -eq $receipt.child_pid -and $ram.Monitor.TargetId -eq $r.child_pid -and
        $receipt.child_creation_filetime -is [string] -and $receipt.child_creation_filetime -ceq $r.child_creation_filetime -and $r.child_creation_filetime -and
        (Natural $receipt.child_pid) -and (Natural $ram.Monitor.TargetId) -and $receipt.child_path -ieq $cell.executable -and (Natural $receipt.samples_written) -and
        $receipt.samples_written -gt 0 -and (Natural $r.adlx_samples) -and $r.adlx_samples -gt 0) 'Process evidence'
    Require ($ram.Status -ceq 'Complete' -and $ram.Monitor.StopReason -ceq 'PostWindowComplete' -and
        $ram.SystemRecovery -ceq 'WithinTolerance' -and $ram.GpuRecovery.Status -ceq 'WithinTolerance' -and
        $r.pmode_after.ProbeSucceeded -is [bool] -and $r.pmode_after.ProbeSucceeded -and
        $r.pmode_after.Mode -ceq 'Performance') 'Recovery or mode'
    foreach ($key in 'ram','commit') {
        Require ((Natural $r.finished_memory.$key) -and $r.finished_memory.$key -ge 16GB) "Floor $key"
    }
    $before = $r.wddm_before
    $after = $r.wddm_after
    foreach ($snapshot in $before,$after) {
        Require ($snapshot.ok -is [bool] -and $snapshot.ok -and $snapshot.instance_name -is [string] -and $snapshot.luid -ieq $TargetLuid -and
            $snapshot.instance_name -imatch ('^'+[regex]::Escape($TargetLuid)+'_phys_[0-9]+$') -and
            $snapshot.instance_name -ceq $before.instance_name) 'Adapter'
    }
    foreach ($key in 'dedicated_bytes','shared_bytes') {
        Require ((Natural $before.$key) -and (Natural $after.$key) -and
            $after.$key - $before.$key -le 4GB) 'WDDM growth'
    }
    Require ([string]$r.boot_before.boot_time_filetime -ceq $ExpectedBootFileTime -and
        [string]$r.boot_after.boot_time_filetime -ceq $ExpectedBootFileTime -and (Natural $r.boot_before.boot_record_id) -and (Natural $r.boot_after.boot_record_id) -and $r.boot_before.boot_record_id -gt 0 -and
        $r.boot_before.boot_record_id -eq $r.boot_after.boot_record_id) 'Boot'
    Require ((Natural $ram.Monitor.NativeFailures) -and $ram.Monitor.NativeFailures -eq 0 -and
        (Natural $receipt.samples_written) -and !$r.resource_completion.error) 'Collection failure'
    $metrics = $r.cli_metrics
    $pos = [array]::IndexOf(@($cell.arguments),'-c')
    Require ($pos -ge 0 -and (Natural $metrics.ActualContext) -and $metrics.ActualContext -eq [int]$cell.arguments[($pos+1)] -and
        ($cell.case -notin 'b03-off','b03-on' -or ((Natural $metrics.GeneratedTokens) -and $metrics.GeneratedTokens -eq 256)) -and
        ($null -eq $cell.expected_prompt -or ((Natural $metrics.PromptTokens) -and $metrics.PromptTokens -eq $cell.expected_prompt))) 'CLI metrics'
    Check-Cursor $cursor $r.event_cursor_reviewed $true
    Check-Cursor $cursor $r.event_cursor_effective_preflight $false
    Check-Cursor $r.event_cursor_effective_preflight $r.event_cursor_effective_before_release $false
    Check-Cursor $r.event_cursor_effective_before_release $r.event_cursor_effective_after $false
    Check-Cursor $r.event_cursor_effective_after $r.event_observed_after $true
    Check-Cursor $r.event_cursor_effective_before_release $r.event_observed_before $true
    $pre = $r.event_cursor_effective_preflight
    $release = $r.event_cursor_effective_before_release
    foreach ($phase in 'preflight','pre_release') {
        $tries = $r.("event_${phase}_attempts")
        $benign = $r.("event_${phase}_benign_count")
        $prior = if ($phase -eq 'preflight') { $cursor } else { $pre }
        $end = if ($phase -eq 'preflight') { $pre } else { $release }
        Require ((Natural $tries) -and $tries -ge 1 -and $tries -le 3 -and
            (Natural $benign) -and $benign -le 128 * $tries -and $prior.System -eq $end.System -and
            $end.Application - $prior.Application -eq $benign) "Event phase $phase"
    }
    $count = $r.event_raw_count
    Require ((Natural $count) -and $count -le 128 -and (Natural $r.event_benign_auto_classified_count) -and
        $count -eq $r.event_benign_auto_classified_count -and
        (($count -eq 0 -and $r.event_clean_mode -ceq 'zero_delta') -or
        ($count -gt 0 -and $r.event_clean_mode -cin 'benign_known_only','benign_security_spp_only'))) 'Event mode'
    foreach ($key in 'System','Application') {
        $delta = $r.event_cursor_effective_after.$key - $r.event_cursor_effective_before_release.$key
        Require ($delta -le $count -and ($key -ne 'System' -or !$delta)) 'Event delta'
    }
    Require ($r.event_cursor_effective_after.Application - $r.event_cursor_effective_before_release.Application -eq $count) 'Application count'
}

function Save-State {
    Publish-File $statePath $state
}
function Get-RunNames {
    if (Test-Path -LiteralPath $runs) {
        $folder = Get-Item -LiteralPath $runs -Force
        Require ($folder.PSIsContainer -and !($folder.Attributes -band [IO.FileAttributes]::ReparsePoint)) 'Unsafe runs'
        Get-ChildItem -LiteralPath $runs -Force | ForEach-Object { $_.Name }
    }
}
function Select-NewRun($prefix,$old) {
    $items = @(Get-RunNames)
    $new = @($items | Where-Object { $_ -cnotin $old })
    $removed = @($old | Where-Object { $_ -cnotin $items })
    Require ($new.Count -eq 1 -and !$removed.Count) "Directory delta $($new.Count)"
    $stem = $prefix.Substring(0,$prefix.Length-3)
    for ($i=[int]$prefix.Substring($stem.Length); $i -le 999; $i++) {
        $candidate = $stem + $i.ToString('000')
        if ($candidate -notin $old) { break }
    }
    Require ($new[0] -ceq $candidate) 'Run sequence'
    $entry = Get-Item -LiteralPath (Join-Path $runs $candidate) -Force
    Require ($entry.PSIsContainer -and !($entry.Attributes -band [IO.FileAttributes]::ReparsePoint)) 'Unsafe run'
    return $entry
}
function Inspect-Evidence($slot,$cell,$cursor,$directory) {
    $path = Join-Path $directory.FullName 'result.json'
    if (!$slot.path) { $slot.path = $path }
    $hash = Digest $path
    $result = Read-ObjectFile $path
    Require ((Digest $path) -eq $hash) 'Unstable result'
    if ($slot.sha256) {
        Require ($slot.sha256 -ceq $hash -and $slot.path -ceq $path -and $slot.exit_code -eq 0) 'Evidence changed'
    } else {
        $slot.sha256 = $hash
        $slot.child_status = [string]$result.status
        $slot.stop_reason = [string]$result.stop_reason
    }
    Require ($slot.exit_code -eq 0 -and $null -ne $slot.exit_code) 'Launcher exit'
    Check-Result $result $cell $cursor $directory
    Require ((Digest $slot.stdout) -eq $slot.stdout_sha256 -and (Digest $slot.stderr) -eq $slot.stderr_sha256) 'Log drift'
    return $result.event_cursor_effective_after
}
function Check-Resume {
    Require ($ApproveResume -and $state.schema -eq 1 -and $state.id -ceq $BatchId -and
        $state.status -ceq 'ABORTED_OPERATOR' -and $state.slots -is [array] -and
        $state.slots.Count -eq $Cases.Count -and $state.identity -ceq $identity -and
        $state.history -is [array] -and $state.history.Count -gt 0) 'Resume denied'
    Require ((Digest $statePath) -ceq [IO.File]::ReadAllText((Join-Path $dir 'paused.sha256'))) 'State changed'
    $cursor = $state.history[0].cursor
    Check-Cursor $cursor $cursor $true
    $historyIndex = 0
    $seen = @()
    for ($i=0; $i -lt $Cases.Count; $i++) {
        $slot = $state.slots[$i]
        Require ($slot.case -ceq $Cases[$i] -and $slot.index -eq $i) 'Slot order'
        while ($historyIndex -lt $state.history.Count -and $state.history[$historyIndex].index -eq $i) {
            $item = $state.history[$historyIndex]
            Check-Cursor $cursor $item.cursor (!$item.advance)
            $cursor = $item.cursor
            $historyIndex++
        }
        if ($i -ge $state.next) {
            Require ($slot.state -ceq 'PENDING' -and !$slot.path -and !$slot.launcher_pid) 'Uncertain slot'
            continue
        }
        Require ($slot.state -ceq 'OPERATOR_REVIEW_REQUIRED' -and $slot.sha256 -and
            $slot.run_id -cmatch '\A[a-z0-9-]+-[0-9]{3}\z' -and $slot.run_id -notin $seen) 'Unverified prefix'
        $seen += $slot.run_id
        $directory = Get-Item -LiteralPath (Join-Path $runs $slot.run_id)
        Require (!($directory.Attributes -band [IO.FileAttributes]::ReparsePoint)) 'Reparse point'
        $cursor = Inspect-Evidence $slot $plan[$i] $cursor $directory
        Check-Cursor $cursor $slot.after $true
    }
    Require ($historyIndex -eq $state.history.Count -and (Natural $state.next) -and $state.next -lt $Cases.Count) 'Resume index'
    Check-Cursor $cursor $state.cursor $true
    Check-Cursor $cursor $reviewed (!$ConfirmReviewedCursorAdvance)
    if ($ConfirmReviewedCursorAdvance) {
        Require (![string]::IsNullOrWhiteSpace($AdvanceReason) -and
            ($reviewed.System -gt $cursor.System -or $reviewed.Application -gt $cursor.Application)) 'Advance requires review reason and movement'
    }
}
function Stop-Requested {
    return ($state.stop_seen -or (Test-Path -LiteralPath (Join-Path $dir 'stop')))
}
function Invoke-Slot($slot,$cell) {
    $old = @(Get-RunNames)
    $slot.state = 'DISPATCHING'
    $slot.started = [datetime]::UtcNow.ToString('o')
    $slot.stdout = Join-Path $dir "$($slot.index).out"
    $slot.stderr = Join-Path $dir "$($slot.index).err"
    $cursor = $state.cursor
    $params = @('-NoLogo','-NoProfile','-NonInteractive','-File',('"'+$launcher+'"'),
        '-Mode','Run','-Case',$slot.case,'-TargetLuid',$TargetLuid,'-ExpectedBootFileTime',$ExpectedBootFileTime,
        '-ReviewedSystem',$cursor.System,'-ReviewedApplication',$cursor.Application,'-OperatorReady')
    Save-State
    Check-Session
    Check-Assets
    Probe-Child
    if (Stop-Requested) {
        $slot.state = 'PENDING'
        return
    }
    $token = [guid]::NewGuid().ToString('N')
    $params += @('-DispatchToken',$token,'-SupervisorId',$PID,'-ParentBatchId',$BatchId,
        '-SlotIndex',$slot.index,'-ApprovedSequenceHash',$ApprovedSequenceHash,'-ExclusiveSessionConfirmed')
    Assert-A1Release $PSScriptRoot $Cases 'Batch' $ApprovedSequenceHash
    $pipe = New-A1Pipe $token
    try {
        if (Stop-Requested) {
            $slot.state = 'PENDING'
            return
        }
        $process = Start-Process -FilePath $engine -ArgumentList $params -PassThru -RedirectStandardOutput $slot.stdout -RedirectStandardError $slot.stderr
        $null = $process.Handle
        $slot.launcher_pid = $process.Id
        $slot.process_state = 'UNKNOWN'
        Save-State
        $binding = Get-A1Binding ([Diagnostics.Process]::GetCurrentProcess()) $process $token $BatchId $slot.index $slot.case $ExpectedBootFileTime $TargetLuid $cursor.System $cursor.Application $ApprovedSequenceHash
        Publish-File (Join-Path $dir "$($slot.index).owner.json") ([ordered]@{
            parent=(Get-A1Identity ([Diagnostics.Process]::GetCurrentProcess()))
            child=(Get-A1Identity $process); image=$process.MainModule.FileName; binding=$binding
            slot=$slot.index; case=$slot.case; batch=$BatchId; approval=$ApprovedSequenceHash
        })
        if (Stop-Requested) { throw 'STOP during dispatch' }
        Grant-A1Child $pipe $process $binding
    } finally { $pipe.Dispose() }
    try {
        $limit = ([int]$cell.wall_seconds + 300) * 1000
        $timer = [Diagnostics.Stopwatch]::StartNew()
        do {
            if ($process.WaitForExit(500)) { break }
            if (!$state.stop_seen) {
                try { $state.stop_seen = Stop-Requested }
                catch { $state.stop_seen = $true }
            }
            Require ($timer.ElapsedMilliseconds -lt $limit) 'Launcher timeout, M-19 required'
        } while ($true)
        $slot.exit_code = $process.ExitCode
        $slot.process_state = 'LAUNCHER_EXITED'
    } finally { $process.Dispose() }
    $slot.stdout_sha256 = Digest $slot.stdout
    $slot.stderr_sha256 = Digest $slot.stderr
    $directory = Select-NewRun $cell.run_id $old
    $slot.run_id = $directory.Name
    $next = Inspect-Evidence $slot $cell $cursor $directory
    Require (Select-String -LiteralPath $slot.stdout -SimpleMatch "Run directory: $($directory.FullName)" -Quiet) 'stdout identity'
    $slot.after = $next
    $slot.finished = [datetime]::UtcNow.ToString('o')
    $slot.state = 'OPERATOR_REVIEW_REQUIRED'
    $state.cursor = $next
    $state.next++
}
function Invoke-Sequence {
    while ($state.next -lt $Cases.Count) {
        $slot = $state.slots[$state.next]
        if ($state.next -gt 0) {
            for ($left=[int]$PauseSeconds; $left -gt 0; $left--) {
                if (Stop-Requested) { break }
                Start-Sleep -Seconds 1
            }
        }
        if (Stop-Requested) { return 'ABORTED_OPERATOR' }
        Invoke-Slot $slot $plan[$state.next]
        if ($slot.state -eq 'PENDING') { return 'ABORTED_OPERATOR' }
        Save-State
    }
    return 'COMPLETED_REVIEW_REQUIRED'
}
function Start-Batch {
    Check-Session
    Check-Assets
    Probe-Child
    if ($Mode -eq 'Run') {
        Require (!(Test-Path -LiteralPath $active)) 'Unresolved batch'
        $null = [IO.Directory]::CreateDirectory($root)
        $script:BatchId = [guid]::NewGuid().ToString('N')
    }
    $dir = Join-Path $root $BatchId
    $statePath = Join-Path $dir 'batch-state.json'
    $pauseHash = Join-Path $dir 'paused.sha256'
    $reviewed = [ordered]@{System=$ReviewedSystem; Application=$ReviewedApplication}
    if ($Mode -eq 'Resume') {
        Require ([IO.File]::ReadAllText($active) -ceq $BatchId -and !(Test-Path -LiteralPath (Join-Path $dir 'stop')) -and
            !(Get-ChildItem -LiteralPath $dir -Force -Filter '*.tmp.*')) 'Pending files or wrong owner'
        $state = Read-ObjectFile $statePath
        Check-Resume
        Confirm-A1Resume $owner $BatchId
    } else {
        $null = New-Item -ItemType Directory -Path $dir
        $stream = [IO.File]::Open($active,'CreateNew','Write','None')
        try {
            $stream.Write($utf.GetBytes($BatchId),0,32)
            $stream.Flush($true)
        } finally { $stream.Dispose() }
        $slots = for ($index=0; $index -lt $Cases.Count; $index++) {
            [ordered]@{index=$index; case=$Cases[$index]; state='PENDING'; launcher_pid=$null
                started=$null; finished=$null; process_state=$null; exit_code=$null; stdout=$null; stderr=$null; stdout_sha256=$null; stderr_sha256=$null
                path=$null; sha256=$null; run_id=$null; after=$null; child_status=$null; stop_reason=$null}
        }
        $state = [ordered]@{schema=1; id=$BatchId; identity=$identity; slots=@($slots); history=@(); next=0
            status='RUNNING'; cursor=$reviewed; halt_info=$null; stop_seen=$false}
        Publish-File (Join-Path $dir 'batch-plan.json') $plan
    }
    Write-Host "Batch $dir"
    $state.stop_seen = $false
    $state.history += @([ordered]@{utc=[datetime]::UtcNow.ToString('o'); index=$state.next
        from=$state.cursor; cursor=$reviewed; advance=[bool]$ConfirmReviewedCursorAdvance; reason=$AdvanceReason})
    $state.cursor = $reviewed
    $state.status = 'RUNNING'
    Save-State
    try {
        $state.status = Invoke-Sequence
    } catch {
        $state.status = 'HALTED_HOLD'
        $state.halt_info = @{index=$state.next; reason=$_.Exception.Message; recovery='M-19'}
        if ($state.next -lt $Cases.Count) { $state.slots[$state.next].state = 'HOLD' }
        [Console]::Error.WriteLine($_.Exception.Message)
    }
    Save-State
    Publish-File (Join-Path $dir 'batch-summary.json') $state
    $state.slots | Select-Object index,case,state,run_id,exit_code,stop_reason,path,sha256 |
        Export-Csv -LiteralPath (Join-Path $dir 'batch-summary.tsv') -Delimiter ([char]9) -NoTypeInformation -Encoding UTF8
    Write-Host $state.status
    if ($state.status -eq 'ABORTED_OPERATOR') {
        [IO.File]::WriteAllText($pauseHash,(Digest $statePath),$utf)
        return 3
    }
    if ($state.status -eq 'HALTED_HOLD') { return 2 }
    [IO.File]::Delete($active)
    return 0
}

$owner = $null
$code = 1
try {
    Require ($Cases.Count -gt 0 -and $Cases.Count -le $MaxRuns -and [int]$PauseSeconds -le 3600) 'Plan bounds'
    $pins = [ordered]@{
        'Invoke-Attended.ps1'='d947c053070f5e40ec869187a54f32523f6cbaf6cd19a124e19f20041f355882'
        'ATTENDED-RUNS.json'='ccd099337e5a30f1083b013bb72b5ae21bef2a8037dc9ccce8e3689c43a16857'
        'Test-AttendedInputs.ps1'='eb97b108eae11a6d8f29f3700bf4ace9ea4e44cd231d159c478404e726f32fad'
        'Read-PpEventDelta.ps1'='a2d3d3c9594cccdd04362bf75885da88699b22eff9344c0b20415205bba99a1f'
        'Evox2.AttendedGate.ps1'='85baf48d129553162aede3c60511686cb690f419edc405a924f6fa7d57d22b2b'
        'APPROVED-SEQUENCE.json'='aebe1455df41408e15327acb49c0603133a265be2ef4efe541b9ebbd2f0d1bf9'
        'Invoke-AttendedBatch.ps1'=(Digest $PSCommandPath)
    }
    Check-Assets
    $definitions = Read-ObjectFile $definition
    $seenCases = @()
    $plan = @(foreach ($label in $Cases) {
        Require ($label -cmatch '\A[a-z0-9-]+\z' -and ($AllowDuplicateCases -or $label -notin $seenCases)) 'Invalid or duplicate case'
        $seenCases += $label
        $cell = $definitions.PSObject.Properties[$label].Value
        Require ($cell -and $cell.run_id -cmatch '\A[a-z0-9-]+-[0-9]{3}\z' -and
            (Natural $cell.wall_seconds) -and $cell.wall_seconds -gt 0 -and $cell.wall_seconds -le 86400) 'Unknown case or limits'
        if (!$cell.case) { $cell | Add-Member -NotePropertyName case -NotePropertyValue $label }
        $cell
    })
    if ($Mode -eq 'Plan') {
        $plan | Select-Object case,run_id,preparation_status,hold_reason,wall_seconds
        exit 0
    }
    Require ($OperatorReady -and $ExclusiveSessionConfirmed -and $TargetLuid -cmatch '\Aluid_0x[0-9a-f]{8}_0x[0-9a-f]{8}\z' -and
        $ExpectedBootFileTime -cmatch '\A[1-9][0-9]{0,17}\z' -and $ReviewedSystem -gt 0 -and $ReviewedApplication -gt 0 -and
        !($plan | Where-Object { $_.preparation_status -cne 'READY' })) 'Approval, identity or READY missing'
    Require (!$AdvanceReason -or $ConfirmReviewedCursorAdvance) 'Unexpected advance reason'
    Require (($Mode -eq 'Resume' -and $BatchId -cmatch '\A[a-f0-9]{32}\z' -and $ApproveResume) -or
        ($Mode -eq 'Run' -and !$BatchId -and !$ApproveResume -and !$ConfirmReviewedCursorAdvance)) 'Mode conflict'
    $identity = ConvertTo-Json -Compress -Depth 5 -InputObject ([ordered]@{
        approval=$ApprovedSequenceHash; assets=$pins; boot=$ExpectedBootFileTime; luid=$TargetLuid; cases=$Cases; pause=$PauseSeconds
        duplicates=[bool]$AllowDuplicateCases; maximum=$MaxRuns
    })
    . (Join-Path $PSScriptRoot 'Evox2.AttendedGate.ps1')
    Assert-A1Release $PSScriptRoot $Cases 'Batch' $ApprovedSequenceHash
    $resumeKey = if ($Mode -eq 'Resume') { $BatchId } else { '' }
    $owner = Open-A1Owner 'Batch' (Get-A1Digest $identity) $resumeKey
    $resultCode = Start-Batch
    Require ($resultCode -is [int] -and $resultCode -in 0,2,3) 'Unknown batch outcome'
    $code = $resultCode
} catch {
    if ($_.Exception.Message -like 'ABANDONED*') { $code = 2 }
    [Console]::Error.WriteLine("BLOCKED $($_.Exception.Message) $($_.ScriptStackTrace)")
} finally {
    if ($owner) {
        $outcome = switch ($code) {
            0 { 'COMPLETED_REVIEW_REQUIRED' }
            3 { 'ABORTED_OPERATOR' }
            default { 'HOLD' }
        }
        Close-A1Owner $owner $outcome $BatchId
    }
}
exit $code
