#requires -Version 5.1
$ErrorActionPreference = 'Stop'
. (Join-Path (Split-Path $PSScriptRoot -Parent) 'Read-Evox2InvestigationState.ps1')

function Assert-Case($Condition, [string]$Name) {
    if (!$Condition) { throw "FAIL $Name" }
    Write-Output "PASS $Name"
}

function New-Row([int]$ProcessId, [string]$Name, [long]$WorkingSet, [long]$Private) {
    @{ pid = $ProcessId; name = $Name; working_set_bytes = $WorkingSet
        private_bytes = $Private; state = 'observed' }
}

function Measure-Fixture($Rows, [int]$Target = 0, [long]$Birth = 0, [string]$Path = '',
                         [scriptblock]$Memory = $memoryReader, [scriptblock]$Identity = $identityReader) {
    $readRows = { $Rows }.GetNewClosure()
    Get-InvestigationSnapshot -Top 10 -TargetPid $Target -TargetCreationFileTime $Birth -TargetImagePath $Path -ReadMemory $Memory -ReadProcesses $readRows -ReadIdentity $Identity
}

$memoryReader = { @{ Available = 25GB; Commit = 20GB; CommitLimit = 140GB } }
$identityReader = {
    param($Row, $WithPath)
    @{ state = 'observed'; creation_filetime = '134427370000000000'
        path = $(if ($WithPath) { 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe' }) }
}
$birth = 134427370000000000
$path = 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe'
$small = Measure-Fixture @(New-Row 41111 'app' 5MB 1MB)
$packet = ConvertTo-BoundedInvestigationOutput $small 16384
$decoded = [Text.Encoding]::UTF8.GetString($packet.bytes) | ConvertFrom-Json
Assert-Case ($decoded.schema -eq 2 -and $decoded.status -eq 'observed' -and $decoded.memory_observation -eq 'complete' -and $decoded.candidate_state -eq 'none' -and $decoded.complete -and $decoded.memory.commit_headroom_bytes -eq 120GB -and
    $decoded.working_set[0].creation_filetime -ceq "$birth" -and !$packet.exceeded) 'small primitive JSON'

$many = @(1..12 | ForEach-Object { New-Row (30000 + $_) 'app' ($_ * 1MB) ((13 - $_) * 1MB) })
$ranked = Measure-Fixture $many
Assert-Case ($ranked.ranked_processes -eq 12 -and $ranked.working_set.Count -eq 10 -and $ranked.private_bytes.Count -eq 10 -and
    $ranked.working_set[0].pid -eq 30012 -and $ranked.private_bytes[0].pid -eq 30001 -and $ranked.complete) 'independent top-ten counts and order'
$ties = Measure-Fixture @((New-Row 40002 'app' 2MB 3MB), (New-Row 40001 'app' 2MB 3MB))
Assert-Case ($ties.working_set[0].pid -eq 40001 -and $ties.private_bytes[0].pid -eq 40001) 'PID breaks ties in both rankings'
foreach ($row in $many) { $row.name = 'powershell' }
$limited = Measure-Fixture $many
Assert-Case ($limited.candidates.Count -eq 10 -and $limited.candidates[0].pid -eq 30001 -and $limited.candidate_count -eq 12 -and
    $limited.candidate_list_limited -and !$limited.complete -and $limited.candidate_state -eq 'incomplete' -and $limited.memory_observation -eq 'complete' -and $limited.status -eq 'HOLD') 'candidate omission is explicit'

$multi = [ordered]@{ schema = 2; name = ([string][char]0x754c) * 128 }
$full = ConvertTo-BoundedInvestigationOutput $multi 16384
$exact = ConvertTo-BoundedInvestigationOutput $multi $full.bytes.Length
$capped = ConvertTo-BoundedInvestigationOutput $multi ($full.bytes.Length - 1)
$cut = [Text.Encoding]::UTF8.GetString($capped.bytes) | ConvertFrom-Json
Assert-Case (!$exact.exceeded -and $capped.exceeded -and $capped.bytes.Length -le 256 -and
    $cut.schema -eq 2 -and $cut.reason -eq 'output_byte_limit' -and $cut.memory_observation -eq 'incomplete' -and $cut.candidate_state -eq 'incomplete' -and !$cut.complete -and $cut.status -eq 'HOLD') 'UTF-8 bytes including newline, exact and excess'

$known = New-Row 7448 'powershell' 30514052710 46433647110
$badRam = Measure-Fixture @($known) -Memory { throw 'simulated RAM failure' }
Assert-Case ($badRam.memory_state -eq 'unavailable' -and $null -eq $badRam.memory -and $badRam.status -eq 'HOLD') 'RAM read failure'
$badCommit = Measure-Fixture @($known) -Memory { @{ Available = 1; Commit = 10; CommitLimit = 9 } }
Assert-Case (!$badCommit.complete -and $null -eq $badCommit.memory) 'invalid commit counters'
$badList = Get-InvestigationSnapshot -Top 10 -ReadMemory $memoryReader -ReadProcesses { throw 'simulated enumeration failure' }
Assert-Case ($badList.process_state -eq 'unavailable' -and $badList.memory_observation -eq 'incomplete' -and $badList.status -eq 'HOLD') 'process enumeration failure'
$overScan = Get-InvestigationSnapshot -Top 10 -ReadMemory $memoryReader -ReadProcesses { throw 'process_scan_limit' }
Assert-Case ($overScan.process_state -eq 'scan_count_limit' -and !$overScan.complete) 'process scan cap reason'
$ordinary = Measure-Fixture @(New-Row 50002 'app' 7MB 5MB) -Identity { @{ state = 'unavailable' } }
Assert-Case ($ordinary.unavailable_processes -eq 0 -and $ordinary.identity_unavailable_processes -eq 1 -and
    $ordinary.memory_observation -eq 'complete' -and $ordinary.status -eq 'observed' -and
    $ordinary.working_set[0].identity_state -eq 'unavailable') 'ordinary identity loss preserves complete memory'
$badRead = Measure-Fixture @($known) -Identity { @{ state = 'unavailable' } }
Assert-Case ($badRead.identity_unavailable_processes -eq 1 -and $badRead.identity_exits_during_capture -eq 0 -and !$badRead.complete -and
    $badRead.memory_observation -eq 'complete' -and $badRead.candidate_state -eq 'identity_unavailable' -and
    $badRead.candidates[0].pid -eq 7448 -and $badRead.status -eq 'HOLD') 'candidate identity loss holds with complete memory'
$missingMetrics = @{ pid = 7448; name = 'powershell'; state = 'unavailable' }
$badMetrics = Measure-Fixture @($missingMetrics)
Assert-Case ($badMetrics.unavailable_processes -eq 1 -and $badMetrics.memory_observation -eq 'incomplete' -and
    $badMetrics.candidate_count -eq 1 -and $null -eq $badMetrics.candidates[0].private_bytes -and
    $badMetrics.status -eq 'HOLD') 'memory failure holds and preserves the named candidate'
$missingName = Measure-Fixture @(@{ pid = 7448; state = 'unavailable' })
Assert-Case ($missingName.candidate_state -eq 'incomplete' -and $missingName.status -eq 'HOLD') 'unknown process name prevents candidate clearance'
$exitRace = Measure-Fixture @($known) -Identity { @{ state = 'exited_during_capture' } }
Assert-Case ($exitRace.identity_exits_during_capture -eq 1 -and $exitRace.identity_unavailable_processes -eq 0 -and
    $exitRace.exits_during_capture -eq 0 -and $exitRace.memory_observation -eq 'complete' -and
    $exitRace.status -eq 'HOLD') 'identity exit race preserves memory and does not clear candidate'
$counterRace = Measure-Fixture @(@{ pid = 50002; state = 'exited_during_capture' })
Assert-Case ($counterRace.exits_during_capture -eq 1 -and $counterRace.unavailable_processes -eq 0 -and
    $counterRace.memory_observation -eq 'incomplete' -and $counterRace.status -eq 'HOLD') 'counter exit race leaves memory incomplete'
$high = Measure-Fixture (@($known) + @(New-Row 51001 'app' 6MB 7MB))
Assert-Case ($high.working_set[0].pid -eq 7448 -and $high.private_bytes[0].private_bytes -eq 46433647110 -and
    $high.status -eq 'HOLD' -and $high.candidate_state -eq 'review_required' -and $high.memory_observation -eq 'complete') 'large counters without memory allocation or a new memory threshold'

$residual = Measure-Fixture @($known) 7448 $birth $path
Assert-Case ($residual.target.state -eq 'still_present' -and $residual.status -eq 'HOLD') 'timeout with residual'
$absent = Measure-Fixture @(New-Row 50001 'app' 4MB 2MB) 7448 $birth $path
Assert-Case ($absent.target.state -eq 'not_observed' -and $absent.status -eq 'HOLD') 'timeout with target absent, review still required'
$reused = Measure-Fixture @($known) 7448 ($birth - 1) $path
Assert-Case ($reused.target.state -eq 'identity_mismatch' -and $reused.status -eq 'HOLD') 'PID reuse'
$wrongPath = Measure-Fixture @($known) 7448 $birth 'C:\other\powershell.exe'
Assert-Case ($wrongPath.target.state -eq 'identity_mismatch') 'path mismatch'
$unknown = Measure-Fixture @($known) 7448 $birth $path -Identity { @{ state = 'path_unavailable_or_over_limit' } }
Assert-Case ($unknown.target.state -eq 'identity_unknown' -and $unknown.status -eq 'HOLD') 'unavailable identity remains HOLD'
$unrecorded = Measure-Fixture @($known) 7448
Assert-Case ($unrecorded.target.state -eq 'identity_unknown' -and $unrecorded.target.evidence.path -ieq $path -and
    $unrecorded.status -eq 'HOLD') 'identity capture does not resolve unrecorded target'

$targetRace = Measure-Fixture @($known) 7448 $birth $path -Identity { @{ state = 'exited_during_capture' } }
Assert-Case ($targetRace.target.state -eq 'exited_during_capture' -and $targetRace.status -eq 'HOLD' -and
    $targetRace.identity_exits_during_capture -eq 1) 'target exit race is distinct from target absent'
