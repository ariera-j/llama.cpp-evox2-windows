#requires -Version 5.1
param(
    [Parameter(Mandatory)][string]$Python,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$PythonSha256,
    [Parameter(Mandatory)][string]$Root,
    [Parameter(Mandatory)][string]$Capsule,
    [Parameter(Mandatory)][string]$Config,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$ApprovalSha256,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$ConnectionSha256
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$binary = Get-Item -LiteralPath $Python
if ($binary.Name -ine 'python.exe' -or $binary.Attributes -band [IO.FileAttributes]::ReparsePoint -or
    (Get-FileHash -LiteralPath $binary.FullName -Algorithm SHA256).Hash -ine $PythonSha256) {
    throw 'Pinned Python identity mismatch'
}
$launcher = [Diagnostics.Process]::GetCurrentProcess()
try {
    $env:PP_A0_LAUNCH_PID = [string]$launcher.Id
    $env:PP_A0_LAUNCH_FILETIME = [string]$launcher.StartTime.ToUniversalTime().ToFileTimeUtc()
} finally {
    $launcher.Dispose()
}
$connector = Join-Path $PSScriptRoot 'connect.py'
& $binary.FullName -B $connector $Root $Capsule $Config --approval-sha256 $ApprovalSha256 --connection-sha256 $ConnectionSha256
exit $LASTEXITCODE
