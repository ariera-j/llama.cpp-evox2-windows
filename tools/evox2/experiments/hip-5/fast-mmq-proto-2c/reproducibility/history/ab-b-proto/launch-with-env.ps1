$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
[System.Environment]::SetEnvironmentVariable('PATH', 'C:\llama-build\automation\d53c2cb\runtime;C:\windows\system32;C:\windows', 'Process')
[System.Environment]::SetEnvironmentVariable('HIP_PATH', 'C:\TheRock\build\.venv\Lib\site-packages\_rocm_sdk_devel', 'Process')
[System.Environment]::SetEnvironmentVariable('ROCM_PATH', 'C:\TheRock\build\.venv\Lib\site-packages\_rocm_sdk_devel', 'Process')
[System.Environment]::SetEnvironmentVariable('HIP_DEVICE_LIB_PATH', 'C:\TheRock\build\.venv\Lib\site-packages\_rocm_sdk_devel\lib\llvm\amdgcn\bitcode', 'Process')
[System.Environment]::SetEnvironmentVariable('ROCBLAS_TENSILE_LIBPATH', 'C:\llama-build\automation\d53c2cb\runtime\rocblas\library\gfx1151', 'Process')
[System.Environment]::SetEnvironmentVariable('HIPBLASLT_TENSILE_LIBPATH', 'C:\llama-build\automation\d53c2cb\runtime\hipblaslt\library', 'Process')
& 'C:\llama-build\automation\d53c2cb3r3\candidate-source\live\Invoke-PpConnection.ps1' `
  -Python 'C:\Python314\python.exe' `
  -PythonSha256 'e67f33a86fc64a07798a136af126f38a8e0d3c0a25787c635fb1678c2b66b12a' `
  -Root 'C:\llama-build\automation\d53c2cb3r3\ab-b-proto' `
  -Capsule 'C:\llama-build\automation\d53c2cb3r3\ab-b-proto\capsule.json' `
  -Config 'C:\llama-build\automation\d53c2cb3r3\ab-b-proto\config.json' `
  -ApprovalSha256 '4ed26e64f0b7216318d4b38de246debe5fcbc2062643ce8d51669db5bfdbaa9f' `
  -ConnectionSha256 '10d40097d70018dd2a3d306daf5889eaa92012666722a37526e5ef7048205cf7' `
  -ExternalLease
exit $LASTEXITCODE
