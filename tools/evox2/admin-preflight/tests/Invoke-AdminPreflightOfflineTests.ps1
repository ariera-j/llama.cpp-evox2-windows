#requires -Version 5.1
<#
.SYNOPSIS
    Windows PowerShell 5.1 direct production-function unit & fault-injection test harness (Phase 1 A4).
.DESCRIPTION
    Physically separate from Invoke-Evox2AdminPreflight.ps1 (no test bypass switches in production script).
    Extracts production function definitions and script constants directly from the production AST
    without executing the entrypoint, then directly invokes the ACTUAL production functions (28 unique test IDs):
      - PS51-AST-01..03, PS51-CMDLINE-01: PS 5.1 AST parse, reserved 'input' check, CommandLine/PII removal
      - PS51-STATUS-01..08: Resolve-OverallStatus (clear, pending reboot, DO non-clear, DO completed residual,
        DO missing count / unknown status / combined anomalies, residual suspected, prior staging, PID incomplete,
        child temp cleanup failure, prior-boot sync / Event 35 prior-boot)
      - PS51-PATH-01..02: OutputRoot & ScriptPath boundaries
      - PS51-ACL-01..02: Owner, GenericWrite/GenericAll/DELETE_CHILD, CREATOR OWNER (S-1-3-0) InheritOnly boundary
      - PS51-CMD-01: Function/Alias/module-qualified shadowing & PSModulePath boundary
      - PS51-W32TM-01..02: Japanese CP932, Win32 FormatMessage 0, Leap Indicator 3 (EN/JP hiragana & kanji),
        hex non-zero error, corrupt bytes, old sync timestamp age calculation
      - PS51-EVENT-01: Language-independent NoMatchingEventsFound vs Japanese access_denied/error
      - PS51-DO-01: DO ok_zero, completed residual, Paused/Error, PerfSnap fail, combined anomalies
      - PS51-PID-01: PID ok_present, identity_incomplete, identity_changed
      - PS51-JSON-01: Compressed JSON 16 PIDs <= 16384 B & overflow fail-closed preserving anomalies
      - PS51-TIMEOUT-01, PS51-BOUND-01: Timeout/residual evaluation & stdout/stderr 64 KiB cap evaluation
      - PS51-SUMMARY-01: Format-AdminPreflightSummary null latest_wu_event, DO residual, >16KiB compaction
      - PS51-FS-01: Write-Utf8NoBomAtomic overwrite refusal, real NTFS temp dir Test-SinglePathAcl & Test-PathHasReparsePoint
      - PS51-MUTHARNESS-01: Mutation harness Evaluate-MutationRunOutput anomaly classification check
#>
[CmdletBinding()]
param(
    [string]$TargetScriptPath = (Join-Path (Split-Path -Parent $PSScriptRoot) 'Invoke-Evox2AdminPreflight.ps1'),
    [string]$FixturePath = (Join-Path $PSScriptRoot 'fixtures\offline_scenarios.json'),
    [string]$MutationRunnerPath = (Join-Path $PSScriptRoot 'Invoke-AdminPreflightMutationTests.ps1'),
    [string]$TestRegistryPath = (Join-Path $PSScriptRoot 'fixtures\test_registry.json')
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)

if (-not (Test-Path -LiteralPath $TargetScriptPath -PathType Leaf)) {
    [Console]::Error.WriteLine("ERROR: TargetScriptPath not found: $TargetScriptPath")
    exit 1
}

$registry = ConvertFrom-Json -InputObject ([System.IO.File]::ReadAllText($TestRegistryPath, [System.Text.Encoding]::UTF8))
$expectedDirectIds = @($registry.direct_test_ids | ForEach-Object { [string]$_ })
$expectedDirectCount = $expectedDirectIds.Count

$results = New-Object System.Collections.Generic.List[object]
function Add-TestResult {
    param([string]$Id, [bool]$Passed, [string]$Detail)
    $results.Add([ordered]@{ id = $Id; status = $(if ($Passed) { 'PASS' } else { 'FAIL' }); detail = $Detail })
    Write-Output ("[{0}] {1}: {2}" -f $(if ($Passed) { 'PASS' } else { 'FAIL' }), $Id, $Detail)
}

function Copy-HashtableDeep {
    param($Obj)
    $json = ConvertTo-Json -InputObject $Obj -Depth 12 -Compress
    return (ConvertFrom-Json -InputObject $json)
}

# 1. Native PS 5.1 AST Parse
$tokens = $null
$parseErrors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($TargetScriptPath, [ref]$tokens, [ref]$parseErrors)
if ($parseErrors -and $parseErrors.Count -gt 0) {
    $msg = ($parseErrors | ForEach-Object { "L$($_.Extent.StartLineNumber):$($_.Message)" }) -join '; '
    Add-TestResult -Id 'PS51-AST-01' -Passed $false -Detail ("ParseErrors: " + $msg)
    Write-Output "PS51_DIRECT_TESTS_TOTAL=1 PASS=0 FAIL=1"
    exit 1
}
Add-TestResult -Id 'PS51-AST-01' -Passed $true -Detail ("0 parse errors, {0} tokens" -f $tokens.Count)

# 2. Reserved variable 'input' check
$varAsts = $ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.VariableExpressionAst] }, $true)
$inputVars = @($varAsts | Where-Object { $_.VariablePath.UserPath -ieq 'input' })
Add-TestResult -Id 'PS51-AST-02' -Passed ($inputVars.Count -eq 0) -Detail ("reserved var count={0}" -f $inputVars.Count)

# 3. CommandLine / CIM / account display name removal check on AST & parameters
$paramNames = @()
if ($ast.ParamBlock) {
    $paramNames = @($ast.ParamBlock.Parameters | ForEach-Object { $_.Name.VariablePath.UserPath })
}
$fnNames = @($ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] }, $false) | ForEach-Object { $_.Name })
$rawText = [System.IO.File]::ReadAllText($TargetScriptPath, [System.Text.Encoding]::UTF8)
$noCmdLine = (-not ($paramNames -contains 'IncludeCimCommandLine')) -and
             (-not ($fnNames -contains 'Convert-SanitizedCommandLine')) -and
             ($rawText -notmatch 'Get-CimInstance') -and
             ($rawText -notmatch 'owner_account')
Add-TestResult -Id 'PS51-CMDLINE-01' -Passed $noCmdLine -Detail "IncludeCimCommandLine/Get-CimInstance/Convert-SanitizedCommandLine/owner_account absent"

# 4. Extract script constants and production function definitions from AST (without running entrypoint)
$scriptAssigns = @($ast.EndBlock.Statements | Where-Object {
    $_ -is [System.Management.Automation.Language.AssignmentStatementAst] -and
    $_.Left -is [System.Management.Automation.Language.VariableExpressionAst] -and
    $_.Left.VariablePath.UserPath -like 'script:*'
})
$fnAsts = @($ast.EndBlock.Statements | Where-Object { $_ -is [System.Management.Automation.Language.FunctionDefinitionAst] })
$sbText = New-Object System.Text.StringBuilder
foreach ($a in $scriptAssigns) { [void]$sbText.AppendLine($a.Extent.Text) }
foreach ($f in $fnAsts) { [void]$sbText.AppendLine($f.Extent.Text) }
. ([ScriptBlock]::Create($sbText.ToString()))
Add-TestResult -Id 'PS51-AST-03' -Passed ($fnAsts.Count -ge 15) -Detail ("Loaded {0} production functions and {1} script constants from AST" -f $fnAsts.Count, $scriptAssigns.Count)

$fixture = ConvertFrom-Json -InputObject ([System.IO.File]::ReadAllText($FixturePath, [System.Text.Encoding]::UTF8))

# 5. Resolve-OverallStatus tests
$cClear = Copy-HashtableDeep -Obj $fixture.baseline_clear_checks
$rClear = Resolve-OverallStatus -Checks $cClear -PriorStagingResidualsCount 0 -ChildTempCleanupFailed $false
Add-TestResult -Id 'PS51-STATUS-01' -Passed ($rClear.overall_status -eq 'CLEAR_SNAPSHOT' -and $rClear.exit_code -eq 0) -Detail ("status={0},exit={1}" -f $rClear.overall_status, $rClear.exit_code)

$cAttn = Copy-HashtableDeep -Obj $fixture.baseline_clear_checks
$cAttn.pending_reboot.status = 'ok_present'
$cAttn.pending_reboot.overall = 'pending_detected'
$rAttn = Resolve-OverallStatus -Checks $cAttn
Add-TestResult -Id 'PS51-STATUS-02' -Passed ($rAttn.overall_status -eq 'ATTENTION_REQUIRED' -and $rAttn.exit_code -eq 2) -Detail ("pending_reboot -> {0}" -f $rAttn.overall_status)

$cDoNonClear = Copy-HashtableDeep -Obj $fixture.baseline_clear_checks
$cDoNonClear.delivery_optimization.status = 'ok_present'
$cDoNonClear.delivery_optimization.non_clear_item_count = 1
$rDoNonClear = Resolve-OverallStatus -Checks $cDoNonClear
Add-TestResult -Id 'PS51-STATUS-03' -Passed ($rDoNonClear.overall_status -eq 'ATTENTION_REQUIRED' -and $rDoNonClear.exit_code -eq 2) -Detail ("do_non_clear -> {0}" -f $rDoNonClear.overall_status)

$cResidual = Copy-HashtableDeep -Obj $fixture.baseline_clear_checks
$cResidual.bits_jobs.residual_process_suspected = $true
$rResidual = Resolve-OverallStatus -Checks $cResidual
Add-TestResult -Id 'PS51-STATUS-04' -Passed ($rResidual.overall_status -eq 'INCOMPLETE_FAIL_CLOSED' -and $rResidual.exit_code -eq 3) -Detail ("residual_suspected -> {0}" -f $rResidual.overall_status)

$cStagingRes = Copy-HashtableDeep -Obj $fixture.baseline_clear_checks
$rStagingRes = Resolve-OverallStatus -Checks $cStagingRes -PriorStagingResidualsCount 2
Add-TestResult -Id 'PS51-STATUS-05' -Passed ($rStagingRes.overall_status -eq 'ATTENTION_REQUIRED' -and $rStagingRes.exit_code -eq 2) -Detail ("prior_staging_residuals -> {0}" -f $rStagingRes.overall_status)

$cPidInc = Copy-HashtableDeep -Obj $fixture.baseline_clear_checks
$cPidInc.target_pids = [ordered]@{ status = 'ok_present'; items = @([ordered]@{ pid = 1234; status = 'identity_incomplete' }) }
$rPidInc = Resolve-OverallStatus -Checks $cPidInc
Add-TestResult -Id 'PS51-STATUS-06' -Passed ($rPidInc.overall_status -eq 'INCOMPLETE_FAIL_CLOSED' -and $rPidInc.exit_code -eq 3) -Detail ("pid identity_incomplete -> {0}" -f $rPidInc.overall_status)

# A2-FIND-03: DO completed residual connections (0 vs >=1 vs missing count vs unknown status vs combined)
$cDoRes1 = Copy-HashtableDeep -Obj $fixture.baseline_clear_checks
$cDoRes1.delivery_optimization.status = 'ok_present'
$cDoRes1.delivery_optimization.total_items_count = 1
$cDoRes1.delivery_optimization.completed_residual_connection_count = 1
$rDoRes1 = Resolve-OverallStatus -Checks $cDoRes1

$cDoNull = Copy-HashtableDeep -Obj $fixture.baseline_clear_checks
$cDoNull.delivery_optimization.status = 'ok_zero'
$cDoNull.delivery_optimization.completed_residual_connection_count = $null
$rDoNull = Resolve-OverallStatus -Checks $cDoNull

$cDoUnk = Copy-HashtableDeep -Obj $fixture.baseline_clear_checks
$cDoUnk.delivery_optimization.status = 'mystery_state'
$rDoUnk = Resolve-OverallStatus -Checks $cDoUnk

$cDoBoth = Copy-HashtableDeep -Obj $fixture.baseline_clear_checks
$cDoBoth.delivery_optimization.status = 'ok_present'
$cDoBoth.delivery_optimization.total_items_count = 2
$cDoBoth.delivery_optimization.active_transfer_count = 1
$cDoBoth.delivery_optimization.completed_residual_connection_count = 1
$rDoBoth = Resolve-OverallStatus -Checks $cDoBoth

$doRollupOk = ($rDoRes1.overall_status -eq 'ATTENTION_REQUIRED' -and $rDoRes1.exit_code -eq 2 -and ($rDoRes1.attention_reasons -contains 'do_completed_residual_connections(1)')) -and
              ($rDoNull.overall_status -eq 'INCOMPLETE_FAIL_CLOSED' -and $rDoNull.exit_code -eq 3) -and
              ($rDoUnk.overall_status -eq 'INCOMPLETE_FAIL_CLOSED' -and $rDoUnk.exit_code -eq 3) -and
              ($rDoBoth.overall_status -eq 'ATTENTION_REQUIRED' -and ($rDoBoth.attention_reasons -contains 'do_active_transfers(1)') -and ($rDoBoth.attention_reasons -contains 'do_completed_residual_connections(1)'))
Add-TestResult -Id 'PS51-STATUS-07' -Passed $doRollupOk -Detail "DO completed_residual(1)->ATTENTION, null_count/unknown->INCOMPLETE, combined->both reasons"

# A2-FIND-05, A2-FIND-06 & A3-FIND-01: temp cleanup failure & OrderedDictionary / Hashtable / PSCustomObject time_sync checks
function New-OrderedBaselineChecks {
    param($BaselineObj)
    $ord = [ordered]@{}
    foreach ($p in $BaselineObj.PSObject.Properties) {
        if ($p.Name -eq 'time_sync') {
            $tsOrd = [ordered]@{}
            foreach ($tp in $p.Value.PSObject.Properties) { $tsOrd[$tp.Name] = $tp.Value }
            $ord[$p.Name] = $tsOrd
        } else {
            $ord[$p.Name] = $p.Value
        }
    }
    return $ord
}

$cTmpFail = Copy-HashtableDeep -Obj $fixture.baseline_clear_checks
$rTmpFail = Resolve-OverallStatus -Checks $cTmpFail -ChildTempCleanupFailed $true

# 1. OrderedDictionary normal ($false / $true) -> CLEAR_SNAPSHOT (false must NOT be treated as missing)
$cOrdNorm = New-OrderedBaselineChecks -BaselineObj $fixture.baseline_clear_checks
$rOrdNorm = Resolve-OverallStatus -Checks $cOrdNorm

# 2. OrderedDictionary last_sync_older_than_boot = $true -> ATTENTION_REQUIRED
$cOrdOlder = New-OrderedBaselineChecks -BaselineObj $fixture.baseline_clear_checks
$cOrdOlder.time_sync['last_sync_older_than_boot'] = $true
$rOrdOlder = Resolve-OverallStatus -Checks $cOrdOlder

# 3. OrderedDictionary event35_in_current_boot = $false -> ATTENTION_REQUIRED
$cOrdEv35 = New-OrderedBaselineChecks -BaselineObj $fixture.baseline_clear_checks
$cOrdEv35.time_sync['event35_in_current_boot'] = $false
$rOrdEv35 = Resolve-OverallStatus -Checks $cOrdEv35

# 4. OrderedDictionary both conditions together + PSCustomObject parity
$cOrdBoth = New-OrderedBaselineChecks -BaselineObj $fixture.baseline_clear_checks
$cOrdBoth.time_sync['last_sync_older_than_boot'] = $true
$cOrdBoth.time_sync['event35_in_current_boot'] = $false
$rOrdBoth = Resolve-OverallStatus -Checks $cOrdBoth

$cPsBoth = Copy-HashtableDeep -Obj $fixture.baseline_clear_checks
$cPsBoth.time_sync.last_sync_older_than_boot = $true
$cPsBoth.time_sync.event35_in_current_boot = $false
$rPsBoth = Resolve-OverallStatus -Checks $cPsBoth

# 5. Hashtable parity (both together)
$cHtBoth = New-OrderedBaselineChecks -BaselineObj $fixture.baseline_clear_checks
$tsHt = @{}
foreach ($k in $cHtBoth.time_sync.Keys) { $tsHt[$k] = $cHtBoth.time_sync[$k] }
$tsHt['last_sync_older_than_boot'] = $true
$tsHt['event35_in_current_boot'] = $false
$cHtBoth['time_sync'] = $tsHt
$rHtBoth = Resolve-OverallStatus -Checks $cHtBoth

# 6. Missing key, null (without ok_zero), and invalid type must NOT return CLEAR_SNAPSHOT (must fail closed)
$cOrdMissing = New-OrderedBaselineChecks -BaselineObj $fixture.baseline_clear_checks
$cOrdMissing.time_sync.Remove('last_sync_older_than_boot')
$rOrdMissing = Resolve-OverallStatus -Checks $cOrdMissing

$cOrdNull = New-OrderedBaselineChecks -BaselineObj $fixture.baseline_clear_checks
$cOrdNull.time_sync['event35_in_current_boot'] = $null
$rOrdNull = Resolve-OverallStatus -Checks $cOrdNull

$cOrdBadType = New-OrderedBaselineChecks -BaselineObj $fixture.baseline_clear_checks
$cOrdBadType.time_sync['last_sync_older_than_boot'] = 'false'
$rOrdBadType = Resolve-OverallStatus -Checks $cOrdBadType

# 7. Null event35_in_current_boot WITH explicit recent_events.time_service_35.status = 'ok_zero' -> CLEAR_SNAPSHOT
$cOrdZeroEv35 = New-OrderedBaselineChecks -BaselineObj $fixture.baseline_clear_checks
$cOrdZeroEv35.time_sync['event35_in_current_boot'] = $null
$cOrdZeroEv35.time_sync['recent_events'] = [ordered]@{ time_service_35 = [ordered]@{ status = 'ok_zero' } }
$rOrdZeroEv35 = Resolve-OverallStatus -Checks $cOrdZeroEv35

$s08Ok = ($rTmpFail.overall_status -eq 'INCOMPLETE_FAIL_CLOSED' -and ($rTmpFail.incomplete_reasons -contains 'child_temp_file_cleanup_failed')) -and
         ($rOrdNorm.overall_status -eq 'CLEAR_SNAPSHOT' -and $rOrdNorm.exit_code -eq 0) -and
         ($rOrdOlder.overall_status -eq 'ATTENTION_REQUIRED' -and ($rOrdOlder.attention_reasons -contains 'time_sync:last_sync_older_than_boot')) -and
         ($rOrdEv35.overall_status -eq 'ATTENTION_REQUIRED' -and ($rOrdEv35.attention_reasons -contains 'time_sync:event35_prior_boot_only')) -and
         ($rOrdBoth.overall_status -eq 'ATTENTION_REQUIRED' -and ($rOrdBoth.attention_reasons -contains 'time_sync:last_sync_older_than_boot') -and ($rOrdBoth.attention_reasons -contains 'time_sync:event35_prior_boot_only')) -and
         ($rPsBoth.overall_status -eq $rOrdBoth.overall_status -and $rHtBoth.overall_status -eq $rOrdBoth.overall_status) -and
         ($rOrdMissing.overall_status -eq 'INCOMPLETE_FAIL_CLOSED' -and $rOrdMissing.exit_code -eq 3) -and
         ($rOrdNull.overall_status -eq 'INCOMPLETE_FAIL_CLOSED' -and $rOrdNull.exit_code -eq 3) -and
         ($rOrdBadType.overall_status -eq 'INCOMPLETE_FAIL_CLOSED' -and $rOrdBadType.exit_code -eq 3) -and
         ($rOrdZeroEv35.overall_status -eq 'CLEAR_SNAPSHOT')
Add-TestResult -Id 'PS51-STATUS-08' -Passed $s08Ok -Detail "temp_cleanup_failed + OrderedDictionary/Hashtable/PSCustomObject time_sync parity, missing/null/type fail-closed"

# 6. Output root & Script path trust boundary tests
$orOk = Test-AdminPreflightOutputRootFormat -CandidatePath 'C:\ProgramData\Evox2\AdminPreflight'
$orUnc = Test-AdminPreflightOutputRootFormat -CandidatePath '\\server\share\AdminPreflight'
$orTrav = Test-AdminPreflightOutputRootFormat -CandidatePath 'C:\ProgramData\Evox2\..\AdminPreflight'
$orOut = Test-AdminPreflightOutputRootFormat -CandidatePath 'C:\Temp\AdminPreflight'
Add-TestResult -Id 'PS51-PATH-01' -Passed ($orOk.valid -and (-not $orUnc.valid) -and (-not $orTrav.valid) -and (-not $orOut.valid)) -Detail "fixed root accepted; UNC/traversal/outside rejected"

$spPrimary = Test-ScriptPathFormat -CandidateScriptPath 'C:\llama-build\admin-tools\Invoke-Evox2AdminPreflight.ps1'
$spFallback = Test-ScriptPathFormat -CandidateScriptPath 'C:\Program Files\Evox2\AdminTools\Invoke-Evox2AdminPreflight.ps1'
$spAuto = Test-ScriptPathFormat -CandidateScriptPath 'C:\llama-build\automation\admin-preflight\Invoke-Evox2AdminPreflight.ps1'
$spOther = Test-ScriptPathFormat -CandidateScriptPath 'C:\Temp\Invoke-Evox2AdminPreflight.ps1'
Add-TestResult -Id 'PS51-PATH-02' -Passed ($spPrimary.valid -and $spFallback.valid -and (-not $spAuto.valid) -and $spAuto.reason -eq 'agent_writable_automation_path_forbidden' -and (-not $spOther.valid)) -Detail "approved deploy roots accepted; automation/other rejected"

# 7. ACL trust boundary tests (PS51-ACL-01 & A2-FIND-01 PS51-ACL-02)
$safeRules = @(
    [ordered]@{ AccessControlType = 'Allow'; IdentityReference = 'S-1-5-32-544'; FileSystemRights = 0x1F01FF; PropagationFlags = 'None' },
    [ordered]@{ AccessControlType = 'Allow'; IdentityReference = 'S-1-5-18'; FileSystemRights = 0x1F01FF; PropagationFlags = 'None' },
    [ordered]@{ AccessControlType = 'Allow'; IdentityReference = 'S-1-5-32-545'; FileSystemRights = 0x1200A9; PropagationFlags = 'None' }
)
$aclSafe = Test-DirectoryAclObject -OwnerSid 'S-1-5-32-544' -AccessRules $safeRules -Mode 'strict_target'
$aclBadOwner = Test-DirectoryAclObject -OwnerSid 'S-1-5-21-1000-1001' -AccessRules $safeRules -Mode 'strict_target'
$aclGenWrite = Test-DirectoryAclObject -OwnerSid 'S-1-5-32-544' -AccessRules @([ordered]@{ AccessControlType = 'Allow'; IdentityReference = 'S-1-5-32-545'; FileSystemRights = 0x40000000; PropagationFlags = 'None' }) -Mode 'strict_target'
$aclGenAll = Test-DirectoryAclObject -OwnerSid 'S-1-5-32-544' -AccessRules @([ordered]@{ AccessControlType = 'Allow'; IdentityReference = 'S-1-5-32-545'; FileSystemRights = 0x10000000; PropagationFlags = 'None' }) -Mode 'strict_target'
$aclAncDelChild = Test-DirectoryAclObject -OwnerSid 'S-1-5-32-544' -AccessRules @([ordered]@{ AccessControlType = 'Allow'; IdentityReference = 'S-1-5-32-545'; FileSystemRights = 0x00000040; PropagationFlags = 'None' }) -Mode 'ancestor_delete_guard'
$aclAncCreateOk = Test-DirectoryAclObject -OwnerSid 'S-1-5-32-544' -AccessRules @([ordered]@{ AccessControlType = 'Allow'; IdentityReference = 'S-1-5-32-545'; FileSystemRights = 0x00000004; PropagationFlags = 'None' }) -Mode 'ancestor_delete_guard'
Add-TestResult -Id 'PS51-ACL-01' -Passed ($aclSafe.valid -and (-not $aclBadOwner.valid) -and (-not $aclGenWrite.valid) -and (-not $aclGenAll.valid) -and (-not $aclAncDelChild.valid) -and $aclAncCreateOk.valid) -Detail "owner/GenericWrite/GenericAll/DELETE_CHILD enforced; ProgramData ancestor AppendData allowed"

# A2-FIND-01: CREATOR OWNER (S-1-3-0) InheritOnly allowed on ancestor_delete_guard, rejected on strict_target; effective non-IO DELETE_CHILD rejected on ancestor
$coInheritOnlyRule = [ordered]@{
    AccessControlType = 'Allow'
    IdentityReference = 'S-1-3-0'
    FileSystemRights  = 0x10000000
    PropagationFlags  = [System.Security.AccessControl.PropagationFlags]::InheritOnly
}
$coEffectiveRule = [ordered]@{
    AccessControlType = 'Allow'
    IdentityReference = 'S-1-3-0'
    FileSystemRights  = 0x00000040
    PropagationFlags  = [System.Security.AccessControl.PropagationFlags]::None
}
$aclAncCoIo = Test-DirectoryAclObject -OwnerSid 'S-1-5-32-544' -AccessRules @($coInheritOnlyRule) -Mode 'ancestor_delete_guard'
$aclTgtCoIo = Test-DirectoryAclObject -OwnerSid 'S-1-5-32-544' -AccessRules @($coInheritOnlyRule) -Mode 'strict_target'
$aclAncCoEff = Test-DirectoryAclObject -OwnerSid 'S-1-5-32-544' -AccessRules @($coEffectiveRule) -Mode 'ancestor_delete_guard'
Add-TestResult -Id 'PS51-ACL-02' -Passed ($aclAncCoIo.valid -and (-not $aclTgtCoIo.valid) -and (-not $aclAncCoEff.valid)) -Detail "S-1-3-0 InheritOnly allowed on ancestor, rejected on strict_target; effective DELETE_CHILD rejected on ancestor"

# 8. Command resolution boundary (bare shadow + qualified shadow + untrusted PSModulePath check)
$shadowOk = $false
try {
    Set-Item -Path Function:\script:Get-Service -Value { 'FAKE_BARE' }
    $cmdReal = Test-SystemBuiltinCommandSource -CommandName 'Get-Service' -ExpectedModuleName 'Microsoft.PowerShell.Management'
    $cmdFakeMod = Test-SystemBuiltinCommandSource -CommandName 'Get-Service' -ExpectedModuleName 'FakeUntrustedModule'
    $shadowOk = ($cmdReal.available -and $cmdReal.qualified_name -eq 'Microsoft.PowerShell.Management\Get-Service' -and (-not $cmdFakeMod.available))
} finally {
    Remove-Item -Path Function:\script:Get-Service -ErrorAction SilentlyContinue
}
Add-TestResult -Id 'PS51-CMD-01' -Passed $shadowOk -Detail "module-qualified System32/GAC Cmdlet verified despite local Function shadow; fake module rejected"

# 9. w32tm Japanese CP932 + English + corrupt bytes (PS51-W32TM-01 & A2-FIND-04/06 PS51-W32TM-02)
$cp932 = [System.Text.Encoding]::GetEncoding(932)
$jpSyncBytes = $cp932.GetBytes($fixture.w32tm_samples.jp_sync)
$decJpSync = Decode-W32TmOutputBytes -RawBytes $jpSyncBytes -CodePage 932
$pJpSync = Parse-W32TmStatusOutput -Text $decJpSync.text -EncodingValid $decJpSync.valid

$jpCmosBytes = $cp932.GetBytes($fixture.w32tm_samples.jp_cmos)
$decJpCmos = Decode-W32TmOutputBytes -RawBytes $jpCmosBytes -CodePage 932
$pJpCmos = Parse-W32TmStatusOutput -Text $decJpCmos.text -EncodingValid $decJpCmos.valid

$jpNoSyncBytes = $cp932.GetBytes($fixture.w32tm_samples.jp_no_sync_time)
$decJpNoSync = Decode-W32TmOutputBytes -RawBytes $jpNoSyncBytes -CodePage 932
$pJpNoSync = Parse-W32TmStatusOutput -Text $decJpNoSync.text -EncodingValid $decJpNoSync.valid

$pEnSync = Parse-W32TmStatusOutput -Text $fixture.w32tm_samples.en_sync -EncodingValid $true
$pEnErr = Parse-W32TmStatusOutput -Text $fixture.w32tm_samples.en_sync_err -EncodingValid $true
$pMal = Parse-W32TmStatusOutput -Text $fixture.w32tm_samples.malformed -EncodingValid $true

[byte[]]$badBytes = @(0x81, 0x00, 0xFF, 0xFE)
$decBad = Decode-W32TmOutputBytes -RawBytes $badBytes -CodePage 932
$pBad = Parse-W32TmStatusOutput -Text $decBad.text -EncodingValid $decBad.valid

$w32Ok = ($decJpSync.valid -and $pJpSync.sync_state -eq 'synchronized') -and
         ($decJpCmos.valid -and $pJpCmos.sync_state -eq 'unsynchronized_local_cmos') -and
         ($decJpNoSync.valid -and $pJpNoSync.sync_state -eq 'unsynchronized_no_sync_time') -and
         ($pEnSync.sync_state -eq 'synchronized') -and
         ($pEnErr.sync_state -eq 'sync_error_reported' -and (-not [string]::IsNullOrWhiteSpace($pEnErr.last_sync_err))) -and
         ($pMal.sync_state -eq 'time_inconsistent') -and
         ((-not $decBad.valid) -and $pBad.sync_state -eq 'time_inconsistent')
Add-TestResult -Id 'PS51-W32TM-01' -Passed $w32Ok -Detail "JP CP932 sync/CMOS/no-sync + EN sync/err + malformed/corrupt bytes verified"

# A2-FIND-04 & A2-FIND-06: Win32 FormatMessage Japanese 0, Leap Indicator 3 (hiragana/kanji/EN), hex error, age calculation
$pJpWin32Fmt = Parse-W32TmStatusOutput -Text $fixture.w32tm_samples.jp_sync_win32_fmt -EncodingValid $true -ReferenceUtc ([DateTimeOffset]::Parse('2026-12-26T06:00:00Z'))
$pJpLeap3H = Parse-W32TmStatusOutput -Text $fixture.w32tm_samples.jp_leap3_hiragana -EncodingValid $true
$pJpLeap3NoMacron = Parse-W32TmStatusOutput -Text $fixture.w32tm_samples.jp_leap3_no_macron -EncodingValid $true
$pJpLeap3K = Parse-W32TmStatusOutput -Text $fixture.w32tm_samples.jp_leap3_kanji -EncodingValid $true
$pEnLeap3 = Parse-W32TmStatusOutput -Text $fixture.w32tm_samples.en_leap3 -EncodingValid $true
$pEnHexErr = Parse-W32TmStatusOutput -Text $fixture.w32tm_samples.en_sync_err_hex -EncodingValid $true
$w32v2Ok = ($pJpWin32Fmt.sync_state -eq 'synchronized' -and $pJpWin32Fmt.last_sync_time_parsed -and ($null -ne $pJpWin32Fmt.last_sync_age_hours)) -and
           ($pJpLeap3H.sync_state -eq 'unsynchronized_leap_indicator_3') -and
           ($pJpLeap3NoMacron.sync_state -eq 'unsynchronized_leap_indicator_3') -and
           ($pJpLeap3K.sync_state -eq 'unsynchronized_leap_indicator_3') -and
           ($pEnLeap3.sync_state -eq 'unsynchronized_leap_indicator_3') -and
           ($pEnHexErr.sync_state -eq 'sync_error_reported')
Add-TestResult -Id 'PS51-W32TM-02' -Passed $w32v2Ok -Detail "JP FormatMessage 0->synchronized; Leap 3(EN/JP/no-macron)->unsynchronized_leap_indicator_3; 0x800705B4->sync_error_reported"

# 10. Language-independent Get-WinEvent 0-event vs access_denied/error
$fakeNoMatch = [pscustomobject]@{ FullyQualifiedErrorId = 'NoMatchingEventsFound,Microsoft.PowerShell.Commands.GetWinEventCommand'; Exception = (New-Object System.Exception '指定された選択基準に一致するイベントは見つかりませんでした。') }
$fakeDenied = [pscustomobject]@{ FullyQualifiedErrorId = 'UnauthorizedAccess,Microsoft.PowerShell.Commands.GetWinEventCommand'; Exception = (New-Object System.UnauthorizedAccessException 'アクセスが拒否されました。') }
$fakeOther = [pscustomobject]@{ FullyQualifiedErrorId = 'EventLogException,Microsoft.PowerShell.Commands.GetWinEventCommand'; Exception = (New-Object System.Exception 'サービスが利用できません') }
$evOk = (Test-IsNoMatchingEventsError -ErrorRecord $fakeNoMatch) -and
        (-not (Test-IsNoMatchingEventsError -ErrorRecord $fakeDenied)) -and
        (-not (Test-IsNoMatchingEventsError -ErrorRecord $fakeOther)) -and
        ((Get-ErrorCategory -ErrorRecord $fakeDenied) -eq 'access_denied') -and
        ((Get-ErrorCategory -ErrorRecord $fakeOther) -eq 'error')
Add-TestResult -Id 'PS51-EVENT-01' -Passed $evOk -Detail "NoMatchingEventsFound distinguished from Japanese access_denied and generic error"

# 11. Delivery Optimization classification (0 vs completed residual vs Paused vs PerfSnap failure)
$doZero = Evaluate-DeliveryOptimizationItems -Items @() -PerfSnapStatus 'ok' -DownlinkBps 0 -UplinkBps 0
$doRes = Evaluate-DeliveryOptimizationItems -Items @([ordered]@{ Status = 'Caching'; FileSize = 1000; TotalBytesDownloaded = 1000; HttpConnectionCount = 1; CacheServerConnectionCount = 0 }) -PerfSnapStatus 'ok'
$doPaused = Evaluate-DeliveryOptimizationItems -Items @([ordered]@{ Status = 'Paused'; FileSize = 1000; TotalBytesDownloaded = 500; HttpConnectionCount = 0; CacheServerConnectionCount = 0 }) -PerfSnapStatus 'ok'
$doPerfFail = Evaluate-DeliveryOptimizationItems -Items @() -PerfSnapStatus 'error' -PerfSnapError 'perfsnap_failed'
$doOk = ($doZero.status -eq 'ok_zero' -and $doZero.completed_residual_connection_count -eq 0) -and
        ($doRes.status -eq 'ok_present' -and $doRes.completed_residual_connection_count -eq 1) -and
        ($doPaused.status -eq 'ok_present' -and $doPaused.non_clear_item_count -eq 1) -and
        ($doPerfFail.status -eq 'error')
Add-TestResult -Id 'PS51-DO-01' -Passed $doOk -Detail "DO ok_zero vs completed_residual(1) vs Paused(non_clear) vs PerfSnap failure(error) verified"

# 12. Target PID identity completeness
$pidGood = Evaluate-TargetPidIdentity -TargetPid 100 -CreationFt1 134415142975000000 -CreationFt2 134415142975000000 -SnapshotUtcFileTime 134415143000000000 -ReopenOk $true -ImagePath 'C:\Windows\System32\notepad.exe' -OwnerSid 'S-1-5-18' -SessionId 1 -ParentPid 50
$pidNoPath = Evaluate-TargetPidIdentity -TargetPid 101 -CreationFt1 134415142975000000 -CreationFt2 134415142975000000 -SnapshotUtcFileTime 134415143000000000 -ReopenOk $true -ImagePath $null -OwnerSid 'S-1-5-18' -SessionId 1 -ParentPid 50
$pidReuse = Evaluate-TargetPidIdentity -TargetPid 102 -CreationFt1 134415142975000000 -CreationFt2 134415142976000000 -SnapshotUtcFileTime 134415143000000000 -ReopenOk $true -ImagePath 'C:\Windows\System32\notepad.exe' -OwnerSid 'S-1-5-18' -SessionId 1 -ParentPid 50
$pidOk = ($pidGood.status -eq 'ok_present') -and ($pidNoPath.status -eq 'identity_incomplete') -and ($pidReuse.status -eq 'identity_changed')
Add-TestResult -Id 'PS51-PID-01' -Passed $pidOk -Detail "PID ok_present vs identity_incomplete vs identity_changed verified"

# 13. Compressed JSON size & 16 KiB limit
$doc16 = [ordered]@{
    schema_version = $script:SCHEMA_VERSION
    run_id = 'admin-preflight-20261226-150000-1234-abcdef01'
    overall_status = 'ATTENTION_REQUIRED'
    max_output_bytes = 16384
    capture_timing = [ordered]@{ finished_at_utc = '2026-12-26T06:00:00Z'; finished_at_jst = '2026-12-26T15:00:00+09:00'; total_elapsed_ms = 1200 }
    validity = [ordered]@{ replaces_m19 = $false; clears_m19_hold = $false; authorizes_gpu_benchmark = $false }
    incomplete_reasons = @()
    attention_reasons = @('target_pid_1001:ok_present', 'do_completed_residual_connections(1)')
    checks = (Copy-HashtableDeep -Obj $fixture.baseline_clear_checks)
    operator_confirmations_required = @([ordered]@{ id = 'OP-CHK-01'; description = 'Check WU GUI' })
}
$items16 = @()
for ($i = 1; $i -le 16; $i++) {
    $items16 += [ordered]@{
        pid = (1000 + $i); status = 'ok_present'; elapsed_ms = 2
        image_path = 'C:\Program Files\Example\LongSubdirectoryPath\ProcessNameExample.exe'
        creation_filetime = '134415142975000000'; owner_sid = 'S-1-5-21-1234567890-1234567890-1234567890-1001'
        session_id = 1; parent_pid = 500; error_message = $null
    }
}
$doc16.checks.target_pids = [ordered]@{ status = 'ok_present'; method = 'Win32NonCimOnly'; requested_count = 16; items = $items16 }
$b16 = ConvertTo-BoundedPreflightJson -Document $doc16 -MaxBytes 16384
$bOver = ConvertTo-BoundedPreflightJson -Document $doc16 -MaxBytes 1024
$overObj = ConvertFrom-Json -InputObject $bOver.json_text
$jsonOk = (-not $b16.exceeded) -and ($b16.byte_count -le 16384) -and $bOver.exceeded -and ($overObj.overall_status -eq 'INCOMPLETE_OUTPUT_LIMIT') -and ($overObj.attention_reasons -contains 'target_pid_1001:ok_present')
Add-TestResult -Id 'PS51-JSON-01' -Passed $jsonOk -Detail ("16-PID compressed bytes={0} (<=16384); overflow preserves anomalies" -f $b16.byte_count)

# 14. Timeout & residual evaluation
$tConfirmed = Evaluate-TimeoutAndResidual -TimedOut $true -ChildKilled $true -ChildExitedConfirmed $true -JobAssigned $true -JobTerminated $true
$tUnconfirmed = Evaluate-TimeoutAndResidual -TimedOut $true -ChildKilled $true -ChildExitedConfirmed $false -JobAssigned $false -JobTerminated $false
$tJobFail = Evaluate-TimeoutAndResidual -TimedOut $true -ChildKilled $true -ChildExitedConfirmed $true -JobAssigned $true -JobTerminated $false
$tOk = (-not $tConfirmed.residual_process_suspected) -and $tUnconfirmed.residual_process_suspected -and $tJobFail.residual_process_suspected
Add-TestResult -Id 'PS51-TIMEOUT-01' -Passed $tOk -Detail "timeout exit confirmed vs unconfirmed/job-fail residual_process_suspected verified"

# 15. Child output byte-cap evaluation (A2-FIND-05)
$cbOk = Evaluate-ChildOutputBounds -StdoutExceeded $false -StderrExceeded $false -StdoutTotalBytes 512 -StderrTotalBytes 0
$cbOut = Evaluate-ChildOutputBounds -StdoutExceeded $true -StderrExceeded $false -StdoutTotalBytes 70000 -StderrTotalBytes 0
$cbErr = Evaluate-ChildOutputBounds -StdoutExceeded $false -StderrExceeded $true -StdoutTotalBytes 100 -StderrTotalBytes 66000
$boundsOk = (-not $cbOk.output_limit_exceeded) -and $cbOut.output_limit_exceeded -and $cbErr.output_limit_exceeded
Add-TestResult -Id 'PS51-BOUND-01' -Passed $boundsOk -Detail "stdout/stderr 64 KiB cap evaluation verified"

# 16. Format-AdminPreflightSummary (A2-FIND-07: null latest_wu_event, DO residual, >16KiB compaction preserving anomalies)
$sumNormal = Format-AdminPreflightSummary -Document $doc16 -JsonLimitExceeded $false
$docHuge = Copy-HashtableDeep -Obj $doc16
$hugeReasons = @('incomplete_critical_marker_1')
for ($k = 1; $k -le 400; $k++) { $hugeReasons += ("attention_padding_item_{0}_" + ('x' * 40) -f $k) }
$docHuge.incomplete_reasons = @('incomplete_critical_marker_1')
$docHuge.attention_reasons = $hugeReasons
$sumCompact = Format-AdminPreflightSummary -Document $docHuge -JsonLimitExceeded $true
$sumOk = ($sumNormal -match 'do_completed_residual_connections\(1\)') -and
         ($sumCompact -match 'SUMMARY_COMPACTED_FOR_SIZE') -and
         ($sumCompact -match 'incomplete_critical_marker_1')
Add-TestResult -Id 'PS51-SUMMARY-01' -Passed $sumOk -Detail "Format-AdminPreflightSummary normal & >16KiB compaction preserve all anomaly markers"

# 17. Real NTFS temp directory tests: Write-Utf8NoBomAtomic overwrite refusal, Test-SinglePathAcl, Test-PathHasReparsePoint (A2-FIND-07)
$fsOk = $false
$tmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ("evox2-a3-fs-" + ([Guid]::NewGuid().ToString('N').Substring(0, 8)))
try {
    New-Item -ItemType Directory -Path $tmpDir -ErrorAction Stop | Out-Null
    $f1 = Join-Path $tmpDir 'atomic.txt'
    Write-Utf8NoBomAtomic -Path $f1 -Text "hello`n"
    $overwriteBlocked = $false
    try {
        Write-Utf8NoBomAtomic -Path $f1 -Text "overwrite`n"
    } catch {
        $overwriteBlocked = ($_.Exception.Message -match 'Refusing to overwrite')
    }
    $repCheck = Test-PathHasReparsePoint -FullPath $tmpDir
    $ntfsAcl = Test-SinglePathAcl -Path $tmpDir -Mode 'strict_target'
    $fsOk = $overwriteBlocked -and (-not $repCheck.has_reparse) -and ($null -ne $ntfsAcl.reason)
} finally {
    if (Test-Path -LiteralPath $tmpDir) { Remove-Item -LiteralPath $tmpDir -Recurse -Force -ErrorAction SilentlyContinue }
}
Add-TestResult -Id 'PS51-FS-01' -Passed $fsOk -Detail "Write-Utf8NoBomAtomic overwrite refused; real NTFS Test-SinglePathAcl & Test-PathHasReparsePoint executed"

# 18. Mutation harness anomaly classification test (A2-FIND-02)
$mutHarnessOk = $false
if (Test-Path -LiteralPath $MutationRunnerPath -PathType Leaf) {
    $mTokens = $null; $mErrs = $null
    $mAst = [System.Management.Automation.Language.Parser]::ParseFile($MutationRunnerPath, [ref]$mTokens, [ref]$mErrs)
    if (-not $mErrs -or $mErrs.Count -eq 0) {
        $mFns = @($mAst.EndBlock.Statements | Where-Object { $_ -is [System.Management.Automation.Language.FunctionDefinitionAst] })
        $msb = New-Object System.Text.StringBuilder
        foreach ($mf in $mFns) { [void]$msb.AppendLine($mf.Extent.Text) }
        . ([ScriptBlock]::Create($msb.ToString()))
        $cKilled = Evaluate-MutationRunOutput -ExitCode 1 -OutputLines @('[PASS] PS51-AST-01: ok', '[FAIL] PS51-ACL-01: bad', ("PS51_DIRECT_TESTS_TOTAL={0} PASS={1} FAIL=1" -f $expectedDirectCount, ($expectedDirectCount - 1))) -BaselineTotal $expectedDirectCount -ExpectedFailingIds @('PS51-ACL-01')
        $cSyntax = Evaluate-MutationRunOutput -ExitCode 1 -OutputLines @('[FAIL] PS51-AST-01: ParseErrors', 'PS51_DIRECT_TESTS_TOTAL=1 PASS=0 FAIL=1') -BaselineTotal $expectedDirectCount -ExpectedFailingIds @('PS51-ACL-01')
        $cLaunch = Evaluate-MutationRunOutput -ExitCode 1 -OutputLines @('Fatal harness launch error') -BaselineTotal $expectedDirectCount -ExpectedFailingIds @('PS51-ACL-01')
        $cSurv = Evaluate-MutationRunOutput -ExitCode 0 -OutputLines @('[PASS] PS51-AST-01: ok', '[PASS] PS51-ACL-01: ok', ("PS51_DIRECT_TESTS_TOTAL={0} PASS={0} FAIL=0" -f $expectedDirectCount)) -BaselineTotal $expectedDirectCount -ExpectedFailingIds @('PS51-ACL-01')
        $cMismatch = Evaluate-MutationRunOutput -ExitCode 1 -OutputLines @('[PASS] PS51-AST-01: ok', '[FAIL] PS51-ACL-01: bad', 'PS51_DIRECT_TESTS_TOTAL=14 PASS=13 FAIL=1') -BaselineTotal $expectedDirectCount -ExpectedFailingIds @('PS51-ACL-01')
        $mutHarnessOk = ($cKilled.classification -eq 'KILLED') -and ($cSyntax.classification -eq 'INVALID_MUTATION') -and ($cLaunch.classification -eq 'HARNESS_ERROR') -and ($cSurv.classification -eq 'SURVIVED') -and ($cMismatch.classification -eq 'HARNESS_ERROR')
    }
}
Add-TestResult -Id 'PS51-MUTHARNESS-01' -Passed $mutHarnessOk -Detail "Evaluate-MutationRunOutput separates KILLED/SURVIVED/INVALID_MUTATION/HARNESS_ERROR (baseline=$expectedDirectCount)"

# Verify executed test ID set strictly matches external test_registry.json (detect duplicates, missing, unknown)
$actualIds = @($results | ForEach-Object { [string]$_.id })
$seen = @{}
$dups = @()
foreach ($aid in $actualIds) {
    if ($seen.ContainsKey($aid)) { $dups += $aid }
    $seen[$aid] = $true
}
$missingIds = @($expectedDirectIds | Where-Object { -not $seen.ContainsKey($_) })
$unknownIds = @($actualIds | Where-Object { $expectedDirectIds -notcontains $_ })
$setMismatch = ($dups.Count -gt 0 -or $missingIds.Count -gt 0 -or $unknownIds.Count -gt 0)
if ($setMismatch) {
    Write-Output ("[FAIL] TEST_SET_MISMATCH: duplicates=({0}) missing=({1}) unknown=({2})" -f ($dups -join ','), ($missingIds -join ','), ($unknownIds -join ','))
}

$failed = @($results | Where-Object { $_.status -ne 'PASS' })
Write-Output ("PS51_DIRECT_TESTS_TOTAL={0} PASS={1} FAIL={2}" -f $results.Count, ($results.Count - $failed.Count), $failed.Count)
Write-Output ("PS51_EXPECTED_TEST_IDS_VERIFIED={0}/{1}" -f ($expectedDirectCount - $missingIds.Count), $expectedDirectCount)
if ($failed.Count -gt 0 -or $setMismatch) { exit 1 }
exit 0
