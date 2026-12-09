#requires -Version 5.1
param(
    [Parameter(Mandatory=$true)][string]$PdhSource
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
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
function Get-BootIdentity {
    $event = Get-WinEvent -FilterHashtable @{
        LogName='System'; ProviderName='Microsoft-Windows-Kernel-General'; Id=12
    } -MaxEvents 1
    $xml = [xml]$event.ToXml()
    $start = @($xml.Event.EventData.Data | Where-Object Name -eq 'StartTime')
    if ($start.Count -ne 1 -or !$start[0].'#text') { throw 'Native boot identity unavailable' }
    $stamp = [DateTimeOffset]::Parse($start[0].'#text', [Globalization.CultureInfo]::InvariantCulture)
    [ordered]@{ record=$event.RecordId; filetime=[string]$stamp.UtcDateTime.ToFileTimeUtc() }
}
$query = $null
$startupAudit = $null
$startupBoot = $null
$shutdownAudited = $false
try {
    $initialStart = Get-QpcMs
    Add-Type -Path $PdhSource
    $openStart = Get-QpcMs
    $query = [PpGpuPdh]::new()
    $init = @{compile_ms=$openStart-$initialStart; open_ms=(Get-QpcMs)-$openStart}
    $lastRequest = 0
    while ($null -ne ($line = Read-BoundedRequest)) {
        $request = ConvertFrom-Json -InputObject $line
        if ($request.id -ne ($lastRequest + 1)) { throw 'Unexpected request id' }
        $lastRequest = $request.id
        if ($request.op -eq 'ready' -and $lastRequest -eq 1) {
            $auditStart = Get-QpcMs
            $startupBoot = Get-BootIdentity
            $startupAudit = [ordered]@{
                ok=$true
                audited_utc=[DateTimeOffset]::UtcNow.ToString('o')
                boot=$startupBoot
                audit_ms=(Get-QpcMs) - $auditStart
            }
            [Console]::WriteLine((ConvertTo-Json -Depth 6 -Compress -InputObject ([ordered]@{
                id=$lastRequest; kind='ready'; pdh_init=$init; startup_audit=$startupAudit
            })))
            continue
        }
        if ($request.op -eq 'shutdown') {
            if ($null -eq $startupAudit -or $null -eq $startupBoot) { throw 'GPU host shutdown requested before ready audit' }
            $shutdownStart = Get-QpcMs
            $currentBoot = Get-BootIdentity
            if ($currentBoot.record -ne $startupBoot.record -or $currentBoot.filetime -cne $startupBoot.filetime) {
                throw 'GPU host shutdown boot identity mismatch'
            }
            $shutdownAudit = [ordered]@{
                ok=$true
                matched_startup=$true
                audited_utc=[DateTimeOffset]::UtcNow.ToString('o')
                boot=$currentBoot
                audit_ms=(Get-QpcMs) - $shutdownStart
            }
            $shutdownAudited = $true
            [Console]::WriteLine((ConvertTo-Json -Depth 6 -Compress -InputObject ([ordered]@{
                id=$lastRequest; kind='closed'; shutdown_audit=$shutdownAudit
            })))
            exit 0
        }
        if ($request.op -ne 'sample') { throw 'Unexpected GPU host operation' }
        if ($null -eq $startupAudit -or $null -eq $startupBoot) { throw 'GPU host sample requested before ready audit' }
        $capture = Get-QpcMs
        $pdhStart = Get-QpcMs
        $utcStart = [DateTime]::UtcNow
        $samples = @($query.Read())
        $utcEnd = [DateTime]::UtcNow
        $pdhEnd = Get-QpcMs
        if ([Math]::Abs(($utcEnd - $utcStart).TotalMilliseconds - ($pdhEnd - $pdhStart)) -gt 100) {
            throw 'PDH UTC/QPC bracket discontinuity'
        }
        if ($samples.Count -eq 0 -or $samples.Count -gt 128) { throw 'Missing or oversize WDDM batch' }
        $counters = @($samples | ForEach-Object {
            $sampleUtc = [DateTimeOffset]::Parse($_.utc).UtcDateTime
            if ($sampleUtc -lt $utcStart.AddMilliseconds(-100) -or $sampleUtc -gt $utcEnd.AddMilliseconds(100)) {
                throw 'PDH sample timestamp outside query bracket'
            }
            @{ path=$_.path; status=$_.status; value=$_.value; utc=$sampleUtc.ToString('o'); counter_type=$_.counter_type }
        })
        $frame = [ordered]@{ id=$lastRequest; kind='gpu_host'; capture=$capture; end=(Get-QpcMs);
            boot=$startupBoot.filetime; boot_end=$startupBoot.filetime; boot_record=$startupBoot.record; boot_end_record=$startupBoot.record;
            segment='local'; counters=$counters;
            pdh_capture=$pdhStart; pdh_end=$pdhEnd;
            utc_start=$utcStart.ToString('o'); utc_end=$utcEnd.ToString('o') }
        [Console]::WriteLine((ConvertTo-Json -Depth 6 -Compress -InputObject $frame))
    }
    if (!$shutdownAudited) {
        throw 'GPU host closed on EOF without completed shutdown audit'
    }
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
} finally {
    if ($null -ne $query) { $query.Dispose() }
}
