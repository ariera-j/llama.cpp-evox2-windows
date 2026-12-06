#requires -Version 5.1
$ErrorActionPreference = 'Stop'

$tools = 'C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\benchmark'
$common = 'C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\lib\Evox2.Common.psm1'
Import-Module $common -Force
Import-Module (Join-Path $tools 'Evox2.Benchmark.psm1') -Force
Import-Module (Join-Path $tools 'Evox2.Memory.psm1') -Force

$run = 'C:\llama-build\automation\t4b1\run'
$exe = Join-Path $run 'evox2-tg-a0.exe'
$backend = Join-Path $run 'ggml-hip.dll'
$adlxExe = 'C:\llama-build\automation\hip-i3c3-b3\standard\evox2-adlx-gpu-monitor.exe'

$runId = 'hip4b2-verify-' + (Get-Date).ToString('yyyyMMdd-HHmmss')
$log = Join-Path 'C:\llama-build\_logs\codex' $runId
New-Item -ItemType Directory -Path $log -Force | Out-Null

# 1. Pre-run audit (non-CIM)
$sysPre = [int64](Get-WinEvent -LogName System -MaxEvents 1).RecordId
$appPre = [int64](Get-WinEvent -LogName Application -MaxEvents 1).RecordId
$pmodePre = Get-Evox2PModeMetadata
$memPre = Get-Evox2SystemMemory
$cPre = Get-Counter -Counter '\GPU Adapter Memory(*)\Dedicated Usage','\GPU Adapter Memory(*)\Shared Usage' -ErrorAction Stop
$gpuPre = @($cPre.CounterSamples | Where-Object { $_.InstanceName -like '*d862*' } | ForEach-Object { @{ Path=$_.Path; Value=$_.CookedValue } })

if (-not $pmodePre.ProbeSucceeded -or $pmodePre.Mode -ne 'Performance') {
    throw "Pre-run P-MODE gate failed: $($pmodePre.Mode)"
}
if ($memPre.Available -lt 17179869184) {
    throw "Pre-run RAM gate failed: Available=$($memPre.Available) < 16 GiB"
}
if (($memPre.CommitLimit - $memPre.Commit) -lt 17179869184) {
    throw "Pre-run Commit gate failed"
}

$envKeys = @(
    'HIP_VISIBLE_DEVICES','ROCR_VISIBLE_DEVICES','CUDA_VISIBLE_DEVICES','GPU_DEVICE_ORDINAL',
    'HSA_OVERRIDE_GFX_VERSION','GGML_CUDA_DEVICES','HIP_LAUNCH_BLOCKING','AMD_SERIALIZE_COPY',
    'GGML_CUDA_CUBLAS_COMPUTE_TYPE','GGML_CUDA_ENABLE_UNIFIED_MEMORY','GGML_CUDA_POOL_DEBUG',
    'GGML_BACKEND_PATH'
)
$envSnap = [ordered]@{}
foreach ($k in $envKeys) {
    $envSnap[$k] = [Environment]::GetEnvironmentVariable($k)
}

# 2. Launch worker + Monitor-LlamaProcess + ADLX (60s timeout, 10s drain)
$mode = 'verify'
$workerArgs = "$mode " + (ConvertTo-Evox2WindowsArgument -Value $backend)
$timer = [Diagnostics.Stopwatch]::StartNew()
$worker = $resource = $adlx = $null
$workerExitCode = $null
$timedOut = $false
$runError = $null
$drainWarnings = @()

try {
    $worker = Start-Process -FilePath $exe -ArgumentList $workerArgs `
        -WorkingDirectory $run -PassThru -NoNewWindow `
        -RedirectStandardOutput (Join-Path $log 'stdout.log') `
        -RedirectStandardError (Join-Path $log 'stderr.log')
    $workerHandle = $worker.Handle
    @{ Id=$worker.Id; StartTime=$worker.StartTime.ToString('o') } | ConvertTo-Json | Set-Content (Join-Path $log 'worker.json') -Encoding UTF8

    $monitorArgs = @(
        '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned', '-File',
        (Join-Path $tools 'Monitor-LlamaProcess.ps1'), '-TargetProcessId', "$($worker.Id)",
        '-IntervalSeconds', '2', '-LogPath', (Join-Path $log 'resources.csv')
    )
    $monitorLine = ($monitorArgs | ForEach-Object { ConvertTo-Evox2WindowsArgument -Value $_ }) -join ' '
    $resource = Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -ArgumentList $monitorLine `
        -WorkingDirectory $tools -PassThru -NoNewWindow `
        -RedirectStandardOutput (Join-Path $log 'resources.stdout.log') `
        -RedirectStandardError (Join-Path $log 'resources.stderr.log')
    $resHandle = $resource.Handle

    $adlx = Start-Evox2AdlxGpuMonitor -Executable $adlxExe -TargetProcessId $worker.Id -GpuIndex 0 `
        -IntervalMs 2000 -OutputPath (Join-Path $log 'gpu-metrics.csv') `
        -StdOutPath (Join-Path $log 'adlx.stdout.log') -StdErrPath (Join-Path $log 'adlx.stderr.log')
    $adlxHandle = $adlx.Handle

    @(
        @{ Role='resource'; Id=$resource.Id; StartTime=$resource.StartTime.ToString('o') }
        @{ Role='adlx'; Id=$adlx.Id; StartTime=$adlx.StartTime.ToString('o') }
    ) | ConvertTo-Json | Set-Content (Join-Path $log 'monitors.json') -Encoding UTF8

    $remaining = [int][Math]::Max(0, [Math]::Floor(60000 - $timer.Elapsed.TotalMilliseconds))
    if ($remaining -eq 0 -or -not $worker.WaitForExit($remaining)) {
        $timedOut = $true
        throw 'TG-A0 worker timeout (60s)'
    }
    $workerExitCode = $worker.ExitCode
    "$workerExitCode" | Set-Content (Join-Path $log 'worker-exit.txt') -Encoding UTF8
} catch {
    $runError = $_.Exception.Message
} finally {
    if ($worker -and -not $worker.HasExited) {
        try { $worker.Kill() } catch {}
    }
    $drain = [Diagnostics.Stopwatch]::StartNew()
    foreach ($proc in @($worker, $resource, $adlx)) {
        if (-not $proc) { continue }
        $rem = [int][Math]::Max(0, [Math]::Floor(10000 - $drain.Elapsed.TotalMilliseconds))
        if (-not $proc.WaitForExit($rem)) {
            if (-not $proc.HasExited) {
                try { $proc.Kill() } catch {}
                [void]$proc.WaitForExit(3000)
            }
            $drainWarnings += "PID $($proc.Id) did not exit cleanly within 10s drain (HasExited=$($proc.HasExited))"
        }
    }
}
$timer.Stop()

# 3. Post-run recovery check (up to 30s)
$recSw = [Diagnostics.Stopwatch]::StartNew()
$recSamples = @()
$recovered = $false
while ($recSw.Elapsed.TotalSeconds -lt 30) {
    $m = Get-Evox2SystemMemory
    $cg = Get-Counter -Counter '\GPU Adapter Memory(*)\Dedicated Usage','\GPU Adapter Memory(*)\Shared Usage' -ErrorAction Stop
    $ded = ($cg.CounterSamples | Where-Object { $_.InstanceName -like '*d862*' -and $_.Path -like '*dedicated*' } | Select-Object -First 1).CookedValue
    $sha = ($cg.CounterSamples | Where-Object { $_.InstanceName -like '*d862*' -and $_.Path -like '*shared*' } | Select-Object -First 1).CookedValue
    $resProcs = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { @('evox2-tg-a0','evox2-adlx-gpu-monitor') -contains $_.ProcessName.ToLower() } | Select-Object Id, ProcessName)
    $recSamples += [ordered]@{
        elapsed_s = [Math]::Round($recSw.Elapsed.TotalSeconds, 2)
        avail_bytes = $m.Available
        commit_bytes = $m.Commit
        gpu_dedicated_bytes = $ded
        gpu_shared_bytes = $sha
        residual_count = $resProcs.Count
    }
    if ($resProcs.Count -eq 0 -and $m.Available -ge 17179869184 -and $ded -le ($gpuPre[0].Value + 134217728)) {
        $recovered = $true
        if ($recSamples.Count -ge 3) { break }
    }
    Start-Sleep -Seconds 2
}

$pmodePost = Get-Evox2PModeMetadata
$sysPost = [int64](Get-WinEvent -LogName System -MaxEvents 1).RecordId
$appPost = [int64](Get-WinEvent -LogName Application -MaxEvents 1).RecordId
$sysDiff = @()
try {
    $sysDiff = @(Get-WinEvent -LogName System -FilterXPath "*[System[EventRecordID > $sysPre]]" -ErrorAction Stop | ForEach-Object {
        @{ RecordId=$_.RecordId; Time=$_.TimeCreated.ToString('o'); Provider=$_.ProviderName; Id=$_.Id; Level=$_.LevelDisplayName; Msg=($_.Message -replace '\s+',' ').Substring(0,[Math]::Min(200,($_.Message -replace '\s+',' ').Length)) }
    })
} catch {}
$appDiff = @()
try {
    $appDiff = @(Get-WinEvent -LogName Application -FilterXPath "*[System[EventRecordID > $appPre]]" -ErrorAction Stop | ForEach-Object {
        @{ RecordId=$_.RecordId; Time=$_.TimeCreated.ToString('o'); Provider=$_.ProviderName; Id=$_.Id; Level=$_.LevelDisplayName; Msg=($_.Message -replace '\s+',' ').Substring(0,[Math]::Min(200,($_.Message -replace '\s+',' ').Length)) }
    })
} catch {}

$summary = [ordered]@{
    run_id = $runId
    log_dir = $log
    command = "$exe $workerArgs"
    elapsed_ms = [int]$timer.ElapsedMilliseconds
    worker_exit_code = $workerExitCode
    timed_out = $timedOut
    run_error = $runError
    drain_warnings = $drainWarnings
    env_vars = $envSnap
    pre = [ordered]@{
        sys_cursor = $sysPre; app_cursor = $appPre
        pmode = $pmodePre.Mode; pmode_ok = $pmodePre.ProbeSucceeded
        avail_bytes = $memPre.Available; commit_bytes = $memPre.Commit; commit_limit = $memPre.CommitLimit
        gpu_perfmon = $gpuPre
    }
    post = [ordered]@{
        sys_cursor = $sysPost; app_cursor = $appPost
        pmode = $pmodePost.Mode; pmode_ok = $pmodePost.ProbeSucceeded
        recovered = $recovered
        recovery_samples = $recSamples
        sys_diff = $sysDiff
        app_diff = $appDiff
    }
    stdout_content = (Get-Content -LiteralPath (Join-Path $log 'stdout.log') -Raw -ErrorAction SilentlyContinue)
    stderr_content = (Get-Content -LiteralPath (Join-Path $log 'stderr.log') -Raw -ErrorAction SilentlyContinue)
}
$summaryPath = Join-Path $log 'gpu-verify-summary.json'
$summary | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $summaryPath -Encoding UTF8
Write-Host "=== GPU VERIFY SUMMARY SAVED: $summaryPath ==="
Write-Host "log_dir=$log exit_code=$workerExitCode timed_out=$timedOut recovered=$recovered sys_diff=$($sysDiff.Count) app_diff=$($appDiff.Count)"
Write-Host "--- STDOUT ---"
Write-Host $summary.stdout_content
if ($workerExitCode -ne 0 -or $timedOut -or $runError) {
    exit 1
}
