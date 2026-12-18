#requires -Version 5.1
param([string]$TargetLuid = 'luid_0x00000000_0x0000d618')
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
$manifest = Get-Content -LiteralPath "$PSScriptRoot\RUNTIME-MODEL-MANIFEST.json" -Raw | ConvertFrom-Json
$w72head = & git.exe -C "$automation\w72" rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $w72head -ne $manifest.runtime.commit) { throw 'w72 revision mismatch' }
$tree = & git.exe -C "$automation\w72" log -1 --format=%T
if ($LASTEXITCODE -ne 0 -or $tree -ne $manifest.runtime.tree) { throw 'w72 tree mismatch' }
$pinsPath = "$PSScriptRoot\runtime-fixed-pins.json"
Assert-Hash $pinsPath '973efc17ff691e932525d9dde1a8183112c7e1304c3bbb75e34fa3afb8a38b1c'
$pins = Get-Content -LiteralPath $pinsPath -Raw | ConvertFrom-Json
if ($pins.runtime.Count -ne 274 -or $pins.external.Count -ne 17 -or $pins.additional.Count -ne 6) { throw 'Runtime manifest count mismatch' }
foreach ($file in @($pins.runtime) + @($pins.external) + @($pins.additional)) {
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
Import-Module $safety
Initialize-Evox2LocalSafetyType
Import-Module "$toolRoot\tools\evox2\lib\Evox2.Common.psm1"
$mem = [Evox2LocalSafetyChild]::ReadMemory()
[ordered]@{
    utc = [DateTime]::UtcNow.ToString('o'); tool_head = $head; w72_head = $w72head; w72_tree = $tree
    build = 12708; runtime_hashes_ok = 274; external_hashes_ok = 17; additional_hashes_ok = 6
    inputs_hashes_ok = 2; model_size_mtime_ok = 2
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
} | ConvertTo-Json -Depth 7
