$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$id='__RUN_ID__'
$want='__BODY_SHA256__'
$size=__BODY_BYTES__
$p=[Diagnostics.Process]::GetCurrentProcess()
try { $created=$p.StartTime.ToUniversalTime().ToFileTimeUtc() } finally { $p.Dispose() }
[Console]::WriteLine(('BOOT {0} {1} {2}' -f $id,$PID,$created))
try {
    Add-Type -TypeDefinition 'using System;
using System.IO;
using System.Threading;
using System.Threading.Tasks;

public static class PpR4Deadline {
    private static Timer watchdog;

    public static void Arm(int milliseconds) {
        watchdog = new Timer(delegate {
            Console.Error.WriteLine("R4_REMOTE_DEADLINE");
            Environment.Exit(98);
        }, null, milliseconds, Timeout.Infinite);
    }

    public static string ReadLine(int limit, int milliseconds) {
        Task<string> read = Task.Factory.StartNew(delegate {
            var line = new System.Text.StringBuilder();
            TextReader source = Console.In;
            while (line.Length <= limit) {
                int ch = source.Read();
                if (ch == 10) return line.ToString();
                if (ch < 0 || ch > 127) throw new InvalidDataException("Incomplete or invalid frame");
                if (ch == 13) {
                    if (source.Read() == 10) return line.ToString();
                    throw new InvalidDataException("Invalid line ending");
                }
                line.Append((char)ch);
            }
            throw new InvalidDataException("Frame exceeds receive bound");
        }, CancellationToken.None, TaskCreationOptions.LongRunning, TaskScheduler.Default);
        if (!read.Wait(milliseconds)) throw new TimeoutException("R4_RECEIVE_TIMEOUT");
        return read.Result;
    }
}
'
    [PpR4Deadline]::Arm(55000)
    $line=[PpR4Deadline]::ReadLine([int](4*[Math]::Ceiling($size/3.0)),8000)
    if ([string]::IsNullOrEmpty($line)) { throw 'Empty frame' }
    $body=[Convert]::FromBase64String($line)
    $hasher=[Security.Cryptography.SHA256]::Create()
    try { $actual=([BitConverter]::ToString($hasher.ComputeHash($body))).Replace('-','').ToLowerInvariant() }
    finally { $hasher.Dispose() }
    [Console]::WriteLine(('RECEIVED {0} {1} {2}' -f $id,$body.Length,$actual))
    if ($body.Length -ne $size -or $actual -cne $want) { throw 'Body length or SHA-256 mismatch' }
    $text=([Text.UTF8Encoding]::new($false,$true)).GetString($body)
    if ($text[0] -eq [char]65279) { throw 'Unexpected body BOM' }
    $tokens=$null;$errors=$null
    $null=[System.Management.Automation.Language.Parser]::ParseInput($text,[ref]$tokens,[ref]$errors)
    if ($errors.Count -ne 0) { throw ($errors -join ' ') }
    [Console]::WriteLine(('PARSED {0}' -f $id))
    $env:PP_R4_RUN_ID=$id
    $env:PP_R4_PARENT_FILETIME=[string]$created
    $env:PP_R4_BODY_SHA256=$actual
    $env:PP_R4_BODY_BYTES=[string]$size
    & ([ScriptBlock]::Create($text))
    [Console]::WriteLine(('DONE {0} 0' -f $id))
    exit 0
} catch {
    [Console]::Error.WriteLine(('HOLD {0} {1}' -f $id,$_.Exception.Message))
    exit 23
}
