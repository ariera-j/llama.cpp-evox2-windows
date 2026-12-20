param(
    [Parameter(Mandatory=$true)][long]$SystemBefore,
    [Parameter(Mandatory=$true)][long]$ApplicationBefore
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)

$SppProviderName = 'Microsoft-Windows-Security-SPP'
$SppProviderGuid = '{E23B33B0-C8C9-472C-A5F9-F2BDFEA0F156}'

function Parse-EventXmlStrict([string]$RawXml, [string]$Channel) {
    if ([string]::IsNullOrWhiteSpace($RawXml)) {
        throw "Empty event XML in $Channel"
    }
    if ($RawXml.Length -gt 16384) {
        throw "Oversized event XML in $Channel"
    }
    $settings = New-Object System.Xml.XmlReaderSettings
    $settings.DtdProcessing = [System.Xml.DtdProcessing]::Prohibit
    $settings.XmlResolver = $null
    $stringReader = New-Object System.IO.StringReader($RawXml)
    $xmlReader = $null
    try {
        $xmlReader = [System.Xml.XmlReader]::Create($stringReader, $settings)
        $doc = New-Object System.Xml.XmlDocument
        $doc.XmlResolver = $null
        $doc.Load($xmlReader)
        return $doc
    } catch {
        throw "Invalid event XML in $Channel : $($_.Exception.Message)"
    } finally {
        if ($null -ne $xmlReader) { $xmlReader.Dispose() }
        $stringReader.Dispose()
    }
}

function Get-SingleXmlNode([System.Xml.XmlDocument]$Doc, [string]$XPath) {
    $nodes = $Doc.SelectNodes($XPath)
    if ($null -eq $nodes -or $nodes.Count -ne 1) { return $null }
    return $nodes[0]
}

function Test-IsoUtcTimestamp([string]$Value) {
    if ([string]::IsNullOrWhiteSpace($Value)) { return $false }
    if ($Value -notmatch '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$') { return $false }
    $parsed = [DateTimeOffset]::MinValue
    return [DateTimeOffset]::TryParse(
        $Value,
        [System.Globalization.CultureInfo]::InvariantCulture,
        [System.Globalization.DateTimeStyles]::AssumeUniversal -bor [System.Globalization.DateTimeStyles]::AdjustToUniversal,
        [ref]$parsed
    )
}

function Get-EventClassification {
    param(
        [string]$Channel,
        [string]$ProviderName,
        [int]$EventId,
        [int]$Level,
        [string]$Message,
        [System.Xml.XmlDocument]$Xml
    )
    if ($Channel -cne 'Application') {
        return [ordered]@{ classification='unqualified'; reason='channel_not_application' }
    }
    if ($ProviderName -cne $SppProviderName) {
        return [ordered]@{ classification='unqualified'; reason='provider_not_security_spp' }
    }
    if ($Level -ne 4) {
        return [ordered]@{ classification='unqualified'; reason='level_not_information_4' }
    }
    if ($EventId -ne 16384 -and $EventId -ne 16394) {
        return [ordered]@{ classification='unqualified'; reason='event_id_not_allowed' }
    }

    $sysNode = Get-SingleXmlNode $Xml "/*[local-name()='Event']/*[local-name()='System']"
    if ($null -eq $sysNode) {
        return [ordered]@{ classification='unqualified'; reason='xml_system_node_missing' }
    }
    $userDataNodes = $Xml.SelectNodes("/*[local-name()='Event']/*[local-name()='UserData']")
    if ($null -ne $userDataNodes -and $userDataNodes.Count -gt 0) {
        return [ordered]@{ classification='unqualified'; reason='xml_unexpected_userdata' }
    }
    $xmlChannel = Get-SingleXmlNode $Xml "/*[local-name()='Event']/*[local-name()='System']/*[local-name()='Channel']"
    if ($null -eq $xmlChannel -or $xmlChannel.InnerText -cne 'Application') {
        return [ordered]@{ classification='unqualified'; reason='xml_channel_mismatch' }
    }
    $xmlProvider = Get-SingleXmlNode $Xml "/*[local-name()='Event']/*[local-name()='System']/*[local-name()='Provider']"
    if ($null -eq $xmlProvider) {
        return [ordered]@{ classification='unqualified'; reason='xml_provider_missing' }
    }
    $xmlProviderName = $xmlProvider.GetAttribute('Name')
    if ($xmlProviderName -cne $SppProviderName) {
        return [ordered]@{ classification='unqualified'; reason='xml_provider_name_mismatch' }
    }
    $xmlProviderGuid = $xmlProvider.GetAttribute('Guid')
    if (-not [string]::IsNullOrEmpty($xmlProviderGuid) -and -not $xmlProviderGuid.Equals($SppProviderGuid, [System.StringComparison]::OrdinalIgnoreCase)) {
        return [ordered]@{ classification='unqualified'; reason='xml_provider_guid_mismatch' }
    }
    $xmlLevel = Get-SingleXmlNode $Xml "/*[local-name()='Event']/*[local-name()='System']/*[local-name()='Level']"
    if ($null -eq $xmlLevel -or $xmlLevel.InnerText -cne '4') {
        return [ordered]@{ classification='unqualified'; reason='xml_level_mismatch' }
    }
    $xmlEventIdNode = Get-SingleXmlNode $Xml "/*[local-name()='Event']/*[local-name()='System']/*[local-name()='EventID']"
    if ($null -eq $xmlEventIdNode -or $xmlEventIdNode.InnerText -cne ([string]$EventId)) {
        return [ordered]@{ classification='unqualified'; reason='xml_event_id_mismatch' }
    }
    $eventDataNode = Get-SingleXmlNode $Xml "/*[local-name()='Event']/*[local-name()='EventData']"
    if ($null -eq $eventDataNode) {
        return [ordered]@{ classification='unqualified'; reason='xml_eventdata_missing' }
    }
    $dataChildren = @($eventDataNode.ChildNodes | Where-Object { $_.NodeType -eq [System.Xml.XmlNodeType]::Element })
    foreach ($childNode in $dataChildren) {
        if ($childNode.LocalName -cne 'Data') {
            return [ordered]@{ classification='unqualified'; reason='xml_unexpected_eventdata_child' }
        }
        $nameAttr = $childNode.GetAttribute('Name')
        if (-not [string]::IsNullOrEmpty($nameAttr)) {
            return [ordered]@{ classification='unqualified'; reason='xml_unexpected_named_data' }
        }
    }

    $trimmedMsg = if ($null -eq $Message) { '' } else { $Message.Trim() }
    if ([string]::IsNullOrEmpty($trimmedMsg)) {
        return [ordered]@{ classification='unqualified'; reason='message_missing' }
    }

    if ($EventId -eq 16384) {
        $qualifiers = $xmlEventIdNode.GetAttribute('Qualifiers')
        if (-not [string]::IsNullOrEmpty($qualifiers) -and $qualifiers -cne '16384') {
            return [ordered]@{ classification='unqualified'; reason='xml_event_id_qualifiers_mismatch' }
        }
        if ($dataChildren.Count -ne 2) {
            return [ordered]@{ classification='unqualified'; reason='xml_16384_data_count_mismatch' }
        }
        $scheduledUtc = [string]$dataChildren[0].InnerText
        $reasonToken = [string]$dataChildren[1].InnerText
        if (-not (Test-IsoUtcTimestamp $scheduledUtc)) {
            return [ordered]@{ classification='unqualified'; reason='xml_16384_timestamp_invalid' }
        }
        if ($reasonToken -cne 'RulesEngine') {
            return [ordered]@{ classification='unqualified'; reason='xml_16384_reason_not_rules_engine' }
        }
        $msgJp = '^ソフトウェア保護サービスの\s+([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?Z)\s+の再起動をスケジュールしました。理由:\s*RulesEngine。?$'
        $msgEn = '^Successfully scheduled Software Protection service for re-start at\s+([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?Z)\.\s*Reason:\s*RulesEngine\.?$'
        if ($trimmedMsg -cmatch $msgJp -or $trimmedMsg -cmatch $msgEn) {
            if ($Matches[1] -cne $scheduledUtc) {
                return [ordered]@{ classification='unqualified'; reason='message_16384_timestamp_mismatch' }
            }
            return [ordered]@{ classification='benign_known_security_spp'; reason='security_spp_16384_rules_engine_scheduled_restart' }
        }
        return [ordered]@{ classification='unqualified'; reason='message_16384_pattern_mismatch' }
    }

    if ($EventId -eq 16394) {
        $qualifiers = $xmlEventIdNode.GetAttribute('Qualifiers')
        if (-not [string]::IsNullOrEmpty($qualifiers) -and $qualifiers -cne '49152') {
            return [ordered]@{ classification='unqualified'; reason='xml_event_id_qualifiers_mismatch' }
        }
        if ($dataChildren.Count -ne 0) {
            return [ordered]@{ classification='unqualified'; reason='xml_16394_data_not_empty' }
        }
        $msgJp = '^オフライン\s+ダウンレベルの移行が成功しました。?$'
        $msgEn = '^Offline downlevel migration succeeded\.?$'
        if ($trimmedMsg -cmatch $msgJp -or $trimmedMsg -cmatch $msgEn) {
            return [ordered]@{ classification='benign_known_security_spp'; reason='security_spp_16394_offline_downlevel_migration_succeeded' }
        }
        return [ordered]@{ classification='unqualified'; reason='message_16394_pattern_mismatch' }
    }

    return [ordered]@{ classification='unqualified'; reason='unhandled_event_id' }
}

function Read-Channel([string]$Channel, [long]$Before) {
    # Based on the HIP-4C-4-R2 bounded EventRecordID query.
    $oldestEvent = Get-WinEvent -LogName $Channel -Oldest -MaxEvents 1
    $latestEvent = Get-WinEvent -LogName $Channel -MaxEvents 1
    if ($null -eq $oldestEvent -or $null -eq $latestEvent) {
        throw "Missing event cursor boundary in $Channel"
    }
    $oldest = [long]$oldestEvent.RecordId
    $after = [long]$latestEvent.RecordId
    if ($Before -lt $oldest -or $after -lt $Before -or $after - $Before -gt 128) {
        throw "Invalid or oversized event cursor range $Channel"
    }
    $rows = @()
    $benignIds = @()
    $unqualifiedIds = @()
    if ($after -gt $Before) {
        $records = @(Get-WinEvent -LogName $Channel -FilterXPath "*[System[EventRecordID > $Before and EventRecordID <= $after]]" |
            Sort-Object -Property RecordId)
        if ($records.Count -ne $after - $Before) { throw "Incomplete delta $Channel" }
        foreach ($event in $records) {
            $raw = [string]$event.ToXml()
            $xml = Parse-EventXmlStrict -RawXml $raw -Channel $Channel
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
            $recordId = [long]$event.RecordId
            $providerName = [string]$event.ProviderName
            $eventId = [int]$event.Id
            $levelVal = [int]$event.Level
            $classInfo = Get-EventClassification -Channel $Channel -ProviderName $providerName -EventId $eventId -Level $levelVal -Message $message -Xml $xml
            if ($classInfo.classification -eq 'benign_known_security_spp') {
                $benignIds += $recordId
            } else {
                $unqualifiedIds += $recordId
            }
            $rows += [ordered]@{
                channel=$Channel; record=$recordId; provider=$providerName;
                id=$eventId; level=$levelVal; message=$message; package=$package; version=$version;
                correlation=$correlation; utc_ms=[long](($event.TimeCreated.ToUniversalTime()-$epoch).TotalMilliseconds);
                classification=$classInfo.classification; classification_reason=$classInfo.reason;
                xml=$raw
            }
        }
    }
    $allBenignOrEmpty = ($unqualifiedIds.Count -eq 0)
    $effectiveCursor = if ($allBenignOrEmpty) { $after } else { $Before }
    return [ordered]@{
        before=$Before; after=$after; oldest=$oldest; status='ok'; count=$rows.Count;
        benign_count=$benignIds.Count; unqualified_count=$unqualifiedIds.Count;
        all_benign_or_empty=$allBenignOrEmpty; effective_cursor=$effectiveCursor;
        benign_record_ids=$benignIds; unqualified_record_ids=$unqualifiedIds;
        records=$rows
    }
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
