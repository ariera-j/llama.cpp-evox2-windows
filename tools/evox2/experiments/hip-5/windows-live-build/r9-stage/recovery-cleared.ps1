$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$base='C:\llama-build\automation\d53r9c'
if ($PSScriptRoot -cne $base) { throw 'Unexpected stage' }
$log=Join-Path $base 'Recovery-Approved'
New-Item -ItemType Directory -Path $log | Out-Null
$utf8=[Text.UTF8Encoding]::new($false)
function Save([string]$Name,$Value) {
    [IO.File]::WriteAllText((Join-Path $log $Name),(ConvertTo-Json -InputObject $Value -Depth 18 -Compress),$utf8)
}
function Require($Condition,[string]$Message) {
    if (-not $Condition) { throw $Message }
}
function Pin([string]$Path,[long]$Size,[string]$Hash) {
    $item=Get-Item -LiteralPath $Path
    Require ($item.Length -eq $Size -and -not ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) "Size or reparse mismatch: $Path"
    $actual=(Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
    Require ($actual -ceq $Hash) "SHA-256 mismatch: $Path"
    return [ordered]@{path=$item.FullName;size=$item.Length;sha256=$actual;version=$item.VersionInfo.FileVersion}
}
function Presence {
    $processes=@(Get-Process | Where-Object {
        ($_.Id -eq 8268 -and [string]$_.StartTime.ToUniversalTime().ToFileTimeUtc() -ceq '134410337312650286') -or
        ($_.Id -eq 9336 -and $_.ProcessName -ieq 'cmd') -or
        ($_.Id -eq 18256 -and $_.ProcessName -ieq 'conhost') -or
        ($_.Id -in @(3572,4184,17484,10440) -and $_.ProcessName -ieq 'powershell') -or
        ($_.Id -in @(9272,14420) -and $_.ProcessName -ieq 'evox2-model-load-diag') -or
        ($_.Id -in @(17268,9984) -and $_.ProcessName -ieq 'python') -or
        $_.ProcessName -match '^(llama|evox2-|test-backend-ops|ninja$|cmake$|clang|cl$|link$|lld-link$|dumpbin$|MSBuild$|ro_gpu_qual_probe|wddm-|adlx)'
    } | Select-Object Id,ProcessName)
    $events=@(foreach ($name in @('Local\PP52B6-qualification','Local\PP53BR1-qualification','Local\PP53BR2-qualification','Local\PP53BR5-qualification')) {
        $handle=$null
        if ([Threading.EventWaitHandle]::TryOpenExisting($name,[Security.AccessControl.EventWaitHandleRights]::Synchronize,[ref]$handle)) {
            $handle.Dispose()
            $name
        }
    })
    $locks=@(foreach ($dir in @('p53b','p53b\qualify','p53br2','p53br3','p53br3\qualify','p53r5','d53r5a','d53r6b','d53r6c','d53r7a','d53r8a','d53r8b','d53r9a','d53r9b','d53r9c')) {
        foreach ($name in @('pp-a0-admission.lock','pp-a0-connection.lock')) {
            $path='C:\llama-build\automation\'+$dir+'\'+$name
            if (Test-Path -LiteralPath $path) { $path }
        }
    })
    return [ordered]@{utc=[DateTime]::UtcNow.ToString('o');processes=$processes;named_events=$events;locks=$locks;clean=($processes.Count+$events.Count+$locks.Count -eq 0)}
}
function Host-Read {
    $boot=Get-WinEvent -FilterHashtable @{LogName='System';ProviderName='Microsoft-Windows-Kernel-General';Id=12} -MaxEvents 1
    $xml=[xml]$boot.ToXml()
    $stamp=($xml.Event.EventData.Data | Where-Object {$_.Name -eq 'StartTime'}).'#text'
    $time=[DateTime]::Parse($stamp,[Globalization.CultureInfo]::InvariantCulture,[Globalization.DateTimeStyles]::RoundtripKind)
    return [ordered]@{boot_record=$boot.RecordId;boot=[string]$time.ToFileTimeUtc();boot_xml=$boot.ToXml();pmode=(Get-Evox2PModeMetadata);
        memory=(Get-Evox2SystemMemory);system=[long](Get-WinEvent -LogName System -MaxEvents 1).RecordId;
        application=[long](Get-WinEvent -LogName Application -MaxEvents 1).RecordId;presence=(Presence)}
}
function Check-Host($Read) {
    Require ($Read.boot_record -eq 71899 -and $Read.boot -ceq '134409943465000000') 'Boot changed'
    Require ($Read.pmode.ProbeSucceeded -and $Read.pmode.Mode -ceq 'Performance' -and $Read.pmode.MethodId -eq 2) 'P-MODE unavailable or changed'
    Require ($Read.memory.Available -ge 16GB -and ($Read.memory.CommitLimit-$Read.memory.Commit) -ge 16GB) 'RAM/commit below admission floor'
    Require $Read.presence.clean 'Residual process, event or lock'
}
function Pdh([string]$Label,[string]$Luid) {
    $set=Get-Counter -Counter @('\GPU Adapter Memory(*)\Dedicated Usage','\GPU Adapter Memory(*)\Shared Usage') -SampleInterval 1 -MaxSamples 1
    $rows=@($set.CounterSamples | ForEach-Object {
        [ordered]@{path=$_.Path;instance=$_.InstanceName;value=$_.CookedValue;status=$_.Status}
    })
    Save ($Label+'.json') ([ordered]@{utc=$set.Timestamp.ToUniversalTime().ToString('o');rows=$rows})
    $result=[ordered]@{}
    foreach ($kind in @('dedicated','shared')) {
        $selected=@($rows | Where-Object {$_.instance -ieq ($Luid+'_phys_0') -and $_.path.EndsWith(('\'+$kind+' usage'),[StringComparison]::OrdinalIgnoreCase)})
        Require ($selected.Count -eq 1 -and $selected[0].status -eq 0 -and $selected[0].value -ge 0) "Unusable PDH $kind"
        $result[$kind]=[long]$selected[0].value
    }
    return $result
}

$state=[ordered]@{gate=$false;begin=[DateTime]::UtcNow.ToString('o');samples=@()}
Save 'start.json' $state
try {
    Require ($PSVersionTable.PSVersion.Major -eq 5 -and $PSVersionTable.PSVersion.Minor -eq 1) 'PS 5.1 required'
    foreach ($name in @('recovery-cleared.ps1','dxgi.ps1','Read-PpEventDelta.ps1')) {
        $tokens=$null;$errors=$null
        $null=[System.Management.Automation.Language.Parser]::ParseFile((Join-Path $base $name),[ref]$tokens,[ref]$errors)
        Require ($errors.Count -eq 0) ('Parser failure: '+($errors -join ' '))
    }
    $state.parser='ok'
    $repo='C:\llama-build\automation\llama.cpp-evox2-windows'
    Import-Module (Join-Path $repo 'tools\evox2\lib\Evox2.Common.psm1') -Force
    Import-Module (Join-Path $repo 'tools\evox2\benchmark\Evox2.Memory.psm1') -Force
    $state.before=Host-Read
    Save 'before.json' $state.before
    Check-Host $state.before
    $adapters=@(& (Join-Path $base 'dxgi.ps1'))
    Save 'dxgi-adapters.json' $adapters
    $amd=@($adapters | Where-Object {($_.flags -band 3) -eq 0 -and $_.vendor_id -ne 0x1414})
    Require ($amd.Count -eq 1 -and $amd[0].vendor_id -eq 4098 -and $amd[0].device_id -eq 5510 -and
        $amd[0].subsys_id -eq 2149392404 -and $amd[0].revision -eq 193 -and
        $amd[0].luid_str -ceq 'luid_0x00000000_0x0000d86c') 'Current DXGI identity differs from R7'
    $state.luid=$amd[0].luid_str
    $state.reference=[ordered]@{dedicated=372649984;shared=66125824}
    $clock=[Diagnostics.Stopwatch]::StartNew()
    for ($i=1;$i -le 3;$i++) {
        if ($i -gt 1) { Start-Sleep -Milliseconds 2500 }
        $gpu=Pdh ('pdh-'+$i) $state.luid
        $hostState=Host-Read
        $record=[ordered]@{index=$i;elapsed_ms=$clock.Elapsed.TotalMilliseconds;gpu=$gpu;host=$hostState}
        $state.samples+=@($record)
        Save ('sample-'+$i+'.json') $record
        Check-Host $hostState
        Require ($clock.ElapsedMilliseconds -lt 30000 -and $gpu.dedicated -le ($state.reference.dedicated+128MB) -and
            $gpu.shared -le ($state.reference.shared+128MB)) 'GPU memory recovery or deadline HOLD'
    }
    Require (($state.samples[2].elapsed_ms-$state.samples[0].elapsed_ms) -ge 5000) 'Recovery spacing HOLD'
    $priorLog=Join-Path $base 'Recovery\event-raw.json'
    $priorHash=(Get-FileHash -LiteralPath $priorLog -Algorithm SHA256).Hash.ToLowerInvariant()
    Require ($priorHash -ceq '825c3c1ec5dd0d3f18383b09f9313d0523f8b92f2c33b1abad521d85e4e38006') 'Original R9 event raw changed'
    $state.reviewed_event=[ordered]@{record=47202;prior_cursor=47208;raw_sha256=$priorHash;disposition='operator_confirmed_r8_history'}
    $reader=Join-Path $base 'Read-PpEventDelta.ps1'
    $raw=@(& 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe' -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File $reader 72159 47208)
    Require ($LASTEXITCODE -eq 0 -and $raw.Count -eq 1) 'Event reader HOLD'
    [IO.File]::WriteAllText((Join-Path $log 'event-raw.json'),$raw[0],$utf8)
    $checks=& 'C:\Python314\python.exe' -B (Join-Path $base 'recovery-events-cleared.py') (Join-Path $log 'event-raw.json')
    Require ($LASTEXITCODE -eq 0) 'Event classification HOLD'
    $state.event_totals=ConvertFrom-Json ($checks -join '')
    $state.final_presence=Presence
    Require $state.final_presence.clean 'Final presence HOLD'
    $state.gate=$true
} catch {
    $state.error=[ordered]@{id=$_.FullyQualifiedErrorId;message=$_.Exception.Message;stack=$_.ScriptStackTrace}
    [IO.File]::WriteAllText((Join-Path $log 'phase.stderr'),($_ | Out-String),$utf8)
    [Console]::Error.WriteLine($_.Exception.Message)
}
$state.end=[DateTime]::UtcNow.ToString('o')
$state.exit=if ($state.gate) {0} else {23}
Save 'decision.json' $state
[Console]::WriteLine((ConvertTo-Json -InputObject $state -Depth 18 -Compress))
exit $state.exit
