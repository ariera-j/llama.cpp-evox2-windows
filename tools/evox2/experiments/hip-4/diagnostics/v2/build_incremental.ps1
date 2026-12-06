#requires -Version 5.1
$ErrorActionPreference = 'Stop'
& 'C:\TheRock\build\.venv\Scripts\Activate.ps1'
$env:PATH = (($env:PATH -split ';') | Where-Object { $_ -and ($_ -notmatch 'ROCm\\7\.2') }) -join ';'
$rocmRoot = (rocm-sdk path --root).Trim()
$rocmBin = (rocm-sdk path --bin).Trim()
$rocmCmake = (rocm-sdk path --cmake).Trim()
Set-Location 'C:\llama-build\automation\w4p1'
$build = @{
    BuildDir = 'build-tg4a'
    Configuration = 'Release'
    Parallel = 4
    DependencyCacheRoot = 'C:\llama-build\automation\_deps'
    ExpectedRocmSdkVersion = '10.0.0'
    AmdGpuTarget = 'gfx1151'
    RocmPath = $rocmRoot
    RocmBin = $rocmBin
    RocmCmakePath = $rocmCmake
}
& .\tools\evox2\build\Build-ROCm.ps1 @build -BuildOnly -SkipSmoke
exit $LASTEXITCODE
