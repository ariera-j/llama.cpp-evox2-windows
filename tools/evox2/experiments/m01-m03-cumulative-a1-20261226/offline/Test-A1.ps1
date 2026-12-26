#requires -Version 5.1
param([Parameter(Mandatory)][string]$LauncherRoot,[Parameter(Mandatory)][string]$ScratchRoot,[string]$Worker,[string]$Witness)
$ErrorActionPreference='Stop'
$engine=(Get-Process -Id $PID).Path
function Ok($check,[string]$Name) {
    if (!$check) { throw "FAIL $Name" }
    Write-Host "PASS $Name"
}
function Refuse([scriptblock]$Attempt,[string]$Name) {
    $blocked=$false
    try { $null=& $Attempt } catch { $blocked=$true }
    Ok $blocked $Name
}
$utf=[Text.UTF8Encoding]::new($true)
$here = [IO.Path]::GetFullPath($ScratchRoot)
if ($Worker) {
    # Separate process, no models, launcher or external binaries.
    . (Join-Path $here 'isolated.ps1')
    if ($Worker -eq 'lock') {
        $token=Open-A1Owner 'Batch' ('a'*64) ''
        [IO.File]::WriteAllText($Witness,"$PID")
        Start-Sleep -Seconds 18
        exit 8
    }
    if ($Worker -eq 'compete') {
        try { $token=Open-A1Owner 'Single' ('b'*64) '' }
        catch { exit 6 }
        Close-A1Owner $token 'COMPLETED_REVIEW_REQUIRED' ''
        exit 7
    }
    $proof=Get-Content -LiteralPath $Witness -Raw | ConvertFrom-Json
    $parent = Receive-A1Grant $proof.owner $proof.token $proof.batch 0 'b03-off' '123' 'luid' 20 30 ('a'*64)
    if ($parent.HasExited) { throw 'Parent lost' }
    [IO.File]::WriteAllText("$Witness.accepted",'yes')
    exit 0
}
$dir=Join-Path $here ('gate-'+[guid]::NewGuid().ToString('N'))
$null=[IO.Directory]::CreateDirectory($dir)
$gate=Join-Path $LauncherRoot 'Evox2.AttendedGate.ps1'
. $gate
$release=Join-Path $LauncherRoot 'APPROVED-SEQUENCE.json'
$runs=Get-Content -Raw -LiteralPath (Join-Path $LauncherRoot 'ATTENDED-RUNS.json') -Encoding UTF8 | ConvertFrom-Json
$catalogHash=Get-A1Hash $release
$prod=Get-Content -LiteralPath $release -Raw -Encoding UTF8|ConvertFrom-Json
Refuse {Assert-A1Order @('b03-off') $runs $prod 'Single' $catalogHash} 'release HOLD'
Refuse {Assert-A1Location $dir} 'copy outside canonical path'
$cases=@('b03-off','b03-on')
$h='a'*64
$k='0'*32
$proofs=@(foreach ($item in $cases) {
    [pscustomobject]@{case=$item;verdict='SAFETY_CONFIRMED';prior_runs=1;evidence_sha256=$h
        definition_sha256=(Get-A1Digest (ConvertTo-Json -Compress -Depth 16 -InputObject $runs.$item))}
})
$policy=[pscustomobject]@{schema=1;status='APPROVED';kind='Batch';cases=$proofs}
Assert-A1Order $cases $runs $policy 'Batch' $h
Ok $true 'exact order, approved evidence'
Refuse {Assert-A1Order @('b03-on','b03-off') $runs $policy 'Batch' $h} 'order drift'
Refuse {Assert-A1Order @('b03-off','b03-off') $runs $policy 'Batch' $h} 'unapproved duplicate'
Refuse {Assert-A1Order @('b03-off') $runs $policy 'Batch' $h} 'truncated order'
Refuse {Assert-A1Order $cases $runs $policy 'Single' $h} 'different admission kind'
Refuse {Assert-A1Order $cases $runs $policy 'Batch' 'bad'} 'malformed approval'
foreach ($n in 0,3,'1',$null) {
    $proofs[0].prior_runs=$n
    Refuse {Assert-A1Order $cases $runs $policy 'Batch' $h} "prior evidence rejected '$n'"
}
$proofs[0].prior_runs=2
$proofs[0].verdict='READY'
Refuse {Assert-A1Order $cases $runs $policy 'Batch' $h} 'READY alone'
$proofs[0].verdict='SAFETY_CONFIRMED'
$runs.'b03-off'.arguments[3]='65536'
Refuse {Assert-A1Order $cases $runs $policy 'Batch' $h} 'configuration drift'
Refuse {Receive-A1Grant $PID $k $k 0 'b03-off' '123' 'luid' 20 30 $h} 'own PID'
Refuse {Receive-A1Grant 1 'stale' $k 0 'b03-off' '123' 'luid' 20 30 $h} 'bad nonce'
Refuse {Receive-A1Grant 1 $k $k -1 'b03-off' '123' 'luid' 20 30 $h} 'negative slot'
$stub=[IO.File]::ReadAllText($gate)
$isolated='Global\Evox2-A1-'+[guid]::NewGuid().ToString('N')
$stub=$stub.Replace('Global\Evox2-AttendedBatch-M03',$isolated)
$stub=$stub.Replace('C:\llama-build\automation\Evox2-Attended.owner',(Join-Path $dir 'trial.owner'))
if ($env:OS -ne 'Windows_NT') {
    # On Linux use the exclusive FileStream across processes. Named mutex
    # support and the Windows endpoint APIs are verified separately in B.
    $stub=$stub.Replace('[Threading.Mutex]::new($false,'''+$isolated+''')','[Threading.Mutex]::new($false)')
    $stub=$stub.Replace('    Test-A1GlobalOccupied','    # Linux transport fixture')
    $stub=$stub.Replace('    Initialize-A1Peer','    # Linux transport fixture')
    $stub=$stub.Replace('[Evox2A1.Peer]::GetNamedPipeClientProcessId($Server.SafePipeHandle,[ref]$peerId)','($peerId=$Worker.Id)')
    $stub=$stub.Replace('[Evox2A1.Peer]::GetNamedPipeServerProcessId($client.SafePipeHandle,[ref]$peerId)','($peerId=$OwnerId)')
    $stub=$stub.Replace('$($Process.StartTime.ToFileTimeUtc())','$($Process.StartTime.ToUniversalTime().ToString("yyyyMMddHHmmss"))')
}
[IO.File]::WriteAllText((Join-Path $dir 'isolated.ps1'),$stub,$utf)
. (Join-Path $dir 'isolated.ps1')
$path=Get-A1OwnerPath
Ok ($path -eq (Join-Path $dir 'trial.owner')) 'scratch path only'
foreach ($kind in 'Single','Batch') {
    $entry=Open-A1Owner $kind $h ''
    try {
        foreach ($contender in 'Single','Batch') {
            Refuse {Open-A1Owner $contender $h ''} "$kind vs $contender"
        }
        Refuse {[IO.File]::ReadAllText($path)} 'handle denies concurrent open'
    } finally { Close-A1Owner $entry 'COMPLETED_REVIEW_REQUIRED' '' }
    Ok (!(Test-Path $path)) "$kind clean close"
}
$entry=Open-A1Owner Batch $h ''
Close-A1Owner $entry 'ABORTED_OPERATOR' $k
$pause=Get-A1Hash $path
Refuse {Open-A1Owner Single $h ''} 'pause blocks direct Run'
Refuse {Open-A1Owner Batch $h ('1'*32)} 'bad resume id'
Refuse {Open-A1Owner Batch ('b'*64) $k} 'changed resume pins'
$entry=Open-A1Owner Batch $h $k
Close-A1Owner $entry 'HOLD' $k
Ok ((Get-A1Hash $path) -ceq $pause) 'invalid resume leaves original paused proof'
$entry=Open-A1Owner Batch $h $k
Confirm-A1Resume $entry $k
Close-A1Owner $entry 'HOLD' $k
Refuse {Open-A1Owner Batch $h $k} 'no Resume from HOLD'
Refuse {Open-A1Owner Single $h ''} 'no Run after HOLD'
Ok ([IO.File]::ReadAllText($path).StartsWith('HOLD|')) 'HOLD persisted'
[IO.File]::Delete($path)
[IO.File]::WriteAllBytes($path,[byte[]]::new(0))
Refuse {Open-A1Owner Batch $h ''} 'empty residual denied'
[IO.File]::Delete($path)
function WorkerProcess($Job,$Output) {
    return Start-Process -FilePath $engine -PassThru -ArgumentList @('-NoProfile','-NonInteractive','-File',('"'+$PSCommandPath+'"'),
        '-LauncherRoot',('"'+$LauncherRoot+'"'),'-ScratchRoot',('"'+$dir+'"'),'-Worker',$Job,'-Witness',('"'+$Output+'"')) -RedirectStandardError "$Output.err"
}
$proof=Join-Path $dir 'acquired'
$keeper=WorkerProcess lock $proof
try {
    for ($i=0;$i -lt 100 -and !(Test-Path $proof);$i++) { Start-Sleep -Milliseconds 100 }
    Ok ((Test-Path $proof) -and !$keeper.HasExited) 'live dummy owner'
    $racer=WorkerProcess compete (Join-Path $dir 'race')
    Ok ($racer.WaitForExit(8000) -and $racer.ExitCode -eq 6) 'other process refused'
} finally {
    if (!$keeper.HasExited) { $keeper.Kill() }
    $null=$keeper.WaitForExit(5000)
}
Ok ($keeper.HasExited -and (Test-Path $path)) 'owner crash leaves evidence'
Refuse {Open-A1Owner Batch $h ''} 'crash blocks new Batch'
Refuse {Open-A1Owner Single $h ''} 'crash blocks direct Run'
[IO.File]::Delete($path)
foreach ($name in 'Invoke-Attended.ps1','Invoke-AttendedBatch.ps1') {
    [IO.File]::WriteAllText((Join-Path $dir $name),'# identity fixture, no execution')
}
$batchDir=Join-Path $dir "batches/$k"
$null=[IO.Directory]::CreateDirectory($batchDir)
[IO.File]::WriteAllText((Join-Path $dir 'batches/active'),$k)
foreach ($variation in 'valid','badPID','changedBinding','earlyDeath') {
    $lease=Open-A1Owner Batch $h ''
    $token=[guid]::NewGuid().ToString('N')
    $server=New-A1Pipe $token
    $out=Join-Path $dir $variation
    try {
        $self=[Diagnostics.Process]::GetCurrentProcess()
        @{owner=$PID;token=$token;batch=$k} |ConvertTo-Json|Set-Content -Encoding utf8 $out
        $runner=WorkerProcess grant $out
        $identity=Get-A1Binding $self $runner $token $k 0 'b03-off' '123' 'luid' 20 30 $h
        $receipt=[ordered]@{parent=(Get-A1Identity $self);child=(Get-A1Identity $runner);image=$runner.MainModule.FileName;binding=$identity
            slot=0;case='b03-off';batch=$k;approval=$h}
        if ($variation -eq 'badPID') { $receipt.child = 'other' }
        $receipt|ConvertTo-Json|Set-Content -Encoding utf8 (Join-Path $batchDir '0.owner.json')
        if ($variation -eq 'changedBinding') { $identity='e'*64 }
        if ($variation -ne 'earlyDeath') { Grant-A1Child $server $runner $identity }
    } finally {
        $server.Dispose()
        Close-A1Owner $lease 'COMPLETED_REVIEW_REQUIRED' ''
    }
    Ok ($runner.WaitForExit(20000)) "$variation bounded"
    Ok (($runner.ExitCode -eq 0) -eq ($variation -eq 'valid') -and
        (Test-Path "$out.accepted") -eq ($variation -eq 'valid')) "$variation child claim"
}
Write-Host 'A1 offline fixture complete'
