#requires -Version 5.1
$ErrorActionPreference = 'Stop'
$tokens = $parseErrors = $null
$sourceFile = (Join-Path (Get-Location) 'hip4b4a_run_once.ps1')
$ast = [System.Management.Automation.Language.Parser]::ParseFile($sourceFile, [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count -ne 0) { throw 'parse errors' }
foreach ($name in @('Get-PinnedGpuCounters','Get-EventDelta')) {
    $part = $ast.Find({param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $name}, $true)
    . ([ScriptBlock]::Create($part.Extent.Text))
}
$AdapterToken = 'luid_0x00000000_0x0000d862_phys_0'
$script:case = 'ok'
function Get-Counter {
    [CmdletBinding()]
    param($Counter)
    if ($script:case -eq 'read_error') { throw 'unavailable' }
    $ded = [pscustomobject]@{ InstanceName=$AdapterToken; Path="dummy\dedicated usage"; Status=0; CookedValue=100 }
    $shared = [pscustomobject]@{ InstanceName=$AdapterToken; Path="dummy\shared usage"; Status=0; CookedValue=50 }
    if ($script:case -eq 'nan') { $ded.CookedValue = [double]::NaN }
    if ($script:case -eq 'bad_status') { $ded.Status = 3 }
    if ($script:case -eq 'missing') { return @{CounterSamples=@($ded)} }
    return @{CounterSamples=@($ded, $shared)}
}
function Get-WinEvent {
    [CmdletBinding()]
    param($LogName, [switch]$Oldest, $MaxEvents, $FilterXPath)
    if ($script:case -eq 'read_error') { throw 'unavailable' }
    if ($Oldest) { return [pscustomobject]@{ RecordId=20 } }
    if ($script:case -eq 'missing') { return }
    return [pscustomobject]@{ RecordId=50; Id=92 }
}
function Expect-Error {
    param([scriptblock]$Action)
    $failed = $false
    try { & $Action | Out-Null } catch { $failed = $true }
    if (!$failed) { throw 'missing expected failure' }
}
$result = Get-PinnedGpuCounters
if ($result.dedicated -ne 100 -or $result.shared -ne 50) { throw 'counter selection' }
if (@(Get-EventDelta System 24 24).Count -ne 0 -or @(Get-EventDelta System 24 50).Count -ne 1) {
    throw 'event delta'
}
Expect-Error { Get-EventDelta System 10 50 }
Expect-Error { Get-EventDelta System 51 50 }
foreach ($script:case in @('read_error','missing','nan','bad_status')) { Expect-Error { Get-PinnedGpuCounters } }
foreach ($script:case in @('read_error','missing')) { Expect-Error { Get-EventDelta Application 24 50 } }
'PASS PowerShell AST/probe mocks: counter status, no-match, cursor rollback and denied event reads'

$footerCheck = $ast.Find({
    param($node)
    $node -is [System.Management.Automation.Language.AssignmentStatementAst] -and $node.Left.Extent.Text -eq '$profileEnd'
}, $true)
foreach ($status in @('ok','partial','invalid')) {
    $stderrRaw = "TG4A,v2,end,status=$status,output_ns=100"
    . ([ScriptBlock]::Create($footerCheck.Extent.Text))
    $expected = if ($status -eq 'invalid') { 0 } else { 1 }
    if ($profileEnd -ne $expected) { throw "unexpected footer result for $status" }
}
$stderrRaw = 'TG4A,v1,end,status=ok,output_ns=100'
. ([ScriptBlock]::Create($footerCheck.Extent.Text))
if ($profileEnd -ne 0) { throw 'legacy footer accepted by new launcher' }

foreach ($name in @('hip4b4a_run_once.ps1','build_incremental.ps1','tests/check_launcher.ps1')) {
    $path = Join-Path (Get-Location) $name
    $contents = [System.IO.File]::ReadAllText($path)
    $bytes = [System.IO.File]::ReadAllBytes($path)
    if ($bytes[0] -ne 239 -or $bytes[1] -ne 187 -or $bytes[2] -ne 191 -or $contents.Contains([char]0xfeff)) {
        throw "BOM mismatch for $name"
    }
    $scriptAst = [System.Management.Automation.Language.Parser]::ParseFile($path, [ref]$tokens, [ref]$parseErrors)
    if ($parseErrors.Count -ne 0 -or $scriptAst.Find({
        param($node)
        $node -is [System.Management.Automation.Language.VariableExpressionAst] -and $node.VariablePath.UserPath -eq 'input'
    }, $true)) { throw "parser or reserved variable for $name" }
}
'PASS v2 footer gate, BOM and parser for all PowerShell files'
