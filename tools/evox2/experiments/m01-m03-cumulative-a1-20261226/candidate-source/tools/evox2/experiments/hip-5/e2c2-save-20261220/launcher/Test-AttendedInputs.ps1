#requires -Version 5.1
param(
    [Parameter(Mandatory=$true)][string]$Case,
    [ValidatePattern('^luid_0x[0-9a-f]{8}_0x[0-9a-f]{8}$')][string]$TargetLuid,
    [switch]$StaticOnly
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
function Assert-Hash([string]$Path,[string]$Expected) {
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Expected) { throw "SHA256 mismatch: $Path" }
}
function Assert-Files($Rows) {
    foreach ($row in $Rows) {
        $file = Get-Item -LiteralPath $row.Path
        if ($file.PSIsContainer -or ($file.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $file.Length -ne [long]$row.Bytes) {
            throw "Identity mismatch: $($row.Path)"
        }
        Assert-Hash $row.Path $row.SHA256
    }
}
Assert-Hash "$PSScriptRoot\ATTENDED-RUNS.json" 'ccd099337e5a30f1083b013bb72b5ae21bef2a8037dc9ccce8e3689c43a16857'
Assert-Hash "$PSScriptRoot\RUNTIME-PINS.json" '9e639545cfeac878e38cbdf93ea2666157c4efe57f760c09b294a8f0255c6804'
Assert-Hash "$PSScriptRoot\FIXED-INPUTS.json" '557c9e368905cf76a586ef0aa0d76361763ab1261903dc2efd93a1852888f632'
Assert-Hash "$PSScriptRoot\TOOL-PINS.json" '116b81b4ba1da50b0e09b40abd397343c22c24964b64e974fde4949f03babf90'
$cases = Get-Content -LiteralPath "$PSScriptRoot\ATTENDED-RUNS.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$entry = $cases.PSObject.Properties[$Case]
if (!$entry) { throw "Unknown case: $Case" }
$cell = $entry.Value
if ($cell.preparation_status -ne 'READY') { throw "HOLD: $($cell.hold_reason)" }
$pins = Get-Content -LiteralPath "$PSScriptRoot\RUNTIME-PINS.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$inputs = Get-Content -LiteralPath "$PSScriptRoot\FIXED-INPUTS.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$toolPins = Get-Content -LiteralPath "$PSScriptRoot\TOOL-PINS.json" -Raw -Encoding UTF8 | ConvertFrom-Json
if ($PSScriptRoot -cne 'C:\llama-build\automation\cum-a1-1226\launcher') { throw 'A1 wrong stage' }
Assert-Files $toolPins
$runtime = Split-Path -Parent $cell.executable
$selected = $pins.runtimes.PSObject.Properties[$cell.backend].Value
$inventory = @(Get-ChildItem -LiteralPath $runtime -Recurse)
if (@($inventory | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }).Count -ne 0 -or
    @($inventory | Where-Object { !$_.PSIsContainer }).Count -ne $selected.Count) {
    throw 'Runtime file count or reparse point mismatch.'
}
Assert-Files $selected
Assert-Files $pins.external
$manifest = Get-Content -LiteralPath "$runtime\evox2-build.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$commit = '4a71c0f10c0c5eb44caac1bdd2b9c876bd7eee32'
if ($manifest.Source.Commit -cne $commit -or $manifest.Source.Dirty -or $manifest.BuildIdentity.Status -cne 'Verified') {
    throw 'Candidate build manifest identity mismatch.'
}
foreach ($dep in $manifest.RuntimeDependencies.External) {
    if ($dep.ObservedPath -and $dep.Sha256) { Assert-Hash $dep.ObservedPath $dep.Sha256 }
}
$argv = @($cell.arguments)
$checkedModels = @()
foreach ($flag in '-m','-md') {
    $idx = [Array]::IndexOf($argv,$flag)
    if ($idx -lt 0) { continue }
    $path = $argv[$idx+1]
    $model = @($inputs.models | Where-Object Path -eq $path)
    if ($model.Count -ne 1) { throw "Model pin missing: $path" }
    $item = Get-Item -LiteralPath $path
    if ($item.Length -ne [long]$model[0].Bytes -or $item.LastWriteTimeUtc.ToString('o') -ne $model[0].LastWriteTimeUtc -or
        ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw "Model identity mismatch: $path" }
    $checkedModels += $model[0]
}
$fileIndex = [Array]::IndexOf($argv,'-f')
if ($fileIndex -lt 0) { throw 'Missing fixed input argument.' }
$filePin = $inputs.inputs.PSObject.Properties[$argv[$fileIndex+1]]
if (!$filePin) { throw 'Missing fixed input pin.' }
Assert-Files @($filePin.Value)
$checked = [ordered]@{ utc=[DateTime]::UtcNow.ToString('o'); case=$Case; candidate=$commit
    build_manifest_sha256=(Get-FileHash -LiteralPath "$runtime\evox2-build.json").Hash
    runtime_hashes_ok=$selected.Count; external_hashes_ok=$pins.external.Count; tool_hashes_ok=$toolPins.Count
    models=$checkedModels; fixed_input=$filePin.Value }
if ($StaticOnly) {
    $checked | ConvertTo-Json -Depth 7
    return
}
if (!$TargetLuid) { throw 'Select the current Radeon LUID.' }
$automation = 'C:\llama-build\automation'
$tools = Join-Path (Split-Path -Parent $PSScriptRoot) 'tools\evox2'
Import-Module "$tools\benchmark\safety\Evox2.SafetyGuard.psm1"
Initialize-Evox2LocalSafetyType
Import-Module "$tools\lib\Evox2.Common.psm1"
$mapRaw = & "$automation\wddm-id-b3-r1\wddm-adapter-address.exe" $TargetLuid
if ($LASTEXITCODE) { throw 'WDDM-to-PCI lookup failed.' }
$pci = $mapRaw | ConvertFrom-Json
if ($pci.bus -ne 197 -or $pci.device -ne 0 -or $pci.function -ne 0) { throw 'Selected LUID does not match Radeon PCI 197:0:0.' }
$mem = [Evox2LocalSafetyChild]::ReadMemory()
$video = @(Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}' -ErrorAction SilentlyContinue |
    Where-Object PSChildName -Match '^[0-9]{4}$' | ForEach-Object { Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue } |
    Where-Object DriverDesc -Like '*8060S*')
if ($video.Count -ne 1 -or $video[0].'HardwareInformation.qwMemorySize' -ne 96GB -or $video[0].DriverVersion -ne '32.0.32029.2010') {
    throw 'UMA or Radeon driver differs from the fixed qualification.'
}
($checked + [ordered]@{
    boot=Get-Evox2LiveBootIdentity
    ram_available_gib=$mem.ullAvailPhys / 1GB; commit_available_gib=$mem.ullAvailPageFile / 1GB
    pmode=Get-Evox2PModeMetadata; wddm_candidate=Get-Evox2HostWddmSnapshot -TargetLuid $TargetLuid
    pci=$pci; uma_bytes=$video[0].'HardwareInformation.qwMemorySize'; driver=$video[0].DriverVersion
    restart_pending=(Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending') -or
        (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired') -or
        [bool](Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager').PendingFileRenameOperations
    competing_processes=@(Get-Process -Name 'llama*','ninja','cmake','clang*','evox2-adlx-gpu-monitor','f1-host*',
        'TiWorker','TrustedInstaller','MoUsoCoreWorker','usoclient' -ErrorAction SilentlyContinue | Select-Object ProcessName,Id)
    system_observed=(Get-WinEvent -LogName System -MaxEvents 1).RecordId
    application_observed=(Get-WinEvent -LogName Application -MaxEvents 1).RecordId
}) | ConvertTo-Json -Depth 7
