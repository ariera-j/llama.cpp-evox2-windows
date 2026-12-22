#requires -Version 5.1
[CmdletBinding()]
param(
    [ValidateRange(1, 10)][int]$Top = 10,
    [ValidateRange(256, 16384)][int]$MaxOutputBytes = 16384,
    [ValidateRange(1, 2147483647)][int]$TargetPid,
    [ValidateRange(1, 2650467743999999999)][long]$TargetCreationFileTime,
    [ValidateLength(1, 512)][string]$TargetImagePath
)

function Read-ProcessIdentity {
    param($Process, [long]$SnapshotStart, [bool]$IncludePath)
    $processId = $Process.Id
    try {
        $birth = $Process.StartTime.ToUniversalTime().ToFileTimeUtc()
        if ($birth -le 0 -or $birth -gt $SnapshotStart) {
            return @{ state = 'identity_changed' }
        }
        $image = $null
        if ($IncludePath) {
            $image = $Process.MainModule.FileName
        }
        # Reopen by PID after the optional path query, without using cached StartTime.
        $current = [Diagnostics.Process]::GetProcessById($processId)
        try {
            if ($current.StartTime.ToUniversalTime().ToFileTimeUtc() -ne $birth) {
                return @{ state = 'identity_changed' }
            }
        } finally {
            $current.Dispose()
        }
        if ($IncludePath -and ([string]::IsNullOrEmpty($image) -or $image.Length -gt 512)) {
            return @{ state = 'path_unavailable_or_over_limit'; creation_filetime = [string]$birth }
        }
        return @{ state = 'observed'; creation_filetime = [string]$birth; path = $image }
    } catch {
        return @{ state = Get-ProcessReadFailure $processId }
    }
}

function Get-ProcessReadFailure {
    param([int]$ProcessId)
    try {
        $current = [Diagnostics.Process]::GetProcessById($ProcessId)
        $current.Dispose()
        return 'unavailable'
    } catch {
        if ($_.Exception.GetBaseException() -is [ArgumentException]) {
            return 'exited_during_capture'
        }
        return 'unavailable'
    }
}

function Read-InvestigationProcesses {
    $snapshotStart = [DateTime]::UtcNow.ToFileTimeUtc()
    # Use cached counters from one non-CIM enumeration. Refreshing each row re-queries process info.
    $processes = [Diagnostics.Process]::GetProcesses()
    try {
        if ($processes.Count -gt 4096) { throw 'process_scan_limit' }
        foreach ($process in $processes) {
            if ($process.Id -eq 0) { continue } # Idle has no process memory or creation time.
            $row = @{ pid = $process.Id; state = 'observed'; source = $process; snapshot_start = $snapshotStart }
            try {
                $name = $process.ProcessName
                if (!$name -or $name.Length -gt 128) {
                    throw 'Process name unavailable or over limit.'
                }
                $row.name = $name
                $workingSet = $process.WorkingSet64
                $privateBytes = $process.PrivateMemorySize64
                if ($null -eq $workingSet -or $null -eq $privateBytes -or $workingSet -lt 0 -or $privateBytes -lt 0) {
                    throw 'Process memory unavailable.'
                }
                $row.working_set_bytes = $workingSet
                $row.private_bytes = $privateBytes
            } catch {
                $row.state = Get-ProcessReadFailure $process.Id
            }
            $row
        }
    } catch {
        foreach ($process in $processes) { $process.Dispose() }
        throw
    }
}

function Get-InvestigationSnapshot {
    param(
        [int]$Top,
        [int]$TargetPid,
        [long]$TargetCreationFileTime,
        [string]$TargetImagePath,
        [scriptblock]$ReadMemory,
        [scriptblock]$ReadProcesses = { Read-InvestigationProcesses },
        [scriptblock]$ReadIdentity = { param($Row, $WithPath) Read-ProcessIdentity $Row.source $Row.snapshot_start $WithPath }
    )
    $result = [ordered]@{ schema = 2; status = 'HOLD'; complete = $false
        utc = [DateTime]::UtcNow.ToString('o'); memory_observation = 'incomplete'
        memory_state = 'unavailable'; memory = $null; process_state = 'unavailable'
        exits_during_capture = 0; unavailable_processes = 0
        identity_exits_during_capture = 0; identity_unavailable_processes = 0
        ranked_processes = 0; top_per_metric = $Top; working_set = @(); private_bytes = @()
        candidate_state = 'incomplete'; candidate_count = 0; candidate_list_limited = $false
        candidates = @(); target = $null }
    try {
        $mem = & $ReadMemory
        if ($null -eq $mem.Available -or $null -eq $mem.Commit -or $null -eq $mem.CommitLimit -or
            $mem.Available -lt 0 -or $mem.Commit -lt 0 -or $mem.CommitLimit -le 0 -or $mem.Commit -gt $mem.CommitLimit) {
            throw 'Invalid RAM or commit counters.'
        }
        $result.memory = @{ available_bytes = [long]$mem.Available; commit_bytes = [long]$mem.Commit
            commit_limit_bytes = [long]$mem.CommitLimit; commit_headroom_bytes = [long]($mem.CommitLimit - $mem.Commit) }
        $result.memory_state = 'observed'
    } catch {
        $result.memory_state = 'unavailable'
    }

    $rows = @()
    try {
        $rows = @(& $ReadProcesses)
        if ($rows.Count -gt 4096) { throw 'process_scan_limit' }
        if (!$rows.Count) { throw 'Process enumeration returned no rows.' }
        $good = @($rows | Where-Object { $_.state -eq 'observed' })
        $result.ranked_processes = $good.Count
        $result.exits_during_capture = @($rows | Where-Object { $_.state -eq 'exited_during_capture' }).Count
        $result.unavailable_processes = $rows.Count - $good.Count - $result.exits_during_capture
        $result.process_state = 'observed'
        $ranks = @{
            working_set = @($good | Sort-Object -Property @{ Expression = { $_.working_set_bytes }; Descending = $true }, { $_.pid } | Select-Object -First $Top)
            private_bytes = @($good | Sort-Object -Property @{ Expression = { $_.private_bytes }; Descending = $true }, { $_.pid } | Select-Object -First $Top)
        }
        $candidates = @($rows | Where-Object {
            $_.pid -ne $PID -and $_.name -match '^(powershell(_ise)?|pwsh|cmd|python[0-9.]*w?|py|evox2-adlx-gpu-monitor|f1-host.*)$'
        } | Sort-Object -Property { $_.pid })
        $result.candidate_count = $candidates.Count
        $ranks.candidates = @($candidates | Select-Object -First 10)
        $result.candidate_list_limited = $candidates.Count -gt 10

        $selected = @{}
        foreach ($bucket in 'working_set', 'private_bytes', 'candidates') {
            $result[$bucket] = @(foreach ($row in $ranks[$bucket]) {
                if (!$selected.ContainsKey($row.pid)) {
                    $identity = & $ReadIdentity $row ($TargetPid -eq $row.pid)
                    if ($identity.state -eq 'exited_during_capture') { $result.identity_exits_during_capture++ }
                    elseif ($identity.state -ne 'observed') { $result.identity_unavailable_processes++ }
                    $selected[$row.pid] = @{ pid = $row.pid; name = [string]$row.name
                        working_set_bytes = $row.working_set_bytes; private_bytes = $row.private_bytes
                        identity_state = [string]$identity.state; creation_filetime = $identity.creation_filetime }
                    if ($identity.path) { $selected[$row.pid].path = [string]$identity.path }
                }
                $selected[$row.pid]
            })
        }

        if (!$result.candidate_list_limited -and !@($rows | Where-Object { !$_.name }).Count) {
            if (!$result.candidate_count) { $result.candidate_state = 'none' }
            elseif (@($result.candidates | Where-Object { $_.identity_state -ne 'observed' }).Count) {
                $result.candidate_state = 'identity_unavailable'
            } else { $result.candidate_state = 'review_required' }
        }

        if ($TargetPid) {
            $result.target = @{ pid = $TargetPid; state = 'not_observed' }
            $targetRow = $rows | Where-Object { $_.pid -eq $TargetPid }
            if ($targetRow) {
                $evidence = $selected[$TargetPid]
                if (!$evidence) {
                    $identity = & $ReadIdentity $targetRow $true
                    if ($identity.state -eq 'exited_during_capture') { $result.identity_exits_during_capture++ }
                    elseif ($identity.state -ne 'observed') { $result.identity_unavailable_processes++ }
                    $evidence = @{ pid = $TargetPid; identity_state = $identity.state
                        creation_filetime = $identity.creation_filetime; path = $identity.path }
                }
                $result.target.evidence = $evidence
                $result.target.state = 'identity_unknown'
                if ($evidence.identity_state -eq 'exited_during_capture') {
                    $result.target.state = 'exited_during_capture'
                } elseif ($TargetCreationFileTime -and $TargetImagePath -and $evidence.identity_state -eq 'observed') {
                    $result.target.state = 'identity_mismatch'
                    if ([string]$TargetCreationFileTime -ceq $evidence.creation_filetime -and $TargetImagePath -ieq $evidence.path) {
                        $result.target.state = 'still_present'
                    }
                }
            }
        }
    } catch {
        $result.process_state = 'unavailable'
        if ($_.Exception.Message -ceq 'process_scan_limit') { $result.process_state = 'scan_count_limit' }
        $result.candidate_state = 'incomplete'
        if ($TargetPid) { $result.target = @{ pid = $TargetPid; state = 'identity_unknown' } }
    } finally {
        foreach ($row in $rows) {
            if ($row.source) { $row.source.Dispose() }
        }
    }

    if ($result.memory_state -eq 'observed' -and $result.process_state -eq 'observed' -and
        !$result.unavailable_processes -and !$result.exits_during_capture) {
        $result.memory_observation = 'complete'
    }
    $result.complete = $result.memory_observation -eq 'complete' -and $result.candidate_state -ne 'incomplete' -and
        !$result.identity_unavailable_processes -and !$result.identity_exits_during_capture -and
        $result.target.state -ne 'identity_unknown'
    if ($result.memory_observation -eq 'complete' -and $result.candidate_state -eq 'none' -and !$TargetPid) {
        $result.status = 'observed'
    }
    $result
}

function ConvertTo-BoundedInvestigationOutput {
    param($Result, [int]$MaxBytes)
    $encoding = New-Object System.Text.UTF8Encoding($false)
    $line = (ConvertTo-Json -InputObject $Result -Depth 5 -Compress) + "`n"
    $exceeded = $encoding.GetByteCount($line) -gt $MaxBytes
    if ($exceeded) {
        $line = '{"schema":2,"status":"HOLD","complete":false,"memory_observation":"incomplete","candidate_state":"incomplete","reason":"output_byte_limit"}' + "`n"
    }
    @{ bytes = $encoding.GetBytes($line); exceeded = $exceeded }
}

if ($MyInvocation.InvocationName -ne '.') {
    $ErrorActionPreference = 'Stop'
    $memoryModule = Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) 'benchmark/Evox2.Memory.psm1'
    $result = Get-InvestigationSnapshot -Top $Top -TargetPid $TargetPid -TargetCreationFileTime $TargetCreationFileTime -TargetImagePath $TargetImagePath -ReadMemory {
        Import-Module $memoryModule -ErrorAction Stop
        Get-Evox2SystemMemory
    }
    $output = ConvertTo-BoundedInvestigationOutput $result $MaxOutputBytes
    $bytes = $output.bytes
    [Console]::OpenStandardOutput().Write($bytes, 0, $bytes.Length)
    if ($result.status -eq 'HOLD' -or $output.exceeded) { exit 2 }
    exit 0
}
