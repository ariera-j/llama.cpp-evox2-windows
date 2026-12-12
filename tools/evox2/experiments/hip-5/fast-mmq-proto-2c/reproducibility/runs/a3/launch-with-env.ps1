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
  -Root 'C:\llama-build\automation\d53c2cb3r3\b5-a3' `
  -Capsule 'C:\llama-build\automation\d53c2cb3r3\b5-a3\capsule.json' `
  -Config 'C:\llama-build\automation\d53c2cb3r3\b5-a3\config.json' `
  -ApprovalSha256 '58505f1f6f05045ac39ad59c5c0b0d266f9f108a735da65e7c3089f22d4f087a' `
  -ConnectionSha256 '3bbe513cfe45615af95d2ba6304b997c59b2aba2d7a346efc5b5efa49b3dc3c1' `
  -ExternalLease
exit $LASTEXITCODE
