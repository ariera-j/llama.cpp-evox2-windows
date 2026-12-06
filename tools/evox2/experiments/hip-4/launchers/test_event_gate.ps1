#requires -Version 5.1
param([string]$LauncherPath = 'C:\llama-build\_logs\codex\hip4c3-r1-stage\hip4c3_r1_run_once.ps1')
$ErrorActionPreference = 'Stop'

# 1. AST & BOM & $input check
$bytes = [IO.File]::ReadAllBytes($launcherPath)
if (-not ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)) {
    throw 'Missing UTF-8 BOM'
}
if ($bytes.Length -ge 6 -and $bytes[3] -eq 0xEF -and $bytes[4] -eq 0xBB -and $bytes[5] -eq 0xBF) {
    throw 'Duplicate UTF-8 BOM'
}
$tokens = $null
$errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($launcherPath, [ref]$tokens, [ref]$errors)
if ($errors.Count -gt 0) {
    throw "AST errors: $($errors | ForEach-Object { $_.Message })"
}
$varRefs = $ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.VariableExpressionAst] -and $n.VariablePath.UserPath -eq 'input' }, $true)
if ($varRefs.Count -gt 0) {
    throw 'Reserved variable $input found'
}

# Extract functions from AST without executing script body
$fnNames = @('Get-EventDelta', 'Test-Evox2AllowedEvent', 'Split-Evox2EventDelta')
foreach ($fn in $fnNames) {
    $def = $ast.Find({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $fn }, $true)
    if ($null -eq $def) { throw "Function $fn not found" }
    Invoke-Expression $def.Extent.Text
}

function Assert-True($cond, $msg) {
    if (-not $cond) { throw "ASSERTION FAILED: $msg" }
}

$allowedEv = [PSCustomObject]@{
    RecordId = 46832
    Channel = 'Application'
    ProviderName = 'Microsoft-Windows-Security-SPP'
    Id = 16384
    Level = 4
    LevelDisplayName = '情報'
    Message = 'ソフトウェア保護サービスの 2126-11-11T13:43:01Z の再起動をスケジュールしました。理由: RulesEngine。'
}

# Case 1: No events -> PASS
$r1 = Split-Evox2EventDelta -Events @()
Assert-True ($r1.allowed.Count -eq 0 -and $r1.disallowed.Count -eq 0) 'Case 1: empty'

# Case 2: Only known periodic Information event -> continue (allowed=1, disallowed=0)
$r2 = Split-Evox2EventDelta -Events @($allowedEv)
Assert-True ($r2.allowed.Count -eq 1 -and $r2.disallowed.Count -eq 0 -and $r2.allowed[0].allowed_reason -match 'RulesEngine') 'Case 2: allowed SPP 16384 Level=4'

# Case 3: Same Provider/Id but different Level (e.g. Level=3 Warning) -> HOLD
$evWarn = $allowedEv | Select-Object *
$evWarn.Level = 3
$r3 = Split-Evox2EventDelta -Events @($evWarn)
Assert-True ($r3.allowed.Count -eq 0 -and $r3.disallowed.Count -eq 1) 'Case 3: wrong Level=3'

# Case 4: Different Provider/Id (or System channel) -> HOLD
$evOther = $allowedEv | Select-Object *
$evOther.Id = 16385
$evSys = $allowedEv | Select-Object *
$evSys.Channel = 'System'
$r4a = Split-Evox2EventDelta -Events @($evOther)
$r4b = Split-Evox2EventDelta -Events @($evSys)
Assert-True ($r4a.disallowed.Count -eq 1 -and $r4b.disallowed.Count -eq 1) 'Case 4: other Id or System channel'

# Case 5: Mixed allowed + abnormal event -> HOLD (disallowed=1)
$r5 = Split-Evox2EventDelta -Events @($allowedEv, $evWarn)
Assert-True ($r5.allowed.Count -eq 1 -and $r5.disallowed.Count -eq 1) 'Case 5: mixed'

# Case 6: Missing required attribute (e.g. Level=$null or Message=$null) -> HOLD
$evMissingLevel = [PSCustomObject]@{
    RecordId = 46832
    Channel = 'Application'
    ProviderName = 'Microsoft-Windows-Security-SPP'
    Id = 16384
    Level = $null
    Message = $allowedEv.Message
}
$evMissingMsg = $allowedEv | Select-Object *
$evMissingMsg.Message = $null
$r6a = Split-Evox2EventDelta -Events @($evMissingLevel)
$r6b = Split-Evox2EventDelta -Events @($evMissingMsg)
Assert-True ($r6a.disallowed.Count -eq 1 -and $r6b.disallowed.Count -eq 1) 'Case 6: missing attribute'

# Case 7: Event retrieval failure (Get-EventDelta throws on cursor rollback / error)
function Get-WinEvent { throw 'Simulated Get-WinEvent failure' }
$threw = $false
try {
    [void](Get-EventDelta -Channel 'Application' -Before 100 -After 101)
} catch {
    $threw = $true
}
Assert-True $threw 'Case 7: event retrieval failure throws'

Write-Host 'ALL_7_OFFLINE_EVENT_GATE_TESTS_PASS (AST=OK, BOM=1, no_$input=OK)'
