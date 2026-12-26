#requires -Version 5.1
[CmdletBinding()]
param([string]$ScratchRoot=[IO.Path]::GetTempPath(), [switch]$Smoke)
$ErrorActionPreference='Stop'
$source = Split-Path -Parent $PSScriptRoot
$batch = Join-Path $source 'Invoke-AttendedBatch.ps1'
$dummy = Join-Path $PSScriptRoot 'Dummy-InvokeAttended.ps1'
$hostExe = (Get-Process -Id $PID).Path
$work = Join-Path $ScratchRoot ('M03 '+[guid]::NewGuid().ToString('N'))
$null = New-Item -Path $work -ItemType Directory
Write-Host "Scratch $work"
function Assert-That($ok,$title) {
    if (!$ok) { throw "FAIL $title" }
    Write-Host "PASS $title"
}
foreach ($scriptFile in $batch,$dummy,$PSCommandPath) {
    $errors = $null
    $ast = [Management.Automation.Language.Parser]::ParseFile($scriptFile,[ref]$null,[ref]$errors)
    $bad = $ast.Find({param($node) $node -is [Management.Automation.Language.VariableExpressionAst] -and
        $node.VariablePath.UserPath -eq 'input'},$true)
    Assert-That (!$errors -and !$bad -and [BitConverter]::ToString([IO.File]::ReadAllBytes($scriptFile),0,3) -eq 'EF-BB-BF') "T17 $(Split-Path $scriptFile -Leaf)"
}
# Only the scratch copy is instrumented. Never copy the real launcher.
$text = [IO.File]::ReadAllText($batch)
$pin = (Get-FileHash -LiteralPath $dummy).Hash
$token = [guid]::NewGuid().ToString('N')
$text = $text.Replace('d947c053070f5e40ec869187a54f32523f6cbaf6cd19a124e19f20041f355882',$pin)
$text = $text.Replace("Join-Path $"+'PSHOME ''powershell.exe''',("'"+$hostExe.Replace("'","''")+"'"))
$text = $text.Replace('    Check-Session','    # mock session').Replace('([int]$cell.wall_seconds + 300) * 1000','3500')
$text = $text.Replace('Global\Evox2-AttendedBatch-M03',"Batch$token").Replace('Local\Evox2-D5C-2A',"Single$token")
if ($env:OS -ne 'Windows_NT') {
    $text = $text.Replace('[Threading.Mutex]::new($false,$name)','[Threading.Mutex]::new($false)')
}
# Simulate the production gate's environment only in the generated scratch tree.
$gate = Join-Path $source 'Evox2.AttendedGate.ps1'
$codeText = [IO.File]::ReadAllText($gate)
$codeText = $codeText.Replace('[Threading.Mutex]::new($false,''Global\Evox2-AttendedBatch-M03'')','[Threading.Mutex]::new($false)')
$codeText = $codeText.Replace('Global\Evox2-AttendedBatch-M03',"Batch$token")
$codeText = $codeText.Replace(('return ''C:\llama-build\automation\Evox2-Attended.owner'''),'return (Join-Path $PSScriptRoot ''test.owner'')')
$codeText = $codeText.Replace('    Assert-A1Location $Directory','    return # fixture approval only')
$text=$text.Replace('        ''Evox2.AttendedGate.ps1''=', '        ''Evox2.AttendedGate.ps1''=')
# The original dummy does not accept grants. Exercise a real FileStream and
# mutex here. Process binding and live pipe are separate cumulative tests.
$text=$text.Replace('    $params += @(''-DispatchToken''','    $ignoreGrantFields = @(''-DispatchToken''')
$text=$text.Replace('    $pipe = New-A1Pipe $token','    $pipe = [IO.MemoryStream]::new()')
$text=$text.Replace('        Grant-A1Child $pipe $process $binding','        # dummy only')
$text=$text.Replace('        $binding = Get-A1Binding ','        $binding = ''test'' # ')
$text=$text.Replace('child=(Get-A1Identity $process); image=$process.MainModule.FileName;', 'child=$process.Id; image=$engine;')
$utf = [Text.UTF8Encoding]::new($true)
$gateBytes = $utf.GetPreamble() + $utf.GetBytes($codeText)
$gateDigest = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([byte[]]$gateBytes)).Replace('-','')
$text=$text.Replace((Get-FileHash $gate).Hash.ToLowerInvariant(),$gateDigest)

function Setup($scenario) {
    $script:homeDir = Join-Path $work $scenario
    $null = New-Item -Path $homeDir -ItemType Directory
    $script:copy = Join-Path $homeDir 'Invoke-AttendedBatch.ps1'
    [IO.File]::WriteAllText($copy,$text,$utf)
    Copy-Item -LiteralPath $dummy -Destination (Join-Path $homeDir 'Invoke-Attended.ps1')
    foreach ($asset in 'ATTENDED-RUNS.json','Test-AttendedInputs.ps1','Read-PpEventDelta.ps1') {
        Copy-Item -LiteralPath (Join-Path $source $asset) -Destination $homeDir
    }
    foreach ($asset in 'APPROVED-SEQUENCE.json','Evox2.AttendedGate.ps1') {
        Copy-Item -LiteralPath (Join-Path $source $asset) -Destination $homeDir
    }
    [IO.File]::WriteAllBytes((Join-Path $homeDir 'Evox2.AttendedGate.ps1'),[byte[]]$gateBytes)
    $script:active = Join-Path $homeDir 'batches/active'
    $script:calls = Join-Path $homeDir 'calls'
    $script:scenarioPath = Join-Path $homeDir 'scenario'
    [IO.File]::WriteAllText($scenarioPath,$scenario)
}
$normal = @{Cases=@('b03-off','b03-on','b04-off'); Mode='Run'; OperatorReady=$true; ExclusiveSessionConfirmed=$true
    TargetLuid='luid_0x00000000_0x00000001'; ExpectedBootFileTime='123'; ReviewedSystem=10; ReviewedApplication=20}
function Run-Test($expected,$settings,$title) {
    $capture = & $copy @settings
    Assert-That ($LASTEXITCODE -eq $expected) "$title exit $expected (got $LASTEXITCODE)"
}
function State {
    return (Get-Content -LiteralPath $stateFile -Raw -Encoding UTF8 | ConvertFrom-Json)
}
function Locate-State {
    $script:batchKey = [IO.File]::ReadAllText($active)
    $script:dir = Join-Path $homeDir "batches/$batchKey"
    $script:stateFile = Join-Path $dir 'batch-state.json'
}
function Call-Count {
    if (Test-Path -LiteralPath $calls) { return @(Get-Content -LiteralPath $calls).Count }
    return 0
}
Setup plan
Assert-That ((Get-FileHash -LiteralPath (Join-Path $homeDir 'Invoke-Attended.ps1')).Hash -eq $pin) 'T17 isolated dummy'
Run-Test 0 @{Cases=@('b03-off','b03-product-anchor')} T01
foreach ($bad in @(@{Cases=@()},@{Cases=@('b03-off','b03-off')},@{Cases=@('b03-product-anchor')},
    @{Cases=@('bad/')},@{Cases=@('absent')},@{MaxRuns=1},@{PauseSeconds='-1'},@{PauseSeconds='NaN'},
    @{PauseSeconds='3601'},@{OperatorReady=$false},@{ExclusiveSessionConfirmed=$false})) {
    $settings=$normal.Clone()
    foreach ($name in $bad.Keys) { $settings[$name]=$bad[$name] }
    try { $null = & $copy @settings; $rejected=$LASTEXITCODE -ne 0 } catch { $rejected=$true }
    Assert-That $rejected "T16 $($bad.Keys)"
}
foreach ($key in 'LauncherPath','SkipHaltedSlot','ResumeAction','AllowNonAttendedSessionForTest') {
    $opts = @{$key='invalid';Cases=@('b03-on')}
    $denied=$false
    try { & $copy @opts } catch { $denied=$true }
    Assert-That $denied "T17 blocked $key"
}
Assert-That (!(Test-Path (Join-Path $homeDir 'runs')) -and !(Test-Path (Join-Path $homeDir 'batches'))) 'T01 no files'
Setup success
Run-Test 0 $normal T02
$summary = Get-ChildItem -Path "$homeDir/batches/*/batch-summary.json"
$completed = Get-Content -LiteralPath $summary.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
Assert-That ($completed.status -eq 'COMPLETED_REVIEW_REQUIRED' -and
    ((Get-Content -LiteralPath $calls) -join ',') -ceq 'b03-off 10 20,b03-on 10 21,b04-off 10 22' -and
    $completed.cursor.Application -eq 23 -and !(Test-Path $active)) 'T02 order and cursor'
if ($Smoke) { return }
Setup duplicate
$dup=$normal.Clone()
$dup.Cases=@('b03-off','b03-off')
$dup.AllowDuplicateCases=$true
Run-Test 0 $dup T16
Assert-That (@(Get-ChildItem "$homeDir/runs").Count -eq 2) 'T16 two reservations'
foreach ($scenario in 'hold1','hold2','hold3','none','crash','multiple','missing','broken','encoding',
    'duplicatekey','over','identity','adapter','boot','gap','m02','mem','overflow','mode','wrong','path','job','release','exit','status','residual','ram','gpu','floor','monitor','proof',
    'event','rollback','lost','review','inconsistent','hang') {
    Setup $scenario
    Run-Test 2 $normal $scenario
    Locate-State
    $s = State
    $count = if ($scenario -like 'hold*') { [int]$scenario.Substring(4) } else { 1 }
    Assert-That ($s.status -eq 'HALTED_HOLD' -and $s.next -eq ($count-1) -and
        $s.slots[($count-1)].state -eq 'HOLD' -and $s.cursor.Application -eq (19+$count) -and
        (Call-Count) -eq $count) "T03-07 T12-13 $scenario no later dispatch"
    if ($scenario -eq 'hang') {
        Assert-That ($s.slots[0].process_state -eq 'UNKNOWN' -and (Get-Process -Id $s.slots[0].launcher_pid)) 'Timeout leaves dummy alive'
        Start-Sleep -Seconds 4
    }
    if ($scenario -eq 'hold2') {
        $retry=$normal.Clone()
        $retry.Mode='Resume'
        $retry.BatchId=$batchKey
        $retry.ApproveResume=$true
        Run-Test 1 $retry 'No HOLD resume'
        Run-Test 1 $normal 'Unresolved blocks new Run'
        Assert-That ((Call-Count) -eq 2) 'No skip'
    }
}

foreach ($fault in 'temporary','empty','truncated','dispatch','changed','evidence','competing','audit','normal','advance') {
    Setup "stop-$fault"
    [IO.File]::WriteAllText($scenarioPath,'stop')
    Run-Test 3 $normal "T09 stop $fault"
    Locate-State
    $saved = State
    Assert-That ($saved.status -eq 'ABORTED_OPERATOR' -and $saved.next -eq 1 -and (Call-Count) -eq 1 -and
        (Test-Path "$stateFile.bak")) 'T09 first cell retained'
    $resume = $normal.Clone()
    $resume.Mode='Resume'
    $resume.BatchId=$batchKey
    $resume.ApproveResume=$true
    $resume.ReviewedApplication=21
    Run-Test 1 $resume 'Latched'
    Remove-Item -LiteralPath (Join-Path $dir 'stop')
    [IO.File]::WriteAllText($scenarioPath,'ok')
    switch ($fault) {
        'temporary' { [IO.File]::WriteAllText("$stateFile.tmp.partial",'{}') }
        'empty' { [IO.File]::WriteAllText($stateFile,'') }
        'truncated' { [IO.File]::WriteAllText($stateFile,'{') }
        'dispatch' {
            $saved.status='RUNNING'
            $saved.slots[1].state='DISPATCHING'
            [IO.File]::WriteAllText($stateFile,($saved | ConvertTo-Json -Depth 15))
        }
        'changed' {
            $saved.next=2
            [IO.File]::WriteAllText($stateFile,($saved | ConvertTo-Json -Depth 15))
        }
        'evidence' { [IO.File]::AppendAllText($saved.slots[0].path,' ') }
        'normal' {
            foreach ($edit in @(@{ExpectedBootFileTime='456'},@{TargetLuid='luid_0x00000000_0x00000002'},
                @{Cases=@('b03-on','b03-off','b04-off')},@{PauseSeconds='2'},@{ApproveResume=$false},
                @{ReviewedApplication=20},@{ReviewedApplication=22},@{ReviewedSystem=9;ConfirmReviewedCursorAdvance=$true})) {
                $opts=$resume.Clone()
                foreach ($key in $edit.Keys) { $opts[$key]=$edit[$key] }
                Run-Test 1 $opts "T10-12 $($edit.Keys)"
            }
            foreach ($asset in 'Invoke-Attended.ps1','ATTENDED-RUNS.json') {
                $file=Join-Path $homeDir $asset
                $original=[IO.File]::ReadAllBytes($file)
                [IO.File]::AppendAllText($file,' ')
                Run-Test 1 $resume "T10 $asset"
                [IO.File]::WriteAllBytes($file,$original)
            }
            Assert-That ((Call-Count) -eq 1 -and (State).status -eq 'ABORTED_OPERATOR') 'Resume failed closed'
        }
        'advance' {
            $resume.ReviewedSystem=12
            $resume.ConfirmReviewedCursorAdvance=$true
            $resume.AdvanceReason='Operator checked new records'
        }
        'competing' { [IO.File]::WriteAllText($scenarioPath,$fault) }
        'audit' { [IO.File]::WriteAllText($scenarioPath,$fault) }
    }
    if ($fault -in 'competing','audit') {
        Run-Test 2 $resume "T11-12 $fault"
        Assert-That ((Call-Count) -eq 2 -and (State).next -eq 1) "No later slot $fault"
    } elseif ($fault -in 'normal','advance') {
        Run-Test 0 $resume "T09 $fault"
        Assert-That ((Call-Count) -eq 3 -and (State).history.Count -eq 2 -and
            (State).cursor.System -eq $resume.ReviewedSystem -and (State).cursor.Application -eq 23) "T09 resume $fault"
    } else {
        Run-Test 1 $resume "T08 $fault"
        Assert-That ((Call-Count) -eq 1) "No restart $fault"
    }
}
foreach ($owner in 'Batch','Single') {
    foreach ($kind in 'Busy','Abandoned') {
        Setup "mutex$owner$kind"
        $target = "'$owner$token'"
        $fake = if ($kind -eq 'Busy') { "'Busy'" } else { "'ABANDONED'" }
        $instrumented = $text.Replace('    $lock = [Threading.Mutex]::new',("    if ("+'$name -eq '+$target+") { throw $fake }"+[Environment]::NewLine+'    $lock = [Threading.Mutex]::new'))
        if ($owner -eq 'Batch') {
            $instrumented=$instrumented.Replace('    $owner = Open-A1Owner',('    throw '+$fake+[Environment]::NewLine+'    $owner = Open-A1Owner'))
        }
        [IO.File]::WriteAllText($copy,$instrumented,$utf)
        $want = if ($kind -eq 'Busy') { 1 } else { 2 }
        Run-Test $want $normal "T14 simulated $owner $kind"
        Assert-That (!(Test-Path $calls)) 'T14 no child'
    }
}
Setup pause
$paused=$normal.Clone()
$paused.PauseSeconds='3'
$writer = Start-Process -FilePath $hostExe -ArgumentList @('-NoProfile','-NonInteractive','-Command',
    ('"$until = (Get-Date).AddSeconds(25); while (!(Test-Path -LiteralPath '''+$active+''')) { if ((Get-Date) -gt $until) { exit 1 }; Start-Sleep -Milliseconds 100 }; '+
    '$d = Join-Path '''+$homeDir+'/batches'' (Get-Content -Raw -LiteralPath '''+$active+'''); '+
    'while ((Get-Content -Raw -LiteralPath (Join-Path $d ''batch-state.json'') | ConvertFrom-Json).next -ne 1) { if ((Get-Date) -gt $until) { exit 1 }; Start-Sleep -Milliseconds 100 }; '+
    'New-Item -Path (Join-Path $d ''stop'') -ItemType Directory | Out-Null"')) -PassThru
Run-Test 3 $paused 'T09 pause latch'
Assert-That ($writer.WaitForExit(5000) -and (Call-Count) -eq 1) 'Pause no second call'
