param([Parameter(Mandatory=$true,Position=0)][ValidateSet('Recovery','Contrast','Preflight')][string]$Phase)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$base='C:\llama-build\automation\d53r9c'
if ($PSScriptRoot -cne $base) { throw 'Unexpected diagnostic path' }
$log=Join-Path $base $Phase
New-Item -ItemType Directory -Path $log -ErrorAction Stop | Out-Null
$started=[Diagnostics.Process]::GetCurrentProcess()
try { $filetime=[string]$started.StartTime.ToUniversalTime().ToFileTimeUtc() } finally { $started.Dispose() }
$env:PP_R5_PARENT_FILETIME=$filetime
$utf8=[Text.UTF8Encoding]::new($false)
[IO.File]::WriteAllText((Join-Path $log 'start.json'),(ConvertTo-Json -Compress -InputObject @{phase=$Phase;pid=$PID;filetime=$filetime;utc=[DateTime]::UtcNow.ToString('o')}),$utf8)
[Console]::WriteLine('START '+$Phase+' '+$PID+' '+$filetime)
$result=[ordered]@{phase=$Phase;gate=$false;pid=$PID;filetime=$filetime}
try {
    if ($PSVersionTable.PSVersion.Major -ne 5 -or $PSVersionTable.PSVersion.Minor -ne 1) { throw 'PS5.1 required' }
    foreach ($path in @('phase.ps1','gpu.ps1')) {
        $tokens=$null; $errors=$null
        $null=[System.Management.Automation.Language.Parser]::ParseFile((Join-Path $base $path),[ref]$tokens,[ref]$errors)
        if ($errors.Count -ne 0) { throw ('Parser failure: '+($errors -join ' ')) }
    }
    $result.parser='ok'
    $repo='C:\llama-build\automation\llama.cpp-evox2-windows'
    $main='3a49cad66f5e74b0e0199a852da879e1cff8504e'
    $origin=& git -C $repo rev-parse refs/remotes/origin/main
    if ($LASTEXITCODE -ne 0 -or $origin -cne $main) { throw 'Fixed main mismatch' }
    foreach ($path in @('docs/evox2/automation/AGENT-RULES.md','docs/evox2/automation/RUNBOOK.md','docs/evox2/automation/KNOWN-ISSUES.md')) {
        $null=& git -C $repo show "${main}:$path"
        if ($LASTEXITCODE -ne 0) { throw ('Fixed document unreadable: '+$path) }
    }
    $dirty=@(& git -C $repo --no-optional-locks status --porcelain)
    if ($LASTEXITCODE -ne 0 -or $dirty.Count -ne 0) { throw 'Remote worktree not confirmed clean' }
    $result.main=$origin
    Import-Module (Join-Path $repo 'tools\evox2\lib\Evox2.Common.psm1') -Force
    Import-Module (Join-Path $repo 'tools\evox2\benchmark\Evox2.Memory.psm1') -Force
    $boot=Get-WinEvent -FilterHashtable @{LogName='System';ProviderName='Microsoft-Windows-Kernel-General';Id=12} -MaxEvents 1
    $xml=[xml]$boot.ToXml()
    $stamp=($xml.Event.EventData.Data | Where-Object {$_.Name -eq 'StartTime'}).'#text'
    $clock=[DateTime]::Parse($stamp,[Globalization.CultureInfo]::InvariantCulture,[Globalization.DateTimeStyles]::RoundtripKind)
    $result.boot=[string]$clock.ToFileTimeUtc()
    $result.boot_record=$boot.RecordId
    $result.pmode=Get-Evox2PModeMetadata
    $result.memory=Get-Evox2SystemMemory
    $result.system=[long](Get-WinEvent -LogName System -MaxEvents 1).RecordId
    $result.application=[long](Get-WinEvent -LogName Application -MaxEvents 1).RecordId
    if ($result.boot -cne '134409943465000000' -or $result.system -lt 72159 -or $result.application -lt 47201) { throw 'Boot or cursor discontinuity' }
    $events=@()
    foreach ($pair in @(@('System',72159),@('Application',47201))) {
        $xpath='*[System[(EventRecordID > '+$pair[1]+') and (Level=1 or Level=2 or ((EventID=4101 or EventID=1001 or EventID=2004) and Level=3))]]'
        try {
            $events+=@(Get-WinEvent -LogName $pair[0] -FilterXPath $xpath -ErrorAction Stop |
                Select-Object RecordId,Id,ProviderName,LogName,@{n='utc';e={$_.TimeCreated.ToUniversalTime().ToString('o')}})
        } catch { if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { throw } }
    }
    $result.events=$events
    $knownEof=@(Get-Process | Where-Object {$_.Id -eq 8268} | ForEach-Object {
        [ordered]@{Id=$_.Id;ProcessName=$_.ProcessName;CreationFileTime=[string]$_.StartTime.ToUniversalTime().ToFileTimeUtc()}
    })
    $result.pid_8268_identity=$knownEof
    $result.old_pids=@(Get-Process | Where-Object {($_.Id -eq 9336 -and $_.ProcessName -ieq 'cmd') -or
        ($_.Id -eq 18256 -and $_.ProcessName -ieq 'conhost') -or
        ($_.Id -in @(3572,4184,17484,10440) -and $_.ProcessName -ieq 'powershell') -or
        ($_.Id -in @(9272,14420) -and $_.ProcessName -ieq 'evox2-model-load-diag') -or
        ($_.Id -in @(17268,9984) -and $_.ProcessName -ieq 'python')} | Select-Object Id,ProcessName)
    $result.r8_build_pids=@(Get-Process | Where-Object {$_.Id -in @(5404,10508)} | ForEach-Object {
        [ordered]@{Id=$_.Id;ProcessName=$_.ProcessName;CreationFileTime=[string]$_.StartTime.ToUniversalTime().ToFileTimeUtc()}
    })
    $result.old_pids+=@($result.r8_build_pids | Where-Object {$_.Id -eq 5404 -and $_.CreationFileTime -ceq '134410381228701617'})
    $result.old_pids+=@($knownEof | Where-Object {$_.CreationFileTime -ceq '134410337312650286'})
    $result.competitors=@(Get-Process | Where-Object {
        $_.ProcessName -match '^(llama|evox2-|test-backend-ops|ninja$|cmake$|clang|cl$|link$|lld-link$|dumpbin$|MSBuild$|ro_gpu_qual_probe|wddm-|adlx)'
    } | Select-Object Id,ProcessName)
    $names=@('Local\PP52B6-qualification','Local\PP53BR1-qualification','Local\PP53BR2-qualification','Local\PP53BR5-qualification')
    $found=@()
    foreach ($name in $names) {
        $handle=$null
        if ([Threading.EventWaitHandle]::TryOpenExisting($name,[Security.AccessControl.EventWaitHandleRights]::Synchronize,[ref]$handle)) {
            $handle.Dispose()
            $found+=$name
        }
    }
    $result.named_event_names=$names
    $result.named_events=$found
    $locks=@()
    foreach ($dir in @('p53b','p53b\qualify','p53br2','p53br3','p53br3\qualify','p53r5','d53r5a','d53r6b','d53r6c','d53r7a','d53r8a','d53r8b','d53r9a','d53r9b','d53r9c')) {
        foreach ($name in @('pp-a0-admission.lock','pp-a0-connection.lock')) {
            $path='C:\llama-build\automation\'+$dir+'\'+$name
            if (Test-Path -LiteralPath $path -ErrorAction Stop) { $locks+=$path }
        }
    }
    $result.locks=$locks
    if (-not $result.pmode.ProbeSucceeded -or $result.pmode.Mode -ne 'Performance' -or $result.pmode.MethodId -ne 2 -or
        $result.memory.Available -lt 16GB -or ($result.memory.CommitLimit-$result.memory.Commit) -lt 16GB -or
        $events.Count -ne 0 -or $result.old_pids.Count -ne 0 -or $result.competitors.Count -ne 0 -or $found.Count -ne 0 -or $locks.Count -ne 0) {
        throw 'Recovery prerequisite failed'
    }
    $py='C:\Python314\python.exe'
    $out=Join-Path $log 'reader.stdout'
    $err=Join-Path $log 'reader.stderr'
    $p=Start-Process -FilePath $py -ArgumentList @('-B',(Join-Path $base 'reader.py'),$Phase) -PassThru -NoNewWindow -RedirectStandardOutput $out -RedirectStandardError $err
    try {
        $null=$p.Handle
        $result.reader_pid=$p.Id
        if (-not $p.WaitForExit(20000)) {
            $p.Kill()
            $result.reader_released=$p.WaitForExit(3000)
            throw 'Owned reader timeout'
        }
        $result.reader_released=$true
        $result.reader_exit=$p.ExitCode
        $result.reader=ConvertFrom-Json -InputObject ([IO.File]::ReadAllText($out,$utf8))
        if ($p.ExitCode -ne 0 -or $result.reader.status -ne 'ok' -or (Get-Item -LiteralPath $err).Length -ne 0) { throw 'Native reader HOLD' }
    } finally { $p.Dispose() }
    if ($Phase -eq 'Preflight') {
        $w68='C:\llama-build\automation\w68'
        $experiment=& git -C $w68 rev-parse HEAD
        if ($LASTEXITCODE -ne 0 -or $experiment -cne 'ce6ce3646d7da98b028447b8f42697c78f26f897') { throw 'h3n worktree HEAD mismatch' }
        $h3Status=@(& git -C $w68 --no-optional-locks status --porcelain)
        if ($LASTEXITCODE -ne 0 -or $h3Status.Count -ne 0) { throw 'h3n worktree status mismatch' }
        $product=& git -C $repo rev-parse refs/remotes/origin/codex/vulkan-manifest-cpu-variants-20261124
        if ($LASTEXITCODE -ne 0 -or $product -cne 'a650d641ee99198543697e1e3913c593059721f7') { throw 'Fixed product mismatch' }
        $ver=& $py -B -c 'import struct,sys; print(sys.version.split()[0], struct.calcsize(chr(80))*8)'
        if ($LASTEXITCODE -ne 0 -or $ver -notmatch '^3\.14\.\d+ 64$') { throw 'Python pin mismatch' }
        $sdkRoot='C:\TheRock\build\.venv'
        $sdk=& (Join-Path $sdkRoot 'Scripts\rocm-sdk.exe') version
        if ($LASTEXITCODE -ne 0 -or [string]$sdk -notmatch '(^|\s)10\.0\.0(\s|$)') { throw 'ROCm SDK mismatch' }
        $clang=& (Join-Path $sdkRoot 'Lib\site-packages\_rocm_sdk_devel\lib\llvm\bin\clang++.exe') --version
        if ($LASTEXITCODE -ne 0 -or ($clang -join ' ') -notmatch '23\.0\.0git') { throw 'AMD Clang mismatch' }
        $vc='C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Tools\MSVC\14.44.35207'
        $winsdk='C:\Program Files (x86)\Windows Kits\10\Lib\10.0.26100.0'
        if (-not (Test-Path -LiteralPath $vc -PathType Container) -or -not (Test-Path -LiteralPath $winsdk -PathType Container)) { throw 'VC or Windows SDK path missing' }
        $cache=Join-Path $w68 'build-h3n\CMakeCache.txt'
        $targets=@(Select-String -LiteralPath $cache -Pattern '^AMDGPU_TARGETS:[^=]+=gfx1151$')
        if ($targets.Count -ne 1) { throw 'Pinned gfx1151 not confirmed' }
        $release=Join-Path $w68 'build-h3n\bin\Release'
        foreach ($name in @('evox2-build.json','ggml-hip.dll')) {
            if (-not (Test-Path -LiteralPath (Join-Path $release $name) -PathType Leaf)) { throw ('Missing h3n '+$name) }
        }
        $result.toolchain=[ordered]@{source=$experiment;product=$product;python=$ver;rocm_sdk=$sdk;clang=$clang;vc=$vc;windows_sdk=$winsdk;target=$targets[0].Line;h3n_release=$release}
        $result.gpu=& (Join-Path $base 'gpu.ps1')
        if ($result.gpu.driver.status -ne 'ok') { throw 'GPU identity/UMA gate failed' }
    }
    $result.gate=$true
} catch {
    $result.error=[ordered]@{id=$_.FullyQualifiedErrorId;message=$_.Exception.Message;stack=$_.ScriptStackTrace}
    [IO.File]::WriteAllText((Join-Path $log 'phase.stderr'),($_ | Out-String),$utf8)
    [Console]::Error.WriteLine($_.Exception.Message)
}
$result.end_utc=[DateTime]::UtcNow.ToString('o')
$result.exit=if ($result.gate) {0} else {23}
$json=ConvertTo-Json -Compress -Depth 25 -InputObject $result
[IO.File]::WriteAllText((Join-Path $log 'decision.json'),$json,$utf8)
[Console]::WriteLine($json)
exit $result.exit
