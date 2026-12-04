#requires -Version 5.1
function Get-R4BootSample {
    $first = Get-WinEvent -LogName System -Oldest -MaxEvents 1 -ErrorAction Stop
    $last = Get-WinEvent -LogName System -MaxEvents 1 -ErrorAction Stop
    $event = Get-WinEvent -FilterHashtable @{
        LogName = 'System'; ProviderName = 'Microsoft-Windows-Kernel-General'; Id = 12
    } -MaxEvents 1 -ErrorAction Stop
    $xml = $event.ToXml()
    $start = @(([xml]$xml).Event.EventData.Data | Where-Object Name -eq 'StartTime')
    if ($start.Count -ne 1) { throw 'Kernel-General StartTime missing.' }
    if (-not ('Evox2.R4Tick' -as [type])) {
        Add-Type -TypeDefinition @'
using System.Runtime.InteropServices;
namespace Evox2 {
    public static class R4Tick {
        [DllImport("kernel32.dll")]
        public static extern ulong GetTickCount64();
    }
}
'@ -ErrorAction Stop
    }
    $utc1 = [DateTime]::UtcNow.ToFileTimeUtc()
    $ticks = [Evox2.R4Tick]::GetTickCount64()
    $utc2 = [DateTime]::UtcNow.ToFileTimeUtc()
    if ($utc2 -lt $utc1 -or $utc2 - $utc1 -gt 1000000) { throw 'Unstable UTC bracket.' }
    $fast = $null
    try {
        $fast = Get-ItemPropertyValue -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power' -Name HiberbootEnabled -ErrorAction Stop
    } catch { $fast = $null }
    $version = Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
    [ordered]@{
        filetime = [DateTimeOffset]::Parse($start[0].'#text', [Globalization.CultureInfo]::InvariantCulture).UtcDateTime.ToFileTimeUtc()
        record = $event.RecordId
        uptime_ms = $ticks
        utc = $utc2
        utc_before = $utc1
        system_oldest = $first.RecordId
        system_latest = $last.RecordId
        uptime_source = 'GetTickCount64'
        boot_source = 'Kernel-General/12.StartTime'
        startup_xml = $xml
        fast_startup_setting = $fast
        computer = [Environment]::MachineName
        windows_build = [string]$version.CurrentBuildNumber + '.' + [string]$version.UBR
    }
}

function Get-R4TransitionInputs($Sample) {
    $priorBoot = @(Get-WinEvent -FilterHashtable @{
        LogName = 'System'; ProviderName = 'Microsoft-Windows-Kernel-General'; Id = 12
    } -MaxEvents 2 -ErrorAction Stop)
    if ($priorBoot[0].RecordId -ne $Sample.record) { throw 'Boot changed during transition capture.' }
    if ($priorBoot.Count -ne 2) {
        return @{status='PREVIOUS_START_MISSING'; after=$null; through=$Sample.system_latest; xml=@()}
    }
    $after = $priorBoot[1].RecordId
    $through = $Sample.system_latest
    $filter = "*[System[EventRecordID >= $after and EventRecordID <= $through and " +
        "((Provider[@Name='Microsoft-Windows-Kernel-General'] and (EventID=1 or EventID=12 or EventID=13)) or " +
        "Provider[@Name='Microsoft-Windows-Kernel-Boot'] or Provider[@Name='Microsoft-Windows-Kernel-Power'] or " +
        "Provider[@Name='Microsoft-Windows-Power-Troubleshooter'] or " +
        "(Provider[@Name='User32'] and EventID=1074) or " +
        "(Provider[@Name='EventLog'] and (EventID=6006 or EventID=6008 or EventID=6009)) or " +
        "Provider[@Name='Microsoft-Windows-Eventlog'])]]"
    $rows = @(Get-WinEvent -LogName System -FilterXPath $filter -MaxEvents 513 -ErrorAction Stop)
    $oldest = (Get-WinEvent -LogName System -Oldest -MaxEvents 1 -ErrorAction Stop).RecordId
    $status = if ($rows.Count -gt 512 -or $oldest -gt $after) { 'INCOMPLETE' } else { 'READ' }
    @{status=$status; after=$after; through=$through; oldest=$oldest; filter=$filter
        xml=@($rows | Sort-Object RecordId | ForEach-Object { $_.ToXml() })}
}
