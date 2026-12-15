#requires -Version 5.1
param([switch]$Deploy)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$root = 'C:\llama-build\automation\d5b2a'
$original = Join-Path $root 'Invoke-PP.ps1'
$backup = Join-Path $root 'Invoke-PP.before-D5B-2B-R1.ps1'
$candidate = Join-Path $PSScriptRoot 'Invoke-PP.ps1'
$oldHash = 'faa08a023f9b1e31e377d838de9d290f4331cec3603fbc4e305a61f1fec6b2d1'
$newHash = 'e3de84f292f561d3bff10bd5cdeeed373b3749529f9cdc522664f07eb1c8ee3c'
$childHash = '66992d7959296823d908e72320edf0d2abb652bb66636c568302537a1b9ef55d'
function Assert-Hash($Path, $Expected) {
    $actual = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash
    if ($actual -ne $Expected) { throw "SHA-256 mismatch: $Path ($actual)" }
}
Assert-Hash $original $oldHash
Assert-Hash $candidate $newHash
Assert-Hash (Join-Path $root 'Invoke-D5B.ps1') $childHash
if (Test-Path -LiteralPath $backup) { throw "Backup already exists: $backup" }
if ($PSVersionTable.PSEdition -ne 'Desktop' -or $PSVersionTable.PSVersion.Major -ne 5 -or $PSVersionTable.PSVersion.Minor -ne 1) {
    throw 'Windows PowerShell 5.1 required'
}
"PowerShell $($PSVersionTable.PSVersion)"
foreach ($path in @($original, $candidate)) {
    $tokens = $errors = $null
    $null = [System.Management.Automation.Language.Parser]::ParseFile($path, [ref]$tokens, [ref]$errors)
    if ($errors.Count -ne 0) { throw ($errors -join "`n") }
    $bytes = [IO.File]::ReadAllBytes($path)
    if ([BitConverter]::ToString($bytes, 0, 3) -ne 'EF-BB-BF') { throw "Missing UTF-8 BOM: $path" }
    "Parser and UTF-8 BOM PASS: $path"
}

$stub = Join-Path $PSScriptRoot 'Invoke-D5B.ps1'
if (Test-Path -LiteralPath $stub) { throw "Unexpected file: $stub" }
try {
    @'
param([Parameter(Mandatory=$true)][string]$Action,
      [Parameter(Mandatory=$true)][long]$SystemBefore,
      [Parameter(Mandatory=$true)][long]$ApplicationBefore)
Write-Output "$Action/$SystemBefore/$ApplicationBefore"
exit 42
'@ | Set-Content -LiteralPath $stub -Encoding UTF8
    & {
        function Get-FileHash($Path) {
            switch -Wildcard ($Path) {
                '*\w71\*\evox2-build.json' { @{Hash='4a49cd084d77d445579cb55ce0fa5973336742abc08e41b2743be9b14e0c0836'} }
                '*\w72\*\evox2-build.json' { @{Hash='6492837d2fbc6c95e5599a2c855b1db57d1c1c0c2e33a3f4d8af46e1ef3879e6'} }
                '*\nlp-survey-ch3-d3-b1.txt' { @{Hash='1709ebfd6f2e005d94af03fe7029e8d4d87f66ba1a22a226d9f63da6a003b601'} }
                default { throw "Unexpected hash path: $Path" }
            }
        }
        function Get-Item($Path) {
            if ($Path -notlike '*.gguf') { throw "Unexpected file path: $Path" }
            @{Length=93484237760}
        }
        function Test-Path($Path) {
            if ($Path -ne 'Env:GGML_CUDA_ENABLE_UNIFIED_MEMORY') { throw "Unexpected test path: $Path" }
            $false
        }
        foreach ($variant in 'Old','Fixed') {
            foreach ($case in @(
                @{ Args=@{}; Expected='Preflight/76073/50772' }
                @{ Args=@{SystemBefore=76074;ApplicationBefore=50776}; Expected='Preflight/76074/50776' }
            )) {
                $forwarded = $case.Args
                $received = @()
                $hold = $false
                try {
                    & $candidate -Variant $variant -NumericAndSafetyApproved @forwarded |
                        ForEach-Object { $received += $_ }
                } catch {
                    if ($_.Exception.Message -ne 'Preflight HOLD') { throw }
                    $hold = $true
                }
                if (!$hold -or $LASTEXITCODE -ne 42 -or ($received -join ',') -cne $case.Expected) {
                    throw "Preflight stub mismatch: $variant expected $($case.Expected), got $received"
                }
                "$variant -> $received (stub exit 42, Preflight HOLD) PASS"
            }
        }
    }
} finally {
    Remove-Item -LiteralPath $stub
}

$audits = @{}
Get-ChildItem (Join-Path $root 'runs') -Directory | Sort-Object Name | ForEach-Object {
    $audit = Get-Content -LiteralPath (Join-Path $_.FullName 'f1-official-audit.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $audits[$audit.run_id] = $audit
    "$($audit.run_id) numeric=$($audit.numeric_verdict) safety=$($audit.safety_audit_verdict) DLL=$($audit.additional_dll_review_status)"
}
'weights','activation','ids','output','max_bound_fraction','stage2_rms','max_abs','cosine','p99_rel','finite_checked','compared','mismatch','nonfinite','sentinel_mismatch','sentinel_checked','dispatch','exit_code' | ForEach-Object {
    if ($audits['f1-tail-001'].numeric.$_ -cne $audits['f1-tail-002'].numeric.$_) { throw "Tail numeric mismatch: $_" }
}
"Tail output hash $($audits['f1-tail-002'].numeric.output), numeric fields match"

if ($Deploy) {
    Assert-Hash $original $oldHash
    [IO.File]::Replace($candidate, $original, $backup)
    Assert-Hash $backup $oldHash
    Assert-Hash $original $newHash
    Assert-Hash (Join-Path $root 'Invoke-D5B.ps1') $childHash
    "Deployed $original SHA256=$newHash"
    "Backup $backup SHA256=$oldHash"
}
