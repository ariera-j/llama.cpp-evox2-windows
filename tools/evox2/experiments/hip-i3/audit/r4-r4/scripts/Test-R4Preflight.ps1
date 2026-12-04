#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$CandidatePath,
    [Parameter(Mandatory = $true)][string]$EvidencePath
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)

if ($PSVersionTable.PSEdition -ne 'Desktop' -or
        $PSVersionTable.PSVersion.Major -ne 5 -or $PSVersionTable.PSVersion.Minor -ne 1 -or
        -not [Environment]::Is64BitProcess) {
    throw 'Windows PowerShell 5.1 (64-bit Desktop) is required.'
}

function Get-AclSummary([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) {
        return [ordered]@{ path = $Path; exists = $false }
    }
    $item = Get-Item -LiteralPath $Path -Force
    $reparse = [bool]($item.Attributes -band [IO.FileAttributes]::ReparsePoint)
    $acl = Get-Acl -LiteralPath $Path
    $sddl = $acl.GetSecurityDescriptorSddlForm([Security.AccessControl.AccessControlSections]'Access,Owner,Group')
    $h = [Security.Cryptography.SHA256]::Create()
    try {
        $sddlSha = ([BitConverter]::ToString($h.ComputeHash([Text.Encoding]::UTF8.GetBytes($sddl)))).Replace('-', '').ToLowerInvariant()
    } finally { $h.Dispose() }
    return [ordered]@{
        path = $Path
        exists = $true
        reparse_point = $reparse
        owner = $acl.Owner
        sddl_sha256 = $sddlSha
    }
}

$file = Get-Item -LiteralPath $CandidatePath
$candSha = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
if ($file.Length -ne 3627 -or $candSha -ne 'ab3d631662b02fe8e4e4f90d7382b446a0d3a365e01c138fe5e0505d8dbee9d6') {
    throw "Unexpected Read-ResumeBoot.ps1: len=$($file.Length) sha=$candSha"
}

$tokens = $parseErrors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($file.FullName, [ref]$tokens, [ref]$parseErrors)
$errorDetails = @(foreach ($pe in $parseErrors) {
    [ordered]@{ error_id = $pe.ErrorId; message = $pe.Message; line = $pe.Extent.StartLineNumber; col = $pe.Extent.StartColumnNumber }
})

$topFuncs = @($ast.FindAll({
    param($n)
    $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and
    $n.Parent -is [System.Management.Automation.Language.NamedBlockAst] -and
    $n.Parent.Parent -is [System.Management.Automation.Language.ScriptBlockAst] -and
    $null -eq $n.Parent.Parent.Parent
}, $false) | ForEach-Object { $_.Name })

$addTypeCommands = $ast.FindAll({
    param($n)
    $n -is [System.Management.Automation.Language.CommandAst] -and $n.GetCommandName() -eq 'Add-Type'
}, $true)
$hereStrings = @(foreach ($command in $addTypeCommands) {
    $elements = $command.CommandElements
    for ($i = 1; $i -lt $elements.Count; $i++) {
        $parameter = $elements[$i]
        if ($parameter -isnot [System.Management.Automation.Language.CommandParameterAst] -or
                $parameter.ParameterName -ne 'TypeDefinition') { continue }
        $argument = $parameter.Argument
        if ($null -eq $argument -and $i + 1 -lt $elements.Count) { $argument = $elements[$i + 1] }
        if ($argument -is [System.Management.Automation.Language.StringConstantExpressionAst] -and
                $argument.StringConstantType -eq [System.Management.Automation.Language.StringConstantType]::SingleQuotedHereString) {
            $argument.Value
        }
    }
})

$addTypeCompiled = $false
$getTickFound = $false
if ($errorDetails.Count -eq 0 -and $hereStrings.Count -eq 1) {
    $addedTypes = Add-Type -TypeDefinition $hereStrings[0] -PassThru -ErrorAction Stop
    $tickType = $addedTypes | Where-Object { $_.FullName -eq 'Evox2.R4Tick' }
    $addTypeCompiled = $null -ne $tickType
    $getTickFound = $addTypeCompiled -and $null -ne $tickType.GetMethod('GetTickCount64')
}

. $file.FullName
$cmdBoot = Get-Command -Name 'Get-R4BootSample' -CommandType Function -ErrorAction Stop
$cmdTrans = Get-Command -Name 'Get-R4TransitionInputs' -CommandType Function -ErrorAction Stop

$bootSample = Get-R4BootSample
$transInputs = Get-R4TransitionInputs $bootSample

$providerObj = $null
try {
    $prov = Get-WinEvent -ListProvider 'Microsoft-Windows-Kernel-Boot'
    $providerObj = [ordered]@{
        name = $prov.Name
        guid = $prov.Id.ToString()
        message_file = $prov.MessageFilePath
        events = @($prov.Events | Select-Object Id, Version, Template, Description)
    }
} catch {
    $providerObj = [ordered]@{ error = $_.Exception.Message }
}

$psExePath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$psExeItem = Get-Item -LiteralPath $psExePath
$psExeSha = (Get-FileHash -LiteralPath $psExePath -Algorithm SHA256).Hash.ToLowerInvariant()

$aclTargets = @(
    'C:\llama-build\automation\evox2-r4-audit',
    'C:\llama-build\automation',
    'C:\llama-build\_logs\codex',
    'C:\llama-build\automation\hip-i3c3',
    'C:\llama-build\_logs\codex\hip-i3c3',
    'C:\llama-build\automation\hip-i3c3-b3',
    'C:\llama-build\automation\llama.cpp-evox2-windows',
    'C:\llama-build\automation\llama.cpp-evox2-windows\.git',
    $psExePath
)
$aclSummaries = @(foreach ($t in $aclTargets) { Get-AclSummary $t })

$record = [ordered]@{
    schema = 1
    ps_version = $PSVersionTable.PSVersion.ToString()
    sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    session_id = [Diagnostics.Process]::GetCurrentProcess().SessionId
    candidate_sha256 = $candSha
    candidate_bytes = $file.Length
    parse_error_count = $errorDetails.Count
    parse_errors = $errorDetails
    top_level_functions = $topFuncs
    here_string_count = $hereStrings.Count
    add_type_compiled = $addTypeCompiled
    get_tick_count64_found = $getTickFound
    dot_source_commands = @($cmdBoot.Name, $cmdTrans.Name)
    boot_sample = $bootSample
    transition_inputs = $transInputs
    kernel_boot_provider = $providerObj
    powershell_exe = [ordered]@{
        path = $psExePath
        bytes = $psExeItem.Length
        sha256 = $psExeSha
    }
    path_acls = $aclSummaries
}

$enc = [Text.UTF8Encoding]::new($false)
$bytes = $enc.GetBytes((ConvertTo-Json -InputObject $record -Depth 7 -Compress) + "`n")
$stream = [IO.File]::Open($EvidencePath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
try {
    $stream.Write($bytes, 0, $bytes.Length)
    $stream.Flush($true)
} finally {
    $stream.Dispose()
}
if ($errorDetails.Count -gt 0 -or $hereStrings.Count -ne 1 -or -not $addTypeCompiled -or -not $getTickFound) { exit 1 }
exit 0
