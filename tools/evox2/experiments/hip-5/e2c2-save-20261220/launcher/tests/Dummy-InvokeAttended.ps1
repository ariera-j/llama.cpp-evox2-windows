#requires -Version 5.1
[CmdletBinding()]
param([string]$Mode,[string]$Case,[string]$TargetLuid,[string]$ExpectedBootFileTime,
    [long]$ReviewedSystem,[long]$ReviewedApplication,[switch]$OperatorReady)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$scenario = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'scenario') -Raw
$log = Join-Path $PSScriptRoot 'calls'
if ($Mode -ne 'Run' -or !$OperatorReady -or !$scenario) { throw 'Fixture only' }
Add-Content -LiteralPath $log -Value "$Case $ReviewedSystem $ReviewedApplication"
$n = @(Get-Content -LiteralPath $log).Count
if ($scenario -like 'hold*' -and $scenario -ne "hold$n") { $scenario='ok' }
if ($scenario -eq 'hang') { Start-Sleep -Seconds 6; exit 137 }
if ($scenario -eq 'none') { exit 1 }
if ($scenario -eq 'crash') { exit 137 }
$cell = (Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $PSScriptRoot 'ATTENDED-RUNS.json') | ConvertFrom-Json).$Case
$root = Join-Path $PSScriptRoot 'runs'
$i = 1
do {
    $id = $cell.run_id -replace '001$', $i.ToString('000')
    $dir = Join-Path $root $id
    $i++
} while (Test-Path -LiteralPath $dir)
$null = [IO.Directory]::CreateDirectory($dir)
Write-Host "Run directory: $dir"
$path = Join-Path $dir 'result.json'
$boot = @{boot_time_filetime=$ExpectedBootFileTime; boot_record_id=1}
$adapter = @{ok=$true; luid=$TargetLuid; instance_name=($TargetLuid+"_phys_0"); dedicated_bytes=0; shared_bytes=0}
$review = @{System=$ReviewedSystem; Application=$ReviewedApplication}
$after = @{System=$ReviewedSystem; Application=($ReviewedApplication+1)}
$context = [int]$cell.arguments[([array]::IndexOf(@($cell.arguments),'-c')+1)]
$r = @{
    finished_utc=[datetime]::UtcNow.ToString('o')
    case=$Case; directory=$dir; run_id=$id; planned_run_id=$cell.run_id; attempt=$id
    wall_seconds=$cell.wall_seconds; status='OPERATOR_REVIEW_REQUIRED'
    child_pid=123; child_creation_filetime='456'; child_exit_verified=$true; child_exit=0
    released=$true; job_query_ok=$true; residual_pids=@()
    resource_completion=@{ok=$true; receipt=@{run_id=$id; child_pid=123; child_creation_filetime='456'
        child_path=$cell.executable; samples_written=1; child_exit=0}}
    resource_exited=$true; resource_exit=0; resource_samples_verified=$true
    adlx_samples=2; adlx_exited=$true; adlx_exit=0; adlx_target_exit_verified=$true
    ram_detail_target_exit_verified=$true; ram_detail_exit_state=@{exit_code_ok=$true;exit_code=0}
    ram_detail=@{Status='Complete'; NativeMissing=0; Monitor=@{TargetStartUtc='2026-12-24T00:00:00Z'; ProcessFailures=0; NativeFailures=0; TargetId=123; StopReason='PostWindowComplete'}
        SystemRecovery='WithinTolerance'; GpuRecovery=@{Status='WithinTolerance'}}
    pmode_after=@{ProbeSucceeded=$true; Mode='Performance'}
    finished_memory=@{ram=16GB; commit=16GB}; boot_before=$boot; boot_after=$boot
    wddm_before=$adapter; wddm_after=$adapter
    cli_metrics=@{ActualContext=$context; GeneratedTokens=256; PromptTokens=$cell.expected_prompt}
    event_cursor_reviewed=$review; event_cursor_effective_preflight=$review
    event_cursor_effective_before_release=$review; event_observed_after=$after; event_cursor_effective_after=$after
    event_observed_before=$review; event_preflight_attempts=1; event_pre_release_attempts=1
    event_preflight_benign_count=0; event_pre_release_benign_count=0
    event_clean=$true; event_clean_mode='benign_known_only'; event_raw_count=1
    event_benign_auto_classified_count=1; event_unqualified_count=0
}
$code=0
switch ($scenario) {
    'stop' {
        $batch = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'batches/active')
        $null = New-Item -ItemType Directory -Path (Join-Path $PSScriptRoot "batches/$batch/stop")
    }
    'multiple' { $null = [IO.Directory]::CreateDirectory("$dir-extra") }
    'missing' { exit 0 }
    'broken' { [IO.File]::WriteAllText($path,'{'); exit 0 }
    'encoding' { [IO.File]::WriteAllBytes($path,@(123,255,125)); exit 0 }
    'over' { [IO.File]::WriteAllText($path,(' '*2097153)); exit 0 }
    'identity' { $r.run_id='e2c2-b03-off-002' }
    'adapter' { $r.wddm_after=$adapter.Clone(); $r.wddm_after.luid='other' }
    'boot' { $r.boot_after=$boot.Clone(); $r.boot_after.boot_record_id=2 }
    'gap' { $r.event_preflight_benign_count=2 }
    'm02' { $r.event_unqualified_count=1 }
    'mem' { $r.finished_memory.commit=15GB }
    'overflow' { $after.Application+=128; $r.event_raw_count=129; $r.event_benign_auto_classified_count=129 }
    'mode' { $r.event_clean_mode='zero_delta' }
    'duplicatekey' {
        [IO.File]::WriteAllText($path,('{"status":"HOLD",'+($r | ConvertTo-Json -Depth 10).Substring(1)))
        exit 0
    }
    'wrong' { $r.case='b05-off' }
    'path' { $r.directory='wrong' }
    'job' { $r.Remove('job_query_ok') }
    'residual' { $r.residual_pids=@(3) }
    'release' { $r.released='false' }
    'ram' { $r.ram_detail.SystemRecovery='AboveTolerance' }
    'gpu' { $r.ram_detail.GpuRecovery.Status='AboveTolerance' }
    'floor' { $r.finished_memory.ram=15GB }
    'monitor' { $r.stop_reason='monitor_ended' }
    'proof' { $r.resource_samples_verified=$false }
    'event' { $r.event_clean=$false }
    'rollback' { $after.System-- }
    'lost' { $r.Remove('event_cursor_effective_after') }
    'review' { $r.event_cursor_reviewed=@{System=1;Application=1} }
    'inconsistent' { $r.event_observed_after=$review }
    'exit' { $code=1 }
    'status' { $r.status='HOLD' }
    'competing' { $r.status='HOLD'; $r.stop_reason='competing_processes'; $code=1 }
    'audit' { $r.status='HOLD'; $r.stop_reason='unqualified_or_overflow'; $code=1 }
    "hold$n" { $r.status='HOLD'; $code=1 }
}
[IO.File]::WriteAllText($path,($r | ConvertTo-Json -Depth 10))
exit $code
