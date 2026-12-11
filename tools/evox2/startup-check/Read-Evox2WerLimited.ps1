#requires -Version 5.1
<#
.SYNOPSIS
    Operator-only elevated limited WER reader (self-contained, R2).
.DESCRIPTION
    - Self-contained: does NOT import modules or execute code from user-writable clones or manifests.
    - Dynamically measures actual elevation context (never hardcodes elevated_admin).
    - Enforces safe input/output roots (no UNC, traversal, wildcards, reparse points,
      or writing into user-writable/startup-output directories).
    - Reads TargetsJsonPath once as raw bytes, hashes those exact bytes, and validates schema/types.
    - Records read_approval_only=$true and event_disposition_approved=$false.
    Note: Requires operator rule revision approval and Windows verification before live use.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$TargetsJsonPath,
    [string]$SupplementOutputRoot = 'C:\ProgramData\Evox2\StartupCheckSupplements',
    [string[]]$AllowedOutputRoots = @('C:\ProgramData\Evox2\StartupCheckSupplements'),
    [string]$StartupOutputDir = '',
    $BootFileTime = $null,
    [ValidateRange(1, 128)][int]$MaxTargets = 32,
    [ValidateRange(1024, 10485760)][long]$MaxFileSizeBytes = 1048576,
    [ValidateRange(1024, 10485760)][long]$MaxTargetsFileBytes = 2097152,
    [string]$ApproveExactListHash = '',
    [switch]$InteractiveConfirm
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)

function Write-Utf8NoBom {
    param([string]$Path, [string]$Text)
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($Path, $Text, $utf8NoBom)
}

function Test-AdminSafePath {
    param(
        [Parameter(Mandatory = $true)][string]$CandidatePath,
        [string[]]$AllowedRoots = @(),
        [switch]$CheckExistingReparsePoints
    )
    if ([string]::IsNullOrWhiteSpace($CandidatePath)) { return @{ valid = $false; reason = 'empty_path' } }
    $trimmed = $CandidatePath.Trim()
    if ($trimmed.StartsWith('\\')) { return @{ valid = $false; reason = 'unc_path_rejected' } }
    if ($trimmed -match '[\*\?]') { return @{ valid = $false; reason = 'wildcard_rejected' } }
    if ($trimmed -match '(^|[\\/])\.\.([\\/]|$)') { return @{ valid = $false; reason = 'path_traversal_rejected' } }
    if ($trimmed -match "[\r\n`"'\`;&|\$<>]") { return @{ valid = $false; reason = 'unsafe_characters_rejected' } }
    if (-not [IO.Path]::IsPathRooted($trimmed)) { return @{ valid = $false; reason = 'relative_path_rejected' } }
    try { $fullPath = [IO.Path]::GetFullPath($trimmed) } catch { return @{ valid = $false; reason = 'invalid_path_format' } }

    if ($AllowedRoots.Count -gt 0) {
        $matched = $false
        $normFull = $fullPath.TrimEnd('\')
        foreach ($r in $AllowedRoots) {
            $normRoot = [IO.Path]::GetFullPath($r).TrimEnd('\')
            if ($normFull.Equals($normRoot, [System.StringComparison]::OrdinalIgnoreCase) -or
                $normFull.StartsWith($normRoot + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
                $matched = $true; break
            }
        }
        if (-not $matched) { return @{ valid = $false; reason = 'outside_allowed_roots' } }
    }

    if ($CheckExistingReparsePoints) {
        $cur = $fullPath
        while ($cur) {
            if (Test-Path -LiteralPath $cur) {
                $it = Get-Item -LiteralPath $cur -Force -ErrorAction Stop
                if ($it.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                    return @{ valid = $false; reason = 'reparse_point_rejected'; path = $cur }
                }
            }
            $parent = Split-Path -Parent $cur
            if (-not $parent -or $parent -eq $cur) { break }
            $cur = $parent
        }
    }
    return @{ valid = $true; full_path = $fullPath }
}

function Test-WerPathSafeLocal {
    param([string]$CandidatePath, [switch]$CheckReparse)
    $allowedRoots = @(
        'C:\ProgramData\Microsoft\Windows\WER\ReportArchive',
        'C:\ProgramData\Microsoft\Windows\WER\ReportQueue'
    )
    $base = Test-AdminSafePath -CandidatePath $CandidatePath -AllowedRoots $allowedRoots -CheckExistingReparsePoints:$CheckReparse
    if (-not $base.valid) { return $base }
    if ($base.full_path -notmatch '(?i)\\Report\.wer$') { return @{ valid = $false; reason = 'not_report_wer_file' } }
    return $base
}

function Get-LocalErrorCategory {
    param($ErrorRecord)
    $ex = $ErrorRecord.Exception
    $fqid = [string]$ErrorRecord.FullyQualifiedErrorId
    $msg = [string]$ex.Message
    if ($ex -is [System.UnauthorizedAccessException] -or $fqid -like '*UnauthorizedAccess*' -or $msg -match 'Access is denied|アクセスが拒否|0x80070005|Win32 error 5\b') {
        return 'access_denied'
    }
    if ($ex -is [System.IO.FileNotFoundException] -or $ex -is [System.IO.DirectoryNotFoundException] -or $fqid -like 'PathNotFound*') {
        return 'missing_or_not_found'
    }
    return 'error'
}

function Convert-FileTimeLocal {
    param($RawFileTime, $BootFt)
    $parsedFt = [Int64]0
    $rawStr = [string]$RawFileTime
    if ([string]::IsNullOrWhiteSpace($rawStr) -or -not [Int64]::TryParse($rawStr.Trim(), [ref]$parsedFt)) {
        return [ordered]@{ valid = $false; raw = $RawFileTime; error = 'invalid_filetime_format' }
    }
    if ($parsedFt -le 0 -or $parsedFt -gt 2650467743999999999) {
        return [ordered]@{ valid = $false; raw = $parsedFt; error = 'filetime_out_of_range' }
    }
    $dto = [DateTimeOffset]::FromFileTime($parsedFt)
    $utc = $dto.ToUniversalTime()
    try {
        $jst = [TimeZoneInfo]::ConvertTime($dto, [TimeZoneInfo]::FindSystemTimeZoneById('Tokyo Standard Time'))
    } catch {
        $jst = $utc.ToOffset([TimeSpan]::FromHours(9))
    }
    $res = [ordered]@{ valid = $true; filetime_int64 = $parsedFt; filetime_str = [string]$parsedFt; utc = $utc.ToString('o'); jst = $jst.ToString('o'); delta_from_boot_sec = $null; relation_to_boot = 'unknown' }
    if ($null -ne $BootFt -and -not [string]::IsNullOrWhiteSpace([string]$BootFt)) {
        $bft = [Int64]0
        if ([Int64]::TryParse(([string]$BootFt).Trim(), [ref]$bft) -and $bft -gt 0) {
            $diffTicks = [decimal]($parsedFt - $bft)
            $deltaSec = [decimal]::Divide($diffTicks, 10000000)
            $absSec = [Math]::Abs($deltaSec)
            $res.delta_from_boot_sec = [double]$deltaSec
            $res.delta_from_boot_sec_exact = $deltaSec.ToString('0.#######', [Globalization.CultureInfo]::InvariantCulture)
            $res.abs_delta_sec_exact = $absSec.ToString('0.#######', [Globalization.CultureInfo]::InvariantCulture)
            $res.relation_to_boot = if ($parsedFt -lt $bft) { 'before_boot' } elseif ($parsedFt -gt $bft) { 'after_boot' } else { 'at_boot' }
        }
    }
    return $res
}

function Parse-WerLocal {
    param([string[]]$Lines, $BootFt)
    $allowed = @{
        'IntegratorReportIdentifier' = 'integrator_report_identifier'
        'ReportIdentifier'           = 'report_identifier'
        'EventTime'                  = 'event_time_raw'
        'EventType'                  = 'event_type'
        'OriginalFilename'           = 'original_filename'
        'AppName'                    = 'app_name'
        'AppPath'                    = 'app_path'
        'FriendlyEventName'          = 'friendly_event_name'
    }
    $seen = @{}
    $ext = [ordered]@{
        integrator_report_identifier = $null; report_identifier = $null; event_time_raw = $null; event_time = $null
        event_type = $null; original_filename = $null; app_name = $null; app_path = $null; friendly_event_name = $null
        signatures = [ordered]@{}; missing_fields = @(); duplicate_fields_detected = $false; duplicate_field_names = @()
    }
    foreach ($line in $Lines) {
        if ($line -match '^\s*([^=]+?)=(.*)$') {
            $k = $Matches[1].Trim(); $v = $Matches[2].Trim()
            if ($allowed.ContainsKey($k)) {
                if ($seen.ContainsKey($k)) {
                    $ext.duplicate_fields_detected = $true
                    if ($ext.duplicate_field_names -notcontains $k) { $ext.duplicate_field_names += $k }
                    continue
                }
                $seen[$k] = $true
                $ext[$allowed[$k]] = $(if ($v -eq '') { $null } else { $v })
            } elseif ($k -match '^(Sig|Ns)\[\d+\]\.(Name|Value)$' -and $ext.signatures.Count -lt 32) {
                $ext.signatures[$k] = $v
            }
        }
    }
    if ([string]::IsNullOrWhiteSpace($ext.integrator_report_identifier)) {
        $ext.integrator_report_identifier = $null; $ext.missing_fields += 'IntegratorReportIdentifier'
    }
    if ([string]::IsNullOrWhiteSpace($ext.report_identifier)) {
        $ext.report_identifier = $null; $ext.missing_fields += 'ReportIdentifier'
    }
    if ($null -ne $ext.event_time_raw) {
        $ext.event_time = Convert-FileTimeLocal -RawFileTime $ext.event_time_raw -BootFt $BootFt
    } else { $ext.missing_fields += 'EventTime' }
    return $ext
}

# Measure actual elevation dynamically
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
$isElevated = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$elevation = [ordered]@{
    user_name       = $identity.Name
    user_sid        = $identity.User.Value
    is_elevated     = $isElevated
    elevation_label = $(if ($isElevated) { 'elevated_admin' } else { 'non_elevated_standard' })
}

# Validate input and output paths strictly
$inCheck = Test-AdminSafePath -CandidatePath $TargetsJsonPath -CheckExistingReparsePoints
if (-not $inCheck.valid) { throw "Unsafe TargetsJsonPath ($($inCheck.reason)): $TargetsJsonPath" }
if (-not (Test-Path -LiteralPath $inCheck.full_path)) { throw "TargetsJsonPath not found: $($inCheck.full_path)" }
$tItem = Get-Item -LiteralPath $inCheck.full_path -Force
if ($tItem.PSIsContainer) { throw "TargetsJsonPath must be a regular file: $($inCheck.full_path)" }
if ($tItem.Length -gt $MaxTargetsFileBytes) { throw "TargetsJsonPath exceeds MaxTargetsFileBytes ($MaxTargetsFileBytes): $($tItem.Length)" }

$outRootCheck = Test-AdminSafePath -CandidatePath $SupplementOutputRoot -AllowedRoots $AllowedOutputRoots -CheckExistingReparsePoints
if (-not $outRootCheck.valid) { throw "Unsafe SupplementOutputRoot ($($outRootCheck.reason)): $SupplementOutputRoot" }

# Read input ONCE as raw byte[] so hash and parsed content are guaranteed identical
$rawBytes = [System.IO.File]::ReadAllBytes($tItem.FullName)
if ($rawBytes.Length -gt $MaxTargetsFileBytes) { throw "TargetsJsonPath bytes exceed MaxTargetsFileBytes ($MaxTargetsFileBytes)." }
$shaIn = [System.Security.Cryptography.SHA256]::Create()
$targetsSha256 = ([BitConverter]::ToString($shaIn.ComputeHash($rawBytes)) -replace '-', '').ToLowerInvariant()
$shaIn.Dispose()

$doc = ConvertFrom-Json -InputObject ([System.Text.Encoding]::UTF8.GetString($rawBytes))
$targets = $null
if ($doc.PSObject.Properties['data'] -and $doc.data.PSObject.Properties['targets']) {
    $targets = @($doc.data.targets)
} elseif ($doc.PSObject.Properties['targets']) {
    $targets = @($doc.targets)
} else { throw 'TargetsJsonPath does not contain a valid targets array.' }

if ($targets.Count -gt $MaxTargets) {
    throw "Target count ($($targets.Count)) exceeds MaxTargets ($MaxTargets)."
}

$origPkgSha = $null
if (-not [string]::IsNullOrWhiteSpace($StartupOutputDir)) {
    $suCheck = Test-AdminSafePath -CandidatePath $StartupOutputDir -CheckExistingReparsePoints
    if (-not $suCheck.valid) { throw "Unsafe StartupOutputDir ($($suCheck.reason)): $StartupOutputDir" }
    if ($outRootCheck.full_path.StartsWith($suCheck.full_path.TrimEnd('\') + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
        throw 'SupplementOutputRoot must NOT be inside StartupOutputDir.'
    }
    $origSums = Join-Path $suCheck.full_path 'SHA256SUMS'
    if (Test-Path -LiteralPath $origSums) {
        $origPkgSha = (Get-FileHash -LiteralPath $origSums -Algorithm SHA256).Hash.ToLowerInvariant()
    }
}

$approvedItems = @()
foreach ($t in $targets) {
    if (-not $t.PSObject.Properties['target_report_wer']) { continue }
    $p = [string]$t.target_report_wer
    $rid = if ($t.PSObject.Properties['report_id']) { [string]$t.report_id } else { '' }
    $rids = @()
    if ($t.PSObject.Properties['record_ids'] -and $null -ne $t.record_ids) {
        foreach ($r in @($t.record_ids)) { $rids += [long]$r }
    }
    $check = Test-WerPathSafeLocal -CandidatePath $p
    $approvedItems += [ordered]@{
        report_id         = $rid
        record_ids        = $rids
        target_report_wer = $(if ($check.valid) { $check.full_path } else { $p })
        precheck_valid    = $check.valid
        precheck_reason   = $(if ($check.valid) { $null } else { $check.reason })
    }
}

$validCandidates = @($approvedItems | Where-Object { $_.precheck_valid })
$canonicalList = ($validCandidates | ForEach-Object { "$($_.target_report_wer)|$($_.report_id)|$($_.record_ids -join ',')" }) -join "`n"
$shaObj = [System.Security.Cryptography.SHA256]::Create()
$listHash = ([BitConverter]::ToString($shaObj.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($canonicalList))) -replace '-', '').ToLowerInvariant()
$shaObj.Dispose()

if ($InteractiveConfirm) {
    Write-Output '=== WER Limited Read Approval Prompt ==='
    Write-Output "Actual Elevation: $($elevation.elevation_label) ($($elevation.user_name))"
    Write-Output "Target list SHA-256 (Path+ReportId+RecordIDs): $listHash"
    foreach ($vc in $validCandidates) {
        Write-Output ("  - Path: {0} | ReportId: {1} | RecordIDs: {2}" -f $vc.target_report_wer, $vc.report_id, ($vc.record_ids -join ','))
    }
    $ans = Read-Host "Approve read-only extraction of ONLY these $($validCandidates.Count) files? Type 'APPROVE' to proceed"
    if ($ans -cne 'APPROVE') { throw 'Operator did not approve WER read.' }
} elseif (-not [string]::IsNullOrWhiteSpace($ApproveExactListHash)) {
    if ($ApproveExactListHash -ine $listHash) {
        throw "ApproveExactListHash mismatch (expected $listHash, got $ApproveExactListHash)."
    }
} else {
    throw 'Explicit approval required: specify -InteractiveConfirm or -ApproveExactListHash.'
}

$runStamp = [DateTime]::Now.ToString('yyyyMMdd-HHmmss')
$shortGuid = ([Guid]::NewGuid().ToString('N')).Substring(0, 8)
$suppDir = Join-Path $outRootCheck.full_path ("wer-supplement-{0}-{1}-{2}" -f $runStamp, $PID, $shortGuid)
if (Test-Path -LiteralPath $suppDir) { throw "Supplement directory already exists (non-overwrite guard): $suppDir" }
New-Item -ItemType Directory -Path $suppDir -Force | Out-Null

$results = @()
foreach ($item in $approvedItems) {
    if (-not $item.precheck_valid) {
        $results += [ordered]@{ report_id = $item.report_id; record_ids = $item.record_ids; target_report_wer = $item.target_report_wer; status = 'rejected_unsafe_path'; missing_reason = $item.precheck_reason; metadata = $null }
        continue
    }
    try {
        # Re-validate immediately before reading inside per-item try/catch
        $recheck = Test-WerPathSafeLocal -CandidatePath $item.target_report_wer -CheckReparse
        if (-not $recheck.valid) {
            $results += [ordered]@{ report_id = $item.report_id; record_ids = $item.record_ids; target_report_wer = $item.target_report_wer; status = 'rejected_unsafe_path_recheck'; missing_reason = $recheck.reason; metadata = $null }
            continue
        }
        if (-not (Test-Path -LiteralPath $recheck.full_path)) { throw [System.IO.FileNotFoundException]::new("Report.wer not found: $($recheck.full_path)") }
        $fi = Get-Item -LiteralPath $recheck.full_path -Force -ErrorAction Stop
        if ($fi.PSIsContainer -or ($fi.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw "Target is directory or reparse point: $($recheck.full_path)" }
        if ($fi.Length -gt $MaxFileSizeBytes) { throw "Report.wer exceeds MaxFileSizeBytes ($MaxFileSizeBytes): $($fi.Length) bytes" }
        $lines = [System.IO.File]::ReadAllLines($recheck.full_path)
        $parsed = Parse-WerLocal -Lines $lines -BootFt $BootFileTime
        $itemStatus = if ($parsed.duplicate_fields_detected) { 'inconsistent_duplicate_fields' } else { 'ok' }
        $results += [ordered]@{ report_id = $item.report_id; record_ids = $item.record_ids; target_report_wer = $recheck.full_path; status = $itemStatus; missing_reason = $null; bytes = $fi.Length; metadata = $parsed }
    } catch {
        $cat = Get-LocalErrorCategory -ErrorRecord $_
        $results += [ordered]@{ report_id = $item.report_id; record_ids = $item.record_ids; target_report_wer = $item.target_report_wer; status = $cat; missing_reason = $_.Exception.Message; metadata = $null }
    }
}

$werMetaPath = Join-Path $suppDir 'wer-metadata.json'
$outObj = [ordered]@{
    schema_version              = 'evox2-startup-wer-supplement-v1'
    captured_at_utc             = [DateTime]::UtcNow.ToString('o')
    elevation_context           = $elevation
    original_package_sha256sums = $origPkgSha
    targets_file_sha256         = $targetsSha256
    approved_list_sha256        = $listHash
    read_approval_only          = $true
    event_disposition_approved  = $false
    boot_filetime               = $BootFileTime
    items                       = $results
}
Write-Utf8NoBom -Path $werMetaPath -Text ((ConvertTo-Json -InputObject $outObj -Depth 8) + "`n")

$metaHash = (Get-FileHash -LiteralPath $werMetaPath -Algorithm SHA256).Hash.ToLowerInvariant()
$manifestPath = Join-Path $suppDir 'MANIFEST.json'
Write-Utf8NoBom -Path $manifestPath -Text ((ConvertTo-Json -InputObject ([ordered]@{
    schema_version = 'evox2-startup-wer-supplement-manifest-v1'
    created_at_utc = [DateTime]::UtcNow.ToString('o')
    files          = @(@{ name = 'wer-metadata.json'; sha256 = $metaHash })
}) -Depth 6) + "`n")
$manHash = (Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash.ToLowerInvariant()
Write-Utf8NoBom -Path (Join-Path $suppDir 'SHA256SUMS') -Text ("$metaHash  wer-metadata.json`n$manHash  MANIFEST.json`n")

Write-Output "WER supplement package created: $suppDir"
exit 0
