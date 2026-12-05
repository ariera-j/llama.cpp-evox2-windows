#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('synthetic-periodic', 'live-host-only', 'live-strict', 'limited-gpu-64mib', 'model-experiment', 'model')][string]$Mode,
    [ValidatePattern('\A[0-9a-f]{32}\z')][string]$RunId,
    [ValidatePattern('\A[0-9a-f]{64}\z')][string]$ApprovalSha,
    [ValidatePattern('\A(?:[0-9a-f]{64})+\z')][string]$ToolHashes,
    [ValidatePattern('\A[0-9a-f]{64}\z')][string]$PythonSha,
    [ValidatePattern('\A[0-9a-f]{64}\z')][string]$PythonDllSha
)
$ErrorActionPreference = 'Stop'
if ($Mode -eq 'model') { [Console]::Error.WriteLine('HOLD: model execution is disabled'); exit 3 }
$root = 'C:\llama-build\automation\hip-i3c3-b12ea'
$python = 'C:\Python314\python.exe'
$runtime = 'C:\Python314\python314.dll'
if ($PSScriptRoot -ne $root) { throw 'Unexpected staging root.' }

function Assert-C3File([string]$Path, [string]$Expected) {
    $item = Get-Item -LiteralPath $Path -Force
    if ($item.PSIsContainer) { throw ('Not a file: ' + $Path) }
    while ($null -ne $item) {
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw ('Reparse path: ' + $Path) }
        $item = if ($item -is [IO.FileInfo]) { $item.Directory } else { $item.Parent }
    }
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ine $Expected) {
        throw ('SHA-256 mismatch: ' + $Path)
    }
}

$files = @('Invoke-HipI3C3.ps1', 'Get-HipI3PreAudit.ps1', 'Watch-HipI3C3Events.ps1',
    'hip_i3_supervisor.py', 'hip_i3_c3_contract.py', 'hip_i3_contract.py', 'hip_i3_events.py',
    'hip_i3_state.py', 'hip_i3_b1_interface.py', 'hip_i3_monitor.py', 'hip_i3_live_adapter.py',
    'hip_i3_c3_windows.py', 'hip_i3_c3_fixture.py', 'audit_hip_i3_load.py', 'audit_hip_i3_c3.py',
    'hip_i3_process_audit.py')
if ($Mode -eq 'model-experiment') { $files += 'model_load_audit.py' }
if (!$RunId -or !$ApprovalSha -or !$PythonSha -or !$PythonDllSha -or $ToolHashes.Length -ne 64 * $files.Count) {
    throw 'Required capsule and trial pins missing.'
}
Assert-C3File $python $PythonSha
Assert-C3File $runtime $PythonDllSha
for ($index = 0; $index -lt $files.Count; $index++) {
    Assert-C3File (Join-Path $root $files[$index]) ($ToolHashes.Substring(64 * $index, 64))
}
$approval = Join-Path (Join-Path $root 'approvals') ($RunId + '.json')
Assert-C3File $approval $ApprovalSha
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
& $python -I -B (Join-Path $root 'hip_i3_supervisor.py') --mode $Mode --run-id $RunId --approval $approval --approval-sha $ApprovalSha --sid $sid
exit $LASTEXITCODE
