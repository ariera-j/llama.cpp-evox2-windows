#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidatePattern('\A[0-9a-f]{32}\z')][string]$RunId,
    [Parameter(Mandatory)][ValidatePattern('\A[0-9a-f]{64}\z')][string]$ApprovalSha,
    [Parameter(Mandatory)][ValidatePattern('\A[0-9a-f]{576}\z')][string]$ToolHashes,
    [Parameter(Mandatory)][ValidatePattern('\A[0-9a-f]{64}\z')][string]$PythonSha,
    [Parameter(Mandatory)][ValidatePattern('\A[A-Za-z]:\\[A-Za-z0-9_.\\-]+\.exe\z')][string]$PythonExe
)
$ErrorActionPreference = 'Stop'
$root = 'C:\llama-build\automation\hip-i3b2'
if ($PSScriptRoot -ne $root) { throw 'Unexpected staging path.' }
$entry = Join-Path $root 'windows_dummy_fault_harness.py'
$files = @('Invoke-HipI3LoadSupervisor.ps1', 'hip_i3_supervisor.py', 'hip_i3_contract.py',
    'hip_i3_events.py', 'hip_i3_state.py', 'dummy_child.py', 'Get-HipI3PreAudit.ps1',
    'Invoke-HipI3DummyFaultHarness.ps1', 'windows_dummy_fault_harness.py')
if ((Get-FileHash -LiteralPath $PythonExe -Algorithm SHA256).Hash -ine $PythonSha) {
    throw 'Python SHA-256 mismatch.'
}
for ($index = 0; $index -lt $files.Count; $index++) {
    $file = Join-Path $root $files[$index]
    $hash = $ToolHashes.Substring(64 * $index, 64)
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ine $hash) {
        throw ('Tool SHA-256 mismatch: ' + $file)
    }
}
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
& $PythonExe -I -B $entry windows-worker --run-id $RunId --approval-sha $ApprovalSha --sid $sid
exit $LASTEXITCODE
