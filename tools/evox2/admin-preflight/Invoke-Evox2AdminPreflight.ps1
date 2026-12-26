#requires -Version 5.1
<#
.SYNOPSIS
    EVO-X2 read-only elevated admin preflight inspection script (Phase 1 A4).
.DESCRIPTION
    Self-contained Windows PowerShell 5.1 script for operator-initiated elevated
    pre-session environment inspection on EVO-X2.
    - Strictly read-only: does not modify Windows settings, services, processes,
      event logs, ACLs, official event cursors, or M-19 HOLD state.
    - Self-contained: does not Import-Module or dot-source from user-writable paths.
    - Enforces dynamic Administrator check (no auto-elevation), script deployment
      trust boundary (rejects C:\llama-build\automation), fixed output root
      (C:\ProgramData\Evox2\AdminPreflight), parent/ancestor ACL & reparse checks,
      and strict module-qualified system cmdlet resolution.
    - Non-CIM only: CommandLine acquisition is removed from normal preflight;
      account display names are not collected (owner_sid only).
    - Bounded execution: overall wall-clock budget + 1 isolated PS 5.1 child
      (system_queries) + 1 native w32tm.exe child with kill/exit verification.
    - Completion of this inspection does NOT authorize GPU benchmarks or replace M-19.
#>
[CmdletBinding()]
param(
    [ValidateRange(1, 2147483647)][int[]]$TargetPids = @(),
    [ValidateRange(5, 30)][int]$ItemTimeoutSeconds = 15,
    [ValidateRange(10, 60)][int]$OverallTimeoutSeconds = 30,
    [ValidateRange(4096, 65536)][int]$MaxOutputBytes = 16384,
    [string]$OutputRoot = 'C:\ProgramData\Evox2\AdminPreflight',
    [ValidateSet('', 'system_queries')][string]$InternalChildMode = '',
    [string]$InternalChildOutFile = ''
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)

$script:FIXED_OUTPUT_ROOT = 'C:\ProgramData\Evox2\AdminPreflight'
$script:ALLOWED_DEPLOY_ROOTS = @(
    'C:\llama-build\admin-tools',
    'C:\Program Files\Evox2\AdminTools'
)
$script:FORBIDDEN_DEPLOY_PREFIX = 'C:\llama-build\automation'
$script:SCHEMA_VERSION = 'evox2-admin-preflight-v1'
$script:MANIFEST_SCHEMA_VERSION = 'evox2-admin-preflight-manifest-v1'
$script:MAX_TARGET_PIDS = 16
$script:TIME_SYNC_HARD_TIMEOUT_MS = 5000
$script:CHILD_KILL_CONFIRM_MS = 2000
$script:MAX_CHILD_STDOUT_BYTES = 65536
$script:MAX_CHILD_STDERR_BYTES = 65536
$script:SUMMARY_TARGET_BYTES = 16384
$script:NATIVE_WIN32_INIT_ERROR = $null
$script:TRUSTED_ADMIN_SIDS = @(
    'S-1-5-32-544',
    'S-1-5-18',
    'S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464'
)

function Write-FatalErrorAndExit {
    param(
        [Parameter(Mandatory = $true)][string]$Message,
        [int]$Code = 1
    )
    [Console]::Error.WriteLine('ERROR: ' + $Message)
    exit $Code
}

function Get-RecordField {
    param(
        $Record,
        [Parameter(Mandatory = $true)][string]$Name
    )
    if ($null -eq $Record) {
        return [ordered]@{ found = $false; value = $null }
    }
    if ($Record -is [System.Collections.IDictionary]) {
        if ($Record.Contains($Name)) {
            return [ordered]@{ found = $true; value = $Record[$Name] }
        }
        return [ordered]@{ found = $false; value = $null }
    }
    if ($Record -is [string] -or $Record -is [ValueType]) {
        return [ordered]@{ found = $false; value = $null }
    }
    $prop = $Record.PSObject.Properties[$Name]
    if ($null -ne $prop) {
        return [ordered]@{ found = $true; value = $prop.Value }
    }
    return [ordered]@{ found = $false; value = $null }
}

function Write-Utf8NoBomAtomic {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Text
    )
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    $tmpPath = $Path + '.tmp'
    [System.IO.File]::WriteAllText($tmpPath, $Text, $utf8NoBom)
    if (Test-Path -LiteralPath $Path) {
        try { [System.IO.File]::Delete($tmpPath) } catch {}
        throw "Refusing to overwrite existing file: $Path"
    }
    [System.IO.File]::Move($tmpPath, $Path)
}

function Get-FileSha256Lower {
    param([Parameter(Mandatory = $true)][string]$Path)
    $raw = [System.IO.File]::ReadAllBytes($Path)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        return ([BitConverter]::ToString($sha.ComputeHash($raw)) -replace '-', '').ToLowerInvariant()
    } finally {
        $sha.Dispose()
    }
}

function ConvertTo-JstString {
    param([Parameter(Mandatory = $true)][DateTimeOffset]$Dto)
    try {
        $tz = [TimeZoneInfo]::FindSystemTimeZoneById('Tokyo Standard Time')
        return ([TimeZoneInfo]::ConvertTime($Dto, $tz)).ToString('o')
    } catch {
        return ($Dto.ToUniversalTime().ToOffset([TimeSpan]::FromHours(9))).ToString('o')
    }
}

function Test-IsNoMatchingEventsError {
    param($ErrorRecord)
    if ($null -eq $ErrorRecord) { return $false }
    $fqid = [string]$ErrorRecord.FullyQualifiedErrorId
    if ($fqid -like 'NoMatchingEventsFound*') {
        return $true
    }
    return $false
}

function Get-ErrorCategory {
    param($ErrorRecord)
    if ($null -eq $ErrorRecord) { return 'error' }
    $ex = $ErrorRecord.Exception
    $fqid = [string]$ErrorRecord.FullyQualifiedErrorId
    $msg = if ($null -ne $ex) { [string]$ex.Message } else { '' }
    if (($null -ne $ex -and $ex -is [System.TimeoutException]) -or $fqid -like '*Timeout*' -or $msg -match 'timed out|timeout|0x40004|タイムアウト') {
        return 'timeout'
    }
    if (($null -ne $ex -and $ex -is [System.UnauthorizedAccessException]) -or $fqid -like '*UnauthorizedAccess*' -or $msg -match 'Access is denied|0x80070005|Win32 error 5\b|アクセスが拒否されました|アクセスは拒否されました') {
        return 'access_denied'
    }
    if (($null -ne $ex -and $ex -is [System.Management.Automation.CommandNotFoundException]) -or $fqid -like 'CommandNotFound*') {
        return 'not_supported'
    }
    return 'error'
}

function Get-ElevationContext {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    $isElevated = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    $procSessionId = [Diagnostics.Process]::GetCurrentProcess().SessionId
    return [ordered]@{
        status          = $(if ($isElevated) { 'ok' } else { 'access_denied' })
        is_elevated     = $isElevated
        elevation_label = $(if ($isElevated) { 'elevated_admin' } else { 'non_elevated_standard' })
        user_sid        = $identity.User.Value
        session_id      = [int]$procSessionId
    }
}

function Test-PathHasReparsePoint {
    param([Parameter(Mandatory = $true)][string]$FullPath)
    $cur = $FullPath
    while ($cur) {
        if (Test-Path -LiteralPath $cur) {
            $item = Get-Item -LiteralPath $cur -Force -ErrorAction Stop
            if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
                return [ordered]@{ has_reparse = $true; path = $cur }
            }
        }
        $parent = Split-Path -Parent $cur
        if (-not $parent -or $parent -eq $cur) { break }
        $cur = $parent
    }
    return [ordered]@{ has_reparse = $false; path = $null }
}

function Test-DirectoryAclObject {
    param(
        [Parameter(Mandatory = $true)][string]$OwnerSid,
        [Parameter(Mandatory = $true)][AllowEmptyCollection()][object[]]$AccessRules,
        [ValidateSet('strict_target', 'ancestor_delete_guard')][string]$Mode = 'strict_target'
    )
    if ($Mode -eq 'strict_target') {
        if ($script:TRUSTED_ADMIN_SIDS -notcontains $OwnerSid) {
            return [ordered]@{
                valid          = $false
                reason         = 'untrusted_owner_sid'
                owner_sid      = $OwnerSid
                unsafe_entries = @()
            }
        }
    }
    # Use 64-bit unsigned bitmask so GenericWrite (0x40000000) and GenericAll (0x10000000)
    # are never lost to signed Int32 enum casting in Windows PowerShell 5.1.
    [int64]$strictMask = (
        0x00000002L -bor # WriteData / CreateFiles
        0x00000004L -bor # AppendData / CreateDirectories
        0x00000010L -bor # WriteExtendedAttributes
        0x00000040L -bor # DeleteSubdirectoriesAndFiles (DELETE_CHILD)
        0x00000100L -bor # WriteAttributes
        0x00010000L -bor # Delete
        0x00040000L -bor # ChangePermissions (WRITE_DAC)
        0x00080000L -bor # TakeOwnership (WRITE_OWNER)
        0x10000000L -bor # GenericAll
        0x40000000L      # GenericWrite
    )
    [int64]$ancestorMask = (
        0x00000040L -bor # DeleteSubdirectoriesAndFiles (DELETE_CHILD)
        0x00040000L -bor # ChangePermissions (WRITE_DAC)
        0x00080000L -bor # TakeOwnership (WRITE_OWNER)
        0x10000000L      # GenericAll
    )
    [int64]$activeMask = if ($Mode -eq 'strict_target') { $strictMask } else { $ancestorMask }

    $unsafeEntries = @()
    foreach ($rule in $AccessRules) {
        if ($null -eq $rule) { continue }
        $isAllow = ($rule.AccessControlType -eq 'Allow' -or $rule.AccessControlType -eq [System.Security.AccessControl.AccessControlType]::Allow)
        if (-not $isAllow) { continue }
        if ($Mode -eq 'ancestor_delete_guard') {
            # On ancestor directories (e.g., C:\ProgramData, C:\Program Files), InheritOnly ACEs
            # such as CREATOR OWNER (S-1-3-0) (OI)(CI)(IO)F do NOT grant rights on the ancestor itself.
            # strict_target still inspects InheritOnly ACEs on the target/parent directory.
            $isInheritOnly = $false
            $pf = $null
            if ($rule -is [System.Collections.IDictionary]) {
                if ($rule.Contains('PropagationFlags')) { $pf = $rule['PropagationFlags'] }
            } elseif ($rule.PSObject.Properties['PropagationFlags']) {
                $pf = $rule.PropagationFlags
            }
            if ($null -ne $pf) {
                if ($pf -is [string]) {
                    $isInheritOnly = ($pf -match '(?i)InheritOnly')
                } else {
                    $isInheritOnly = (([int]$pf -band [int][System.Security.AccessControl.PropagationFlags]::InheritOnly) -ne 0)
                }
            }
            if ($isInheritOnly) { continue }
        }
        $sidVal = if ($rule.IdentityReference -is [string]) { $rule.IdentityReference } else { [string]$rule.IdentityReference.Value }
        if ($script:TRUSTED_ADMIN_SIDS -contains $sidVal) { continue }
        [int64]$rightsBits = ([int64]([int]$rule.FileSystemRights)) -band 0xFFFFFFFFL
        if (($rightsBits -band $activeMask) -ne 0) {
            $unsafeEntries += ("{0}(0x{1:X8})" -f $sidVal, $rightsBits)
        }
    }
    if ($unsafeEntries.Count -gt 0) {
        return [ordered]@{
            valid          = $false
            reason         = $(if ($Mode -eq 'strict_target') { 'untrusted_write_acl_present' } else { 'untrusted_ancestor_delete_or_acl_rights' })
            owner_sid      = $OwnerSid
            unsafe_entries = $unsafeEntries
        }
    }
    return [ordered]@{
        valid          = $true
        reason         = 'ok'
        owner_sid      = $OwnerSid
        unsafe_entries = @()
    }
}

function Test-SinglePathAcl {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [ValidateSet('strict_target', 'ancestor_delete_guard')][string]$Mode = 'strict_target'
    )
    try {
        $acl = Get-Acl -LiteralPath $Path -ErrorAction Stop
        $ownerSid = $acl.GetOwner([System.Security.Principal.SecurityIdentifier]).Value
        $rules = @($acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier]))
        $res = Test-DirectoryAclObject -OwnerSid $ownerSid -AccessRules $rules -Mode $Mode
        $res['path'] = $Path
        return $res
    } catch {
        return [ordered]@{
            valid          = $false
            reason         = 'acl_inspection_failed'
            path           = $Path
            owner_sid      = $null
            unsafe_entries = @()
            error          = $_.Exception.Message
        }
    }
}

function Test-OutputAclTrustBoundary {
    param([Parameter(Mandatory = $true)][string]$DirectoryPath)
    $targetRes = Test-SinglePathAcl -Path $DirectoryPath -Mode 'strict_target'
    if (-not $targetRes.valid) { return $targetRes }

    $parentDir = Split-Path -Parent $DirectoryPath
    if (-not [string]::IsNullOrWhiteSpace($parentDir)) {
        $parentRes = Test-SinglePathAcl -Path $parentDir -Mode 'strict_target'
        if (-not $parentRes.valid) {
            return [ordered]@{
                valid          = $false
                reason         = 'parent_dir_' + $parentRes.reason
                path           = $parentDir
                owner_sid      = $parentRes.owner_sid
                unsafe_entries = $parentRes.unsafe_entries
            }
        }
        $cur = Split-Path -Parent $parentDir
        while ($cur) {
            $ancRes = Test-SinglePathAcl -Path $cur -Mode 'ancestor_delete_guard'
            if (-not $ancRes.valid) {
                return [ordered]@{
                    valid          = $false
                    reason         = 'ancestor_dir_' + $ancRes.reason
                    path           = $cur
                    owner_sid      = $ancRes.owner_sid
                    unsafe_entries = $ancRes.unsafe_entries
                }
            }
            $next = Split-Path -Parent $cur
            if (-not $next -or $next -eq $cur) { break }
            $cur = $next
        }
    }
    return [ordered]@{
        valid            = $true
        owner_sid        = $targetRes.owner_sid
        parent_verified  = $true
        ancestors_verified = $true
    }
}

function Test-AdminPreflightOutputRootFormat {
    param([Parameter(Mandatory = $true)][string]$CandidatePath)
    if ([string]::IsNullOrWhiteSpace($CandidatePath)) {
        return [ordered]@{ valid = $false; reason = 'empty_path' }
    }
    $trimmed = $CandidatePath.Trim()
    if ($trimmed.StartsWith('\\')) {
        return [ordered]@{ valid = $false; reason = 'unc_path_rejected' }
    }
    if ($trimmed -match '[\*\?]') {
        return [ordered]@{ valid = $false; reason = 'wildcard_rejected' }
    }
    if ($trimmed -match '(^|[\\/])\.\.([\\/]|$)') {
        return [ordered]@{ valid = $false; reason = 'path_traversal_rejected' }
    }
    if ($trimmed -match "[\r\n`"'\`;&|\$<>]") {
        return [ordered]@{ valid = $false; reason = 'unsafe_characters_rejected' }
    }
    if (-not [IO.Path]::IsPathRooted($trimmed)) {
        return [ordered]@{ valid = $false; reason = 'relative_path_rejected' }
    }
    try {
        $fullPath = [IO.Path]::GetFullPath($trimmed).TrimEnd('\')
    } catch {
        return [ordered]@{ valid = $false; reason = 'invalid_path_format' }
    }
    $expected = [IO.Path]::GetFullPath($script:FIXED_OUTPUT_ROOT).TrimEnd('\')
    if (-not $fullPath.Equals($expected, [System.StringComparison]::OrdinalIgnoreCase)) {
        return [ordered]@{ valid = $false; reason = 'outside_fixed_output_root'; full_path = $fullPath }
    }
    return [ordered]@{ valid = $true; full_path = $fullPath }
}

function Test-AdminPreflightOutputRoot {
    param([Parameter(Mandatory = $true)][string]$CandidatePath)
    $fmt = Test-AdminPreflightOutputRootFormat -CandidatePath $CandidatePath
    if (-not $fmt.valid) { return $fmt }
    $fullPath = $fmt.full_path
    $rep = Test-PathHasReparsePoint -FullPath $fullPath
    if ($rep.has_reparse) {
        return [ordered]@{ valid = $false; reason = 'reparse_point_rejected'; path = $rep.path }
    }
    if (-not (Test-Path -LiteralPath $fullPath)) {
        return [ordered]@{ valid = $false; reason = 'output_root_missing_operator_provision_required'; full_path = $fullPath }
    }
    $rootItem = Get-Item -LiteralPath $fullPath -Force -ErrorAction Stop
    if (-not $rootItem.PSIsContainer) {
        return [ordered]@{ valid = $false; reason = 'output_root_not_directory'; full_path = $fullPath }
    }
    return [ordered]@{ valid = $true; full_path = $fullPath }
}

function Test-ScriptPathFormat {
    param([Parameter(Mandatory = $true)][string]$CandidateScriptPath)
    if ([string]::IsNullOrWhiteSpace($CandidateScriptPath)) {
        return [ordered]@{ valid = $false; reason = 'empty_script_path' }
    }
    $trimmed = $CandidateScriptPath.Trim()
    if ($trimmed.StartsWith('\\')) {
        return [ordered]@{ valid = $false; reason = 'unc_script_path_rejected' }
    }
    if ($trimmed -match '(^|[\\/])\.\.([\\/]|$)') {
        return [ordered]@{ valid = $false; reason = 'script_path_traversal_rejected' }
    }
    if (-not [IO.Path]::IsPathRooted($trimmed)) {
        return [ordered]@{ valid = $false; reason = 'relative_script_path_rejected' }
    }
    try {
        $fullPath = [IO.Path]::GetFullPath($trimmed)
    } catch {
        return [ordered]@{ valid = $false; reason = 'invalid_script_path_format' }
    }
    $forbidden = [IO.Path]::GetFullPath($script:FORBIDDEN_DEPLOY_PREFIX).TrimEnd('\')
    if ($fullPath.Equals($forbidden, [System.StringComparison]::OrdinalIgnoreCase) -or
        $fullPath.StartsWith($forbidden + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
        return [ordered]@{ valid = $false; reason = 'agent_writable_automation_path_forbidden'; full_path = $fullPath }
    }
    $inAllowed = $false
    foreach ($root in $script:ALLOWED_DEPLOY_ROOTS) {
        $normRoot = [IO.Path]::GetFullPath($root).TrimEnd('\')
        if ($fullPath.StartsWith($normRoot + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
            $inAllowed = $true
            break
        }
    }
    if (-not $inAllowed) {
        return [ordered]@{ valid = $false; reason = 'outside_approved_admin_deploy_roots'; full_path = $fullPath }
    }
    return [ordered]@{ valid = $true; full_path = $fullPath }
}

function Test-ScriptPathBoundary {
    param([Parameter(Mandatory = $true)][string]$CandidateScriptPath)
    $fmt = Test-ScriptPathFormat -CandidateScriptPath $CandidateScriptPath
    if (-not $fmt.valid) { return $fmt }
    $fullPath = $fmt.full_path
    if (-not (Test-Path -LiteralPath $fullPath -PathType Leaf)) {
        return [ordered]@{ valid = $false; reason = 'script_file_missing'; full_path = $fullPath }
    }
    $rep = Test-PathHasReparsePoint -FullPath $fullPath
    if ($rep.has_reparse) {
        return [ordered]@{ valid = $false; reason = 'script_reparse_point_rejected'; path = $rep.path }
    }
    $fileAcl = Test-SinglePathAcl -Path $fullPath -Mode 'strict_target'
    if (-not $fileAcl.valid) {
        return [ordered]@{ valid = $false; reason = 'script_file_' + $fileAcl.reason; path = $fullPath; unsafe_entries = $fileAcl.unsafe_entries }
    }
    $scriptDir = Split-Path -Parent $fullPath
    $dirAcl = Test-SinglePathAcl -Path $scriptDir -Mode 'strict_target'
    if (-not $dirAcl.valid) {
        return [ordered]@{ valid = $false; reason = 'script_dir_' + $dirAcl.reason; path = $scriptDir; unsafe_entries = $dirAcl.unsafe_entries }
    }
    $cur = Split-Path -Parent $scriptDir
    while ($cur) {
        $ancAcl = Test-SinglePathAcl -Path $cur -Mode 'ancestor_delete_guard'
        if (-not $ancAcl.valid) {
            return [ordered]@{ valid = $false; reason = 'script_ancestor_' + $ancAcl.reason; path = $cur; unsafe_entries = $ancAcl.unsafe_entries }
        }
        $next = Split-Path -Parent $cur
        if (-not $next -or $next -eq $cur) { break }
        $cur = $next
    }
    return [ordered]@{
        valid      = $true
        full_path  = $fullPath
        owner_sid  = $fileAcl.owner_sid
        script_sha = (Get-FileSha256Lower -Path $fullPath)
    }
}

function Test-SystemBuiltinCommandSource {
    param(
        [Parameter(Mandatory = $true)][string]$CommandName,
        [Parameter(Mandatory = $true)][string]$ExpectedModuleName
    )
    $qualified = "{0}\{1}" -f $ExpectedModuleName, $CommandName
    $cmd = Microsoft.PowerShell.Core\Get-Command -Name $qualified -CommandType Cmdlet -ErrorAction SilentlyContinue
    if ($null -eq $cmd) {
        return [ordered]@{ available = $false; reason = 'command_not_found' }
    }
    if ($cmd.CommandType -ne [System.Management.Automation.CommandTypes]::Cmdlet) {
        return [ordered]@{ available = $false; reason = 'non_cmdlet_rejected' }
    }
    if ($null -eq $cmd.Module -or [string]::IsNullOrWhiteSpace($cmd.Module.Path)) {
        return [ordered]@{ available = $false; reason = 'missing_module_metadata' }
    }
    if (-not $cmd.ModuleName.Equals($ExpectedModuleName, [System.StringComparison]::OrdinalIgnoreCase)) {
        return [ordered]@{ available = $false; reason = 'unexpected_module_name'; module_name = $cmd.ModuleName }
    }
    $sysRoot = [IO.Path]::GetFullPath([Environment]::GetFolderPath([Environment+SpecialFolder]::Windows)).TrimEnd('\')
    $allowedPrefixes = @(
        ($sysRoot + '\System32\'),
        ($sysRoot + '\Microsoft.NET\assembly\')
    )
    $pathsToCheck = @([IO.Path]::GetFullPath($cmd.Module.Path))
    if ($cmd.PSObject.Properties['DLL'] -and -not [string]::IsNullOrWhiteSpace($cmd.DLL)) {
        $pathsToCheck += [IO.Path]::GetFullPath($cmd.DLL)
    }
    foreach ($p in $pathsToCheck) {
        $trusted = $false
        foreach ($pref in $allowedPrefixes) {
            if ($p.StartsWith($pref, [System.StringComparison]::OrdinalIgnoreCase)) {
                $trusted = $true
                break
            }
        }
        if (-not $trusted) {
            return [ordered]@{ available = $false; reason = 'untrusted_module_source'; module_path = $p }
        }
        $rep = Test-PathHasReparsePoint -FullPath $p
        if ($rep.has_reparse) {
            return [ordered]@{ available = $false; reason = 'module_reparse_point_rejected'; module_path = $rep.path }
        }
    }
    return [ordered]@{ available = $true; command = $cmd; qualified_name = $qualified }
}

function Initialize-NativeWin32 {
    if ($null -ne $script:NATIVE_WIN32_INIT_ERROR) {
        throw $script:NATIVE_WIN32_INIT_ERROR
    }
    if (-not ('Evox2AdminPreflightNative' -as [type])) {
        try {
            Add-Type -TypeDefinition @"
using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Principal;
using System.Text;
using System.Threading.Tasks;

public static class Evox2AdminPreflightNative {
    public class BoundedReadResult {
        public byte[] Bytes;
        public long TotalBytesRead;
        public bool Exceeded;
    }

    public static Task<BoundedReadResult> ReadStreamBoundedAsync(Stream stream, int maxBytes) {
        return Task.Run(() => {
            long total = 0;
            bool exceeded = false;
            byte[] buf = new byte[4096];
            using (MemoryStream ms = new MemoryStream()) {
                int n;
                while ((n = stream.Read(buf, 0, buf.Length)) > 0) {
                    total += n;
                    if (!exceeded) {
                        int canWrite = maxBytes - (int)ms.Length;
                        if (n <= canWrite) {
                            ms.Write(buf, 0, n);
                        } else {
                            if (canWrite > 0) { ms.Write(buf, 0, canWrite); }
                            exceeded = true;
                        }
                    }
                    // Continue draining stream when exceeded to prevent child pipe deadlock
                }
                BoundedReadResult res = new BoundedReadResult();
                res.Bytes = ms.ToArray();
                res.TotalBytesRead = total;
                res.Exceeded = exceeded;
                return res;
            }
        });
    }

    [DllImport("kernel32.dll")]
    public static extern uint GetOEMCP();
    [StructLayout(LayoutKind.Sequential)]
    public struct PerformanceInfo {
        public uint Size;
        public UIntPtr CommitTotal, CommitLimit, CommitPeak;
        public UIntPtr PhysicalTotal, PhysicalAvailable, SystemCache;
        public UIntPtr KernelTotal, KernelPaged, KernelNonpaged, PageSize;
        public uint HandleCount, ProcessCount, ThreadCount;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct FILETIME {
        public uint dwLowDateTime;
        public uint dwHighDateTime;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct PROCESS_BASIC_INFORMATION {
        public IntPtr Reserved1;
        public IntPtr PebBaseAddress;
        public IntPtr Reserved2_0;
        public IntPtr Reserved2_1;
        public UIntPtr UniqueProcessId;
        public UIntPtr InheritedFromUniqueProcessId;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct TOKEN_USER {
        public SID_AND_ATTRIBUTES User;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct SID_AND_ATTRIBUTES {
        public IntPtr Sid;
        public uint Attributes;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct JOBOBJECT_BASIC_LIMIT_INFORMATION {
        public long PerProcessUserTimeLimit;
        public long PerJobUserTimeLimit;
        public uint LimitFlags;
        public UIntPtr MinimumWorkingSetSize;
        public UIntPtr MaximumWorkingSetSize;
        public uint ActiveProcessLimit;
        public UIntPtr Affinity;
        public uint PriorityClass;
        public uint SchedulingClass;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct IO_COUNTERS {
        public ulong ReadOperationCount;
        public ulong WriteOperationCount;
        public ulong OtherOperationCount;
        public ulong ReadTransferCount;
        public ulong WriteTransferCount;
        public ulong OtherTransferCount;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct JOBOBJECT_EXTENDED_LIMIT_INFORMATION {
        public JOBOBJECT_BASIC_LIMIT_INFORMATION BasicLimitInformation;
        public IO_COUNTERS IoInfo;
        public UIntPtr ProcessMemoryLimit;
        public UIntPtr JobMemoryLimit;
        public UIntPtr PeakProcessMemoryUsed;
        public UIntPtr PeakJobMemoryUsed;
    }

    public const uint PROCESS_QUERY_LIMITED_INFORMATION = 0x1000;
    public const uint TOKEN_QUERY = 0x0008;
    public const int TokenUser = 1;
    public const int JobObjectExtendedLimitInformation = 9;
    public const uint JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000;

    [DllImport("psapi.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool GetPerformanceInfo(ref PerformanceInfo info, uint size);

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern IntPtr OpenProcess(uint dwDesiredAccess, [MarshalAs(UnmanagedType.Bool)] bool bInheritHandle, uint dwProcessId);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool CloseHandle(IntPtr hObject);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool GetProcessTimes(IntPtr hProcess, out FILETIME lpCreationTime, out FILETIME lpExitTime, out FILETIME lpKernelTime, out FILETIME lpUserTime);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool QueryFullProcessImageNameW(IntPtr hProcess, uint dwFlags, StringBuilder lpExeName, ref uint lpdwSize);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool ProcessIdToSessionId(uint dwProcessId, out uint pSessionId);

    [DllImport("advapi32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool OpenProcessToken(IntPtr ProcessHandle, uint DesiredAccess, out IntPtr TokenHandle);

    [DllImport("advapi32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool GetTokenInformation(IntPtr TokenHandle, int TokenInformationClass, IntPtr TokenInformation, uint TokenInformationLength, out uint ReturnLength);

    [DllImport("ntdll.dll")]
    public static extern int NtQueryInformationProcess(IntPtr processHandle, int processInformationClass, ref PROCESS_BASIC_INFORMATION processInformation, uint processInformationLength, out uint returnLength);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    public static extern IntPtr CreateJobObjectW(IntPtr lpJobAttributes, string lpName);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool SetInformationJobObject(IntPtr hJob, int infoType, ref JOBOBJECT_EXTENDED_LIMIT_INFORMATION lpJobObjectInfo, uint cbJobObjectInfoLength);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool AssignProcessToJobObject(IntPtr hJob, IntPtr hProcess);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool TerminateJobObject(IntPtr hJob, uint uExitCode);

    public static IntPtr CreateKillOnCloseJob(out int win32Error) {
        win32Error = 0;
        IntPtr hJob = CreateJobObjectW(IntPtr.Zero, null);
        if (hJob == IntPtr.Zero) {
            win32Error = Marshal.GetLastWin32Error();
            return IntPtr.Zero;
        }
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION info = new JOBOBJECT_EXTENDED_LIMIT_INFORMATION();
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        if (!SetInformationJobObject(hJob, JobObjectExtendedLimitInformation, ref info, (uint)Marshal.SizeOf(info))) {
            win32Error = Marshal.GetLastWin32Error();
            CloseHandle(hJob);
            return IntPtr.Zero;
        }
        return hJob;
    }

    public static bool TryAssignProcessToJobObject(IntPtr hJob, IntPtr hProcess, out int win32Error) {
        win32Error = 0;
        if (!AssignProcessToJobObject(hJob, hProcess)) {
            win32Error = Marshal.GetLastWin32Error();
            return false;
        }
        return true;
    }

    public static long FileTimeToInt64(FILETIME ft) {
        return (((long)ft.dwHighDateTime) << 32) | (uint)ft.dwLowDateTime;
    }

    public static bool TryGetCreationFileTime(uint pid, out long creationFt, out int win32Error) {
        creationFt = 0;
        win32Error = 0;
        IntPtr hProc = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid);
        if (hProc == IntPtr.Zero) {
            win32Error = Marshal.GetLastWin32Error();
            return false;
        }
        try {
            FILETIME c, e, k, u;
            if (!GetProcessTimes(hProc, out c, out e, out k, out u)) {
                win32Error = Marshal.GetLastWin32Error();
                return false;
            }
            creationFt = FileTimeToInt64(c);
            return true;
        } finally {
            CloseHandle(hProc);
        }
    }

    public static string TryGetProcessOwnerSid(IntPtr hProc, out int win32Error) {
        win32Error = 0;
        IntPtr hTok = IntPtr.Zero;
        if (!OpenProcessToken(hProc, TOKEN_QUERY, out hTok)) {
            win32Error = Marshal.GetLastWin32Error();
            return null;
        }
        IntPtr buf = IntPtr.Zero;
        try {
            uint needed = 0;
            GetTokenInformation(hTok, TokenUser, IntPtr.Zero, 0, out needed);
            if (needed == 0) {
                win32Error = Marshal.GetLastWin32Error();
                return null;
            }
            buf = Marshal.AllocHGlobal((int)needed);
            uint retLen = 0;
            if (!GetTokenInformation(hTok, TokenUser, buf, needed, out retLen)) {
                win32Error = Marshal.GetLastWin32Error();
                return null;
            }
            TOKEN_USER tu = (TOKEN_USER)Marshal.PtrToStructure(buf, typeof(TOKEN_USER));
            SecurityIdentifier sid = new SecurityIdentifier(tu.User.Sid);
            return sid.Value;
        } finally {
            if (buf != IntPtr.Zero) { Marshal.FreeHGlobal(buf); }
            if (hTok != IntPtr.Zero) { CloseHandle(hTok); }
        }
    }

    public static bool TryGetParentPid(IntPtr hProc, out uint parentPid) {
        parentPid = 0;
        PROCESS_BASIC_INFORMATION pbi = new PROCESS_BASIC_INFORMATION();
        uint retLen = 0;
        int ntStatus = NtQueryInformationProcess(hProc, 0, ref pbi, (uint)Marshal.SizeOf(pbi), out retLen);
        if (ntStatus != 0) {
            return false;
        }
        parentPid = (uint)pbi.InheritedFromUniqueProcessId.ToUInt64();
        return true;
    }
}
"@
        } catch {
            $script:NATIVE_WIN32_INIT_ERROR = $_.Exception.Message
            throw
        }
    }
}

function Evaluate-TimeoutAndResidual {
    param(
        [Parameter(Mandatory = $true)][bool]$TimedOut,
        [Parameter(Mandatory = $true)][bool]$ChildKilled,
        [Parameter(Mandatory = $true)][bool]$ChildExitedConfirmed,
        [bool]$JobAssigned = $false,
        [bool]$JobTerminated = $false
    )
    $residual = ($TimedOut -and ((-not $ChildExitedConfirmed) -or ($JobAssigned -and (-not $JobTerminated))))
    return [ordered]@{
        timed_out                  = $TimedOut
        child_killed               = $ChildKilled
        child_exited_confirmed     = $ChildExitedConfirmed
        job_assigned               = $JobAssigned
        job_terminated             = $JobTerminated
        residual_process_suspected = $residual
    }
}

function Evaluate-ChildOutputBounds {
    param(
        [Parameter(Mandatory = $true)][bool]$StdoutExceeded,
        [Parameter(Mandatory = $true)][bool]$StderrExceeded,
        [long]$StdoutTotalBytes = 0,
        [long]$StderrTotalBytes = 0
    )
    $exceeded = ($StdoutExceeded -or $StderrExceeded)
    $reason = $null
    if ($StdoutExceeded -and $StderrExceeded) {
        $reason = "child_stdout_and_stderr_limit_exceeded(stdout=${StdoutTotalBytes}B,stderr=${StderrTotalBytes}B)"
    } elseif ($StdoutExceeded) {
        $reason = "child_stdout_limit_exceeded(${StdoutTotalBytes}B)"
    } elseif ($StderrExceeded) {
        $reason = "child_stderr_limit_exceeded(${StderrTotalBytes}B)"
    }
    return [ordered]@{
        output_limit_exceeded = $exceeded
        stdout_exceeded       = $StdoutExceeded
        stderr_exceeded       = $StderrExceeded
        stdout_total_bytes    = $StdoutTotalBytes
        stderr_total_bytes    = $StderrTotalBytes
        reason                = $reason
    }
}

function Invoke-BoundedChildProcess {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(Mandatory = $true)][string]$Arguments,
        [Parameter(Mandatory = $true)][int]$TotalBudgetMs,
        [switch]$CaptureRawBytes
    )
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $killReserveMs = [Math]::Min($script:CHILD_KILL_CONFIRM_MS, [Math]::Max(500, [int]($TotalBudgetMs / 3)))
    $waitBudgetMs = [Math]::Max(500, $TotalBudgetMs - $killReserveMs)

    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $FilePath
    $psi.Arguments = $Arguments
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true

    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    $timedOut = $false
    $childKilled = $false
    $childExitedConfirmed = $false
    $jobAssigned = $false
    $jobTerminated = $false
    $jobAssignErr = 0
    $hJob = [IntPtr]::Zero
    $exitCode = $null
    $stdoutText = ''
    $stderrText = ''
    [byte[]]$stdoutBytes = @()
    [byte[]]$stderrBytes = @()
    $stdoutExceeded = $false
    $stderrExceeded = $false
    [long]$stdoutTotal = 0
    [long]$stderrTotal = 0
    $childPid = $null
    $nativeReady = $false

    try {
        try {
            Initialize-NativeWin32
            $nativeReady = $true
            [int]$jobErr = 0
            $hJob = [Evox2AdminPreflightNative]::CreateKillOnCloseJob([ref]$jobErr)
            if ($hJob -eq [IntPtr]::Zero -and $jobErr -ne 0) { $jobAssignErr = $jobErr }
        } catch {
            $hJob = [IntPtr]::Zero
        }

        if (-not $proc.Start()) {
            throw "Failed to start child process: $FilePath"
        }
        $procHandle = $proc.Handle
        $childPid = $proc.Id
        if ($hJob -ne [IntPtr]::Zero) {
            $jobAssigned = [Evox2AdminPreflightNative]::TryAssignProcessToJobObject($hJob, $procHandle, [ref]$jobAssignErr)
        }

        $outMsFallback = $null
        $errMsFallback = $null
        if ($nativeReady) {
            $stdoutTask = [Evox2AdminPreflightNative]::ReadStreamBoundedAsync($proc.StandardOutput.BaseStream, $script:MAX_CHILD_STDOUT_BYTES)
            $stderrTask = [Evox2AdminPreflightNative]::ReadStreamBoundedAsync($proc.StandardError.BaseStream, $script:MAX_CHILD_STDERR_BYTES)
        } else {
            $outMsFallback = New-Object System.IO.MemoryStream
            $errMsFallback = New-Object System.IO.MemoryStream
            $stdoutTask = $proc.StandardOutput.BaseStream.CopyToAsync($outMsFallback)
            $stderrTask = $proc.StandardError.BaseStream.CopyToAsync($errMsFallback)
        }

        try {
            $exited = $proc.WaitForExit($waitBudgetMs)
            if (-not $exited) {
                $timedOut = $true
                if ($jobAssigned -and $hJob -ne [IntPtr]::Zero) {
                    $jobTerminated = [Evox2AdminPreflightNative]::TerminateJobObject($hJob, 1)
                    $childKilled = $jobTerminated
                }
                if (-not $childKilled) {
                    try {
                        $proc.Kill()
                        $childKilled = $true
                    } catch {
                        $childKilled = $false
                    }
                }
                $childExitedConfirmed = $proc.WaitForExit($killReserveMs)
                if (-not $childExitedConfirmed) {
                    try { $childExitedConfirmed = $proc.HasExited } catch { $childExitedConfirmed = $false }
                }
                try { $null = $stdoutTask.Wait(250) } catch {}
                try { $null = $stderrTask.Wait(250) } catch {}
            } else {
                $childExitedConfirmed = $true
                $exitCode = $proc.ExitCode
                $remMs = [Math]::Max(200, [Math]::Min(1000, $TotalBudgetMs - [int]$sw.ElapsedMilliseconds))
                try { $null = $stdoutTask.Wait($remMs) } catch {}
                try { $null = $stderrTask.Wait($remMs) } catch {}
                if ($nativeReady) {
                    if ($stdoutTask.IsCompleted -and (-not $stdoutTask.IsFaulted)) {
                        $rOut = $stdoutTask.Result
                        $stdoutBytes = $rOut.Bytes
                        $stdoutTotal = $rOut.TotalBytesRead
                        $stdoutExceeded = $rOut.Exceeded
                    }
                    if ($stderrTask.IsCompleted -and (-not $stderrTask.IsFaulted)) {
                        $rErr = $stderrTask.Result
                        $stderrBytes = $rErr.Bytes
                        $stderrTotal = $rErr.TotalBytesRead
                        $stderrExceeded = $rErr.Exceeded
                    }
                } else {
                    if ($stdoutTask.IsCompleted -and (-not $stdoutTask.IsFaulted)) {
                        $allOut = $outMsFallback.ToArray()
                        $stdoutTotal = $allOut.Length
                        if ($allOut.Length -gt $script:MAX_CHILD_STDOUT_BYTES) {
                            $stdoutExceeded = $true
                            $stdoutBytes = $allOut[0..($script:MAX_CHILD_STDOUT_BYTES - 1)]
                        } else {
                            $stdoutBytes = $allOut
                        }
                    }
                    if ($stderrTask.IsCompleted -and (-not $stderrTask.IsFaulted)) {
                        $allErr = $errMsFallback.ToArray()
                        $stderrTotal = $allErr.Length
                        if ($allErr.Length -gt $script:MAX_CHILD_STDERR_BYTES) {
                            $stderrExceeded = $true
                            $stderrBytes = $allErr[0..($script:MAX_CHILD_STDERR_BYTES - 1)]
                        } else {
                            $stderrBytes = $allErr
                        }
                    }
                }
                if (-not $CaptureRawBytes) {
                    $utf8Dec = New-Object System.Text.UTF8Encoding($false)
                    if ($stdoutBytes.Length -gt 0) { $stdoutText = $utf8Dec.GetString($stdoutBytes) }
                    if ($stderrBytes.Length -gt 0) { $stderrText = $utf8Dec.GetString($stderrBytes) }
                }
            }
        } finally {
            if ($null -ne $outMsFallback) { $outMsFallback.Dispose() }
            if ($null -ne $errMsFallback) { $errMsFallback.Dispose() }
        }
    } finally {
        $sw.Stop()
        if ($hJob -ne [IntPtr]::Zero) {
            [void][Evox2AdminPreflightNative]::CloseHandle($hJob)
        }
        $proc.Dispose()
    }

    $eval = Evaluate-TimeoutAndResidual -TimedOut $timedOut -ChildKilled $childKilled -ChildExitedConfirmed $childExitedConfirmed -JobAssigned $jobAssigned -JobTerminated $jobTerminated
    $bounds = Evaluate-ChildOutputBounds -StdoutExceeded $stdoutExceeded -StderrExceeded $stderrExceeded -StdoutTotalBytes $stdoutTotal -StderrTotalBytes $stderrTotal
    return [ordered]@{
        timed_out                  = $eval.timed_out
        child_pid                  = $childPid
        child_killed               = $eval.child_killed
        child_exited_confirmed     = $eval.child_exited_confirmed
        job_assigned               = $eval.job_assigned
        job_terminated             = $eval.job_terminated
        job_assign_win32_error     = $jobAssignErr
        residual_process_suspected = $eval.residual_process_suspected
        output_limit_exceeded      = $bounds.output_limit_exceeded
        output_limit_reason        = $bounds.reason
        stdout_total_bytes         = $bounds.stdout_total_bytes
        stderr_total_bytes         = $bounds.stderr_total_bytes
        exit_code                  = $exitCode
        wait_budget_ms             = $waitBudgetMs
        total_budget_ms            = $TotalBudgetMs
        elapsed_ms                 = [long]$sw.ElapsedMilliseconds
        stdout                     = $stdoutText
        stderr                     = $stderrText
        stdout_bytes               = $stdoutBytes
        stderr_bytes               = $stderrBytes
    }
}

function Decode-W32TmOutputBytes {
    param(
        [AllowEmptyCollection()][byte[]]$RawBytes,
        [int]$CodePage = 0
    )
    if ($null -eq $RawBytes -or $RawBytes.Length -eq 0) {
        return [ordered]@{ valid = $false; text = ''; encoding_name = 'empty'; reason = 'empty_output' }
    }
    if ($RawBytes -contains [byte]0) {
        return [ordered]@{ valid = $false; text = ''; encoding_name = 'binary_nul'; reason = 'nul_byte_detected' }
    }
    $targetCp = $CodePage
    $cpSource = 'explicit'
    if ($targetCp -le 0) {
        try {
            Initialize-NativeWin32
            $oemCp = [int][Evox2AdminPreflightNative]::GetOEMCP()
            if ($oemCp -gt 0) {
                $targetCp = $oemCp
                $cpSource = 'win32_GetOEMCP'
            }
        } catch {}
    }
    if ($targetCp -le 0) {
        $targetCp = [System.Globalization.CultureInfo]::CurrentCulture.TextInfo.OEMCodePage
        $cpSource = 'CurrentCulture_OEMCodePage'
    }
    try {
        $enc = [System.Text.Encoding]::GetEncoding(
            $targetCp,
            [System.Text.EncoderFallback]::ExceptionFallback,
            [System.Text.DecoderFallback]::ExceptionFallback
        )
        $decoded = $enc.GetString($RawBytes)
        if ($decoded.IndexOf([char]0xFFFD) -ge 0) {
            return [ordered]@{ valid = $false; text = ''; encoding_name = ("cp{0}({1})" -f $targetCp, $cpSource); reason = 'replacement_char_detected' }
        }
        return [ordered]@{ valid = $true; text = $decoded; encoding_name = ("cp{0}({1})" -f $targetCp, $cpSource); reason = 'ok' }
    } catch {
        return [ordered]@{ valid = $false; text = ''; encoding_name = ("cp{0}({1})" -f $targetCp, $cpSource); reason = 'decode_failed' }
    }
}

function Parse-W32TmStatusOutput {
    param(
        [string]$Text,
        [bool]$EncodingValid = $true,
        [Nullable[DateTimeOffset]]$ReferenceUtc = $null
    )
    if (-not $EncodingValid -or [string]::IsNullOrWhiteSpace($Text) -or $Text.IndexOf([char]0xFFFD) -ge 0 -or $Text.IndexOf([char]0) -ge 0) {
        return [ordered]@{
            leap_indicator        = $null
            source                = $null
            stratum               = $null
            last_sync_time        = $null
            last_sync_time_parsed = $false
            last_sync_utc         = $null
            last_sync_age_hours   = $null
            poll_interval         = $null
            last_sync_err         = $null
            sync_state            = 'time_inconsistent'
            parse_status          = 'invalid_encoding_or_empty'
        }
    }
    $leapInd = $null
    $source = $null
    $stratum = $null
    $lastSync = $null
    $pollInterval = $null
    $lastError = $null
    foreach ($line in ($Text -split "`r?`n")) {
        if ($line -match '^\s*(?:Leap Indicator|(?:うるう|閏)インジケーター?)\s*[:：]\s*(.+?)\s*$') { $leapInd = $Matches[1].Trim() }
        elseif ($line -match '^\s*(?:Source|ソース)\s*[:：]\s*(.+?)\s*$') { $source = $Matches[1].Trim() }
        elseif ($line -match '^\s*(?:Stratum|階層)\s*[:：]\s*(.+?)\s*$') { $stratum = $Matches[1].Trim() }
        elseif ($line -match '^\s*(?:Last Successful Sync Time|最終正常同期時刻)\s*[:：]\s*(.+?)\s*$') { $lastSync = $Matches[1].Trim() }
        elseif ($line -match '^\s*(?:Poll Interval|ポーリング間隔)\s*[:：]\s*(.+?)\s*$') { $pollInterval = $Matches[1].Trim() }
        elseif ($line -match '^\s*(?:Last Sync Error|最終同期エラー)\s*[:：]\s*(.+?)\s*$') { $lastError = $Matches[1].Trim() }
    }

    $lastSyncParsed = $false
    $lastSyncUtc = $null
    $lastSyncAgeHours = $null
    if (-not [string]::IsNullOrWhiteSpace($lastSync) -and $lastSync -notmatch '(?i)^(unspecified|none|未指定|なし)$') {
        $dtParsed = [DateTime]::MinValue
        $okDt = [DateTime]::TryParse($lastSync, [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::AssumeLocal, [ref]$dtParsed)
        if (-not $okDt) {
            $okDt = [DateTime]::TryParse($lastSync, [Globalization.CultureInfo]::CurrentCulture, [Globalization.DateTimeStyles]::AssumeLocal, [ref]$dtParsed)
        }
        if ($okDt) {
            $lastSyncParsed = $true
            $lsDto = New-Object DateTimeOffset($dtParsed.ToUniversalTime(), [TimeSpan]::Zero)
            $lastSyncUtc = $lsDto.ToString('o')
            $refDto = if ($null -ne $ReferenceUtc) { $ReferenceUtc.Value.ToUniversalTime() } else { [DateTimeOffset]::UtcNow }
            $lastSyncAgeHours = [Math]::Round(($refDto - $lsDto).TotalHours, 2)
        }
    }

    $syncState = 'synchronized'
    $parseStatus = 'ok'
    if ([string]::IsNullOrWhiteSpace($source)) {
        $syncState = 'time_inconsistent'
        $parseStatus = 'source_missing'
    } elseif (-not [string]::IsNullOrWhiteSpace($leapInd) -and $leapInd -match '^3(?:\D|$)') {
        $syncState = 'unsynchronized_leap_indicator_3'
    } elseif ($source -match '(?i)Local CMOS Clock|Free-running System Clock|ローカル\s*CMOS') {
        $syncState = 'unsynchronized_local_cmos'
    } elseif ([string]::IsNullOrWhiteSpace($lastSync) -or $lastSync -match '(?i)^(unspecified|none|未指定|なし)$') {
        $syncState = 'unsynchronized_no_sync_time'
    } elseif (-not [string]::IsNullOrWhiteSpace($lastError) -and $lastError -notmatch '^0(?:\s*\([^)]*\))?$') {
        # Strictly distinguish leading 0 (with any localized parenthetical success description) from non-zero / 0x... errors
        $syncState = 'sync_error_reported'
    }
    return [ordered]@{
        leap_indicator        = $leapInd
        source                = $source
        stratum               = $stratum
        last_sync_time        = $lastSync
        last_sync_time_parsed = $lastSyncParsed
        last_sync_utc         = $lastSyncUtc
        last_sync_age_hours   = $lastSyncAgeHours
        poll_interval         = $pollInterval
        last_sync_err         = $lastError
        sync_state            = $syncState
        parse_status          = $parseStatus
    }
}

function Evaluate-DeliveryOptimizationItems {
    param(
        [AllowEmptyCollection()][object[]]$Items = @(),
        [Parameter(Mandatory = $true)][string]$PerfSnapStatus,
        $DownlinkBps = $null,
        $UplinkBps = $null,
        [string]$PerfSnapError = $null
    )
    $activeCount = 0
    $residualCount = 0
    $nonClearCount = 0
    $byState = [ordered]@{}
    foreach ($it in $Items) {
        if ($null -eq $it) { continue }
        $st = [string]$it.Status
        if ([string]::IsNullOrWhiteSpace($st)) { $st = 'Unknown' }
        if (-not $byState.Contains($st)) { $byState[$st] = 0 }
        $byState[$st] = [int]$byState[$st] + 1
        [long]$fSize = if ($null -ne $it.FileSize) { [long]$it.FileSize } else { 0 }
        [long]$bTot = if ($null -ne $it.TotalBytesDownloaded) { [long]$it.TotalBytesDownloaded } else { 0 }
        [int]$httpConn = if ($null -ne $it.HttpConnectionCount) { [int]$it.HttpConnectionCount } else { 0 }
        [int]$cacheConn = if ($null -ne $it.CacheServerConnectionCount) { [int]$it.CacheServerConnectionCount } else { 0 }
        if ($st -in @('Downloading', 'Queued', 'Connecting')) {
            $activeCount++
        } elseif ($st -eq 'Caching' -and $fSize -gt 0 -and $bTot -ge $fSize) {
            if ($httpConn -gt 0 -or $cacheConn -gt 0) {
                $residualCount++
            }
        } else {
            # Paused, Error, Created, incomplete Caching, Unknown, etc. must never be treated as ok_zero
            $nonClearCount++
        }
    }
    if ($PerfSnapStatus -ne 'ok') {
        $doStatus = $PerfSnapStatus
    } elseif ($activeCount -gt 0 -or $nonClearCount -gt 0 -or $residualCount -gt 0) {
        $doStatus = 'ok_present'
    } else {
        $doStatus = 'ok_zero'
    }
    return [ordered]@{
        status                              = $doStatus
        total_items_count                   = $Items.Count
        active_transfer_count               = $activeCount
        non_clear_item_count                = $nonClearCount
        completed_residual_connection_count = $residualCount
        by_state                            = $byState
        perf_snap_status                    = $PerfSnapStatus
        downlink_bps                        = $DownlinkBps
        uplink_bps                          = $UplinkBps
        error_message                       = $PerfSnapError
    }
}

function Evaluate-TargetPidIdentity {
    param(
        [Parameter(Mandatory = $true)][int]$TargetPid,
        [long]$CreationFt1 = 0,
        [long]$CreationFt2 = 0,
        [long]$SnapshotUtcFileTime = 0,
        [bool]$ReopenOk = $false,
        [int]$ReopenErr = 0,
        [string]$ImagePath = $null,
        [string]$OwnerSid = $null,
        [int]$OwnerErr = 0,
        $SessionId = $null,
        $ParentPid = $null,
        [string]$ReadErr = $null
    )
    $pidStatus = 'ok_present'
    $errOut = $ReadErr
    if (-not [string]::IsNullOrWhiteSpace($ReadErr)) {
        $pidStatus = 'error'
    } elseif ($CreationFt1 -le 0 -or ($SnapshotUtcFileTime -gt 0 -and $CreationFt1 -gt $SnapshotUtcFileTime)) {
        $pidStatus = 'identity_changed'
        $errOut = 'creation_filetime_out_of_snapshot_bounds'
    } elseif (-not $ReopenOk) {
        $pidStatus = if ($ReopenErr -eq 87) { 'identity_changed' } elseif ($ReopenErr -eq 5) { 'access_denied' } else { 'error' }
        $errOut = "reverify_open_failed_win32_$ReopenErr"
    } elseif ($CreationFt2 -ne $CreationFt1) {
        $pidStatus = 'identity_changed'
        $errOut = 'creation_filetime_changed_during_capture'
    } elseif ([string]::IsNullOrWhiteSpace($OwnerSid)) {
        $pidStatus = 'owner_unknown'
        $errOut = "owner_token_query_failed_win32_$OwnerErr"
    } elseif ([string]::IsNullOrWhiteSpace($ImagePath) -or $null -eq $SessionId -or $null -eq $ParentPid) {
        $pidStatus = 'identity_incomplete'
        $missing = @()
        if ([string]::IsNullOrWhiteSpace($ImagePath)) { $missing += 'image_path' }
        if ($null -eq $SessionId) { $missing += 'session_id' }
        if ($null -eq $ParentPid) { $missing += 'parent_pid' }
        $errOut = 'missing_identity_fields:' + ($missing -join ',')
    }
    return [ordered]@{
        pid               = $TargetPid
        status            = $pidStatus
        image_path        = $ImagePath
        creation_filetime = $(if ($CreationFt1 -gt 0) { [string]$CreationFt1 } else { $null })
        owner_sid         = $OwnerSid
        session_id        = $SessionId
        parent_pid        = $ParentPid
        error_message     = $errOut
    }
}

function Invoke-SystemQueriesInChild {
    # Runs all hang-prone PowerShell/COM/EventLog/SCM queries inside 1 isolated child process.
    # Each sub-query has its own try/catch and Stopwatch so one failure never masks another.
    $result = [ordered]@{}

    # 1. Boot Identity (Kernel-General/12 + Registry)
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    try {
        $cv = Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -ErrorAction Stop
        $evCmd = Test-SystemBuiltinCommandSource -CommandName 'Get-WinEvent' -ExpectedModuleName 'Microsoft.PowerShell.Diagnostics'
        if (-not $evCmd.available) { throw "untrusted_or_missing_Get-WinEvent:$($evCmd.reason)" }
        $bootEvent = Microsoft.PowerShell.Diagnostics\Get-WinEvent -FilterHashtable @{
            LogName      = 'System'
            ProviderName = 'Microsoft-Windows-Kernel-General'
            Id           = 12
        } -MaxEvents 1 -ErrorAction Stop
        [xml]$bootXml = $bootEvent.ToXml()
        $startNode = @($bootXml.Event.EventData.Data | Where-Object { $_.Name -eq 'StartTime' })
        if ($startNode.Count -ne 1 -or [string]::IsNullOrWhiteSpace($startNode[0].'#text')) {
            throw 'Kernel-General/12 StartTime missing'
        }
        $bootDto = [DateTimeOffset]::Parse($startNode[0].'#text', [Globalization.CultureInfo]::InvariantCulture)
        $bootFt = $bootDto.UtcDateTime.ToFileTimeUtc()
        $sw.Stop()
        $result['boot_identity'] = [ordered]@{
            status         = 'ok'
            method         = 'ChildPS51:Get-WinEvent(Kernel-General/12)+Registry'
            elapsed_ms     = [long]$sw.ElapsedMilliseconds
            boot_record_id = [long]$bootEvent.RecordId
            boot_filetime  = [string]$bootFt
            boot_utc       = $bootDto.ToUniversalTime().ToString('o')
            boot_jst       = (ConvertTo-JstString -Dto $bootDto)
            os_build       = [string]$cv.CurrentBuild
            os_ubr         = [string]$cv.UBR
            product_name   = [string]$cv.ProductName
            error_message  = $null
        }
    } catch {
        $sw.Stop()
        $result['boot_identity'] = [ordered]@{
            status         = (Get-ErrorCategory -ErrorRecord $_)
            method         = 'ChildPS51:Get-WinEvent(Kernel-General/12)+Registry'
            elapsed_ms     = [long]$sw.ElapsedMilliseconds
            boot_record_id = $null
            boot_filetime  = $null
            boot_utc       = $null
            boot_jst       = $null
            os_build       = $null
            os_ubr         = $null
            product_name   = $null
            error_message  = $_.Exception.Message
        }
    }

    $bootRecId = $result['boot_identity'].boot_record_id

    # 2. Windows Update State (7 services + WindowsUpdateClient latest event)
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $svcNames = @('wuauserv', 'BITS', 'DoSvc', 'UsoSvc', 'WaaSMedicSvc', 'TrustedInstaller', 'W32Time')
    $services = @()
    $wuFailure = $false
    $svcCmd = Test-SystemBuiltinCommandSource -CommandName 'Get-Service' -ExpectedModuleName 'Microsoft.PowerShell.Management'
    foreach ($name in $svcNames) {
        if (-not $svcCmd.available) {
            $wuFailure = $true
            $services += [ordered]@{ name = $name; state = $null; status = 'error'; error = $svcCmd.reason }
            continue
        }
        try {
            $s = Microsoft.PowerShell.Management\Get-Service -Name $name -ErrorAction Stop
            $services += [ordered]@{ name = $s.Name; state = [string]$s.Status; status = 'ok' }
        } catch {
            $cat = Get-ErrorCategory -ErrorRecord $_
            $wuFailure = $true
            $services += [ordered]@{ name = $name; state = $null; status = $cat; error = $_.Exception.Message }
        }
    }
    $latestWu = $null
    $wuEventStatus = 'ok_zero'
    $wuEventErr = $null
    $evCmd = Test-SystemBuiltinCommandSource -CommandName 'Get-WinEvent' -ExpectedModuleName 'Microsoft.PowerShell.Diagnostics'
    if (-not $evCmd.available) {
        $wuEventStatus = 'error'
        $wuEventErr = $evCmd.reason
        $wuFailure = $true
    } else {
        try {
            $ev = Microsoft.PowerShell.Diagnostics\Get-WinEvent -FilterHashtable @{
                LogName      = 'System'
                ProviderName = 'Microsoft-Windows-WindowsUpdateClient'
            } -MaxEvents 1 -ErrorAction Stop
            if ($null -ne $ev) {
                $wuEventStatus = 'ok_present'
                $latestWu = [ordered]@{
                    record_id       = [long]$ev.RecordId
                    event_id        = [int]$ev.Id
                    utc             = $ev.TimeCreated.ToUniversalTime().ToString('o')
                    in_current_boot = $(if ($null -ne $bootRecId) { ([long]$ev.RecordId -ge [long]$bootRecId) } else { $null })
                }
            }
        } catch {
            if (Test-IsNoMatchingEventsError -ErrorRecord $_) {
                $wuEventStatus = 'ok_zero'
            } else {
                $wuEventStatus = (Get-ErrorCategory -ErrorRecord $_)
                $wuEventErr = $_.Exception.Message
                $wuFailure = $true
            }
        }
    }
    $sw.Stop()
    $result['windows_update_state'] = [ordered]@{
        status               = $(if ($wuFailure) { 'error' } else { 'ok' })
        method               = 'ChildPS51:Get-Service+Get-WinEvent(WindowsUpdateClient)'
        elapsed_ms           = [long]$sw.ElapsedMilliseconds
        services             = $services
        latest_wu_event      = $latestWu
        latest_wu_event_stat = $wuEventStatus
        error_message        = $wuEventErr
    }

    # 3. Time Sync recent events (W32Time service state reused from above)
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $w32SvcRec = @($services | Where-Object { $_.name -eq 'W32Time' })
    $w32SvcState = if ($w32SvcRec.Count -gt 0) { $w32SvcRec[0].state } else { $null }
    $recentEvents = [ordered]@{}
    $timeEventsAnyErr = $false
    foreach ($spec in @(
        @{ key = 'time_service_35'; provider = 'Microsoft-Windows-Time-Service'; id = 35 },
        @{ key = 'time_service_158'; provider = 'Microsoft-Windows-Time-Service'; id = 158 },
        @{ key = 'kernel_general_1'; provider = 'Microsoft-Windows-Kernel-General'; id = 1 }
    )) {
        if (-not $evCmd.available) {
            $timeEventsAnyErr = $true
            $recentEvents[$spec.key] = [ordered]@{ status = 'error'; record_id = $null; utc = $null; in_current_boot = $null; error_message = $evCmd.reason }
            continue
        }
        try {
            $ev = Microsoft.PowerShell.Diagnostics\Get-WinEvent -FilterHashtable @{ LogName = 'System'; ProviderName = $spec.provider; Id = $spec.id } -MaxEvents 1 -ErrorAction Stop
            $recentEvents[$spec.key] = [ordered]@{
                status          = 'ok_present'
                record_id       = [long]$ev.RecordId
                utc             = $ev.TimeCreated.ToUniversalTime().ToString('o')
                in_current_boot = $(if ($null -ne $bootRecId) { ([long]$ev.RecordId -ge [long]$bootRecId) } else { $null })
                error_message   = $null
            }
        } catch {
            if (Test-IsNoMatchingEventsError -ErrorRecord $_) {
                $recentEvents[$spec.key] = [ordered]@{ status = 'ok_zero'; record_id = $null; utc = $null; in_current_boot = $null; error_message = $null }
            } else {
                $timeEventsAnyErr = $true
                $recentEvents[$spec.key] = [ordered]@{
                    status          = (Get-ErrorCategory -ErrorRecord $_)
                    record_id       = $null
                    utc             = $null
                    in_current_boot = $null
                    error_message   = $_.Exception.Message
                }
            }
        }
    }
    $sw.Stop()
    $result['time_sync_events'] = [ordered]@{
        w32time_service_state = $w32SvcState
        events_any_error      = $timeEventsAnyErr
        elapsed_ms            = [long]$sw.ElapsedMilliseconds
        recent_events         = $recentEvents
    }

    # 4. BITS (AllUsers)
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $bitsCmd = Test-SystemBuiltinCommandSource -CommandName 'Get-BitsTransfer' -ExpectedModuleName 'BitsTransfer'
    if (-not $bitsCmd.available) {
        $sw.Stop()
        $result['bits_jobs'] = [ordered]@{
            status            = $(if ($bitsCmd.reason -eq 'command_not_found') { 'not_supported' } else { 'error' })
            elapsed_ms        = [long]$sw.ElapsedMilliseconds
            total_count       = $null
            active_count      = $null
            by_state          = $null
            bytes_transferred = $null
            bytes_total       = $null
            error_message     = $bitsCmd.reason
        }
    } else {
        try {
            $jobs = @(BitsTransfer\Get-BitsTransfer -AllUsers -ErrorAction Stop)
            $byState = [ordered]@{}
            $activeStates = @('Transferring', 'Connecting', 'Queued', 'TransientError')
            $activeCount = 0
            [long]$bytesXfer = 0
            [long]$bytesTot = 0
            foreach ($j in $jobs) {
                $st = [string]$j.JobState
                if (-not $byState.Contains($st)) { $byState[$st] = 0 }
                $byState[$st] = [int]$byState[$st] + 1
                if ($activeStates -contains $st) { $activeCount++ }
                if ($null -ne $j.BytesTransferred -and $j.BytesTransferred -ge 0) { $bytesXfer += [long]$j.BytesTransferred }
                if ($null -ne $j.BytesTotal -and $j.BytesTotal -ge 0 -and $j.BytesTotal -lt [Int64]::MaxValue) { $bytesTot += [long]$j.BytesTotal }
            }
            $sw.Stop()
            $result['bits_jobs'] = [ordered]@{
                status            = $(if ($jobs.Count -eq 0) { 'ok_zero' } else { 'ok_present' })
                elapsed_ms        = [long]$sw.ElapsedMilliseconds
                total_count       = $jobs.Count
                active_count      = $activeCount
                by_state          = $byState
                bytes_transferred = $bytesXfer
                bytes_total       = $bytesTot
                error_message     = $null
            }
        } catch {
            $sw.Stop()
            $result['bits_jobs'] = [ordered]@{
                status            = (Get-ErrorCategory -ErrorRecord $_)
                elapsed_ms        = [long]$sw.ElapsedMilliseconds
                total_count       = $null
                active_count      = $null
                by_state          = $null
                bytes_transferred = $null
                bytes_total       = $null
                error_message     = $_.Exception.Message
            }
        }
    }

    # 5. Delivery Optimization (Status + PerfSnap)
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $doCmd = Test-SystemBuiltinCommandSource -CommandName 'Get-DeliveryOptimizationStatus' -ExpectedModuleName 'DeliveryOptimization'
    if (-not $doCmd.available) {
        $sw.Stop()
        $result['delivery_optimization'] = [ordered]@{
            status                              = $(if ($doCmd.reason -eq 'command_not_found') { 'not_supported' } else { 'error' })
            elapsed_ms                          = [long]$sw.ElapsedMilliseconds
            total_items_count                   = $null
            active_transfer_count               = $null
            non_clear_item_count                = $null
            completed_residual_connection_count = $null
            by_state                            = $null
            perf_snap_status                    = 'not_executed'
            downlink_bps                        = $null
            uplink_bps                          = $null
            error_message                       = $doCmd.reason
        }
    } else {
        try {
            $items = @(DeliveryOptimization\Get-DeliveryOptimizationStatus -ErrorAction Stop)
            $downBps = $null
            $upBps = $null
            $perfStatus = 'ok'
            $perfErr = $null
            $perfCmd = Test-SystemBuiltinCommandSource -CommandName 'Get-DeliveryOptimizationPerfSnap' -ExpectedModuleName 'DeliveryOptimization'
            if (-not $perfCmd.available) {
                $perfStatus = $(if ($perfCmd.reason -eq 'command_not_found') { 'not_supported' } else { 'error' })
                $perfErr = 'perfsnap_' + $perfCmd.reason
            } else {
                try {
                    $perf = DeliveryOptimization\Get-DeliveryOptimizationPerfSnap -ErrorAction Stop
                    if ($null -ne $perf) {
                        if ($perf.PSObject.Properties['DownlinkUsageBps']) { $downBps = [long]$perf.DownlinkUsageBps }
                        if ($perf.PSObject.Properties['UplinkUsageBps']) { $upBps = [long]$perf.UplinkUsageBps }
                    }
                } catch {
                    $perfStatus = (Get-ErrorCategory -ErrorRecord $_)
                    $perfErr = 'perfsnap_failed: ' + $_.Exception.Message
                }
            }
            $doEval = Evaluate-DeliveryOptimizationItems -Items $items -PerfSnapStatus $perfStatus -DownlinkBps $downBps -UplinkBps $upBps -PerfSnapError $perfErr
            $sw.Stop()
            $doEval['elapsed_ms'] = [long]$sw.ElapsedMilliseconds
            $result['delivery_optimization'] = $doEval
        } catch {
            $sw.Stop()
            $result['delivery_optimization'] = [ordered]@{
                status                              = (Get-ErrorCategory -ErrorRecord $_)
                elapsed_ms                          = [long]$sw.ElapsedMilliseconds
                total_items_count                   = $null
                active_transfer_count               = $null
                non_clear_item_count                = $null
                completed_residual_connection_count = $null
                by_state                            = $null
                perf_snap_status                    = 'not_executed'
                downlink_bps                        = $null
                uplink_bps                          = $null
                error_message                       = $_.Exception.Message
            }
        }
    }

    return $result
}

function Invoke-InternalChildTask {
    param(
        [string]$Mode,
        [string]$OutFile
    )
    $elev = Get-ElevationContext
    if (-not $elev.is_elevated) {
        Write-FatalErrorAndExit -Message 'Child mode requires elevated Administrator privileges.' -Code 1
    }
    $selfPath = $PSCommandPath
    $scriptCheck = Test-ScriptPathBoundary -CandidateScriptPath $selfPath
    if (-not $scriptCheck.valid) {
        Write-FatalErrorAndExit -Message ("Child script trust check failed ({0})" -f $scriptCheck.reason) -Code 1
    }
    $rootCheck = Test-AdminPreflightOutputRoot -CandidatePath $script:FIXED_OUTPUT_ROOT
    if (-not $rootCheck.valid) {
        Write-FatalErrorAndExit -Message ("Child output root check failed ({0})" -f $rootCheck.reason) -Code 1
    }
    $aclCheck = Test-OutputAclTrustBoundary -DirectoryPath $rootCheck.full_path
    if (-not $aclCheck.valid) {
        Write-FatalErrorAndExit -Message ("Child output ACL check failed ({0})" -f $aclCheck.reason) -Code 1
    }
    $outFull = [IO.Path]::GetFullPath($OutFile)
    $fixedPrefix = [IO.Path]::GetFullPath($script:FIXED_OUTPUT_ROOT).TrimEnd('\') + '\'
    if (-not $outFull.StartsWith($fixedPrefix, [System.StringComparison]::OrdinalIgnoreCase) -or $outFull -notmatch '\.staging\\child-system_queries-[0-9a-f]{6}\.json$') {
        Write-FatalErrorAndExit -Message ("Unsafe child output file path: {0}" -f $OutFile) -Code 1
    }
    if ($Mode -ne 'system_queries') {
        Write-FatalErrorAndExit -Message ("Unsupported InternalChildMode: {0}" -f $Mode) -Code 1
    }
    $payload = Invoke-SystemQueriesInChild
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($outFull, (ConvertTo-Json -InputObject $payload -Depth 7 -Compress), $utf8NoBom)
    exit 0
}

function Read-PendingRebootState {
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $keys = @(
        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending',
        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired',
        'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\PendingFileRenameOperations',
        'HKLM:\SOFTWARE\Microsoft\Updates\UpdateExeVolatile'
    )
    $entries = @()
    $anyPending = $false
    $allSucceeded = $true
    $worstError = $null
    foreach ($k in $keys) {
        try {
            if ($k -match '\\(PendingFileRenameOperations|UpdateExeVolatile)$') {
                $parentKey = Split-Path -Parent $k
                $valName = Split-Path -Leaf $k
                $item = Get-ItemProperty -LiteralPath $parentKey -Name $valName -ErrorAction Stop
                $val = $item.$valName
                $present = ($null -ne $val -and (($val -is [int] -and $val -ne 0) -or ($val -isnot [int] -and @($val).Count -gt 0)))
                if ($present) { $anyPending = $true }
                $entries += [ordered]@{ key = $k; present = $present; status = $(if ($present) { 'ok_present' } else { 'ok_zero' }) }
            } else {
                $exists = Test-Path -LiteralPath $k -ErrorAction Stop
                if ($exists) { $anyPending = $true }
                $entries += [ordered]@{ key = $k; present = $exists; status = $(if ($exists) { 'ok_present' } else { 'ok_zero' }) }
            }
        } catch [System.Management.Automation.PSArgumentException] {
            $entries += [ordered]@{ key = $k; present = $false; status = 'ok_zero' }
        } catch {
            $cat = Get-ErrorCategory -ErrorRecord $_
            if ($_.Exception -is [System.IO.FileNotFoundException] -or $_.Exception -is [System.IO.DirectoryNotFoundException] -or [string]$_.FullyQualifiedErrorId -like 'PathNotFound*') {
                $entries += [ordered]@{ key = $k; present = $false; status = 'ok_zero' }
            } else {
                $allSucceeded = $false
                if ($null -eq $worstError) { $worstError = $cat }
                $entries += [ordered]@{ key = $k; present = $null; status = $cat; error = $_.Exception.Message }
            }
        }
    }
    $sw.Stop()
    $overall = if (-not $allSucceeded) { 'indeterminate_partial_checks' } elseif ($anyPending) { 'pending_detected' } else { 'none_detected_all_checked' }
    $status = if (-not $allSucceeded) { $worstError } elseif ($anyPending) { 'ok_present' } else { 'ok_zero' }
    return [ordered]@{
        status        = $status
        overall       = $overall
        method        = 'RegistryDirectRead(4keys)'
        elapsed_ms    = [long]$sw.ElapsedMilliseconds
        keys          = $entries
        error_message = $(if ($allSucceeded) { $null } else { 'one_or_more_pending_reboot_keys_failed' })
    }
}

function Read-UpdateWorkers {
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $primaryNames = @('TiWorker', 'TrustedInstaller', 'MoUsoCoreWorker', 'UsoClient', 'WaaSMedicAgent', 'wuauclt')
    $auxNames = @('MicrosoftEdgeUpdate', 'MsMpEng')
    $procs = @()
    try {
        $procs = [Diagnostics.Process]::GetProcesses()
        if ($procs.Count -gt 4096) {
            throw 'process_scan_limit_exceeded'
        }
        $primaryMatched = @()
        $auxMatched = @()
        $partialPropFailures = 0
        foreach ($p in $procs) {
            $pname = $null
            try { $pname = $p.ProcessName } catch { continue }
            $isPrimary = ($primaryNames -contains $pname)
            $isAux = ($auxNames -contains $pname)
            if (-not $isPrimary -and -not $isAux) { continue }
            $pId = $null
            $pSess = $null
            $pWs = $null
            $pPriv = $null
            $pFt = $null
            $propFailed = $false
            try { $pId = [int]$p.Id } catch { $propFailed = $true }
            try { $pSess = [int]$p.SessionId } catch { $propFailed = $true }
            try { $pWs = [long]$p.WorkingSet64 } catch { $propFailed = $true }
            try { $pPriv = [long]$p.PrivateMemorySize64 } catch { $propFailed = $true }
            try { $pFt = [string]($p.StartTime.ToUniversalTime().ToFileTimeUtc()) } catch { $propFailed = $true }
            if ($propFailed) { $partialPropFailures++ }
            $rec = [ordered]@{
                pid               = $pId
                name              = $pname
                session_id        = $pSess
                working_set_bytes = $pWs
                private_bytes     = $pPriv
                creation_filetime = $pFt
            }
            if ($isPrimary) { $primaryMatched += $rec } else { $auxMatched += $rec }
        }
        $sw.Stop()
        return [ordered]@{
            status                     = $(if ($primaryMatched.Count -eq 0) { 'ok_zero' } else { 'ok_present' })
            method                     = 'Diagnostics.Process.GetProcesses(PerProcessProtected)'
            elapsed_ms                 = [long]$sw.ElapsedMilliseconds
            active_update_worker_count = $primaryMatched.Count
            update_workers             = $primaryMatched
            resident_auxiliary_count   = $auxMatched.Count
            resident_auxiliary_workers = $auxMatched
            partial_property_failures  = $partialPropFailures
            error_message              = $null
        }
    } catch {
        $sw.Stop()
        return [ordered]@{
            status                     = (Get-ErrorCategory -ErrorRecord $_)
            method                     = 'Diagnostics.Process.GetProcesses(PerProcessProtected)'
            elapsed_ms                 = [long]$sw.ElapsedMilliseconds
            active_update_worker_count = $null
            update_workers             = $null
            resident_auxiliary_count   = $null
            resident_auxiliary_workers = $null
            partial_property_failures  = $null
            error_message              = $_.Exception.Message
        }
    } finally {
        foreach ($p in $procs) {
            try { $p.Dispose() } catch {}
        }
    }
}

function Read-TimeSyncState {
    param(
        [Parameter(Mandatory = $true)][int]$BudgetMs,
        [Parameter(Mandatory = $true)]$ChildTimeEvents,
        [string]$BootUtc = $null
    )
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $svcState = if ($null -ne $ChildTimeEvents) { $ChildTimeEvents.w32time_service_state } else { $null }
    $recentEvents = if ($null -ne $ChildTimeEvents) { $ChildTimeEvents.recent_events } else { $null }
    $eventsAnyErr = if ($null -ne $ChildTimeEvents) { [bool]$ChildTimeEvents.events_any_error } else { $true }

    if ($BudgetMs -le 0) {
        $sw.Stop()
        return [ordered]@{
            status                     = 'timeout'
            sync_state                 = 'timeout'
            method                     = 'w32tm(child_oem_bytes)+ChildPS51(W32Time+Events)'
            elapsed_ms                 = [long]$sw.ElapsedMilliseconds
            w32time_service_state      = $svcState
            child_killed               = $false
            child_exited_confirmed     = $true
            job_assigned               = $false
            job_terminated             = $false
            job_assign_win32_error     = 0
            residual_process_suspected = $false
            recent_events              = $recentEvents
            error_message              = 'overall_deadline_exceeded_before_w32tm'
        }
    }

    $sys32 = [Environment]::GetFolderPath([Environment+SpecialFolder]::System)
    $w32Exe = Join-Path $sys32 'w32tm.exe'
    $rep = Test-PathHasReparsePoint -FullPath $w32Exe
    if ($rep.has_reparse -or (-not (Test-Path -LiteralPath $w32Exe -PathType Leaf))) {
        $sw.Stop()
        return [ordered]@{
            status                     = 'error'
            sync_state                 = 'time_inconsistent'
            method                     = 'w32tm(child_oem_bytes)+ChildPS51(W32Time+Events)'
            elapsed_ms                 = [long]$sw.ElapsedMilliseconds
            w32time_service_state      = $svcState
            residual_process_suspected = $false
            recent_events              = $recentEvents
            error_message              = 'w32tm_exe_missing_or_reparse_rejected'
        }
    }

    $run = Invoke-BoundedChildProcess -FilePath $w32Exe -Arguments '/query /status' -TotalBudgetMs $BudgetMs -CaptureRawBytes
    $sw.Stop()
    if ($run.timed_out) {
        return [ordered]@{
            status                     = 'timeout'
            sync_state                 = 'timeout'
            method                     = 'w32tm(child_oem_bytes)+ChildPS51(W32Time+Events)'
            elapsed_ms                 = [long]$sw.ElapsedMilliseconds
            w32time_service_state      = $svcState
            child_killed               = $run.child_killed
            child_exited_confirmed     = $run.child_exited_confirmed
            job_assigned               = $run.job_assigned
            job_terminated             = $run.job_terminated
            job_assign_win32_error     = $run.job_assign_win32_error
            residual_process_suspected = $run.residual_process_suspected
            recent_events              = $recentEvents
            error_message              = "w32tm_timeout_${BudgetMs}ms"
        }
    }
    if ($run.output_limit_exceeded) {
        return [ordered]@{
            status                     = 'error'
            sync_state                 = 'time_inconsistent'
            method                     = 'w32tm(child_oem_bytes)+ChildPS51(W32Time+Events)'
            elapsed_ms                 = [long]$sw.ElapsedMilliseconds
            w32time_service_state      = $svcState
            job_assigned               = $run.job_assigned
            job_terminated             = $run.job_terminated
            job_assign_win32_error     = $run.job_assign_win32_error
            residual_process_suspected = $false
            recent_events              = $recentEvents
            error_message              = $run.output_limit_reason
        }
    }
    $decOut = Decode-W32TmOutputBytes -RawBytes $run.stdout_bytes
    $decErr = Decode-W32TmOutputBytes -RawBytes $run.stderr_bytes
    if ($run.exit_code -ne 0) {
        $cat = if ($svcState -eq 'Stopped') { 'service_stopped' } else { 'error' }
        $errMsg = if ($decErr.valid -and (-not [string]::IsNullOrWhiteSpace($decErr.text))) { $decErr.text.Trim() } else { "w32tm_exit_$($run.exit_code)" }
        return [ordered]@{
            status                     = $(if ($eventsAnyErr) { 'error' } elseif ($svcState -eq 'Stopped') { 'ok_present' } else { 'error' })
            sync_state                 = $cat
            method                     = 'w32tm(child_oem_bytes)+ChildPS51(W32Time+Events)'
            elapsed_ms                 = [long]$sw.ElapsedMilliseconds
            w32time_service_state      = $svcState
            w32tm_exit_code            = $run.exit_code
            output_encoding            = $decOut.encoding_name
            job_assigned               = $run.job_assigned
            job_assign_win32_error     = $run.job_assign_win32_error
            residual_process_suspected = $false
            recent_events              = $recentEvents
            error_message              = $errMsg
        }
    }
    $parsed = Parse-W32TmStatusOutput -Text $decOut.text -EncodingValid $decOut.valid
    $lastSyncOlderThanBoot = $false
    if ($parsed.last_sync_time_parsed -and (-not [string]::IsNullOrWhiteSpace($BootUtc))) {
        try {
            $lsDt = [DateTimeOffset]::Parse($parsed.last_sync_utc, [Globalization.CultureInfo]::InvariantCulture)
            $bDt = [DateTimeOffset]::Parse($BootUtc, [Globalization.CultureInfo]::InvariantCulture)
            if ($lsDt -lt $bDt) { $lastSyncOlderThanBoot = $true }
        } catch {}
    }
    $ev35InCurrentBoot = $null
    $ev35Field = Get-RecordField -Record $recentEvents -Name 'time_service_35'
    if ($ev35Field.found -and $null -ne $ev35Field.value) {
        $ev35StatusField = Get-RecordField -Record $ev35Field.value -Name 'status'
        if ($ev35StatusField.found -and $ev35StatusField.value -eq 'ok_present') {
            $ev35BootField = Get-RecordField -Record $ev35Field.value -Name 'in_current_boot'
            if ($ev35BootField.found) {
                $ev35InCurrentBoot = $ev35BootField.value
            }
        }
    }
    # A2-FIND-04: Decode failure is an acquisition error (exit 3 INCOMPLETE_FAIL_CLOSED), never ok_present (exit 2).
    $finalStatus = if ($eventsAnyErr -or (-not $decOut.valid)) { 'error' } elseif ($parsed.sync_state -eq 'synchronized') { 'ok' } else { 'ok_present' }
    return [ordered]@{
        status                     = $finalStatus
        sync_state                 = $parsed.sync_state
        parse_status               = $parsed.parse_status
        output_encoding            = $decOut.encoding_name
        method                     = 'w32tm(child_oem_bytes)+ChildPS51(W32Time+Events)'
        elapsed_ms                 = [long]$sw.ElapsedMilliseconds
        w32time_service_state      = $svcState
        leap_indicator             = $parsed.leap_indicator
        source                     = $parsed.source
        stratum                    = $parsed.stratum
        last_sync_time             = $parsed.last_sync_time
        last_sync_time_parsed      = $parsed.last_sync_time_parsed
        last_sync_utc              = $parsed.last_sync_utc
        last_sync_age_hours        = $parsed.last_sync_age_hours
        last_sync_older_than_boot  = $lastSyncOlderThanBoot
        event35_in_current_boot    = $ev35InCurrentBoot
        poll_interval              = $parsed.poll_interval
        last_sync_err              = $parsed.last_sync_err
        job_assigned               = $run.job_assigned
        job_assign_win32_error     = $run.job_assign_win32_error
        residual_process_suspected = $false
        recent_events              = $recentEvents
        error_message              = $(if ($eventsAnyErr) { 'one_or_more_time_sync_events_failed' } elseif (-not $decOut.valid) { 'w32tm_decode_' + $decOut.reason } else { $null })
    }
}

function Read-AdvisoryMemorySnapshot {
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    try {
        Initialize-NativeWin32
        $info = New-Object 'Evox2AdminPreflightNative+PerformanceInfo'
        $info.Size = [Runtime.InteropServices.Marshal]::SizeOf($info)
        if (-not [Evox2AdminPreflightNative]::GetPerformanceInfo([ref]$info, $info.Size)) {
            $err = [Runtime.InteropServices.Marshal]::GetLastWin32Error()
            throw "GetPerformanceInfo Win32 error $err"
        }
        $pageSize = $info.PageSize.ToUInt64()
        $total = [long]($info.PhysicalTotal.ToUInt64() * $pageSize)
        $avail = [long]($info.PhysicalAvailable.ToUInt64() * $pageSize)
        $commit = [long]($info.CommitTotal.ToUInt64() * $pageSize)
        $limit = [long]($info.CommitLimit.ToUInt64() * $pageSize)
        $sw.Stop()
        return [ordered]@{
            status                   = 'ok'
            method                   = 'Win32.GetPerformanceInfo'
            elapsed_ms               = [long]$sw.ElapsedMilliseconds
            replaces_m19             = $false
            clears_m19_hold          = $false
            physical_total_bytes     = $total
            physical_available_bytes = $avail
            commit_total_bytes       = $commit
            commit_limit_bytes       = $limit
            commit_headroom_bytes    = ($limit - $commit)
            error_message            = $null
        }
    } catch {
        $sw.Stop()
        return [ordered]@{
            status                   = 'error'
            method                   = 'Win32.GetPerformanceInfo'
            elapsed_ms               = [long]$sw.ElapsedMilliseconds
            replaces_m19             = $false
            clears_m19_hold          = $false
            physical_total_bytes     = $null
            physical_available_bytes = $null
            commit_total_bytes       = $null
            commit_limit_bytes       = $null
            commit_headroom_bytes    = $null
            error_message            = $_.Exception.Message
        }
    }
}

function Invoke-IsolatedSystemQueriesChild {
    param(
        [Parameter(Mandatory = $true)][string]$StagingDir,
        [Parameter(Mandatory = $true)][int]$BudgetMs,
        [Parameter(Mandatory = $true)][string]$ExpectedScriptSha256
    )
    if ($BudgetMs -le 0) {
        return [ordered]@{
            status                     = 'timeout'
            elapsed_ms                 = [long]0
            child_killed               = $false
            child_exited_confirmed     = $true
            residual_process_suspected = $false
            temp_cleanup_failed        = $false
            error_message              = 'overall_deadline_exceeded_before_system_queries'
            payload                    = $null
        }
    }
    if (-not [Environment]::Is64BitProcess) {
        return [ordered]@{
            status                     = 'error'
            elapsed_ms                 = [long]0
            child_killed               = $false
            child_exited_confirmed     = $true
            residual_process_suspected = $false
            temp_cleanup_failed        = $false
            error_message              = 'wow64_32bit_powershell_rejected'
            payload                    = $null
        }
    }
    $psExe = Join-Path $PSHOME 'powershell.exe'
    $sys32 = [Environment]::GetFolderPath([Environment+SpecialFolder]::System)
    $expectedPs = Join-Path $sys32 'WindowsPowerShell\v1.0\powershell.exe'
    if (-not ([IO.Path]::GetFullPath($psExe)).Equals([IO.Path]::GetFullPath($expectedPs), [System.StringComparison]::OrdinalIgnoreCase)) {
        return [ordered]@{
            status                     = 'error'
            elapsed_ms                 = [long]0
            child_killed               = $false
            child_exited_confirmed     = $true
            residual_process_suspected = $false
            temp_cleanup_failed        = $false
            error_message              = 'untrusted_powershell_exe_path'
            payload                    = $null
        }
    }
    $repPs = Test-PathHasReparsePoint -FullPath $psExe
    if ($repPs.has_reparse) {
        return [ordered]@{
            status                     = 'error'
            elapsed_ms                 = [long]0
            child_killed               = $false
            child_exited_confirmed     = $true
            residual_process_suspected = $false
            temp_cleanup_failed        = $false
            error_message              = 'powershell_exe_reparse_rejected'
            payload                    = $null
        }
    }
    $selfPath = $PSCommandPath
    if ((Get-FileSha256Lower -Path $selfPath) -cne $ExpectedScriptSha256) {
        return [ordered]@{
            status                     = 'error'
            elapsed_ms                 = [long]0
            child_killed               = $false
            child_exited_confirmed     = $true
            residual_process_suspected = $false
            temp_cleanup_failed        = $false
            error_message              = 'script_sha256_changed_before_child_launch'
            payload                    = $null
        }
    }

    $outFile = Join-Path $StagingDir ("child-system_queries-{0}.json" -f ([Guid]::NewGuid().ToString('N').Substring(0, 6)))
    $argStr = '-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "{0}" -InternalChildMode system_queries -InternalChildOutFile "{1}"' -f $selfPath, $outFile
    $retObj = $null
    $run = $null
    try {
        $run = Invoke-BoundedChildProcess -FilePath $psExe -Arguments $argStr -TotalBudgetMs $BudgetMs
        if ($run.timed_out) {
            $retObj = [ordered]@{
                status                     = 'timeout'
                elapsed_ms                 = $run.elapsed_ms
                child_killed               = $run.child_killed
                child_exited_confirmed     = $run.child_exited_confirmed
                job_assigned               = $run.job_assigned
                job_terminated             = $run.job_terminated
                job_assign_win32_error     = $run.job_assign_win32_error
                residual_process_suspected = $run.residual_process_suspected
                temp_cleanup_failed        = $false
                error_message              = "child_system_queries_timeout_${BudgetMs}ms"
                payload                    = $null
            }
        } elseif ($run.output_limit_exceeded) {
            $retObj = [ordered]@{
                status                     = 'error'
                elapsed_ms                 = $run.elapsed_ms
                child_killed               = $false
                child_exited_confirmed     = $true
                job_assigned               = $run.job_assigned
                job_terminated             = $run.job_terminated
                job_assign_win32_error     = $run.job_assign_win32_error
                residual_process_suspected = $false
                temp_cleanup_failed        = $false
                error_message              = $run.output_limit_reason
                payload                    = $null
            }
        } elseif ($run.exit_code -ne 0 -or (-not (Test-Path -LiteralPath $outFile))) {
            $retObj = [ordered]@{
                status                     = 'error'
                elapsed_ms                 = $run.elapsed_ms
                child_killed               = $false
                child_exited_confirmed     = $true
                job_assigned               = $run.job_assigned
                job_terminated             = $run.job_terminated
                job_assign_win32_error     = $run.job_assign_win32_error
                residual_process_suspected = $false
                temp_cleanup_failed        = $false
                error_message              = $(if (-not [string]::IsNullOrWhiteSpace($run.stderr)) { $run.stderr.Trim() } else { "child_exit_$($run.exit_code)" })
                payload                    = $null
            }
        } else {
            $raw = [System.IO.File]::ReadAllText($outFile, (New-Object System.Text.UTF8Encoding($false)))
            $parsed = ConvertFrom-Json -InputObject $raw
            $retObj = [ordered]@{
                status                     = 'ok'
                elapsed_ms                 = $run.elapsed_ms
                child_killed               = $false
                child_exited_confirmed     = $true
                job_assigned               = $run.job_assigned
                job_terminated             = $run.job_terminated
                job_assign_win32_error     = $run.job_assign_win32_error
                residual_process_suspected = $false
                temp_cleanup_failed        = $false
                error_message              = $null
                payload                    = $parsed
            }
        }
    } catch {
        $retObj = [ordered]@{
            status                     = 'error'
            elapsed_ms                 = $(if ($run) { $run.elapsed_ms } else { [long]0 })
            child_killed               = $false
            child_exited_confirmed     = $true
            job_assigned               = $(if ($run) { $run.job_assigned } else { $false })
            job_terminated             = $(if ($run) { $run.job_terminated } else { $false })
            job_assign_win32_error     = $(if ($run) { $run.job_assign_win32_error } else { 0 })
            residual_process_suspected = $false
            temp_cleanup_failed        = $false
            error_message              = 'child_output_parse_failed: ' + $_.Exception.Message
            payload                    = $null
        }
    } finally {
        if (Test-Path -LiteralPath $outFile) {
            try {
                [System.IO.File]::Delete($outFile)
            } catch {
                if ($null -ne $retObj) { $retObj['temp_cleanup_failed'] = $true }
            }
        }
    }
    return $retObj
}

function Read-SingleTargetPidNonCim {
    param(
        [Parameter(Mandatory = $true)][int]$TargetPid,
        [Parameter(Mandatory = $true)][long]$SnapshotUtcFileTime
    )
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    try {
        Initialize-NativeWin32
    } catch {
        $sw.Stop()
        return [ordered]@{
            pid               = $TargetPid
            status            = 'error'
            elapsed_ms        = [long]$sw.ElapsedMilliseconds
            image_path        = $null
            creation_filetime = $null
            owner_sid         = $null
            session_id        = $null
            parent_pid        = $null
            error_message     = 'pinvoke_init_failed: ' + $_.Exception.Message
        }
    }

    $uPid = [uint32]$TargetPid
    $hProc = [Evox2AdminPreflightNative]::OpenProcess([Evox2AdminPreflightNative]::PROCESS_QUERY_LIMITED_INFORMATION, $false, $uPid)
    if ($hProc -eq [IntPtr]::Zero) {
        $err = [Runtime.InteropServices.Marshal]::GetLastWin32Error()
        $sw.Stop()
        $st = if ($err -eq 87) { 'not_found' } elseif ($err -eq 5) { 'access_denied' } else { 'error' }
        return [ordered]@{
            pid               = $TargetPid
            status            = $st
            elapsed_ms        = [long]$sw.ElapsedMilliseconds
            image_path        = $null
            creation_filetime = $null
            owner_sid         = $null
            session_id        = $null
            parent_pid        = $null
            error_message     = "OpenProcess Win32 error $err"
        }
    }

    $creationFt1 = [long]0
    $imagePath = $null
    $sessionId = $null
    $ownerSid = $null
    $ownerErr = 0
    $parentPid = $null
    $readErr = $null

    try {
        $c = New-Object 'Evox2AdminPreflightNative+FILETIME'
        $e = New-Object 'Evox2AdminPreflightNative+FILETIME'
        $k = New-Object 'Evox2AdminPreflightNative+FILETIME'
        $u = New-Object 'Evox2AdminPreflightNative+FILETIME'
        if (-not [Evox2AdminPreflightNative]::GetProcessTimes($hProc, [ref]$c, [ref]$e, [ref]$k, [ref]$u)) {
            throw "GetProcessTimes Win32 error $([Runtime.InteropServices.Marshal]::GetLastWin32Error())"
        }
        $creationFt1 = [Evox2AdminPreflightNative]::FileTimeToInt64($c)

        $sb = New-Object System.Text.StringBuilder 2048
        [uint32]$cap = [uint32]$sb.Capacity
        if ([Evox2AdminPreflightNative]::QueryFullProcessImageNameW($hProc, 0, $sb, [ref]$cap)) {
            $imagePath = $sb.ToString()
        }

        [uint32]$sidOut = 0
        if ([Evox2AdminPreflightNative]::ProcessIdToSessionId($uPid, [ref]$sidOut)) {
            $sessionId = [int]$sidOut
        }

        $ownerSid = [Evox2AdminPreflightNative]::TryGetProcessOwnerSid($hProc, [ref]$ownerErr)

        [uint32]$ppidOut = 0
        if ([Evox2AdminPreflightNative]::TryGetParentPid($hProc, [ref]$ppidOut)) {
            $parentPid = [int]$ppidOut
        }
    } catch {
        $readErr = $_.Exception.Message
    } finally {
        [void][Evox2AdminPreflightNative]::CloseHandle($hProc)
    }

    [long]$creationFt2 = 0
    [int]$reopenErr = 0
    $reopenOk = [Evox2AdminPreflightNative]::TryGetCreationFileTime($uPid, [ref]$creationFt2, [ref]$reopenErr)

    $eval = Evaluate-TargetPidIdentity `
        -TargetPid $TargetPid `
        -CreationFt1 $creationFt1 `
        -CreationFt2 $creationFt2 `
        -SnapshotUtcFileTime $SnapshotUtcFileTime `
        -ReopenOk $reopenOk `
        -ReopenErr $reopenErr `
        -ImagePath $imagePath `
        -OwnerSid $ownerSid `
        -OwnerErr $ownerErr `
        -SessionId $sessionId `
        -ParentPid $parentPid `
        -ReadErr $readErr

    $sw.Stop()
    $eval['elapsed_ms'] = [long]$sw.ElapsedMilliseconds
    return $eval
}

function Resolve-OverallStatus {
    param(
        [Parameter(Mandatory = $true)]$Checks,
        [int]$PriorStagingResidualsCount = 0,
        [bool]$ChildTempCleanupFailed = $false
    )
    $failStatuses = @('error', 'timeout', 'access_denied', 'not_supported')
    $incompleteReasons = @()
    $attentionReasons = @()

    if ($Checks.boot_identity.status -ne 'ok') {
        $incompleteReasons += "boot_identity:$($Checks.boot_identity.status)"
    }
    if ($Checks.windows_update_state.status -in $failStatuses) {
        $incompleteReasons += "windows_update_state:$($Checks.windows_update_state.status)"
    }
    if ($Checks.pending_reboot.overall -eq 'indeterminate_partial_checks' -or $Checks.pending_reboot.status -in $failStatuses) {
        $incompleteReasons += "pending_reboot:$($Checks.pending_reboot.overall)"
    } elseif ($Checks.pending_reboot.status -eq 'ok_present') {
        $attentionReasons += 'pending_reboot_detected'
    }
    if ($Checks.bits_jobs.status -in $failStatuses -or $Checks.bits_jobs.residual_process_suspected) {
        $incompleteReasons += "bits_jobs:$($Checks.bits_jobs.status)"
    } elseif ($Checks.bits_jobs.status -eq 'ok_present') {
        $attentionReasons += "bits_jobs_present(total=$($Checks.bits_jobs.total_count),active=$($Checks.bits_jobs.active_count))"
    }
    if ($Checks.delivery_optimization.status -in $failStatuses -or $Checks.delivery_optimization.residual_process_suspected) {
        $incompleteReasons += "delivery_optimization:$($Checks.delivery_optimization.status)"
    } else {
        $doAttnAdded = $false
        if ($null -eq $Checks.delivery_optimization.total_items_count -or $null -eq $Checks.delivery_optimization.completed_residual_connection_count) {
            $incompleteReasons += 'delivery_optimization:counts_missing'
        } else {
            if ($null -ne $Checks.delivery_optimization.active_transfer_count -and $Checks.delivery_optimization.active_transfer_count -gt 0) {
                $attentionReasons += "do_active_transfers($($Checks.delivery_optimization.active_transfer_count))"
                $doAttnAdded = $true
            }
            if ($null -ne $Checks.delivery_optimization.non_clear_item_count -and $Checks.delivery_optimization.non_clear_item_count -gt 0) {
                $attentionReasons += "do_non_clear_items($($Checks.delivery_optimization.non_clear_item_count))"
                $doAttnAdded = $true
            }
            if ($Checks.delivery_optimization.completed_residual_connection_count -gt 0) {
                $attentionReasons += "do_completed_residual_connections($($Checks.delivery_optimization.completed_residual_connection_count))"
                $doAttnAdded = $true
            }
            if ($Checks.delivery_optimization.status -eq 'ok_present' -and (-not $doAttnAdded)) {
                $attentionReasons += 'delivery_optimization:ok_present_unclassified'
            } elseif ($Checks.delivery_optimization.status -notin @('ok_zero', 'ok_present')) {
                $incompleteReasons += "delivery_optimization:unknown_status($($Checks.delivery_optimization.status))"
            }
        }
    }
    if ($Checks.update_workers.status -in $failStatuses) {
        $incompleteReasons += "update_workers:$($Checks.update_workers.status)"
    } elseif ($Checks.update_workers.status -eq 'ok_present') {
        $attentionReasons += "update_workers_running($($Checks.update_workers.active_update_worker_count))"
    }
    $tsField = Get-RecordField -Record $Checks -Name 'time_sync'
    $tsObj = $tsField.value
    if (-not $tsField.found -or $null -eq $tsObj -or ($tsObj -is [string]) -or ($tsObj -is [ValueType])) {
        $incompleteReasons += 'time_sync:missing_or_invalid_record'
    } else {
        $tsStatusF = Get-RecordField -Record $tsObj -Name 'status'
        $tsResidF = Get-RecordField -Record $tsObj -Name 'residual_process_suspected'
        if (-not $tsStatusF.found -or [string]::IsNullOrWhiteSpace([string]$tsStatusF.value)) {
            $incompleteReasons += 'time_sync:status_missing'
        } elseif (($tsStatusF.value -in $failStatuses) -or ($tsResidF.found -and $tsResidF.value -eq $true)) {
            $incompleteReasons += "time_sync:$($tsStatusF.value)"
        } else {
            $syncStateF = Get-RecordField -Record $tsObj -Name 'sync_state'
            if (-not $syncStateF.found -or [string]::IsNullOrWhiteSpace([string]$syncStateF.value)) {
                $incompleteReasons += 'time_sync:sync_state_missing'
            } elseif ($syncStateF.value -ne 'synchronized') {
                $attentionReasons += "time_sync:$($syncStateF.value)"
            }

            $olderF = Get-RecordField -Record $tsObj -Name 'last_sync_older_than_boot'
            if (-not $olderF.found -or $null -eq $olderF.value -or ($olderF.value -isnot [bool])) {
                $incompleteReasons += 'time_sync:last_sync_older_than_boot_missing_or_invalid'
            } elseif ($olderF.value -eq $true) {
                $attentionReasons += 'time_sync:last_sync_older_than_boot'
            }

            $ev35F = Get-RecordField -Record $tsObj -Name 'event35_in_current_boot'
            if (-not $ev35F.found) {
                $incompleteReasons += 'time_sync:event35_in_current_boot_missing'
            } elseif ($ev35F.value -is [bool]) {
                if ($ev35F.value -eq $false) {
                    $attentionReasons += 'time_sync:event35_prior_boot_only'
                }
            } elseif ($null -eq $ev35F.value) {
                # Only allow null event35_in_current_boot when recent_events.time_service_35 explicitly reports ok_zero.
                $reF = Get-RecordField -Record $tsObj -Name 'recent_events'
                $ev35SubF = Get-RecordField -Record $reF.value -Name 'time_service_35'
                $ev35StF = Get-RecordField -Record $ev35SubF.value -Name 'status'
                if (-not ($ev35StF.found -and $ev35StF.value -eq 'ok_zero')) {
                    $incompleteReasons += 'time_sync:event35_in_current_boot_null_or_invalid'
                }
            } else {
                $incompleteReasons += 'time_sync:event35_in_current_boot_invalid_type'
            }
        }
    }
    if ($Checks.advisory_memory_snapshot.status -ne 'ok') {
        $incompleteReasons += "advisory_memory_snapshot:$($Checks.advisory_memory_snapshot.status)"
    }
    if ($Checks.target_pids.status -in $failStatuses) {
        $incompleteReasons += "target_pids:$($Checks.target_pids.status)"
    } elseif ($Checks.target_pids.items) {
        foreach ($tp in $Checks.target_pids.items) {
            if ($tp.status -in @('access_denied', 'error', 'timeout', 'owner_unknown', 'identity_incomplete')) {
                $incompleteReasons += "target_pid_$($tp.pid):$($tp.status)"
            } elseif ($tp.status -in @('not_found', 'identity_changed', 'ok_present')) {
                $attentionReasons += "target_pid_$($tp.pid):$($tp.status)"
            }
        }
    }
    if ($ChildTempCleanupFailed) {
        $incompleteReasons += 'child_temp_file_cleanup_failed'
    }
    if ($PriorStagingResidualsCount -gt 0) {
        $attentionReasons += "prior_staging_residuals($PriorStagingResidualsCount)"
    }

    if ($incompleteReasons.Count -gt 0) {
        return [ordered]@{
            overall_status     = 'INCOMPLETE_FAIL_CLOSED'
            exit_code          = 3
            incomplete_reasons = $incompleteReasons
            attention_reasons  = $attentionReasons
        }
    }
    if ($attentionReasons.Count -gt 0) {
        return [ordered]@{
            overall_status     = 'ATTENTION_REQUIRED'
            exit_code          = 2
            incomplete_reasons = @()
            attention_reasons  = $attentionReasons
        }
    }
    return [ordered]@{
        overall_status     = 'CLEAR_SNAPSHOT'
        exit_code          = 0
        incomplete_reasons = @()
        attention_reasons  = @()
    }
}

function ConvertTo-BoundedPreflightJson {
    param(
        [Parameter(Mandatory = $true)]$Document,
        [Parameter(Mandatory = $true)][int]$MaxBytes
    )
    $enc = New-Object System.Text.UTF8Encoding($false)
    $json = (ConvertTo-Json -InputObject $Document -Depth 8 -Compress) + "`n"
    $byteCount = $enc.GetByteCount($json)
    if ($byteCount -le $MaxBytes) {
        return [ordered]@{
            json_text  = $json
            byte_count = $byteCount
            exceeded   = $false
        }
    }
    # Never replace with CLEAR_SNAPSHOT or silently drop anomaly reasons when limit is exceeded.
    $fallback = [ordered]@{
        schema_version     = $script:SCHEMA_VERSION
        overall_status     = 'INCOMPLETE_OUTPUT_LIMIT'
        captured_at_utc    = $Document.capture_timing.finished_at_utc
        boot_filetime      = $Document.checks.boot_identity.boot_filetime
        output_bytes       = $byteCount
        max_output_bytes   = $MaxBytes
        incomplete_reasons = @($Document.incomplete_reasons)
        attention_reasons  = @($Document.attention_reasons)
        validity           = $Document.validity
        reason             = 'admin_preflight_json_exceeded_max_output_bytes'
    }
    $fbJson = (ConvertTo-Json -InputObject $fallback -Depth 6 -Compress) + "`n"
    if ($enc.GetByteCount($fbJson) -gt $MaxBytes) {
        $fallback['incomplete_reasons'] = @($Document.incomplete_reasons | Select-Object -First 8)
        $fallback['attention_reasons'] = @($Document.attention_reasons | Select-Object -First 8)
        $fallback['reasons_truncated'] = $true
        $fbJson = (ConvertTo-Json -InputObject $fallback -Depth 6 -Compress) + "`n"
    }
    return [ordered]@{
        json_text  = $fbJson
        byte_count = $enc.GetByteCount($fbJson)
        exceeded   = $true
    }
}

function Format-AdminPreflightSummary {
    param(
        [Parameter(Mandatory = $true)]$Document,
        [Parameter(Mandatory = $true)][bool]$JsonLimitExceeded
    )
    $lines = New-Object System.Collections.Generic.List[string]
    $lines.Add('# EVO-X2 Admin Preflight Summary')
    $lines.Add('')
    $lines.Add('- **overall_status**: `' + $Document.overall_status + '`')
    $lines.Add('- **captured_at_utc**: `' + $Document.capture_timing.finished_at_utc + '`')
    $lines.Add('- **captured_at_jst**: `' + $Document.capture_timing.finished_at_jst + '`')
    $lines.Add('- **boot_filetime**: `' + $(if ($Document.checks.boot_identity.boot_filetime) { $Document.checks.boot_identity.boot_filetime } else { 'UNAVAILABLE' }) + '` (RecordID `' + $(if ($Document.checks.boot_identity.boot_record_id) { $Document.checks.boot_identity.boot_record_id } else { 'UNAVAILABLE' }) + '`)')
    $lines.Add('- **freshness_notice**: Session-start freshness window is 30 minutes within the same boot. Do NOT treat this snapshot as ongoing safety proof, M-19 replacement, or GPU benchmark authorization.')
    $lines.Add('')
    $lines.Add('## Anomalies / Unconfirmed / HOLD Reasons')
    if ($JsonLimitExceeded) {
        $lines.Add('- `INCOMPLETE_OUTPUT_LIMIT`: admin-preflight.json exceeded MaxOutputBytes (' + $Document.max_output_bytes + ' B).')
    }
    if ($Document.incomplete_reasons.Count -eq 0 -and $Document.attention_reasons.Count -eq 0 -and (-not $JsonLimitExceeded)) {
        $lines.Add('- None observed in automated checks (operator checklist below still required).')
    } else {
        foreach ($r in $Document.incomplete_reasons) { $lines.Add('- [INCOMPLETE] `' + $r + '`') }
        foreach ($r in $Document.attention_reasons) { $lines.Add('- [ATTENTION] `' + $r + '`') }
    }
    $lines.Add('')
    $lines.Add('## Update / Transfer / Time Sync')
    $wuLatest = if ($Document.checks.windows_update_state.latest_wu_event) { "RecordID=$($Document.checks.windows_update_state.latest_wu_event.record_id),EventID=$($Document.checks.windows_update_state.latest_wu_event.event_id)" } else { $Document.checks.windows_update_state.latest_wu_event_stat }
    $lines.Add('- **Windows Update State**: status=`' + $Document.checks.windows_update_state.status + '`, latest_event=`' + $wuLatest + '`')
    $lines.Add('- **BITS (AllUsers)**: status=`' + $Document.checks.bits_jobs.status + '`, total=`' + $Document.checks.bits_jobs.total_count + '`, active=`' + $Document.checks.bits_jobs.active_count + '`')
    $lines.Add('- **Delivery Optimization**: status=`' + $Document.checks.delivery_optimization.status + '`, active=`' + $Document.checks.delivery_optimization.active_transfer_count + '`, non_clear=`' + $Document.checks.delivery_optimization.non_clear_item_count + '`, completed_residual=`' + $Document.checks.delivery_optimization.completed_residual_connection_count + '`, perfsnap=`' + $Document.checks.delivery_optimization.perf_snap_status + '`')
    $lines.Add('- **Update Workers**: status=`' + $Document.checks.update_workers.status + '`, active_primary=`' + $Document.checks.update_workers.active_update_worker_count + '`')
    $lines.Add('- **Pending Reboot**: status=`' + $Document.checks.pending_reboot.status + '`, overall=`' + $Document.checks.pending_reboot.overall + '`')
    $lines.Add('- **Time Sync**: status=`' + $Document.checks.time_sync.status + '`, sync_state=`' + $Document.checks.time_sync.sync_state + '`, leap=`' + $Document.checks.time_sync.leap_indicator + '`, source=`' + $Document.checks.time_sync.source + '`, last_sync_age_h=`' + $Document.checks.time_sync.last_sync_age_hours + '`, last_sync_err=`' + $Document.checks.time_sync.last_sync_err + '`')
    $lines.Add('- **Advisory RAM/Commit** (`replaces_m19=false`): status=`' + $Document.checks.advisory_memory_snapshot.status + '`, avail_bytes=`' + $Document.checks.advisory_memory_snapshot.physical_available_bytes + '`, commit_headroom_bytes=`' + $Document.checks.advisory_memory_snapshot.commit_headroom_bytes + '`')
    $lines.Add('')
    $lines.Add('## Target PID Verification (Non-CIM Identity Only; CommandLine Not Collected)')
    if ($Document.checks.target_pids.status -eq 'not_executed') {
        $lines.Add('- Not requested (`-TargetPids` empty).')
    } else {
        foreach ($tp in $Document.checks.target_pids.items) {
            $lines.Add(('- PID `{0}`: status=`{1}`, session=`{2}`, owner_sid=`{3}`, ft=`{4}`, ppid=`{5}`' -f $tp.pid, $tp.status, $tp.session_id, $tp.owner_sid, $tp.creation_filetime, $tp.parent_pid))
        }
    }
    $lines.Add('')
    $lines.Add('## Operator Confirmations Required (Not Mechanically Replaceable)')
    foreach ($op in $Document.operator_confirmations_required) {
        $lines.Add('- [ ] `' + $op.id + '`: ' + $op.description)
    }

    $enc = New-Object System.Text.UTF8Encoding($false)
    $text = ($lines -join "`n") + "`n"
    if ($enc.GetByteCount($text) -le $script:SUMMARY_TARGET_BYTES) {
        return $text
    }
    $compact = New-Object System.Collections.Generic.List[string]
    $compact.Add('# EVO-X2 Admin Preflight Summary (SUMMARY_COMPACTED_FOR_SIZE)')
    $compact.Add('- **overall_status**: `' + $Document.overall_status + '`')
    $compact.Add('- **captured_at_utc**: `' + $Document.capture_timing.finished_at_utc + '`')
    $compact.Add('- **notice**: Summary exceeded 16 KiB target; all incomplete/attention items are preserved below.')
    foreach ($r in $Document.incomplete_reasons) { $compact.Add('- [INCOMPLETE] `' + $r + '`') }
    foreach ($r in $Document.attention_reasons) { $compact.Add('- [ATTENTION] `' + $r + '`') }
    foreach ($op in $Document.operator_confirmations_required) { $compact.Add('- [ ] `' + $op.id + '`') }
    return ($compact -join "`n") + "`n"
}

# --- Entrypoint ---
if (-not [string]::IsNullOrWhiteSpace($InternalChildMode)) {
    Invoke-InternalChildTask -Mode $InternalChildMode -OutFile $InternalChildOutFile
    exit 0
}

# Deduplicate TargetPids preserving order (FIND-13)
$uniquePids = New-Object System.Collections.Generic.List[int]
foreach ($pVal in $TargetPids) {
    if (-not $uniquePids.Contains($pVal)) { $uniquePids.Add($pVal) }
}
if ($uniquePids.Count -gt $script:MAX_TARGET_PIDS) {
    Write-FatalErrorAndExit -Message ("TargetPids unique count ({0}) exceeds maximum allowed ({1})." -f $uniquePids.Count, $script:MAX_TARGET_PIDS) -Code 1
}

$elevCtx = Get-ElevationContext
if (-not $elevCtx.is_elevated) {
    Write-FatalErrorAndExit -Message 'Invoke-Evox2AdminPreflight.ps1 requires elevated Administrator privileges. Auto-elevation is disabled.' -Code 1
}

$scriptCheck = Test-ScriptPathBoundary -CandidateScriptPath $PSCommandPath
if (-not $scriptCheck.valid) {
    Write-FatalErrorAndExit -Message ("Script deployment trust check failed ({0}): {1}" -f $scriptCheck.reason, $PSCommandPath) -Code 1
}

$rootCheck = Test-AdminPreflightOutputRoot -CandidatePath $OutputRoot
if (-not $rootCheck.valid) {
    Write-FatalErrorAndExit -Message ("OutputRoot trust check failed ({0}): {1}" -f $rootCheck.reason, $OutputRoot) -Code 1
}

$aclCheck = Test-OutputAclTrustBoundary -DirectoryPath $rootCheck.full_path
if (-not $aclCheck.valid) {
    Write-FatalErrorAndExit -Message ("OutputRoot ACL/Owner trust boundary check failed ({0}). Auto-remediation is disabled; HOLD." -f $aclCheck.reason) -Code 1
}

$priorStaging = @(Get-ChildItem -LiteralPath $rootCheck.full_path -Directory -Filter '*.staging' -ErrorAction SilentlyContinue)
$priorStagingNames = @($priorStaging | Select-Object -First 8 | ForEach-Object { $_.Name })

$startDto = [DateTimeOffset]::UtcNow
$totalSw = [System.Diagnostics.Stopwatch]::StartNew()
$overallBudgetMs = $OverallTimeoutSeconds * 1000
$runStamp = [DateTime]::Now.ToString('yyyyMMdd-HHmmss')
$shortHex = ([Guid]::NewGuid().ToString('N')).Substring(0, 8)
$runId = "admin-preflight-{0}-{1}-{2}" -f $runStamp, $PID, $shortHex
$finalDir = Join-Path $rootCheck.full_path $runId
$stagingDir = $finalDir + '.staging'

if ((Test-Path -LiteralPath $finalDir) -or (Test-Path -LiteralPath $stagingDir)) {
    Write-FatalErrorAndExit -Message ("Output directory already exists (non-overwrite guard): {0}" -f $finalDir) -Code 1
}

try {
    New-Item -ItemType Directory -Path $stagingDir -ErrorAction Stop | Out-Null

    $pendingReboot = Read-PendingRebootState
    $updateWorkers = Read-UpdateWorkers
    $memSnap = Read-AdvisoryMemorySnapshot

    # Single isolated PS 5.1 child for all hang-prone EventLog/SCM/BITS/DO queries
    $remMs = $overallBudgetMs - [int]$totalSw.ElapsedMilliseconds
    $sysQueryBudgetMs = [Math]::Min($ItemTimeoutSeconds * 1000, $remMs)
    $sysChild = Invoke-IsolatedSystemQueriesChild -StagingDir $stagingDir -BudgetMs $sysQueryBudgetMs -ExpectedScriptSha256 $scriptCheck.script_sha

    if ($sysChild.status -eq 'ok' -and $null -ne $sysChild.payload) {
        $bootInfo = $sysChild.payload.boot_identity
        $wuState = $sysChild.payload.windows_update_state
        $childTimeEvents = $sysChild.payload.time_sync_events
        $bitsRaw = $sysChild.payload.bits_jobs
        $doRaw = $sysChild.payload.delivery_optimization
        $bitsCheck = [ordered]@{
            status                     = [string]$bitsRaw.status
            method                     = 'ChildPS51(system_queries):BitsTransfer\Get-BitsTransfer(-AllUsers)'
            elapsed_ms                 = [long]$bitsRaw.elapsed_ms
            total_count                = $bitsRaw.total_count
            active_count               = $bitsRaw.active_count
            by_state                   = $bitsRaw.by_state
            bytes_transferred          = $bitsRaw.bytes_transferred
            bytes_total                = $bitsRaw.bytes_total
            child_killed               = $false
            child_exited_confirmed     = $true
            residual_process_suspected = $false
            error_message              = $bitsRaw.error_message
        }
        $doCheck = [ordered]@{
            status                              = [string]$doRaw.status
            method                              = 'ChildPS51(system_queries):DeliveryOptimization\Get-Status+PerfSnap'
            elapsed_ms                          = [long]$doRaw.elapsed_ms
            total_items_count                   = $doRaw.total_items_count
            active_transfer_count               = $doRaw.active_transfer_count
            non_clear_item_count                = $doRaw.non_clear_item_count
            completed_residual_connection_count = $doRaw.completed_residual_connection_count
            by_state                            = $doRaw.by_state
            perf_snap_status                    = $doRaw.perf_snap_status
            downlink_bps                        = $doRaw.downlink_bps
            uplink_bps                          = $doRaw.uplink_bps
            child_killed                        = $false
            child_exited_confirmed              = $true
            residual_process_suspected          = $false
            error_message                       = $doRaw.error_message
        }
    } else {
        $bootInfo = [ordered]@{ status = $sysChild.status; method = 'ChildPS51(system_queries)'; elapsed_ms = $sysChild.elapsed_ms; boot_record_id = $null; boot_filetime = $null; error_message = $sysChild.error_message }
        $wuState = [ordered]@{ status = $sysChild.status; method = 'ChildPS51(system_queries)'; elapsed_ms = $sysChild.elapsed_ms; services = @(); latest_wu_event = $null; latest_wu_event_stat = $sysChild.status; error_message = $sysChild.error_message }
        $childTimeEvents = $null
        $bitsCheck = [ordered]@{
            status                     = $sysChild.status
            method                     = 'ChildPS51(system_queries):BitsTransfer\Get-BitsTransfer(-AllUsers)'
            elapsed_ms                 = $sysChild.elapsed_ms
            total_count                = $null
            active_count               = $null
            by_state                   = $null
            bytes_transferred          = $null
            bytes_total                = $null
            child_killed               = $sysChild.child_killed
            child_exited_confirmed     = $sysChild.child_exited_confirmed
            job_assigned               = $sysChild.job_assigned
            job_terminated             = $sysChild.job_terminated
            job_assign_win32_error     = $sysChild.job_assign_win32_error
            residual_process_suspected = $sysChild.residual_process_suspected
            error_message              = $sysChild.error_message
        }
        $doCheck = [ordered]@{
            status                              = $sysChild.status
            method                              = 'ChildPS51(system_queries):DeliveryOptimization\Get-Status+PerfSnap'
            elapsed_ms                          = $sysChild.elapsed_ms
            total_items_count                   = $null
            active_transfer_count               = $null
            non_clear_item_count                = $null
            completed_residual_connection_count = $null
            by_state                            = $null
            perf_snap_status                    = $sysChild.status
            downlink_bps                        = $null
            uplink_bps                          = $null
            child_killed                        = $sysChild.child_killed
            child_exited_confirmed              = $sysChild.child_exited_confirmed
            job_assigned                        = $sysChild.job_assigned
            job_terminated                      = $sysChild.job_terminated
            job_assign_win32_error              = $sysChild.job_assign_win32_error
            residual_process_suspected          = $sysChild.residual_process_suspected
            error_message                       = $sysChild.error_message
        }
    }

    $remMs = $overallBudgetMs - [int]$totalSw.ElapsedMilliseconds
    $w32BudgetMs = [Math]::Min($script:TIME_SYNC_HARD_TIMEOUT_MS, $remMs)
    $bootUtcF = Get-RecordField -Record $bootInfo -Name 'boot_utc'
    $bootUtcArg = if ($bootUtcF.found -and $null -ne $bootUtcF.value) { [string]$bootUtcF.value } else { $null }
    $timeSync = Read-TimeSyncState -BudgetMs $w32BudgetMs -ChildTimeEvents $childTimeEvents -BootUtc $bootUtcArg

    $targetPidResults = @()
    $targetPidStatus = 'not_executed'
    if ($uniquePids.Count -gt 0) {
        $snapFt = [DateTime]::UtcNow.ToFileTimeUtc()
        foreach ($tpId in $uniquePids) {
            if (($overallBudgetMs - [int]$totalSw.ElapsedMilliseconds) -le 0) {
                $targetPidResults += [ordered]@{
                    pid               = $tpId
                    status            = 'timeout'
                    elapsed_ms        = [long]0
                    image_path        = $null
                    creation_filetime = $null
                    owner_sid         = $null
                    session_id        = $null
                    parent_pid        = $null
                    error_message     = 'overall_deadline_exceeded_before_target_pid'
                }
            } else {
                $targetPidResults += Read-SingleTargetPidNonCim -TargetPid $tpId -SnapshotUtcFileTime $snapFt
            }
        }
        $targetPidStatus = 'ok_present'
    }
    $targetPidCheck = [ordered]@{
        status          = $targetPidStatus
        method          = 'Win32NonCimOnly'
        requested_count = $uniquePids.Count
        items           = $targetPidResults
    }

    $checks = [ordered]@{
        elevation_context        = $elevCtx
        boot_identity            = $bootInfo
        windows_update_state     = $wuState
        pending_reboot           = $pendingReboot
        bits_jobs                = $bitsCheck
        delivery_optimization    = $doCheck
        update_workers           = $updateWorkers
        time_sync                = $timeSync
        target_pids              = $targetPidCheck
        advisory_memory_snapshot = $memSnap
    }

    $totalSw.Stop()
    $finishDto = [DateTimeOffset]::UtcNow

    # Clock consistency checks: wall clock backward step or boot_filetime in future
    if ($finishDto -lt $startDto) {
        $timeSync.sync_state = 'time_step_backward_detected'
        if ($timeSync.status -eq 'ok') { $timeSync.status = 'ok_present' }
    } elseif ($bootInfo.status -eq 'ok' -and (-not [string]::IsNullOrWhiteSpace($bootInfo.boot_filetime))) {
        [long]$bft = 0
        if ([Int64]::TryParse($bootInfo.boot_filetime, [ref]$bft) -and $bft -gt $finishDto.UtcDateTime.ToFileTimeUtc()) {
            $timeSync.sync_state = 'time_inconsistent'
            if ($timeSync.status -eq 'ok') { $timeSync.status = 'ok_present' }
        }
    }

    $rollup = Resolve-OverallStatus -Checks $checks -PriorStagingResidualsCount $priorStaging.Count -ChildTempCleanupFailed ([bool]$sysChild.temp_cleanup_failed)

    $operatorConfirmations = @(
        [ordered]@{ id = 'OP-CHK-01'; status = 'operator_confirmation_required'; description = 'Check Windows Update GUI for pending downloads or user prompts.' },
        [ordered]@{ id = 'OP-CHK-02'; status = 'operator_confirmation_required'; description = 'Decide whether to apply or defer any manual Windows/Defender updates.' },
        [ordered]@{ id = 'OP-CHK-03'; status = 'operator_confirmation_required'; description = 'Confirm physical display emulator connection and BIOS UMA setting unchanged.' },
        [ordered]@{ id = 'OP-CHK-04'; status = 'operator_confirmation_required'; description = 'Confirm attribution and individual approval for any observed target PIDs (use separate investigation if CommandLine is needed).' }
    )

    $doc = [ordered]@{
        schema_version    = $script:SCHEMA_VERSION
        run_id            = $runId
        overall_status    = $rollup.overall_status
        max_output_bytes  = $MaxOutputBytes
        capture_timing    = [ordered]@{
            started_at_utc          = $startDto.ToUniversalTime().ToString('o')
            started_at_jst          = (ConvertTo-JstString -Dto $startDto)
            finished_at_utc         = $finishDto.ToUniversalTime().ToString('o')
            finished_at_jst         = (ConvertTo-JstString -Dto $finishDto)
            timezone_offset         = '+09:00'
            total_elapsed_ms        = [long]$totalSw.ElapsedMilliseconds
            overall_timeout_seconds = $OverallTimeoutSeconds
        }
        validity          = [ordered]@{
            scope                                            = 'session_precheck_point_in_time'
            recommended_max_age_before_session_start_minutes = 30
            applies_to_session_start_freshness_only          = $true
            invalidated_on_boot_change                       = $true
            invalidated_on_hold_or_state_change              = $true
            certifies_current_safety                         = $false
            replaces_m19                                     = $false
            clears_m19_hold                                  = $false
            authorizes_gpu_benchmark                         = $false
            updates_official_event_cursor                    = $false
        }
        lifecycle_metadata = [ordered]@{
            artifact_kind                 = 'admin_preflight_snapshot'
            run_id                        = $runId
            capture_utc                   = $finishDto.ToUniversalTime().ToString('o')
            boot_filetime                 = $bootInfo.boot_filetime
            lifecycle_state               = 'ACTIVE'
            retention_class               = 'STANDARD_30D'
            archive_eligible_after_days   = 30
            auto_delete_enabled           = $false
            archive_implemented_in_phase1 = $false
        }
        output_trust      = [ordered]@{
            fixed_output_root             = $rootCheck.full_path
            owner_sid                     = $aclCheck.owner_sid
            acl_verified                  = $true
            parent_and_ancestors_verified = $true
            reparse_verified              = $true
            script_path                   = $scriptCheck.full_path
            script_sha256                 = $scriptCheck.script_sha
            prior_staging_residuals_count = $priorStaging.Count
            prior_staging_residuals_names = $priorStagingNames
        }
        incomplete_reasons              = $rollup.incomplete_reasons
        attention_reasons               = $rollup.attention_reasons
        checks                          = $checks
        operator_confirmations_required = $operatorConfirmations
    }

    $bounded = ConvertTo-BoundedPreflightJson -Document $doc -MaxBytes $MaxOutputBytes
    $finalExitCode = $rollup.exit_code
    if ($bounded.exceeded) {
        $doc.overall_status = 'INCOMPLETE_OUTPUT_LIMIT'
        $finalExitCode = 3
    }

    $summaryText = Format-AdminPreflightSummary -Document $doc -JsonLimitExceeded $bounded.exceeded

    $jsonPath = Join-Path $stagingDir 'admin-preflight.json'
    $summaryPath = Join-Path $stagingDir 'SUMMARY.md'
    $manifestPath = Join-Path $stagingDir 'MANIFEST.json'
    $sumsPath = Join-Path $stagingDir 'SHA256SUMS'

    Write-Utf8NoBomAtomic -Path $jsonPath -Text $bounded.json_text
    Write-Utf8NoBomAtomic -Path $summaryPath -Text $summaryText

    $jsonSha = Get-FileSha256Lower -Path $jsonPath
    $summarySha = Get-FileSha256Lower -Path $summaryPath

    $manifestObj = [ordered]@{
        schema_version     = $script:MANIFEST_SCHEMA_VERSION
        run_id             = $runId
        created_at_utc     = $finishDto.ToUniversalTime().ToString('o')
        overall_status     = $doc.overall_status
        lifecycle_metadata = $doc.lifecycle_metadata
        files              = @(
            [ordered]@{ name = 'admin-preflight.json'; bytes = (Get-Item -LiteralPath $jsonPath).Length; sha256 = $jsonSha },
            [ordered]@{ name = 'SUMMARY.md'; bytes = (Get-Item -LiteralPath $summaryPath).Length; sha256 = $summarySha }
        )
    }
    Write-Utf8NoBomAtomic -Path $manifestPath -Text ((ConvertTo-Json -InputObject $manifestObj -Depth 6 -Compress) + "`n")
    $manifestSha = Get-FileSha256Lower -Path $manifestPath

    $sumsText = "{0}  admin-preflight.json`n{1}  SUMMARY.md`n{2}  MANIFEST.json`n" -f $jsonSha, $summarySha, $manifestSha
    Write-Utf8NoBomAtomic -Path $sumsPath -Text $sumsText
    $sumsSha = Get-FileSha256Lower -Path $sumsPath

    # Read-back hash verification of all 4 files before atomic staging directory commit
    if ((Get-FileSha256Lower -Path $jsonPath) -cne $jsonSha -or
        (Get-FileSha256Lower -Path $summaryPath) -cne $summarySha -or
        (Get-FileSha256Lower -Path $manifestPath) -cne $manifestSha -or
        (Get-FileSha256Lower -Path $sumsPath) -cne $sumsSha) {
        throw 'Read-back SHA-256 verification mismatch before commit.'
    }

    [System.IO.Directory]::Move($stagingDir, $finalDir)
    Write-Output ("Admin preflight completed ({0}): {1}" -f $doc.overall_status, $finalDir)
    exit $finalExitCode
} catch {
    $primaryErr = $_.Exception.Message
    if (Test-Path -LiteralPath $stagingDir) {
        try {
            $errText = "INCOMPLETE_STAGING_ARTIFACT`n" + $primaryErr + "`n"
            [System.IO.File]::WriteAllText((Join-Path $stagingDir 'INCOMPLETE.txt'), $errText, (New-Object System.Text.UTF8Encoding($false)))
        } catch {
            [Console]::Error.WriteLine('CRITICAL: Failed to write INCOMPLETE.txt in staging directory: ' + $_.Exception.Message)
        }
    }
    Write-FatalErrorAndExit -Message ("Admin preflight failed (staging left incomplete if created): {0}" -f $primaryErr) -Code 1
}
