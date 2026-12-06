#requires -Version 5.1
param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('verify', 'fixed', 'rotate')]
    [string]$Mode,
    [Parameter(Mandatory=$true)]
    [ValidateSet('off', 'on')]
    [string]$DirectDot,
    [ValidateSet('none', 'selected', 'fallback')]
    [string]$DispatchProof = 'none',
    [ValidateSet('evox2-tg-a0.exe', 'evox2-tg-edges.exe', 'evox2-tg-edges-compact.exe')]
    [string]$WorkerName = 'evox2-tg-a0.exe',
    [ValidatePattern('^[0-9a-fA-F]{64}$')]
    [string]$WorkerSha256 = '28a705c4bc09a8e375f2dfd8c0c5161bc5ebd3517b740b2db710afa834b207e5',
    [Parameter(Mandatory=$true)]
    [ValidatePattern('^[0-9a-fA-F]{64}$')]
    [string]$HipDllSha256,
    [Parameter(Mandatory=$true)]
    [ValidatePattern('^luid_0x[0-9a-fA-F]{8}_0x[0-9a-fA-F]{8}_phys_[0-9]+$')]
    [string]$AdapterToken
)
$ErrorActionPreference = 'Stop'

$tools = 'C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\benchmark'
$common = 'C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\lib\Evox2.Common.psm1'
Import-Module $common -Force
Import-Module (Join-Path $tools 'Evox2.Benchmark.psm1') -Force
Import-Module (Join-Path $tools 'Evox2.Memory.psm1') -Force

$run = 'C:\llama-build\automation\t4c2\run'
if ($WorkerName -ne 'evox2-tg-a0.exe' -and $Mode -ne 'verify') {
    throw 'Edge fixtures may run only in verify mode'
}
if ($DispatchProof -ne 'none' -and $Mode -ne 'verify') {
    throw 'Dispatch evidence requires a separate verify process'
}
if ($WorkerName -eq 'evox2-tg-a0.exe' -and
    $WorkerSha256 -ne '28a705c4bc09a8e375f2dfd8c0c5161bc5ebd3517b740b2db710afa834b207e5') {
    throw 'TG-A0 EXE requires the fixed pin'
}
$exe = Join-Path $run $WorkerName
$backend = Join-Path $run 'ggml-hip.dll'
$adlxExe = 'C:\llama-build\automation\hip-i3c3-b3\standard\evox2-adlx-gpu-monitor.exe'

if ((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne $WorkerSha256) {
    throw 'TG worker EXE pin mismatch'
}
if ($HipDllSha256 -eq '0011aa3b85dd62cd117a65789e00a1156b70388c312f88bbf5495caeefbb0d37' -or
    (Get-FileHash -LiteralPath $backend -Algorithm SHA256).Hash -ne $HipDllSha256) {
    throw 'Expected the approved direct-dot HIP DLL'
}

$runId = "hip4c2-$DirectDot-$Mode-" + [guid]::NewGuid().ToString('N')
$log = Join-Path 'C:\llama-build\_logs\codex' $runId
New-Item -ItemType Directory -Path $log | Out-Null

function Get-PinnedGpuCounters {
    $rows = (Get-Counter -Counter '\GPU Adapter Memory(*)\Dedicated Usage','\GPU Adapter Memory(*)\Shared Usage' -ErrorAction Stop).CounterSamples
    $selected = @($rows | Where-Object { $_.InstanceName -eq $AdapterToken })
    $result = @{}
    foreach ($counter in @('dedicated', 'shared')) {
        $samples = @($selected | Where-Object { $_.Path -like "*\$counter usage" })
        if ($samples.Count -ne 1 -or $samples[0].Status -ne 0 -or $null -eq $samples[0].CookedValue -or
            [double]::IsNaN($samples[0].CookedValue) -or [double]::IsInfinity($samples[0].CookedValue) -or
            $samples[0].CookedValue -lt 0) {
            throw "GPU counter unavailable: $AdapterToken $counter"
        }
        $result[$counter] = $samples[0].CookedValue
    }
    return $result
}

function Get-EventDelta {
    param([string]$Channel, [long]$Before, [long]$After)
    $oldest = [long](Get-WinEvent -LogName $Channel -Oldest -MaxEvents 1 -ErrorAction Stop).RecordId
    if ($oldest -le 0 -or $Before -lt $oldest -or $After -lt $Before) { throw "Invalid event cursor: $Channel" }
    if ($After -eq $Before) { return }
    $events = @(Get-WinEvent -LogName $Channel -FilterXPath "*[System[EventRecordID > $Before and EventRecordID <= $After]]" -ErrorAction Stop)
    if ($events.Count -eq 0 -or ($events | Measure-Object -Property RecordId -Maximum).Maximum -ne $After) {
        throw "Incomplete event delta: $Channel"
    }
    $events | Select-Object RecordId, TimeCreated, @{Name='Channel';Expression={$Channel}}, ProviderName, Id, Level, LevelDisplayName, Message
}

function Test-Evox2AllowedEvent {
    param($EventItem)
    if ($null -eq $EventItem) { return $false }
    if ($EventItem.Channel -ne 'Application') { return $false }
    if ($EventItem.ProviderName -ne 'Microsoft-Windows-Security-SPP') { return $false }
    if ($null -eq $EventItem.Id -or $null -eq $EventItem.Level -or [string]::IsNullOrWhiteSpace([string]$EventItem.Message)) { return $false }
    try {
        if ([int64]$EventItem.Id -ne 16384) { return $false }
        if ([int64]$EventItem.Level -ne 4) { return $false }
    } catch {
        return $false
    }
    $msg = [string]$EventItem.Message
    if ($msg -notmatch 'RulesEngine') { return $false }
    if (($msg -match 'ソフトウェア保護サービス.*再起動をスケジュールしました') -or
        ($msg -match 'Software Protection service.*scheduled.*restart')) {
        return $true
    }
    return $false
}

function Split-Evox2EventDelta {
    param([object[]]$Events)
    $allowed = @()
    $disallowed = @()
    foreach ($ev in @($Events)) {
        if (Test-Evox2AllowedEvent -EventItem $ev) {
            $allowed += [ordered]@{
                RecordId = $ev.RecordId
                TimeCreated = $ev.TimeCreated
                Channel = $ev.Channel
                ProviderName = $ev.ProviderName
                Id = $ev.Id
                Level = $ev.Level
                LevelDisplayName = $ev.LevelDisplayName
                Message = $ev.Message
                allowed_reason = 'Known Application Microsoft-Windows-Security-SPP Id=16384 Level=4 RulesEngine restart schedule'
            }
        } else {
            $disallowed += $ev
        }
    }
    return [ordered]@{ allowed = $allowed; disallowed = $disallowed }
}

# 1. Pre-run audit (non-CIM)
$sysPre = [int64](Get-WinEvent -LogName System -MaxEvents 1).RecordId
$appPre = [int64](Get-WinEvent -LogName Application -MaxEvents 1).RecordId
$pmodePre = Get-Evox2PModeMetadata
$memPre = Get-Evox2SystemMemory
$gpuPre = Get-PinnedGpuCounters
$preDed = $gpuPre.dedicated
$preSha = $gpuPre.shared
if ($sysPre -le 0 -or $appPre -le 0) { throw 'Initial event cursor unavailable' }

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
    'GGML_BACKEND_PATH','GGML_HIP_FAST_TG_PROFILE',
    'GGML_HIP_FAST_TG_DIRECT_DOT','GGML_HIP_FAST_TG_DIRECT_DOT_LOG'
)
$envSnap = [ordered]@{}
foreach ($k in $envKeys) {
    $envSnap[$k] = [Environment]::GetEnvironmentVariable($k, 'Process')
    if ($null -ne $envSnap[$k]) { throw "Unexpected inherited environment: $k" }
}
$envSnap['GGML_HIP_FAST_TG_DIRECT_DOT'] = if ($DirectDot -eq 'on') { '1' } else { $null }
$envSnap['GGML_HIP_FAST_TG_DIRECT_DOT_LOG'] = if ($DispatchProof -ne 'none') { '1' } else { $null }
$envSnap | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $log 'conditions-env.json') -Encoding UTF8

# 2. Launch worker + Monitor-LlamaProcess + ADLX (60s timeout, 10s drain)
$workerArgs = "$Mode " + (ConvertTo-Evox2WindowsArgument -Value $backend)
$timer = [Diagnostics.Stopwatch]::StartNew()
$worker = $resource = $adlx = $null
$workerExitCode = $null
$timedOut = $false
$runError = $null
$drainWarnings = @()

try {
    [Environment]::SetEnvironmentVariable('GGML_HIP_FAST_TG_DIRECT_DOT', $envSnap['GGML_HIP_FAST_TG_DIRECT_DOT'], 'Process')
    [Environment]::SetEnvironmentVariable('GGML_HIP_FAST_TG_DIRECT_DOT_LOG', $envSnap['GGML_HIP_FAST_TG_DIRECT_DOT_LOG'], 'Process')
    $worker = Start-Process -FilePath $exe -ArgumentList $workerArgs `
        -WorkingDirectory $run -PassThru -NoNewWindow `
        -RedirectStandardOutput (Join-Path $log 'stdout.log') `
        -RedirectStandardError (Join-Path $log 'stderr.log')
    $null = $worker.Handle
    [Environment]::SetEnvironmentVariable('GGML_HIP_FAST_TG_DIRECT_DOT', $null, 'Process')
    [Environment]::SetEnvironmentVariable('GGML_HIP_FAST_TG_DIRECT_DOT_LOG', $null, 'Process')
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
    $null = $resource.Handle

    $adlx = Start-Evox2AdlxGpuMonitor -Executable $adlxExe -TargetProcessId $worker.Id -GpuIndex 0 `
        -IntervalMs 2000 -OutputPath (Join-Path $log 'gpu-metrics.csv') `
        -StdOutPath (Join-Path $log 'adlx.stdout.log') -StdErrPath (Join-Path $log 'adlx.stderr.log')
    $null = $adlx.Handle

    @(
        @{ Role='resource'; Id=$resource.Id; StartTime=$resource.StartTime.ToString('o') }
        @{ Role='adlx'; Id=$adlx.Id; StartTime=$adlx.StartTime.ToString('o') }
    ) | ConvertTo-Json | Set-Content (Join-Path $log 'monitors.json') -Encoding UTF8

    $remaining = [int][Math]::Max(0, [Math]::Floor(60000 - $timer.Elapsed.TotalMilliseconds))
    if ($remaining -eq 0 -or -not $worker.WaitForExit($remaining)) {
        $timedOut = $true
        throw "TG-A0 $Mode worker timeout (60s)"
    }
    $workerExitCode = $worker.ExitCode
    "$workerExitCode" | Set-Content (Join-Path $log 'worker-exit.txt') -Encoding UTF8
} catch {
    $runError = $_.Exception.Message
} finally {
    [Environment]::SetEnvironmentVariable('GGML_HIP_FAST_TG_DIRECT_DOT', $null, 'Process')
    [Environment]::SetEnvironmentVariable('GGML_HIP_FAST_TG_DIRECT_DOT_LOG', $null, 'Process')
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

# 3. Post-run recovery check (up to 30s, require 3 consecutive samples meeting all tolerance checks)
$recSw = [Diagnostics.Stopwatch]::StartNew()
$recSamples = @()
$consecutiveOk = 0
$recovered3Consecutive = $false
while ($recSw.Elapsed.TotalSeconds -lt 30) {
    $m = Get-Evox2SystemMemory
    $gpuPost = Get-PinnedGpuCounters
    $ded = $gpuPost.dedicated
    $sha = $gpuPost.shared
    $resProcs = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { @('evox2-tg-a0','evox2-tg-edges','evox2-tg-edges-compact','evox2-adlx-gpu-monitor') -contains $_.ProcessName.ToLower() } | Select-Object Id, ProcessName)
    $availCommit = $m.CommitLimit - $m.Commit
    $sampleOk = ($resProcs.Count -eq 0 -and $m.Available -ge 17179869184 -and $availCommit -ge 17179869184 -and $ded -le ($preDed + 134217728) -and $sha -le ($preSha + 134217728))
    if ($sampleOk) { $consecutiveOk++ } else { $consecutiveOk = 0 }
    $recSamples += [ordered]@{
        elapsed_s = [Math]::Round($recSw.Elapsed.TotalSeconds, 2)
        avail_bytes = $m.Available
        commit_bytes = $m.Commit
        avail_commit_bytes = $availCommit
        gpu_dedicated_bytes = $ded
        gpu_shared_bytes = $sha
        residual_count = $resProcs.Count
        sample_ok = $sampleOk
        consecutive_ok = $consecutiveOk
    }
    if ($consecutiveOk -ge 3) {
        $recovered3Consecutive = $true
        break
    }
    Start-Sleep -Seconds 2
}

$pmodePost = Get-Evox2PModeMetadata
$sysPost = [int64](Get-WinEvent -LogName System -MaxEvents 1).RecordId
$appPost = [int64](Get-WinEvent -LogName Application -MaxEvents 1).RecordId
$sysDiff = @(Get-EventDelta -Channel System -Before $sysPre -After $sysPost)
$appDiff = @(Get-EventDelta -Channel Application -Before $appPre -After $appPost)
$appSplit = Split-Evox2EventDelta -Events $appDiff
$resourceRows = @(Import-Csv -LiteralPath (Join-Path $log 'resources.csv') -ErrorAction Stop)
$adlxRows = @(Import-Csv -LiteralPath (Join-Path $log 'gpu-metrics.csv') -ErrorAction Stop)
$resourceValid = @($resourceRows | Where-Object {
    $_.TargetPID -eq $worker.Id -and $_.NativeMemoryStatus -eq 'Complete' -and
    $_.ProcessMemoryStatus -eq 'Complete' -and $_.PerfMonSystemStatus -eq 'Complete' -and
    $_.PerfMonPidGpuStatus -eq 'Complete' -and $_.GpuProcessCountersAvailable -eq 'True' -and
    $_.TargetGPUDedicated_GiB -match '^\d+(\.\d+)?$' -and $_.TargetGPUShared_GiB -match '^\d+(\.\d+)?$'
}).Count
$adlxValid = @($adlxRows | Where-Object {
    $_.adlx_result -eq '0' -and $_.gpu_index -eq '0' -and $_.gpu_vram_mb -match '^\d+(\.\d+)?$' -and
    $_.gpu_clock_mhz -match '^\d+(\.\d+)?$' -and $_.gpu_vram_clock_mhz -match '^\d+(\.\d+)?$'
}).Count
$resourceOk = $resourceRows.Count -gt 0 -and $resourceValid -eq $resourceRows.Count
$adlxOk = $adlxRows.Count -gt 0 -and $adlxValid -eq $adlxRows.Count
$monitorExitOk = $resource -and $adlx -and $resource.HasExited -and $adlx.HasExited -and
    $resource.ExitCode -eq 0 -and $adlx.ExitCode -eq 0

$stdoutRaw = Get-Content -LiteralPath (Join-Path $log 'stdout.log') -Raw -ErrorAction SilentlyContinue
$stderrRaw = Get-Content -LiteralPath (Join-Path $log 'stderr.log') -Raw -ErrorAction SilentlyContinue
$passMarker = ($stdoutRaw -match ("(?m)^PASS\s+" + [regex]::Escape($Mode) + "\s*$"))

$dispatchCount = [regex]::Matches([string]$stderrRaw, '(?m)^ggml_hip: FAST TG direct dot dispatched \(K=640 M=2560 E=512 slots=10 T=1\)\r?$').Count
$dispatchOk = if ($DispatchProof -eq 'selected') { $dispatchCount -eq 1 } else { $dispatchCount -eq 0 }
$numeric = [regex]::Matches([string]$stdoutRaw, '(?m)^numeric,step=\d+,n=25600,[^\r\n]*,max_bound_fraction=([0-9.eE+-]+)\r?$')
$boundFraction = 0.0
$numericOk = $numeric.Count -eq 1 -and [double]::TryParse($numeric[0].Groups[1].Value,
    [Globalization.NumberStyles]::Float, [Globalization.CultureInfo]::InvariantCulture, [ref]$boundFraction) -and
    $boundFraction -ge 0 -and $boundFraction -le 1
$summary = [ordered]@{
    mode = $Mode
    direct_dot = $DirectDot
    dispatch_proof = $DispatchProof
    worker_sha256 = $WorkerSha256
    hip_dll_sha256 = $HipDllSha256
    adapter_token = $AdapterToken
    dispatch_ok = $dispatchOk
    dispatch_count = $dispatchCount
    numeric_ok = $numericOk
    max_bound_fraction = $boundFraction
    resource_ok = $resourceOk
    resource_valid_rows = $resourceValid
    adlx_valid_rows = $adlxValid
    monitor_exit_ok = [bool]$monitorExitOk
    adlx_ok = $adlxOk
    run_id = $runId
    log_dir = $log
    command = "$exe $workerArgs"
    elapsed_ms = [int]$timer.ElapsedMilliseconds
    worker_exit_code = $workerExitCode
    timed_out = $timedOut
    run_error = $runError
    pass_marker = $passMarker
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
        recovered_3_consecutive = $recovered3Consecutive
        recovery_samples = $recSamples
        sys_diff = $sysDiff
        app_diff = $appDiff
        sys_disallowed = $sysDiff
        app_allowed = $appSplit.allowed
        app_disallowed = $appSplit.disallowed
    }
    stdout_content = $stdoutRaw
    stderr_content = $stderrRaw
}
$summaryPath = Join-Path $log "gpu-$Mode-summary.json"
$summary | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $summaryPath -Encoding UTF8
Write-Host "=== GPU $Mode SUMMARY SAVED: $summaryPath ==="
Write-Host "run_id=$runId exit_code=$workerExitCode pass_marker=$passMarker timed_out=$timedOut recovered3=$recovered3Consecutive sys_diff=$($sysDiff.Count) app_diff=$($appDiff.Count) app_allowed=$($appSplit.allowed.Count) app_disallowed=$($appSplit.disallowed.Count)"
if ($workerExitCode -ne 0 -or $timedOut -or $runError -or -not $passMarker -or -not $recovered3Consecutive -or
    -not $dispatchOk -or -not $numericOk -or -not $resourceOk -or -not $adlxOk -or -not $monitorExitOk -or $drainWarnings.Count -gt 0 -or
    -not $pmodePost.ProbeSucceeded -or $pmodePost.Mode -ne 'Performance' -or
    $sysDiff.Count -gt 0 -or $appSplit.disallowed.Count -gt 0) {
    exit 1
}
