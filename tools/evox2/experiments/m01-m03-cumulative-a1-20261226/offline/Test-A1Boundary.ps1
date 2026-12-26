#requires -Version 5.1
[CmdletBinding()]
param([Parameter(Mandatory)][string]$Stage,[Parameter(Mandatory)][string]$Scratch)
$ErrorActionPreference='Stop'
function Check($ok,[string]$label) {
    if (!$ok) { throw "FAIL $label" }
    Write-Host "PASS $label"
}
function Reject([scriptblock]$action,[string]$label,[string]$message) {
    $why=$null
    try { $null=& $action } catch { $why=$_.Exception.Message }
    Check ($why -and ($why -match $message)) $label
}
$work=Join-Path $Scratch ([guid]::NewGuid().ToString('N'))
$null=[IO.Directory]::CreateDirectory($work)
$GatePath=Join-Path $Stage 'launcher/Evox2.AttendedGate.ps1'
. $GatePath
$all=@(Get-ChildItem -Recurse -File -LiteralPath $Stage -Include '*.ps1','*.psm1','*.psd1')
foreach ($item in $all) {
    $err=$null
    $null=[Management.Automation.Language.Parser]::ParseFile($item.FullName,[ref]$null,[ref]$err)
    if ($err.Count) { throw "$($item.Name): $err" }
    if ($item.Extension -ne '.psd1' -and [BitConverter]::ToString([IO.File]::ReadAllBytes($item.FullName),0,3) -ne 'EF-BB-BF') {
        throw "BOM $($item.Name)"
    }
}
Check ($all.Count -gt 100) "stage AST $($all.Count)"
$null=[Management.Automation.Language.Parser]::ParseFile($PSCommandPath,[ref]$null,[ref]$err)
Check (!$err.Count) 'test AST'
$identity='1'*64
$salt=[guid]::NewGuid().ToString('N')
$marker=Join-Path $work 'evidence'
$baseText=[IO.File]::ReadAllText($GatePath)
$pattern=[regex]'(?m)^    try \{ \$mutex = .+Global.+$'
Check ($pattern.Matches($baseText).Count -eq 1) 'mutex fixture anchor'
function Isolate([string]$Method) {
    $scriptText=$pattern.Replace($baseText,$Method)
    $scriptText=$scriptText.Replace('C:\llama-build\automation\Evox2-Attended.owner',$marker)
    [IO.File]::WriteAllText((Join-Path $work 'claim.ps1'),$scriptText,[Text.UTF8Encoding]::new($true))
}
Isolate "    try { throw [UnauthorizedAccessException]::new('fixture') }"
. (Join-Path $work 'claim.ps1')
Reject {Open-A1Owner 'Single' $identity ''} 'Global denied standalone' 'ACCESS_DENIED'
Reject {Open-A1Owner 'Batch' $identity ''} 'Global denied Batch' 'ACCESS_DENIED'
Check (!(Test-Path $marker)) 'no fallback record on denial'
Isolate '    try { $mutex = [Threading.Mutex]::new($false) }'
. (Join-Path $work 'claim.ps1')
Check ((Get-A1OwnerPath) -ceq $marker) 'no machine namespace in injected case'
$broken=$marker+'.residual'
[IO.File]::WriteAllText($broken,'HOLD')
$bad=Open-A1Owner 'Batch' $identity ''
Close-A1Owner $bad 'ABORTED_OPERATOR' $salt
$old=Get-A1Hash $marker
foreach ($caseId in 'PENDING','RUNNING','UNKNOWN','HALTED_HOLD') {
    [IO.File]::WriteAllText($marker,"$caseId|$salt|$identity")
    Reject {Open-A1Owner 'Batch' $identity $salt} "$caseId cannot resume" 'Resume owner mismatch'
}
[IO.File]::Delete($marker)
Reject {Open-A1Owner 'Batch' $identity $salt} 'missing Resume evidence' 'not find|見つかりません|not exist|does not exist'
# Use an abandoned unnamed mutex from a helper thread only in the scratch copy.
$markerWord='        try { $owned = $mutex.WaitOne(0) }'
$inject=[IO.File]::ReadAllText((Join-Path $work 'claim.ps1'))
if (!$inject.Contains($markerWord)) { throw 'test injection site changed' }
$inject=$inject.Replace($markerWord,'        try { $null=$mutex.WaitOne(0); throw [Threading.AbandonedMutexException]::new() }')
[IO.File]::WriteAllText((Join-Path $work 'abandoned.ps1'),$inject,[Text.UTF8Encoding]::new($true))
. (Join-Path $work 'abandoned.ps1')
Reject {Open-A1Owner 'Batch' $identity ''} 'simulated abandonment Batch' 'ABANDONED Global'
Reject {Open-A1Owner 'Single' $identity ''} 'simulated abandonment Single' 'ABANDONED Global'
Check (!(Test-Path $marker)) 'no owner created on abandonment'
# Gate publication errors or unknown outcomes retain an unresolved record.
. (Join-Path $work 'claim.ps1')
foreach ($status in 'UNKNOWN','HALTED_HOLD','DISPATCHING','') {
    $entry=Open-A1Owner 'Batch' $identity ''
    Close-A1Owner $entry $status $salt
    Reject {Open-A1Owner 'Single' $identity ''} "bad outcome blocks direct $status" 'Residual'
    Reject {Open-A1Owner 'Batch' $identity ''} "bad outcome blocks parent $status" 'Residual'
    [IO.File]::Delete($marker)
}
$entry=Open-A1Owner Single $identity ''
$stream=$entry.stream
$stream.Dispose()
Reject {Close-A1Owner $entry 'HOLD' $salt} 'storage error terminates' 'closed|disposed|write|open'
Check (Test-Path $marker) 'owner marker survives write failure'
Reject {Open-A1Owner Batch $identity ''} 'new owner refused after write failure' 'Residual'
$err=$null
Check (!(Test-Path -LiteralPath (Join-Path $Stage 'launcher/runs'))) 'no runs during faults'
Check (!(Test-Path -LiteralPath (Join-Path $Stage 'launcher/batches'))) 'no state during faults'
