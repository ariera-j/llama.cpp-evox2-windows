param(
    [Parameter(Mandatory=$true)][long]$SystemBefore,
    [Parameter(Mandatory=$true)][long]$ApplicationBefore
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
function Read-Channel([string]$Channel, [long]$Before) {
    # Based on the HIP-4C-4-R2 bounded EventRecordID query.
    $oldest = [long](Get-WinEvent -LogName $Channel -Oldest -MaxEvents 1).RecordId
    $after = [long](Get-WinEvent -LogName $Channel -MaxEvents 1).RecordId
    if ($Before -lt $oldest -or $after -lt $Before -or $after - $Before -gt 128) {
        throw "Invalid or oversized event cursor range $Channel"
    }
    $rows = @()
    if ($after -gt $Before) {
        $records = @(Get-WinEvent -LogName $Channel -FilterXPath "*[System[EventRecordID > $Before and EventRecordID <= $after]]" |
            Sort-Object -Property RecordId)
        if ($records.Count -ne $after - $Before) { throw "Incomplete delta $Channel" }
        foreach ($event in $records) {
            $raw = $event.ToXml()
            if ($raw.Length -gt 16384) { throw "Oversized event XML in $Channel" }
            [xml]$xml = $raw
            $message = [string]$event.Message
            if ($message.Length -gt 8192) { throw "Oversized event message in $Channel" }
            $title = ''
            $titleNodes = @($xml.SelectNodes("//*[local-name()='Data' and (@Name='updateTitle' or @Name='UpdateTitle')]"))
            if ($titleNodes.Count -eq 1) { $title = [string]$titleNodes[0].InnerText }
            $package = ''; $version = ''
            if ($title -match '(?i)\bMicrosoft Defender\b' -and $title -match '(?i)\bKB2267602\b' -and
                $title -match '(?<![\d.])\d+\.\d+\.\d+(?:\.\d+)?(?![\d.])') {
                $package = 'KB2267602'; $version = [string]$Matches[0]
            }
            $activity = $xml.SelectSingleNode("//*[local-name()='System']/*[local-name()='Correlation']/@ActivityID")
            $correlation = if ($null -eq $activity) { '' } else { [string]$activity.Value }
            $epoch = [DateTime]::SpecifyKind([DateTime]'1970-01-01', [DateTimeKind]::Utc)
            $rows += [ordered]@{ channel=$Channel; record=[long]$event.RecordId; provider=[string]$event.ProviderName;
                id=[int]$event.Id; level=[int]$event.Level; message=$message; package=$package; version=$version;
                correlation=$correlation; utc_ms=[long](($event.TimeCreated.ToUniversalTime()-$epoch).TotalMilliseconds);
                xml=$raw }
        }
    }
    return [ordered]@{ before=$Before; after=$after; oldest=$oldest; status='ok'; count=$rows.Count; records=$rows }
}
try {
    $stamp = [long][Math]::Floor(1000.0 * [Diagnostics.Stopwatch]::GetTimestamp() / [Diagnostics.Stopwatch]::Frequency)
    $frame = [ordered]@{ kind='events'; capture=$stamp; channels=[ordered]@{
        System=(Read-Channel 'System' $SystemBefore); Application=(Read-Channel 'Application' $ApplicationBefore)
    }}
    $encoded = ConvertTo-Json -InputObject $frame -Depth 9 -Compress
    if ([Text.Encoding]::UTF8.GetByteCount($encoded) -ge 1048576) { throw 'Oversized event frame' }
    [Console]::WriteLine($encoded)
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
