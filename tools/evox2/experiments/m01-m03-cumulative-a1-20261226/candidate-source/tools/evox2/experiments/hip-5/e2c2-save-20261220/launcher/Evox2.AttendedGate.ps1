#requires -Version 5.1
# Shared by attended entry points. This file is pinned before dot-sourcing.
function Assert-A1([bool]$Ok,[string]$Reason) {
    if (!$Ok) { throw "A1 HOLD: $Reason" }
}

function Assert-A1Location([string]$Directory) {
    Assert-A1 ($Directory -ceq 'C:\llama-build\automation\cum-a1-1226\launcher') 'Wrong canonical launcher'
    $item = Get-Item -Force -LiteralPath $Directory
    foreach ($subdir in 'batches','runs') {
        $outputPath = Join-Path $Directory $subdir
        if (Test-Path -LiteralPath $outputPath) {
            $outputItem = Get-Item -Force -LiteralPath $outputPath
            Assert-A1 ($outputItem.PSIsContainer -and !($outputItem.Attributes -band [IO.FileAttributes]::ReparsePoint)) 'Unsafe write root'
        }
    }
    while ($item) {
        Assert-A1 (($item -is [IO.DirectoryInfo]) -and !($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) 'Reparse point'
        $item = $item.Parent
    }
}

function Get-A1Hash([string]$Path) {
    $item = Get-Item -LiteralPath $Path -Force
    Assert-A1 (!($item -is [IO.DirectoryInfo]) -and !($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) 'Unsafe asset'
    return (Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Get-A1Digest([string]$Text) {
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try {
        $bytes = $algorithm.ComputeHash([Text.Encoding]::UTF8.GetBytes($Text))
        return [BitConverter]::ToString($bytes).Replace('-','').ToLowerInvariant()
    } finally { $algorithm.Dispose() }
}

function Assert-A1Order([string[]]$Sequence,$Catalog,$Policy,[string]$Kind,[string]$Request) {
    Assert-A1 ($Policy.schema -eq 1 -and $Policy.status -ceq 'APPROVED' -and $Policy.kind -ceq $Kind -and
        $Policy.cases -is [array] -and $Sequence.Count -ge 1 -and $Sequence.Count -eq $Policy.cases.Count -and
        $Request -cmatch '\A[0-9a-f]{64}\z') 'Safety approval required'
    for ($i=0; $i -lt $Sequence.Count; $i++) {
        $label = $Sequence[$i]
        $proof = $Policy.cases[$i]
        $definition = $Catalog.PSObject.Properties[$label].Value
        Assert-A1 ($definition -and $definition.preparation_status -ceq 'READY' -and
            $label -cmatch '\A[a-z0-9-]+\z' -and $label -ceq $proof.case -and
            $label -cne 'b08-original' -and $proof.verdict -ceq 'SAFETY_CONFIRMED' -and
            ($proof.prior_runs -is [int] -or $proof.prior_runs -is [long]) -and $proof.prior_runs -in 1,2 -and $proof.evidence_sha256 -cmatch '\A[a-f0-9]{64}\z' -and
            $proof.definition_sha256 -ceq (Get-A1Digest (ConvertTo-Json -InputObject $definition -Compress -Depth 16))) 'Ordered safety proof'
    }
}

function Assert-A1Release($Directory,$Sequence,$Kind,$Request) {
    Assert-A1Location $Directory
    Assert-A1 ($Request -ceq 'aebe1455df41408e15327acb49c0603133a265be2ef4efe541b9ebbd2f0d1bf9') 'Unpinned approval'
    Assert-A1 ((Get-A1Hash (Join-Path $Directory 'ATTENDED-RUNS.json')) -ceq 'ccd099337e5a30f1083b013bb72b5ae21bef2a8037dc9ccce8e3689c43a16857') 'Catalog drift'
    $path = Join-Path $Directory 'APPROVED-SEQUENCE.json'
    Assert-A1 ((Get-A1Hash $path) -ceq $Request) 'Approval digest mismatch'
    $policy = Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
    $catalog = Get-Content -LiteralPath (Join-Path $Directory 'ATTENDED-RUNS.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    Assert-A1Order $Sequence $catalog $policy $Kind $Request
}

function Get-A1OwnerPath {
    return 'C:\llama-build\automation\Evox2-Attended.owner'
}

function Write-A1Record($File,[string]$Value) {
    $bytes = [Text.Encoding]::UTF8.GetBytes($Value)
    $File.Position = 0
    $File.SetLength(0)
    $File.Write($bytes,0,$bytes.Length)
    $File.Flush($true)
}

function Open-A1Owner([string]$Kind,[string]$Identity,[string]$ResumeId) {
    $path = Get-A1OwnerPath
    # AccessDenied, Busy and Abandoned all terminate before any child dispatch.
    try { $mutex = [Threading.Mutex]::new($false,'Global\Evox2-AttendedBatch-M03') }
    catch [UnauthorizedAccessException] { throw 'A1 ACCESS_DENIED Global' }
    $owned = $false
    $file = $null
    try {
        try { $owned = $mutex.WaitOne(0) }
        catch [Threading.AbandonedMutexException] {
            $owned = $true
            throw 'ABANDONED Global, retain evidence'
        }
        Assert-A1 $owned 'Busy Global'
        if ($ResumeId) {
            Assert-A1 ($Kind -ceq 'Batch' -and $ResumeId -cmatch '\A[0-9a-f]{32}\z') 'Bad resume owner'
            $entry = Get-Item -Force -LiteralPath $path
            Assert-A1 (!($entry.Attributes -band [IO.FileAttributes]::ReparsePoint)) 'Unsafe owner marker'
            $file = [IO.File]::Open($path,'Open','ReadWrite','None')
            $expected = "PAUSED|$ResumeId|$Identity"
            $data = [byte[]]::new($expected.Length)
            Assert-A1 ($file.Length -eq $data.Length -and $file.Read($data,0,$data.Length) -eq $data.Length -and
                [Text.Encoding]::ASCII.GetString($data) -ceq $expected) 'Resume owner mismatch'
        } else {
            Assert-A1 (!$([IO.File]::Exists($path))) 'Residual owner record: manual M-19 review required'
            $file = [IO.File]::Open($path,'CreateNew','ReadWrite','None')
        }
        $self = [Diagnostics.Process]::GetCurrentProcess()
        # A rejected Resume must not consume or change the pause marker.
        if ($ResumeId) { return @{mutex=$mutex;stream=$file;identity=$Identity;path=$path;pending=$true} }
        Write-A1Record $file "OWNED|$Kind|$Identity|$PID|$($self.StartTime.ToFileTimeUtc())|$($self.SessionId)|$($self.MainModule.FileName)"
        return @{mutex=$mutex;stream=$file;identity=$Identity;path=$path}
    } catch {
        $failure = $_.Exception
        if ($file) { $file.Dispose() }
        if ($owned) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
        if ($failure.GetBaseException() -is [UnauthorizedAccessException]) { throw 'A1 ACCESS_DENIED owner' }
        throw
    }
}

function Confirm-A1Resume($Owner,$Batch) {
    Assert-A1 ($Owner.pending -and $Owner.stream.CanWrite) 'Missing paused lease'
    $Owner.pending = $false
    Write-A1Record $Owner.stream "RESUMING|$Batch|$($Owner.identity)|$PID"
}

function Close-A1Owner($Owner,[string]$Outcome,[string]$Batch) {
    if (!$Owner) { return }
    try {
        try {
            if ($Owner.pending) { return }
            if ($Outcome -ceq 'ABORTED_OPERATOR') {
                Assert-A1 ($Batch -cmatch '\A[0-9a-f]{32}\z') 'Invalid pause'
                Write-A1Record $Owner.stream "PAUSED|$Batch|$($Owner.identity)"
            } elseif ($Outcome -cne 'COMPLETED_REVIEW_REQUIRED') {
                Write-A1Record $Owner.stream "HOLD|$Batch|$($Owner.identity)|$PID"
            }
        } finally { $Owner.stream.Dispose() }
        if ($Outcome -ceq 'COMPLETED_REVIEW_REQUIRED') { [IO.File]::Delete($Owner.path) }
    } finally {
        $Owner.mutex.ReleaseMutex()
        $Owner.mutex.Dispose()
    }
}

function Initialize-A1Peer {
    if (!('Evox2A1.Peer' -as [type])) {
        Add-Type -Namespace Evox2A1 -Name Peer -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("kernel32.dll", SetLastError=true)]
public static extern bool GetNamedPipeClientProcessId(Microsoft.Win32.SafeHandles.SafePipeHandle h, out uint id);
[System.Runtime.InteropServices.DllImport("kernel32.dll", SetLastError=true)]
public static extern bool GetNamedPipeServerProcessId(Microsoft.Win32.SafeHandles.SafePipeHandle h, out uint id);
'@
    }
}

function Test-A1GlobalOccupied {
    $probe = [Threading.Mutex]::OpenExisting('Global\Evox2-AttendedBatch-M03')
    try {
        try { $unexpected = $probe.WaitOne(0) }
        catch [Threading.AbandonedMutexException] {
            $probe.ReleaseMutex()
            throw 'Abandoned supervisor'
        }
        if ($unexpected) {
            $probe.ReleaseMutex()
            throw 'Missing exclusive supervisor'
        }
    } finally { $probe.Dispose() }
}

function Get-A1Identity($Process) {
    $null = $Process.Handle
    $self = [Diagnostics.Process]::GetCurrentProcess()
    Assert-A1 (!$Process.HasExited -and $Process.SessionId -eq $self.SessionId -and
        $Process.MainModule.FileName -ieq $self.MainModule.FileName) 'Session or engine mismatch'
    return "$($Process.Id)/$($Process.StartTime.ToFileTimeUtc())/$($Process.SessionId)"
}

function Get-A1Binding($ProcessOwner,$Worker,$Token,$Batch,$Index,$Label,$Boot,$Luid,$SystemId,$ApplicationId,$Approval) {
    $fields = @((Get-A1Identity $ProcessOwner),(Get-A1Identity $Worker),$Token,$Batch,$Index,$Label,$Boot,
        $Luid,$SystemId,$ApplicationId,$Approval,(Get-A1Hash (Join-Path $PSScriptRoot 'Invoke-AttendedBatch.ps1')),
        (Get-A1Hash (Join-Path $PSScriptRoot 'Invoke-Attended.ps1')))
    return Get-A1Digest ($fields -join '|')
}

function New-A1Pipe([string]$Token) {
    Initialize-A1Peer
    return [IO.Pipes.NamedPipeServerStream]::new("Evox2-A1-$Token",'Out',1,'Byte','Asynchronous')
}

function Grant-A1Child($Server,$Worker,[string]$Binding) {
    $wait = $Server.BeginWaitForConnection($null,$null)
    if (!$wait.AsyncWaitHandle.WaitOne(15000)) { throw 'Child handshake timeout' }
    $Server.EndWaitForConnection($wait)
    [uint32]$peerId = 0
    Assert-A1 ([Evox2A1.Peer]::GetNamedPipeClientProcessId($Server.SafePipeHandle,[ref]$peerId) -and
        $peerId -eq $Worker.Id -and !$Worker.HasExited) 'Wrong child'
    $bytes = [Text.Encoding]::ASCII.GetBytes($Binding)
    $write = $Server.BeginWrite($bytes,0,$bytes.Length,$null,$null)
    Assert-A1 ($write.AsyncWaitHandle.WaitOne(5000)) 'Grant write timeout'
    $Server.EndWrite($write)
    $Server.Flush()
}

function Receive-A1Grant($OwnerId,$Token,$Batch,$Index,$Label,$Boot,$Luid,$SystemId,$ApplicationId,$Approval) {
    Assert-A1 ($OwnerId -gt 0 -and $OwnerId -ne $PID -and $Token -cmatch '\A[a-f0-9]{32}\z' -and
        $Batch -cmatch '\A[a-f0-9]{32}\z' -and $Index -ge 0 -and $Index -lt 50) 'Incomplete child claim'
    Initialize-A1Peer
    Test-A1GlobalOccupied
    $client = [IO.Pipes.NamedPipeClientStream]::new('.',"Evox2-A1-$Token",'In','Asynchronous',[Security.Principal.TokenImpersonationLevel]::Identification)
    try {
        $client.Connect(15000)
        [uint32]$peerId = 0
        Assert-A1 ([Evox2A1.Peer]::GetNamedPipeServerProcessId($client.SafePipeHandle,[ref]$peerId) -and
            $peerId -eq $OwnerId) 'Wrong supervisor'
        $parentProcess = [Diagnostics.Process]::GetProcessById($OwnerId)
        $expected = Get-A1Binding $parentProcess ([Diagnostics.Process]::GetCurrentProcess()) $Token $Batch $Index $Label $Boot $Luid $SystemId $ApplicationId $Approval
        $data = [byte[]]::new(64)
        $timer = [Diagnostics.Stopwatch]::StartNew()
        $offset = 0
        while ($offset -lt 64) {
            $read = $client.BeginRead($data,$offset,64-$offset,$null,$null)
            $left = 15000 - [int]$timer.ElapsedMilliseconds
            Assert-A1 ($left -gt 0 -and $read.AsyncWaitHandle.WaitOne($left)) 'Grant timeout'
            $count = $client.EndRead($read)
            Assert-A1 ($count -gt 0) 'Truncated grant'
            $offset += $count
        }
        Assert-A1 ([Text.Encoding]::ASCII.GetString($data) -ceq $expected -and !$parentProcess.HasExited) 'Invalid grant'
        $rootDir = Join-Path $PSScriptRoot 'batches'
        $grantDir = Join-Path $rootDir $Batch
        $receiptPath = Join-Path $grantDir "$Index.owner.json"
        foreach ($entry in $grantDir,$receiptPath,(Join-Path $rootDir 'active')) {
            $attr = [IO.File]::GetAttributes($entry)
            Assert-A1 (!($attr -band [IO.FileAttributes]::ReparsePoint)) 'Unsafe delegation path'
        }
        Assert-A1 ((Get-Item -LiteralPath $receiptPath).Length -le 4096) 'Oversize delegation receipt'
        $permit = Get-Content -Raw -LiteralPath (Join-Path $grantDir "$Index.owner.json") -Encoding UTF8 | ConvertFrom-Json
        Assert-A1 ([IO.File]::ReadAllText((Join-Path $rootDir 'active')) -ceq $Batch -and
            $permit.binding -ceq $expected -and $permit.batch -ceq $Batch -and $permit.slot -eq $Index -and
            $permit.case -ceq $Label -and $permit.approval -ceq $Approval -and
            $permit.parent -ceq (Get-A1Identity $parentProcess) -and
            $permit.child -ceq (Get-A1Identity ([Diagnostics.Process]::GetCurrentProcess())) -and
            $permit.image -ieq $parentProcess.MainModule.FileName -and
            !(Test-Path -LiteralPath (Join-Path $grantDir 'stop'))) 'No live supervisor receipt'
        return $parentProcess
    } finally { $client.Dispose() }
}
