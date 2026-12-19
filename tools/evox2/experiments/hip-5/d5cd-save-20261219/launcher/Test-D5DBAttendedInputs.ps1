#requires -Version 5.1
param(
    [ValidatePattern('^luid_0x[0-9a-f]{8}_0x[0-9a-f]{8}$')][string]$TargetLuid,
    [switch]$StaticOnly
)
if (!$StaticOnly -and !$TargetLuid) { throw 'Specify -TargetLuid or -StaticOnly' }
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$automation = 'C:\llama-build\automation'
$safety = "$automation\d5c-r3b-safety-staging\tools\evox2\benchmark\safety\Evox2.SafetyGuard.psm1"
$toolRoot = "$automation\d5c1-02650fdc"
$adlx = "$automation\hip-i3c3-b3\standard\evox2-adlx-gpu-monitor.exe"
$map = "$automation\wddm-id-b3-r1\wddm-adapter-address.exe"

function Assert-Hash([string]$Path, [string]$Hash) {
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Hash) {
        throw "SHA256 mismatch for $Path"
    }
}
Assert-Hash $safety '1c8d9b80e006aa53eb650e2e4f077e290414efc974cc2b810f4a6b1d3768d9fb'
Assert-Hash $adlx '485582503bd3d351c662a2219b39960ad17b432d122efe9a4d2dc8cdeadf3d78'
Assert-Hash $map 'd6391c7bbe67d587c6737f1ea1fd2ee3ab874aeace80ec13b8a69ede100d97ad'
$head = & git.exe -C $toolRoot rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $head -ne '2e945c2fbe9b91660746067b90067bbcb87db187') { throw 'Tool revision mismatch' }
$changed = & git.exe -C $toolRoot status --porcelain -- tools/evox2
if ($LASTEXITCODE -ne 0 -or $changed) { throw 'Pinned tools have local changes' }
Assert-Hash "$PSScriptRoot\RUNTIME-MODEL-MANIFEST.json" 'c29e671f2748cf39d7c33f44c494dff06fe72bcca52dbaf9025c462778fd615e'
$manifest = Get-Content -LiteralPath "$PSScriptRoot\RUNTIME-MODEL-MANIFEST.json" -Raw | ConvertFrom-Json
foreach ($identity in $manifest.runtime, $manifest.reference_runtime) {
    $actual = & git.exe -C $identity.worktree log -1 --format='%H %T'
    if ($LASTEXITCODE -ne 0 -or $actual -ne "$($identity.commit) $($identity.tree)") {
        throw "Runtime Git identity mismatch: $($identity.worktree)"
    }
    $status = & git.exe -C $identity.worktree status --porcelain
    if ($LASTEXITCODE -ne 0 -or $status) { throw "Runtime worktree status: $($identity.worktree)" }
}
$pinsPath = "$PSScriptRoot\runtime-fixed-pins.json"
Assert-Hash $pinsPath 'f45192906b88574c75920751c4447212dccd5ea59e48626d676283678f7515e7'
$pins = Get-Content -LiteralPath $pinsPath -Raw | ConvertFrom-Json
if ($pins.candidate.Count -ne 274 -or $pins.reference.Count -ne 274 -or
    $pins.external.Count -ne 17 -or $pins.additional.Count -ne 6) {
    throw 'Runtime manifest count mismatch'
}
foreach ($file in @($pins.candidate) + @($pins.reference) + @($pins.external) + @($pins.additional)) {
    if ((Get-Item -LiteralPath $file.Path).Length -ne [long]$file.Bytes) { throw "Runtime size mismatch for $($file.Path)" }
    Assert-Hash $file.Path $file.SHA256
}
foreach ($file in $manifest.models) {
    $item = Get-Item -LiteralPath $file.Path
    if ($item.Length -ne [long]$file.Bytes -or $item.LastWriteTimeUtc.ToString('o') -ne $file.LastWriteTimeUtc) {
        throw "Model identity changed. Re-pin before use: $($file.Path)"
    }
}
foreach ($file in $manifest.inputs) {
    if ((Get-Item -LiteralPath $file.path).Length -ne [long]$file.bytes) { throw "Input size mismatch for $($file.path)" }
    Assert-Hash $file.path $file.sha256
}
$checked = [ordered]@{
    utc = [DateTime]::UtcNow.ToString('o'); tool_head = $head
    candidate = $manifest.runtime.commit; candidate_tree = $manifest.runtime.tree
    build = $manifest.runtime.build; candidate_hashes_ok = $pins.candidate.Count
    reference_hashes_ok = $pins.reference.Count; external_hashes_ok = $pins.external.Count
    additional_hashes_ok = $pins.additional.Count
    inputs_hashes_ok = @($manifest.inputs).Count
    model_size_mtime_ok = @($manifest.models).Count
}
if ($StaticOnly) {
    $checked | ConvertTo-Json -Depth 7
    return
}
Import-Module $safety
Initialize-Evox2LocalSafetyType
Import-Module "$toolRoot\tools\evox2\lib\Evox2.Common.psm1"
$mem = [Evox2LocalSafetyChild]::ReadMemory()
($checked + [ordered]@{
    boot = Get-Evox2LiveBootIdentity
    ram_available_gib = $mem.ullAvailPhys / 1GB; commit_available_gib = $mem.ullAvailPageFile / 1GB
    pmode = Get-Evox2PModeMetadata
    wddm_candidate = Get-Evox2HostWddmSnapshot -TargetLuid $TargetLuid
    restart_pending = (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending') -or
        (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired') -or
        [bool](Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager').PendingFileRenameOperations
    competing_processes = @(Get-Process -Name 'llama*','ninja','cmake','clang*','evox2-adlx-gpu-monitor' -ErrorAction SilentlyContinue | Select-Object ProcessName,Id)
    system_observed = (Get-WinEvent -LogName System -MaxEvents 1).RecordId
    application_observed = (Get-WinEvent -LogName Application -MaxEvents 1).RecordId
}) | ConvertTo-Json -Depth 7
