#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Reader,
    [Parameter(Mandatory=$true)][string]$Launcher,
    [switch]$Baseline
)

$ErrorActionPreference = 'Stop'
$Reader = (Resolve-Path -LiteralPath $Reader).Path
$Launcher = (Resolve-Path -LiteralPath $Launcher).Path
function Assert-Case([string]$Name, [bool]$Condition) {
    if (!$Condition) { throw "FAIL $Name" }
    Write-Output "PASS $Name"
}

foreach ($path in $Reader, $Launcher, $PSCommandPath) {
    $bytes = [IO.File]::ReadAllBytes($path)
    $parseErrors = $null
    $ast = [System.Management.Automation.Language.Parser]::ParseFile($path, [ref]$null, [ref]$parseErrors)
    $reserved = $ast.Find({ param($node) $node -is [System.Management.Automation.Language.VariableExpressionAst] -and
        $node.VariablePath.UserPath -eq 'input' }, $true)
    Assert-Case "BOM, AST and reserved variable: $(Split-Path -Leaf $path)" (
        $bytes[0] -eq 239 -and $bytes[1] -eq 187 -and $bytes[2] -eq 191 -and !$parseErrors.Count -and !$reserved)
}
$launcherAst = [System.Management.Automation.Language.Parser]::ParseFile($Launcher, [ref]$null, [ref]$null)
$gate = $launcherAst.Find({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and
    $node.Name -eq 'Test-EventDeltaClean' }, $true)
. ([scriptblock]::Create($gate.Extent.Text))
$cleanMode = $launcherAst.Find({ param($node) $node -is [System.Management.Automation.Language.AssignmentStatementAst] -and
    $node.Left.Extent.Text -ceq '$record.event_clean_mode' }, $true)
$setCleanMode = [scriptblock]::Create($cleanMode.Extent.Text)

function Test-CleanMode($eventData, [int]$rawCount, [string]$Expected) {
    $record = @{}
    . $setCleanMode
    Assert-Case "clean-mode label $Expected (records=$rawCount)" ($record.event_clean_mode -ceq $Expected)
}

function New-Event([long]$Record, [string]$Channel, [string]$Provider, $Id, $Level, [string]$Message, [string]$Raw) {
    $event = [pscustomobject]@{
        RecordId=$Record; LogName=$Channel; ProviderName=$Provider; Id=$Id; Level=$Level
        Message=$Message; Raw=$Raw; TimeCreated=[DateTime]::Parse('2026-12-23T00:00:00Z')
    }
    Add-Member -InputObject $event -MemberType ScriptMethod -Name ToXml -Value { $this.Raw }
    return $event
}

function Copy-EventAt($Event, [long]$Record) {
    $xml = $Event.Raw.Replace("<EventRecordID>$($Event.RecordId)</EventRecordID>", "<EventRecordID>$Record</EventRecordID>")
    return New-Event $Record $Event.LogName $Event.ProviderName $Event.Id $Event.Level $Event.Message $xml
}

$fixtureDir = Join-Path $PSScriptRoot 'fixtures'
$fixtures = @{}
foreach ($item in (Get-Content -LiteralPath (Join-Path $fixtureDir 'provenance.json') -Raw | ConvertFrom-Json)) {
    $path = Join-Path $fixtureDir $item.file
    Assert-Case "saved XML SHA256 $($item.record)" ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -eq $item.xml_sha256)
    $fixtures[[int]$item.record] = New-Event $item.record 'Application' $item.provider $item.id $item.level $item.message ([IO.File]::ReadAllText($path))
}

# The script is exercised through its normal entry point. A local function supplies the three WinEvent queries.
function Get-WinEvent {
    param([string]$LogName, [switch]$Oldest, [int]$MaxEvents, [string]$FilterXPath)
    $channel = $mock[$LogName]
    if ($Oldest -and $MaxEvents -eq 1) { return [pscustomobject]@{ RecordId=$channel.oldest } }
    if ($MaxEvents -eq 1) { return [pscustomobject]@{ RecordId=$channel.after } }
    if ($FilterXPath -ceq "*[System[EventRecordID > $($channel.before) and EventRecordID <= $($channel.after)]]") {
        return $channel.records
    }
    throw "Unexpected Get-WinEvent arguments for $LogName"
}

function Read-Audit($AppRecords, [long]$AppBefore, [long]$AppAfter, $SystemRecords = @(), [long]$SystemAfter = 100,
        [long]$AppOldest = 1) {
    $mock = @{
        Application = @{ before=$AppBefore; after=$AppAfter; oldest=$AppOldest; records=$AppRecords }
        System = @{ before=100; after=$SystemAfter; oldest=1; records=$SystemRecords }
    }
    $savedOut = [Console]::Out
    $savedErr = [Console]::Error
    $captureOut = [IO.StringWriter]::new()
    $captureErr = [IO.StringWriter]::new()
    try {
        [Console]::SetOut($captureOut)
        [Console]::SetError($captureErr)
        $global:LASTEXITCODE = 0
        & $Reader -SystemBefore 100 -ApplicationBefore $AppBefore
        $code = $LASTEXITCODE
        $stdout = $captureOut.ToString()
        $stderr = $captureErr.ToString()
    } finally {
        [Console]::SetOut($savedOut)
        [Console]::SetError($savedErr)
        $captureOut.Dispose()
        $captureErr.Dispose()
    }
    $frame = if ($stdout) { $stdout | ConvertFrom-Json }
    return @{ Code=$code; Frame=$frame; Error=$stderr }
}

function Assert-Delta([string]$Name, $Audit, [int]$Benign, [int]$Unqualified, $Original) {
    $app = $Audit.Frame.channels.Application
    $clean = $Unqualified -eq 0
    $observed = @{ System=$Audit.Frame.channels.System.after; Application=$app.after }
    Assert-Case "$Name counts, audit status and effective cursor" ($Audit.Code -eq 0 -and
        $Audit.Frame.kind -ceq 'events' -and $app.status -ceq 'ok' -and
        $app.count -eq ($Benign + $Unqualified) -and $app.benign_count -eq $Benign -and
        $app.unqualified_count -eq $Unqualified -and $app.all_benign_or_empty -eq $clean -and
        @($app.benign_record_ids).Count -eq $Benign -and @($app.unqualified_record_ids).Count -eq $Unqualified -and
        $app.effective_cursor -eq $(if ($clean) { $app.after } else { $app.before }))
    for ($index = 0; $index -lt $Original.Count; $index++) {
        $row = $app.records[$index]
        $expected = $Original[$index]
        if ($row.record -ne $expected.RecordId -or $row.provider -cne $expected.ProviderName -or
            $row.id -ne [int]$expected.Id -or $row.level -ne [int]$expected.Level -or
            ![string]::Equals($row.message, $expected.Message, [StringComparison]::Ordinal) -or
            ![string]::Equals($row.xml, $expected.Raw, [StringComparison]::Ordinal) -or
            ($row.PSObject.Properties.Name -join ',') -cne 'channel,record,provider,id,level,message,package,version,correlation,utc_ms,classification,classification_reason,xml') {
            throw "FAIL $Name evidence row $index"
        }
    }
    Assert-Case "$Name evidence and gate" (
        (Test-EventDeltaClean $Audit.Frame $observed) -eq ($clean -and !$Audit.Frame.channels.System.unqualified_count))
}

function Assert-FailedRead([string]$Name, $Audit, [string]$ErrorText) {
    Assert-Case "$Name remains HOLD" ($Audit.Code -eq 1 -and $null -eq $Audit.Frame -and
        $Audit.Error.StartsWith($ErrorText, [StringComparison]::Ordinal) -and !(Test-EventDeltaClean $Audit.Frame $null))
}

$expectedNew = if ($Baseline) { 0 } else { 1 }
$defender = $fixtures[50965]
$edge = $fixtures[50944]
foreach ($event in $defender, $edge, $fixtures[51888], $fixtures[53501], $fixtures[53502]) {
    $audit = Read-Audit @($event) ($event.RecordId - 1) $event.RecordId
    $former = $event.ProviderName -ceq 'Microsoft-Windows-Security-SPP'
    $benign = if ($former) { 1 } else { $expectedNew }
    Assert-Delta "saved $($event.RecordId)" $audit $benign (1 - $benign) @($event)
    $expectedClass = if ($former) { 'benign_known_security_spp' } elseif ($Baseline) { 'unqualified' } else { 'benign_known_m02' }
    $expectedReason = if ($event.Id -eq 16394) { 'security_spp_16394_offline_downlevel_migration_succeeded' }
        elseif ($event.Id -eq 16384) { 'security_spp_16384_rules_engine_scheduled_restart' }
        elseif ($Baseline) { 'provider_not_security_spp' }
        elseif ($event.Id -eq 15) { 'm02_securitycenter_15_defender_state_on' }
        else { 'm02_edgeupdate_0_service_stopped' }
    $row = $audit.Frame.channels.Application.records[0]
    Assert-Case "classification/reason $($event.RecordId)" ($row.classification -ceq $expectedClass -and $row.classification_reason -ceq $expectedReason)
    if ($former) { Test-CleanMode $audit.Frame 1 'benign_security_spp_only' }
}

$pair = @((Copy-EventAt $edge 201), (Copy-EventAt $defender 202))
$multiple = @($pair[0], $pair[1], (Copy-EventAt $defender 203), (Copy-EventAt $edge 204), (Copy-EventAt $fixtures[53502] 205))
$audit = Read-Audit $pair 200 202
Assert-Delta 'both M-02 rules in one interval' $audit (2 * $expectedNew) (2 - 2 * $expectedNew) $pair
if (!$Baseline) { Test-CleanMode $audit.Frame 2 'benign_known_only' }
$audit = Read-Audit $multiple 200 205
Assert-Delta 'repeated events and Security-SPP' $audit (1 + 4 * $expectedNew) (4 - 4 * $expectedNew) $multiple
$audit = Read-Audit @() 200 200
Assert-Delta 'empty delta' $audit 0 0 @()
Test-CleanMode $audit.Frame 0 'zero_delta'

# Each valid-XML mutation must preserve the input row and hold.
$mutations = @(
    @('provider', $defender, "Name='SecurityCenter'", "Name='OtherCenter'"),
    @('event ID', $defender, '>15</EventID>', '>16</EventID>'),
    @('level', $defender, '<Level>4', '<Level>3'),
    @('channel', $defender, '<Channel>Application', '<Channel>System'),
    @('product', $defender, '>Windows Defender<', '>Other Defender<'),
    @('off', $defender, '_STATE_ON<', '_STATE_OFF<'),
    @('unknown state', $defender, '_STATE_ON<', '_STATE_UNKNOWN<'),
    @('state prefix', $defender, '_STATE_ON<', '_STATE_ON_OTHER<'),
    @('state case', $defender, '_STATE_ON<', '_STATE_On<'),
    @('ordinal state', $defender, '_STATE_ON<', '_STATE_O&#xAD;N<'),
    @('different edge data', $edge, '>Service stopped<', '>Service started<'),
    @('edge substring', $edge, '>Service stopped<', '>Service stopped unexpectedly<'),
    @('edge whitespace', $edge, '>Service stopped<', '>Service stopped <'),
    @('edge extra unnamed data', $edge, '</EventData>', '<Data>extra</Data></EventData>'),
    @('edge named data', $edge, '<Data>', "<Data Name='Message'>"),
    @('missing data with exact message', $edge, '<EventData><Data>Service stopped</Data></EventData>', ''),
    @('missing level', $edge, '<Level>4</Level>', ''),
    @('missing provider', $edge, "<Provider Name='edgeupdate'/>", ''),
    @('missing ID', $edge, "<EventID Qualifiers='0'>0</EventID>", ''),
    @('missing qualifiers', $edge, " Qualifiers='0'", ''),
    @('unknown qualifiers', $edge, " Qualifiers='0'", " Qualifiers='1'"),
    @('provider GUID absent in observed schema', $edge, "Name='edgeupdate'", "Name='edgeupdate' Guid='{12345678-1234-1234-1234-123456789abc}'"),
    @('duplicate provider', $edge, "Name='edgeupdate'/>", "Name='edgeupdate'/><Provider Name='edgeupdate'/>"),
    @('contradictory level', $edge, '</Level>', '</Level><Level>2</Level>'),
    @('foreign duplicate level', $edge, '</Level>', "</Level><Level xmlns='urn:other'>2</Level>"),
    @('duplicate identical ID', $edge, '</EventID>', "</EventID><EventID Qualifiers='0'>0</EventID>"),
    @('duplicate XML channel', $edge, '</Channel>', '</Channel><Channel>System</Channel>'),
    @('duplicate System', $edge, '</System>', '</System><System/>'),
    @('duplicate EventData', $edge, '</EventData>', '</EventData><EventData/>'),
    @('UserData', $edge, '</EventData>', '</EventData><UserData/>'),
    @('nested text', $edge, '>Service stopped<', '><Value>Service stopped</Value><'),
    @('wrong namespace', $edge, 'http://schemas.microsoft.com/win/2004/08/events/event', 'urn:wrong'),
    @('nested foreign Data', $edge, '<Data>', "<Data xmlns='urn:wrong'>"),
    @('record ID mismatch', $edge, '>50944</EventRecordID>', '>50945</EventRecordID>'),
    @('version mismatch', $edge, '<Version>0', '<Version>1'),
    @('opcode mismatch', $edge, '<Opcode>0', '<Opcode>1'),
    @('task mismatch', $edge, '<Task>0', '<Task>1'),
    @('keywords mismatch', $edge, '>0x80000000000000<', '>0x90000000000000<')
)
foreach ($case in $mutations) {
    $name, $original, $old, $new = $case
    $event = Copy-EventAt $original $original.RecordId
    $event.Raw = $event.Raw.Replace($old, $new)
    if ($event.Raw -ceq $original.Raw) { throw "Test mutation did not apply: $name" }
    Assert-Delta $name (Read-Audit @($event) ($event.RecordId - 1) $event.RecordId) 0 1 @($event)
}

foreach ($case in @(
    @('outer channel mismatch','LogName','System'), @('outer ID mismatch','Id',1), @('outer ID missing','Id',$null),
    @('outer level mismatch','Level',3), @('outer provider mismatch','ProviderName','edgeupdatem'),
    @('different rendered message','Message','Service started.'), @('rendered substring','Message','Service stopped. Unexpected'),
    @('missing rendered message','Message','')
)) {
    $name, $property, $value = $case
    $event = Copy-EventAt $edge $edge.RecordId
    $event.$property = $value
    Assert-Delta $name (Read-Audit @($event) ($event.RecordId - 1) $event.RecordId) 0 1 @($event)
}

foreach ($case in @(@('malformed XML','<Event>','Invalid event XML'),
                    @('missing XML','','Empty event XML'),
                    @('prohibited DTD',"<!DOCTYPE Event>$($edge.Raw)",'Invalid event XML'))) {
    $name, $xml, $errorText = $case
    $event = Copy-EventAt $edge 203
    $event.Raw = $xml
    Assert-FailedRead $name (Read-Audit ($pair + @($event)) 200 203) $errorText
}
Assert-FailedRead 'incomplete Application delta with benign candidate' (Read-Audit @($pair[0]) 200 202) 'Incomplete delta'
Assert-FailedRead 'incomplete System delta with benign candidates' (Read-Audit $pair 200 202 @() 101) 'Incomplete delta'
Assert-FailedRead 'cursor predates oldest' (Read-Audit $pair 200 202 @() 100 201) 'Invalid or oversized event cursor'
Assert-FailedRead 'cursor ahead of latest' (Read-Audit $pair 203 202) 'Invalid or oversized event cursor'
Assert-FailedRead 'cursor beyond maximum range' (Read-Audit $pair 200 329) 'Invalid or oversized event cursor'
$duplicates = @($pair[0], $pair[0])
Assert-Delta 'count matches but record IDs repeat' (Read-Audit $duplicates 200 202) 0 2 $duplicates
$audit = Read-Audit $pair 200 202
Assert-Case 'launcher rejects later watermark' (
    !(Test-EventDeltaClean $audit.Frame @{ System=100; Application=203 }))
$audit.Frame.channels.Application.status = 'incomplete'
Assert-Case 'launcher rejects incomplete channel status' (!(Test-EventDeltaClean $audit.Frame $null))

foreach ($fault in @(
    @('GPU reset','System','Display',4101), @('WHEA','System','Microsoft-Windows-WHEA-Logger',18),
    @('BugCheck','System','Microsoft-Windows-WER-SystemErrorReporting',1001),
    @('unexpected shutdown','System','EventLog',6008), @('storage','System','disk',7),
    @('unknown','Application','UnknownProvider',99), @('WER','Application','Windows Error Reporting',1001)
)) {
    $name, $channel, $provider, $id = $fault
    $recordId = if ($channel -eq 'System') { 101 } else { 203 }
    $xml = "<Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'><System><Provider Name='$provider'/><EventID>$id</EventID><Level>2</Level><EventRecordID>$recordId</EventRecordID><Channel>$channel</Channel></System></Event>"
    $event = New-Event $recordId $channel $provider $id 2 "fixture $name" $xml
    if ($channel -eq 'System') {
        $audit = Read-Audit $pair 200 202 @($event) 101
        Assert-Delta "mixed $name" $audit (2 * $expectedNew) (2 - 2 * $expectedNew) $pair
        $row = $audit.Frame.channels.System.records[0]
        Assert-Case "mixed $name original System record remains unqualified" ($audit.Frame.channels.System.unqualified_count -eq 1 -and
            $audit.Frame.channels.System.effective_cursor -eq 100 -and $row.classification -ceq 'unqualified' -and
            $row.classification_reason -ceq 'channel_not_application' -and $row.xml -ceq $xml)
    } else {
        $combined = $pair + @($event)
        $audit = Read-Audit $combined 200 203
        Assert-Delta "mixed $name" $audit (2 * $expectedNew) (3 - 2 * $expectedNew) $combined
        Assert-Case "mixed $name original Application record remains unqualified" (
            $audit.Frame.channels.Application.records[2].classification -ceq 'unqualified' -and
            $audit.Frame.channels.Application.records[2].classification_reason -ceq 'provider_not_security_spp')
    }
}

# Feed the collected result into the actual final review condition, with all other evidence simulated.
$reviewGate = $launcherAst.Find({ param($node)
    $node -is [System.Management.Automation.Language.IfStatementAst] -and
    $node.Extent.Text.StartsWith('if (!$record.error -and !$record.stop_reason')
}, $true)
$qualify = [scriptblock]::Create($reviewGate.Extent.Text)
$Case = 'fixture'
$cell = @{ arguments=@('-c', '4096'); expected_prompt=$null }
$audit = Read-Audit $pair 200 202
$record = @{
    status='HOLD'; event_clean=(Test-EventDeltaClean $audit.Frame @{ System=100; Application=202 })
    child_exit_verified=$true; child_exit=0; job_query_ok=$true; residual_pids=@()
    finished_memory=@{ ram=16GB; commit=16GB }; pmode_after=@{ ProbeSucceeded=$true; Mode='Performance' }
    wddm_before=@{ instance_name='gpu'; dedicated_bytes=0; shared_bytes=0 }
    wddm_after=@{ ok=$true; instance_name='gpu'; dedicated_bytes=0; shared_bytes=0 }
    boot_before=@{ boot_time_filetime='1'; boot_record_id=1 }; boot_after=@{ boot_time_filetime='1'; boot_record_id=1 }
    ram_detail_exit_state=@{ exit_code_ok=$true; exit_code=0 }; adlx_samples=1
    adlx_exited=$true; adlx_exit=0; adlx_target_exit_verified=$true; ram_detail_target_exit_verified=$true
    resource_exited=$true; resource_exit=0; resource_samples_verified=$true
    ram_detail=@{ Status='Complete'; NativeMissing=0; Monitor=@{ ProcessFailures=0 }
        SystemRecovery='WithinTolerance'; GpuRecovery=@{ Status='WithinTolerance' } }
    cli_metrics=@{ ActualContext=4096 }
}
. $qualify
$expectedStatus = if ($Baseline) { 'HOLD' } else { 'OPERATOR_REVIEW_REQUIRED' }
Assert-Case "final gate with otherwise healthy simulated run: $expectedStatus" ($record.status -ceq $expectedStatus)
# On the baseline use an empty-delta-equivalent event result to exercise the same independent gates.
$record.event_clean = $true
foreach ($fault in @(
    @($record.boot_after, 'boot_time_filetime', '2'),
    @($record.boot_after, 'boot_record_id', 2),
    @($record.wddm_after, 'instance_name', 'different-luid'),
    @($record.wddm_after, 'ok', $false),
    @($record, 'stop_reason', 'monitor_ended'),
    @($record, 'child_exit_verified', $false),
    @($record, 'resource_samples_verified', $false),
    @($record, 'cleanup_or_collection_error', 'Incomplete delta System'),
    @($record, 'event_clean', $false)
)) {
    $object, $key, $value = $fault
    $previous = $object[$key]
    $object[$key] = $value
    $record.status = 'HOLD'
    . $qualify
    Assert-Case "final independent gate holds for $key" ($record.status -ceq 'HOLD')
    $object[$key] = $previous
}
