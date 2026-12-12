$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$winRoot = 'C:\llama-build\automation\d53c2cb3r3\ab-a-baseline-r1'
$capPath = "$winRoot\capsule.json"
$cfgPath = "$winRoot\config.json"
$bqPath  = "$winRoot\boot-qualification.json"
$capSha  = 'f6d3d7b2d900c3bfef504200f43332b81916d6585877bc3d6b4a1d1423a9953a'
$cfgSha  = 'fff0015e9ba02cf10aa6563b7354bc772d62e074d03e5f74e787f628c05d7538'
$bqSha   = '1b4c4b45b71dd2da82cc7f8ab9b7ea498aad454b275170f06618b48d558d8128'
$pyExe   = 'C:\Python314\python.exe'
$pySha   = 'e67f33a86fc64a07798a136af126f38a8e0d3c0a25787c635fb1678c2b66b12a'
$runPp   = 'C:\llama-build\automation\d53c2cb3r3\candidate-source\r1\run_pp.py'
$invConn = 'C:\llama-build\automation\d53c2cb3r3\candidate-source\live\Invoke-PpConnection.ps1'

if ((Get-FileHash -LiteralPath $capPath -Algorithm SHA256).Hash.ToLowerInvariant() -ne $capSha) { throw 'capsule sha mismatch' }
if ((Get-FileHash -LiteralPath $cfgPath -Algorithm SHA256).Hash.ToLowerInvariant() -ne $cfgSha) { throw 'config sha mismatch' }
if ((Get-FileHash -LiteralPath $bqPath -Algorithm SHA256).Hash.ToLowerInvariant() -ne $bqSha) { throw 'bq sha mismatch' }

$sysPre = [long](Get-WinEvent -LogName System -MaxEvents 1).RecordId
$appPre = [long](Get-WinEvent -LogName Application -MaxEvents 1).RecordId
Write-Output "PRE_CURSORS System=$sysPre Application=$appPre"
if ($sysPre -ne 75226 -or $appPre -ne 49458) {
    throw "Cursor drift before run: expected=(75226,49458) actual=($sysPre,$appPre)"
}

$savedEnv = @{}
foreach ($k in @('PATH','HIP_PATH','ROCM_PATH','HIP_DEVICE_LIB_PATH','ROCBLAS_TENSILE_LIBPATH','HIPBLASLT_TENSILE_LIBPATH')) {
    $savedEnv[$k] = [System.Environment]::GetEnvironmentVariable($k, 'Process')
}
[System.Environment]::SetEnvironmentVariable('PATH', 'C:\llama-build\automation\d53r11c\runtime;C:\windows\system32;C:\windows', 'Process')
[System.Environment]::SetEnvironmentVariable('HIP_PATH', 'C:\TheRock\build\.venv\Lib\site-packages\_rocm_sdk_devel', 'Process')
[System.Environment]::SetEnvironmentVariable('ROCM_PATH', 'C:\TheRock\build\.venv\Lib\site-packages\_rocm_sdk_devel', 'Process')
[System.Environment]::SetEnvironmentVariable('HIP_DEVICE_LIB_PATH', 'C:\TheRock\build\.venv\Lib\site-packages\_rocm_sdk_devel\lib\llvm\amdgcn\bitcode', 'Process')
[System.Environment]::SetEnvironmentVariable('ROCBLAS_TENSILE_LIBPATH', 'C:\llama-build\automation\d53r11c\runtime\rocblas\library\gfx1151', 'Process')
[System.Environment]::SetEnvironmentVariable('HIPBLASLT_TENSILE_LIBPATH', 'C:\llama-build\automation\d53r11c\runtime\hipblaslt\library', 'Process')

$checkOut = & $pyExe -B $runPp check $winRoot $capPath --approval-sha256 $capSha 2>&1
$checkRc = $LASTEXITCODE

foreach ($k in $savedEnv.Keys) {
    [System.Environment]::SetEnvironmentVariable($k, $savedEnv[$k], 'Process')
}
Write-Output ("CHECK_EXIT=" + $checkRc + " " + ($checkOut -join ' '))
if ($checkRc -ne 0) { throw "Official check failed: $checkRc" }
