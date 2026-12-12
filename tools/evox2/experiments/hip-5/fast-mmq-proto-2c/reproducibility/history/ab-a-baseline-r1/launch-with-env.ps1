$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
[System.Environment]::SetEnvironmentVariable('PATH', 'C:\llama-build\automation\d53r11c\runtime;C:\windows\system32;C:\windows', 'Process')
[System.Environment]::SetEnvironmentVariable('HIP_PATH', 'C:\TheRock\build\.venv\Lib\site-packages\_rocm_sdk_devel', 'Process')
[System.Environment]::SetEnvironmentVariable('ROCM_PATH', 'C:\TheRock\build\.venv\Lib\site-packages\_rocm_sdk_devel', 'Process')
[System.Environment]::SetEnvironmentVariable('HIP_DEVICE_LIB_PATH', 'C:\TheRock\build\.venv\Lib\site-packages\_rocm_sdk_devel\lib\llvm\amdgcn\bitcode', 'Process')
[System.Environment]::SetEnvironmentVariable('ROCBLAS_TENSILE_LIBPATH', 'C:\llama-build\automation\d53r11c\runtime\rocblas\library\gfx1151', 'Process')
[System.Environment]::SetEnvironmentVariable('HIPBLASLT_TENSILE_LIBPATH', 'C:\llama-build\automation\d53r11c\runtime\hipblaslt\library', 'Process')
& 'C:\llama-build\automation\d53c2cb3r3\candidate-source\live\Invoke-PpConnection.ps1' `
  -Python 'C:\Python314\python.exe' `
  -PythonSha256 'e67f33a86fc64a07798a136af126f38a8e0d3c0a25787c635fb1678c2b66b12a' `
  -Root 'C:\llama-build\automation\d53c2cb3r3\ab-a-baseline-r1' `
  -Capsule 'C:\llama-build\automation\d53c2cb3r3\ab-a-baseline-r1\capsule.json' `
  -Config 'C:\llama-build\automation\d53c2cb3r3\ab-a-baseline-r1\config.json' `
  -ApprovalSha256 'f6d3d7b2d900c3bfef504200f43332b81916d6585877bc3d6b4a1d1423a9953a' `
  -ConnectionSha256 'fff0015e9ba02cf10aa6563b7354bc772d62e074d03e5f74e787f628c05d7538' `
  -ExternalLease
exit $LASTEXITCODE
