#requires -Version 5.1
param([switch]$Modules)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$processNames = @('evox2-pp-a0','evox2-tg-a0','llama-cli','llama-server','llama-bench',
    'evox2-model-load-diag','evox2-limited-gpu-probe','evox2-adlx-gpu-monitor','ninja','cmake','clang','cl','test-backend-ops')
$eventNames = @()
function Get-QpcMs {
    [long][Math]::Floor(1000.0 * [Diagnostics.Stopwatch]::GetTimestamp() / [Diagnostics.Stopwatch]::Frequency)
}
function Read-BoundedRequest {
    $buffer = New-Object Text.StringBuilder
    while (($character = [Console]::In.Read()) -ge 0 -and $character -ne 10) {
        if ($buffer.Length -ge 4096) { throw 'Oversized request' }
        $null = $buffer.Append([char]$character)
    }
    if ($character -eq -1) {
        if ($buffer.Length -ne 0) { throw 'Truncated request' }
        return $null
    }
    return $buffer.ToString()
}
function Send-Frame($Frame) {
    $encoded = ConvertTo-Json -Depth 6 -Compress -InputObject $Frame
    if ([Text.Encoding]::UTF8.GetByteCount($encoded) -ge 1048576) { throw 'Oversized response' }
    [Console]::WriteLine($encoded)
}
try {
    if (-not $Modules) {
        # OpenEventW and handle release from R1 Read-PpPresence.ps1.
        Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class PpPresenceNative {
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, ExactSpelling=true, SetLastError=true)]
    public static extern IntPtr OpenEventW(uint access, bool inherit, string name);
    [DllImport("kernel32.dll", SetLastError=true)]
    public static extern bool CloseHandle(IntPtr value);
}
'@
    }
    $configured = $Modules.IsPresent
    $lastRequest = 0
    $line = $null
    while ($null -ne ($line = Read-BoundedRequest)) {
        $request = ConvertFrom-Json -InputObject $line
        if ($request.id -ne ($lastRequest + 1)) { throw 'Unexpected request id' }
        $lastRequest = $request.id
        if (-not $configured) {
            if ($request.op -ne 'configure') { throw 'Missing observer configuration' }
            $eventNames = @($request.events | Where-Object { $null -ne $_ })
            if ($eventNames.Count -gt 32) { throw 'Too many event names' }
            foreach ($name in $eventNames) {
                if ($name -isnot [string] -or $name -notmatch '^(?:(?:Local|Global)\\)?[A-Za-z0-9_.-]{1,80}$') {
                    throw 'Invalid event name'
                }
            }
            $configured = $true
            Send-Frame ([ordered]@{ id=$lastRequest; kind='ready' })
            continue
        }
        if ($request.op -eq 'shutdown') {
            Send-Frame ([ordered]@{ id=$lastRequest; kind='closed' })
            exit 0
        }
        if ($request.op -ne 'sample') { throw 'Unexpected observer operation' }
        $capture = Get-QpcMs
        if ($Modules) {
            $target = Get-Process -Id ([int]$request.pid) -ErrorAction SilentlyContinue
            if ($null -eq $target) {
                $frame = [ordered]@{ kind='missing'; capture=$capture }
            } else {
                try {
                    $null = $target.Handle
                    $stamp = [string]($target.StartTime.ToUniversalTime().ToFileTimeUtc())
                    if ($stamp -cne $request.filetime -or $target.ProcessName -ne 'evox2-pp-a0') {
                        throw 'Worker identity mismatch'
                    }
                    $paths = @($target.Modules | ForEach-Object { $_.FileName })
                    if ($target.HasExited) {
                        $frame = [ordered]@{ kind='missing'; capture=$capture }
                    } else {
                        $frame = [ordered]@{ kind='modules'; capture=$capture; pid=$target.Id;
                            filetime=$stamp; paths=$paths }
                    }
                } finally { $target.Dispose() }
            }
        } else {
            $found = @()
            $events = @()
            foreach ($process in @(Get-Process | Where-Object { $processNames -contains $_.ProcessName })) {
                try {
                    $found += [ordered]@{ pid=$process.Id;
                        creation_filetime=[string]($process.StartTime.ToUniversalTime().ToFileTimeUtc());
                        name=$process.ProcessName }
                } finally { $process.Dispose() }
                if ($found.Count -gt 64) { throw 'Too many processes' }
            }
            foreach ($name in $eventNames) {
                $handle = [PpPresenceNative]::OpenEventW(0x00100000, $false, $name)
                $code = [Runtime.InteropServices.Marshal]::GetLastWin32Error()
                if ($handle -eq [IntPtr]::Zero) {
                    if ($code -ne 2) { throw "Cannot classify named event: Win32 $code" }
                } else {
                    if (-not [PpPresenceNative]::CloseHandle($handle)) { throw 'Named event handle close failed' }
                    $events += $name
                }
            }
            $frame = [ordered]@{ kind='presence'; capture=$capture; competitors=$found; named_events=$events }
        }
        $frame['end'] = Get-QpcMs
        $frame['id'] = $lastRequest
        Send-Frame $frame
    }
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
