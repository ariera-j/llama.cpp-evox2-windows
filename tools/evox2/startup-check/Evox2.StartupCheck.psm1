#requires -Version 5.1
Set-StrictMode -Version Latest

function Write-Evox2Utf8NoBomText {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][AllowEmptyString()][string]$Text
    )
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    $parent = Split-Path -Parent $Path
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    [System.IO.File]::WriteAllText($Path, $Text, $utf8NoBom)
}

function Write-Evox2JsonFile {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)]$DataObject,
        [int]$Depth = 8
    )
    $json = ConvertTo-Json -InputObject $DataObject -Depth $Depth
    Write-Evox2Utf8NoBomText -Path $Path -Text ($json + "`n")
}

function Append-Evox2JsonLine {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)]$RecordObject,
        [int]$Depth = 6
    )
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    $line = (ConvertTo-Json -InputObject $RecordObject -Depth $Depth -Compress) + "`n"
    [System.IO.File]::AppendAllText($Path, $line, $utf8NoBom)
}

function Get-Evox2ElevationContext {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    $isAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    [ordered]@{
        user_name       = $identity.Name
        user_sid        = $identity.User.Value
        is_elevated     = $isAdmin
        elevation_label = $(if ($isAdmin) { 'elevated_admin' } else { 'non_elevated_standard' })
    }
}

function Test-Evox2SafePathString {
    param([Parameter(Mandatory = $true)][string]$Candidate)
    if ([string]::IsNullOrWhiteSpace($Candidate)) { return $false }
    if ($Candidate -match "[\r\n`"'\`;&|\$<>]") { return $false }
    if ($Candidate -match '[\*\?]') { return $false }
    return $true
}

function Test-Evox2PinnedFile {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$ExpectedSha256,
        [long]$MaxBytes = 104857600
    )
    if (-not (Test-Evox2SafePathString -Candidate $Path)) {
        throw "Unsafe characters in pinned file path: $Path"
    }
    if ($ExpectedSha256 -notmatch '^[0-9a-fA-F]{64}$') {
        throw "Invalid expected_sha256 format for ${Path}: $ExpectedSha256"
    }
    if (-not (Test-Path -LiteralPath $Path)) {
        throw [System.IO.FileNotFoundException]::new("Pinned file not found: $Path")
    }
    $fi = Get-Item -LiteralPath $Path -Force -ErrorAction Stop
    if ($fi.PSIsContainer -or ($fi.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Pinned file must be a regular file (not directory or reparse point): $Path"
    }
    if ($fi.Length -gt $MaxBytes) {
        throw "Pinned file exceeds MaxBytes ($MaxBytes): $Path"
    }
    $actual = (Get-FileHash -LiteralPath $fi.FullName -Algorithm SHA256 -ErrorAction Stop).Hash.ToLowerInvariant()
    if ($actual -cne $ExpectedSha256.ToLowerInvariant()) {
        throw "SHA-256 pin mismatch for ${Path}: expected $($ExpectedSha256.ToLowerInvariant()), got $actual"
    }
    return [ordered]@{
        path   = $fi.FullName
        sha256 = $actual
        bytes  = $fi.Length
        ok     = $true
    }
}

function Test-Evox2StartupManifest {
    param([Parameter(Mandatory = $true)]$Manifest)
    if ($null -eq $Manifest) { throw 'Manifest is null.' }
    if ($Manifest.schema_version -cne 'evox2-startup-manifest-v1') {
        throw "Invalid manifest schema_version (expected 'evox2-startup-manifest-v1')."
    }
    foreach ($reqProp in @('repo_root', 'official_previous_cursors', 'services_to_check', 'fixed_files')) {
        if (-not $Manifest.PSObject.Properties[$reqProp] -or $null -eq $Manifest.$reqProp) {
            throw "Manifest missing required property: $reqProp"
        }
    }
    if (-not (Test-Evox2SafePathString -Candidate ([string]$Manifest.repo_root))) {
        throw 'Manifest repo_root contains unsafe characters or is empty.'
    }
    if ($Manifest.PSObject.Properties['output_root'] -and -not [string]::IsNullOrWhiteSpace([string]$Manifest.output_root)) {
        if (-not (Test-Evox2SafePathString -Candidate ([string]$Manifest.output_root))) {
            throw 'Manifest output_root contains unsafe characters.'
        }
    }
    $oc = $Manifest.official_previous_cursors
    if (-not $oc.PSObject.Properties['official_verdict'] -or ([string]$oc.official_verdict) -cne 'PASS') {
        throw "official_previous_cursors.official_verdict must be 'PASS'."
    }
    if (-not $oc.PSObject.Properties['source_evidence_ref'] -or [string]::IsNullOrWhiteSpace([string]$oc.source_evidence_ref)) {
        throw 'official_previous_cursors.source_evidence_ref is required.'
    }
    foreach ($ch in @('System', 'Application')) {
        if (-not $oc.PSObject.Properties[$ch] -or $null -eq $oc.$ch) {
            throw "Manifest official_previous_cursors missing $ch."
        }
        $v = [long]$oc.$ch
        if ($v -lt 0) { throw "Manifest official_previous_cursors.$ch must be >= 0." }
    }
    if ($Manifest.PSObject.Properties['event_limits'] -and $null -ne $Manifest.event_limits) {
        $el = $Manifest.event_limits
        if ($el.PSObject.Properties['max_events_per_channel']) {
            $m = [int]$el.max_events_per_channel
            if ($m -lt 1 -or $m -gt 50000) { throw 'max_events_per_channel must be in 1..50000.' }
        }
        if ($el.PSObject.Properties['max_xml_chars']) {
            $x = [int]$el.max_xml_chars
            if ($x -lt 512 -or $x -gt 262144) { throw 'max_xml_chars must be in 512..262144.' }
        }
    }
    $svcs = @($Manifest.services_to_check)
    if ($svcs.Count -eq 0 -or $svcs.Count -gt 64) {
        throw 'Manifest services_to_check must have 1..64 entries.'
    }
    foreach ($s in $svcs) {
        if ([string]::IsNullOrWhiteSpace([string]$s) -or ([string]$s) -notmatch '^[A-Za-z0-9_.-]{1,64}$') {
            throw "Invalid service name in services_to_check: $s"
        }
    }
    $ff = @($Manifest.fixed_files)
    if ($ff.Count -eq 0) { throw 'Manifest fixed_files must not be empty.' }
    foreach ($item in $ff) {
        if (-not $item.PSObject.Properties['path'] -or -not $item.PSObject.Properties['expected_sha256']) {
            throw 'Each fixed_files entry must have path and expected_sha256.'
        }
        if (-not (Test-Evox2SafePathString -Candidate ([string]$item.path))) {
            throw "Unsafe path in fixed_files: $($item.path)"
        }
        if (([string]$item.expected_sha256) -notmatch '^[0-9a-fA-F]{64}$') {
            throw "Invalid expected_sha256 in fixed_files for $($item.path)"
        }
    }
    if ($Manifest.PSObject.Properties['tool_paths'] -and $null -ne $Manifest.tool_paths) {
        foreach ($prop in $Manifest.tool_paths.PSObject.Properties) {
            $entry = $prop.Value
            if ($null -eq $entry) { continue }
            if ($entry -is [string]) {
                throw "tool_paths.$($prop.Name) must be an object { path, expected_sha256 }, not a bare string."
            }
            if (-not $entry.PSObject.Properties['path'] -or -not $entry.PSObject.Properties['expected_sha256']) {
                throw "tool_paths.$($prop.Name) must specify both path and expected_sha256."
            }
            if (-not (Test-Evox2SafePathString -Candidate ([string]$entry.path))) {
                throw "Unsafe path in tool_paths.$($prop.Name): $($entry.path)"
            }
            if (([string]$entry.expected_sha256) -notmatch '^[0-9a-fA-F]{64}$') {
                throw "Invalid expected_sha256 in tool_paths.$($prop.Name)"
            }
        }
    }
    return $true
}

function Get-Evox2ErrorCategory {
    param($ErrorRecord)
    $ex = $ErrorRecord.Exception
    $fqid = [string]$ErrorRecord.FullyQualifiedErrorId
    $msg = [string]$ex.Message
    if ($fqid -like 'NoServiceFoundForGivenName*' -or $msg -match 'Win32.*1060') {
        return 'service_not_found'
    }
    if ($ex -is [System.UnauthorizedAccessException] -or
        $fqid -like '*UnauthorizedAccess*' -or
        $fqid -like 'ProcessingFile*' -or
        $msg -match 'Access is denied|アクセスが拒否|0x80070005|Win32 error 5\b') {
        return 'access_denied'
    }
    if ($ex -is [System.TimeoutException] -or $fqid -like '*Timeout*' -or $msg -match 'timed out|タイムアウト') {
        return 'timeout'
    }
    if ($ex -is [System.IO.FileNotFoundException] -or $ex -is [System.IO.DirectoryNotFoundException] -or
        $fqid -like 'PathNotFound*' -or $fqid -like 'ObjectNotFound*') {
        return 'missing_or_not_found'
    }
    return 'error'
}

function Invoke-Evox2TimedProcess {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(Mandatory = $true)][string[]]$ArgumentList,
        [int]$TimeoutSec = 15,
        [int]$KillWaitMs = 3000,
        [int]$StreamWaitMs = 3000,
        [string]$StdinText = ''
    )
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $FilePath
    $psi.Arguments = ($ArgumentList | ForEach-Object {
        if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ }
    }) -join ' '
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.RedirectStandardInput = $true
    $psi.StandardOutputEncoding = New-Object System.Text.UTF8Encoding($false)
    $psi.StandardErrorEncoding = New-Object System.Text.UTF8Encoding($false)
    $psi.CreateNoWindow = $true

    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $null = $proc.Start()
    $cachedHandle = $proc.Handle # Cache handle per BL-PSB-02
    $childPid = $proc.Id
    try {
        if (-not [string]::IsNullOrEmpty($StdinText)) {
            $proc.StandardInput.Write($StdinText)
        }
        $proc.StandardInput.Close()
        $stdoutTask = $proc.StandardOutput.ReadToEndAsync()
        $stderrTask = $proc.StandardError.ReadToEndAsync()

        if (-not $proc.WaitForExit($TimeoutSec * 1000)) {
            $killFailed = $false
            $killError = $null
            $exitedAfterKill = $false
            try {
                $proc.Kill()
                $exitedAfterKill = $proc.WaitForExit($KillWaitMs)
                if (-not $exitedAfterKill -or -not $proc.HasExited) {
                    $killFailed = $true
                    $killError = "Process PID $childPid did not exit within ${KillWaitMs}ms after Kill()."
                }
            } catch {
                $killFailed = $true
                $killError = $_.Exception.Message
            }
            $sw.Stop()
            return [ordered]@{
                timed_out                 = $true
                kill_failed               = $killFailed
                residual_process_possible = $killFailed
                kill_error                = $killError
                child_pid                 = $childPid
                exit_code                 = $null
                elapsed_ms                = $sw.ElapsedMilliseconds
                stream_read_timed_out     = $false
                stdout                    = ''
                stderr                    = $(if ($killFailed) { "Timeout after ${TimeoutSec}s and Kill failed/unconfirmed: $killError" } else { "Process PID $childPid killed after ${TimeoutSec}s timeout: $FilePath" })
            }
        }

        $proc.WaitForExit()
        $streamsCompleted = [System.Threading.Tasks.Task]::WaitAll(@($stdoutTask, $stderrTask), $StreamWaitMs)
        $sw.Stop()
        return [ordered]@{
            timed_out                 = $false
            kill_failed               = $false
            residual_process_possible = $false
            kill_error                = $null
            child_pid                 = $childPid
            exit_code                 = $proc.ExitCode
            elapsed_ms                = $sw.ElapsedMilliseconds
            stream_read_timed_out     = (-not $streamsCompleted)
            stdout                    = $(if ($stdoutTask.IsCompleted) { $stdoutTask.Result } else { '' })
            stderr                    = $(if ($stderrTask.IsCompleted) { $stderrTask.Result } else { '' })
        }
    } finally {
        $proc.Dispose()
    }
}

function ConvertFrom-Evox2FileTimeInt64 {
    param(
        [Parameter(Mandatory = $true)]$RawFileTime,
        $BootFileTime = $null
    )
    $parsedFt = [Int64]0
    $rawStr = [string]$RawFileTime
    if ([string]::IsNullOrWhiteSpace($rawStr) -or -not [Int64]::TryParse($rawStr.Trim(), [ref]$parsedFt)) {
        return [ordered]@{
            valid = $false
            raw   = $RawFileTime
            error = 'invalid_filetime_format'
        }
    }
    if ($parsedFt -le 0 -or $parsedFt -gt 2650467743999999999) {
        return [ordered]@{
            valid = $false
            raw   = $parsedFt
            error = 'filetime_out_of_range'
        }
    }
    $dto = [DateTimeOffset]::FromFileTime($parsedFt)
    $utc = $dto.ToUniversalTime()
    try {
        $jstZone = [TimeZoneInfo]::FindSystemTimeZoneById('Tokyo Standard Time')
        $jst = [TimeZoneInfo]::ConvertTime($dto, $jstZone)
    } catch {
        $jst = $utc.ToOffset([TimeSpan]::FromHours(9))
    }
    $result = [ordered]@{
        valid               = $true
        filetime_int64      = $parsedFt
        filetime_str        = [string]$parsedFt
        utc                 = $utc.ToString('o')
        jst                 = $jst.ToString('o')
        delta_from_boot_sec = $null
        relation_to_boot    = 'unknown'
    }
    if ($null -ne $BootFileTime -and -not [string]::IsNullOrWhiteSpace([string]$BootFileTime)) {
        $bootFt = [Int64]0
        if ([Int64]::TryParse(([string]$BootFileTime).Trim(), [ref]$bootFt) -and $bootFt -gt 0) {
            $diffTicks = [decimal]($parsedFt - $bootFt)
            $deltaSec = [decimal]::Divide($diffTicks, 10000000)
            $absSec = [Math]::Abs($deltaSec)
            $relation = if ($parsedFt -lt $bootFt) { 'before_boot' } elseif ($parsedFt -gt $bootFt) { 'after_boot' } else { 'at_boot' }
            $result.delta_from_boot_sec = [double]$deltaSec
            $result.delta_from_boot_sec_exact = $deltaSec.ToString('0.#######', [Globalization.CultureInfo]::InvariantCulture)
            $result.abs_delta_sec_exact = $absSec.ToString('0.#######', [Globalization.CultureInfo]::InvariantCulture)
            $result.relation_to_boot = $relation
        }
    }
    return $result
}

function Test-Evox2WerPathSafe {
    param(
        [Parameter(Mandatory = $true)][string]$CandidatePath,
        [string[]]$AllowedRoots = @(
            'C:\ProgramData\Microsoft\Windows\WER\ReportArchive',
            'C:\ProgramData\Microsoft\Windows\WER\ReportQueue'
        ),
        [switch]$CheckFilesystemReparsePoints
    )
    if ([string]::IsNullOrWhiteSpace($CandidatePath)) {
        return [ordered]@{ valid = $false; reason = 'empty_path' }
    }
    $trimmed = $CandidatePath.Trim()
    if ($trimmed.StartsWith('\\')) {
        return [ordered]@{ valid = $false; reason = 'unc_path_rejected' }
    }
    if ($trimmed -match '[\*\?]') {
        return [ordered]@{ valid = $false; reason = 'wildcard_rejected' }
    }
    if ($trimmed -match '(^|[\\/])\.\.([\\/]|$)') {
        return [ordered]@{ valid = $false; reason = 'path_traversal_rejected' }
    }
    if (-not [IO.Path]::IsPathRooted($trimmed)) {
        return [ordered]@{ valid = $false; reason = 'relative_path_rejected' }
    }
    try {
        $fullPath = [IO.Path]::GetFullPath($trimmed)
    } catch {
        return [ordered]@{ valid = $false; reason = 'invalid_path_format' }
    }
    if ($fullPath -notmatch '(?i)\\Report\.wer$') {
        return [ordered]@{ valid = $false; reason = 'not_report_wer_file' }
    }
    $matchedRoot = $null
    foreach ($root in $AllowedRoots) {
        $normRoot = [IO.Path]::GetFullPath($root).TrimEnd('\') + '\'
        if ($fullPath.StartsWith($normRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
            $matchedRoot = $normRoot.TrimEnd('\')
            break
        }
    }
    if (-not $matchedRoot) {
        return [ordered]@{ valid = $false; reason = 'outside_allowed_wer_roots' }
    }

    if ($CheckFilesystemReparsePoints) {
        $current = $fullPath
        while ($current -and $current.Length -ge $matchedRoot.Length) {
            if (Test-Path -LiteralPath $current) {
                $item = Get-Item -LiteralPath $current -Force -ErrorAction Stop
                if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                    return [ordered]@{ valid = $false; reason = 'reparse_point_rejected'; path = $current }
                }
            }
            if ($current.Equals($matchedRoot, [System.StringComparison]::OrdinalIgnoreCase)) { break }
            $current = Split-Path -Parent $current
        }
    }

    return [ordered]@{
        valid        = $true
        full_path    = $fullPath
        matched_root = $matchedRoot
    }
}

function Parse-Evox2WerReportContent {
    param(
        [Parameter(Mandatory = $true)][string[]]$Lines,
        $BootFileTime = $null
    )
    $allowedKeys = @{
        'IntegratorReportIdentifier' = 'integrator_report_identifier'
        'ReportIdentifier'           = 'report_identifier'
        'EventTime'                  = 'event_time_raw'
        'EventType'                  = 'event_type'
        'OriginalFilename'           = 'original_filename'
        'AppName'                    = 'app_name'
        'AppPath'                    = 'app_path'
        'FriendlyEventName'          = 'friendly_event_name'
    }
    $seenCounts = @{}
    $extracted = [ordered]@{
        integrator_report_identifier = $null
        report_identifier            = $null
        event_time_raw               = $null
        event_time                   = $null
        event_type                   = $null
        original_filename            = $null
        app_name                     = $null
        app_path                     = $null
        friendly_event_name          = $null
        signatures                   = [ordered]@{}
        missing_fields               = @()
        duplicate_fields_detected    = $false
        duplicate_field_names        = @()
    }
    foreach ($line in $Lines) {
        if ($line -match '^\s*([^=]+?)=(.*)$') {
            $k = $Matches[1].Trim()
            $v = $Matches[2].Trim()
            if ($allowedKeys.ContainsKey($k)) {
                if ($seenCounts.ContainsKey($k)) {
                    $seenCounts[$k]++
                    $extracted.duplicate_fields_detected = $true
                    if ($extracted.duplicate_field_names -notcontains $k) {
                        $extracted.duplicate_field_names += $k
                    }
                    continue
                }
                $seenCounts[$k] = 1
                $propName = $allowedKeys[$k]
                $extracted[$propName] = $(if ($v -eq '') { $null } else { $v })
            } elseif ($k -match '^(Sig|Ns)\[\d+\]\.(Name|Value)$') {
                if ($extracted.signatures.Count -lt 32) {
                    $extracted.signatures[$k] = $v
                }
            }
        }
    }
    if ([string]::IsNullOrWhiteSpace($extracted.integrator_report_identifier)) {
        $extracted.integrator_report_identifier = $null
        $extracted.missing_fields += 'IntegratorReportIdentifier'
    }
    if ([string]::IsNullOrWhiteSpace($extracted.report_identifier)) {
        $extracted.report_identifier = $null
        $extracted.missing_fields += 'ReportIdentifier'
    }
    if ($null -ne $extracted.event_time_raw) {
        $extracted.event_time = ConvertFrom-Evox2FileTimeInt64 -RawFileTime $extracted.event_time_raw -BootFileTime $BootFileTime
    } else {
        $extracted.missing_fields += 'EventTime'
    }
    return $extracted
}

function Normalize-Evox2WerStorePath {
    param(
        [AllowNull()][AllowEmptyString()][string]$RawStorePath,
        [string[]]$AllowedRoots = @(
            'C:\ProgramData\Microsoft\Windows\WER\ReportArchive',
            'C:\ProgramData\Microsoft\Windows\WER\ReportQueue'
        )
    )
    if ($null -eq $RawStorePath -or [string]::IsNullOrWhiteSpace($RawStorePath)) {
        return [ordered]@{ valid = $false; reason = 'missing_or_empty_store_path'; raw_store_path = $RawStorePath; normalized_store_path = $null }
    }
    $trimmed = $RawStorePath.Trim()
    if ($trimmed.Equals('NULL', [System.StringComparison]::OrdinalIgnoreCase)) {
        return [ordered]@{ valid = $false; reason = 'literal_null_store_path'; raw_store_path = $RawStorePath; normalized_store_path = $null }
    }
    if ($trimmed -match '^(?i)\\\\[\?\.]\\UNC\\') {
        return [ordered]@{ valid = $false; reason = 'extended_unc_rejected'; raw_store_path = $RawStorePath; normalized_store_path = $null }
    }
    $candidate = $trimmed
    if ($trimmed.StartsWith('\\?\')) {
        if ($trimmed -match '^\\\\\?\\([A-Za-z]:\\.+)$') {
            $candidate = $Matches[1]
        } else {
            return [ordered]@{ valid = $false; reason = 'device_or_non_drive_namespace_rejected'; raw_store_path = $RawStorePath; normalized_store_path = $null }
        }
    } elseif ($trimmed.StartsWith('\\.\')) {
        return [ordered]@{ valid = $false; reason = 'device_namespace_rejected'; raw_store_path = $RawStorePath; normalized_store_path = $null }
    } elseif ($trimmed.StartsWith('\\')) {
        return [ordered]@{ valid = $false; reason = 'unc_path_rejected'; raw_store_path = $RawStorePath; normalized_store_path = $null }
    }
    if ($candidate -match '[\*\?]') {
        return [ordered]@{ valid = $false; reason = 'wildcard_rejected'; raw_store_path = $RawStorePath; normalized_store_path = $null }
    }
    if ($candidate -match '(^|[\\/])\.\.([\\/]|$)') {
        return [ordered]@{ valid = $false; reason = 'path_traversal_rejected'; raw_store_path = $RawStorePath; normalized_store_path = $null }
    }
    if ($candidate -match "[\r\n`"'\`;&|\$<>]") {
        return [ordered]@{ valid = $false; reason = 'unsafe_characters_rejected'; raw_store_path = $RawStorePath; normalized_store_path = $null }
    }
    if (-not [IO.Path]::IsPathRooted($candidate)) {
        return [ordered]@{ valid = $false; reason = 'relative_path_rejected'; raw_store_path = $RawStorePath; normalized_store_path = $null }
    }
    try {
        $fullDir = [IO.Path]::GetFullPath($candidate).TrimEnd('\')
    } catch {
        return [ordered]@{ valid = $false; reason = 'invalid_path_format'; raw_store_path = $RawStorePath; normalized_store_path = $null }
    }
    $matchedRoot = $null
    foreach ($root in $AllowedRoots) {
        $normRoot = [IO.Path]::GetFullPath($root).TrimEnd('\') + '\'
        if ($fullDir.StartsWith($normRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
            $matchedRoot = $normRoot.TrimEnd('\')
            break
        }
    }
    if (-not $matchedRoot) {
        return [ordered]@{ valid = $false; reason = 'outside_allowed_wer_roots'; raw_store_path = $RawStorePath; normalized_store_path = $null }
    }
    return [ordered]@{
        valid                 = $true
        reason                = $null
        raw_store_path        = $RawStorePath
        normalized_store_path = $fullDir
        matched_root          = $matchedRoot
    }
}

function Resolve-Evox2WerTargets {
    param(
        [Parameter(Mandatory = $true)]$WerEvents
    )
    # Windows side does NOT classify or exclude known WER reposts by ReportId.
    # Classification is deferred to unmodified ThinkPad EventAudit (events.py).
    $corroborationByRid = @{}
    foreach ($ev in $WerEvents) {
        $norm = Normalize-Evox2WerStorePath -RawStorePath ([string]$ev.store_path)
        if ($ev.report_id -and $norm.valid) {
            $ridKey = $ev.report_id.ToLowerInvariant()
            if (-not $corroborationByRid.ContainsKey($ridKey)) {
                $corroborationByRid[$ridKey] = @()
            }
            $corroborationByRid[$ridKey] += [ordered]@{
                record     = $ev.record
                event_type = $ev.event_type
                p1         = $ev.p1
                norm_sp    = $norm.normalized_store_path
            }
        }
    }

    $groups = [ordered]@{}
    foreach ($ev in $WerEvents) {
        try {
            $rid = $ev.report_id
            $rawSp = $ev.store_path
            $norm = Normalize-Evox2WerStorePath -RawStorePath ([string]$rawSp)
            $sp = $norm.normalized_store_path
            $corroboration = $null
            $isMissingSp = ($norm.reason -in @('missing_or_empty_store_path', 'literal_null_store_path'))

            if ($isMissingSp -and $rid -and $corroborationByRid.ContainsKey($rid.ToLowerInvariant())) {
                $matchesForRid = @($corroborationByRid[$rid.ToLowerInvariant()] | Where-Object {
                    $_.event_type -eq $ev.event_type -and $_.p1 -eq $ev.p1
                })
                if ($matchesForRid.Count -ge 1) {
                    $distinctSp = @($matchesForRid | ForEach-Object { $_.norm_sp } | Select-Object -Unique)
                    if ($distinctSp.Count -eq 1) {
                        $sp = $distinctSp[0]
                        $norm = Normalize-Evox2WerStorePath -RawStorePath $sp
                        $corroboration = [ordered]@{
                            target_record_id = $ev.record
                            source_record_id = $matchesForRid[0].record
                            raw_store_path   = $rawSp
                            matched_fields   = @('report_id', 'event_type', 'p1')
                        }
                    }
                }
            }

            $sigKey = "{0}|{1}|{2}" -f [string]$ev.event_type, [string]$ev.p1, [string]$ev.p2
            $spNormKey = if ($sp) { $sp.ToLowerInvariant() } elseif ($norm.reason) { "invalid:$($norm.reason)" } else { '' }
            $dedupKey = if ($rid) { "{0}::{1}::{2}" -f $rid.ToLowerInvariant(), $spNormKey, $sigKey } else { "record-$($ev.record)" }

            if ($norm.valid -and $sp) {
                $candidateWer = [IO.Path]::Combine($sp, 'Report.wer')
                $pathCheck = Test-Evox2WerPathSafe -CandidatePath $candidateWer
            } else {
                $pathCheck = [ordered]@{ valid = $false; reason = $norm.reason }
            }

            if (-not $groups.Contains($dedupKey)) {
                $groups[$dedupKey] = [ordered]@{
                    report_id                 = $rid
                    store_path                = $sp
                    raw_store_paths           = @([string]$rawSp)
                    target_report_wer         = $(if ($pathCheck.valid) { $pathCheck.full_path } else { $null })
                    path_validation           = $pathCheck
                    event_type                = $ev.event_type
                    p1                        = $ev.p1
                    p2                        = $ev.p2
                    record_ids                = @([long]$ev.record)
                    classification_source     = 'pending_thinkpad_event_audit'
                    conflict_detected         = $false
                    conflict_reason           = $null
                    store_path_corroborations = $(if ($corroboration) { @($corroboration) } else { @() })
                    needs_event_audit_check   = $true
                }
            } else {
                $groups[$dedupKey].record_ids += [long]$ev.record
                if ($groups[$dedupKey].raw_store_paths -notcontains ([string]$rawSp)) {
                    $groups[$dedupKey].raw_store_paths += [string]$rawSp
                }
                if ($corroboration) {
                    $groups[$dedupKey].store_path_corroborations += $corroboration
                }
            }
        } catch {
            $errKey = "error-record-$($ev.record)"
            $groups[$errKey] = [ordered]@{
                report_id                 = $ev.report_id
                store_path                = $null
                raw_store_paths           = @([string]$ev.store_path)
                target_report_wer         = $null
                path_validation           = [ordered]@{ valid = $false; reason = 'validation_exception'; error = $_.Exception.Message }
                event_type                = $ev.event_type
                p1                        = $ev.p1
                p2                        = $ev.p2
                record_ids                = @([long]$ev.record)
                classification_source     = 'pending_thinkpad_event_audit'
                conflict_detected         = $false
                conflict_reason           = $null
                store_path_corroborations = @()
                needs_event_audit_check   = $true
            }
        }
    }

    $ridCounts = @{}
    foreach ($g in $groups.Values) {
        if ($g.report_id) {
            $rk = $g.report_id.ToLowerInvariant()
            if (-not $ridCounts.ContainsKey($rk)) { $ridCounts[$rk] = 0 }
            $ridCounts[$rk]++
        }
    }
    foreach ($g in $groups.Values) {
        if ($g.report_id -and $ridCounts[$g.report_id.ToLowerInvariant()] -gt 1) {
            $g.conflict_detected = $true
            $g.conflict_reason = 'same_report_id_different_store_path_or_signature'
        }
    }
    return @($groups.Values)
}

Export-ModuleMember -Function @(
    'Write-Evox2Utf8NoBomText',
    'Write-Evox2JsonFile',
    'Append-Evox2JsonLine',
    'Get-Evox2ElevationContext',
    'Test-Evox2SafePathString',
    'Test-Evox2PinnedFile',
    'Test-Evox2StartupManifest',
    'Get-Evox2ErrorCategory',
    'Invoke-Evox2TimedProcess',
    'ConvertFrom-Evox2FileTimeInt64',
    'Test-Evox2WerPathSafe',
    'Parse-Evox2WerReportContent',
    'Normalize-Evox2WerStorePath',
    'Resolve-Evox2WerTargets'
)
