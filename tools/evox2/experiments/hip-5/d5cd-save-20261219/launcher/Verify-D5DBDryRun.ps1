#requires -Version 5.1
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$root = $PSScriptRoot
$launch = Join-Path $root 'Invoke-D5DBAttended.ps1'
$cases = (Get-Content -LiteralPath "$root\ATTENDED-RUNS.json" -Raw | ConvertFrom-Json).PSObject.Properties.Name
$files = @(Get-ChildItem -LiteralPath $root -File | Where-Object Extension -In '.ps1','.json','.txt')
$sha = @(Get-FileHash -LiteralPath $files.FullName -Algorithm SHA256 | ForEach-Object {
    [ordered]@{ file = Split-Path -Leaf $_.Path; sha256 = $_.Hash.ToLowerInvariant() }
})
$syntax = @(foreach ($file in ($files | Where-Object Extension -eq '.ps1')) {
    $tokens = $null
    $errors = $null
    $null = [System.Management.Automation.Language.Parser]::ParseFile($file.FullName, [ref]$tokens, [ref]$errors)
    $bytes = [IO.File]::ReadAllBytes($file.FullName)
    [ordered]@{
        file = $file.Name
        errors = @($errors | ForEach-Object Message)
        utf8_bom = $bytes[0] -eq 239 -and $bytes[1] -eq 187 -and $bytes[2] -eq 191
        reserved_input = @($tokens | Where-Object { $_ -is [System.Management.Automation.Language.VariableToken] -and $_.VariablePath.UserPath -eq 'input' }).Count
    }
})
if ($syntax | Where-Object { $_.errors.Count -or !$_.utf8_bom -or $_.reserved_input }) { throw 'PowerShell static checks failed' }
$plans = @($cases | ForEach-Object { & $launch -Mode Plan -Case $_ | ConvertFrom-Json })
$static = & "$root\Test-D5DBAttendedInputs.ps1" -StaticOnly | ConvertFrom-Json
[ordered]@{
    utc = [DateTime]::UtcNow.ToString('o')
    powershell = $PSVersionTable.PSVersion.ToString()
    hashes = $sha
    syntax = $syntax
    plans = $plans
    static = $static
} | ConvertTo-Json -Depth 12
