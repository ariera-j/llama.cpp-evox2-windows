#requires -Version 5.1
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$reader = 'C:\llama-build\automation\d53r6c\dxgi.ps1'
if ((Get-FileHash -LiteralPath $reader -Algorithm SHA256).Hash -ine 'dbd4e7eff12c804cc4e8059068d5d82a460c968dc7085e813a7b142ba60ec415') {
    throw 'DXGI enumeration reader pin mismatch'
}
$adapters = @(& $reader)
$hardware = @($adapters | Where-Object { ($_.flags -band 3) -eq 0 -and $_.vendor_id -ne 0x1414 })
if ($hardware.Count -ne 1 -or $hardware[0].vendor_id -ne 0x1002 -or
    $hardware[0].device_id -ne 0x1586 -or $hardware[0].description -notmatch 'Radeon.*8060S') {
    throw 'DXGI hardware adapter ambiguous or mismatched'
}
[Console]::WriteLine((ConvertTo-Json -Compress -Depth 5 -InputObject @{adapter=$hardware[0]; count=$adapters.Count}))
