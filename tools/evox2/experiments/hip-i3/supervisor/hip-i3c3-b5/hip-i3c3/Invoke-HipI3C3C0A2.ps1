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

$bundle = 'C:\llama-build\automation\hip-i3c3-c0a2'
$repo = 'C:\llama-build\automation\llama.cpp-evox2-windows'
$stage = 'C:\llama-build\automation\hip-i3c3'
$logRoot = 'C:\llama-build\_logs\codex'
$python = 'C:\Python314\python.exe'
$runtime = 'C:\Python314\python314.dll'
$adlx = 'C:\llama-build\adlx-gpu-monitor\build\bin\evox2-adlx-gpu-monitor.exe'
$adlxSha = '8c5da580c05d8f7c2477865a48aa1b2cd24cbabd926dc599a6f6a1580dbcc487'
$source = [ordered]@{
    main = '93bab31cbd31f6338a5c9cbf1b90cad11776b557'
    hip2 = '04962bb45a0a933245404ae76311e7e4ee11e67d'
    base = 'ce6ce3646d7da98b028447b8f42697c78f26f897'
    product = 'a650d641ee99198543697e1e3913c593059721f7'
}

function Get-C0Path([string]$Path) {
    if ($Path -notmatch '\AC:\\[^:]+\z' -or [IO.Path]::GetFullPath($Path) -ine $Path) {
        throw 'Noncanonical audit path.'
    }
    $item = Get-Item -LiteralPath $Path -Force -ErrorAction Stop
    $ancestor = $item
    while ($null -ne $ancestor) {
        if ($ancestor.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw 'Reparse point in audit path.'
        }
        $ancestor = if ($ancestor -is [IO.FileInfo]) { $ancestor.Directory } else { $ancestor.Parent }
    }
    return $item
}

function Assert-C0Absent([string]$Path) {
    try {
        $null = Get-Item -LiteralPath $Path -Force -ErrorAction Stop
    } catch [System.Management.Automation.ItemNotFoundException] {
        return
    }
    throw 'Prospective stage or log root is already present.'
}

function Assert-C0File([string]$Path, [string]$Digest) {
    $item = Get-C0Path $Path
    if ($item -isnot [IO.FileInfo] -or $Digest -cnotmatch '\A[0-9a-f]{64}\z' -or
            (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ine $Digest) {
        throw 'Audit file pin mismatch.'
    }
}

function Get-C0AclDigest([string]$Path) {
    $null = Get-C0Path $Path
    $acl = Get-Acl -LiteralPath $Path -ErrorAction Stop
    $sddl = $acl.GetSecurityDescriptorSddlForm([Security.AccessControl.AccessControlSections]'Access,Owner,Group')
    $sha256 = [Security.Cryptography.SHA256]::Create()
    try {
        return ([BitConverter]::ToString($sha256.ComputeHash([Text.Encoding]::UTF8.GetBytes($sddl)))).Replace('-', '').ToLowerInvariant()
    } finally {
        $sha256.Dispose()
    }
}

function Invoke-C0Git {
    param(
        [Parameter(Mandatory)][string]$Worktree,
        [Parameter(Mandatory)][AllowEmptyCollection()][string[]]$Arguments
    )
    $last = Invoke-Evox2NativeCapture -FilePath $git -ArgumentList (@('--no-optional-locks', '--no-pager',
        '-c', 'core.fsmonitor=false', '-c', 'core.untrackedCache=false', '-C', $Worktree) + $Arguments)
    if ($last.ExitCode -ne 0) { throw ('Git nonzero exit ' + $last.ExitCode) }
    return $last.Lines
}

$stopReasons = @()
$snapshotJson = $null
$step = 'bundle-or-approval'
try {
    if ($PSScriptRoot -ine $bundle) { throw 'Unexpected C0-A-2 bundle location.' }
    $approvalFile = Join-Path $bundle 'c0a2-approval.json'
    Assert-C0File $approvalFile $ApprovalSha
    $approval = Get-Content -LiteralPath $approvalFile -Encoding UTF8 -Raw | ConvertFrom-Json
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    if ($approval.schema -ne 1 -or $approval.run_id -cne $RunId -or $approval.sid -cne $sid -or
            $approval.github_main -cne $source.main) { throw 'C0-A-2 approval mismatch.' }
    $git = [string]$approval.git_path
    foreach ($name in @('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE', 'GIT_OBJECT_DIRECTORY',
            'GIT_ALTERNATE_OBJECT_DIRECTORIES', 'GIT_CONFIG', 'GIT_CONFIG_COUNT', 'GIT_CONFIG_PARAMETERS',
            'GIT_CONFIG_SYSTEM', 'GIT_CONFIG_GLOBAL', 'GIT_NAMESPACE', 'GIT_EXTERNAL_DIFF')) {
        if (Test-Path -LiteralPath ('Env:' + $name)) { throw 'Git environment override.' }
    }

    $step = 'reviewed-pins'
    $files = @('Invoke-HipI3C3C0A2.ps1', 'Get-HipI3PreAudit.ps1', 'hip_i3_process_audit.py', 'hip_i3_c3_contract.py',
        'hip_i3_contract.py', 'hip_i3_events.py', 'standard\Evox2.Memory.psm1', 'standard\Evox2.OsStartup.psm1',
        'standard\Evox2.Common.psm1', 'standard\Evox2.RuntimeDependencies.psm1')
    if (@($approval.bundle_pins.PSObject.Properties).Count -ne $files.Count) { throw 'Bundle inventory mismatch.' }
    foreach ($name in $files) {
        Assert-C0File (Join-Path $bundle $name) $approval.bundle_pins.$name
    }
    Assert-C0File $python $approval.python_sha
    Assert-C0File $runtime $approval.python_dll_sha
    Assert-C0File $git $approval.git_sha
    Assert-C0File $adlx $adlxSha
    if ((Get-C0Path $adlx).Length -ne 82432) { throw 'ADLX size mismatch.' }
    $common = Join-Path $bundle 'standard\Evox2.Common.psm1'

    $step = 'protected-path-acl-reparse'
    $worktrees = @($approval.worktrees.PSObject.Properties | ForEach-Object { $_.Name })
    if ($worktrees -notcontains $repo) { throw 'Missing repository worktree baseline.' }
    $requiredAcl = @('C:\llama-build\automation', $repo, $bundle, $logRoot, 'C:\llama-build\_archive',
        'C:\llama\models', 'C:\llama-build\evox2-deps', 'C:\llama-build\automation\_deps',
        'C:\TheRock', 'C:\VulkanSDK', 'C:\Program Files\Evox2\PModeProbe', $python, $runtime, $git, $adlx)
    $requiredAcl += @($worktrees | Where-Object { $_ -ine $repo })
    $requiredAcl += @($worktrees | ForEach-Object { Join-Path $_ '.git' })
    $requiredAcl += @($files | ForEach-Object { Join-Path $bundle $_ })
    $requiredAcl += $approvalFile
    foreach ($path in $requiredAcl) {
        if ($null -eq $approval.acl_sha.PSObject.Properties[$path]) { throw 'Required ACL baseline missing.' }
    }
    foreach ($entry in $approval.acl_sha.PSObject.Properties) {
        if ((Get-C0AclDigest $entry.Name) -cne $entry.Value) { throw 'ACL or owner baseline changed.' }
    }
    $sentinels = @($approval.protected_files.PSObject.Properties)
    if ($sentinels.Count -eq 0) { throw 'Protected file baselines missing.' }
    foreach ($entry in $sentinels) {
        if ($entry.Name -match '\AC:\\llama\\models(?:\\|\z)' -or $entry.Name -match '\.(?:gguf|safetensors)\z') {
            throw 'Model files cannot be inspected.'
        }
        Assert-C0File $entry.Name $entry.Value
    }
    Assert-C0Absent $stage
    Assert-C0Absent (Join-Path $logRoot 'hip-i3c3')

    $step = 'git-ref-and-clean-worktrees'
    Import-Module -Name $common -Force -ErrorAction Stop
    $repoHead = @(Invoke-C0Git -Worktree $repo -Arguments @('rev-parse', '--verify', 'HEAD'))
    if ($repoHead.Count -ne 1 -or $repoHead[0] -cne $approval.repo_head) { throw 'Repository HEAD changed.' }
    $originMain = @(Invoke-C0Git -Worktree $repo -Arguments @('rev-parse', '--verify', 'refs/remotes/origin/main'))
    if ($originMain.Count -ne 1 -or $originMain[0] -cne $source.main) { throw 'origin/main differs from fixed main.' }
    foreach ($commit in $source.Values) {
        $commitType = @(Invoke-C0Git -Worktree $repo -Arguments @('cat-file', '-t', $commit))
        if ($commitType.Count -ne 1 -or $commitType[0] -cne 'commit') { throw 'Fixed commit unavailable.' }
    }
    $registered = @(Invoke-C0Git -Worktree $repo -Arguments @('worktree', 'list', '--porcelain') |
        Where-Object { $_.StartsWith('worktree ') } | ForEach-Object { $_.Substring(9).Replace('/', '\') })
    if ($registered.Count -ne $worktrees.Count -or @($registered | Sort-Object -Unique).Count -ne $worktrees.Count) {
        throw 'Registered worktree inventory mismatch.'
    }
    foreach ($worktree in $registered) {
        if ($worktrees -notcontains $worktree) { throw 'Unknown registered worktree.' }
    }
    foreach ($worktree in $worktrees) {
        $null = Get-C0Path $worktree
        $head = @(Invoke-C0Git -Worktree $worktree -Arguments @('rev-parse', '--verify', 'HEAD'))
        $dirty = @(Invoke-C0Git -Worktree $worktree -Arguments @('status', '--porcelain=v1', '--untracked-files=all',
            '--ignore-submodules=none'))
        if ($head.Count -ne 1 -or $head[0] -cne $approval.worktrees.$worktree -or $dirty.Count -ne 0) {
            throw 'Worktree SHA or clean state mismatch.'
        }
    }

    $step = 'native-and-host-audit'
    $snapshotOutput = & (Join-Path $bundle 'Get-HipI3PreAudit.ps1') -SupervisorId $PID -RunId $RunId -AuditRole c0 -SkipPerfMon
    if (@($snapshotOutput).Count -ne 1) { throw 'Host audit missing.' }
    $snapshot = ConvertFrom-Json -InputObject $snapshotOutput -ErrorAction Stop
    $snapshotJson = $snapshotOutput
    if ($snapshot.C3Audit.c0_stop) {
        $stopReasons += $snapshot.C3Audit.c0_stop
    }
    if (@($snapshot.Conflicts).Count -ne 0 -or $snapshot.PMode.Mode -cne 'Performance' -or
            $snapshot.PMode.MethodId -ne 2 -or $snapshot.Startup.UptimeSource -cne 'GetTickCount64' -or
            $snapshot.Startup.UptimeSeconds -le 0 -or $snapshot.Memory.Available -lt 16GB -or
            ($snapshot.Memory.CommitLimit - $snapshot.Memory.Commit) -lt 4GB) {
        $stopReasons += 'Host prerequisites unavailable, below floor, or workload conflict.'
    }
} catch {
    $message = if ($_.Exception.Message -match '\AGit nonzero exit [0-9]+\z') { $_.Exception.Message } else { 'audit check failed' }
    $stopReasons += "$step ($message)"
}

$result = [ordered]@{ Schema = 1; RunId = $RunId; Status = $(if ($stopReasons.Count) { 'HOLD' } else { 'PASS' })
    StopReasons = @($stopReasons); Source = $source; ApprovalSha = $ApprovalSha }
$report = ConvertTo-Json -InputObject $result -Depth 5 -Compress
if ($null -ne $snapshotJson) { $report = $report.Substring(0, $report.Length - 1) + ',"Snapshot":' + $snapshotJson + '}' }
[Console]::WriteLine($report)
if ($stopReasons.Count) { exit 1 }
exit 0
