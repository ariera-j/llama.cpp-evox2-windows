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
  -Root 'C:\llama-build\automation\d53c2cb3r3\b5-b3' `
  -Capsule 'C:\llama-build\automation\d53c2cb3r3\b5-b3\capsule.json' `
  -Config 'C:\llama-build\automation\d53c2cb3r3\b5-b3\config.json' `
  -ApprovalSha256 '50408e5332ab44b96492f7c34fbbe8010cad97e3c542adeac6ec0d9fd41d7453' `
  -ConnectionSha256 '5da323cd226d798089183aee9a21a5bcbd023b873b22d042c807dcb18b7b2ddb' `
  -ExternalLease
exit $LASTEXITCODE
