#requires -Version 5.1
<#
.SYNOPSIS
    EVO-X2 read-only manual startup check tool (STARTUP-CHECK-1-R2).
.DESCRIPTION
    Checks non-elevated privileges BEFORE importing any helper module.
    Dispatches each independent collection item as a bounded child process with
    real process-level timeouts, Kill() exit verification, SHA-256 pin verification
    of external tools, and strict manifest validation using official_previous_cursors.
    This tool is for startup information gathering only and does NOT grant
    official benchmark clearance or alter EventAudit/safety_hold/start cursors.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$ManifestPath,
    [string]$OutputRoot = '',
    [string]$RepoRoot = '',
    [ValidateRange(3, 120)][int]$ItemTimeoutSeconds = 15,
    [ValidateRange(1, 5)][int]$ActivitySampleCount = 2,
    [ValidateRange(100, 2000)][int]$ActivitySampleIntervalMs = 500,
    [string]$ChildItem = '',
    [string]$ChildOutFile = '',
    [string]$ChildJsonlFile = ''
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)

# Pre-import elevation check: reject elevated execution BEFORE Import-Module
$preIdentity = [Security.Principal.WindowsIdentity]::GetCurrent()
$prePrincipal = New-Object Security.Principal.WindowsPrincipal($preIdentity)
if ($prePrincipal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "Invoke-Evox2StartupCheck.ps1 must run with standard (non-elevated) privileges (rejected before Import-Module). Use Read-Evox2WerLimited.ps1 for elevated WER reading."
}

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Import-Module (Join-Path $scriptDir 'Evox2.StartupCheck.psm1') -Force
$elevation = Get-Evox2ElevationContext

if (-not (Test-Path -LiteralPath $ManifestPath)) {
    throw "ManifestPath not found: $ManifestPath"
}
$manifestItem = Get-Item -LiteralPath $ManifestPath -Force
if ($manifestItem.PSIsContainer -or ($manifestItem.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw "ManifestPath must be a regular file (not directory or reparse point): $ManifestPath"
}
$manifestRaw = [System.IO.File]::ReadAllText($manifestItem.FullName, (New-Object System.Text.UTF8Encoding($false)))
$manifest = ConvertFrom-Json -InputObject $manifestRaw
$null = Test-Evox2StartupManifest -Manifest $manifest

$effectiveRepoRoot = if (-not [string]::IsNullOrWhiteSpace($RepoRoot)) { $RepoRoot } elseif ($manifest.repo_root) { [string]$manifest.repo_root } else { '' }
if (-not (Test-Evox2SafePathString -Candidate $effectiveRepoRoot)) {
    throw "Unsafe RepoRoot: $effectiveRepoRoot"
}

$toolPaths = if ($manifest.PSObject.Properties['tool_paths']) { $manifest.tool_paths } else { $null }
function Get-PinnedTool {
    param([string]$Key)
    if ($null -eq $toolPaths -or -not $toolPaths.PSObject.Properties[$Key] -or $null -eq $toolPaths.$Key) {
        return $null
    }
    $entry = $toolPaths.$Key
    $rawPath = [string]$entry.path
    $resolvedPath = if ([IO.Path]::IsPathRooted($rawPath)) { $rawPath } else { Join-Path $scriptDir $rawPath }
    return (Test-Evox2PinnedFile -Path $resolvedPath -ExpectedSha256 ([string]$entry.expected_sha256))
}

function Read-ChannelDeltaBounded {
    param(
        [string]$Channel,
        [long]$PrevCursor,
        [string]$JsonlPath,
        [int]$MaxEvents,
        [int]$MaxXmlChars,
        [int]$MaxMsgChars
    )
    Write-Evox2Utf8NoBomText -Path $JsonlPath -Text ''
    $oldest = [long](Get-WinEvent -LogName $Channel -Oldest -MaxEvents 1 -ErrorAction Stop).RecordId
    $startCursor = [long](Get-WinEvent -LogName $Channel -MaxEvents 1 -ErrorAction Stop).RecordId
    $status = 'ok'
    $count = 0
    $expectedCount = 0
    $oversizedXmlCount = 0
    $truncatedMsgCount = 0
    $missingMsgCount = 0
    $missingMsgRecords = @()
    $countMismatch = $false
    $gapDetected = $false

    if ($startCursor -lt $PrevCursor) {
        return [ordered]@{
            channel                  = $Channel
            previous_official_cursor = $PrevCursor
            fetched_up_to_cursor     = $null
            observed_start_cursor    = $startCursor
            observed_end_cursor      = $startCursor
            oldest                   = $oldest
            status                   = 'cursor_rewound'
            gap_detected             = $false
            count                    = 0
            expected_count           = 0
            count_mismatch           = $false
            oversized_xml_count      = 0
            truncated_msg_count      = 0
            missing_msg_count        = 0
            missing_msg_records      = @()
            new_during_read          = 0
            unfetched_range          = $null
            is_complete_clean_delta  = $false
        }
    }

    if (($PrevCursor + 1) -lt $oldest) {
        $gapDetected = $true
        $status = 'log_gap_detected'
    }
    $lowerBound = [Math]::Max($PrevCursor, $oldest - 1)
    $fetchTo = $startCursor
    if ($startCursor -gt $lowerBound) {
        if (($fetchTo - $lowerBound) -gt $MaxEvents) {
            $fetchTo = $lowerBound + $MaxEvents
            $status = 'truncated_at_limit'
        }
        $expectedCount = $fetchTo - $lowerBound
        $xpath = "*[System[EventRecordID > $lowerBound and EventRecordID <= $fetchTo]]"
        $records = @(Get-WinEvent -LogName $Channel -FilterXPath $xpath -ErrorAction Stop | Sort-Object -Property RecordId)
        if ($records.Count -ne $expectedCount) {
            $countMismatch = $true
            if ($status -eq 'ok') { $status = 'incomplete_record_count' }
        }
        foreach ($ev in $records) {
            $rawXml = $ev.ToXml()
            $xmlStatus = 'ok'
            $storedXml = $rawXml
            if ([string]::IsNullOrEmpty($rawXml)) {
                $xmlStatus = 'missing_xml'
                $storedXml = $null
                $oversizedXmlCount++
            } elseif ($rawXml.Length -gt $MaxXmlChars) {
                $xmlStatus = 'oversized_incomplete'
                $storedXml = $null
                $oversizedXmlCount++
            }

            $msg = $ev.Message
            $msgStatus = 'ok'
            if ($null -eq $msg) {
                $msgStatus = 'missing_message'
                $msg = ''
                $missingMsgCount++
                if ($missingMsgRecords.Count -lt 64) {
                    $missingMsgRecords += [ordered]@{
                        record     = [long]$ev.RecordId
                        provider   = [string]$ev.ProviderName
                        id         = [int]$ev.Id
                        xml_status = $xmlStatus
                    }
                }
            } elseif ($msg.Length -gt $MaxMsgChars) {
                $msgStatus = 'truncated_incomplete'
                $msg = $msg.Substring(0, $MaxMsgChars)
                $truncatedMsgCount++
            }

            $recObj = [ordered]@{
                channel    = $Channel
                record     = [long]$ev.RecordId
                utc        = $ev.TimeCreated.ToUniversalTime().ToString('o')
                provider   = [string]$ev.ProviderName
                id         = [int]$ev.Id
                level      = [int]$ev.Level
                msg_status = $msgStatus
                message    = $msg
                xml_status = $xmlStatus
                xml_length = $(if ($rawXml) { $rawXml.Length } else { 0 })
                xml        = $storedXml
            }
            Append-Evox2JsonLine -Path $JsonlPath -RecordObject $recObj -Depth 5
            $count++
        }
    }

    $endCursor = [long](Get-WinEvent -LogName $Channel -MaxEvents 1 -ErrorAction Stop).RecordId
    $newDuringRead = [Math]::Max(0, $endCursor - $startCursor)
    $unfetched = $null
    if ($endCursor -gt $fetchTo) {
        $unfetched = [ordered]@{
            from_record_id = $fetchTo + 1
            to_record_id   = $endCursor
            count          = $endCursor - $fetchTo
        }
    }
    $clean = ($status -eq 'ok' -and (-not $gapDetected) -and (-not $countMismatch) -and $newDuringRead -eq 0 -and $oversizedXmlCount -eq 0 -and $truncatedMsgCount -eq 0 -and $missingMsgCount -eq 0)

    return [ordered]@{
        channel                  = $Channel
        previous_official_cursor = $PrevCursor
        fetched_up_to_cursor     = $fetchTo
        observed_start_cursor    = $startCursor
        observed_end_cursor      = $endCursor
        oldest                   = $oldest
        status                   = $status
        gap_detected             = $gapDetected
        count                    = $count
        expected_count           = $expectedCount
        count_mismatch           = $countMismatch
        oversized_xml_count      = $oversizedXmlCount
        truncated_msg_count      = $truncatedMsgCount
        missing_msg_count        = $missingMsgCount
        missing_msg_records      = $missingMsgRecords
        new_during_read          = $newDuringRead
        unfetched_range          = $unfetched
        is_complete_clean_delta  = $clean
    }
}

# ============================================================================
# CHILD WORKER DISPATCH MODE
# ============================================================================
if (-not [string]::IsNullOrWhiteSpace($ChildItem)) {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $capturedAt = [DateTime]::UtcNow.ToString('o')
    $status = 'ok'
    $missingReason = $null
    $data = $null
    $sourcePath = $ChildItem

    try {
        switch ($ChildItem) {
            'os_and_boot' {
                $sourcePath = 'Registry+KernelGeneral12+Evox2.OsStartup.psm1'
                $cv = Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -ErrorAction Stop
                $osInfo = [ordered]@{
                    ProductName      = [string]$cv.ProductName
                    ProductNameNote  = 'Registry ProductName preserves raw Windows value (e.g. Windows 10 Pro on build 26300); refer to CurrentBuild/UBR for actual OS release.'
                    DisplayVersion   = [string]$cv.DisplayVersion
                    CurrentBuild     = [string]$cv.CurrentBuild
                    UBR              = $cv.UBR
                    BuildLabEx       = [string]$cv.BuildLabEx
                }
                $bootEvent = Get-WinEvent -FilterHashtable @{
                    LogName = 'System'; ProviderName = 'Microsoft-Windows-Kernel-General'; Id = 12
                } -MaxEvents 1 -ErrorAction Stop
                [xml]$bootXml = $bootEvent.ToXml()
                $startNode = @($bootXml.Event.EventData.Data | Where-Object { $_.Name -eq 'StartTime' })
                if ($startNode.Count -ne 1 -or [string]::IsNullOrWhiteSpace($startNode[0].'#text')) {
                    throw 'Kernel-General/12 StartTime missing'
                }
                $bootDto = [DateTimeOffset]::Parse($startNode[0].'#text', [Globalization.CultureInfo]::InvariantCulture)
                $bootFt = $bootDto.UtcDateTime.ToFileTimeUtc()
                $bootParsed = ConvertFrom-Evox2FileTimeInt64 -RawFileTime $bootFt

                $startupExtra = $null
                $startupErr = $null
                try {
                    $pinnedStartup = Get-PinnedTool 'os_startup_module'
                    if ($pinnedStartup) {
                        Import-Module $pinnedStartup.path -Force
                        $startupExtra = Get-Evox2OsStartup
                    }
                } catch {
                    $startupErr = $_.Exception.Message
                    $status = 'partial'
                    $missingReason = "os_startup_module failed (os/boot preserved): $startupErr"
                }
                $data = [ordered]@{
                    os = $osInfo
                    boot = [ordered]@{
                        record_id    = [long]$bootEvent.RecordId
                        filetime_str = [string]$bootFt
                        filetime_i64 = [Int64]$bootFt
                        utc          = $bootParsed.utc
                        jst          = $bootParsed.jst
                        source       = 'System/Kernel-General/12'
                    }
                    os_startup       = $startupExtra
                    os_startup_error = $startupErr
                }
            }
            'dxgi_and_display_registry' {
                $sourcePath = 'DXGI(pinned)+DisplayClassRegistry'
                $dxgiData = $null; $dxgiErr = $null
                try {
                    $pinnedDxgi = Get-PinnedTool 'dxgi_script'
                    if ($pinnedDxgi) {
                        $dxgiData = @(& $pinnedDxgi.path)
                    } else {
                        $dxgiErr = 'dxgi_script_not_configured'
                    }
                } catch { $dxgiErr = $_.Exception.Message }

                $displayReg = @(); $displayErr = $null
                try {
                    $sub0 = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0000'
                    if (Test-Path -LiteralPath $sub0 -ErrorAction Stop) {
                        $props = Get-ItemProperty -LiteralPath $sub0 -ErrorAction Stop
                        $displayReg += [ordered]@{
                            subkey                        = $sub0
                            DriverDesc                    = $props.DriverDesc
                            DriverVersion                 = $props.DriverVersion
                            DriverDate                    = $props.DriverDate
                            MatchingDeviceId              = $props.MatchingDeviceId
                            HardwareInformation_qwMemSize = $props.'HardwareInformation.qwMemorySize'
                        }
                    }
                } catch { $displayErr = $_.Exception.Message }

                $data = [ordered]@{
                    dxgi             = $dxgiData
                    dxgi_error       = $dxgiErr
                    display_registry = $displayReg
                    display_error    = $displayErr
                    setupapi_status  = 'not_implemented_in_startup_check'
                }
            }
            'pmode' {
                $sourcePath = 'Evox2.Common.psm1(pinned):Get-Evox2PModeMetadata'
                $pinnedRtDep = Get-PinnedTool 'runtime_dependencies_module'
                if (-not $pinnedRtDep) { throw 'runtime_dependencies_module not configured in tool_paths' }
                $pinnedCommon = Get-PinnedTool 'common_module'
                if (-not $pinnedCommon) { throw 'common_module not configured in tool_paths' }
                Import-Module $pinnedCommon.path -Force
                $pmTimeout = [Math]::Max(500, [Math]::Min(30000, $ItemTimeoutSeconds * 1000))
                $data = Get-Evox2PModeMetadata -TaskTimeoutMs $pmTimeout
            }
            'git_status' {
                $sourcePath = 'git status --porcelain=v2 --branch'
                if (-not (Test-Path -LiteralPath $effectiveRepoRoot)) {
                    $status = 'missing_or_not_found'
                    $missingReason = "RepoRoot not found (git check optional): $effectiveRepoRoot"
                    $data = [ordered]@{ repo_root = $effectiveRepoRoot; skipped = $true }
                } else {
                    $innerTimeout = [Math]::Max(3, $ItemTimeoutSeconds - 3)
                    $st = Invoke-Evox2TimedProcess -FilePath 'git' -ArgumentList @('-C', $effectiveRepoRoot, 'status', '--porcelain=v2', '--branch') -TimeoutSec $innerTimeout
                    if ($st.timed_out) { throw (New-Object System.TimeoutException($st.stderr)) }
                    if ($st.exit_code -ne 0) {
                        if ($st.stderr -match 'dubious ownership') {
                            $status = 'skipped_ownership_mismatch'
                            $missingReason = 'git dubious ownership (operator user != clone owner); defer git check to Codex/evox2-runner.'
                            $data = [ordered]@{ repo_root = $effectiveRepoRoot; skipped = $true; reason = 'dubious_ownership' }
                        } else {
                            throw "git status exit $($st.exit_code): $($st.stderr)"
                        }
                    } else {
                        $head = Invoke-Evox2TimedProcess -FilePath 'git' -ArgumentList @('-C', $effectiveRepoRoot, 'rev-parse', 'HEAD') -TimeoutSec $innerTimeout
                        if ($head.timed_out) { throw (New-Object System.TimeoutException($head.stderr)) }
                        $lines = @($st.stdout -split "`r?`n" | Where-Object { $_ -ne '' })
                        $dirty = @($lines | Where-Object { -not $_.StartsWith('#') })
                        $data = [ordered]@{
                            repo_root    = $effectiveRepoRoot
                            head_sha     = $head.stdout.Trim()
                            status_lines = $lines
                            is_clean     = ($dirty.Count -eq 0)
                            dirty_count  = $dirty.Count
                        }
                    }
                }
            }
            'updates_and_ssh' {
                $sourcePath = 'Get-Service+Registry+EventLogs(WU,Defender,Store,SSH)+ProcessSamples'
                $svcResults = @()
                foreach ($name in @($manifest.services_to_check)) {
                    try {
                        $s = Get-Service -Name $name -ErrorAction Stop
                        $svcResults += [ordered]@{ name = $s.Name; status = [string]$s.Status; status_code = [int]$s.Status; state = 'ok'; error = $null }
                    } catch {
                        $svcResults += [ordered]@{ name = $name; status = $null; status_code = $null; state = (Get-Evox2ErrorCategory -ErrorRecord $_); error = $_.Exception.Message }
                    }
                }

                $pendingKeys = if ($manifest.PSObject.Properties['update_pending_reboot_keys']) { @($manifest.update_pending_reboot_keys) } else {
                    @(
                        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending',
                        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired',
                        'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\PendingFileRenameOperations',
                        'HKLM:\SOFTWARE\Microsoft\Updates\UpdateExeVolatile'
                    )
                }
                $pendingResults = @(); $anyPending = $false; $allSucceeded = $true
                foreach ($k in $pendingKeys) {
                    try {
                        if ($k -match '\\(PendingFileRenameOperations|UpdateExeVolatile)$') {
                            $parentKey = Split-Path -Parent $k; $valName = Split-Path -Leaf $k
                            $item = Get-ItemProperty -LiteralPath $parentKey -Name $valName -ErrorAction Stop
                            $val = $item.$valName
                            $present = ($null -ne $val -and (($val -is [int] -and $val -ne 0) -or ($val -isnot [int] -and @($val).Count -gt 0)))
                            if ($present) { $anyPending = $true }
                            $pendingResults += [ordered]@{ key = $k; present = $present; status = $(if ($present) { 'present' } else { 'absent' }) }
                        } else {
                            $exists = Test-Path -LiteralPath $k -ErrorAction Stop
                            if ($exists) { $anyPending = $true }
                            $pendingResults += [ordered]@{ key = $k; present = $exists; status = $(if ($exists) { 'present' } else { 'absent' }) }
                        }
                    } catch [System.Management.Automation.PSArgumentException] {
                        # Property does not exist on an accessible key -> genuinely absent
                        $pendingResults += [ordered]@{ key = $k; present = $false; status = 'absent' }
                    } catch {
                        $cat = Get-Evox2ErrorCategory -ErrorRecord $_
                        if ($cat -eq 'missing_or_not_found') {
                            $pendingResults += [ordered]@{ key = $k; present = $false; status = 'absent' }
                        } else {
                            $allSucceeded = $false
                            $pendingResults += [ordered]@{ key = $k; present = $null; status = $cat; error = $_.Exception.Message }
                        }
                    }
                }
                $overallPending = if ($anyPending) { 'pending_detected' } elseif ($allSucceeded) { 'none_detected_all_checked' } else { 'indeterminate_partial_checks' }

                # Defender signature version & last updated (explicit missing check)
                $defenderSig = [ordered]@{ status = 'ok'; av_version = $null; as_version = $null; last_updated = $null; error = $null }
                try {
                    $defKey = 'HKLM:\SOFTWARE\Microsoft\Windows Defender\Signature Updates'
                    if (Test-Path -LiteralPath $defKey -ErrorAction Stop) {
                        $dp = Get-ItemProperty -LiteralPath $defKey -ErrorAction Stop
                        $defenderSig.av_version = if ($dp.PSObject.Properties['AVSignatureVersion']) { [string]$dp.AVSignatureVersion } else { $null }
                        $defenderSig.as_version = if ($dp.PSObject.Properties['ASSignatureVersion']) { [string]$dp.ASSignatureVersion } else { $null }
                        if ($dp.PSObject.Properties['SignaturesLastUpdated'] -and $dp.SignaturesLastUpdated -is [byte[]] -and $dp.SignaturesLastUpdated.Length -eq 8) {
                            $ft = [BitConverter]::ToInt64($dp.SignaturesLastUpdated, 0)
                            $defenderSig.last_updated = ConvertFrom-Evox2FileTimeInt64 -RawFileTime $ft
                        }
                        if ([string]::IsNullOrWhiteSpace($defenderSig.av_version) -or [string]::IsNullOrWhiteSpace($defenderSig.as_version) -or $null -eq $defenderSig.last_updated -or (-not $defenderSig.last_updated.valid)) {
                            $defenderSig.status = 'partial_missing_fields'
                        }
                    } else { $defenderSig.status = 'missing_or_not_found' }
                } catch {
                    $defenderSig.status = Get-Evox2ErrorCategory -ErrorRecord $_
                    $defenderSig.error = $_.Exception.Message
                }

                $wuKbs = @(); $wuStatus = 'ok'; $wuErr = $null
                try {
                    $wuEvents = @(Get-WinEvent -FilterHashtable @{ LogName = 'System'; ProviderName = 'Microsoft-Windows-WindowsUpdateClient'; Id = @(19, 20, 43, 44) } -MaxEvents 20 -ErrorAction Stop)
                    foreach ($we in $wuEvents) {
                        $kbMatch = if ($we.Message -match '(KB\d{6,8})') { $Matches[1] } else { $null }
                        $wuKbs += [ordered]@{ record_id = [long]$we.RecordId; id = [int]$we.Id; utc = $we.TimeCreated.ToUniversalTime().ToString('o'); kb = $kbMatch; message_head = ([string]$we.Message).Substring(0, [Math]::Min(240, ([string]$we.Message).Length)) }
                    }
                } catch {
                    if ($_.FullyQualifiedErrorId -like 'NoMatchingEventsFound,*') { $wuStatus = 'ok_empty' }
                    else { $wuStatus = Get-Evox2ErrorCategory -ErrorRecord $_; $wuErr = $_.Exception.Message }
                }

                $storeHistory = @(); $storeStatus = 'ok'; $storeErr = $null
                try {
                    $stEvents = @(Get-WinEvent -LogName 'Microsoft-Windows-Store/Operational' -MaxEvents 15 -ErrorAction Stop)
                    foreach ($se in $stEvents) {
                        $storeHistory += [ordered]@{ record_id = [long]$se.RecordId; id = [int]$se.Id; level = [int]$se.Level; utc = $se.TimeCreated.ToUniversalTime().ToString('o'); message_head = ([string]$se.Message).Substring(0, [Math]::Min(200, ([string]$se.Message).Length)) }
                    }
                } catch {
                    if ($_.FullyQualifiedErrorId -like 'NoMatchingEventsFound,*') { $storeStatus = 'ok_empty' }
                    else { $storeStatus = Get-Evox2ErrorCategory -ErrorRecord $_; $storeErr = $_.Exception.Message }
                }

                $sshEvents = @(); $sshEvtStatus = 'ok'; $sshEvtErr = $null
                try {
                    $scmEvts = @(Get-WinEvent -FilterHashtable @{ LogName = 'System'; ProviderName = 'Service Control Manager'; Id = @(7031, 7034, 7036) } -MaxEvents 40 -ErrorAction Stop)
                    foreach ($se in $scmEvts) {
                        if ($se.Message -match 'OpenSSH|sshd') {
                            $sshEvents += [ordered]@{ record_id = [long]$se.RecordId; id = [int]$se.Id; level = [int]$se.Level; utc = $se.TimeCreated.ToUniversalTime().ToString('o'); message = [string]$se.Message }
                        }
                    }
                } catch {
                    if ($_.FullyQualifiedErrorId -like 'NoMatchingEventsFound,*') { $sshEvtStatus = 'ok_empty' }
                    else { $sshEvtStatus = Get-Evox2ErrorCategory -ErrorRecord $_; $sshEvtErr = $_.Exception.Message }
                }

                $updateProcs = @('MsMpEng', 'TiWorker', 'TrustedInstaller', 'MoUsoCoreWorker', 'UsoClient', 'WaaSMedicAgent', 'MicrosoftEdgeUpdate', 'WinStore.App', 'StoreExperienceHost')
                $samples = @()
                for ($i = 0; $i -lt $ActivitySampleCount; $i++) {
                    if ($i -gt 0) { Start-Sleep -Milliseconds $ActivitySampleIntervalMs }
                    $snap = @()
                    foreach ($p in @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $updateProcs -contains $_.ProcessName })) {
                        try {
                            $cpuVal = $null; $cpuStatus = 'ok'
                            try { $cpuVal = $p.TotalProcessorTime.TotalSeconds } catch { $cpuStatus = (Get-Evox2ErrorCategory -ErrorRecord $_) }
                            $snap += [ordered]@{ name = $p.ProcessName; pid = $p.Id; ws_bytes = $p.WorkingSet64; priv_bytes = $p.PrivateMemorySize64; cpu_sec = $cpuVal; cpu_status = $cpuStatus }
                        } finally { $p.Dispose() }
                    }
                    $samples += [ordered]@{ sample_index = $i; captured_at_utc = [DateTime]::UtcNow.ToString('o'); processes = $snap }
                }

                $data = [ordered]@{
                    services               = $svcResults
                    pending_reboot         = [ordered]@{ overall_status = $overallPending; any_pending = $anyPending; all_checks_succeeded = $allSucceeded; checks = $pendingResults }
                    defender_signatures    = $defenderSig
                    windows_update_events  = [ordered]@{ status = $wuStatus; error = $wuErr; items = $wuKbs }
                    store_update_events    = [ordered]@{ status = $storeStatus; error = $storeErr; items = $storeHistory }
                    ssh_events             = [ordered]@{ status = $sshEvtStatus; error = $sshEvtErr; items = $sshEvents }
                    update_process_samples = $samples
                    activity_judgment_note = 'Service Running state alone does not imply active update load; cpu_status=access_denied leaves CPU activity indeterminate.'
                }
            }
            'resources_and_competitors' {
                $sourcePath = 'GetPerformanceInfo(pinned)+PDH(pinned)+System.Diagnostics.Process'
                $sysMem = $null; $memErr = $null; $subFailed = $false
                try {
                    $pinnedMem = Get-PinnedTool 'memory_module'
                    if ($pinnedMem) {
                        Import-Module $pinnedMem.path -Force
                        $sysMem = Get-Evox2SystemMemory
                    } else { $memErr = 'memory_module_not_configured'; $subFailed = $true }
                } catch {
                    $memErr = $_.Exception.Message; $subFailed = $true
                }

                $gpuCounters = $null; $gpuErr = $null
                try {
                    $pinnedGpu = Get-PinnedTool 'gpu_host_script'
                    $pinnedPdh = Get-PinnedTool 'pdh_cs'
                    if ($pinnedGpu -and $pinnedPdh) {
                        $psExe = Join-Path $PSHOME 'powershell.exe'
                        $innerTimeout = [Math]::Max(3, $ItemTimeoutSeconds - 3)
                        $stdinFrames = "{`"id`":1,`"op`":`"ready`" }`n{`"id`":2,`"op`":`"sample`" }`n{`"id`":3,`"op`":`"shutdown`" }`n"
                        $gpuProc = Invoke-Evox2TimedProcess -FilePath $psExe -ArgumentList @('-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned', '-File', $pinnedGpu.path, '-PdhSource', $pinnedPdh.path) -TimeoutSec $innerTimeout -StdinText $stdinFrames
                        if ($gpuProc.timed_out) { throw (New-Object System.TimeoutException($gpuProc.stderr)) }
                        if ($gpuProc.exit_code -ne 0) { throw "Read-PpGpuHost exit $($gpuProc.exit_code): $($gpuProc.stderr)" }
                        $gpuCounters = @($gpuProc.stdout -split "`r?`n" | Where-Object { $_ -ne '' } | ForEach-Object { ConvertFrom-Json -InputObject $_ })
                    } else { $gpuErr = 'gpu_host_or_pdh_cs_not_configured'; $subFailed = $true }
                } catch { $gpuErr = $_.Exception.Message; $subFailed = $true }

                $compNames = if ($manifest.PSObject.Properties['competitor_process_names']) { @($manifest.competitor_process_names) } else { @('evox2-pp-a0','evox2-tg-a0','llama-cli','llama-server','llama-bench','ninja','cmake','clang','cl','test-backend-ops','MsMpEng','MicrosoftEdgeUpdate','setup','WinStore.App','StoreExperienceHost') }
                $competitors = @(); $compErr = $null
                try {
                    foreach ($proc in @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $compNames -contains $_.ProcessName })) {
                        try {
                            $startFt = $null; $startStatus = 'ok'
                            try { $startFt = [string]($proc.StartTime.ToUniversalTime().ToFileTimeUtc()) } catch { $startStatus = (Get-Evox2ErrorCategory -ErrorRecord $_) }
                            $competitors += [ordered]@{ pid = $proc.Id; name = $proc.ProcessName; creation_filetime = $startFt; start_time_status = $startStatus; ws_bytes = $proc.WorkingSet64; priv_bytes = $proc.PrivateMemorySize64 }
                        } finally { $proc.Dispose() }
                    }
                } catch { $compErr = $_.Exception.Message; $subFailed = $true }

                if ($subFailed) {
                    $status = 'partial'
                    $missingReason = (@($memErr, $gpuErr, $compErr) | Where-Object { $_ }) -join '; '
                }
                $data = [ordered]@{ memory = $sysMem; memory_error = $memErr; gpu_pdh_frames = $gpuCounters; gpu_pdh_error = $gpuErr; competitors = $competitors; competitors_error = $compErr }
            }
            'events_system' {
                $sourcePath = 'Get-WinEvent(System)'
                $el = $manifest.event_limits
                $maxEv = if ($el -and $el.PSObject.Properties['max_events_per_channel']) { [int]$el.max_events_per_channel } else { 2000 }
                $maxXml = if ($el -and $el.PSObject.Properties['max_xml_chars']) { [int]$el.max_xml_chars } else { 16384 }
                $maxMsg = if ($el -and $el.PSObject.Properties['max_message_chars']) { [int]$el.max_message_chars } else { 8192 }
                $data = Read-ChannelDeltaBounded -Channel 'System' -PrevCursor ([long]$manifest.official_previous_cursors.System) -JsonlPath $ChildJsonlFile -MaxEvents $maxEv -MaxXmlChars $maxXml -MaxMsgChars $maxMsg
            }
            'events_application' {
                $sourcePath = 'Get-WinEvent(Application)'
                $el = $manifest.event_limits
                $maxEv = if ($el -and $el.PSObject.Properties['max_events_per_channel']) { [int]$el.max_events_per_channel } else { 2000 }
                $maxXml = if ($el -and $el.PSObject.Properties['max_xml_chars']) { [int]$el.max_xml_chars } else { 16384 }
                $maxMsg = if ($el -and $el.PSObject.Properties['max_message_chars']) { [int]$el.max_message_chars } else { 8192 }
                $data = Read-ChannelDeltaBounded -Channel 'Application' -PrevCursor ([long]$manifest.official_previous_cursors.Application) -JsonlPath $ChildJsonlFile -MaxEvents $maxEv -MaxXmlChars $maxXml -MaxMsgChars $maxMsg
            }
            'fixed_inputs' {
                $sourcePath = 'Get-FileHash(manifest.fixed_files)'
                $results = @(); $passCount = 0; $failCount = 0; $unverifiedCount = 0
                $fixedMaxBytes = 268435456 # 256 MiB limit for fixed binary verification
                foreach ($entry in @($manifest.fixed_files)) {
                    $p = [string]$entry.path; $exp = [string]$entry.expected_sha256
                    $lbl = if ($entry.PSObject.Properties['label']) { [string]$entry.label } else { '' }
                    try {
                        $checked = Test-Evox2PinnedFile -Path $p -ExpectedSha256 $exp -MaxBytes $fixedMaxBytes
                        $passCount++
                        $results += [ordered]@{ label = $lbl; path = $checked.path; expected = $exp.ToLowerInvariant(); actual = $checked.sha256.ToUpperInvariant(); bytes = $checked.bytes; ok = $true; state = 'matched'; error = $null }
                    } catch {
                        $msg = $_.Exception.Message
                        $failCount++
                        $st = if ($msg -match 'exceeds MaxBytes') { $unverifiedCount++; 'unverified_size_limit' } elseif ($msg -match 'SHA-256 pin mismatch') { 'sha256_mismatch' } else { 'unverified_error' }
                        $results += [ordered]@{ label = $lbl; path = $p; expected = $exp.ToLowerInvariant(); actual = $null; bytes = $null; ok = $false; state = $st; error = $msg }
                    }
                }
                $data = [ordered]@{ total = $results.Count; pass_count = $passCount; fail_count = $failCount; unverified_count = $unverifiedCount; all_matched = ($failCount -eq 0); items = $results }
            }
            default { throw "Unknown ChildItem: $ChildItem" }
        }
    } catch {
        $status = Get-Evox2ErrorCategory -ErrorRecord $_
        $missingReason = $_.Exception.Message
    }
    $sw.Stop()
    Write-Evox2JsonFile -Path $ChildOutFile -DataObject ([ordered]@{
        item              = $ChildItem
        captured_at_utc   = $capturedAt
        source_path       = $sourcePath
        exit_status       = $status
        elapsed_ms        = $sw.ElapsedMilliseconds
        elevation_context = $elevation.elevation_label
        missing_reason    = $missingReason
        data              = $data
    }) -Depth 8
    exit 0
}

# ============================================================================
# PARENT ORCHESTRATOR MODE
# ============================================================================
$effectiveOutputRoot = if (-not [string]::IsNullOrWhiteSpace($OutputRoot)) { $OutputRoot } elseif ($manifest.PSObject.Properties['output_root'] -and $manifest.output_root) { [string]$manifest.output_root } else { (Join-Path $PWD 'evox2-startup-logs') }
$runStamp = [DateTime]::Now.ToString('yyyyMMdd-HHmmss')
$shortGuid = ([Guid]::NewGuid().ToString('N')).Substring(0, 8)
$outDir = Join-Path $effectiveOutputRoot ("startup-check-{0}-{1}-{2}" -f $runStamp, $PID, $shortGuid)
if (Test-Path -LiteralPath $outDir) {
    throw "Output directory already exists (non-overwrite guard): $outDir"
}
New-Item -ItemType Directory -Path $outDir -Force | Out-Null

$psExe = Join-Path $PSHOME 'powershell.exe'
$collectionStatuses = @()

function Invoke-ChildItem {
    param(
        [string]$ItemName,
        [int]$TimeoutSec,
        [string]$JsonlPath = ''
    )
    $res = $null
    try {
        $tmpOut = Join-Path $outDir (".tmp-{0}.json" -f $ItemName)
        $argList = @('-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned', '-File', $PSCommandPath, '-ManifestPath', $manifestItem.FullName, '-ChildItem', $ItemName, '-ChildOutFile', $tmpOut, '-ItemTimeoutSeconds', [string]$TimeoutSec, '-ActivitySampleCount', [string]$ActivitySampleCount, '-ActivitySampleIntervalMs', [string]$ActivitySampleIntervalMs)
        if ($effectiveRepoRoot) { $argList += @('-RepoRoot', $effectiveRepoRoot) }
        if ($JsonlPath) { $argList += @('-ChildJsonlFile', $JsonlPath) }

        $procRes = Invoke-Evox2TimedProcess -FilePath $psExe -ArgumentList $argList -TimeoutSec $TimeoutSec
        if ($procRes.timed_out) {
            $toStatus = if ($procRes.kill_failed) { 'timeout_kill_failed' } else { 'timeout' }
            $res = [ordered]@{
                item = $ItemName; captured_at_utc = [DateTime]::UtcNow.ToString('o')
                source_path = "child_process($ItemName)"; exit_status = $toStatus
                elapsed_ms = $procRes.elapsed_ms; elevation_context = $elevation.elevation_label
                missing_reason = $procRes.stderr; data = $null
            }
        } elseif (Test-Path -LiteralPath $tmpOut) {
            $rawChild = [System.IO.File]::ReadAllText($tmpOut, (New-Object System.Text.UTF8Encoding($false)))
            $res = ConvertFrom-Json -InputObject $rawChild
            Remove-Item -LiteralPath $tmpOut -Force -ErrorAction SilentlyContinue
        } else {
            $res = [ordered]@{
                item = $ItemName; captured_at_utc = [DateTime]::UtcNow.ToString('o')
                source_path = "child_process($ItemName)"; exit_status = 'error'
                elapsed_ms = $procRes.elapsed_ms; elevation_context = $elevation.elevation_label
                missing_reason = "Child exited with $($procRes.exit_code): $($procRes.stderr)"; data = $null
            }
        }
    } catch {
        $res = [ordered]@{
            item = $ItemName; captured_at_utc = [DateTime]::UtcNow.ToString('o')
            source_path = "child_process($ItemName)"; exit_status = 'error'
            elapsed_ms = 0; elevation_context = $elevation.elevation_label
            missing_reason = $_.Exception.Message; data = $null
        }
    }
    $script:collectionStatuses += [ordered]@{
        item = $res.item; captured_at_utc = $res.captured_at_utc; source_path = $res.source_path
        exit_status = $res.exit_status; elapsed_ms = $res.elapsed_ms
        elevation_context = $res.elevation_context; missing_reason = $res.missing_reason
    }
    return $res
}

$osRes = Invoke-ChildItem -ItemName 'os_and_boot' -TimeoutSec $ItemTimeoutSeconds
$gpuHwRes = Invoke-ChildItem -ItemName 'dxgi_and_display_registry' -TimeoutSec $ItemTimeoutSeconds
$pmodeRes = Invoke-ChildItem -ItemName 'pmode' -TimeoutSec $ItemTimeoutSeconds
$gitRes = Invoke-ChildItem -ItemName 'git_status' -TimeoutSec ($ItemTimeoutSeconds + 5)
$updatesRes = Invoke-ChildItem -ItemName 'updates_and_ssh' -TimeoutSec ($ItemTimeoutSeconds + 5)
$resourcesRes = Invoke-ChildItem -ItemName 'resources_and_competitors' -TimeoutSec ($ItemTimeoutSeconds + 5)

$sysJsonlPath = Join-Path $outDir 'events-system.jsonl'
$appJsonlPath = Join-Path $outDir 'events-application.jsonl'
$sysEvtRes = Invoke-ChildItem -ItemName 'events_system' -TimeoutSec ($ItemTimeoutSeconds * 2) -JsonlPath $sysJsonlPath
$appEvtRes = Invoke-ChildItem -ItemName 'events_application' -TimeoutSec ($ItemTimeoutSeconds * 2) -JsonlPath $appJsonlPath
$fixedRes = Invoke-ChildItem -ItemName 'fixed_inputs' -TimeoutSec ($ItemTimeoutSeconds * 2)

# Build wer-targets.json from events-application.jsonl (never report ok/0 when Application events failed or missing)
$werTargetsData = $null
$werErr = $null
$werStatus = 'ok'
try {
    if ($appEvtRes.exit_status -ne 'ok' -or (-not (Test-Path -LiteralPath $appJsonlPath))) {
        $werStatus = 'not_evaluated'
        $werErr = "Application event collection did not succeed (status=$($appEvtRes.exit_status)): $($appEvtRes.missing_reason)"
    } else {
        $werEvents = @()
        foreach ($line in [System.IO.File]::ReadLines($appJsonlPath, (New-Object System.Text.UTF8Encoding($false)))) {
            if ([string]::IsNullOrWhiteSpace($line)) { continue }
            $ev = ConvertFrom-Json -InputObject $line
            if ($ev.id -eq 1001 -and $ev.provider -eq 'Windows Error Reporting') {
                $reportId = $null; $storePath = $null; $eventType = $null; $p1 = $null; $p2 = $null
                if ($ev.xml_status -eq 'ok' -and $ev.xml) {
                    [xml]$x = $ev.xml
                    foreach ($d in @($x.SelectNodes("//*[local-name()='Data']"))) {
                        $n = $d.GetAttribute('Name')
                        if ($n -eq 'ReportId') { $reportId = [string]$d.InnerText }
                        elseif ($n -eq 'StorePath') { $storePath = [string]$d.InnerText }
                        elseif ($n -eq 'EventType') { $eventType = [string]$d.InnerText }
                        elseif ($n -eq 'P1') { $p1 = [string]$d.InnerText }
                        elseif ($n -eq 'P2') { $p2 = [string]$d.InnerText }
                    }
                }
                $werEvents += [ordered]@{ record = [long]$ev.record; report_id = $reportId; store_path = $storePath; event_type = $eventType; p1 = $p1; p2 = $p2; xml_status = $ev.xml_status }
            }
        }
        $resolvedTargets = Resolve-Evox2WerTargets -WerEvents $werEvents
        if ($appEvtRes.data -and (-not $appEvtRes.data.is_complete_clean_delta)) {
            $werStatus = 'partial'
            $werErr = 'Application event delta was incomplete (is_complete_clean_delta=false); WER targets may be partial.'
        }
        $werTargetsData = [ordered]@{
            total_wer_1001_events = $werEvents.Count
            unique_targets_count  = $resolvedTargets.Count
            classification_note   = 'No ReportId-only known-WER exclusion on Windows; classify with unmodified ThinkPad EventAudit first.'
            targets               = $resolvedTargets
        }
    }
} catch {
    $werStatus = Get-Evox2ErrorCategory -ErrorRecord $_
    $werErr = $_.Exception.Message
}
$collectionStatuses += [ordered]@{
    item = 'wer_targets'; captured_at_utc = [DateTime]::UtcNow.ToString('o')
    source_path = 'events-application.jsonl+Resolve-Evox2WerTargets'; exit_status = $werStatus
    elapsed_ms = 0; elevation_context = $elevation.elevation_label; missing_reason = $werErr
}

Write-Evox2JsonFile -Path (Join-Path $outDir 'environment.json') -DataObject ([ordered]@{
    schema_version    = 'evox2-startup-environment-v1'
    captured_at_utc   = [DateTime]::UtcNow.ToString('o')
    elevation_context = $elevation
    os_and_boot       = $osRes.data
    gpu_hardware      = $gpuHwRes.data
    pmode             = $pmodeRes.data
    git               = $gitRes.data
}) -Depth 8

Write-Evox2JsonFile -Path (Join-Path $outDir 'updates.json') -DataObject ([ordered]@{
    schema_version  = 'evox2-startup-updates-v1'
    captured_at_utc = $updatesRes.captured_at_utc
    exit_status     = $updatesRes.exit_status
    missing_reason  = $updatesRes.missing_reason
    data            = $updatesRes.data
}) -Depth 8

Write-Evox2JsonFile -Path (Join-Path $outDir 'resources.json') -DataObject ([ordered]@{
    schema_version  = 'evox2-startup-resources-v1'
    captured_at_utc = $resourcesRes.captured_at_utc
    exit_status     = $resourcesRes.exit_status
    missing_reason  = $resourcesRes.missing_reason
    data            = $resourcesRes.data
}) -Depth 8

Write-Evox2JsonFile -Path (Join-Path $outDir 'events-cursors.json') -DataObject ([ordered]@{
    schema_version            = 'evox2-startup-event-cursors-v1'
    captured_at_utc           = [DateTime]::UtcNow.ToString('o')
    note                      = 'Delta started from official_previous_cursors. Observed cursors are NOT bound as official next start cursors.'
    official_previous_cursors = $manifest.official_previous_cursors
    System                    = $sysEvtRes.data
    Application               = $appEvtRes.data
}) -Depth 8

Write-Evox2JsonFile -Path (Join-Path $outDir 'wer-targets.json') -DataObject ([ordered]@{
    schema_version  = 'evox2-startup-wer-targets-v1'
    captured_at_utc = [DateTime]::UtcNow.ToString('o')
    exit_status     = $werStatus
    missing_reason  = $werErr
    data            = $werTargetsData
}) -Depth 8

Write-Evox2JsonFile -Path (Join-Path $outDir 'fixed-inputs.json') -DataObject ([ordered]@{
    schema_version  = 'evox2-startup-fixed-inputs-v1'
    captured_at_utc = $fixedRes.captured_at_utc
    exit_status     = $fixedRes.exit_status
    missing_reason  = $fixedRes.missing_reason
    data            = $fixedRes.data
}) -Depth 8

Write-Evox2JsonFile -Path (Join-Path $outDir 'collection-status.json') -DataObject ([ordered]@{
    schema_version    = 'evox2-startup-collection-status-v1'
    captured_at_utc   = [DateTime]::UtcNow.ToString('o')
    elevation_context = $elevation
    statuses          = $collectionStatuses
}) -Depth 8

$fixedSummaryText = if ($fixedRes.data) { "$($fixedRes.data.pass_count)/$($fixedRes.data.total) matched (all_matched=$($fixedRes.data.all_matched))" } else { 'not_available' }
$summaryLines = @(
    '# EVO-X2 Startup Check Summary (R3)',
    '',
    "- **Captured (UTC)**: $([DateTime]::UtcNow.ToString('o'))",
    "- **Elevation Context**: $($elevation.elevation_label) ($($elevation.user_name))",
    "- **Fixed Inputs Match**: $fixedSummaryText",
    '- **Judgment Boundary**: Information collection only. NOT official benchmark clearance, NOT EventAudit replacement, NOT cursor binding.',
    '',
    '## Collection Status',
    '',
    '| Item | Status | Elapsed (ms) | Missing/Error |',
    '|---|---|---:|---|'
)
foreach ($st in $collectionStatuses) {
    $errTxt = if ($st.missing_reason) { (($st.missing_reason -replace "\r?\n", ' ') -replace '\|', '/') } else { '-' }
    $summaryLines += "| $($st.item) | $($st.exit_status) | $($st.elapsed_ms) | $errTxt |"
}
$summaryLines += @(
    '',
    '## Event Deltas and Completeness',
    '',
    '| Channel | Count/Expected | Missing Msg | Oversized XML | Clean Complete |',
    '|---|---|---|---|---|'
)
foreach ($pair in @(@('System', $sysEvtRes.data), @('Application', $appEvtRes.data))) {
    $cName = $pair[0]; $cData = $pair[1]
    if ($cData) {
        $summaryLines += "| $cName | $($cData.count)/$($cData.expected_count) | $($cData.missing_msg_count) | $($cData.oversized_xml_count) | $($cData.is_complete_clean_delta) |"
    } else {
        $summaryLines += "| $cName | not_available | - | - | False |"
    }
}
Write-Evox2Utf8NoBomText -Path (Join-Path $outDir 'SUMMARY.md') -Text (($summaryLines -join "`n") + "`n")

$outFiles = @(Get-ChildItem -LiteralPath $outDir -File | Where-Object { $_.Name -ne 'MANIFEST.json' -and $_.Name -ne 'SHA256SUMS' } | Sort-Object Name)
$shaLines = @()
$manifestFiles = @()
foreach ($f in $outFiles) {
    $h = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    $shaLines += "$h  $($f.Name)"
    $manifestFiles += [ordered]@{ name = $f.Name; bytes = $f.Length; sha256 = $h }
}
Write-Evox2JsonFile -Path (Join-Path $outDir 'MANIFEST.json') -DataObject ([ordered]@{
    schema_version    = 'evox2-startup-output-manifest-v1'
    created_at_utc    = [DateTime]::UtcNow.ToString('o')
    elevation_context = $elevation
    manifest_input    = $manifestItem.FullName
    files             = $manifestFiles
}) -Depth 6
$mHash = (Get-FileHash -LiteralPath (Join-Path $outDir 'MANIFEST.json') -Algorithm SHA256).Hash.ToLowerInvariant()
$shaLines += "$mHash  MANIFEST.json"
Write-Evox2Utf8NoBomText -Path (Join-Path $outDir 'SHA256SUMS') -Text (($shaLines -join "`n") + "`n")

Write-Output "Startup check completed: $outDir"
exit 0
