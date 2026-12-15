#requires -Version 5.1
param([Parameter(Mandatory=$true)][ValidateSet('Old','Fixed')][string]$Variant,
      [Parameter(Mandatory=$true)][switch]$NumericAndSafetyApproved,
      [long]$SystemBefore = 76073,
      [long]$ApplicationBefore = 50772)
$ErrorActionPreference='Stop'
if(!$NumericAndSafetyApproved){throw 'Numerical and safety approval required'}
$base='C:\llama-build\automation'
$tool="$base\w72\tools\evox2\benchmark\Measure-LlamaCli.ps1"
$rt=if($Variant -eq 'Old'){"$base\w71\build-r-fmmq1\bin\Release"}else{"$base\w72\build-r-d5b2\bin\Release"}
$expected=if($Variant -eq 'Old'){'4a49cd084d77d445579cb55ce0fa5973336742abc08e41b2743be9b14e0c0836'}else{'6492837d2fbc6c95e5599a2c855b1db57d1c1c0c2e33a3f4d8af46e1ef3879e6'}
if((Get-FileHash "$rt\evox2-build.json").Hash -ne $expected){throw 'Build manifest changed'}
$promptPath='C:\llama\inputs\qwen38\nlp-survey-paper-japanese\long-input-abstract-out\data\nlp-survey-ch3-d3-b1.txt'
$modelPath='C:\llama\models\agentionai\Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf'
if((Get-FileHash $promptPath).Hash -ne '1709ebfd6f2e005d94af03fe7029e8d4d87f66ba1a22a226d9f63da6a003b601' -or (Get-Item $modelPath).Length -ne 93484237760){throw 'Input identity'}
if(Test-Path Env:GGML_CUDA_ENABLE_UNIFIED_MEMORY){throw 'Unexpected unified memory override'}
& powershell.exe -NoProfile -File "$PSScriptRoot\Invoke-D5B.ps1" -Action Preflight -SystemBefore $SystemBefore -ApplicationBefore $ApplicationBefore
if($LASTEXITCODE -ne 0){throw 'Preflight HOLD'}
$env:GGML_HIP_FAST_PP_MMQ='1'
$env:GGML_HIP_FAST_PP_MMQ_LOG='0'
& $tool -LocalConfig "$PSScriptRoot\pp.psd1" -LlamaCli "$rt\llama-cli.exe" -ModelFile $modelPath -InputFile $promptPath -Context 32768 -Batch 2048 -UBatch 1024 -FlashAttn auto -GenerationTokens 1024 -ExpectedBackend ROCm -UmaLabel UMA96GB -ResourceMonitor -CapturePhaseMarkers -RamDetail -AdlxMonitorExe "$base\hip-i3c3-b3\standard\evox2-adlx-gpu-monitor.exe" -ExtraArgs @('-tb','4','--ctx-checkpoints','0','--load-mode','none','--no-host','-s','42','-dev','ROCm0')
