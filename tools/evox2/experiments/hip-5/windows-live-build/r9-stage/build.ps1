$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$base='C:\llama-build\automation\d53r9c'
if ($PSScriptRoot -cne $base) { throw 'Unexpected PP-A0 build stage' }
$log=Join-Path $base 'Build'
New-Item -ItemType Directory -Path $log | Out-Null
$utf8=[Text.UTF8Encoding]::new($false)
function Save([string]$Name,$Value) {
    [IO.File]::WriteAllText((Join-Path $log $Name),(ConvertTo-Json -InputObject $Value -Depth 12 -Compress),$utf8)
}

function Mark([string]$Step,[string]$Phase) {
    $row=[ordered]@{utc=[DateTime]::UtcNow.ToString('o');pid=$PID;step=$Step;phase=$Phase}
    $line=ConvertTo-Json -Compress -InputObject $row
    [IO.File]::AppendAllText((Join-Path $log 'markers.jsonl'),$line+[Environment]::NewLine,$utf8)
    [Console]::WriteLine($line)
}
function Need($Condition,[string]$Message) {
    if (-not $Condition) { throw $Message }
}
function Inspect([string]$Path) {
    $file=Get-Item -LiteralPath $Path
    Need (-not ($file.Attributes -band [IO.FileAttributes]::ReparsePoint)) "Unexpected reparse file: $Path"
    return [ordered]@{path=$file.FullName;bytes=$file.Length;sha256=(Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()}
}
function Check-Pin([string]$Path,[long]$Bytes,[string]$Sha) {
    $pin=Inspect $Path
    Need ($pin.bytes -eq $Bytes -and $pin.sha256 -ceq $Sha) "Pin mismatch: $Path"
    return $pin
}
function Native([string]$Label,[string]$Exe,[string[]]$Arguments,[int]$LimitMilliseconds=15000) {
    $stdout=Join-Path $log ($Label+'.stdout')
    $stderr=Join-Path $log ($Label+'.stderr')
    $record=[ordered]@{argv=@($Exe)+$Arguments;start=[DateTime]::UtcNow.ToString('o');forced=$false}
    Mark $Label 'begin'
    $timer=[Diagnostics.Stopwatch]::StartNew()
    $process=$null
    try {
        $quoted=@($Arguments | ForEach-Object {if ($_ -match '\s') { '"' + $_ + '"' } else { $_ }})
        $process=Start-Process -FilePath $Exe -ArgumentList $quoted -WorkingDirectory $log -PassThru -NoNewWindow -RedirectStandardOutput $stdout -RedirectStandardError $stderr
        $null=$process.Handle
        $record.pid=$process.Id
        $record.creation_filetime=[string]$process.StartTime.ToUniversalTime().ToFileTimeUtc()
        Save ($Label+'-start.json') $record
        if (-not $process.WaitForExit($LimitMilliseconds)) {
            $record.forced=$true
            $process.Kill()
            $record.released=$process.WaitForExit(3000)
            throw "Deadline exceeded: $Label"
        }
        $record.released=$true
        $record.exit=$process.ExitCode
        Need ($process.ExitCode -eq 0) "Native exit $($process.ExitCode): $Label"
    } finally {
        if ($process) { $process.Dispose() }
        $record.elapsed_ms=$timer.Elapsed.TotalMilliseconds
        $record.end=[DateTime]::UtcNow.ToString('o')
        Save ($Label+'-process.json') $record
        Mark $Label $(if ($record.exit -eq 0) {'end'} else {'hold'})
    }
}
$state=[ordered]@{pid=$PID;creation_filetime=[string](Get-Process -Id $PID).StartTime.ToUniversalTime().ToFileTimeUtc();static_b5=$false;b6=$false;stage=$base;begin=[DateTime]::UtcNow.ToString('o')}
Save 'start.json' $state
try {
    Mark 'build-admission' 'begin'
    Need ($PSVersionTable.PSVersion.Major -eq 5 -and $PSVersionTable.PSVersion.Minor -eq 1) 'PowerShell 5.1 required'
    $tokens=$null;$errors=$null
    $null=[System.Management.Automation.Language.Parser]::ParseFile($PSCommandPath,[ref]$tokens,[ref]$errors)
    Need ($errors.Count -eq 0) ('Parser failure: '+($errors -join ' '))
    $pre=ConvertFrom-Json ([IO.File]::ReadAllText((Join-Path $base 'Preflight\decision.json'),$utf8))
    $rec=ConvertFrom-Json ([IO.File]::ReadAllText((Join-Path $base 'Recovery-Approved\decision.json'),$utf8))
    Need ($pre.gate -and $rec.gate -and $rec.samples.Count -eq 3) 'No verified recovery gate'
    $boot=Get-WinEvent -FilterHashtable @{LogName='System';ProviderName='Microsoft-Windows-Kernel-General';Id=12} -MaxEvents 1
    Need ($boot.RecordId -eq $rec.before.boot_record -and [string]$boot.ToXml() -ceq $rec.before.boot_xml) 'Boot changed after recovery'
    $repo='C:\llama-build\automation\llama.cpp-evox2-windows'
    Import-Module (Join-Path $repo 'tools\evox2\lib\Evox2.Common.psm1') -Force
    Import-Module (Join-Path $repo 'tools\evox2\benchmark\Evox2.Memory.psm1') -Force
    $pm=Get-Evox2PModeMetadata
    $mem=Get-Evox2SystemMemory
    Save 'build-admission.json' ([ordered]@{boot=$boot.RecordId;pmode=$pm;memory=$mem})
    Need ($pm.ProbeSucceeded -and $pm.MethodId -eq 2 -and $pm.Mode -ceq 'Performance' -and
        $mem.Available -ge 16GB -and ($mem.CommitLimit-$mem.Commit) -ge 16GB) 'Current build admission HOLD'
    $active=@(Get-Process | Where-Object {$_.ProcessName -match '^(llama|evox2-|ninja$|cmake$|clang|cl$|link$|lld-link$|dumpbin$|MSBuild$|ro_gpu_qual_probe|wddm-|adlx)'})
    Need ($active.Count -eq 0) 'Concurrent build or GPU process'
    Mark 'build-admission' 'end'
    Mark 'fixed-inputs' 'begin'
    $src=Join-Path $base 'pp-source'
    $include=Join-Path $base 'ggml-include'
    $runtime=Join-Path $base 'runtime'
    $sourceRoot='C:\llama-build\automation\w68'
    $h3n=Join-Path $sourceRoot 'build-h3n\bin\Release'
    $sourceSha='ce6ce3646d7da98b028447b8f42697c78f26f897'
    $head=git -C $sourceRoot rev-parse HEAD
    Need ($LASTEXITCODE -eq 0 -and $head -ceq $sourceSha) 'h3n source HEAD mismatch'
    $dirty=@(git -C $sourceRoot --no-optional-locks status --porcelain)
    Need ($LASTEXITCODE -eq 0 -and $dirty.Count -eq 0) 'h3n worktree changes'
    $pins=Join-Path $base 'build-inputs.tsv'
    Need ((Inspect $pins).sha256 -ceq '7f7913d55d1d6cfef645ba1cdc3f09d7fa823ce09c6acf8b818d84b3bf238a32') 'R8 build input pin manifest mismatch'
    $verifiedPins=@(foreach ($row in Import-Csv -LiteralPath $pins -Delimiter "`t") {
        Check-Pin (Join-Path $base $row.relative_path) ([long]$row.bytes) $row.sha256
    })
    $abiPath=Join-Path $base 'static-b5-audit.json'
    $abi=ConvertFrom-Json ([IO.File]::ReadAllText($abiPath,$utf8))
    Need ($abi.observed_runtime_files -eq 261 -and $abi.dll -eq 11 -and $abi.data -eq 250 -and
        $abi.ggml_import_lib_export_owners.PSObject.Properties.Name.Count -eq 39 -and
        $abi.dynamic_hip_entry -ceq 'ggml_backend_init') 'R8 ABI result identity mismatch'
    $prior=ConvertFrom-Json ([IO.File]::ReadAllText((Join-Path $base 'hip4b2-build-pins.json'),$utf8))
    $state.h3n_manifest=Check-Pin (Join-Path $h3n 'evox2-build.json') $prior.build_manifest.size $prior.build_manifest.sha256
    Need ($state.h3n_manifest.sha256 -ceq $abi.h3n_build_manifest_sha256) 'R8 ABI manifest provenance mismatch'
    [IO.File]::Copy($state.h3n_manifest.path,(Join-Path $log 'h3n-evox2-build.json'),$false)
    $cache=Join-Path $sourceRoot 'build-h3n\CMakeCache.txt'
    $cacheRows=@(Select-String -LiteralPath $cache -Pattern '^(AMDGPU_TARGETS|GGML_HIP|GGML_HIP_[A-Z0-9_]+|BUILD_SHARED_LIBS|CMAKE_CONFIGURATION_TYPES):' | ForEach-Object {$_.Line})
    Need (@($cacheRows | Where-Object {$_ -match '^AMDGPU_TARGETS:[^=]+=gfx1151$'}).Count -eq 1) 'h3n gfx1151 cache mismatch'
    Save 'h3n-cache.json' $cacheRows
    $headers=@(foreach ($pin in @(
        @('ggml.h',110573,'af2e60f89e8345415e79ee5719c877864751f953ba4e8e4cbe094ebf3f6a46eb'),
        @('ggml-backend.h',29047,'34464da4b46314c710cd634626578c6f2a6811431d41eddaf5e8aa77082fea2a'),
        @('ggml-alloc.h',3689,'d114067f9099c4a0e2bbc0625c676d4894d9cf0ea27168ee072c7de0e71bb51d')
    )) {
        $object=git -C $sourceRoot rev-parse "${sourceSha}:ggml/include/$($pin[0])"
        Need ($LASTEXITCODE -eq 0) 'Pinned header Git object missing'
        $copy=Check-Pin (Join-Path $include $pin[0]) $pin[1] $pin[2]
        $staged=git -C $sourceRoot hash-object --no-filters $copy.path
        Need ($LASTEXITCODE -eq 0 -and $staged -ceq $object) "Header Git blob mismatch: $($pin[0])"
        [ordered]@{file=$copy;blob=$object}
    })
    $libs=@(foreach ($pin in @($prior.libs.'ggml.lib'[0],$prior.libs.'ggml-base.lib'[0])) {
        Check-Pin $pin.path $pin.size $pin.sha256
    })
    $list=@(Import-Csv -LiteralPath (Join-Path $src 'h3n-expected-runtime.tsv') -Delimiter "`t")
    Need ($list.Count -eq 261 -and @($list|Where-Object category -eq 'dll').Count -eq 11 -and @($list|Where-Object category -eq 'data').Count -eq 250) 'Unexpected runtime inventory counts'
    New-Item -ItemType Directory -Path $runtime | Out-Null
    $rows=@(foreach ($row in $list) {
        $name=$row.relative_path
        Need ($name -match '^(?:[A-Za-z0-9_-]+\.dll|(?:rocblas|hipblaslt)\\library\\[A-Za-z0-9_.\\-]+)$' -and
            $name -notmatch '(?:^|\\)\.\.?(?:\\|$)') "Invalid inventory path: $name"
        $from=Check-Pin (Join-Path $h3n $name) ([long]$row.bytes) $row.sha256
        $dest=Join-Path $runtime $name
        $null=[IO.Directory]::CreateDirectory((Split-Path -Parent $dest))
        [IO.File]::Copy($from.path,$dest,$false)
        $to=Check-Pin $dest ([long]$row.bytes) $row.sha256
        [pscustomobject][ordered]@{category=$row.category;relative_path=$name;bytes=$to.bytes;source=$from.path;source_sha256=$from.sha256;stage=$to.path;stage_sha256=$to.sha256}
    })
    $rows|Export-Csv -LiteralPath (Join-Path $log 'runtime-pins.tsv') -Delimiter "`t" -NoTypeInformation -Encoding UTF8
    $observed=@(Get-ChildItem -LiteralPath $runtime -Recurse -Force -File | ForEach-Object {$_.FullName.Substring($runtime.Length+1)})
    Need ($observed.Count -eq 261 -and @(Compare-Object ($list.relative_path | Sort-Object) ($observed | Sort-Object)).Count -eq 0) 'Runtime closure mismatch'

    Mark 'fixed-inputs' 'end'
    Mark 'toolchain' 'begin'
    $vsDevCmd='C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\Common7\Tools\VsDevCmd.bat'
    $envLines=& cmd.exe /c "`"$vsDevCmd`" -arch=x64 -host_arch=x64 -no_logo >nul && set"
    Need ($LASTEXITCODE -eq 0) 'VsDevCmd failed'
    foreach ($line in $envLines) {
        $idx=$line.IndexOf('=')
        if ($idx -gt 0) {
            [Environment]::SetEnvironmentVariable($line.Substring(0,$idx),$line.Substring($idx+1),'Process')
        }
    }
    Need ($env:VSCMD_ARG_HOST_ARCH -eq 'x64' -and $env:VSCMD_ARG_TGT_ARCH -eq 'x64' -and
        $env:VCToolsVersion -eq '14.44.35207' -and $env:WindowsSDKVersion.TrimEnd('\') -eq '10.0.26100.0') 'VC/SDK environment pin mismatch'
    $rocm='C:\TheRock\build\.venv\Lib\site-packages\_rocm_sdk_devel'
    $env:HIP_PATH=$rocm
    $env:ROCM_PATH=$rocm
    $env:HIP_DEVICE_LIB_PATH=Join-Path $rocm 'lib\llvm\amdgcn\bitcode'
    $env:PATH=((Join-Path $rocm 'lib\llvm\bin')+';'+(Join-Path $rocm 'bin')+';'+
        (($env:PATH -split ';' | Where-Object {$_ -and $_ -notmatch 'ROCm\\7\.2'}) -join ';'))
    $compiler=Join-Path $rocm 'lib\llvm\bin\clang++.exe'
    $dumpbin=Join-Path $env:VCToolsInstallDir 'bin\Hostx64\x64\dumpbin.exe'
    $linker=Join-Path $rocm 'lib\llvm\bin\lld-link.exe'
    $sdkLib=Join-Path $env:WindowsSdkDir 'Lib\10.0.26100.0\um\x64\bcrypt.lib'
    $bcrypt=Inspect $sdkLib
    Native 'clang-version' $compiler @('--version')
    Need ((Get-Content -Raw (Join-Path $log 'clang-version.stdout')) -match '23\.0\.0git') 'Clang version mismatch'
    Mark 'toolchain' 'end'
    Mark 'compile-argv' 'begin'
    $proposed=[ordered]@{PATH=($runtime+';'+[Environment]::SystemDirectory+';'+$env:SystemRoot);HIP_PATH=$rocm;ROCM_PATH=$rocm;
        HIP_DEVICE_LIB_PATH=$env:HIP_DEVICE_LIB_PATH;ROCBLAS_TENSILE_LIBPATH=(Join-Path $runtime 'rocblas\library\gfx1151');
        HIPBLASLT_TENSILE_LIBPATH=(Join-Path $runtime 'hipblaslt\library');GGML_CUDA_DISABLE_GRAPHS='1'}
    $state.static_b5=$true
    $state.runtime_count=$rows.Count
    $state.abi_symbols=$abi.ggml_import_lib_export_owners.PSObject.Properties.Name.Count
    $exe=Join-Path $runtime 'evox2-pp-a0.exe'
    Need (-not (Test-Path -LiteralPath $exe)) 'Independent EXE already exists'
    $cpp=@('fixture.cpp','main.cpp','report.cpp','gpu.cpp' | ForEach-Object {Join-Path $src $_})
    $argv=@('--target=x86_64-pc-windows-msvc','-std=c++17','-O2','-DNDEBUG','-DGGML_SHARED','-DPP_A0_WINDOWS_GPU','-fms-runtime-lib=dll','-ffp-contract=off',("-I"+$include))+
        $cpp+@($libs[0].path,$libs[1].path,$bcrypt.path,'-o',$exe)
    $manifest=[ordered]@{source_sha=$sourceSha;main_sha=$pre.main;product_sha=$pre.toolchain.product;runtime_inventory='runtime-pins.tsv';
        checked_inputs=$verifiedPins;headers=$headers;import_libs=$libs;abi_reused=(Inspect $abiPath);runtime_count=$rows.Count;
        compiler=(Inspect $compiler);linker=(Inspect $linker);dumpbin=(Inspect $dumpbin);windows_sdk=$env:WindowsSDKVersion;
        vc_tools=$env:VCToolsVersion;bcrypt_sdk_lib=$bcrypt;h3n_manifest=$state.h3n_manifest;compile_argv=@($compiler)+$argv;
        build_environment=[ordered]@{PATH=$env:PATH;LIB=$env:LIB;INCLUDE=$env:INCLUDE;HIP_PATH=$env:HIP_PATH;ROCM_PATH=$env:ROCM_PATH};
        proposed_runtime_env=$proposed;runtime_executable_launched=$false}
    Save 'PP-A0-BUILD-MANIFEST.json' $manifest
    $env:TEMP=Join-Path $base 'compile-temp'
    $env:TMP=$env:TEMP
    New-Item -ItemType Directory -Path $env:TEMP | Out-Null
    Mark 'compile-argv' 'end'
    Native 'compile-dryrun' $compiler (@('-###')+$argv) 30000
    Mark 'dry-run-validation' 'begin'
    $dry=[IO.File]::ReadAllText((Join-Path $log 'compile-dryrun.stderr')).Replace('\\','\')
    $required=@('x86_64-pc-windows-msvc','--dependent-lib=msvcrt','10.0.26100.0','PP_A0_WINDOWS_GPU','GGML_SHARED',
        $linker.Substring(0,$linker.Length-4),$libs[0].path,$libs[1].path,$bcrypt.path,$exe)+$cpp
    foreach ($token in $required) {
        Need ($dry.IndexOf($token,[StringComparison]::OrdinalIgnoreCase) -ge 0) "Dry-run is missing $token"
    }
    Need (-not (Test-Path -LiteralPath $exe)) 'Dry-run unexpectedly created the EXE'
    Mark 'dry-run-validation' 'end'
    Native 'compile' $compiler $argv 60000
    Mark 'exe-hash' 'begin'
    $manifest.exe=Inspect $exe
    Mark 'exe-hash' 'end'
    Save 'PP-A0-BUILD-MANIFEST.json' $manifest
    Native 'exe-headers' $dumpbin @('/headers',$exe)
    Native 'exe-imports' $dumpbin @('/imports',$exe)
    Native 'exe-dependents' $dumpbin @('/dependents',$exe)
    Mark 'pe-validation' 'begin'
    $header=Get-Content -Raw (Join-Path $log 'exe-headers.stdout')
    $imports=Get-Content -Raw (Join-Path $log 'exe-imports.stdout')
    $dependencies=Get-Content -Raw (Join-Path $log 'exe-dependents.stdout')
    Need ($header -match '(?i)8664 machine \(x64\)' -and $header -match '(?i)20B magic.*PE32\+') 'EXE is not PE/x64'
    Need ($imports -match '(?i)ggml\.dll' -and $imports -match '(?i)ggml-base\.dll' -and
        $dependencies -match '(?i)VCRUNTIME|MSVCP|ucrt' -and
        $imports -notmatch '(?i)(?:ggml-hip|amdhip[^\s]*|hipblas|rocblas)\.dll') 'EXE CRT or direct HIP dependency mismatch'
    $manifest.static_validation=[ordered]@{pe='PE32+ x64';headers='exe-headers.stdout';imports='exe-imports.stdout';dependents='exe-dependents.stdout';direct_hip_import=$false}
    Save 'PP-A0-BUILD-MANIFEST.json' $manifest
    $state.exe=$manifest.exe
    $state.b6=$true
    Mark 'pe-validation' 'end'
    Mark 'build' 'end'
} catch {
    $state.error=[ordered]@{id=$_.FullyQualifiedErrorId;message=$_.Exception.Message;stack=$_.ScriptStackTrace}
    [IO.File]::WriteAllText((Join-Path $log 'phase.stderr'),($_ | Out-String),$utf8)
    [Console]::Error.WriteLine($_.Exception.Message)
    Mark 'build' 'hold'
}
$state.end=[DateTime]::UtcNow.ToString('o')
$state.exit=if ($state.b6) {0} else {23}
Save 'decision.json' $state
[Console]::WriteLine((ConvertTo-Json -InputObject $state -Depth 12 -Compress))
exit $state.exit
