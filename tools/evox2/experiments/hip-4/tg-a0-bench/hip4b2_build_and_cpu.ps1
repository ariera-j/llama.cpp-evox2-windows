#requires -Version 5.1
$ErrorActionPreference = 'Stop'

$stage = 'C:\llama-build\automation\t4b1'
$src = Join-Path $stage 'src'
$run = Join-Path $stage 'run'
$logs = Join-Path $stage 'logs'
$benchExe = Join-Path $run 'evox2-tg-a0.exe'
if (Test-Path -LiteralPath $benchExe) {
    throw "evox2-tg-a0.exe already exists (refusing to overwrite): $benchExe"
}
New-Item -ItemType Directory -Path $src, $run, $logs -Force | Out-Null

# 1. Copy evox2-tg-a0.cpp and verify SHA-256
$cppSrc = 'C:\llama-build\_logs\codex\evox2-tg-a0.cpp'
$cppDst = Join-Path $stage 'evox2-tg-a0.cpp'
Copy-Item -LiteralPath $cppSrc -Destination $cppDst -Force
$cppSha = (Get-FileHash -LiteralPath $cppDst -Algorithm SHA256).Hash.ToLowerInvariant()
if ($cppSha -ne '3971a77d5fce46006e300e501d785274e02f2ffeea97ac1df0585d2291cff483') {
    throw "evox2-tg-a0.cpp SHA mismatch: $cppSha"
}

# 2. Extract pinned headers from w68 at ce6ce3646d7da98b028447b8f42697c78f26f897
$tarFile = Join-Path $logs 'headers.tar'
& git -C 'C:\llama-build\automation\w68' archive --format=tar -o $tarFile ce6ce3646d7da98b028447b8f42697c78f26f897 ggml/include ggml/rocmfp4/rocmfp4.h
if ($LASTEXITCODE -ne 0) { throw "git archive failed" }
& tar.exe -xf $tarFile -C $src
if ($LASTEXITCODE -ne 0) { throw "tar extract failed" }
Remove-Item -LiteralPath $tarFile -Force

# 3. Stage h3n DLL closure + rocblas (150) + hipblaslt (100) and verify SHA-256
$h3nRel = 'C:\llama-build\automation\w68\build-h3n\bin\Release'
$dllNames = @(
    'ggml-hip.dll', 'ggml-base.dll', 'ggml.dll',
    'amd_comgr.dll', 'amdhip64_7.dll', 'hipblas.dll', 'libhipblaslt.dll',
    'origami.dll', 'rocblas.dll', 'rocm_kpack.dll', 'rocsolver.dll'
)
$expectedFixed = @{
    'ggml-hip.dll'  = '0011aa3b85dd62cd117a65789e00a1156b70388c312f88bbf5495caeefbb0d37'
    'ggml-base.dll' = 'd653c5552eaaeb4682f157cc8fe3e8f1450bdf0121bd8977339bd1ddbe65df5c'
    'ggml.dll'      = '8d5e4c78cf62f9a5cb12bbf7f4384aa89a711cd7cf2618086ead4bfcca713c92'
}

$pinLines = New-Object System.Collections.Generic.List[string]
$pinLines.Add("Category`tRelPath`tBytes`tSourceSha256`tStagedSha256`tMatch")

foreach ($name in $dllNames) {
    $s = Join-Path $h3nRel $name
    $d = Join-Path $run $name
    if (-not (Test-Path -LiteralPath $s -PathType Leaf)) { throw "Missing h3n DLL: $s" }
    $sSha = (Get-FileHash -LiteralPath $s -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($expectedFixed.ContainsKey($name) -and $sSha -ne $expectedFixed[$name]) {
        throw "Fixed DLL SHA mismatch for $name : $sSha"
    }
    Copy-Item -LiteralPath $s -Destination $d -Force
    $dSha = (Get-FileHash -LiteralPath $d -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($sSha -ne $dSha) { throw "Copy SHA mismatch for $name" }
    $sz = (Get-Item -LiteralPath $d).Length
    $pinLines.Add("dll`t$name`t$sz`t$sSha`t$dSha`tTrue")
}

foreach ($tree in @('rocblas\library', 'hipblaslt\library')) {
    $srcTree = Join-Path $h3nRel $tree
    $dstTree = Join-Path $run $tree
    $files = @(Get-ChildItem -LiteralPath $srcTree -Recurse -File | Sort-Object FullName)
    foreach ($f in $files) {
        $rel = $f.FullName.Substring($h3nRel.Length + 1)
        $dstFile = Join-Path $run $rel
        $dstParent = Split-Path -Parent $dstFile
        if (-not (Test-Path -LiteralPath $dstParent)) {
            New-Item -ItemType Directory -Path $dstParent -Force | Out-Null
        }
        Copy-Item -LiteralPath $f.FullName -Destination $dstFile -Force
        $sSha = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        $dSha = (Get-FileHash -LiteralPath $dstFile -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($sSha -ne $dSha) { throw "Data tree copy SHA mismatch for $rel" }
        $pinLines.Add("data`t$rel`t$($f.Length)`t$sSha`t$dSha`tTrue")
    }
}

# 4. Import VS2022 x64 DevCmd and TheRock 10.0.0 into this process
$vsDevCmd = 'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\Common7\Tools\VsDevCmd.bat'
if (-not (Test-Path -LiteralPath $vsDevCmd)) {
    $vsDevCmd = 'C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\Tools\VsDevCmd.bat'
}
if (-not (Test-Path -LiteralPath $vsDevCmd)) {
    throw "VsDevCmd.bat not found"
}
$envLines = & cmd.exe /c "`"$vsDevCmd`" -arch=x64 -host_arch=x64 -no_logo >nul && set"
if ($LASTEXITCODE -ne 0) { throw "VsDevCmd.bat failed" }
foreach ($line in $envLines) {
    $idx = $line.IndexOf('=')
    if ($idx -gt 0) {
        $k = $line.Substring(0, $idx)
        $v = $line.Substring($idx + 1)
        [Environment]::SetEnvironmentVariable($k, $v, 'Process')
    }
}

$rocmRoot = 'C:\TheRock\build\.venv\Lib\site-packages\_rocm_sdk_devel'
$env:HIP_PATH = $rocmRoot
$env:ROCM_PATH = $rocmRoot
$env:HIP_DEVICE_LIB_PATH = Join-Path $rocmRoot 'lib\llvm\amdgcn\bitcode'
$pathParts = ($env:PATH -split ';') | Where-Object { $_ -and ($_ -notmatch 'ROCm\\7\.2') }
$env:PATH = ((Join-Path $rocmRoot 'lib\llvm\bin') + ';' + (Join-Path $rocmRoot 'bin') + ';' + ($pathParts -join ';'))

$amdClang = Join-Path $rocmRoot 'lib\llvm\bin\clang++.exe'
& $amdClang --version > (Join-Path $logs 'clang-version.txt') 2>&1

# 5. Check import libs & ggml-base.dll export
$ggmlLib = 'C:\llama-build\automation\w68\build-h3n\ggml\src\Release\ggml.lib'
$ggmlBaseLib = 'C:\llama-build\automation\w68\build-h3n\ggml\src\Release\ggml-base.lib'
& dumpbin.exe /exports (Join-Path $run 'ggml-base.dll') > (Join-Path $logs 'dumpbin-ggml-base-exports.txt') 2>&1
$expMatch = Select-String -Path (Join-Path $logs 'dumpbin-ggml-base-exports.txt') -Pattern 'rocmfp4_dequantize_row_q4_0_fast'
if (-not $expMatch) { throw "rocmfp4_dequantize_row_q4_0_fast export not found in ggml-base.dll" }
& dumpbin.exe /linkermember:1 $ggmlLib > (Join-Path $logs 'dumpbin-ggml-lib.txt') 2>&1
& dumpbin.exe /linkermember:1 $ggmlBaseLib > (Join-Path $logs 'dumpbin-ggml-base-lib.txt') 2>&1

# 6. Compile & link standalone EXE (dryrun -### first, then actual compile with 60s limit)
Set-Location -LiteralPath $stage
$benchExe = Join-Path $run 'evox2-tg-a0.exe'
$cppArgs = @(
    '--target=x86_64-pc-windows-msvc', '-std=c++17', '-O2', '-DNDEBUG',
    '-DGGML_SHARED', '-fms-runtime-lib=dll', '-ffp-contract=off',
    "-I$src\ggml\include", "-I$src\ggml\rocmfp4",
    $cppDst, $ggmlLib, $ggmlBaseLib, '-o', $benchExe
)
($amdClang + ' ' + ($cppArgs -join ' ')) | Set-Content -LiteralPath (Join-Path $logs 'build-command.txt') -Encoding UTF8

$dryOut = Join-Path $logs 'compile-dryrun.stdout.log'
$dryErr = Join-Path $logs 'compile-dryrun.stderr.log'
$pDry = Start-Process -FilePath $amdClang -ArgumentList (@('-###') + $cppArgs) -WorkingDirectory $stage -NoNewWindow -PassThru -RedirectStandardOutput $dryOut -RedirectStandardError $dryErr
$null = $pDry.Handle
if (-not $pDry.WaitForExit(30000)) { $pDry.Kill(); throw "clang++ -### timeout" }
if ($pDry.ExitCode -ne 0) { throw "clang++ -### failed with rc=$($pDry.ExitCode)" }

$swBuild = [Diagnostics.Stopwatch]::StartNew()
$cOut = Join-Path $logs 'compile.stdout.log'
$cErr = Join-Path $logs 'compile.stderr.log'
$pBuild = Start-Process -FilePath $amdClang -ArgumentList $cppArgs -WorkingDirectory $stage -NoNewWindow -PassThru -RedirectStandardOutput $cOut -RedirectStandardError $cErr
$null = $pBuild.Handle
if (-not $pBuild.WaitForExit(60000)) { $pBuild.Kill(); throw "clang++ compile/link exceeded 60s limit" }
$swBuild.Stop()
if ($pBuild.ExitCode -ne 0) { throw "clang++ compile/link failed with rc=$($pBuild.ExitCode)" }

$exeItem = Get-Item -LiteralPath $benchExe
$exeSha = (Get-FileHash -LiteralPath $benchExe -Algorithm SHA256).Hash.ToLowerInvariant()
$pinLines.Add("exe`tevox2-tg-a0.exe`t$($exeItem.Length)`t$exeSha`t$exeSha`tTrue")
$pinLines | Set-Content -LiteralPath (Join-Path $logs 'BUILD-AND-RUNTIME-PINS.tsv') -Encoding UTF8

# 7. PE / dumpbin inspection
& dumpbin.exe /headers $benchExe > (Join-Path $logs 'dumpbin-exe-headers.txt') 2>&1
& dumpbin.exe /dependents $benchExe > (Join-Path $logs 'dumpbin-exe-dependents.txt') 2>&1
& dumpbin.exe /imports $benchExe > (Join-Path $logs 'dumpbin-exe-imports.txt') 2>&1

# 8. CPU-only --help and reference (raw bytes via Start-Process -RedirectStandardOutput)
$helpOut = Join-Path $logs 'cpu-help.stdout.log'
$helpErr = Join-Path $logs 'cpu-help.stderr.log'
$pHelp = Start-Process -FilePath $benchExe -ArgumentList '--help' -WorkingDirectory $run -NoNewWindow -PassThru -RedirectStandardOutput $helpOut -RedirectStandardError $helpErr
$null = $pHelp.Handle
if (-not $pHelp.WaitForExit(30000) -or $pHelp.ExitCode -ne 0) { throw "evox2-tg-a0 --help failed rc=$($pHelp.ExitCode)" }

$refOut = Join-Path $logs 'cpu-reference.csv'
$refErr = Join-Path $logs 'cpu-reference.stderr.log'
$pRef = Start-Process -FilePath $benchExe -ArgumentList 'reference' -WorkingDirectory $run -NoNewWindow -PassThru -RedirectStandardOutput $refOut -RedirectStandardError $refErr
$null = $pRef.Handle
if (-not $pRef.WaitForExit(60000) -or $pRef.ExitCode -ne 0) { throw "evox2-tg-a0 reference failed rc=$($pRef.ExitCode)" }
$refSha = (Get-FileHash -LiteralPath $refOut -Algorithm SHA256).Hash.ToLowerInvariant()

# 9. Verify 51,200 reference rows with pinned HIP2A fixtures.py + verify_reference.py
$verOut = Join-Path $logs 'verify-reference.stdout.log'
$verErr = Join-Path $logs 'verify-reference.stderr.log'
$pVer = Start-Process -FilePath 'python.exe' -ArgumentList @('-B', 'C:\llama-build\_logs\codex\verify_reference.py', 'C:\llama-build\automation\w68\tools\evox2\hip2a\fixtures.py', $refOut) -WorkingDirectory $logs -NoNewWindow -PassThru -RedirectStandardOutput $verOut -RedirectStandardError $verErr
$null = $pVer.Handle
if (-not $pVer.WaitForExit(60000) -or $pVer.ExitCode -ne 0) { throw "verify_reference.py failed with rc=$($pVer.ExitCode)" }

# 10. Secondary RGP check (Start Menu / C:\ top-level, read-only)
$rgpExtra = @()
foreach ($r in @('C:\', 'C:\ProgramData\Microsoft\Windows\Start Menu\Programs')) {
    if (Test-Path -LiteralPath $r) {
        $rgpExtra += @(Get-ChildItem -LiteralPath $r -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'Radeon|RGP|Developer' } | Select-Object -ExpandProperty FullName)
    }
}

$summary = [ordered]@{
    build_ms = [int]$swBuild.ElapsedMilliseconds
    exe_path = $benchExe
    exe_size = $exeItem.Length
    exe_sha256 = $exeSha
    staged_pins_count = ($pinLines.Count - 1)
    cpu_ref_sha256 = $refSha
    verify_ref_stdout = (Get-Content -LiteralPath $verOut -Raw).Trim()
    rgp_extra_hits = $rgpExtra
}
$summary | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $logs 'build-and-cpu-summary.json') -Encoding UTF8
$summary | ConvertTo-Json -Depth 4
