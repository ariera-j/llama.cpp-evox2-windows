#requires -Version 5.1
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Import-Module (Join-Path $PSScriptRoot '..\standard\Evox2.Common.psm1')
$clock = [Diagnostics.Stopwatch]::StartNew()
$result = Get-Evox2PModeMetadata -DirectOnly
[Console]::WriteLine((ConvertTo-Json -Compress -InputObject @{
    elapsed_ms = $clock.ElapsedMilliseconds
    pmode = $result
}))
