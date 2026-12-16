#requires -Version 5.1
[CmdletBinding()]
param([string]$LogZip = '')
$ErrorActionPreference = 'Stop'
$dir = Split-Path -Parent $PSScriptRoot
Import-Module (Join-Path $dir 'Evox2.Benchmark.psm1') -Force
function Assert-True($condition, [string]$message) { if (-not $condition) { throw $message } }
function Assert-Throws([scriptblock]$action, [string]$message) {
    $threw = $false
    try { $null = & $action } catch { $threw = $true }
    Assert-True $threw $message
}

foreach ($name in 'Evox2.Benchmark.psm1','Measure-LlamaCli.ps1','Invoke-BenchmarkMatrix.ps1','Evox2.MatrixComparison.psm1') {
    $tokens = $null; $errors = $null
    $null = [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $dir $name), [ref]$tokens, [ref]$errors)
    Assert-True ($errors.Count -eq 0) "$name syntax: $errors"
}

$off = Resolve-Evox2SpeculativeMode
$legacy = Resolve-Evox2SpeculativeMode -Mtp $true -DraftModel 'draft.gguf'
$embedded = Resolve-Evox2SpeculativeMode -SpecType draft-mtp
$external = Resolve-Evox2SpeculativeMode -SpecType draft-mtp -DraftModelKey 'draft'
$dflash = Resolve-Evox2SpeculativeMode -SpecType draft-dflash2 -DraftModel 'draft.gguf'
Assert-True ($off.Type -eq 'none' -and -not $off.Enabled) 'OFF mode'
Assert-True ($legacy.Mtp -and $legacy.Source -eq 'external' -and -not $legacy.Explicit) 'Legacy mode'
Assert-True ($embedded.Mtp -and $embedded.Source -eq 'embedded') 'Embedded mode'
Assert-True ($external.Mtp -and $external.Source -eq 'external') 'External mode'
Assert-True ($dflash.Enabled -and -not $dflash.Mtp -and $dflash.Source -eq 'external') 'DFlash mode'
$expected = @('-md','draft.gguf','--spec-type','draft-mtp','--n-gpu-layers-draft','999','--spec-draft-n-max','2','--spec-draft-p-min','0','--cache-type-k-draft','f16','--cache-type-v-draft','f16')
Assert-True (((New-Evox2SpeculativeArguments -Mode $legacy -DraftModel 'draft.gguf') -join '|') -ceq ($expected -join '|')) 'Legacy arguments changed'
Assert-True (((New-Evox2SpeculativeArguments -Mode $external -DraftModel 'draft.gguf') -join '|') -ceq ($expected -join '|')) 'Explicit external arguments differ'
Assert-True (((New-Evox2SpeculativeArguments -Mode $off) -join '|') -ceq '--spec-type|none') 'OFF arguments changed'
$embeddedArgs = @(New-Evox2SpeculativeArguments -Mode $embedded)
Assert-True ($embeddedArgs -notcontains '-md' -and $embeddedArgs[1] -eq 'draft-mtp' -and @($embeddedArgs | Where-Object { $_ -eq '--spec-type' }).Count -eq 1) 'Embedded arguments'
$dflashArgs = @(New-Evox2SpeculativeArguments -Mode $dflash -DraftModel 'draft.gguf' -DraftMax 4)
Assert-True ($dflashArgs[3] -eq 'draft-dflash2' -and $dflashArgs[7] -eq '4') 'DFlash arguments'
Assert-Throws { Resolve-Evox2SpeculativeMode -Mtp $true } 'Legacy missing draft not rejected'
Assert-Throws { Resolve-Evox2SpeculativeMode -SpecType draft-dflash2 } 'DFlash missing draft not rejected'
Assert-Throws { Resolve-Evox2SpeculativeMode -Mtp $true -SpecType none } 'Contradictory mode not rejected'
Assert-Throws { Resolve-Evox2SpeculativeMode -DraftModelKey 'draft' } 'OFF with draft not rejected'
Assert-Throws { Resolve-Evox2SpeculativeMode -ExtraArgs @('--spec-type','draft-mtp') } 'ExtraArgs mode override not rejected'
Assert-Throws { Resolve-Evox2SpeculativeMode -ExtraArgs @('--spec-draft-n-max=4') } 'ExtraArgs draft max override not rejected'
Assert-Throws { Resolve-Evox2SpeculativeMode -ExtraArgs @('-md','draft.gguf') } 'ExtraArgs model override not rejected'
Assert-Throws { Resolve-Evox2SpeculativeMode -SpecType 'invalid' } 'Unknown mode not rejected'

# Minimal fixtures based on the observed b13171 log format; no local paths.
$target = @'
0.00.277.773 I print_info: file type   = Q4_K - Medium
0.00.277.784 I print_info: file size   = 33.74 GiB (5.14 BPW)
0.00.592.972 I print_info: arch                  = qwen4exp
0.18.572.142 I llama_context: n_ctx                 = 8192
'@
$embeddedLog = @'
common_speculative_init_result: creating MTP draft context against the target model 'target.gguf'
llama_context: n_ctx = 8192
spec common_specu: adding speculative implementation 'draft-mtp'
srv load_model: speculative decoding context initialized
slot print_timing: draft acceptance = 0.00000 (0 accepted / 2 generated), mean len = 1.00
'@
$draftLog = @'
common_speculative_init_result: loading draft model 'draft.gguf'
print_info: file type = BF16
print_info: file size = 3.49 GiB (16.00 BPW)
print_info: arch = qwen4exp
llama_context: n_ctx = 4096
spec common_specu: adding speculative implementation 'draft-mtp'
srv load_model: speculative decoding context initialized
slot print_timing: draft acceptance = 0.00000 (0 accepted / 2 generated), mean len = 1.00
'@
$sep = "`r`n"
# Test the Windows CRLF form even when the source file is checked out with LF.
$target = $target -replace '\r?\n', $sep
$embeddedLog = $embeddedLog -replace '\r?\n', $sep
$draftLog = $draftLog -replace '\r?\n', $sep
$p = ConvertFrom-Evox2LlamaCliResult -Text $target
Assert-True ($p.ModelFileType -eq 'Q4_K - Medium' -and $p.ModelFileSizeGiB -eq 33.74 -and $p.ActualContext -eq 8192 -and $null -eq $p.DraftModelFileType) 'OFF metadata'
Assert-True ((Get-Evox2SpeculativeEvidence $off $p).Status -eq 'NotRequested') 'OFF evidence'
$p = ConvertFrom-Evox2LlamaCliResult -Text ($target + $sep + $embeddedLog)
Assert-True ((Get-Evox2SpeculativeEvidence $embedded $p).Status -eq 'Verified' -and $null -eq $p.DraftModelFileSizeGiB) 'Embedded evidence'
Assert-True ($p.DraftGenerated -eq 2 -and $p.DraftAccepted -eq 0 -and $p.DraftAcceptance -eq 0 -and $p.DraftMeanLength -eq 1) 'Zero acceptance is valid'
Assert-True ((Get-Evox2SpeculativeEvidence $off $p).Status -eq 'Mismatch') 'Unexpected ON evidence'
$p = ConvertFrom-Evox2LlamaCliResult -Text ($target + $sep + $draftLog)
Assert-True ($p.ModelFileType -eq 'Q4_K - Medium' -and $p.ModelFileSizeGiB -eq 33.74 -and $p.ActualContext -eq 8192) 'Target overwritten'
Assert-True ($p.DraftModelFileType -eq 'BF16' -and $p.DraftModelFileSizeGiB -eq 3.49 -and $p.DraftActualContext -eq 4096) 'External metadata'
Assert-True ((Get-Evox2SpeculativeEvidence $external $p).Status -eq 'Verified') 'External evidence'
Assert-True ((Get-Evox2SpeculativeEvidence $embedded $p).Status -eq 'Mismatch') 'Source mismatch'
$q8 = $draftLog.Replace('BF16','Q8_0').Replace('3.49','1.86')
$p = ConvertFrom-Evox2LlamaCliResult -Text ($target + $sep + $q8)
Assert-True ($p.ModelFileSizeGiB -eq 33.74 -and $p.DraftModelFileSizeGiB -eq 1.86) 'Q8 metadata'
$dflashLog = $q8.Replace('draft-mtp','draft-dflash2').Replace('1.86 GiB','400.71 MiB').Replace('arch = qwen4exp','arch = dflash').Replace('2 generated','4 generated')
$p = ConvertFrom-Evox2LlamaCliResult -Text ($target + $sep + $dflashLog)
Assert-True ((Get-Evox2SpeculativeEvidence $dflash $p).Status -eq 'Verified') 'DFlash evidence fixture'
Assert-True ($p.ModelFileSizeGiB -eq 33.74 -and [math]::Abs($p.DraftModelFileSizeGiB - (400.71 / 1024.0)) -lt 1e-9 -and $p.DraftGenerated -eq 4) 'DFlash MiB conversion'
$p = ConvertFrom-Evox2LlamaCliResult -Text ($target.Replace('33.74 GiB','512.00 MiB'))
Assert-True ($p.ModelFileSizeGiB -eq 0.5 -and $null -eq $p.DraftModelFileSizeGiB) 'Target MiB conversion'
$p = ConvertFrom-Evox2LlamaCliResult -Text $embeddedLog -MetadataText $target
Assert-True ((Get-Evox2SpeculativeEvidence $embedded $p).Status -eq 'Unverified') 'Stdout must not supply evidence'
Assert-True ((Get-Evox2SpeculativeEvidence $legacy $p).Status -eq 'Unverified') 'Legacy missing evidence must be distinct'
$p = ConvertFrom-Evox2LlamaCliResult -Text 'failed before model load' -MetadataText ''
Assert-True ($null -eq $p.ActualContext -and $null -eq $p.ModelFileType) 'Empty stderr must preserve failure reporting'

if ($LogZip) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [IO.Compression.ZipFile]::OpenRead((Resolve-Path -LiteralPath $LogZip).Path)
    $seen = @{}
    try {
        foreach ($entry in $zip.Entries) {
            if ($entry.FullName -notmatch '(?:^|/)stderr\.log$') { continue }
            $reader = [IO.StreamReader]::new($entry.Open())
            try { $log = $reader.ReadToEnd() } finally { $reader.Dispose() }
            $p = ConvertFrom-Evox2LlamaCliResult -Text $log
            Assert-True ($p.ModelFileType -eq 'Q4_K - Medium' -and $p.ModelFileSizeGiB -eq 33.74 -and $p.ActualContext -eq 8192) "Target: $($entry.FullName)"
            if ($log -match 'loading draft model.*dflash-Qwen4.*-Q8_0\.gguf') {
                $name = 'dflash2'
                $mode = $dflash
                $expectedGenerated = 4
                Assert-True ($p.DraftModelArchitecture -eq 'dflash' -and $p.DraftModelFileType -eq 'Q8_0' -and [math]::Abs($p.DraftModelFileSizeGiB - (400.71 / 1024.0)) -lt 1e-9) 'DFlash2 replay'
            } elseif ($log -match 'loading draft model.*-BF16\.gguf') {
                $name = 'bf16'
                $mode = $external
                $expectedGenerated = 2
                Assert-True ($p.DraftModelFileType -eq 'BF16' -and $p.DraftModelFileSizeGiB -eq 3.49) 'BF16 replay'
            } elseif ($log -match 'loading draft model.*-Q8_0\.gguf') {
                $name = 'q8'
                $mode = $external
                $expectedGenerated = 2
                Assert-True ($p.DraftModelFileType -eq 'Q8_0' -and $p.DraftModelFileSizeGiB -eq 1.86) 'Q8 replay'
            } elseif ($p.ObservedDraftSource -eq 'embedded') {
                $name = 'embedded'
                $mode = $embedded
                $expectedGenerated = 2
                Assert-True ($null -eq $p.DraftModelFileSizeGiB) 'Embedded replay'
            } else {
                $name = 'off'
                $mode = $off
                $expectedGenerated = $null
                Assert-True ($null -eq $p.DraftModelFileSizeGiB) 'OFF replay'
            }
            $expectedEvidence = if ($mode.Enabled) { 'Verified' } else { 'NotRequested' }
            Assert-True ((Get-Evox2SpeculativeEvidence $mode $p).Status -eq $expectedEvidence) "Speculative evidence: $($entry.FullName)"
            Assert-True ($expectedGenerated -eq $p.DraftGenerated -and $(if ($mode.Enabled) { $p.DraftAccepted -eq 0 } else { $null -eq $p.DraftAccepted })) "Counters: $($entry.FullName)"
            Assert-True (-not $seen.ContainsKey($name)) "Duplicate smoke condition: $name"
            $seen[$name] = $true
        }
    } finally { $zip.Dispose() }
    foreach ($name in 'embedded','bf16','q8') { Assert-True ($seen.ContainsKey($name)) "Missing smoke condition: $name" }
    Assert-True ($seen.Count -eq 3 -or ($seen.Count -eq 5 -and $seen.ContainsKey('off') -and $seen.ContainsKey('dflash2'))) "Expected the original 3-run or new 5-run smoke ZIP, got $($seen.Count)"
    Write-Host "PASS: $($seen.Count) real log replays"
}
Write-Host 'PASS: speculative modes, legacy arguments, conflict rejection, metadata separation and evidence fixtures'
