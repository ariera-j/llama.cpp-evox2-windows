#requires -Version 5.1
param(
    [Parameter(Mandatory)][string]$Python,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$PythonSha256,
    [Parameter(Mandatory)][string]$Root,
    [Parameter(Mandatory)][string]$Capsule,
    [Parameter(Mandatory)][string]$Config,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$ApprovalSha256,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$ConnectionSha256,
    [switch]$ExternalLease,
    [string]$ControlGeneration = '',
    [ValidateRange(250, 2000)][int]$LeaseRenewMs = 1000,
    [ValidateRange(1000, 5000)][int]$LeaseExpiryMs = 5000,
    [ValidateRange(100, 4999)][int]$MaxAckRttMs = 2000,
    [ValidateRange(30, 300)][int]$MaxWaitSeconds = 180
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$utf8NoBom = [Text.UTF8Encoding]::new($false)

$binary = Get-Item -LiteralPath $Python
if ($binary.Name -ine 'python.exe' -or ($binary.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
    (Get-FileHash -LiteralPath $binary.FullName -Algorithm SHA256).Hash -ine $PythonSha256) {
    throw 'Pinned Python identity mismatch'
}

$connector = Join-Path $PSScriptRoot 'connect.py'
if (-not (Test-Path -LiteralPath $connector -PathType Leaf)) {
    throw 'Missing connect.py beside Invoke-PpConnection.ps1'
}

if (-not $ExternalLease) {
    $launcher = [Diagnostics.Process]::GetCurrentProcess()
    try {
        $env:PP_A0_LAUNCH_PID = [string]$launcher.Id
        $env:PP_A0_LAUNCH_FILETIME = [string]$launcher.StartTime.ToUniversalTime().ToFileTimeUtc()
    } finally {
        $launcher.Dispose()
    }
    & $binary.FullName -B $connector $Root $Capsule $Config --approval-sha256 $ApprovalSha256 --connection-sha256 $ConnectionSha256
    exit $LASTEXITCODE
}

if ($LeaseExpiryMs -lt ($LeaseRenewMs * 2)) {
    throw 'LeaseExpiryMs must be at least 2x LeaseRenewMs'
}
if ($MaxAckRttMs -ge $LeaseExpiryMs) {
    throw 'MaxAckRttMs must be less than LeaseExpiryMs'
}

$capsuleRaw = [IO.File]::ReadAllText($Capsule, $utf8NoBom)
$capsuleObj = ConvertFrom-Json -InputObject $capsuleRaw
$runId = [string]$capsuleObj.run_id
if ($runId -notmatch '^[A-Za-z0-9_-]{1,80}$') {
    throw 'Invalid run_id in capsule'
}

if ([string]::IsNullOrWhiteSpace($ControlGeneration)) {
    $ControlGeneration = 'gen-' + [Guid]::NewGuid().ToString('N').Substring(0, 16)
}
if ($ControlGeneration -notmatch '^[A-Za-z0-9_-]{8,64}$') {
    throw 'Invalid ControlGeneration format'
}

function New-RandomHex([int]$ByteLength) {
    $buf = New-Object byte[] $ByteLength
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($buf)
    } finally {
        $rng.Dispose()
    }
    return ([BitConverter]::ToString($buf)).Replace('-', '').ToLowerInvariant()
}

$leaseToken = New-RandomHex 32

$leaseDir = Join-Path $Root ($runId + '.lease-control')
if (Test-Path -LiteralPath $leaseDir) {
    throw "External lease directory already exists: $leaseDir"
}
$null = New-Item -ItemType Directory -Path $leaseDir

function Write-AtomicLeaseJson([string]$DirPath, [string]$FileName, [hashtable]$PayloadObj) {
    $targetPath = Join-Path $DirPath $FileName
    $tmpPath = Join-Path $DirPath ($FileName + '.tmp')
    $jsonText = (ConvertTo-Json -InputObject $PayloadObj -Depth 4 -Compress) + "`n"
    [IO.File]::WriteAllText($tmpPath, $jsonText, $utf8NoBom)
    if (Test-Path -LiteralPath $targetPath) {
        [IO.File]::Replace($tmpPath, $targetPath, [NullString]::Value)
    } else {
        [IO.File]::Move($tmpPath, $targetPath)
    }
}

$nativeType = @'
using System;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

public static class Evox2DetachedLauncher {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct STARTUPINFO {
        public uint cb;
        public string lpReserved;
        public string lpDesktop;
        public string lpTitle;
        public uint dwX;
        public uint dwY;
        public uint dwXSize;
        public uint dwYSize;
        public uint dwXCountChars;
        public uint dwYCountChars;
        public uint dwFillAttribute;
        public uint dwFlags;
        public ushort wShowWindow;
        public ushort cbReserved2;
        public IntPtr lpReserved2;
        public IntPtr hStdInput;
        public IntPtr hStdOutput;
        public IntPtr hStdError;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct PROCESS_INFORMATION {
        public IntPtr hProcess;
        public IntPtr hThread;
        public uint dwProcessId;
        public uint dwThreadId;
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    public static extern bool CreateProcessW(
        string lpApplicationName,
        StringBuilder lpCommandLine,
        IntPtr lpProcessAttributes,
        IntPtr lpThreadAttributes,
        bool bInheritHandles,
        uint dwCreationFlags,
        IntPtr lpEnvironment,
        string lpCurrentDirectory,
        ref STARTUPINFO lpStartupInfo,
        out PROCESS_INFORMATION lpProcessInformation);

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool IsProcessInJob(IntPtr ProcessHandle, IntPtr JobHandle, out bool Result);

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern IntPtr GetCurrentProcess();

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern uint WaitForSingleObject(IntPtr hHandle, uint dwMilliseconds);

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool GetExitCodeProcess(IntPtr hProcess, out uint lpExitCode);

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool CloseHandle(IntPtr hObject);
}

public sealed class Evox2BoundedStdinReader {
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern IntPtr GetStdHandle(int standardHandle);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool ReadFile(IntPtr handle, [Out] byte[] buffer, uint bytesToRead,
                                        out uint bytesRead, IntPtr overlapped);

    private readonly IntPtr _stdin;
    private readonly int _maxLineBytes;
    private readonly int _maxBufferedLines;
    private readonly ConcurrentQueue<string> _lines = new ConcurrentQueue<string>();
    private readonly AutoResetEvent _signal = new AutoResetEvent(false);
    private volatile bool _eof;
    private volatile bool _overflow;
    private volatile string _error;

    public Evox2BoundedStdinReader(int maxLineBytes, int maxBufferedLines) {
        _stdin = GetStdHandle(-10);
        if (_stdin == IntPtr.Zero || _stdin == new IntPtr(-1)) {
            throw new IOException("Standard input handle unavailable");
        }
        _maxLineBytes = maxLineBytes;
        _maxBufferedLines = maxBufferedLines;
        Thread worker = new Thread(ReadLoop);
        worker.IsBackground = true;
        worker.Start();
    }

    private void ReadLoop() {
        byte[] one = new byte[1];
        byte[] lineBuf = new byte[_maxLineBytes];
        int len = 0;
        try {
            while (true) {
                uint n;
                if (!ReadFile(_stdin, one, 1, out n, IntPtr.Zero)) {
                    int error = Marshal.GetLastWin32Error();
                    if (error != 109 && error != 232) {
                        throw new IOException("ReadFile on standard input failed: " + error);
                    }
                    n = 0;
                }
                if (n <= 0) {
                    _eof = true;
                    _signal.Set();
                    return;
                }
                byte b = one[0];
                if (b == (byte)'\n') {
                    if (_lines.Count >= _maxBufferedLines) {
                        _overflow = true;
                        _signal.Set();
                        return;
                    }
                    string text = Encoding.UTF8.GetString(lineBuf, 0, len).TrimEnd('\r');
                    _lines.Enqueue(text);
                    len = 0;
                    _signal.Set();
                } else {
                    if (len >= _maxLineBytes) {
                        _overflow = true;
                        _signal.Set();
                        return;
                    }
                    lineBuf[len++] = b;
                }
            }
        } catch (Exception ex) {
            _error = ex.Message;
            _eof = true;
            _signal.Set();
        }
    }

    public string PollLine(int timeoutMs, IntPtr connHandle, out string status) {
        Stopwatch sw = Stopwatch.StartNew();
        while (true) {
            string line;
            if (_lines.TryDequeue(out line)) {
                status = "line";
                return line;
            }
            if (_overflow) {
                status = "overflow";
                return null;
            }
            if (_eof) {
                status = _error == null ? "eof" : "error";
                return _error;
            }
            if (connHandle != IntPtr.Zero && Evox2DetachedLauncher.WaitForSingleObject(connHandle, 0) == 0) {
                status = "connector_exited";
                return null;
            }
            long remaining = (long)timeoutMs - sw.ElapsedMilliseconds;
            if (remaining <= 0) {
                status = "timeout";
                return null;
            }
            int slice = remaining < 25 ? (int)remaining : 25;
            _signal.WaitOne(slice);
        }
    }
}
'@

if (-not ('Evox2DetachedLauncher' -as [type])) {
    Add-Type -TypeDefinition $nativeType -Language CSharp
}

function Quote-WinArg([string]$ArgValue) {
    $escaped = [regex]::Replace($ArgValue, '(\\*)"', '$1$1\"')
    $escaped = [regex]::Replace($escaped, '(\\+)$', '$1$1')
    return '"' + $escaped + '"'
}

if (-not [Diagnostics.Stopwatch]::IsHighResolution) {
    throw 'Windows QPC unavailable for external lease'
}
function Get-LeaseTick {
    return [long][Math]::Floor(([decimal][Diagnostics.Stopwatch]::GetTimestamp() * 1000) /
        [Diagnostics.Stopwatch]::Frequency)
}

$stdinReader = New-Object Evox2BoundedStdinReader(512, 8)

function Request-ControlHeartbeatAck(
    [int]$SeqNum,
    [long]$CurrentDeadline,
    [IntPtr]$ConnHandle
) {
    $nonce = New-RandomHex 16
    $challengeTick = Get-LeaseTick
    if ($CurrentDeadline -gt 0 -and $challengeTick -ge $CurrentDeadline) {
        return [ordered]@{ ok = $false; fatal = $true; reason = 'external control heartbeat expired'; conn_exited = $false }
    }
    $challenge = [ordered]@{
        schema = 'pp-a0-control-hb-v1'
        kind = 'challenge'
        run_id = $runId
        generation = $ControlGeneration
        seq = $SeqNum
        nonce = $nonce
        issued_tick = $challengeTick
    }
    [Console]::WriteLine((ConvertTo-Json -InputObject $challenge -Depth 4 -Compress))
    [Console]::Out.Flush()

    $maxWait = $MaxAckRttMs
    if ($CurrentDeadline -gt 0) {
        $rem = [int]($CurrentDeadline - $challengeTick)
        if ($rem -lt $maxWait) {
            $maxWait = [Math]::Max(1, $rem)
        }
    }
    $waitDeadline = $challengeTick + $maxWait
    $attempts = 0
    while ($attempts -lt 4) {
        $attempts += 1
        $nowTick = Get-LeaseTick
        $sliceMs = [int]($waitDeadline - $nowTick)
        if ($sliceMs -le 0) {
            return [ordered]@{ ok = $false; fatal = $false; reason = 'external control heartbeat timeout'; conn_exited = $false }
        }
        $pollStatus = ''
        $lineText = $stdinReader.PollLine($sliceMs, $ConnHandle, [ref]$pollStatus)
        if ($pollStatus -ceq 'connector_exited') {
            return [ordered]@{ ok = $false; fatal = $false; reason = 'connector exited'; conn_exited = $true }
        }
        if ($pollStatus -ceq 'eof') {
            return [ordered]@{ ok = $false; fatal = $true; reason = 'external control stdin EOF'; conn_exited = $false }
        }
        if ($pollStatus -ceq 'overflow' -or $pollStatus -ceq 'error') {
            return [ordered]@{ ok = $false; fatal = $true; reason = "external control stdin $pollStatus"; conn_exited = $false }
        }
        if ($pollStatus -ceq 'timeout') {
            return [ordered]@{ ok = $false; fatal = $false; reason = 'external control heartbeat timeout'; conn_exited = $false }
        }
        $ackTick = Get-LeaseTick
        try {
            $ackObj = ConvertFrom-Json -InputObject $lineText
        } catch {
            continue
        }
        if ($ackObj -isnot [PSCustomObject]) {
            continue
        }
        $seqValid = ($ackObj.seq -is [int] -or $ackObj.seq -is [long])
        $tickValid = ($ackObj.echo_issued_tick -is [int] -or $ackObj.echo_issued_tick -is [long])
        if (-not $seqValid -or -not $tickValid -or
            $ackObj.schema -cne 'pp-a0-control-hb-v1' -or
            $ackObj.kind -cne 'ack' -or
            $ackObj.run_id -cne $runId -or
            $ackObj.generation -cne $ControlGeneration -or
            [long]$ackObj.seq -ne [long]$SeqNum -or
            $ackObj.nonce -isnot [string] -or
            $ackObj.nonce -cne $nonce -or
            [long]$ackObj.echo_issued_tick -ne $challengeTick) {
            continue
        }
        $rtt = $ackTick - $challengeTick
        if ($rtt -lt 0 -or $rtt -gt $MaxAckRttMs -or $rtt -ge $LeaseExpiryMs) {
            return [ordered]@{ ok = $false; fatal = $false; reason = 'delayed external control heartbeat ack'; conn_exited = $false }
        }
        if ($CurrentDeadline -gt 0 -and $ackTick -ge $CurrentDeadline) {
            return [ordered]@{ ok = $false; fatal = $true; reason = 'external control heartbeat expired'; conn_exited = $false }
        }
        return [ordered]@{
            ok = $true
            fatal = $false
            issued_tick = $challengeTick
            ack_tick = $ackTick
            conn_exited = $false
        }
    }
    return [ordered]@{ ok = $false; fatal = $false; reason = 'stale control heartbeat acks exhausted'; conn_exited = $false }
}

$seq = 1
$initialDeadline = (Get-LeaseTick) + $LeaseExpiryMs
$initAck = Request-ControlHeartbeatAck -SeqNum $seq -CurrentDeadline $initialDeadline -ConnHandle ([IntPtr]::Zero)
if (-not $initAck.ok) {
    throw ("Initial external control heartbeat failed: " + $initAck.reason)
}
$currentDeadline = [long]$initAck.issued_tick + $LeaseExpiryMs
Write-AtomicLeaseJson $leaseDir 'lease.json' ([ordered]@{
    schema = 'pp-a0-external-lease-v1'
    kind = 'renew'
    run_id = $runId
    generation = $ControlGeneration
    token = $leaseToken
    seq = $seq
    issued_tick = [long]$initAck.issued_tick
})

$argList = @(
    $binary.FullName, '-B', $connector, $Root, $Capsule, $Config,
    '--approval-sha256', $ApprovalSha256,
    '--connection-sha256', $ConnectionSha256,
    '--external-lease-dir', $leaseDir,
    '--control-generation', $ControlGeneration,
    '--external-lease-expiry-ms', [string]$LeaseExpiryMs
)
$cmdLine = ($argList | ForEach-Object { Quote-WinArg $_ }) -join ' '

$inJob = $false
$null = [Evox2DetachedLauncher]::IsProcessInJob([Evox2DetachedLauncher]::GetCurrentProcess(), [IntPtr]::Zero, [ref]$inJob)

$DETACHED_PROCESS = [uint32]0x00000008
$CREATE_NEW_PROCESS_GROUP = [uint32]0x00000200
$CREATE_BREAKAWAY_FROM_JOB = [uint32]0x01000000
$baseFlags = $DETACHED_PROCESS -bor $CREATE_NEW_PROCESS_GROUP

$si = New-Object Evox2DetachedLauncher+STARTUPINFO
$si.cb = [uint32][Runtime.InteropServices.Marshal]::SizeOf($si)
$pi = New-Object Evox2DetachedLauncher+PROCESS_INFORMATION

$breakawaySucceeded = $false
$breakawayError = 0
$recover = Join-Path (Split-Path -Parent $PSScriptRoot) 'r1\run_pp.py'
$connHandle = [IntPtr]::Zero
$connExited = $false
$connExitCode = [uint32]1
$revokeReason = 'external launcher exit'

$env:PP_A0_EXTERNAL_LEASE_TOKEN = $leaseToken
try {
    $created = [Evox2DetachedLauncher]::CreateProcessW(
        $binary.FullName, [Text.StringBuilder]::new($cmdLine), [IntPtr]::Zero, [IntPtr]::Zero,
        $false, ($baseFlags -bor $CREATE_BREAKAWAY_FROM_JOB),
        [IntPtr]::Zero, $binary.DirectoryName, [ref]$si, [ref]$pi
    )
    if ($created) {
        $breakawaySucceeded = $true
    } else {
        $breakawayError = [Runtime.InteropServices.Marshal]::GetLastWin32Error()
        $created = [Evox2DetachedLauncher]::CreateProcessW(
            $binary.FullName, [Text.StringBuilder]::new($cmdLine), [IntPtr]::Zero, [IntPtr]::Zero,
            $false, $baseFlags,
            [IntPtr]::Zero, $binary.DirectoryName, [ref]$si, [ref]$pi
        )
        if (-not $created) {
            $fallbackErr = [Runtime.InteropServices.Marshal]::GetLastWin32Error()
            throw "CreateProcessW failed (breakaway_err=$breakawayError, fallback_err=$fallbackErr)"
        }
    }
    $connHandle = $pi.hProcess
    $null = [Evox2DetachedLauncher]::CloseHandle($pi.hThread)

    $launcherProc = [Diagnostics.Process]::GetCurrentProcess()
    try {
        $isolation = [ordered]@{
            schema = 'pp-a0-launch-isolation-v1'
            run_id = $runId
            control_generation = $ControlGeneration
            launcher_pid = $launcherProc.Id
            launcher_in_job = $inJob
            connector_pid = [int]$pi.dwProcessId
            inherit_handles = $false
            detached_process = $true
            new_process_group = $true
            breakaway_attempted = $true
            breakaway_succeeded = $breakawaySucceeded
            breakaway_error = $breakawayError
            heartbeat_mode = 'stdin_challenge'
            control_heartbeat_schema = 'pp-a0-control-hb-v1'
            lease_renew_ms = $LeaseRenewMs
            lease_expiry_ms = $LeaseExpiryMs
            max_ack_rtt_ms = $MaxAckRttMs
        }
    } finally {
        $launcherProc.Dispose()
    }
    [IO.File]::WriteAllText((Join-Path $leaseDir 'launch-isolation.json'),
        (ConvertTo-Json -InputObject $isolation -Depth 4 -Compress) + "`n", $utf8NoBom)

    $timer = [Diagnostics.Stopwatch]::StartNew()
    while ($timer.Elapsed.TotalSeconds -lt $MaxWaitSeconds) {
        $waitRc = [Evox2DetachedLauncher]::WaitForSingleObject($connHandle, [uint32]$LeaseRenewMs)
        if ($waitRc -eq 0) {
            $connExited = $true
            if (-not [Evox2DetachedLauncher]::GetExitCodeProcess($connHandle, [ref]$connExitCode)) {
                throw 'Connector exit code unavailable'
            }
            break
        }
        if ($waitRc -ne 258) {
            throw "Connector wait failed: $waitRc"
        }
        $nowTick = Get-LeaseTick
        if ($nowTick -ge $currentDeadline) {
            $revokeReason = 'external control heartbeat expired'
            break
        }
        $seq += 1
        $ackRes = Request-ControlHeartbeatAck -SeqNum $seq -CurrentDeadline $currentDeadline -ConnHandle $connHandle
        if ($ackRes.conn_exited) {
            $waitTail = [Evox2DetachedLauncher]::WaitForSingleObject($connHandle, [uint32]1000)
            if ($waitTail -eq 0) {
                $connExited = $true
                if (-not [Evox2DetachedLauncher]::GetExitCodeProcess($connHandle, [ref]$connExitCode)) {
                    throw 'Connector exit code unavailable'
                }
            }
            break
        }
        if ($ackRes.ok) {
            $currentDeadline = [long]$ackRes.issued_tick + $LeaseExpiryMs
            Write-AtomicLeaseJson $leaseDir 'lease.json' ([ordered]@{
                schema = 'pp-a0-external-lease-v1'
                kind = 'renew'
                run_id = $runId
                generation = $ControlGeneration
                token = $leaseToken
                seq = $seq
                issued_tick = [long]$ackRes.issued_tick
            })
        } else {
            if ($ackRes.fatal -or (Get-LeaseTick) -ge $currentDeadline) {
                $revokeReason = [string]$ackRes.reason
                break
            }
        }
    }
} finally {
    $env:PP_A0_EXTERNAL_LEASE_TOKEN = $null
    if (-not $connExited) {
        try {
            Write-AtomicLeaseJson $leaseDir 'revoke.json' ([ordered]@{
                schema = 'pp-a0-external-lease-v1'
                kind = 'revoke'
                run_id = $runId
                generation = $ControlGeneration
                token = $leaseToken
                reason = $revokeReason
            })
        } catch {
            # Best-effort revoke; Windows monotonic expiry bounds worst-case stop.
        }
    }
    if ($connHandle -ne [IntPtr]::Zero) {
        $null = [Evox2DetachedLauncher]::CloseHandle($connHandle)
    }
}

$outcomeText = & $binary.FullName '-B' $recover 'recover' $Root $runId
if ($LASTEXITCODE -eq 0 -and $outcomeText) {
    [Console]::WriteLine([string]$outcomeText)
    $outcomeObj = ConvertFrom-Json -InputObject $outcomeText
    if ($connExited -and $connExitCode -eq 0 -and
        ($outcomeObj.state -ceq 'pass' -or $outcomeObj.state -ceq 'perf_disturbance')) {
        exit 0
    }
}
exit 1
