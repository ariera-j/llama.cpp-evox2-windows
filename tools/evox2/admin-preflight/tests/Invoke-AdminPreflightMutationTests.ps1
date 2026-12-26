#requires -Version 5.1
<#
.SYNOPSIS
    Windows PowerShell 5.1 isolated mutation test runner for Invoke-Evox2AdminPreflight.ps1 (Phase 1 A4).
.DESCRIPTION
    Addresses A2-FIND-02, A3-FIND-02, and A3-FIND-03:
      1. Loads expected direct test IDs (28) and mutation IDs (11) from fixtures\test_registry.json.
      2. Verifies unmodified baseline passes ALL 28 direct tests (exit 0, FAIL=0, all expected IDs PASS).
      3. Mutates ONLY an isolated temp copy after verifying exact anchor match count == 1 (0 or >=2 -> INVALID_MUTATION).
      4. Verifies original production script SHA-256 is unchanged afterward.
      5. Classifies every mutation strictly into:
         KILLED | SURVIVED | INVALID_MUTATION | HARNESS_ERROR | BASELINE_FAILED | NOT_EXECUTED.
#>
[CmdletBinding()]
param(
    [string]$TargetScriptPath = (Join-Path (Split-Path -Parent $PSScriptRoot) 'Invoke-Evox2AdminPreflight.ps1'),
    [string]$HarnessPath = (Join-Path $PSScriptRoot 'Invoke-AdminPreflightOfflineTests.ps1'),
    [string]$FixturePath = (Join-Path $PSScriptRoot 'fixtures\offline_scenarios.json'),
    [string]$TestRegistryPath = (Join-Path $PSScriptRoot 'fixtures\test_registry.json')
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)

function Get-LocalSha256 {
    param([Parameter(Mandatory = $true)][string]$Path)
    $raw = [System.IO.File]::ReadAllBytes($Path)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        return ([BitConverter]::ToString($sha.ComputeHash($raw)) -replace '-', '').ToLowerInvariant()
    } finally {
        $sha.Dispose()
    }
}

function Get-SubstringMatchCount {
    param(
        [Parameter(Mandatory = $true)][string]$Text,
        [Parameter(Mandatory = $true)][string]$Pattern
    )
    if ([string]::IsNullOrEmpty($Pattern)) { return 0 }
    $count = 0
    $idx = 0
    while ($true) {
        $found = $Text.IndexOf($Pattern, $idx, [System.StringComparison]::Ordinal)
        if ($found -lt 0) { break }
        $count++
        $idx = $found + $Pattern.Length
    }
    return $count
}

function Evaluate-MutationRunOutput {
    param(
        [Parameter(Mandatory = $true)][int]$ExitCode,
        [Parameter(Mandatory = $true)][AllowEmptyCollection()][string[]]$OutputLines,
        [Parameter(Mandatory = $true)][int]$BaselineTotal,
        [Parameter(Mandatory = $true)][string[]]$ExpectedFailingIds
    )
    $astPass = $false
    $astFail = $false
    $failedIds = New-Object System.Collections.Generic.List[string]
    $summaryFound = $false
    $tot = 0; $passCnt = 0; $failCnt = 0

    foreach ($line in $OutputLines) {
        if ($line -match '^\[PASS\]\s+PS51-AST-01:') { $astPass = $true }
        if ($line -match '^\[FAIL\]\s+PS51-AST-01:') { $astFail = $true }
        if ($line -match '^\[FAIL\]\s+([A-Za-z0-9_-]+):') { $failedIds.Add($Matches[1]) }
        if ($line -match '^PS51_DIRECT_TESTS_TOTAL=(\d+)\s+PASS=(\d+)\s+FAIL=(\d+)\s*$') {
            $summaryFound = $true
            $tot = [int]$Matches[1]
            $passCnt = [int]$Matches[2]
            $failCnt = [int]$Matches[3]
        }
    }

    if ($astFail) {
        return [ordered]@{ classification = 'INVALID_MUTATION'; reason = 'syntax_error_PS51-AST-01_failed' }
    }
    if (-not $summaryFound -or (-not $astPass)) {
        return [ordered]@{ classification = 'HARNESS_ERROR'; reason = 'missing_summary_or_PS51-AST-01_line' }
    }
    if ($tot -ne $BaselineTotal -or ($passCnt + $failCnt) -ne $tot) {
        return [ordered]@{ classification = 'HARNESS_ERROR'; reason = ("count_mismatch(tot={0},expected={1},pass={2},fail={3})" -f $tot, $BaselineTotal, $passCnt, $failCnt) }
    }
    if ($ExitCode -eq 0 -or $failCnt -eq 0) {
        return [ordered]@{ classification = 'SURVIVED'; reason = 'all_tests_passed_despite_mutation' }
    }
    $matchedExpected = @()
    foreach ($eid in $ExpectedFailingIds) {
        if ($failedIds.Contains($eid)) { $matchedExpected += $eid }
    }
    if ($matchedExpected.Count -eq 0) {
        return [ordered]@{ classification = 'SURVIVED'; reason = ("expected_tests_did_not_fail(expected={0},actual={1})" -f ($ExpectedFailingIds -join ','), ($failedIds -join ',')) }
    }
    return [ordered]@{ classification = 'KILLED'; reason = ("expected_failed=" + ($matchedExpected -join ',')) }
}

$registry = ConvertFrom-Json -InputObject ([System.IO.File]::ReadAllText($TestRegistryPath, [System.Text.Encoding]::UTF8))
$expectedDirectIds = @($registry.direct_test_ids | ForEach-Object { [string]$_ })
$expectedDirectCount = $expectedDirectIds.Count
$expectedMutationIds = @($registry.mutations | ForEach-Object { [string]$_.id })

$origShaBefore = Get-LocalSha256 -Path $TargetScriptPath
$origBytes = [System.IO.File]::ReadAllBytes($TargetScriptPath)
$origText = [System.Text.Encoding]::UTF8.GetString($origBytes)
$nl = if ($origText.Contains("`r`n")) { "`r`n" } else { "`n" }
$psExe = Join-Path $PSHOME 'powershell.exe'

# Step 1: Mandatory unmodified baseline check against exact expected direct test ID set (28)
$baseOut = @(& $psExe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File $HarnessPath -TargetScriptPath $TargetScriptPath -FixturePath $FixturePath -TestRegistryPath $TestRegistryPath 2>&1 | ForEach-Object { [string]$_ })
$baseRc = $LASTEXITCODE
$baseSummary = $null
$baseAstPass = $false
$basePassedIds = New-Object System.Collections.Generic.HashSet[string]
foreach ($ln in $baseOut) {
    if ($ln -match '^\[PASS\]\s+([A-Za-z0-9_-]+):') { [void]$basePassedIds.Add($Matches[1]) }
    if ($ln -match '^\[PASS\]\s+PS51-AST-01:') { $baseAstPass = $true }
    if ($ln -match '^PS51_DIRECT_TESTS_TOTAL=(\d+)\s+PASS=(\d+)\s+FAIL=(\d+)\s*$') {
        $baseSummary = [ordered]@{ total = [int]$Matches[1]; pass = [int]$Matches[2]; fail = [int]$Matches[3] }
    }
}
$missingBaseIds = @($expectedDirectIds | Where-Object { -not $basePassedIds.Contains($_) })
if ($baseRc -ne 0 -or (-not $baseAstPass) -or ($null -eq $baseSummary) -or $baseSummary.fail -ne 0 -or $baseSummary.pass -ne $baseSummary.total -or $baseSummary.total -ne $expectedDirectCount -or $missingBaseIds.Count -gt 0) {
    Write-Output ("[BASELINE_FAILED] Unmodified baseline failed (exit={0}, ast_pass={1}, total={2}, expected={3}, missing={4})" -f $baseRc, $baseAstPass, $(if ($baseSummary) { $baseSummary.total } else { -1 }), $expectedDirectCount, ($missingBaseIds -join ','))
    Write-Output "PS51_MUTATION_SUMMARY: BASELINE_FAILED=1 KILLED=0 SURVIVED=0 INVALID_MUTATION=0 HARNESS_ERROR=0"
    exit 1
}
$baselineTotal = $baseSummary.total
Write-Output ("[BASELINE_PASS] Unmodified baseline passed ({0}/{1}, exit=0)" -f $baselineTotal, $expectedDirectCount)

$mutations = @(
    [ordered]@{
        id = 'MUT-01'; target = 'Resolve-OverallStatus'; expected = @('PS51-STATUS-02', 'PS51-STATUS-04', 'PS51-STATUS-07'); expected_matches = 1
        find = "if (`$incompleteReasons.Count -gt 0) {"
        replace = "return [ordered]@{ overall_status = 'CLEAR_SNAPSHOT'; exit_code = 0; incomplete_reasons = @(); attention_reasons = @() }; if (`$incompleteReasons.Count -gt 0) {"
    },
    [ordered]@{
        id = 'MUT-02'; target = 'Test-DirectoryAclObject'; expected = @('PS51-ACL-01', 'PS51-ACL-02'); expected_matches = 1
        find = "        [ValidateSet('strict_target', 'ancestor_delete_guard')][string]`$Mode = 'strict_target'`n    )`n    if (`$Mode -eq 'strict_target') {"
        replace = "        [ValidateSet('strict_target', 'ancestor_delete_guard')][string]`$Mode = 'strict_target'`n    )`n    return [ordered]@{ valid = `$true; reason = 'ok'; owner_sid = `$OwnerSid; unsafe_entries = @() }`n    if (`$Mode -eq 'strict_target') {"
    },
    [ordered]@{
        id = 'MUT-03'; target = 'Test-ScriptPathFormat'; expected = @('PS51-PATH-02'); expected_matches = 1
        find = "return [ordered]@{ valid = `$false; reason = 'agent_writable_automation_path_forbidden'; full_path = `$fullPath }"
        replace = "return [ordered]@{ valid = `$true; full_path = `$fullPath }"
    },
    [ordered]@{
        id = 'MUT-04'; target = 'Parse-W32TmStatusOutput'; expected = @('PS51-W32TM-01', 'PS51-W32TM-02'); expected_matches = 1
        find = "if ([string]::IsNullOrWhiteSpace(`$source)) {"
        replace = "return [ordered]@{ leap_indicator = '0'; source = 'fake'; stratum = '4'; last_sync_time = 'now'; last_sync_time_parsed = `$false; last_sync_utc = `$null; last_sync_age_hours = `$null; poll_interval = '10'; last_sync_err = '0'; sync_state = 'synchronized'; parse_status = 'ok' }; if ([string]::IsNullOrWhiteSpace(`$source)) {"
    },
    [ordered]@{
        id = 'MUT-05'; target = 'Test-IsNoMatchingEventsError'; expected = @('PS51-EVENT-01'); expected_matches = 1
        find = "if (`$fqid -like 'NoMatchingEventsFound*') {"
        replace = "return `$true; if (`$fqid -like 'NoMatchingEventsFound*') {"
    },
    [ordered]@{
        id = 'MUT-06'; target = 'Evaluate-DeliveryOptimizationItems'; expected = @('PS51-DO-01'); expected_matches = 1
        find = "if (`$PerfSnapStatus -ne 'ok') {"
        replace = "`$doStatus = 'ok_zero'; if (`$false) {"
    },
    [ordered]@{
        id = 'MUT-07'; target = 'Evaluate-TargetPidIdentity'; expected = @('PS51-PID-01'); expected_matches = 1
        find = "`$pidStatus = 'identity_incomplete'"
        replace = "`$pidStatus = 'ok_present'"
    },
    [ordered]@{
        id = 'MUT-08'; target = 'ConvertTo-BoundedPreflightJson'; expected = @('PS51-JSON-01'); expected_matches = 1
        find = "overall_status     = 'INCOMPLETE_OUTPUT_LIMIT'"
        replace = "overall_status     = 'CLEAR_SNAPSHOT'"
    },
    [ordered]@{
        id = 'MUT-09'; target = 'Evaluate-TimeoutAndResidual'; expected = @('PS51-TIMEOUT-01'); expected_matches = 1
        find = "residual_process_suspected = `$residual"
        replace = "residual_process_suspected = `$false"
    },
    [ordered]@{
        id = 'MUT-10'; target = 'Decode-W32TmOutputBytes'; expected = @('PS51-W32TM-01'); expected_matches = 1
        find = "return [ordered]@{ valid = `$false; text = ''; encoding_name = 'binary_nul'; reason = 'nul_byte_detected' }"
        replace = "return [ordered]@{ valid = `$true; text = 'Source: time.windows.com'; encoding_name = 'fake'; reason = 'ok' }"
    },
    [ordered]@{
        id = 'MUT-11'; target = 'Test-SystemBuiltinCommandSource'; expected = @('PS51-CMD-01'); expected_matches = 1
        find = "return [ordered]@{ available = `$false; reason = 'command_not_found' }"
        replace = "return [ordered]@{ available = `$true; command = `$null; qualified_name = `$qualified }"
    }
)

$tempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("evox2-a4-mut-" + ([Guid]::NewGuid().ToString('N').Substring(0, 8)))
New-Item -ItemType Directory -Path $tempDir -ErrorAction Stop | Out-Null
$counts = [ordered]@{ KILLED = 0; SURVIVED = 0; INVALID_MUTATION = 0; HARNESS_ERROR = 0 }
$executedMutIds = New-Object System.Collections.Generic.List[string]

try {
    foreach ($m in $mutations) {
        $executedMutIds.Add($m.id)
        $findResolved = $m.find.Replace("`n", $nl)
        $replaceResolved = $m.replace.Replace("`n", $nl)
        $matchCount = Get-SubstringMatchCount -Text $origText -Pattern $findResolved
        if ($matchCount -ne $m.expected_matches) {
            $counts['INVALID_MUTATION']++
            Write-Output ("[INVALID_MUTATION] {0} ({1}): anchor_match_count_mismatch(expected={2},actual={3})" -f $m.id, $m.target, $m.expected_matches, $matchCount)
            continue
        }
        $badExpected = @($m.expected | Where-Object { $expectedDirectIds -notcontains $_ })
        if ($badExpected.Count -gt 0) {
            $counts['HARNESS_ERROR']++
            Write-Output ("[HARNESS_ERROR] {0} ({1}): unknown_expected_test_ids=({2})" -f $m.id, $m.target, ($badExpected -join ','))
            continue
        }
        $mutText = $origText.Replace($findResolved, $replaceResolved)
        if ($mutText -ceq $origText) {
            $counts['INVALID_MUTATION']++
            Write-Output ("[INVALID_MUTATION] {0} ({1}): replacement produced identical text" -f $m.id, $m.target)
            continue
        }
        $mutPath = Join-Path $tempDir ("{0}.ps1" -f $m.id)
        [System.IO.File]::WriteAllText($mutPath, $mutText, (New-Object System.Text.UTF8Encoding($true)))
        $outLines = @(& $psExe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File $HarnessPath -TargetScriptPath $mutPath -FixturePath $FixturePath -TestRegistryPath $TestRegistryPath 2>&1 | ForEach-Object { [string]$_ })
        $rc = $LASTEXITCODE
        $verdict = Evaluate-MutationRunOutput -ExitCode $rc -OutputLines $outLines -BaselineTotal $baselineTotal -ExpectedFailingIds $m.expected
        $counts[$verdict.classification]++
        Write-Output ("[{0}] {1} ({2}): {3} (exit={4})" -f $verdict.classification, $m.id, $m.target, $verdict.reason, $rc)
    }
} finally {
    if (Test-Path -LiteralPath $tempDir) {
        Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}

$origShaAfter = Get-LocalSha256 -Path $TargetScriptPath
if ($origShaAfter -cne $origShaBefore) {
    Write-Output "[HARNESS_ERROR] Original production script SHA-256 changed during mutation run!"
    exit 1
}

$missingMut = @($expectedMutationIds | Where-Object { $executedMutIds -notcontains $_ })
if ($missingMut.Count -gt 0 -or $executedMutIds.Count -ne $expectedMutationIds.Count) {
    Write-Output ("[HARNESS_ERROR] Mutation ID set mismatch (executed={0}, expected={1}, missing={2})" -f $executedMutIds.Count, $expectedMutationIds.Count, ($missingMut -join ','))
    exit 1
}

Write-Output ("PS51_MUTATION_TOTAL={0} KILLED={1} SURVIVED={2} INVALID_MUTATION={3} HARNESS_ERROR={4}" -f $mutations.Count, $counts['KILLED'], $counts['SURVIVED'], $counts['INVALID_MUTATION'], $counts['HARNESS_ERROR'])
if ($counts['SURVIVED'] -gt 0 -or $counts['INVALID_MUTATION'] -gt 0 -or $counts['HARNESS_ERROR'] -gt 0) { exit 1 }
exit 0
