#requires -Version 5.1

Set-StrictMode -Version Latest

function Import-Evox2LocalConfig {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$Path,

        [switch]$Required
    )

    $fullPath = [IO.Path]::GetFullPath($Path)
    if (-not (Test-Path -LiteralPath $fullPath -PathType Leaf)) {
        if ($Required) {
            throw "Local configuration file not found: $fullPath"
        }
        return @{}
    }

    $config = Import-PowerShellDataFile -LiteralPath $fullPath
    if ($null -eq $config) {
        return @{}
    }

    return $config
}

function Get-Evox2RelevantEnvironment {
    [CmdletBinding()]
    param()

    $result = [ordered]@{}
    $pattern = '^(GGML_|LLAMA_|HIP_|ROCM_|HSA_|ROCBLAS_|VULKAN_|AMD_|QWEN4EXP_)'

    foreach ($item in @(Get-ChildItem Env: | Where-Object { $_.Name -match $pattern } | Sort-Object Name)) {
        $result[$item.Name] = $item.Value
    }

    return $result
}

function ConvertTo-Evox2WindowsArgument {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [AllowEmptyString()]
        [string]$Value
    )

    if ($Value.Length -gt 0 -and $Value -notmatch '[\s"]') {
        return $Value
    }

    $builder = New-Object System.Text.StringBuilder
    [void]$builder.Append('"')

    $backslashes = 0
    foreach ($ch in $Value.ToCharArray()) {
        if ($ch -eq '\') {
            $backslashes++
            continue
        }

        if ($ch -eq '"') {
            if ($backslashes -gt 0) {
                [void]$builder.Append(('\' * ($backslashes * 2)))
                $backslashes = 0
            }
            [void]$builder.Append('\"')
            continue
        }

        if ($backslashes -gt 0) {
            [void]$builder.Append(('\' * $backslashes))
            $backslashes = 0
        }

        [void]$builder.Append($ch)
    }

    if ($backslashes -gt 0) {
        [void]$builder.Append(('\' * ($backslashes * 2)))
    }

    [void]$builder.Append('"')
    return $builder.ToString()
}

function ConvertTo-Evox2CommandLine {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$Executable,

        [string[]]$Arguments = @()
    )

    $parts = @(
        ConvertTo-Evox2WindowsArgument -Value $Executable
    )

    foreach ($argument in $Arguments) {
        $parts += ConvertTo-Evox2WindowsArgument -Value ([string]$argument)
    }

    return ($parts -join ' ')
}

function ConvertTo-Evox2InvariantString {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [object]$Value
    )

    if ($Value -is [System.IFormattable]) {
        return $Value.ToString($null, [Globalization.CultureInfo]::InvariantCulture)
    }

    return [string]$Value
}

function Get-Evox2ConfigEntry {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [hashtable]$Config,

        [Parameter(Mandatory = $true)]
        [ValidateSet('Builds', 'Models', 'Inputs')]
        [string]$Section,

        [Parameter(Mandatory = $true)]
        [string]$Key
    )

    if (-not $Config.ContainsKey($Section)) {
        throw "Configuration section '$Section' is missing."
    }

    $sectionValue = $Config[$Section]
    if (-not ($sectionValue -is [System.Collections.IDictionary])) {
        throw "Configuration section '$Section' is not a dictionary."
    }

    if (-not $sectionValue.Contains($Key)) {
        throw "Configuration key '$Section.$Key' was not found."
    }

    return $sectionValue[$Key]
}

function Get-Evox2BuildLabel {
    [CmdletBinding()]
    param(
        [AllowNull()]
        [object]$ExecutableMetadata
    )

    if ($null -ne $ExecutableMetadata -and $null -ne $ExecutableMetadata.BuildNumber) {
        return "b$($ExecutableMetadata.BuildNumber)"
    }

    return 'build-unknown'
}

function New-Evox2RunDirectory {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$LogRoot,

        [Parameter(Mandatory = $true)]
        [string]$Tool,

        [Parameter(Mandatory = $true)]
        [string]$Backend,

        [Parameter(Mandatory = $true)]
        [string]$BuildLabel,

        [Parameter(Mandatory = $true)]
        [int]$Context,

        [Parameter(Mandatory = $true)]
        [string]$ConditionId
    )

    New-Item -ItemType Directory -Path $LogRoot -Force | Out-Null

    $safeTool = $Tool.ToLowerInvariant() -replace '[^a-z0-9_-]', '-'
    $safeBackend = $Backend.ToLowerInvariant() -replace '[^a-z0-9_-]', '-'
    $safeBuild = $BuildLabel.ToLowerInvariant() -replace '[^a-z0-9_-]', '-'
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'

    $name = "$stamp-$safeTool-$safeBackend-$safeBuild-ctx$Context-$ConditionId"
    $path = Join-Path $LogRoot $name

    New-Item -ItemType Directory -Path $path -Force | Out-Null
    return [IO.Path]::GetFullPath($path)
}

function Write-Evox2CombinedLog {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$Path,

        [string[]]$HeaderLines = @(),

        [Parameter(Mandatory = $true)]
        [string]$StdErrPath,

        [Parameter(Mandatory = $true)]
        [string]$StdOutPath
    )

    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    $builder = New-Object System.Text.StringBuilder

    foreach ($line in $HeaderLines) {
        [void]$builder.AppendLine($line)
    }

    [void]$builder.AppendLine()
    [void]$builder.AppendLine('================ STDERR ================')
    if (Test-Path -LiteralPath $StdErrPath -PathType Leaf) {
        [void]$builder.Append([IO.File]::ReadAllText($StdErrPath, $utf8NoBom))
    }

    [void]$builder.AppendLine()
    [void]$builder.AppendLine('================ STDOUT ================')
    if (Test-Path -LiteralPath $StdOutPath -PathType Leaf) {
        [void]$builder.Append([IO.File]::ReadAllText($StdOutPath, $utf8NoBom))
    }

    [IO.File]::WriteAllText([IO.Path]::GetFullPath($Path), $builder.ToString(), $utf8NoBom)
}

function Start-Evox2AdlxGpuMonitor {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$Executable,

        [Parameter(Mandatory = $true)]
        [string]$OutputPath,

        [Parameter(Mandatory = $true)]
        [string]$StdOutPath,

        [Parameter(Mandatory = $true)]
        [string]$StdErrPath,

        [Parameter(Mandatory = $true)]
        [ValidateRange(1, 2147483647)]
        [int]$TargetProcessId,

        [ValidateRange(100, 60000)]
        [int]$IntervalMs = 2000,

        [ValidateRange(0, 64)]
        [int]$GpuIndex = 0
    )

    $fullExecutable = [IO.Path]::GetFullPath($Executable)
    if (-not (Test-Path -LiteralPath $fullExecutable -PathType Leaf)) {
        throw "ADLX GPU monitor executable not found: $fullExecutable"
    }

    $fullOutputPath = [IO.Path]::GetFullPath($OutputPath)
    $outputDir = Split-Path -Parent $fullOutputPath
    if ($outputDir) {
        New-Item -ItemType Directory -Path $outputDir -Force | Out-Null
    }

    $arguments = @(
        '--duration', '0',
        '--interval-ms', "$IntervalMs",
        '--gpu-index', "$GpuIndex",
        '--target-pid', "$TargetProcessId",
        '--output', $fullOutputPath
    )

    $argumentLine = (
        $arguments |
        ForEach-Object { ConvertTo-Evox2WindowsArgument -Value ([string]$_) }
    ) -join ' '

    return Start-Process `
        -FilePath $fullExecutable `
        -ArgumentList $argumentLine `
        -WorkingDirectory (Split-Path -Parent $fullExecutable) `
        -RedirectStandardOutput $StdOutPath `
        -RedirectStandardError $StdErrPath `
        -NoNewWindow `
        -PassThru
}


function Get-Evox2AdlxPModeConsistency {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$CsvPath,

        [AllowNull()]
        [object]$PModeAtStart,

        [AllowNull()]
        [object]$PModeAtFinish,

        [ValidateRange(1, 100)]
        [double]$GpuUsageThreshold = 95,

        [ValidateRange(1, 1000)]
        [int]$MinimumHighLoadSamples = 5
    )

    $result = [ordered]@{
        Evaluated              = $false
        CsvPath                = $CsvPath
        GpuUsageThresholdPct   = $GpuUsageThreshold
        MinimumHighLoadSamples = $MinimumHighLoadSamples
        ClassifierVersion      = 1
        QuietMaxW              = 65.0
        BalancedMinW           = 75.0
        BalancedMaxW           = 95.0
        PerformanceMinW        = 105.0
        HighLoadSampleCount    = 0
        AverageGpuPowerW       = $null
        PowerClass             = 'Unavailable'
        AuthoritativeMode      = $null
        PModeChanged           = $null
        Consistent             = $null
        Warning                = $false
        WarningCode            = $null
        Reason                 = $null
    }

    $startOk = (
        $null -ne $PModeAtStart -and
        $PModeAtStart.PSObject.Properties['ProbeSucceeded'] -and
        [bool]$PModeAtStart.ProbeSucceeded
    )
    $finishOk = (
        $null -ne $PModeAtFinish -and
        $PModeAtFinish.PSObject.Properties['ProbeSucceeded'] -and
        [bool]$PModeAtFinish.ProbeSucceeded
    )

    if ($startOk -and $finishOk) {
        $result.PModeChanged = ([string]$PModeAtStart.Mode -ne [string]$PModeAtFinish.Mode)
        if (-not $result.PModeChanged) {
            $result.AuthoritativeMode = [string]$PModeAtStart.Mode
        }
    }

    if (-not (Test-Path -LiteralPath $CsvPath -PathType Leaf)) {
        $result.Reason = 'ADLX CSV is not available.'
        return [PSCustomObject]$result
    }

    $powers = New-Object System.Collections.Generic.List[double]
    try {
        foreach ($row in @(Import-Csv -LiteralPath $CsvPath)) {
            if ($null -eq $row) {
                continue
            }

            if ($row.adlx_result -notin '0', '1', '2') {
                continue
            }
            $usage = ConvertTo-Evox2TelemetryNumber $row.gpu_usage_pct -Maximum 100.5
            $power = ConvertTo-Evox2TelemetryNumber $row.gpu_power_w
            if ($null -eq $usage -or $null -eq $power) {
                continue
            }
            if ($usage -lt $GpuUsageThreshold) {
                continue
            }

            [void]$powers.Add([double]$power)
        }
    } catch {
        $result.Reason = "Failed to read ADLX CSV: $($_.Exception.Message)"
        return [PSCustomObject]$result
    }

    $result.HighLoadSampleCount = $powers.Count
    if ($powers.Count -lt $MinimumHighLoadSamples) {
        $result.PowerClass = 'InsufficientSamples'
        $result.Reason = "Only $($powers.Count) high-load power sample(s) were available."
        return [PSCustomObject]$result
    }

    $average = ($powers.ToArray() | Measure-Object -Average).Average
    $result.AverageGpuPowerW = [math]::Round([double]$average, 3)
    $result.Evaluated = $true

    if ($average -le 65.0) {
        $result.PowerClass = 'Quiet-like'
    } elseif ($average -ge 75.0 -and $average -le 95.0) {
        $result.PowerClass = 'Balanced-like'
    } elseif ($average -ge 105.0) {
        $result.PowerClass = 'Performance-like'
    } else {
        $result.PowerClass = 'Ambiguous'
    }

    if ($result.PModeChanged) {
        $result.Reason = 'P-MODE changed between start and finish; power consistency was not classified against a single authoritative mode.'
        return [PSCustomObject]$result
    }

    if ([string]::IsNullOrWhiteSpace([string]$result.AuthoritativeMode)) {
        $result.Reason = 'No stable authoritative start/finish P-MODE was available.'
        return [PSCustomObject]$result
    }

    if ($result.PowerClass -eq 'Ambiguous') {
        $result.Reason = 'Average high-load GPU power fell in an intentionally ambiguous band.'
        return [PSCustomObject]$result
    }

    $expectedClass = switch ($result.AuthoritativeMode) {
        'Quiet'       { 'Quiet-like'; break }
        'Balanced'    { 'Balanced-like'; break }
        'Performance' { 'Performance-like'; break }
        default       { $null }
    }

    if ([string]::IsNullOrWhiteSpace([string]$expectedClass)) {
        $result.Reason = "Unsupported authoritative P-MODE: $($result.AuthoritativeMode)"
        return [PSCustomObject]$result
    }

    $result.Consistent = ($result.PowerClass -eq $expectedClass)
    if (-not $result.Consistent) {
        $result.Warning = $true
        $result.WarningCode = 'PMODE_ADLX_POWER_MISMATCH'
        $result.Reason = (
            'Authoritative P-MODE is {0}, but high-load ADLX power is {1} ({2:N1} W average across {3} sample(s)).' -f
            $result.AuthoritativeMode,
            $result.PowerClass,
            $average,
            $powers.Count
        )
    } else {
        $result.Reason = (
            'Authoritative P-MODE and high-load ADLX power classification agree ({0}, {1:N1} W).' -f
            $result.PowerClass,
            $average
        )
    }

    return [PSCustomObject]$result
}

function Get-Evox2PModeWarnings {
    [CmdletBinding()]
    param(
        [AllowNull()]
        [object]$PModeAtStart,

        [AllowNull()]
        [object]$PModeAtFinish,

        [AllowNull()]
        [object]$AdlxConsistency,

        [ValidateSet('Quiet', 'Balanced', 'Performance')]
        [string]$ExpectedMode = 'Performance'
    )

    $warnings = New-Object System.Collections.Generic.List[string]

    if ($null -ne $PModeAtStart -and $null -ne $PModeAtFinish -and
        [string]$PModeAtStart.Source -eq 'Disabled' -and
        [string]$PModeAtFinish.Source -eq 'Disabled') {
        return $warnings.ToArray()
    }

    if ($null -eq $PModeAtStart -or -not [bool]$PModeAtStart.ProbeSucceeded) {
        $detail = if ($null -ne $PModeAtStart) { [string]$PModeAtStart.Error } else { 'no start probe object' }
        [void]$warnings.Add("P-MODE start probe failed; state is Unknown. $detail")
    } elseif ([string]$PModeAtStart.Mode -ne $ExpectedMode) {
        [void]$warnings.Add("P-MODE at start is $($PModeAtStart.Mode); expected $ExpectedMode for performance comparisons.")
    }

    if ($null -eq $PModeAtFinish -or -not [bool]$PModeAtFinish.ProbeSucceeded) {
        $detail = if ($null -ne $PModeAtFinish) { [string]$PModeAtFinish.Error } else { 'no finish probe object' }
        [void]$warnings.Add("P-MODE finish probe failed; state is Unknown. $detail")
    } elseif ([string]$PModeAtFinish.Mode -ne $ExpectedMode) {
        [void]$warnings.Add("P-MODE at finish is $($PModeAtFinish.Mode); expected $ExpectedMode for performance comparisons.")
    }

    if ($null -ne $PModeAtStart -and $null -ne $PModeAtFinish -and
        [bool]$PModeAtStart.ProbeSucceeded -and [bool]$PModeAtFinish.ProbeSucceeded -and
        [string]$PModeAtStart.Mode -ne [string]$PModeAtFinish.Mode) {
        [void]$warnings.Add("P-MODE changed during the run: $($PModeAtStart.Mode) -> $($PModeAtFinish.Mode).")
    }

    if ($null -ne $AdlxConsistency -and
        $AdlxConsistency.PSObject.Properties['Warning'] -and
        [bool]$AdlxConsistency.Warning) {
        [void]$warnings.Add([string]$AdlxConsistency.Reason)
    }

    return $warnings.ToArray()
}

function Get-Evox2LastRegexMatch {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [AllowEmptyString()]
        [string]$Text,

        [Parameter(Mandatory = $true)]
        [string]$Pattern
    )

    $matches = [regex]::Matches($Text, $Pattern)
    if ($matches.Count -eq 0) {
        return $null
    }

    return $matches[$matches.Count - 1]
}

function ConvertFrom-Evox2InvariantDouble {
    [CmdletBinding()]
    param(
        [AllowNull()]
        [string]$Value
    )

    if ([string]::IsNullOrWhiteSpace($Value)) {
        return $null
    }

    return [double]::Parse($Value, [Globalization.CultureInfo]::InvariantCulture)
}

function ConvertFrom-Evox2InvariantInt64 {
    [CmdletBinding()]
    param(
        [AllowNull()]
        [string]$Value
    )

    if ([string]::IsNullOrWhiteSpace($Value)) {
        return $null
    }

    return [int64]::Parse($Value, [Globalization.CultureInfo]::InvariantCulture)
}

function Get-Evox2MtpDenseIndexerEvidence {
    [CmdletBinding()]
    param([AllowEmptyString()][string]$Text, [AllowNull()][string]$Setting, [bool]$Mtp)
    $pattern = '(?m)MTP dense indexer: requested=([01]) eligible=([01]) omitted=([01]) layer=(-?\d+) ratio=(-?\d+) reason=([a-z_]+)\r?$'
    $records = @([regex]::Matches($Text, $pattern) | ForEach-Object {
        [PSCustomObject]@{
            Requested = $_.Groups[1].Value -eq '1'; Eligible = $_.Groups[2].Value -eq '1'
            Omitted = $_.Groups[3].Value -eq '1'; Layer = [int64]$_.Groups[4].Value
            Ratio = [int64]$_.Groups[5].Value; Reason = $_.Groups[6].Value
        }
    })
    $status = if (-not $Mtp) { 'MtpDisabled' } elseif ($Setting -notin @('0', '1')) { 'NotRequested' }
        elseif (-not $records.Count) { 'Missing' }
        elseif ([regex]::Matches($Text, 'MTP dense indexer:').Count -ne $records.Count) { 'Malformed' }
        else { 'Verified' }
    if ($status -eq 'Verified') {
        foreach ($record in $records) {
            if ($record.Requested -ne ($Setting -eq '1')) { $status = 'Mismatch'; break }
            if ($Setting -eq '1' -and (-not $record.Eligible -or -not $record.Omitted -or
                $record.Layer -lt 0 -or $record.Ratio -ne 0 -or $record.Reason -ne 'dense_single_block')) {
                $status = 'NotApplied'; break
            }
            if ($Setting -eq '0' -and $record.Omitted) { $status = 'Mismatch'; break }
        }
    }
    return [PSCustomObject]@{
        Setting = $Setting; Status = $status; Decisions = @($records)
        Omitted = if ($status -eq 'Verified') { $records[-1].Omitted } else { $null }
    }
}


function Get-Evox2QsaNoopInvalidationEvidence {
    [CmdletBinding()]
    param([AllowEmptyString()][string]$Text, [AllowNull()][string]$Setting)
    $pattern = '(?m)QSA no-op invalidation: requested=([01]) eligible=([01]) enabled=([01]) target=([01]) kpool=(\d+) streams=(\d+) seq_max=(\d+) reason=([a-z_]+)\r?$'
    $records = @([regex]::Matches($Text, $pattern) | ForEach-Object {
        [PSCustomObject]@{
            Requested = $_.Groups[1].Value -eq '1'; Eligible = $_.Groups[2].Value -eq '1'
            Enabled = $_.Groups[3].Value -eq '1'; Target = $_.Groups[4].Value -eq '1'
            KPool = [int64]$_.Groups[5].Value; Streams = [int64]$_.Groups[6].Value
            SeqMax = [int64]$_.Groups[7].Value; Reason = $_.Groups[8].Value
        }
    })
    $targets = @($records | Where-Object { $_.Target })
    $status = if ($Setting -notin @('0', '1')) { 'NotRequested' }
        elseif ([regex]::Matches($Text, 'QSA no-op invalidation:').Count -ne $records.Count) { 'Malformed' }
        elseif ($targets.Count -gt 1) { 'Malformed' }
        elseif ($targets.Count -eq 0) { 'Missing' }
        else { 'Verified' }
    if ($status -eq 'Verified') {
        $target = $targets[0]
        if ($target.Requested -ne ($Setting -eq '1') -or
            ($target.Enabled -and (-not $target.Eligible -or -not $target.Requested)) -or
            ($target.Eligible -and ($target.KPool -ne 4 -or $target.Streams -ne 1 -or $target.SeqMax -ne 1)) -or
            ($Setting -eq '0' -and $target.Enabled)) { $status = 'Mismatch' }
        elseif ($Setting -eq '1' -and (-not $target.Eligible -or -not $target.Enabled)) { $status = 'NotApplied' }
        elseif (($target.Enabled -and $target.Reason -ne 'target_single_sequence') -or
            ($target.Eligible -and -not $target.Enabled -and $target.Reason -ne 'disabled')) { $status = 'Mismatch' }
    }
    return [PSCustomObject]@{
        Setting = $Setting; Status = $status; Decisions = @($records)
        Enabled = if ($status -eq 'Verified') { $targets[0].Enabled } else { $null }
    }
}

# Resolve the legacy switch and explicit modes through one validation path.
function Resolve-Evox2SpeculativeMode {
    [CmdletBinding()]
    param(
        [bool]$Mtp = $false,
        [string]$SpecType = '',
        [string]$DraftModel = '',
        [string]$DraftModelKey = '',
        [string[]]$ExtraArgs = @()
    )

    $explicit = -not [string]::IsNullOrWhiteSpace($SpecType)
    $mode = if ($explicit) { $SpecType.ToLowerInvariant() }
        elseif ($Mtp) { 'draft-mtp' } else { 'none' }
    if ($mode -notin @('none', 'draft-mtp', 'draft-dflash2')) {
        throw "Unsupported SpecType '$SpecType'."
    }
    if ($Mtp -and $mode -ne 'draft-mtp') {
        throw '-Mtp conflicts with the requested SpecType.'
    }
    $external = -not [string]::IsNullOrWhiteSpace($DraftModel) -or
                -not [string]::IsNullOrWhiteSpace($DraftModelKey)
    if ($external -and $mode -eq 'none') {
        throw 'A draft model requires -Mtp or an enabled -SpecType.'
    }
    if (-not $external -and ($mode -eq 'draft-dflash2' -or ($Mtp -and -not $explicit))) {
        throw 'Legacy -Mtp and draft-dflash2 require -DraftModel or -DraftModelKey.'
    }

    # Options owned by the wrapper must not be supplied again in ExtraArgs.
    $managed = '^(?:--spec-type|-md|--model-draft|--spec-draft-model|--spec-draft-hf|--hf-repo-draft|--spec-draft-hf-repo|-ngld|--gpu-layers-draft|--n-gpu-layers-draft|--spec-draft-ngl|--spec-draft-n-max|--draft-max|--draft-n|--spec-draft-p-min|--draft-p-min|--cache-type-k-draft|--cache-type-v-draft|--spec-draft-cache-type-k|--spec-draft-cache-type-v|--ctkd|--ctvd)(?:=|$)'
    foreach ($arg in $ExtraArgs) {
        if ($arg -match $managed) {
            throw "Speculative option '$arg' belongs to the wrapper parameters, not ExtraArgs."
        }
    }

    [pscustomobject]@{
        Type = $mode
        Enabled = $mode -ne 'none'
        Mtp = $mode -eq 'draft-mtp'
        Source = if ($external) { 'external' } elseif ($mode -eq 'draft-mtp') { 'embedded' } else { 'none' }
        Explicit = $explicit
    }
}

function New-Evox2SpeculativeArguments {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]$Mode,
        [string]$DraftModel = '',
        [int]$GpuLayers = 999,
        [string]$KvType = 'f16',
        [int]$DraftMax = 2,
        [double]$DraftPMin = 0.0
    )
    if (-not $Mode.Enabled) { return @('--spec-type', 'none') }
    $argsOut = @()
    if ($Mode.Source -eq 'external') {
        if ([string]::IsNullOrWhiteSpace($DraftModel)) { throw 'External draft path is required.' }
        $argsOut += @('-md', $DraftModel)
    }
    $argsOut += @(
        '--spec-type', $Mode.Type,
        '--n-gpu-layers-draft', "$GpuLayers",
        '--spec-draft-n-max', "$DraftMax",
        '--spec-draft-p-min', $DraftPMin.ToString('0.################', [Globalization.CultureInfo]::InvariantCulture),
        '--cache-type-k-draft', $KvType,
        '--cache-type-v-draft', $KvType
    )
    return $argsOut
}

function Get-Evox2SpeculativeEvidence {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]$Mode,
        [Parameter(Mandatory = $true)]$Parsed
    )

    $types = @($Parsed.ObservedSpecTypes | Where-Object { $_ })
    $source = $Parsed.ObservedDraftSource
    $observed = $types.Count -gt 0 -or $Parsed.SpeculativeContextInitialized -or
                $null -ne $source -or $null -ne $Parsed.DraftGenerated
    $status = if (-not $Mode.Enabled) {
        if ($observed) { 'Mismatch' } else { 'NotRequested' }
    } elseif (($types.Count -gt 0 -and ($types.Count -ne 1 -or $types[0] -ne $Mode.Type)) -or
              ($null -ne $source -and $source -ne $Mode.Source)) {
        'Mismatch'
    } elseif ($types.Count -eq 1 -and $Parsed.SpeculativeContextInitialized -and $source -eq $Mode.Source) {
        'Verified'
    } else {
        'Unverified'
    }
    [pscustomobject]@{
        RequestedType = $Mode.Type
        RequestedSource = $Mode.Source
        ObservedTypes = $types
        ObservedSource = $source
        ContextInitialized = $Parsed.SpeculativeContextInitialized
        Status = $status
    }
}

function ConvertFrom-Evox2ModelSizeGiB {
    param([System.Text.RegularExpressions.Match]$Match)
    if (-not $Match.Success) { return $null }
    $value = ConvertFrom-Evox2InvariantDouble $Match.Groups[1].Value
    if ($Match.Groups[2].Value -eq 'MiB') { return ($value / 1024.0) }
    return $value
}

function ConvertFrom-Evox2LlamaCliResult {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$Text,
        [AllowEmptyString()][string]$MetadataText = ''
    )

    # The wrapper supplies stderr; standalone callers may pass a combined log.
    if (-not $PSBoundParameters.ContainsKey('MetadataText')) { $MetadataText = $Text }
    $draftLoad = [regex]::Match($MetadataText, '(?m)^[^\r\n]*\bloading draft model\b')
    $embeddedLoad = [regex]::Match($MetadataText, '(?m)^[^\r\n]*\bcreating MTP draft context against the target model\b')
    $targetText = $MetadataText
    $draftText = ''
    if ($draftLoad.Success) {
        $targetText = $MetadataText.Substring(0, $draftLoad.Index)
        $draftText = $MetadataText.Substring($draftLoad.Index)
    } elseif ($embeddedLoad.Success) {
        $targetText = $MetadataText.Substring(0, $embeddedLoad.Index)
        $draftText = $MetadataText.Substring($embeddedLoad.Index)
    }
    $draftMetadata = if ($draftLoad.Success) { $draftText } else { '' }
    $observedSource = if ($draftLoad.Success -and $embeddedLoad.Success) { 'ambiguous' }
        elseif ($draftLoad.Success) { 'external' }
        elseif ($embeddedLoad.Success) { 'embedded' } else { $null }
    $observedTypes = @([regex]::Matches($MetadataText, "adding speculative implementation '([^']+)'") |
        ForEach-Object { $_.Groups[1].Value } | Sort-Object -Unique)


    $prompt = Get-Evox2LastRegexMatch -Text $Text -Pattern (
        'prompt eval time\s*=\s*([\d.]+)\s*ms\s*/\s*(\d+)\s*tokens' +
        '\s*\([^\r\n]*?([\d.]+)\s*tokens per second\)'
    )

    $generation = Get-Evox2LastRegexMatch -Text $Text -Pattern (
        '(?m)^[^\r\n]*?(?<!prompt )\beval time\s*=\s*([\d.]+)\s*ms\s*/\s*(\d+)\s*tokens' +
        '\s*\([^\r\n]*?([\d.]+)\s*tokens per second\)'
    )

    $total = Get-Evox2LastRegexMatch -Text $Text -Pattern (
        'total time\s*=\s*([\d.]+)\s*ms\s*/\s*(\d+)\s*tokens'
    )

    $actualContextMatch = [regex]::Match($targetText, 'llama_context:\s+n_ctx\s*=\s*(\d+)')
    $draftContextMatch = [regex]::Match($draftText, 'llama_context:\s+n_ctx\s*=\s*(\d+)')

    $taskTokensMatch = Get-Evox2LastRegexMatch -Text $Text `
        -Pattern 'task\.n_tokens\s*=\s*(\d+)'

    $summaryMatch = Get-Evox2LastRegexMatch -Text $Text `
        -Pattern '\[\s*Prompt:\s*([\d.]+)\s*t/s\s*\|\s*Generation:\s*([\d.]+)\s*t/s\s*\]'

    $cpuMappedMatch = Get-Evox2LastRegexMatch -Text $targetText `
        -Pattern 'CPU_Mapped model buffer size\s*=\s*([\d.]+)\s*MiB'

    $acceptanceMatch = Get-Evox2LastRegexMatch -Text $MetadataText `
        -Pattern 'draft acceptance\s*=\s*([\d.]+)\s*\(\s*(\d+)\s+accepted\s*/\s*(\d+)\s+generated\)'

    $modelArchMatch = [regex]::Match($targetText, '(?m)print_info:\s+arch\s*=\s*(\S+)')
    $fileTypeMatch = [regex]::Match($targetText, '(?m)print_info:\s+file type\s*=\s*(.+?)\s*$')
    $fileSizeMatch = [regex]::Match($targetText, '(?m)print_info:\s+file size\s*=\s*([\d.]+)\s+(GiB|MiB)\b')
    $draftArchMatch = [regex]::Match($draftMetadata, '(?m)print_info:\s+arch\s*=\s*(\S+)')
    $draftTypeMatch = [regex]::Match($draftMetadata, '(?m)print_info:\s+file type\s*=\s*(.+?)\s*$')
    $draftSizeMatch = [regex]::Match($draftMetadata, '(?m)print_info:\s+file size\s*=\s*([\d.]+)\s+(GiB|MiB)\b')
    $meanLengthMatch = Get-Evox2LastRegexMatch -Text $MetadataText -Pattern 'draft acceptance[^\r\n]*mean len\s*=\s*([\d.]+)'

    $memoryLines = @(
        $Text -split "`r?`n" |
        Where-Object {
            $_ -match 'common_memory_breakdown_print:' -or
            $_ -match '\|\s*memory breakdown \[MiB\]'
        }
    )

    $bufferLines = @(
        $Text -split "`r?`n" |
        Where-Object {
            $_ -match '\b(?:model|KV|compute) buffer size\s*='
        }
    )

    [PSCustomObject]@{
        ActualContext = if ($actualContextMatch.Success) {
            ConvertFrom-Evox2InvariantInt64 $actualContextMatch.Groups[1].Value
        } else { $null }

        TaskPromptTokens = if ($taskTokensMatch) {
            ConvertFrom-Evox2InvariantInt64 $taskTokensMatch.Groups[1].Value
        } else { $null }

        PromptEvalMilliseconds = if ($prompt) {
            ConvertFrom-Evox2InvariantDouble $prompt.Groups[1].Value
        } else { $null }

        PromptTokens = if ($prompt) {
            ConvertFrom-Evox2InvariantInt64 $prompt.Groups[2].Value
        } else { $null }

        PromptTokensPerSecond = if ($prompt) {
            ConvertFrom-Evox2InvariantDouble $prompt.Groups[3].Value
        } else { $null }

        GenerationEvalMilliseconds = if ($generation) {
            ConvertFrom-Evox2InvariantDouble $generation.Groups[1].Value
        } else { $null }

        GeneratedTokens = if ($generation) {
            ConvertFrom-Evox2InvariantInt64 $generation.Groups[2].Value
        } else { $null }

        GenerationTokensPerSecond = if ($generation) {
            ConvertFrom-Evox2InvariantDouble $generation.Groups[3].Value
        } else { $null }

        TotalMilliseconds = if ($total) {
            ConvertFrom-Evox2InvariantDouble $total.Groups[1].Value
        } else { $null }

        TotalTokens = if ($total) {
            ConvertFrom-Evox2InvariantInt64 $total.Groups[2].Value
        } else { $null }

        SummaryPromptTokensPerSecond = if ($summaryMatch) {
            ConvertFrom-Evox2InvariantDouble $summaryMatch.Groups[1].Value
        } else { $null }

        SummaryGenerationTokensPerSecond = if ($summaryMatch) {
            ConvertFrom-Evox2InvariantDouble $summaryMatch.Groups[2].Value
        } else { $null }

        CpuMappedMiB = if ($cpuMappedMatch) {
            ConvertFrom-Evox2InvariantDouble $cpuMappedMatch.Groups[1].Value
        } else { $null }

        DraftAcceptance = if ($acceptanceMatch) {
            ConvertFrom-Evox2InvariantDouble $acceptanceMatch.Groups[1].Value
        } else { $null }

        DraftAccepted = if ($acceptanceMatch) {
            ConvertFrom-Evox2InvariantInt64 $acceptanceMatch.Groups[2].Value
        } else { $null }

        DraftGenerated = if ($acceptanceMatch) {
            ConvertFrom-Evox2InvariantInt64 $acceptanceMatch.Groups[3].Value
        } else { $null }

        ModelArchitecture = if ($modelArchMatch.Success) {
            $modelArchMatch.Groups[1].Value.Trim()
        } else { $null }

        ModelFileType = if ($fileTypeMatch.Success) {
            $fileTypeMatch.Groups[1].Value.Trim()
        } else { $null }

        ModelFileSizeGiB = ConvertFrom-Evox2ModelSizeGiB $fileSizeMatch

        DraftModelArchitecture = if ($draftArchMatch.Success) { $draftArchMatch.Groups[1].Value.Trim() } else { $null }
        DraftModelFileType = if ($draftTypeMatch.Success) { $draftTypeMatch.Groups[1].Value.Trim() } else { $null }
        DraftModelFileSizeGiB = ConvertFrom-Evox2ModelSizeGiB $draftSizeMatch
        DraftActualContext = if ($draftContextMatch.Success) { ConvertFrom-Evox2InvariantInt64 $draftContextMatch.Groups[1].Value } else { $null }
        DraftMeanLength = if ($meanLengthMatch) { ConvertFrom-Evox2InvariantDouble $meanLengthMatch.Groups[1].Value } else { $null }
        ObservedSpecTypes = $observedTypes
        ObservedDraftSource = $observedSource
        SpeculativeContextInitialized = $MetadataText -match 'speculative decoding context initialized'

        MemoryBreakdownLines = $memoryLines
        BufferLines          = $bufferLines
    }
}


function ConvertFrom-Evox2LlamaBenchJson {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$Json
    )

    if ([string]::IsNullOrWhiteSpace($Json)) {
        throw 'llama-bench JSON output is empty.'
    }

    try {
        $parsed = $Json | ConvertFrom-Json
    } catch {
        throw "Failed to parse llama-bench JSON output: $($_.Exception.Message)"
    }

    if ($null -eq $parsed) {
        return @()
    }

    if ($parsed -is [System.Array]) {
        return $parsed
    }

    return @($parsed)
}

function Get-Evox2LlamaBenchTestLabel {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [object]$Row
    )

    $nPrompt = if ($null -ne $Row.n_prompt) { [int64]$Row.n_prompt } else { 0 }
    $nGen = if ($null -ne $Row.n_gen) { [int64]$Row.n_gen } else { 0 }
    $nDepth = if ($null -ne $Row.n_depth) { [int64]$Row.n_depth } else { 0 }

    if ($nPrompt -gt 0 -and $nGen -gt 0) {
        $label = "pg $nPrompt,$nGen"
    } elseif ($nPrompt -gt 0) {
        $label = "pp $nPrompt"
    } elseif ($nGen -gt 0) {
        $label = "tg $nGen"
    } else {
        $label = 'unknown'
    }

    if ($nDepth -gt 0) {
        $label += " @ d$nDepth"
    }

    return $label
}


# Lightweight context for benchmark contamination analysis. This records
# *observed* Windows update/Defender/indexer processes, not service health,
# and never starts/stops/changes Windows services or Defender.
function Get-Evox2BackgroundActivitySnapshot {
    [CmdletBinding()]
    param()

    $candidates = @(
        'MsMpEng', 'NisSrv', 'MpCmdRun',
        'TiWorker', 'TrustedInstaller', 'MoUsoCoreWorker',
        'UsoClient', 'wuauclt', 'WaaSMedicAgent', 'WindowsUpdateBox',
        'SearchIndexer', 'SearchProtocolHost', 'SearchFilterHost',
        'CompatTelRunner', 'dismhost', 'SetupHost'
    )

    $now = Get-Date
    $items = @()
    $probeError = $null
    $cpuProbeError = $null
    $cpuByPid = @{}

    try {
        $processes = @(Get-Process -ErrorAction Stop |
            Where-Object { $_.ProcessName -in $candidates })

        # Some Defender/protected processes return null for Get-Process.CPU.
        # The Windows raw PerfProc counter is cumulative process CPU time in
        # 100-nanosecond units. Query it only if at least one CPU value
        # is missing, so ordinary benchmarks retain minimal monitoring cost.
        $needsPerfFallback = $false
        foreach ($proc in $processes) {
            try {
                if ($null -eq (ConvertTo-Evox2TelemetryNumber $proc.CPU)) { $needsPerfFallback = $true; break }
            } catch {
                $needsPerfFallback = $true
                break
            }
        }
        if ($needsPerfFallback) {
            try {
                $perfRows = @(Get-CimInstance -ClassName Win32_PerfRawData_PerfProc_Process -ErrorAction Stop)
                foreach ($perf in $perfRows) {
                    $rawCpu = ConvertTo-Evox2TelemetryNumber $perf.PercentProcessorTime
                    if ($null -ne $perf.IDProcess -and [int]$perf.IDProcess -gt 0 -and $null -ne $rawCpu) {
                        $cpuByPid[[int]$perf.IDProcess] = $rawCpu / 10000000.0
                    }
                }
            } catch {
                $cpuProbeError = $_.Exception.Message
            }
        }

        foreach ($proc in $processes) {
            $cpuSeconds = $null
            $cpuSource = $null
            $startTime = $null
            try {
                $cpu = ConvertTo-Evox2TelemetryNumber $proc.CPU
                if ($null -ne $cpu) {
                    $cpuSeconds = [math]::Round($cpu, 3)
                    $cpuSource = 'GetProcess'
                }
            } catch {}
            if ($null -eq $cpuSeconds -and $cpuByPid.ContainsKey([int]$proc.Id)) {
                $cpuSeconds = [math]::Round([double]$cpuByPid[[int]$proc.Id], 3)
                $cpuSource = 'PerfProcRaw100ns'
            }
            try { $startTime = $proc.StartTime.ToUniversalTime().ToString('o') } catch {}

            $category = switch -Regex ($proc.ProcessName) {
                '^(MsMpEng|NisSrv|MpCmdRun)$' { 'Defender'; break }
                '^(SearchIndexer|SearchProtocolHost|SearchFilterHost)$' { 'Indexer'; break }
                default { 'WindowsMaintenance' }
            }

            $items += [PSCustomObject]@{
                Name       = [string]$proc.ProcessName
                Pid        = [int]$proc.Id
                StartedUtc = $startTime
                CpuSeconds = $cpuSeconds
                CpuSource  = $cpuSource
                Category   = $category
            }
        }
    } catch {
        $probeError = $_.Exception.Message
    }

    return [PSCustomObject]@{
        TimestampUtc  = $now.ToUniversalTime().ToString('o')
        Status        = if ($probeError) { 'ProbeError' } else { 'Observed' }
        Error         = $probeError
        CpuProbeError = $cpuProbeError
        Processes     = @($items)
    }
}

function Compare-Evox2BackgroundActivitySnapshots {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][object]$Before,
        [Parameter(Mandatory = $true)][object]$After
    )

    $t0 = [datetime]::Parse([string]$Before.TimestampUtc).ToUniversalTime()
    $t1 = [datetime]::Parse([string]$After.TimestampUtc).ToUniversalTime()
    $duration = [math]::Max(0.001, ($t1 - $t0).TotalSeconds)
    $beforeProcesses = @($Before.Processes | Where-Object { $null -ne $_ })
    $afterProcesses = @($After.Processes | Where-Object { $null -ne $_ })
    $byKey = @{}
    foreach ($p in $beforeProcesses) {
        # Include the name because protected processes may hide their start time.
        $byKey["$($p.Name):$($p.Pid):$($p.StartedUtc)"] = $p
    }

    $active = @()
    $missingNames = @()
    $cpuTotal = 0.0
    $cpuKnownCount = 0
    $matchedBeforeKeys = @{}
    foreach ($p in $afterProcesses) {
        $key = "$($p.Name):$($p.Pid):$($p.StartedUtc)"
        $delta = $null
        $afterCpu = ConvertTo-Evox2TelemetryNumber $p.CpuSeconds
        if ($byKey.ContainsKey($key)) {
            $matchedBeforeKeys[$key] = $true
            $priorCpu = ConvertTo-Evox2TelemetryNumber $byKey[$key].CpuSeconds
            if ($null -ne $afterCpu -and $null -ne $priorCpu) {
                $difference = $afterCpu - $priorCpu
                # Never turn a decreasing counter (e.g., PID reuse) into a
                # misleading zero-CPU claim.
                if ($difference -ge 0) {
                    $delta = $difference
                }
            }
        } else {
            # Newly started process: its lifetime CPU time is usable only
            # when the creation time is inside the measurement window.
            $started = $null
            try { $started = [datetime]::Parse([string]$p.StartedUtc).ToUniversalTime() } catch {}
            if ($null -ne $started -and $started -ge $t0 -and
                $started -le $t1 -and $null -ne $afterCpu) {
                $delta = $afterCpu
            }
        }

        if ($null -eq $delta) {
            $missingNames += [string]$p.Name
            continue
        }
        $cpuTotal += [double]$delta
        $cpuKnownCount++
        if ($delta -gt 0) {
            $active += [PSCustomObject]@{
                Name = $p.Name; Pid = $p.Pid; CpuDeltaSeconds = [math]::Round($delta, 3)
            }
        }
    }

    $exitedCount = @($beforeProcesses | Where-Object {
        -not $matchedBeforeKeys.ContainsKey("$($_.Name):$($_.Pid):$($_.StartedUtc)")
    }).Count
    $cpuCoverage = if ($beforeProcesses.Count -eq 0 -and $afterProcesses.Count -eq 0) {
        'NoCandidates'
    } elseif ($cpuKnownCount -eq 0) {
        'None'
    } elseif ($cpuKnownCount -eq $afterProcesses.Count -and $exitedCount -eq 0) {
        'Complete'
    } else {
        'Partial'
    }

    $status = if ($Before.Status -ne 'Observed' -or $After.Status -ne 'Observed') {
        'ProbeError'
    } elseif ($cpuCoverage -eq 'NoCandidates') {
        'NoCandidates'
    } elseif ($cpuCoverage -eq 'None') {
        'CpuUnavailable'
    } elseif ($cpuCoverage -eq 'Partial') {
        'PartialCoverage'
    } else {
        'Observed'
    }

    $logicalCores = [math]::Max(1, [Environment]::ProcessorCount)
    $busy = @($active | Group-Object -Property Name | ForEach-Object {
        [PSCustomObject]@{
            Name = $_.Name
            CpuDeltaSeconds = [math]::Round(($_.Group | Measure-Object CpuDeltaSeconds -Sum).Sum, 3)
        }
    } | Where-Object {
        # 0.5% of aggregate logical-core time: a possible disturbance,
        # not a causal explanation of a benchmark speed difference.
        (100.0 * $_.CpuDeltaSeconds / ($duration * $logicalCores)) -ge 0.5
    } | Select-Object -ExpandProperty Name)

    # Three-valued result: true=activity observed, false=observed quiet,
    # null=insufficient evidence. Never label zero readable CPU counters quiet.
    $possibleNoise = if ($busy.Count -gt 0) {
        $true
    } elseif ($status -eq 'Observed' -or $status -eq 'NoCandidates') {
        $false
    } else {
        $null
    }
    $cpuPercent = if ($cpuKnownCount -gt 0) {
        [math]::Round((100.0 * $cpuTotal / ($duration * $logicalCores)), 3)
    } else {
        $null
    }

    return [PSCustomObject]@{
        Status             = $status
        CpuCoverage        = $cpuCoverage
        DurationSeconds    = [math]::Round($duration, 3)
        ProcessNames       = @($afterProcesses | ForEach-Object { $_.Name } | Sort-Object -Unique)
        ActiveNames        = @($active | ForEach-Object { $_.Name } | Sort-Object -Unique)
        BusyNames          = $busy
        MissingCpuNames    = @($missingNames | Sort-Object -Unique)
        CpuKnownCount      = $cpuKnownCount
        CpuComparedCount   = $afterProcesses.Count
        CpuDeltaSeconds    = if ($cpuKnownCount -gt 0) { [math]::Round($cpuTotal, 3) } else { $null }
        CpuPercentOfSystem = $cpuPercent
        PossibleNoise      = $possibleNoise
        Caveat             = 'Named-process sampling only; short-lived work, protected processes, disk activity and svchost-hosted Windows Update may be missed. Null PossibleNoise means unknown, not quiet; results are never automatically rejected.'
    }
}

function ConvertTo-Evox2TelemetryNumber {
    param($Value, [double]$Minimum = 0, [double]$Maximum = [double]::MaxValue)

    [double]$number = 0
    if ([double]::TryParse(([string]$Value), [Globalization.NumberStyles]::Float,
            [Globalization.CultureInfo]::InvariantCulture, [ref]$number) -and
        $number -ge $Minimum -and $number -le $Maximum) {
        return $number
    }
}

function Get-Evox2MonitoringQuality {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][ValidateSet('Resource', 'ADLX')][string]$Kind,
        [Parameter(Mandatory = $true)][string]$CsvPath,
        [bool]$Requested,
        [bool]$Started,
        $ExitCode,
        [string]$ProcessError,
        [string]$StdOutPath,
        [string]$StdErrPath,
        [double]$IntervalSeconds
    )

    $metrics = if ($Kind -eq 'Resource') {
        @('UsedRAM_GiB', 'FreeRAM_GiB', 'PhysicalTotal_GiB', 'Committed_GiB', 'CommitLimit_GiB',
          'CommittedPercent', 'CommitPeakSinceBoot_GiB', 'SystemCache_GiB', 'TargetWS_GiB',
          'TargetPrivate_GiB', 'TargetVirtual_GiB', 'PerfMonCommitted_GiB', 'PerfMonCommitLimit_GiB',
          'PerfMonCommittedPercent', 'PagesInput_PerSec', 'PageReads_PerSec', 'PageFaults_PerSec',
          'CPU_Percent', 'Disk_Percent', 'DiskRead_MiBps', 'DiskWrite_MiBps', 'AdapterLocal_GiB',
          'AdapterDedicated_GiB', 'AdapterShared_GiB', 'AdapterTotalCommitted_GiB', 'TargetGPULocal_GiB',
          'TargetGPUDedicated_GiB', 'TargetGPUShared_GiB', 'TargetGPUTotalCommitted_GiB',
          'TargetGPUNonLocal_GiB', 'TargetGPUEngineSum_Percent')
    } else {
        @('gpu_usage_pct', 'gpu_clock_mhz', 'gpu_vram_clock_mhz', 'gpu_temp_c', 'gpu_hotspot_c',
          'gpu_power_w', 'gpu_vram_mb', 'total_board_power_w')
    }

    $rows = @()
    $readError = $null
    if (Test-Path -LiteralPath $CsvPath -PathType Leaf) {
        try { $rows = @(Import-Csv -LiteralPath $CsvPath -ErrorAction Stop) }
        catch { $readError = $_.Exception.Message }
    }

    $headers = if ($rows.Count) { @($rows[0].PSObject.Properties.Name) } else { @() }
    $adlxSupport = [ordered]@{}
    if ($Kind -eq 'ADLX' -and $StdOutPath -and (Test-Path -LiteralPath $StdOutPath -PathType Leaf)) {
        $metricNames = @{
            usage = 'gpu_usage_pct'; clock = 'gpu_clock_mhz'; vram_clock = 'gpu_vram_clock_mhz'
            temp = 'gpu_temp_c'; hotspot = 'gpu_hotspot_c'; power = 'gpu_power_w'
            vram = 'gpu_vram_mb'; total_board_power = 'total_board_power_w'
        }
        foreach ($line in @(Get-Content -LiteralPath $StdOutPath -TotalCount 80 -ErrorAction SilentlyContinue)) {
            if ($line -match '^\s+(\w+)=(0|1) result=(-?\d+)\s*$' -and $metricNames.ContainsKey($Matches[1])) {
                $adlxSupport[$metricNames[$Matches[1]]] = [pscustomobject]@{
                    Supported = ($Matches[2] -eq '1')
                    ResultCode = [int]$Matches[3]
                }
            }
        }
    }

    $adlxCodes = [ordered]@{}
    $eligible = $rows
    if ($Kind -eq 'ADLX') {
        foreach ($row in $rows) {
            $code = if ('adlx_result' -in $headers -and $row.adlx_result) { [string]$row.adlx_result } else { 'Missing' }
            $adlxCodes[$code] = 1 + $adlxCodes[$code]
        }
        # Same success codes as ADLX_SUCCEEDED. A metric is emitted by the
        # logger only when its own getter succeeded and it was supported.
        $eligible = @(if ('adlx_result' -in $headers) { $rows | Where-Object { $_.adlx_result -in '0', '1', '2' } })
    }
    $stats = [ordered]@{}
    $expectedMissing = $false
    $validCount = 0
    $constantAdlx = @()
    $zeroAdlx = @()
    foreach ($metric in $metrics) {
        $minimum = if ($metric -in 'gpu_temp_c', 'gpu_hotspot_c') { [double]::MinValue } else { 0 }
        $maximum = if ($metric -eq 'gpu_usage_pct') { 100.5 } else { [double]::MaxValue }
        $values = @(if ($metric -in $headers) {
            foreach ($row in $eligible) {
                ConvertTo-Evox2TelemetryNumber $row.$metric -Minimum $minimum -Maximum $maximum
            }
        })
        $summary = $values | Measure-Object -Minimum -Maximum -Average
        $stats[$metric] = [pscustomobject]@{
            ValidCount = $values.Count
            MissingCount = $rows.Count - $values.Count
            Minimum = $(if ($values.Count) { $summary.Minimum } else { $null })
            Maximum = $(if ($values.Count) { $summary.Maximum } else { $null })
            Average = $(if ($values.Count) { [math]::Round($summary.Average, 6) } else { $null })
        }
        $validCount += $values.Count
        $knownUnsupported = ($adlxSupport.Contains($metric) -and !$adlxSupport[$metric].Supported -and
            $adlxSupport[$metric].ResultCode -in 0, 1, 2)
        if ($values.Count -lt $rows.Count -and !$knownUnsupported) { $expectedMissing = $true }
        if ($Kind -eq 'ADLX' -and $values.Count -ge 2 -and $summary.Minimum -eq $summary.Maximum) {
            $constantAdlx += $metric
            if ($summary.Minimum -eq 0) { $zeroAdlx += $metric }
        }
    }

    $cadence = @(if ($Kind -eq 'Resource' -and 'SampleIntervalSecondsActual' -in $headers) {
        foreach ($row in ($rows | Select-Object -Skip 1)) {
            ConvertTo-Evox2TelemetryNumber $row.SampleIntervalSecondsActual
        }
    } elseif ($Kind -eq 'ADLX' -and 'elapsed_ms' -in $headers) {
        $previous = $null
        foreach ($row in $rows) {
            $elapsed = ConvertTo-Evox2TelemetryNumber $row.elapsed_ms
            if ($null -ne $elapsed -and $null -ne $previous -and $elapsed -ge $previous) {
                ($elapsed - $previous) / 1000.0
            }
            $previous = $elapsed
        }
    })
    $timings = $cadence | Measure-Object -Minimum -Maximum -Average
    $cost = @(if ('CounterCollectionMilliseconds' -in $headers) {
        foreach ($row in $rows) { ConvertTo-Evox2TelemetryNumber $row.CounterCollectionMilliseconds }
    })
    $costStats = $cost | Measure-Object -Minimum -Maximum -Average
    $sources = [ordered]@{}
    $warnings = @()
    $legacy = ($Kind -eq 'Resource' -and $rows.Count -gt 0 -and ('ResourceSchemaVersion' -notin $headers -or $rows[0].ResourceSchemaVersion -ne '2'))
    if ($Kind -eq 'Resource' -and !$legacy) {
        foreach ($field in 'NativeMemoryStatus', 'ProcessMemoryStatus', 'PerfMonSystemStatus', 'PerfMonPidGpuStatus', 'BackgroundProbeStatus', 'BackgroundCpuCoverage') {
            if ($field -notin $headers) { continue }
            $counts = [ordered]@{}
            foreach ($group in @($rows | Group-Object -Property $field)) { $counts[$group.Name] = $group.Count }
            $sources[$field] = $counts
        }
        $warnings = @(foreach ($field in 'NativeMemoryError', 'ProcessMemoryError', 'PerfMonError', 'BackgroundProbeError') {
            if ($field -in $headers) {
                $rows | ForEach-Object { $_.$field } | Where-Object { $_ } | Select-Object -Unique -First 3
            }
        })
        $expectedMissing = $expectedMissing -or ($warnings.Count -gt 0) -or
            ($sources.Contains('PerfMonSystemStatus') -and $sources['PerfMonSystemStatus']['Partial'] -gt 0) -or
            ($sources.Contains('PerfMonPidGpuStatus') -and $sources['PerfMonPidGpuStatus']['Partial'] -gt 0) -or
            ($sources.Contains('BackgroundProbeStatus') -and $sources['BackgroundProbeStatus']['ProbeError'] -gt 0) -or
            ($sources.Contains('BackgroundCpuCoverage') -and
                ($sources['BackgroundCpuCoverage']['None'] -gt 0 -or $sources['BackgroundCpuCoverage']['Partial'] -gt 0))
    }

    [pscustomobject]@{
        SchemaVersion = 1
        Status = if (!$Requested) { 'NotRequested' }
            elseif (!$Started -or $readError -or $validCount -eq 0) { 'Unavailable' }
            elseif ($legacy) { 'LegacyUnqualified' }
            elseif ($expectedMissing -or $ProcessError -or ($null -ne $ExitCode -and $ExitCode -ne 0)) { 'Partial' }
            else { 'Complete' }
        Requested = $Requested
        Started = $Started
        ExitCode = $ExitCode
        ProcessError = $ProcessError
        CsvReadError = $readError
        CsvPath = $CsvPath
        StdOutPath = $StdOutPath
        StdErrPath = $StdErrPath
        SampleCount = $rows.Count
        Sources = $sources
        Metrics = $stats
        SampleIntervalSeconds = [pscustomobject]@{
            Configured = $IntervalSeconds
            ObservedCount = $cadence.Count
            Minimum = $(if ($cadence.Count) { $timings.Minimum } else { $null })
            Maximum = $(if ($cadence.Count) { $timings.Maximum } else { $null })
            Average = $(if ($cadence.Count) { [math]::Round($timings.Average, 3) } else { $null })
        }
        CounterCollectionMilliseconds = [pscustomobject]@{
            ObservedCount = $cost.Count
            Minimum = $(if ($cost.Count) { $costStats.Minimum } else { $null })
            Maximum = $(if ($cost.Count) { $costStats.Maximum } else { $null })
            Average = $(if ($cost.Count) { [math]::Round($costStats.Average, 1) } else { $null })
        }
        SampleWarnings = $warnings
        AdlxSupport = $adlxSupport
        AdlxResultCounts = $adlxCodes
        AdlxConstantMetrics = $constantAdlx
        AdlxZeroOnlyMetrics = $zeroAdlx
    }
}

function Get-Evox2MonitoringSession {
    $userName = $env:USERNAME
    $sessionId = $null
    try { $userName = [Security.Principal.WindowsIdentity]::GetCurrent().Name } catch {}
    try { $sessionId = [Diagnostics.Process]::GetCurrentProcess().SessionId } catch {}
    [pscustomobject]@{
        UserName = $userName
        SessionId = $sessionId
        SessionName = $env:SESSIONNAME
        Type = if ($env:SSH_CONNECTION -or $env:SSH_CLIENT) { 'SSH' }
            elseif ($env:SESSIONNAME -like 'RDP-*') { 'RDP' }
            elseif ($env:SESSIONNAME -eq 'Console') { 'Console' }
            else { 'Unknown' }
    }
}

Export-ModuleMember -Function @(
    'Get-Evox2MonitoringQuality',
    'Get-Evox2MonitoringSession',
    'Import-Evox2LocalConfig',
    'Get-Evox2RelevantEnvironment',
    'ConvertTo-Evox2WindowsArgument',
    'ConvertTo-Evox2CommandLine',
    'ConvertTo-Evox2InvariantString',
    'Get-Evox2ConfigEntry',
    'Get-Evox2BuildLabel',
    'New-Evox2RunDirectory',
    'Write-Evox2CombinedLog',
    'Start-Evox2AdlxGpuMonitor',
    'Get-Evox2AdlxPModeConsistency',
    'Get-Evox2PModeWarnings',
    'Get-Evox2MtpDenseIndexerEvidence',
    'Get-Evox2QsaNoopInvalidationEvidence',
    'Resolve-Evox2SpeculativeMode',
    'New-Evox2SpeculativeArguments',
    'Get-Evox2SpeculativeEvidence',
    'ConvertFrom-Evox2LlamaCliResult',
    'ConvertFrom-Evox2LlamaBenchJson',
    'Get-Evox2LlamaBenchTestLabel',
    'Get-Evox2BackgroundActivitySnapshot',
    'Compare-Evox2BackgroundActivitySnapshots'
)
