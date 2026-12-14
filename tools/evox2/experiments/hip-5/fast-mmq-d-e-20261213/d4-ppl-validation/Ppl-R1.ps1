param([ValidateSet('Plan','Check','Run','Summary','SelfTest')][string]$Mode='Plan',
      [ValidateRange(0,6)][int]$Step=0,[ValidatePattern('^[a-zA-Z0-9_-]{1,32}$')][string]$Series='D4A01')
$ErrorActionPreference='Stop'
$base="C:\llama-build\_logs\codex\ppl-$Series"
$bin="$PSScriptRoot\Release"
$exe="$bin\llama-perplexity.exe"
$corpus="$PSScriptRoot\wiki.test.raw"
$model='C:\llama\models\agentionai\Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf'
$toolsDir='C:\llama-build\automation\w71\tools\evox2'
$bench="$toolsDir\benchmark"
$adlx='C:\llama-build\adlx-gpu-monitor\build\bin\evox2-adlx-gpu-monitor.exe'
$plan=foreach($i in 1..6){
    $n=if($i -le 2){2}else{48}
    [pscustomobject]@{Step=$i;MMQ=@(0,1,0,1,1,0)[$i-1];Log=[int]($i -le 2);Chunks=$n;Scored=$n*2047}
}
function Read-Ppl([string]$raw,[int]$n){
    $s=$raw -replace '\x1b\[[0-9;]*m',''
    if($s -notmatch "calculating perplexity over $n chunks, n_ctx=4096, batch_size=2048, n_seq=1"){throw 'effective settings'}
    $rows=[regex]::Matches($s,'(?m)^[ \t]*(\d+)[ \t]+(\d+\.\d{4})[ \t]+(\d+\.\d{6})[ \t]+(\d+\.\d+)[ \t]*\r?$')
    if($rows.Count -ne $n){throw 'chunk count'}
    for($j=0;$j -lt $n;$j++){if([int]$rows[$j].Groups[1].Value -ne $j*4096){throw 'offset'}}
    $last=$rows[$n-1].Groups
    $final=[regex]::Matches($s,'Final estimate: PPL = (\d+\.\d{4}) ')
    if($final.Count -ne 1 -or $final[0].Groups[1].Value -ne $last[2].Value){throw 'final PPL'}
    $ppl=[double]$last[2].Value
    $mean=[double]$last[3].Value
    if($ppl -lt 1 -or [math]::Abs([math]::Log($ppl)-$mean) -gt 0.000052){throw 'NLL'}
    [pscustomobject]@{PPL=$ppl;MeanNLL=$mean;Chunks=$rows.Count;Processed=$rows.Count*4096;Scored=$rows.Count*2047}
}
function Get-Delta($off,$on){100.0*($on/$off-1)}
if($Mode -eq 'SelfTest'){
    $sample="calculating perplexity over 2 chunks, n_ctx=4096, batch_size=2048, n_seq=1`r`n       0  2.0000  0.693147  0.010000`r`n    4096  2.0000  0.693147  0.009000`r`nFinal estimate: PPL = 2.0000 +/- 0.01800"
    $test=Read-Ppl $sample 2
    if($test.Scored -ne 4094 -or [math]::Abs((Get-Delta 2 2.01)-0.5) -gt 1e-9){throw 'test'}
    $caught=$false
    try{Read-Ppl ($sample.Replace('4096  ','4097  ')) 2}catch{$caught=$true}
    if(!$caught){throw 'bad offset accepted'}
    'Synthetic parse, offset rejection and delta OK'
    return
}
if($Mode -eq 'Summary'){
    $runs=foreach($k in 3..6){
        $res=Get-Content "$base\$k\result.json" -Raw | ConvertFrom-Json
        if(!$res.Valid -or $res.Step -ne $k -or $res.MMQ -ne $plan[$k-1].MMQ -or $res.Metrics.Scored -ne 98256){throw "invalid $k"}
        $res
    }
    $a,$b,$c,$d=$runs.Metrics.PPL
    [pscustomobject]@{Off1=$a;On1=$b;On2=$c;Off2=$d;Pair1Pct=Get-Delta $a $b;Pair2Pct=Get-Delta $d $c
        MeanRatioPct=Get-Delta ($a+$d) ($b+$c);OffRange=[math]::Abs($a-$d);OnRange=[math]::Abs($b-$c)} |
        ConvertTo-Json | Tee-Object "$base\summary.json"
    return
}
if($Mode -eq 'Plan'){$plan;return}
function Assert-Hash($file,$expected){
    if((Get-FileHash -LiteralPath $file).Hash -ne $expected){throw "hash $file"}
}
Assert-Hash "$PSScriptRoot\runtime.sha256" '52764375560ef6aee6a088fa43f4c8c31ed5eb6278450fc09279940ad90c6bc0'
Assert-Hash $corpus '173c87a53759e0201f33e0ccf978e510c2042d7f2cb78229d9a50d79b9e7dd08'
Assert-Hash 'C:\llama-build\automation\w71\build-r-fmmq1\bin\Release\evox2-build.json' '4A49CD084D77D445579CB55CE0FA5973336742ABC08E41B2743BE9B14E0C0836'
if(@(Get-ChildItem $bin -File -Recurse).Count -ne 271){throw 'runtime inventory'}
foreach($line in Get-Content "$PSScriptRoot\runtime.sha256"){Assert-Hash "$bin\$($line.Substring(66))" $line.Substring(0,64)}
$hash='552A7A162F6A620C3AA0850D070086BC2B95094E0A4E8B860694C7F212CB59D8'
if((Get-Item $model).Length -ne 93484237760){throw 'model'}
$files=@($PSCommandPath,$adlx,"$bench\Monitor-LlamaProcess.ps1","$bench\Evox2.Benchmark.psm1","$bench\Evox2.Memory.psm1","$bench\Evox2.OsStartup.psm1","$toolsDir\lib\Evox2.Common.psm1","$toolsDir\lib\Evox2.RuntimeDependencies.psm1")
$ids=Get-FileHash $files
Import-Module "$toolsDir\lib\Evox2.Common.psm1"
Import-Module "$bench\Evox2.OsStartup.psm1"
Import-Module "$bench\Evox2.Memory.psm1"
function Get-VideoInfo {
    Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Control\Video' | ForEach-Object {
        Get-ItemProperty ($_.PSPath+'\0000') -ErrorAction SilentlyContinue
    } | Where-Object DriverDesc -like '*8060*' | Select-Object DriverDesc,DriverVersion,HardwareInformation.qwMemorySize
}
if($Mode -eq 'Check'){Get-VideoInfo | Format-List; Get-Evox2SystemMemory | Format-List}
if($Mode -eq 'Check'){$ids | Format-List; 'Runtime, corpus, manifest and model size OK. Run checks full model hash.';return}
if(!$Step -or $env:SSH_CONNECTION -or !$env:LOCALAPPDATA -or !$env:TEMP -or !$env:TMP -or !$env:USERPROFILE){throw 'interactive user and Step required'}
if($Step -gt 1 -and !(Get-Content "$base\$($Step-1)\result.json" -Raw | ConvertFrom-Json).Valid){throw 'previous run'}
$dir="$base\$Step"
if(Test-Path $dir){throw 'use a new series'}
$cfg=$plan[$Step-1]
$argv="-m $model -f $corpus -c 4096 -b 2048 -ub 1024 -t 4 -tb 4 -ngl all -ctk f16 -ctv f16 -fa on -lv 4 --fit off --warmup --chunks $($cfg.Chunks) --ppl-stride 0 --ppl-output-type 1"
if($PSScriptRoot -ne 'C:\llama-build\automation\d4a'){throw 'use fixed deployment'}
Assert-Hash $model $hash
if(Get-Process llama*,ninja*,clang*,cmake*,*adlx* -ErrorAction SilentlyContinue){throw 'competing process'}
if(Get-ChildItem Env: | Where-Object Name -match '^(LLAMA_ARG_|GGML_BACKEND_PATH|GGML_CUDA_ENABLE_UNIFIED_MEMORY|GGML_HIP_FAST_TG_DIRECT_DOT|GGML_PERF|GGML_CUDA_FORCE_)'){throw 'environment override'}
$env:GGML_HIP_FAST_PP_MMQ=[string]$cfg.MMQ
$env:GGML_HIP_FAST_PP_MMQ_LOG=[string]$cfg.Log
$vars=@{}
foreach($key in 'GGML_HIP_FAST_PP_MMQ','GGML_HIP_FAST_PP_MMQ_LOG','HIP_PATH','ROCM_PATH','HIP_VISIBLE_DEVICES','ROCR_VISIBLE_DEVICES','CUDA_VISIBLE_DEVICES','ROCBLAS_TENSILE_LIBPATH','HIPBLASLT_TENSILE_LIBPATH','HSA_OVERRIDE_GFX_VERSION','OMP_NUM_THREADS'){
    $vars[$key]=[Environment]::GetEnvironmentVariable($key)
}
New-Item -ItemType Directory -Path $dir | Out-Null
function Get-Snapshot {
    $os=Get-Evox2SystemMemory
    [ordered]@{Time=Get-Date -Format o;PMode=Get-Evox2PModeMetadata;FreeKiB=$os.Available/1KB;Memory=$os
        System=(Get-WinEvent -LogName System -MaxEvents 1).RecordId;Application=(Get-WinEvent -LogName Application -MaxEvents 1).RecordId}
}
$start=Get-Snapshot
[ordered]@{Plan=$cfg;Exe=$exe;Arguments=$argv;ModelSHA256=$hash;User=$env:USERNAME;Environment=$vars;Tools=$ids;Start=$start
    OsStartup=Get-Evox2OsStartup;Video=Get-VideoInfo} |
    ConvertTo-Json -Depth 8 | Set-Content "$dir\conditions.json" -Encoding UTF8
if(!$start.PMode.ProbeSucceeded -or $start.PMode.Mode -ne 'Performance' -or $start.FreeKiB -lt 4194304){throw 'start conditions'}
$r=[ordered]@{Step=$Step;MMQ=$cfg.MMQ;Valid=$false;Started=Get-Date -Format o}
try{
    $p=Start-Process $exe -WorkingDirectory $bin -ArgumentList $argv -PassThru -NoNewWindow -RedirectStandardOutput "$dir\stdout.log" -RedirectStandardError "$dir\stderr.log"
    $p.Handle | Out-Null
    $r.ProcessId=$p.Id
    Write-Host "PID $($p.Id) Logs $dir"
    try{
        $gpu=Start-Process $adlx -ArgumentList "--duration 0 --interval-ms 2000 --gpu-index 0 --target-pid $($p.Id) --output $dir\gpu.csv" -PassThru -NoNewWindow -RedirectStandardOutput "$dir\adlx.out" -RedirectStandardError "$dir\adlx.err"
        $gpu.Handle | Out-Null
        $mon=Start-Process powershell.exe -ArgumentList "-NoProfile -ExecutionPolicy RemoteSigned -File $bench\Monitor-LlamaProcess.ps1 -TargetProcessId $($p.Id) -LogPath $dir\resources.csv -RunId $Series-$Step -IntervalSeconds 2" -PassThru -NoNewWindow -RedirectStandardOutput "$dir\monitor.out" -RedirectStandardError "$dir\monitor.err"
        $mon.Handle | Out-Null
    }finally{
        $p.WaitForExit()
        $r.ExitCode=$p.ExitCode
        $r.ElapsedSec=($p.ExitTime-$p.StartTime).TotalSeconds
        $r.Finished=$p.ExitTime.ToString('o')
    }
    foreach($proc in $gpu,$mon){if(!$proc.WaitForExit(30000) -or $proc.ExitCode -ne 0){throw 'monitor failure'}}
    $r.End=Get-Snapshot
    $raw=[IO.File]::ReadAllText("$dir\stderr.log") + "`n" + [IO.File]::ReadAllText("$dir\stdout.log")
    if($r.ExitCode -ne 0){throw 'PPL failed'}
    $r.Metrics=Read-Ppl $raw $cfg.Chunks
    $r.Dispatch1024=[regex]::Matches($raw,'FAST_PP_MMQ weight=.*? T=1024 stream=\d+ action=dispatch reason=eligible').Count
    if($cfg.Log -and (($cfg.MMQ -and !$r.Dispatch1024) -or (!$cfg.MMQ -and ($raw -match 'action=dispatch' -or $raw -notmatch 'action=fallback reason=disabled')))){throw 'dispatch check'}
    if(!$cfg.Log -and $raw -match 'FAST_PP_MMQ weight='){throw 'diagnostic output'}
    foreach($csv in 'gpu.csv','resources.csv'){if(!(Import-Csv "$dir\$csv" | Select-Object -First 1)){throw "missing $csv"}}
    if(!$r.End.PMode.ProbeSucceeded -or $r.End.PMode.Mode -ne 'Performance'){throw 'PMode'}
    $r.Valid=$true
}finally{
    $r | ConvertTo-Json -Depth 7 | Tee-Object "$dir\result.json"
}

