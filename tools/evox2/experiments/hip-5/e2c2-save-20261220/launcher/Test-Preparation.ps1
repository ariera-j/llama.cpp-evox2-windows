#requires -Version 5.1
param([ValidateSet('Plan','Check')][string]$Mode='Plan')
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
foreach ($script in (Get-ChildItem -LiteralPath $PSScriptRoot -Filter '*.ps1' -File)) {
    $bytes = [IO.File]::ReadAllBytes($script.FullName)
    if ($bytes.Length -lt 3 -or $bytes[0] -ne 239 -or $bytes[1] -ne 187 -or $bytes[2] -ne 191) { throw "UTF-8 BOM required: $($script.Name)" }
    $tokens = $null
    $errors = $null
    $ast = [Management.Automation.Language.Parser]::ParseFile($script.FullName,[ref]$tokens,[ref]$errors)
    if ($errors) { throw ($errors | Out-String) }
    $reserved = $ast.FindAll({param($node) $node -is [Management.Automation.Language.VariableExpressionAst] -and $node.VariablePath.UserPath -eq ('in'+'put')},$true)
    if ($reserved.Count) { throw "Reserved variable: $($script.Name)" }
    Write-Host "AST/BOM PASS $($script.Name)"
}
$cases = Get-Content -LiteralPath "$PSScriptRoot\ATTENDED-RUNS.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$results = foreach ($entry in $cases.PSObject.Properties) {
    if ($Mode -eq 'Check' -and $entry.Value.preparation_status -ne 'READY') { continue }
    & "$PSScriptRoot\Invoke-Attended.ps1" -Mode $Mode -Case $entry.Name | ConvertFrom-Json
}
if (Test-Path -LiteralPath "$PSScriptRoot\runs") { throw 'Preparation unexpectedly found a run directory.' }
$results | ConvertTo-Json -Depth 12
