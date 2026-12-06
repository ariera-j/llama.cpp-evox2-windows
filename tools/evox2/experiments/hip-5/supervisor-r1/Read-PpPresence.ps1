param(
    [string[]]$ProcessName = @('evox2-pp-a0','evox2-tg-a0','llama-cli','llama-server','llama-bench'),
    [string[]]$OwnedEventName = @()
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
try {
    $stamp = [long][Math]::Floor(1000.0 * [Diagnostics.Stopwatch]::GetTimestamp() / [Diagnostics.Stopwatch]::Frequency)
    $found = @()
    $events = @()
    if ($ProcessName.Count -gt 32 -or $OwnedEventName.Count -gt 32) { throw 'Oversized presence request' }
    foreach ($process in @(Get-Process | Where-Object { $ProcessName -contains $_.ProcessName })) {
        $found += [ordered]@{ pid=$process.Id; creation_filetime=[string]($process.StartTime.ToUniversalTime().ToFileTimeUtc()); name=$process.ProcessName }
    }
    if ($OwnedEventName.Count -gt 0) {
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
    foreach ($name in $OwnedEventName) {
        $handle = [PpPresenceNative]::OpenEventW(0x00100000, $false, $name)
        $code = [Runtime.InteropServices.Marshal]::GetLastWin32Error()
        if ($handle -eq [IntPtr]::Zero) {
            if ($code -ne 2) { throw "Cannot classify named event: Win32 $code" }
        } else {
            $events += $name
            if (-not [PpPresenceNative]::CloseHandle($handle)) { throw 'Named event handle close failed' }
        }
    }
    [Console]::WriteLine((ConvertTo-Json -Depth 5 -Compress -InputObject ([ordered]@{
        kind='presence'; capture=$stamp; competitors=$found; named_events=$events
    })))
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
