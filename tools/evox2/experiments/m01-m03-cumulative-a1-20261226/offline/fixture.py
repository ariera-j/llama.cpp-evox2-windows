"""Instrument isolated PS fixtures only. Never modify or start a measurement launcher."""
from inject import *
import sys
def fixture(work):
 lab=work/l
 test=lab/'tests/Test-M03AttendedBatch.ps1'
 src=loadps(launcher/'tests/Test-M03AttendedBatch.ps1')
 old=launcher/'Invoke-Attended.ps1'
 src=once(src,sha(old),sha(cl/old.name))
 # Preserve all expected counts and HOLD/Resume assertions. The dummy has no monitors or model.
 src=once(src,"    $script:active =",r"""    foreach ($asset in 'APPROVED-SEQUENCE.json','Evox2.AttendedGate.ps1') {
        Copy-Item -LiteralPath (Join-Path $source $asset) -Destination $homeDir
    }
    $script:active =""")
 src=once(src,'$utf = [Text.UTF8Encoding]::new($true)',r"""# Simulate the production gate's environment only in the generated scratch tree.
$gate = Join-Path $source 'Evox2.AttendedGate.ps1'
$codeText = [IO.File]::ReadAllText($gate)
$codeText = $codeText.Replace('[Threading.Mutex]::new($false,''Global\Evox2-AttendedBatch-M03'')','[Threading.Mutex]::new($false)')
$codeText = $codeText.Replace('Global\Evox2-AttendedBatch-M03',"Batch$token")
$codeText = $codeText.Replace(('return ''C:\llama-build\automation\Evox2-Attended.owner'''),'return (Join-Path $PSScriptRoot ''test.owner'')')
$codeText = $codeText.Replace('    Assert-A1Location $Directory','    return # fixture approval only')
$text=$text.Replace('        ''Evox2.AttendedGate.ps1''=', '        ''Evox2.AttendedGate.ps1''=')
# The original dummy does not accept grants. Exercise a real FileStream and
# mutex here. Process binding and live pipe are separate cumulative tests.
$text=$text.Replace('    $params += @(''-DispatchToken''','    $ignoreGrantFields = @(''-DispatchToken''')
$text=$text.Replace('    $pipe = New-A1Pipe $token','    $pipe = [IO.MemoryStream]::new()')
$text=$text.Replace('        Grant-A1Child $pipe $process $binding','        # dummy only')
$text=$text.Replace('        $binding = Get-A1Binding ','        $binding = ''test'' # ')
$text=$text.Replace('child=(Get-A1Identity $process); image=$process.MainModule.FileName;', 'child=$process.Id; image=$engine;')
$utf = [Text.UTF8Encoding]::new($true)
$gateBytes = $utf.GetPreamble() + $utf.GetBytes($codeText)
$gateDigest = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([byte[]]$gateBytes)).Replace('-','')
$text=$text.Replace((Get-FileHash $gate).Hash.ToLowerInvariant(),$gateDigest)
""")
 src=once(src,"    $script:active =",r"""    [IO.File]::WriteAllBytes((Join-Path $homeDir 'Evox2.AttendedGate.ps1'),[byte[]]$gateBytes)
    $script:active =""")
 # busy/abandoned injection previously attached to parent Acquire; retain the same site for the probe, inject gate in Batch case
 src=once(src,'        [IO.File]::WriteAllText($copy,$instrumented,$utf)',r"""        if ($owner -eq 'Batch') {
            $instrumented=$instrumented.Replace('    $owner = Open-A1Owner',('    throw '+$fake+[Environment]::NewLine+'    $owner = Open-A1Owner'))
        }
        [IO.File]::WriteAllText($copy,$instrumented,$utf)""")
 emit(test,src)
if __name__=='__main__':
 dest=P(sys.argv[1])
 shutil.copytree(root,dest)
 fixture(dest)

