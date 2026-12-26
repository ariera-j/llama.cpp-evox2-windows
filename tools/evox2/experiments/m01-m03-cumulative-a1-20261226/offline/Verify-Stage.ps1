#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$StageRoot,
    [Parameter(Mandatory)][string]$Manifest,
    [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$ManifestHash
)
$ErrorActionPreference = 'Stop'
function Assert-Inventory($ok, $label) {
    if (!$ok) { throw "Inventory HOLD $label" }
}
Assert-Inventory ((Get-FileHash -LiteralPath $Manifest -Algorithm SHA256).Hash -eq $ManifestHash) 'manifest'
$expected = @{}
foreach ($row in (Import-Csv -Delimiter ([char]9) -Encoding UTF8 -LiteralPath $Manifest)) {
    $key = $row.relative_path
    Assert-Inventory ($key -cmatch '^(launcher|tools)/[A-Za-z0-9_./-]+$' -and !$expected.ContainsKey($key)) $key
    $expected[$key] = $row
}
Assert-Inventory ($expected.Count -eq 130) 'count'
$dir = Get-Item -Force -LiteralPath $StageRoot
for ($ancestor=$dir; $ancestor; $ancestor=$ancestor.Parent) {
    Assert-Inventory ($ancestor -is [IO.DirectoryInfo] -and !($ancestor.Attributes -band [IO.FileAttributes]::ReparsePoint)) 'ancestor'
}
$stack = [Collections.Stack]::new()
$stack.Push($dir)
$count = 0
while ($stack.Count) {
    $directory = $stack.Pop()
    foreach ($file in $directory.GetFileSystemInfos()) {
        $name = $file.FullName.Substring($dir.FullName.Length+1).Replace('\','/')
        Assert-Inventory (!($file.Attributes -band [IO.FileAttributes]::ReparsePoint)) $name
        if ($file -is [IO.DirectoryInfo]) {
            Assert-Inventory (@($expected.Keys | Where-Object { $_.StartsWith($name+'/',[StringComparison]::Ordinal) }).Count -gt 0) $name
            $stack.Push($file)
            continue
        }
        $item = $expected[$name]
        Assert-Inventory ($item -and $item.relative_path -ceq $name -and $file.Length -eq [long]$item.bytes) $name
        Assert-Inventory ((Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash -eq $item.sha256) $name
        if ($file.Extension -in '.ps1','.psm1','.psd1') {
            $data = [IO.File]::ReadAllBytes($file.FullName)
            Assert-Inventory ($data[0] -eq 239 -and $data[1] -eq 187 -and $data[2] -eq 191) $name
            $parseErrors = $tokens = $null
            $null = [Management.Automation.Language.Parser]::ParseFile($file.FullName,[ref]$tokens,[ref]$parseErrors)
            Assert-Inventory (!$parseErrors) $name
        }
        $expected.Remove($name)
        $count++
    }
}
Assert-Inventory (!$expected.Count) 'missing files'
Write-Output "PASS verified $count files"
