#requires -Version 5.1
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSEdition -ne 'Desktop' -or $PSVersionTable.PSVersion.Major -ne 5) {
    [Console]::WriteLine('SKIP: Windows PowerShell 5.1 is required.')
    exit 0
}

$tokens = $errors = $null
$scriptPath = Join-Path $PSScriptRoot 'Invoke-HipI3C3C0A2.ps1'
$tree = [System.Management.Automation.Language.Parser]::ParseFile($scriptPath, [ref]$tokens, [ref]$errors)
if ($errors.Count -ne 0) { throw 'C0-A-2 parser errors.' }
$definition = $tree.Find({
    param($node)
    $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Invoke-C0Git'
}, $false)
. ([ScriptBlock]::Create($definition.Extent.Text))

Import-Module (Join-Path $PSScriptRoot 'standard\Evox2.Common.psm1') -Force
$cmdExe = Join-Path ([Environment]::SystemDirectory) 'cmd.exe'
$result = Invoke-Evox2NativeCapture -FilePath $cmdExe -ArgumentList @('/d', '/c', 'hip-i3c0a2-test-command-does-not-exist')
if ($result.ExitCode -eq 0 -or $result.Lines.Count -lt 1 -or $ErrorActionPreference -ne 'Stop') {
    throw 'Native stderr/nonzero did not return a complete result.'
}

$git = 'fixture-only'
$script:c0TestExit = 0
function Invoke-Evox2NativeCapture([string]$FilePath, [string[]]$ArgumentList) {
    if ($FilePath -ne $git -or $ArgumentList[-1] -ne 'C:\fixture path' -or $ArgumentList[-2] -ne '-C') {
        throw 'Arguments were split or rearranged.'
    }
    [PSCustomObject]@{ ExitCode = $script:c0TestExit; Lines = @() }
}
$lines = @(Invoke-C0Git -Worktree 'C:\fixture path' -Arguments @())
if ($lines.Count -ne 0) { throw 'Empty output was lost.' }
$script:c0TestExit = 7
$rejected = $false
try {
    $null = Invoke-C0Git -Worktree 'C:\fixture path' -Arguments @()
} catch {
    if ($_.Exception.Message -ne 'Git nonzero exit 7') { throw }
    $rejected = $true
}
if (!$rejected) { throw 'Nonzero exit was accepted.' }
[Console]::WriteLine('PASS: PowerShell 5.1 empty args, argument boundaries and native stderr/nonzero.')
