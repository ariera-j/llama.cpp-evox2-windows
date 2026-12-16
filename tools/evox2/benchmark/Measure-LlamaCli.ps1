#requires -Version 5.1
[CmdletBinding()]
param(
    [string]$LocalConfig = '',

    [string]$BuildKey = '',
    [string]$LlamaCli = '',

    [string]$ModelKey = '',
    [string]$ModelFile = '',

    [string]$InputKey = '',
    [string]$InputFile = '',

    [switch]$AllocationOnly,

    [ValidateRange(256, 4194304)]
    [int]$Context = 65536,

    [ValidateNotNullOrEmpty()]
    [string]$KvType = 'f16',

    [ValidateRange(1, 65536)]
    [int]$UBatch = 1024,

    [ValidateRange(1, 65536)]
    [int]$Batch = 2048,

    [ValidateRange(1, 512)]
    [int]$Threads = 4,

    [ValidateRange(0, 9999)]
    [int]$GpuLayers = 999,

    [ValidateRange(0, 9999)]
    [int]$CpuMoe = 0,

    [ValidateNotNullOrEmpty()]
    [string]$FlashAttn = '1',

    [ValidateRange(0, 10)]
    [int]$Verbosity = 4,

    [ValidateRange(1, 65536)]
    [int]$GenerationTokens = 1024,

    [ValidateRange(0, 1048576)]
    [int]$PromptCacheMiB = 0,

    [ValidateRange(0.0, 10.0)]
    [double]$Temperature = 0.2,

    [ValidateRange(0.0, 1.0)]
    [double]$TopP = 0.8,

    [ValidateNotNullOrEmpty()]
    [string]$Reasoning = 'off',

    [ValidateNotNullOrEmpty()]
    [string]$Fit = 'off',

    [switch]$NoJinja,
    [switch]$NoSingleTurn,

    [switch]$Mtp,

    [string]$DraftModelKey = '',
    [string]$DraftModel = '',

    [ValidateRange(1, 64)]
    [int]$DraftMax = 2,

    [ValidateRange(0.0, 1.0)]
    [double]$DraftPMin = 0.0,

    [string]$UmaLabel = '',
    [string]$ExpectedBackend = '',

    [switch]$HashModel,

    [switch]$ResourceMonitor,

    [ValidateRange(1, 60)]
    [int]$ResourceIntervalSeconds = 2,

    # Named-process/Defender CPU snapshots are intentionally much less frequent.
    [ValidateRange(10, 300)]
    [int]$BackgroundIntervalSeconds = 15,

    [switch]$NoAdlxMonitor,

    [ValidateRange(100, 60000)]
    [int]$AdlxIntervalMs = 2000,

    [ValidateRange(0, 64)]
    [int]$AdlxGpuIndex = 0,

    [string]$AdlxMonitorExe = '',

    [switch]$NoPModeProbe,

    [ValidateRange(5, 300)]
    [int]$ProgressIntervalSeconds = 15,

    [string[]]$ExtraArgs = @(),

    [switch]$DryRun,
    [switch]$NoThrowOnFailure,

    [switch]$CapturePhaseMarkers,
    [switch]$RamDetail,
    [ValidateRange(100, 1000)][int]$RamDetailIntervalMs = 250,
    [ValidateRange(0, 120)][int]$RamDetailPreSeconds = 3,
    [ValidateRange(0, 120)][int]$RamDetailPostSeconds = 5,
    [ValidateRange(1, 60)][int]$RamDetailReadyTimeoutSeconds = 10,
    [ValidateRange(1, 86400)][int]$RamDetailTimeoutSeconds = 3600,
    [ValidateRange(1, 1048576)][int]$RamDetailPeakThresholdMiB = 64,
    [ValidateRange(0, 1048576)][int]$RamDetailRecoveryToleranceMiB = 128,

    [ValidateSet('', 'none', 'draft-mtp', 'draft-dflash2')]
    [string]$SpecType = ''
)

$ErrorActionPreference = 'Stop'

# Windows PowerShell 5.1 can occasionally expose a blank Process.ExitCode
# from Start-Process -PassThru even after the child has exited. Keep the
# native process handle and use GetExitCodeProcess as a fallback.
if (-not ('Evox2NativeProcess' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;

public static class Evox2NativeProcess {
    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool GetExitCodeProcess(
        IntPtr hProcess,
        out uint lpExitCode
    );
}
'@
}

$benchmarkDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$toolsRoot = Split-Path -Parent $benchmarkDir
$commonModule = Join-Path $toolsRoot 'lib\Evox2.Common.psm1'
$benchmarkModule = Join-Path $benchmarkDir 'Evox2.Benchmark.psm1'

Import-Module $commonModule -Force
Import-Module $benchmarkModule -Force
Import-Module (Join-Path $benchmarkDir 'Evox2.OsStartup.psm1') -Force
if ($RamDetail -or $CapturePhaseMarkers) { Import-Module (Join-Path $benchmarkDir 'Evox2.RamDetail.psm1') -Force }
Set-Evox2Utf8Console

$RepoRoot = Get-Evox2RepoRoot -StartPath $MyInvocation.MyCommand.Path

$AdlxMonitorRequested = -not [bool]$NoAdlxMonitor
if ([string]::IsNullOrWhiteSpace($AdlxMonitorExe)) {
    $AdlxMonitorExe = Join-Path $toolsRoot 'adlx-gpu-monitor\build\bin\evox2-adlx-gpu-monitor.exe'
}
$AdlxMonitorExe = [IO.Path]::GetFullPath($AdlxMonitorExe)
$AdlxMonitorAvailable = Test-Path -LiteralPath $AdlxMonitorExe -PathType Leaf
$AdlxMonitorIdentity = $null
$AdlxMonitorIdentityError = $null
if ($AdlxMonitorAvailable) {
    try {
        $AdlxMonitorExe = (Resolve-Path -LiteralPath $AdlxMonitorExe).Path
        $AdlxMonitorIdentity = Get-Evox2FileIdentity -Path $AdlxMonitorExe -Sha256
    } catch {
        $AdlxMonitorIdentityError = $_.Exception.Message
    }
}

if ([string]::IsNullOrWhiteSpace($LocalConfig)) {
    $LocalConfig = Join-Path $benchmarkDir 'configs\local.psd1'
}

$Config = Import-Evox2LocalConfig -Path $LocalConfig
$buildEntry = $null
$modelEntry = $null
$draftEntry = $null

if (-not [string]::IsNullOrWhiteSpace($BuildKey)) {
    $buildEntry = Get-Evox2ConfigEntry -Config $Config -Section Builds -Key $BuildKey

    if ([string]::IsNullOrWhiteSpace($LlamaCli)) {
        if (-not $buildEntry.ContainsKey('BinDir')) {
            throw "Build '$BuildKey' does not define BinDir."
        }
        $LlamaCli = Join-Path $buildEntry.BinDir 'llama-cli.exe'
    }

    if ([string]::IsNullOrWhiteSpace($ExpectedBackend) -and
        $buildEntry.ContainsKey('ExpectedBackend')) {
        $ExpectedBackend = [string]$buildEntry.ExpectedBackend
    }
}

if ([string]::IsNullOrWhiteSpace($LlamaCli)) {
    throw 'Specify -LlamaCli or -BuildKey.'
}

if (-not [string]::IsNullOrWhiteSpace($ModelKey)) {
    $modelEntry = Get-Evox2ConfigEntry -Config $Config -Section Models -Key $ModelKey

    if ([string]::IsNullOrWhiteSpace($ModelFile)) {
        if (-not $modelEntry.ContainsKey('Path')) {
            throw "Model '$ModelKey' does not define Path."
        }
        $ModelFile = [string]$modelEntry.Path
    }
}

if ([string]::IsNullOrWhiteSpace($ModelFile)) {
    throw 'Specify -ModelFile or -ModelKey.'
}

if ($AllocationOnly) {
    if (-not [string]::IsNullOrWhiteSpace($InputFile) -or
        -not [string]::IsNullOrWhiteSpace($InputKey)) {
        throw 'Do not specify -InputFile or -InputKey together with -AllocationOnly.'
    }
} else {
    if (-not [string]::IsNullOrWhiteSpace($InputKey)) {
        $resolvedInput = Get-Evox2ConfigEntry -Config $Config -Section Inputs -Key $InputKey
        if ([string]::IsNullOrWhiteSpace($InputFile)) {
            $InputFile = [string]$resolvedInput
        }
    }

    if ([string]::IsNullOrWhiteSpace($InputFile)) {
        throw 'Specify -InputFile or -InputKey, or use -AllocationOnly.'
    }
}

$SpecMode = Resolve-Evox2SpeculativeMode -Mtp ([bool]$Mtp) -SpecType $SpecType `
    -DraftModel $DraftModel -DraftModelKey $DraftModelKey -ExtraArgs $ExtraArgs
$Mtp = [System.Management.Automation.SwitchParameter]$SpecMode.Mtp

# A hidden external draft or alternate mode can invalidate the condition.
foreach ($name in @('LLAMA_ARG_SPEC_TYPE', 'LLAMA_ARG_SPEC_DRAFT_MODEL', 'LLAMA_ARG_SPEC_DRAFT_HF_REPO', 'LLAMA_ARG_MODEL_DRAFT')) {
    if (-not [string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($name))) {
        throw "Clear $name and use the explicit wrapper parameters."
    }
}

if ($SpecMode.Source -eq 'external') {
    if (-not [string]::IsNullOrWhiteSpace($DraftModelKey)) {
        $draftEntry = Get-Evox2ConfigEntry -Config $Config -Section Models -Key $DraftModelKey

        if ([string]::IsNullOrWhiteSpace($DraftModel)) {
            if (-not $draftEntry.ContainsKey('Path')) {
                throw "Draft model '$DraftModelKey' does not define Path."
            }
            $DraftModel = [string]$draftEntry.Path
        }
    }
    if ([string]::IsNullOrWhiteSpace($DraftModel)) {
        throw 'External draft requires a model path.'
    }
}

if ([string]::IsNullOrWhiteSpace($UmaLabel) -and
    $Config.ContainsKey('UmaLabel')) {
    $UmaLabel = [string]$Config.UmaLabel
}
if ([string]::IsNullOrWhiteSpace($UmaLabel)) {
    $UmaLabel = 'unspecified'
}

$LogRoot = Join-Path $RepoRoot 'evox2-logs'
if ($Config.ContainsKey('LogRoot') -and
    -not [string]::IsNullOrWhiteSpace([string]$Config.LogRoot)) {
    $LogRoot = [string]$Config.LogRoot
}

$RequiredFiles = @($LlamaCli, $ModelFile)
if (-not $AllocationOnly) {
    $RequiredFiles += $InputFile
}
if ($SpecMode.Source -eq 'external') {
    $RequiredFiles += $DraftModel
}

foreach ($path in $RequiredFiles) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Required file not found: $path"
    }
}

$LlamaCli = (Resolve-Path -LiteralPath $LlamaCli).Path
$ModelFile = (Resolve-Path -LiteralPath $ModelFile).Path
if (-not $AllocationOnly) {
    $InputFile = (Resolve-Path -LiteralPath $InputFile).Path
}
if ($SpecMode.Source -eq 'external') {
    $DraftModel = (Resolve-Path -LiteralPath $DraftModel).Path
}

Write-Host 'Detecting executable, backend, Git, and system metadata...'
$Identity = Get-Evox2LlamaIdentity `
    -Executable $LlamaCli `
    -RepoRoot $RepoRoot

$DetectedBackend = [string]$Identity.Device.BackendDetected
if ([string]::IsNullOrWhiteSpace($DetectedBackend)) {
    $DetectedBackend = 'Unknown'
}

if (-not [string]::IsNullOrWhiteSpace($ExpectedBackend) -and
    $DetectedBackend -ne $ExpectedBackend) {
    throw "Backend expectation mismatch: expected '$ExpectedBackend', detected '$DetectedBackend'."
}

$ModelIdentity = Get-Evox2FileIdentity -Path $ModelFile -Sha256:$HashModel
$InputIdentity = $null
if (-not $AllocationOnly) {
    $InputIdentity = Get-Evox2FileIdentity -Path $InputFile -Sha256
}

$DraftIdentity = $null
if ($SpecMode.Source -eq 'external') {
    $DraftIdentity = Get-Evox2FileIdentity -Path $DraftModel
}

$ModelAlias = $null
if ($null -ne $modelEntry -and $modelEntry.ContainsKey('Alias')) {
    $ModelAlias = [string]$modelEntry.Alias
}

$DraftAlias = $null
if ($null -ne $draftEntry -and $draftEntry.ContainsKey('Alias')) {
    $DraftAlias = [string]$draftEntry.Alias
}

$Culture = [Globalization.CultureInfo]::InvariantCulture

$LlamaArguments = @(
    '-m', $ModelFile,
    '-c', "$Context",
    '-ngl', "$GpuLayers",
    '-ncmoe', "$CpuMoe",
    '-t', "$Threads",
    '-b', "$Batch",
    '-ub', "$UBatch",
    '-fa', $FlashAttn,
    '-lv', "$Verbosity",
    '-ctk', $KvType,
    '-ctv', $KvType,
    '-fit', $Fit,
    '--cache-ram', "$PromptCacheMiB",
    '--temp', $Temperature.ToString('0.################', $Culture),
    '--top-p', $TopP.ToString('0.################', $Culture),
    '--reasoning', $Reasoning
)

if (-not $NoJinja) {
    $LlamaArguments += '--jinja'
}
if (-not $NoSingleTurn) {
    $LlamaArguments += '--single-turn'
}

$LlamaArguments += @(New-Evox2SpeculativeArguments -Mode $SpecMode -DraftModel $DraftModel `
    -GpuLayers $GpuLayers -KvType $KvType -DraftMax $DraftMax -DraftPMin $DraftPMin)

$Workload = if ($AllocationOnly) {
    'allocation-short-prompt'
} else {
    'input-file'
}

if ($AllocationOnly) {
    $LlamaArguments += @(
        '-n', '32',
        '-p', 'Reply with the word OK.'
    )
} else {
    $LlamaArguments += @(
        '-n', "$GenerationTokens",
        '-f', $InputFile
    )
}

if ($ExtraArgs.Count -gt 0) {
    $LlamaArguments += $ExtraArgs
}

$RelevantEnvironment = Get-Evox2RelevantEnvironment

$primaryDevice = @(
    $Identity.Device.Devices |
    Where-Object { $_.Backend -eq $DetectedBackend } |
    Select-Object -First 1
)
$primaryDeviceObject = if ($primaryDevice.Count -gt 0) { $primaryDevice[0] } else { $null }

$ConditionFingerprint = [ordered]@{
    SchemaVersion = 1
    Tool = 'llama-cli'

    Executable = [ordered]@{
        Sha256      = $Identity.Executable.Sha256
        BuildNumber = $Identity.Executable.BuildNumber
        Commit      = $Identity.Executable.Commit
        Compiler    = $Identity.Executable.Compiler
    }

    RuntimeArtifactDigest = $Identity.RuntimeArtifacts.Digest

    Backend = $DetectedBackend

    Device = if ($primaryDeviceObject) {
        [ordered]@{
            Id       = $primaryDeviceObject.Id
            Name     = $primaryDeviceObject.Name
            TotalMiB = $primaryDeviceObject.TotalMiB
        }
    } else {
        $null
    }

    Model = [ordered]@{
        Path             = $ModelIdentity.Path
        LengthBytes      = $ModelIdentity.LengthBytes
        LastWriteTimeUtc = $ModelIdentity.LastWriteTimeUtc
        Sha256           = $ModelIdentity.Sha256
    }

    Input = if ($InputIdentity) {
        [ordered]@{
            Sha256      = $InputIdentity.Sha256
            LengthBytes = $InputIdentity.LengthBytes
        }
    } else {
        [ordered]@{
            AllocationOnly = $true
        }
    }

    Inference = [ordered]@{
        Context            = $Context
        KvType             = $KvType
        UBatch             = $UBatch
        Batch              = $Batch
        Threads            = $Threads
        GpuLayers          = $GpuLayers
        CpuMoe             = $CpuMoe
        FlashAttn          = $FlashAttn
        Verbosity          = $Verbosity
        GenerationTokens   = if ($AllocationOnly) { 32 } else { $GenerationTokens }
        PromptCacheMiB     = $PromptCacheMiB
        Temperature        = $Temperature
        TopP               = $TopP
        Reasoning          = $Reasoning
        Fit                = $Fit
        Jinja              = -not $NoJinja
        SingleTurn         = -not $NoSingleTurn
        Mtp                = [bool]$Mtp
        DraftMax           = if ($SpecMode.Enabled) { $DraftMax } else { $null }
        DraftPMin          = if ($SpecMode.Enabled) { $DraftPMin } else { $null }
        ExtraArgs          = @($ExtraArgs)
    }

    DraftModel = if ($DraftIdentity) {
        [ordered]@{
            Path             = $DraftIdentity.Path
            LengthBytes      = $DraftIdentity.LengthBytes
            LastWriteTimeUtc = $DraftIdentity.LastWriteTimeUtc
        }
    } else {
        $null
    }

    ManualConditions = [ordered]@{
        UmaLabel = $UmaLabel
    }

    Environment = $RelevantEnvironment
}

$RamSettings = @{
    IntervalMs = $RamDetailIntervalMs; PreSeconds = $RamDetailPreSeconds; PostSeconds = $RamDetailPostSeconds
    ReadyTimeoutSeconds = $RamDetailReadyTimeoutSeconds; TimeoutSeconds = $RamDetailTimeoutSeconds
    PeakThresholdMiB = $RamDetailPeakThresholdMiB; RecoveryToleranceMiB = $RamDetailRecoveryToleranceMiB
}

if ($RamDetail) { $ConditionFingerprint.RamDetail = $RamSettings }
if ($CapturePhaseMarkers) { $ConditionFingerprint.CapturePhaseMarkers = $true }
# Keep schema-1 legacy OFF/external-MTP fingerprints byte-compatible.
# New modes need an explicit discriminator (DFlash2 is not MTP).
if ($SpecMode.Enabled -and ($SpecMode.Type -ne 'draft-mtp' -or $SpecMode.Source -eq 'embedded')) {
    $ConditionFingerprint.Inference['SpecType'] = $SpecMode.Type
    $ConditionFingerprint.Inference['DraftSource'] = $SpecMode.Source
}
$ConditionId = Get-Evox2ConditionId -Condition $ConditionFingerprint
$BuildLabel = Get-Evox2BuildLabel -ExecutableMetadata $Identity.Executable
$CommandLine = ConvertTo-Evox2CommandLine `
    -Executable $LlamaCli `
    -Arguments $LlamaArguments

$Preview = [PSCustomObject]@{
    Tool              = 'llama-cli'
    BackendDetected   = $DetectedBackend
    Build             = $BuildLabel
    ExecutableCommit  = $Identity.Executable.Commit
    Compiler          = $Identity.Executable.Compiler
    Model             = $ModelIdentity.Name
    ModelAlias        = $ModelAlias
    Input             = if ($InputIdentity) { $InputIdentity.Name } else { $null }
    Context           = $Context
    KvType            = $KvType
    UBatch            = $UBatch
    MTP               = [bool]$Mtp
    SpecType = $SpecMode.Type
    SpeculativeEnabled = [bool]$SpecMode.Enabled
    DraftSource = $SpecMode.Source
    DraftMax = if ($SpecMode.Enabled) { $DraftMax } else { $null }
    DraftPMin = if ($SpecMode.Enabled) { $DraftPMin } else { $null }
    UmaLabel          = $UmaLabel
    ResourceMonitor   = [bool]$ResourceMonitor
    RamDetail         = [bool]$RamDetail
    RamDetailIntervalMs = $(if ($RamDetail) { $RamDetailIntervalMs } else { $null })
    BackgroundIntervalSeconds = if ($ResourceMonitor) { $BackgroundIntervalSeconds } else { $null }
    AdlxMonitor       = $AdlxMonitorRequested
    AdlxAvailable     = $AdlxMonitorAvailable
    PModeProbe        = -not [bool]$NoPModeProbe
    ConditionId       = $ConditionId
    GitCommit         = $Identity.Git.Commit
    GitDirty          = $Identity.Git.Dirty
    LogRoot           = $LogRoot
}

Write-Host ''
Write-Host '================ Planned run ================'
$Preview | Format-List | Out-Host
Write-Host 'Command:'
Write-Host $CommandLine
Write-Host '============================================='
Write-Host ''

if ($DryRun) {
    return $Preview
}

$RunDirectory = New-Evox2RunDirectory `
    -LogRoot $LogRoot `
    -Tool 'cli' `
    -Backend $DetectedBackend `
    -BuildLabel $BuildLabel `
    -Context $Context `
    -ConditionId $ConditionId

$RunId = Split-Path -Leaf $RunDirectory
$ConditionsPath = Join-Path $RunDirectory 'conditions.json'
$ResultPath = Join-Path $RunDirectory 'result.json'
$SummaryPath = Join-Path $RunDirectory 'summary.csv'
$StdOutPath = Join-Path $RunDirectory 'stdout.log'
$StdErrPath = Join-Path $RunDirectory 'stderr.log'
$OutputPath = Join-Path $RunDirectory 'output.log'
$NormalizedStdOutPath = Join-Path $RunDirectory 'stdout.normalized.log'
$ResourcePath = Join-Path $RunDirectory 'resources.csv'
$MonitorStdOutPath = Join-Path $RunDirectory 'resource-monitor.stdout.log'
$MonitorStdErrPath = Join-Path $RunDirectory 'resource-monitor.stderr.log'
$GpuMetricsPath = Join-Path $RunDirectory 'gpu-metrics.csv'
$AdlxStdOutPath = Join-Path $RunDirectory 'adlx-monitor.stdout.log'
$AdlxStdErrPath = Join-Path $RunDirectory 'adlx-monitor.stderr.log'

$PModeAtStart = Get-Evox2PModeMetadata -Disabled:$NoPModeProbe
if (-not $NoPModeProbe) {
    if (-not $PModeAtStart.ProbeSucceeded) {
        Write-Warning "P-MODE start probe failed; state is Unknown. $($PModeAtStart.Error)"
    } elseif ([string]$PModeAtStart.Mode -ne 'Performance') {
        Write-Warning "P-MODE at start is $($PModeAtStart.Mode); expected Performance for performance comparisons."
    }
}

$Started = Get-Date
# Low-impact observation in every run, including when -ResourceMonitor is OFF.
$BackgroundAtStart = Get-Evox2BackgroundActivitySnapshot

$Conditions = [ordered]@{
    SchemaVersion = 1
    RunId          = $RunId
    ConditionId    = $ConditionId
    StartedAt      = $Started.ToString('o')
    Tool           = 'llama-cli'
    Workload       = $Workload
    Command        = $CommandLine
    Arguments      = @($LlamaArguments)

    LookupKeys = [ordered]@{
        BuildKey      = $BuildKey
        ModelKey      = $ModelKey
        InputKey      = $InputKey
        DraftModelKey = $DraftModelKey
    }

    HumanAliases = [ordered]@{
        Model = $ModelAlias
        Draft = $DraftAlias
    }

    ManualConditions = [ordered]@{
        UmaLabel = $UmaLabel
    }

    CapturePhaseMarkers = [bool]$CapturePhaseMarkers
    RamDetail = @{ Requested = [bool]$RamDetail; Settings = $RamSettings }
    ResourceMonitor = [ordered]@{
        Enabled         = [bool]$ResourceMonitor
        IntervalSeconds = if ($ResourceMonitor) { $ResourceIntervalSeconds } else { $null }
        BackgroundIntervalSeconds = if ($ResourceMonitor) { $BackgroundIntervalSeconds } else { $null }
    }

    PModeAtStart = $PModeAtStart
    BackgroundActivityAtStart = $BackgroundAtStart

    PModePolicy = [ordered]@{
        ProbeEnabled = -not [bool]$NoPModeProbe
        ExpectedMode = 'Performance'
        ProbeSource  = 'IP3-WMI-method2'
        FailOpen     = $true
    }

    AdlxGpuMonitor = [ordered]@{
        Requested       = $AdlxMonitorRequested
        Available       = $AdlxMonitorAvailable
        IntervalMs      = $AdlxIntervalMs
        GpuIndex        = $AdlxGpuIndex
        ExecutablePath  = $AdlxMonitorExe
        Executable      = $AdlxMonitorIdentity
        IdentityError   = $AdlxMonitorIdentityError
        OutputFile      = $GpuMetricsPath
        FailOpen        = $true
    }

    ExecutableIdentity = $Identity.Executable
    DeviceIdentity     = $Identity.Device
    RuntimeArtifacts   = $Identity.RuntimeArtifacts
    BuildManifest      = $Identity.BuildManifest
    GitIdentity        = $Identity.Git
    SystemIdentity     = $Identity.System

    ModelIdentity      = $ModelIdentity
    DraftModelIdentity = $DraftIdentity
    InputIdentity      = $InputIdentity

    SpecType = $SpecMode.Type
    SpeculativeEnabled = [bool]$SpecMode.Enabled
    DraftSource = $SpecMode.Source
    DraftMax = if ($SpecMode.Enabled) { $DraftMax } else { $null }
    DraftPMin = if ($SpecMode.Enabled) { $DraftPMin } else { $null }
    EffectiveCondition = $ConditionFingerprint
    Environment        = $RelevantEnvironment
}

Write-Evox2Json -InputObject $Conditions -Path $ConditionsPath -Depth 24

$argumentLine = (
    $LlamaArguments |
    ForEach-Object { ConvertTo-Evox2WindowsArgument -Value ([string]$_) }
) -join ' '

$DetailMonitor = $null
$RamDetailResult = @{ Requested = [bool]$RamDetail; Status = 'NotRequested' }
$process = $null
$processHandle = [IntPtr]::Zero
$monitorProcess = $null
$monitorHandle = [IntPtr]::Zero
$monitorError = $null
$monitorExitCode = $null
$adlxMonitorProcess = $null
$adlxMonitorHandle = [IntPtr]::Zero
$adlxMonitorStarted = $false
$adlxMonitorStartError = $null
$adlxMonitorExitCode = $null
$ExitCode = $null
$ExitCodeSource = 'unavailable'
$runException = $null
$OsStartup = $null

try {
    Write-Host "Run directory: $RunDirectory"
    $OsStartup = Get-Evox2OsStartup
    Write-Host "Starting llama-cli..."

    if ($RamDetail) {
        try {
            $DetailMonitor = New-Evox2RamDetail $RunDirectory $RunId $RamSettings $StdOutPath $StdErrPath
            Start-Evox2RamDetail $DetailMonitor
            Wait-Evox2RamDetailReady $DetailMonitor
        } catch {
            $RamDetailResult = @{ Requested = $true; Status = 'Unavailable'; Error = $_.Exception.Message }
            if ($DetailMonitor) {
                $DetailMonitor.Error = $_.Exception.Message
                Stop-Evox2RamDetail $DetailMonitor $null
            }
            Write-Warning "RAM detail startup failed: $($_.Exception.Message)"
        }
        if ($DetailMonitor -and $DetailMonitor.Ready -and $AdlxMonitorRequested -and $AdlxMonitorAvailable) {
            try {
                $gpuLaunch = @{
                    Executable = $AdlxMonitorExe; OutputPath = $GpuMetricsPath; StdOutPath = $AdlxStdOutPath
                    StdErrPath = $AdlxStdErrPath; IntervalMs = $AdlxIntervalMs; GpuIndex = $AdlxGpuIndex
                    TargetProcessId = $DetailMonitor.Process.Id
                }
                $adlxMonitorProcess = Start-Evox2AdlxGpuMonitor @gpuLaunch
                $adlxMonitorHandle = $adlxMonitorProcess.Handle
                $adlxMonitorStarted = $true
            } catch { $adlxMonitorStartError = $_.Exception.Message }
        }
        if ($DetailMonitor) {
            try {
                Wait-Evox2RamBaseline $DetailMonitor
                Write-Evox2RamLaunch $DetailMonitor
            } catch {
                $DetailMonitor.Error = $_.Exception.Message
                Write-Warning "RAM detail baseline failed: $($_.Exception.Message)"
            }
        }
    }

    if ($CapturePhaseMarkers -and !$RamDetail) {
        try {
            $DetailMonitor = New-Evox2RamDetail $RunDirectory $RunId $RamSettings $StdOutPath $StdErrPath
            Open-Evox2PhaseMarkers $DetailMonitor
            Write-Evox2RamLaunch $DetailMonitor
        } catch { Write-Warning "Phase trace could not start: $($_.Exception.Message)" }
    }
    $process = Start-Process `
        -FilePath $LlamaCli `
        -ArgumentList $argumentLine `
        -WorkingDirectory (Split-Path -Parent $LlamaCli) `
        -RedirectStandardOutput $StdOutPath `
        -RedirectStandardError $StdErrPath `
        -NoNewWindow `
        -PassThru

    Write-Host "llama-cli PID: $($process.Id)"

    # Force .NET to open and retain a process handle while the child is alive.
    # This gives us a reliable native fallback for the exit code later.
    $processHandle = $process.Handle
    if ($DetailMonitor) {
        try { Connect-Evox2RamTarget $DetailMonitor $process }
        catch { $DetailMonitor.Error = $_.Exception.Message }
    }


    if ($AdlxMonitorRequested -and !$adlxMonitorStarted -and !$adlxMonitorProcess) {
        if (-not $AdlxMonitorAvailable) {
            $adlxMonitorStartError = "ADLX GPU monitor executable not found: $AdlxMonitorExe"
            Write-Warning "$adlxMonitorStartError; continuing without ADLX telemetry."
        } else {
            try {
                $adlxMonitorProcess = Start-Evox2AdlxGpuMonitor `
                    -Executable $AdlxMonitorExe `
                    -OutputPath $GpuMetricsPath `
                    -StdOutPath $AdlxStdOutPath `
                    -StdErrPath $AdlxStdErrPath `
                    -TargetProcessId $process.Id `
                    -IntervalMs $AdlxIntervalMs `
                    -GpuIndex $AdlxGpuIndex

                $adlxMonitorHandle = $adlxMonitorProcess.Handle
                $adlxMonitorStarted = $true
                Write-Host "ADLX GPU monitor PID: $($adlxMonitorProcess.Id)"
            } catch {
                $adlxMonitorStartError = $_.Exception.Message
                Write-Warning "ADLX GPU monitor could not be started: $adlxMonitorStartError"
            }
        }
    }

    if ($ResourceMonitor) {
        try {
            $monitorScript = Join-Path $benchmarkDir 'Monitor-LlamaProcess.ps1'
            $powerShellExe = (Get-Process -Id $PID).Path

            $monitorArgs = @(
                '-NoProfile',
                '-ExecutionPolicy', 'Bypass',
                '-File', $monitorScript,
                '-TargetProcessId', "$($process.Id)",
                '-LogPath', $ResourcePath,
                '-RunId', $RunId,
                '-IntervalSeconds', "$ResourceIntervalSeconds",
                '-BackgroundIntervalSeconds', "$BackgroundIntervalSeconds"
            )

            $monitorArgumentLine = (
                $monitorArgs |
                ForEach-Object { ConvertTo-Evox2WindowsArgument -Value ([string]$_) }
            ) -join ' '

            $monitorProcess = Start-Process `
                -FilePath $powerShellExe `
                -ArgumentList $monitorArgumentLine `
                -WorkingDirectory $benchmarkDir `
                -RedirectStandardOutput $MonitorStdOutPath `
                -RedirectStandardError $MonitorStdErrPath `
                -NoNewWindow `
                -PassThru

            $monitorHandle = $monitorProcess.Handle
            Write-Host "Resource monitor PID: $($monitorProcess.Id)"
        } catch {
            $monitorError = $_.Exception.Message
            Write-Warning "Resource monitor could not be started: $monitorError"
        }
    }

    $nextProgress = (Get-Date).AddSeconds($ProgressIntervalSeconds)

    # RGP capture cue: inspect only the final 8 KiB of the redirected stderr,
    # once per second, and report the FIRST SSE text delta exactly once.
    # This is opt-in and inactive for ordinary performance benchmarks.
    # It is a host-side SSE reception event, NOT a GPU dispatch timestamp.
    $rgpTraceCueEnabled = $env:LLAMA_EVOX2_RGP_SSE_TRACE -eq '1'
    $rgpTraceCueReported = $false
    $nextRgpTraceProbe = Get-Date

    while (-not $process.HasExited) {
        Start-Sleep -Milliseconds 500
        $process.Refresh()
        if ($DetailMonitor) { Read-Evox2RamMarkers $DetailMonitor }

        if ($rgpTraceCueEnabled -and -not $rgpTraceCueReported -and
                (Get-Date) -ge $nextRgpTraceProbe) {
            $nextRgpTraceProbe = (Get-Date).AddSeconds(1)
            try {
                if ([IO.File]::Exists($StdErrPath)) {
                    # The child's Start-Process redirect may still hold the file.
                    # Share reads/writes; never read the entire (possibly huge) log.
                    $traceStream = [IO.File]::Open(
                        $StdErrPath,
                        [IO.FileMode]::Open,
                        [IO.FileAccess]::Read,
                        [IO.FileShare]::ReadWrite
                    )
                    try {
                        $traceBuffer = New-Object byte[] 8192
                        $tailBytes = [int][Math]::Min($traceStream.Length, $traceBuffer.Length)
                        if ($tailBytes -gt 0) {
                            [void]$traceStream.Seek(-$tailBytes, [IO.SeekOrigin]::End)
                            $readBytes = $traceStream.Read($traceBuffer, 0, $tailBytes)
                            $tailText = [Text.Encoding]::UTF8.GetString($traceBuffer, 0, $readBytes)
                            if ($tailText -match '(?m)^evox2_rgp_sse_v1 event=first_text_delta elapsed_ms=([0-9]+)') {
                                $rgpTraceCueReported = $true
                                $firstTextMs = [long]$Matches[1]
                                Write-Host (
                                    'TG START (first SSE text, host +{0:N1} min): capture RGP now. PID {1}' -f
                                    ($firstTextMs / 60000.0), $process.Id
                                )
                            }
                        }
                    } finally {
                        $traceStream.Dispose()
                    }
                }
            } catch {
                # Profiling assistance is best-effort; never stop a model run
                # because the child had its redirected log temporarily locked.
            }
        }

        if ((Get-Date) -ge $nextProgress) {
            $elapsed = (Get-Date) - $Started
            Write-Host (
                'Running... PID {0}, elapsed {1:N1} min' -f
                $process.Id,
                $elapsed.TotalMinutes
            )
            $nextProgress = (Get-Date).AddSeconds($ProgressIntervalSeconds)
        }
    }

    $process.WaitForExit()
    $process.Refresh()

    try {
        $managedExitCode = $process.ExitCode
        if ($null -ne $managedExitCode -and "$managedExitCode" -ne '') {
            $ExitCode = [uint32]$managedExitCode
            $ExitCodeSource = 'System.Diagnostics.Process.ExitCode'
        }
    } catch {
        # Fall through to the native Win32 fallback below.
    }

    if ($null -eq $ExitCode -and $processHandle -ne [IntPtr]::Zero) {
        [uint32]$nativeExitCode = 0
        $nativeOk = [Evox2NativeProcess]::GetExitCodeProcess(
            $processHandle,
            [ref]$nativeExitCode
        )

        if ($nativeOk) {
            $ExitCode = $nativeExitCode
            $ExitCodeSource = 'GetExitCodeProcess'
        }
    }

    if ($null -eq $ExitCode) {
        Write-Warning 'The child process exited, but its exit code could not be retrieved.'
    }
} catch {
    $runException = $_.Exception.ToString()
    Write-Warning "Run exception: $($_.Exception.Message)"
} finally {
    if ($DetailMonitor) { Stop-Evox2RamDetail $DetailMonitor $process }

    if ($null -ne $adlxMonitorProcess) {
        try {
            $adlxWaitMilliseconds = [math]::Max(5000, $AdlxIntervalMs + 3000)
            if (-not $adlxMonitorProcess.HasExited) {
                if (-not $adlxMonitorProcess.WaitForExit($adlxWaitMilliseconds)) {
                    if ([string]::IsNullOrWhiteSpace($adlxMonitorStartError)) {
                        $adlxMonitorStartError = 'ADLX monitor did not stop after the target process exited; forced termination was used.'
                    }
                    Stop-Process -Id $adlxMonitorProcess.Id -Force -ErrorAction SilentlyContinue
                    [void]$adlxMonitorProcess.WaitForExit(2000)
                }
            }
            $adlxMonitorProcess.Refresh()
            if ($adlxMonitorProcess.HasExited) {
                try {
                    $managedAdlxExitCode = $adlxMonitorProcess.ExitCode
                    if ($null -ne $managedAdlxExitCode -and "$managedAdlxExitCode" -ne '') {
                        $adlxMonitorExitCode = [uint32]$managedAdlxExitCode
                    }
                } catch {}

                if ($null -eq $adlxMonitorExitCode -and $adlxMonitorHandle -ne [IntPtr]::Zero) {
                    [uint32]$nativeAdlxExitCode = 0
                    $nativeAdlxOk = [Evox2NativeProcess]::GetExitCodeProcess(
                        $adlxMonitorHandle,
                        [ref]$nativeAdlxExitCode
                    )
                    if ($nativeAdlxOk) {
                        $adlxMonitorExitCode = $nativeAdlxExitCode
                    }
                }
            }
        } catch {
            if (!$adlxMonitorStartError) { $adlxMonitorStartError = $_.Exception.Message }
        }
    }

    if ($null -ne $monitorProcess) {
        try {
            if (-not $monitorProcess.HasExited) {
                if (-not $monitorProcess.WaitForExit(10000)) {
                    $monitorError = 'Resource monitor did not stop after the target exited; forced termination was used.'
                    Stop-Process -Id $monitorProcess.Id -Force -ErrorAction Stop
                    [void]$monitorProcess.WaitForExit(2000)
                }
            }
            $monitorProcess.Refresh()
            if ($monitorProcess.HasExited) {
                try { $monitorExitCode = $monitorProcess.ExitCode } catch {}
                if ($null -eq $monitorExitCode -and $monitorHandle -ne [IntPtr]::Zero) {
                    [uint32]$nativeMonitorExitCode = 0
                    if ([Evox2NativeProcess]::GetExitCodeProcess($monitorHandle, [ref]$nativeMonitorExitCode)) {
                        $monitorExitCode = $nativeMonitorExitCode
                    }
                }
            }
        } catch {
            $monitorError = $_.Exception.Message
        }
    }
}

$TargetLifecycle = [ordered]@{
    StartedUtc = $null; ExitedUtc = $null; ProcessSeconds = $null
    ResidualPids = @()
}
if ($process) {
    try {
        $targetStart = $process.StartTime.ToUniversalTime()
        $TargetLifecycle.StartedUtc = $targetStart.ToString('o')
        if ($process.HasExited) {
            $targetExit = $process.ExitTime.ToUniversalTime()
            $TargetLifecycle.ExitedUtc = $targetExit.ToString('o')
            $TargetLifecycle.ProcessSeconds = ($targetExit - $targetStart).TotalSeconds
        }
    } catch {}
}
$TargetLifecycle.ResidualPids = @(foreach ($observedProcess in @($process, $monitorProcess, $adlxMonitorProcess, $(if ($DetailMonitor) {$DetailMonitor.Process}))) {
    if ($observedProcess -and !$observedProcess.HasExited) { $observedProcess.Id }
})

$Finished = Get-Date
$BackgroundAtFinish = Get-Evox2BackgroundActivitySnapshot
$BackgroundActivity = Compare-Evox2BackgroundActivitySnapshots -Before $BackgroundAtStart -After $BackgroundAtFinish

$PModeAtFinish = Get-Evox2PModeMetadata -Disabled:$NoPModeProbe

$DisplayEnvironmentAtFinish = $null
try {
    $DisplayEnvironmentAtFinish = (Get-Evox2SystemMetadata).DisplayEnvironment
} catch {}

$HeaderLines = @(
    'Evo-X2 llama-cli measurement',
    "RUN_ID: $RunId",
    "CONDITION_ID: $ConditionId",
    "START: $($Started.ToString('o'))",
    "FINISH: $($Finished.ToString('o'))",
    "BACKEND_DETECTED: $DetectedBackend",
    "LLAMA_BUILD: $BuildLabel",
    "EXECUTABLE_COMMIT: $($Identity.Executable.Commit)",
    "UMA_LABEL: $UmaLabel (manual label; not auto-detected)",
    "MODELFILE: $ModelFile",
    "INPUT: $(if ($InputIdentity) { $InputFile } else { '' })",
    "MTP: $([bool]$Mtp)",
    "SPEC_TYPE: $($SpecMode.Type)",
    "DRAFT_SOURCE: $($SpecMode.Source)",
    "DRAFT: $DraftModel",
    "COMMAND: $CommandLine"
)

Write-Evox2CombinedLog `
    -Path $OutputPath `
    -HeaderLines $HeaderLines `
    -StdErrPath $StdErrPath `
    -StdOutPath $StdOutPath

$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$CombinedText = [IO.File]::ReadAllText($OutputPath, $Utf8NoBom)
$MetadataText = if (Test-Path -LiteralPath $StdErrPath -PathType Leaf) {
    [IO.File]::ReadAllText($StdErrPath, $Utf8NoBom)
} else { '' }
$Parsed = ConvertFrom-Evox2LlamaCliResult -Text $CombinedText -MetadataText $MetadataText
$SpecEvidence = Get-Evox2SpeculativeEvidence -Mode $SpecMode -Parsed $Parsed

$StdOutSha256 = $null
$OutputFingerprintSha256 = $null
$OutputFingerprintBytes = $null
$OutputFingerprintStatus = 'StdOutMissing'
if (Test-Path -LiteralPath $StdOutPath -PathType Leaf) {
    $StdOutSha256 = (Get-FileHash -LiteralPath $StdOutPath -Algorithm SHA256).Hash.ToLowerInvariant()
    $rawStdOut = [IO.File]::ReadAllText($StdOutPath, $Utf8NoBom)
    $normalizedLines = @(
        [regex]::Split($rawStdOut, "\r?\n") |
            Where-Object {
                $_ -notmatch '^\[\s*Prompt:\s*[\d.]+\s*t/s\s*\|\s*Generation:\s*[\d.]+\s*t/s\s*\]\s*$'
            }
    )
    $normalizedStdOut = $normalizedLines -join "`n"
    [IO.File]::WriteAllText($NormalizedStdOutPath, $normalizedStdOut, $Utf8NoBom)
    $fingerprintIdentity = Get-Evox2FileIdentity -Path $NormalizedStdOutPath -Sha256
    $OutputFingerprintSha256 = $fingerprintIdentity.Sha256
    $OutputFingerprintBytes = $fingerprintIdentity.LengthBytes
    $OutputFingerprintStatus = 'Captured'
}
$DenseIndexerEvidence = Get-Evox2MtpDenseIndexerEvidence -Text $CombinedText `
    -Setting $env:LLAMA_MTP_SKIP_DENSE_INDEXER -Mtp ([bool]$Mtp)
$QsaNoopEvidence = Get-Evox2QsaNoopInvalidationEvidence -Text $CombinedText `
    -Setting $env:LLAMA_QSA_SKIP_NOOP_INVALIDATION
# The QSA no-op invalidation decision is specific to qwen4exp.
# Other architectures, such as gemma4, do not emit this diagnostic.
# Keep a missing/unknown architecture fail-closed if validation was requested.
if (-not [string]::IsNullOrWhiteSpace($Parsed.ModelArchitecture) -and
    $Parsed.ModelArchitecture -ne 'qwen4exp') {
    $QsaNoopEvidence.Status = 'NotApplicable'
}

$EnoughInput = $false
if (-not $AllocationOnly -and $null -ne $Parsed.PromptTokens) {
    $EnoughInput = $Parsed.PromptTokens -ge ($Context * 0.8)
}

$Status = if ($null -ne $runException) {
    'FAILED_EXCEPTION'
} elseif ($null -eq $ExitCode) {
    'CHECK_EXITCODE'
} elseif ($ExitCode -ne 0) {
    'FAILED'
} elseif ($null -eq $Parsed.ActualContext) {
    'CHECK_CONTEXT'
} elseif ([int64]$Parsed.ActualContext -ne [int64]$Context) {
    'CHECK_CONTEXT'
} elseif (-not $AllocationOnly -and $null -eq $Parsed.PromptTokensPerSecond) {
    'CHECK_TIMING'
} else {
    'OK'
}

# Old binaries may not emit the new initialization messages. Retain legacy
# behavior when evidence is missing, but reject contradictory evidence.
if ($Status -eq 'OK' -and ($SpecEvidence.Status -eq 'Mismatch' -or
    ($SpecMode.Explicit -and $SpecMode.Enabled -and $SpecEvidence.Status -ne 'Verified'))) {
    $Status = 'CHECK_SPECULATIVE_EVIDENCE'
}

$NoDisplayPromptActive = @($LlamaArguments) -contains '--no-display-prompt'
if ($Status -eq 'OK' -and $NoDisplayPromptActive -and $OutputFingerprintStatus -ne 'Captured') {
    $Status = 'CHECK_OUTPUT_FINGERPRINT'
}

if ($Status -eq 'OK' -and $Mtp -and $env:LLAMA_MTP_SKIP_DENSE_INDEXER -in @('0', '1') -and
    $DenseIndexerEvidence.Status -ne 'Verified') {
    $Status = 'CANDIDATE_EVIDENCE_' + $DenseIndexerEvidence.Status.ToUpperInvariant()
}
if ($Status -eq 'OK' -and $QsaNoopEvidence.Status -ne 'NotApplicable' -and
    $env:LLAMA_QSA_SKIP_NOOP_INVALIDATION -in @('0', '1') -and
    $QsaNoopEvidence.Status -ne 'Verified') {
    $Status = 'QSA_NOOP_EVIDENCE_' + $QsaNoopEvidence.Status.ToUpperInvariant()
}
$ResourceQuality = Get-Evox2MonitoringQuality -Kind Resource -CsvPath $ResourcePath `
    -Requested ([bool]$ResourceMonitor) -Started ($null -ne $monitorProcess) `
    -ExitCode $monitorExitCode -ProcessError $monitorError `
    -StdOutPath $MonitorStdOutPath -StdErrPath $MonitorStdErrPath -IntervalSeconds $ResourceIntervalSeconds
$AdlxQuality = Get-Evox2MonitoringQuality -Kind ADLX -CsvPath $GpuMetricsPath `
    -Requested $AdlxMonitorRequested -Started $adlxMonitorStarted `
    -ExitCode $adlxMonitorExitCode -ProcessError $adlxMonitorStartError `
    -StdOutPath $AdlxStdOutPath -StdErrPath $AdlxStdErrPath -IntervalSeconds ($AdlxIntervalMs / 1000.0)
$resourceSampleCount = $ResourceQuality.SampleCount
$adlxSampleCount = $AdlxQuality.SampleCount

if ($RamDetail -and $DetailMonitor) {
    try { $RamDetailResult = Get-Evox2RamDetailResult $DetailMonitor $GpuMetricsPath }
    catch {
        $RamDetailResult = @{
            Requested = $true; Status = 'Unavailable'; Error = $_.Exception.Message
            Files = @{ Csv = $DetailMonitor.CsvPath; Events = $DetailMonitor.EventPath; Monitor = $DetailMonitor.MonitorPath }
        }
    }
    finally {
        if ($DetailMonitor.Process) { $DetailMonitor.Process.Dispose() }
    }
}

$AdlxPModeConsistency = Get-Evox2AdlxPModeConsistency `
    -CsvPath $GpuMetricsPath `
    -PModeAtStart $PModeAtStart `
    -PModeAtFinish $PModeAtFinish
$PModeWarnings = @(
    Get-Evox2PModeWarnings `
        -PModeAtStart $PModeAtStart `
        -PModeAtFinish $PModeAtFinish `
        -AdlxConsistency $AdlxPModeConsistency `
        -ExpectedMode 'Performance'
)
$PModeChanged = if ($PModeAtStart.ProbeSucceeded -and $PModeAtFinish.ProbeSucceeded) {
    [string]$PModeAtStart.Mode -ne [string]$PModeAtFinish.Mode
} else {
    $null
}

if ($adlxMonitorStarted -and
    $null -ne $adlxMonitorExitCode -and
    $adlxMonitorExitCode -ne 0 -and
    [string]::IsNullOrWhiteSpace($adlxMonitorStartError)) {
    $adlxMonitorStartError = "ADLX GPU monitor exited with code $adlxMonitorExitCode."
}

$Result = [ordered]@{
    SchemaVersion = 1
    RunId          = $RunId
    ConditionId    = $ConditionId

    Status         = $Status
    ExitCode       = $ExitCode
    ExitCodeSource = $ExitCodeSource
    RunException   = $runException

    OsStartup      = $OsStartup
    StartedAt      = $Started.ToString('o')
    FinishedAt     = $Finished.ToString('o')
    DurationSeconds = [math]::Round(($Finished - $Started).TotalSeconds, 3)

    BackendDetected = $DetectedBackend
    BuildNumber     = $Identity.Executable.BuildNumber
    ExecutableCommit = $Identity.Executable.Commit
    RuntimeArtifactStatus = $Identity.RuntimeArtifacts.Status
    RuntimeArtifactDigest = $Identity.RuntimeArtifacts.Digest
    ExecutableSha256 = $Identity.Executable.Sha256
    Compiler         = $Identity.Executable.Compiler

    ManualUmaLabel = $UmaLabel

    Workload         = $Workload
    RequestedContext = $Context
    ActualContext    = $Parsed.ActualContext
    KvType           = $KvType
    Batch            = $Batch
    UBatch           = $UBatch
    Threads          = $Threads
    Mtp              = [bool]$Mtp
    SpecType = $SpecMode.Type
    SpeculativeEnabled = [bool]$SpecMode.Enabled
    DraftSource = $SpecMode.Source
    DraftMax = if ($SpecMode.Enabled) { $DraftMax } else { $null }
    DraftPMin = if ($SpecMode.Enabled) { $DraftPMin } else { $null }
    SpeculativeEvidence = $SpecEvidence

    PromptTokens               = $Parsed.PromptTokens
    TaskPromptTokens           = $Parsed.TaskPromptTokens
    PromptEvalMilliseconds     = $Parsed.PromptEvalMilliseconds
    PromptTokensPerSecond      = $Parsed.PromptTokensPerSecond

    GeneratedTokens            = $Parsed.GeneratedTokens
    GenerationEvalMilliseconds = $Parsed.GenerationEvalMilliseconds
    GenerationTokensPerSecond  = $Parsed.GenerationTokensPerSecond

    TotalMilliseconds          = $Parsed.TotalMilliseconds
    TotalTokens                = $Parsed.TotalTokens

    StdOutSha256               = $StdOutSha256
    OutputFingerprintSha256    = $OutputFingerprintSha256
    OutputFingerprintBytes     = $OutputFingerprintBytes
    OutputFingerprintStatus    = $OutputFingerprintStatus

    DraftAcceptance            = $Parsed.DraftAcceptance
    DraftAccepted              = $Parsed.DraftAccepted
    DraftGenerated             = $Parsed.DraftGenerated
    MtpDenseIndexerEvidence     = $DenseIndexerEvidence
    QsaNoopInvalidationEvidence = $QsaNoopEvidence

    ModelArchitecture          = $Parsed.ModelArchitecture
    ModelFileType              = $Parsed.ModelFileType
    ModelFileSizeGiB           = $Parsed.ModelFileSizeGiB
    DraftModelArchitecture     = $Parsed.DraftModelArchitecture
    DraftModelFileType         = $Parsed.DraftModelFileType
    DraftModelFileSizeGiB      = $Parsed.DraftModelFileSizeGiB
    DraftActualContext         = $Parsed.DraftActualContext
    DraftMeanLength            = $Parsed.DraftMeanLength
    CpuMappedMiB               = $Parsed.CpuMappedMiB

    InputAtLeast80Percent       = $EnoughInput

    BackgroundActivityAtStart    = $BackgroundAtStart
    BackgroundActivityAtFinish   = $BackgroundAtFinish
    BackgroundActivitySummary    = $BackgroundActivity

    ResourceMonitorEnabled      = [bool]$ResourceMonitor
    ResourceSampleCount         = $resourceSampleCount
    AdlxMonitorRequested        = $AdlxMonitorRequested
    AdlxMonitorStarted          = $adlxMonitorStarted
    AdlxMonitorExitCode         = $adlxMonitorExitCode
    AdlxMonitorError            = $adlxMonitorStartError
    AdlxSampleCount             = $adlxSampleCount
    RamDetail = $RamDetailResult
    TargetLifecycle = $TargetLifecycle
    PhaseTracePath = $(if ($DetailMonitor -and (Test-Path -LiteralPath $DetailMonitor.EventPath)) { $DetailMonitor.EventPath } else { $null })
    MonitoringQuality = [ordered]@{
        Session = Get-Evox2MonitoringSession
        Resource = $ResourceQuality
        ADLX = $AdlxQuality
    }
    PModeAtStart                = $PModeAtStart
    PModeAtFinish               = $PModeAtFinish
    PModeChanged                = $PModeChanged
    PModeWarnings               = @($PModeWarnings)
    AdlxPModeConsistency        = $AdlxPModeConsistency
    DisplayEnvironmentAtFinish  = $DisplayEnvironmentAtFinish

    Files = [ordered]@{
        Conditions = $ConditionsPath
        Result     = $ResultPath
        Summary    = $SummaryPath
        Output     = $OutputPath
        StdOut     = $StdOutPath
        NormalizedStdOut = if (Test-Path -LiteralPath $NormalizedStdOutPath -PathType Leaf) { $NormalizedStdOutPath } else { $null }
        StdErr     = $StdErrPath
        Resources  = if (Test-Path -LiteralPath $ResourcePath) { $ResourcePath } else { $null }
        GpuMetrics = if (Test-Path -LiteralPath $GpuMetricsPath) { $GpuMetricsPath } else { $null }
        AdlxStdOut = if (Test-Path -LiteralPath $AdlxStdOutPath) { $AdlxStdOutPath } else { $null }
        AdlxStdErr = if (Test-Path -LiteralPath $AdlxStdErrPath) { $AdlxStdErrPath } else { $null }
    }

    MemoryBreakdownLines = $Parsed.MemoryBreakdownLines
    BufferLines          = $Parsed.BufferLines
}

Write-Evox2Json -InputObject $Result -Path $ResultPath -Depth 24

$Summary = [PSCustomObject]@{
    RunId               = $RunId
    ConditionId         = $ConditionId
    Status              = $Status
    ExitCode            = $ExitCode
    ExitCodeSource      = $ExitCodeSource
    Backend             = $DetectedBackend
    Build               = $BuildLabel
    ExecutableCommit    = $Identity.Executable.Commit
    GitCommit           = $Identity.Git.Commit
    GitDirty            = $Identity.Git.Dirty
    UmaLabel            = $UmaLabel
    ModelFile           = $ModelFile
    ModelAlias          = $ModelAlias
    InputFile           = if ($InputIdentity) { $InputFile } else { '' }
    ContextRequested    = $Context
    ContextActual       = $Parsed.ActualContext
    PromptTokens        = $Parsed.PromptTokens
    PP                  = $Parsed.PromptTokensPerSecond
    GeneratedTokens     = $Parsed.GeneratedTokens
    TG                  = $Parsed.GenerationTokensPerSecond
    StdOutSha256        = $StdOutSha256
    OutputFingerprintSha256 = $OutputFingerprintSha256
    OutputFingerprintBytes  = $OutputFingerprintBytes
    OutputFingerprintStatus = $OutputFingerprintStatus
    MTP                 = [bool]$Mtp
    DraftAcceptance     = $Parsed.DraftAcceptance
    DenseIndexerEvidence = $DenseIndexerEvidence.Status
    DenseIndexerOmitted  = $DenseIndexerEvidence.Omitted
    QsaNoopEvidence     = $QsaNoopEvidence.Status
    QsaNoopEnabled      = $QsaNoopEvidence.Enabled
    BackgroundProbeStatus   = $BackgroundActivity.Status
    BackgroundCpuCoverage   = $BackgroundActivity.CpuCoverage
    BackgroundCpuKnownCount = $BackgroundActivity.CpuKnownCount
    BackgroundNoisePossible = $BackgroundActivity.PossibleNoise
    BackgroundBusyNames     = ($BackgroundActivity.BusyNames -join ';')
    BackgroundCpuPercent    = $BackgroundActivity.CpuPercentOfSystem
    ResourceSamples     = $resourceSampleCount
    AdlxSamples         = $adlxSampleCount
    PModeStart          = $PModeAtStart.Mode
    PModeFinish         = $PModeAtFinish.Mode
    PModeChanged        = $PModeChanged
    AdlxHighLoadPowerW  = $AdlxPModeConsistency.AverageGpuPowerW
    AdlxPowerClass      = $AdlxPModeConsistency.PowerClass
    PModeWarningCount   = $PModeWarnings.Count
    DurationMinutes     = [math]::Round(($Finished - $Started).TotalMinutes, 3)
    RunDirectory        = $RunDirectory
    ResourceMonitorStatus = $ResourceQuality.Status
    AdlxMonitorStatus = $AdlxQuality.Status
    RamDetailStatus = $RamDetailResult.Status
    RamDetailIncreaseMiB = $RamDetailResult.IncreaseMiB
    RamDetailSystemRecovery = $RamDetailResult.SystemRecovery
    LastBootUpTimeUtc = $OsStartup.LastBootUpTimeUtc
    OsUptimeSeconds = $OsStartup.UptimeSeconds
    OsUptimeHours = $OsStartup.UptimeHours
    OsBootTimeSource = $OsStartup.LastBootUpTimeSource
    OsBootCimStatus = $OsStartup.CimStatus
    OsShutdownEventStatus = $OsStartup.ShutdownEventStatus
    OsUptimeErrorId = $OsStartup.UptimeErrorId
    PromptMilliseconds = $Parsed.PromptEvalMilliseconds
    GenerationMilliseconds = $Parsed.GenerationEvalMilliseconds
    ActualContext = $Parsed.ActualContext
    InputSha256 = $(if ($InputIdentity) { $InputIdentity.Sha256 } else { $null })
    SpecType = $SpecMode.Type
    SpeculativeEnabled = [bool]$SpecMode.Enabled
    DraftSource = $SpecMode.Source
    DraftMax = if ($SpecMode.Enabled) { $DraftMax } else { $null }
    DraftPMin = if ($SpecMode.Enabled) { $DraftPMin } else { $null }
    SpeculativeEvidenceStatus = $SpecEvidence.Status
    ObservedSpecTypes = ($SpecEvidence.ObservedTypes -join ';')
    ObservedDraftSource = $SpecEvidence.ObservedSource
    SpeculativeContextInitialized = $SpecEvidence.ContextInitialized
    DraftGenerated = $Parsed.DraftGenerated
    DraftAccepted = $Parsed.DraftAccepted
    DraftMeanLength = $Parsed.DraftMeanLength
    ModelArchitecture = $Parsed.ModelArchitecture
    ModelFileType = $Parsed.ModelFileType
    ModelFileSizeGiB = $Parsed.ModelFileSizeGiB
    DraftModelArchitecture = $Parsed.DraftModelArchitecture
    DraftModelFileType = $Parsed.DraftModelFileType
    DraftModelFileSizeGiB = $Parsed.DraftModelFileSizeGiB
    DraftActualContext = $Parsed.DraftActualContext
}

if ($env:LLAMA_MTP_DIAG -in @('wall', 'sync')) {
    try {
        & (Join-Path $PSScriptRoot 'Summarize-MtpDiagnostics.ps1') -RunDirectory $RunDirectory
        $Result.DiagnosticStatus = 'Complete'
    } catch {
        $Result.DiagnosticStatus = 'Incomplete'
        $Result.DiagnosticError = $_.Exception.Message
        if ($Status -eq 'OK') {
            $Status = 'DIAGNOSTIC_INCOMPLETE'
            $Result.Status = $Status
            $Summary.Status = $Status
        }
        Write-Warning $_.Exception.Message
    }
    $Result.Files.MtpDiagnostics = Join-Path $RunDirectory 'mtp-diagnostics.json'
    Write-Evox2Json -InputObject $Result -Path $ResultPath -Depth 24
}

$Summary | Export-Csv -LiteralPath $SummaryPath -NoTypeInformation -Encoding UTF8

Write-Host ''
Write-Host '================ Result ================'
$Summary | Format-List | Out-Host
Write-Host "conditions.json : $ConditionsPath"
Write-Host "result.json     : $ResultPath"
Write-Host "summary.csv     : $SummaryPath"
Write-Host "output.log      : $OutputPath"
if (Test-Path -LiteralPath $NormalizedStdOutPath -PathType Leaf) {
    Write-Host "stdout.norm.log : $NormalizedStdOutPath"
    Write-Host "output SHA256   : $OutputFingerprintSha256"
}
if ($ResourceMonitor) {
    Write-Host "resources.csv   : $ResourcePath"
}
if ($adlxSampleCount -gt 0) {
    Write-Host "gpu-metrics.csv : $GpuMetricsPath"
}
Write-Host "PModeStart      : $($PModeAtStart.Mode) [$($PModeAtStart.Transport)]"
Write-Host "PModeFinish     : $($PModeAtFinish.Mode) [$($PModeAtFinish.Transport)]"
if ($null -ne $AdlxPModeConsistency.AverageGpuPowerW) {
    Write-Host "ADLXPowerClass  : $($AdlxPModeConsistency.PowerClass) ($($AdlxPModeConsistency.AverageGpuPowerW) W)"
} else {
    Write-Host "ADLXPowerClass  : $($AdlxPModeConsistency.PowerClass)"
}
Write-Host '========================================'
Write-Host ''

if (Test-Path -LiteralPath $StdOutPath -PathType Leaf) {
    $stdoutText = [IO.File]::ReadAllText($StdOutPath, $Utf8NoBom)
    if (-not [string]::IsNullOrWhiteSpace($stdoutText)) {
        Write-Host '================ Model stdout ================'
        [Console]::WriteLine($stdoutText)
        Write-Host '================================================'
    }
}

if ($BackgroundActivity.Status -in @('CpuUnavailable', 'PartialCoverage', 'ProbeError')) {
    Write-Warning "Background CPU monitoring is incomplete ($($BackgroundActivity.Status); comparable $($BackgroundActivity.CpuKnownCount)/$($BackgroundActivity.CpuComparedCount)). Do not treat PossibleNoise=False/blank as a confirmed quiet run."
}
if ($BackgroundActivity.PossibleNoise) {
    Write-Warning "Possible benchmark interference by background processes: $($BackgroundActivity.BusyNames -join ', ') (average CPU share $($BackgroundActivity.CpuPercentOfSystem)%); run results remain recorded without filtering."
}
if ($AdlxMonitorRequested -and $adlxSampleCount -eq 0) {
    Write-Warning 'ADLX monitoring was requested, but gpu-metrics.csv contains no samples.'
}
if (-not [string]::IsNullOrWhiteSpace($adlxMonitorStartError)) {
    Write-Warning "ADLX telemetry: $adlxMonitorStartError"
}
foreach ($warning in $PModeWarnings) {
    Write-Warning "P-MODE consistency: $warning"
}

if (-not $AllocationOnly -and -not $EnoughInput) {
    Write-Warning 'Input did not fill 80% of the requested context. Treat this as a shorter-input result.'
}

if ($Status -ne 'OK') {
    if (Test-Path -LiteralPath $StdErrPath -PathType Leaf) {
        Write-Host 'Last stderr lines:'
        Get-Content -LiteralPath $StdErrPath -Tail 40 | ForEach-Object {
            Write-Host $_
        }
    }

    if (-not $NoThrowOnFailure) {
        $exitDisplay = if ($null -eq $ExitCode) { 'unavailable' } else { "$ExitCode" }
        throw "Run did not complete as requested: $Status (exit $exitDisplay, source $ExitCodeSource)"
    }
}

return $Summary
