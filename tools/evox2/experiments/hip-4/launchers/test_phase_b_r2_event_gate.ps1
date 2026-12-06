#requires -Version 5.1
param(
    [string]$R1ManifestJson = 'C:\llama-build\_logs\codex\hip4c4-r1-stage\phase_b_r1_manifest.json'
)
$ErrorActionPreference = 'Stop'

$bytes = [IO.File]::ReadAllBytes($PSCommandPath)
if (-not ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)) { throw 'Missing BOM' }
if ($bytes.Length -ge 6 -and $bytes[3] -eq 0xEF -and $bytes[4] -eq 0xBB -and $bytes[5] -eq 0xBF) { throw 'Duplicate BOM' }

function Get-Evox2AllowedAppReason($ev) {
    if ($null -eq $ev -or $ev.Channel -ne 'Application') { return $null }
    if ($null -eq $ev.Id -or $null -eq $ev.Level -or [string]::IsNullOrWhiteSpace([string]$ev.Message)) { return $null }
    try { $evId = [int64]$ev.Id; $evLvl = [int64]$ev.Level } catch { return $null }
    if ($evLvl -ne 4) { return $null }
    $m = [string]$ev.Message
    if ($ev.ProviderName -eq 'Microsoft-Windows-Security-SPP') {
        if ($evId -eq 16384) {
            if ($m -match '^Successfully scheduled Software Protection service for re-?start at .+\. Reason: RulesEngine\.$') {
                return 'Known Application Security-SPP Id=16384 Level=4 EN RulesEngine'
            }
            if (($m -match 'RulesEngine') -and ($m -match 'ソフトウェア保護サービス.*再起動をスケジュールしました')) {
                return 'Known Application Security-SPP Id=16384 Level=4 JA RulesEngine'
            }
        }
        if ($evId -eq 16394 -and $m -ceq 'Offline downlevel migration succeeded.') {
            return 'Known Application Security-SPP Id=16394 Level=4 Offline downlevel migration'
        }
    }
    if ($ev.ProviderName -eq 'SecurityCenter' -and $evId -eq 15 -and $m -ceq 'Updated Windows Defender status successfully to SECURITY_PRODUCT_STATE_ON.') {
        return 'Known Application SecurityCenter Id=15 Level=4 Defender status ON'
    }
    return $null
}

function Split-Evox2SysEvents([object[]]$Events) {
    $all = @($Events)
    if ($all.Count -eq 0) { return [ordered]@{ perf_disturbance = @(); disallowed = @() } }
    # Allow correlated Defender KB2267602 Security Intelligence update ONLY if ALL events are Level=4 WindowsUpdateClient (44/43/19) AND completion Id=19 for Defender KB2267602 is present
    $hasDefender19 = @($all | Where-Object {
        $_.Channel -eq 'System' -and $_.ProviderName -eq 'Microsoft-Windows-WindowsUpdateClient' -and
        $null -ne $_.Id -and [int64]$_.Id -eq 19 -and $null -ne $_.Level -and [int64]$_.Level -eq 4 -and
        ([string]$_.Message -match 'KB2267602' -or [string]$_.Message -match 'Microsoft Defender')
    }).Count -gt 0

    $perf = @(); $disallowed = @()
    foreach ($ev in $all) {
        $eid = if ($null -ne $ev.Id) { [int64]$ev.Id } else { -1 }
        $elvl = if ($null -ne $ev.Level) { [int64]$ev.Level } else { -1 }
        $msg = [string]$ev.Message
        $isWuDefender = ($hasDefender19 -and $ev.Channel -eq 'System' -and $ev.ProviderName -eq 'Microsoft-Windows-WindowsUpdateClient' -and $elvl -eq 4 -and (
            (($eid -eq 19 -or $eid -eq 43) -and ($msg -match 'KB2267602' -or $msg -match 'Microsoft Defender')) -or
            ($eid -eq 44 -and $msg -ceq 'Windows Update started downloading an update.')
        ))
        if ($isWuDefender) {
            $perf += $ev
        } else {
            $disallowed += $ev
        }
    }
    return [ordered]@{ perf_disturbance = $perf; disallowed = $disallowed }
}

function Assert-True($cond, $msg) { if (-not $cond) { throw "ASSERT FAILED: $msg" } }

# 1. Verify actual R1 64k-on SecurityCenter Id=15 + WindowsUpdateClient 71868-71870
$m = Get-Content -LiteralPath $R1ManifestJson -Raw | ConvertFrom-Json
$r64 = $m.runs[1]
$sc15 = $r64.post.app_disallowed[0]
Assert-True ($null -ne (Get-Evox2AllowedAppReason $sc15)) 'Actual R1 SecurityCenter Id=15 must be allowed'
$sysR1 = @($r64.post.sys_diff)
$sysSplit = Split-Evox2SysEvents $sysR1
Assert-True ($sysSplit.perf_disturbance.Count -eq 3 -and $sysSplit.disallowed.Count -eq 0) 'Actual R1 71868-71870 Defender update sequence must be perf_disturbance=3, disallowed=0'

# 2. Negative tests
$scWrongMsg = [PSCustomObject]@{ Channel='Application'; ProviderName='SecurityCenter'; Id=15; Level=4; Message='Updated Windows Defender status successfully to SECURITY_PRODUCT_STATE_OFF.' }
Assert-True ($null -eq (Get-Evox2AllowedAppReason $scWrongMsg)) 'SecurityCenter OFF message must be disallowed'

$scWarn = [PSCustomObject]@{ Channel='Application'; ProviderName='SecurityCenter'; Id=15; Level=3; Message=$sc15.Message }
Assert-True ($null -eq (Get-Evox2AllowedAppReason $scWarn)) 'SecurityCenter Level=3 must be disallowed'

$wuStandalone44 = [PSCustomObject]@{ Channel='System'; ProviderName='Microsoft-Windows-WindowsUpdateClient'; Id=44; Level=4; Message='Windows Update started downloading an update: KB2267602' }
$wuSplitBad = Split-Evox2SysEvents @($wuStandalone44)
Assert-True ($wuSplitBad.disallowed.Count -eq 1) 'Standalone EventID 44 without Id=19 completion must be disallowed'

$wuOtherKb = [PSCustomObject]@{ Channel='System'; ProviderName='Microsoft-Windows-WindowsUpdateClient'; Id=19; Level=4; Message='Installation Successful: KB5000000 Cumulative Update' }
$wuSplitOther = Split-Evox2SysEvents @($wuOtherKb)
Assert-True ($wuSplitOther.disallowed.Count -eq 1) 'Non-Defender WU event must be disallowed'

Write-Host 'ALL_PHASE_B_R2_EVENT_GATE_TESTS_PASS (R1_actual_SC15=OK, R1_actual_WU3=OK, negatives=OK, BOM=1)'
