#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidatePattern('\A[0-9a-f]{32}\z')][string]$RunId,
    [Parameter(Mandatory)][ValidatePattern('\A[0-9a-f]{64}\z')][string]$ApprovalSha
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)

$bundle = 'C:\llama-build\automation\evox2-r4-audit'
$stage = 'C:\llama-build\automation\hip-i3c3-b3'
$deployed = 'C:\llama-build\automation\hip-i3c3'
$repo = 'C:\llama-build\automation\llama.cpp-evox2-windows'
$logRoot = 'C:\llama-build\_logs\codex'
$python = 'C:\Python314\python.exe'
$pythonDll = 'C:\Python314\python314.dll'
$powerShell = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$source = @{
    main = '93bab31cbd31f6338a5c9cbf1b90cad11776b557'
    hip2 = '04962bb45a0a933245404ae76311e7e4ee11e67d'
    base = 'ce6ce3646d7da98b028447b8f42697c78f26f897'
    product = 'a650d641ee99198543697e1e3913c593059721f7'
}

function Get-R4Path([string]$Path) {
    if ($Path -notmatch '\AC:\\[^:]+\z' -or [IO.Path]::GetFullPath($Path) -ine $Path -or
        $Path -match '(?i)\\models(?:\\|$)|\.(?:gguf|safetensors)$|~[0-9]|[. ](?:\\|$)') { throw 'Unapproved path form.' }
    $item = Get-Item -LiteralPath $Path -Force
    $ancestor = $item
    while ($null -ne $ancestor) {
        if ($ancestor.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Reparse point.' }
        $ancestor = if ($ancestor -is [IO.FileInfo]) { $ancestor.Directory } else { $ancestor.Parent }
    }
    $item
}

function Assert-R4Pin([string]$Path, [string]$Expected) {
    $item = Get-R4Path $Path
    if ($item -isnot [IO.FileInfo] -or $Expected -cnotmatch '\A[0-9a-f]{64}\z' -or
        (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ine $Expected) { throw 'File pin differs.' }
}

function Get-R4AclDigest([string]$Path) {
    $null = Get-R4Path $Path
    $acl = Get-Acl -LiteralPath $Path
    $sddl = $acl.GetSecurityDescriptorSddlForm([Security.AccessControl.AccessControlSections]'Access,Owner,Group')
    $hash = [Security.Cryptography.SHA256]::Create()
    try {
        ([BitConverter]::ToString($hash.ComputeHash([Text.Encoding]::UTF8.GetBytes($sddl)))).Replace('-', '').ToLowerInvariant()
    } finally { $hash.Dispose() }
}

function Invoke-R4Git([string]$Tree, [string[]]$Arguments) {
    $output = & $git --no-optional-locks --no-pager -c core.fsmonitor=false -c core.untrackedCache=false -C $Tree @Arguments
    if ($LASTEXITCODE -ne 0) { throw 'Git read failed.' }
    $output
}

function Save-R4Text([string]$Name, [string]$Text) {
    $data = [Text.UTF8Encoding]::new($false, $true).GetBytes($Text + [char]10)
    $stream = [IO.File]::Open((Join-Path $out $Name), [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try {
        $stream.Write($data, 0, $data.Length)
        $stream.Flush($true)
    } finally { $stream.Dispose() }
}

$step = 'entry'
try {
    if ($PSScriptRoot -ine $bundle -or -not [Environment]::Is64BitProcess -or
        $PSVersionTable.PSVersion.Major -ne 5 -or $PSVersionTable.PSVersion.Minor -ne 1 -or
        [Diagnostics.Process]::GetCurrentProcess().MainModule.FileName -ine $powerShell) {
        throw 'Unexpected PowerShell entry.'
    }
    $approvalFile = Join-Path $bundle ("resume-" + $RunId + ".json")
    Assert-R4Pin $approvalFile $ApprovalSha
    $approval = Get-Content -LiteralPath $approvalFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $session = [Diagnostics.Process]::GetCurrentProcess().SessionId
    $now = [DateTime]::UtcNow.ToFileTimeUtc()
    if ($approval.profile -cne 'R4_POSTSTAGE' -or $approval.schema -ne 1 -or $approval.run_id -cne $RunId -or
        $sid -cne 'S-1-5-21-2646714695-1461090815-2049974805-1003' -or $session -ne 0 -or
        $approval.sid -cne $sid -or $approval.session -ne $session -or
        $approval.not_before_filetime -cnotmatch '\A[0-9]{18}\z' -or $approval.expires_filetime -cnotmatch '\A[0-9]{18}\z' -or
        [int64]$approval.not_before_filetime -gt $now -or $now -ge [int64]$approval.expires_filetime) {
        throw 'Current poststage approval required.'
    }
    $step = 'deployed-pins-and-acl'
    $git = [string]$approval.git_path
    $releasePinPath = Join-Path $bundle 'release-pins.tsv'
    Assert-R4Pin $releasePinPath $approval.release_pins_sha256
    $pins = @(Import-Csv -Delimiter ([char]9) -LiteralPath $releasePinPath)
    foreach ($entry in $pins) {
        Assert-R4Pin $entry.path $entry.sha256
        if ((Get-Item -LiteralPath $entry.path).Length -ne [int64]$entry.bytes) { throw 'File size differs.' }
    }
    foreach ($entry in $approval.file_pins.PSObject.Properties) {
        Assert-R4Pin $entry.Name $entry.Value
    }
    $monitor = Join-Path $stage 'standard\Monitor-LlamaProcess.ps1'
    $binding = Join-Path $stage 'standard\adapter-binding.json'
    foreach ($path in @($python, $pythonDll, $powerShell, $git, $monitor, $binding)) {
        if ($null -eq $approval.file_pins.PSObject.Properties[$path]) { throw 'Required runtime pin absent.' }
    }
    if ($approval.file_pins.$monitor -cnotin @(
        '5f43c1c1c29bd8bba5b1fff5888d2192d371eed56dcbe80ab085560df35a79c1',
        '1a1fc4e4782677529d6f8c7ad68b20b1945de5d5e57db7a6a4fb454968490692')) { throw 'Monitor revision differs.' }
    $legacyLogs = Join-Path $logRoot 'hip-i3c3'
    foreach ($path in @($bundle, $stage, $deployed, $legacyLogs, $repo, $logRoot)) {
        if ((Get-R4Path $path) -isnot [IO.DirectoryInfo] -or
            $null -eq $approval.acl_sha.PSObject.Properties[$path]) { throw 'Deployed directory baseline absent.' }
    }
    foreach ($entry in $approval.acl_sha.PSObject.Properties) {
        if ((Get-R4AclDigest $entry.Name) -cne $entry.Value) { throw 'ACL or owner digest differs.' }
    }
    $step = 'fixed-ref-and-worktree'
    if (@(Get-ChildItem Env: | Where-Object Name -like 'GIT_*').Count) { throw 'Git environment override.' }
    $origin = @(Invoke-R4Git $repo @('rev-parse', '--verify', 'refs/remotes/origin/main'))
    if ($origin.Count -ne 1 -or $origin[0] -cne $source.main) { throw 'Fixed origin/main differs.' }
    foreach ($sha in $source.Values) {
        $kind = @(Invoke-R4Git $repo @('cat-file', '-t', $sha))
        if ($kind.Count -ne 1 -or $kind[0] -cne 'commit') { throw 'Fixed Git object unavailable.' }
    }
    $registered = @(Invoke-R4Git $repo @('worktree', 'list', '--porcelain') | Where-Object { $_.StartsWith('worktree ') } |
        ForEach-Object { $_.Substring(9).Replace('/', '\') })
    $trees = @($approval.worktrees.PSObject.Properties)
    if ($registered.Count -ne $trees.Count -or $repo -notin $registered -or
        @($registered | Sort-Object -Unique).Count -ne $registered.Count) { throw 'Worktree roster differs.' }
    foreach ($tree in $trees) {
        if ($tree.Name -notin $registered -or $null -eq $approval.acl_sha.PSObject.Properties[$tree.Name] -or
            $null -eq $approval.acl_sha.PSObject.Properties[(Join-Path $tree.Name '.git')]) { throw 'Worktree baseline absent.' }
        $head = @(Invoke-R4Git $tree.Name @('rev-parse', '--verify', 'HEAD'))
        $dirty = @(Invoke-R4Git $tree.Name @('status', '--porcelain=v1', '--untracked-files=all', '--ignore-submodules=none'))
        if ($head.Count -ne 1 -or $head[0] -cne $tree.Value -or $dirty.Count) { throw 'Worktree state differs.' }
    }

    $step = 'raw-output'
    $out = Join-Path $logRoot ("r4-pre-" + $RunId)
    $null = New-Item -ItemType Directory -Path $out -ErrorAction Stop
    $null = Get-R4Path $out
    . (Join-Path $bundle 'Read-ResumeBoot.ps1')
    $bootBefore = Get-R4BootSample
    Save-R4Text 'boot-before.json' ($bootBefore | ConvertTo-Json -Depth 5 -Compress)

    $step = 'fixed-c0-role'
    $hostRows = @(& (Join-Path $bundle 'Get-HipI3PreAudit.ps1') -SupervisorId $PID -RunId $RunId -AuditRole c0)
    if ($hostRows.Count -ne 1) { throw 'Fixed snapshot output differs.' }
    Save-R4Text 'fixed.snapshot.json' $hostRows[0]

    $step = 'supplemental-census'
    $rows = @(& $python -I -B (Join-Path $bundle 'collect_resume_inventory.py') --run-id $RunId --audit-pid $PID)
    $code = $LASTEXITCODE
    if ($rows.Count) { Save-R4Text 'supplement.json' ($rows -join [char]10) }
    if ($code -ne 0 -or $rows.Count -ne 1) { throw 'Supplemental collection failed.' }

    $step = 'boot-recheck'
    Save-R4Text 'boot-after.json' ((Get-R4BootSample) | ConvertTo-Json -Depth 5 -Compress)
    if ([DateTime]::UtcNow.ToFileTimeUtc() -ge [int64]$approval.expires_filetime) { throw 'Approval expired during collection.' }
    Save-R4Text 'transition.raw.json' ((Get-R4TransitionInputs $bootBefore) | ConvertTo-Json -Depth 6 -Compress)
    try {
        $provider = Get-WinEvent -ListProvider 'Microsoft-Windows-Kernel-Boot'
        $definition = @{name=$provider.Name; guid=$provider.Id.ToString(); message_file=$provider.MessageFilePath
            events=@($provider.Events | Select-Object Id,Version,Template,Description)}
        Save-R4Text 'kernel-boot-provider.json' ($definition | ConvertTo-Json -Depth 6 -Compress)
    } catch {
        [Console]::Error.WriteLine('Kernel-Boot provider metadata unavailable.')
    }
    $report = @{schema=1; profile='R4_POSTSTAGE'; run_id=$RunId; approval_sha256=$ApprovalSha
        source=$source; stage=$stage; deployed=$deployed; verified_pins=$approval.release_pins_sha256
        wrapper_pid=$PID; sid=$sid; session=$session; state='COLLECTED'}
    Save-R4Text 'collection.json' ($report | ConvertTo-Json -Depth 5 -Compress)
    [Console]::WriteLine('R4 collection saved.')
    exit 0
} catch {
    [Console]::Error.WriteLine("HOLD: R4 collection failed at $step.")
    exit 2
}
