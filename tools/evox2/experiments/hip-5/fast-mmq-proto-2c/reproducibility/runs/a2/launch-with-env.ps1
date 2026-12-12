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
  -Root 'C:\llama-build\automation\d53c2cb3r3\b5-a2' `
  -Capsule 'C:\llama-build\automation\d53c2cb3r3\b5-a2\capsule.json' `
  -Config 'C:\llama-build\automation\d53c2cb3r3\b5-a2\config.json' `
  -ApprovalSha256 '9bec2916199adf95a53fef12e5d022f820ffc1e5c612994d22f312dcdfd0cabc' `
  -ConnectionSha256 'd7c2ff484adc4c323827b7a337f510d108580737b3a4554085445280f1794fca' `
  -ExternalLease
exit $LASTEXITCODE
