#requires -Version 5.1
param(
    [Parameter(Mandatory=$true)][string]$CandidateRoot
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$files = Get-ChildItem -LiteralPath $CandidateRoot -Recurse -File | Where-Object {
    $_.Extension -in '.ps1', '.psm1'
} | Sort-Object FullName
$results = New-Object System.Collections.ArrayList
$failed = 0
foreach ($file in $files) {
    $bytes = [IO.File]::ReadAllBytes($file.FullName)
    $hasBom = ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)
    $tokens = $null
    $errors = $null
    $null = [System.Management.Automation.Language.Parser]::ParseFile($file.FullName, [ref]$tokens, [ref]$errors)
    $dollarInput = @($tokens | Where-Object { $_.Kind -eq 'Variable' -and $_.VariablePath.UserPath -ieq 'input' })
    $ok = $hasBom -and ($errors.Count -eq 0) -and ($dollarInput.Count -eq 0)
    if (!$ok) { ++$failed }
    $null = $results.Add([ordered]@{
        path = $file.FullName
        bom = $hasBom
        parse_errors = @($errors | ForEach-Object { $_.Message })
        dollar_input_count = $dollarInput.Count
        ok = $ok
    })
}
[Console]::WriteLine((ConvertTo-Json -Depth 5 -Compress -InputObject ([ordered]@{
    ps_version = $PSVersionTable.PSVersion.ToString()
    checked = $results.Count
    failed = $failed
    files = $results
})))
exit $(if ($failed -eq 0) { 0 } else { 1 })
