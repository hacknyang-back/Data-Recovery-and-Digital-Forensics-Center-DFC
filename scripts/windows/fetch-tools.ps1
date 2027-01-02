<#
Engines for this checkout, unpacked into tools\win. Official Windows builds are downloaded (pinned SHA-256) and only
unpacked, never installed. The engines without an official Windows build are compiled from official source with
build-engines.ps1; pass -Build to do that now (about 20 minutes and 1 GB, needed for the NTFS/FAT32/ext4 labs and E01
acquisition).
#>
param([switch]$Build)
. "$PSScriptRoot\common.ps1"
$x = Join-Path $Tools 'win-unpack'
if (Test-Path $x) { Remove-Item -Recurse -Force -LiteralPath $x }
New-Item -ItemType Directory -Force $x, $Win | Out-Null

function Place([string]$Name, [scriptblock]$Fill) {
    $dir = Join-Path $Win $Name
    if (Test-Path $dir) { return }
    if (Test-Path "$dir.new") { Remove-Item -Recurse -Force -LiteralPath "$dir.new" }  # left by an interrupted run
    New-Item -ItemType Directory -Force "$dir.new" | Out-Null
    & $Fill "$dir.new"
    Move-Item -LiteralPath "$dir.new" $dir  # appears only when complete
    Write-Host "ready: $Name"
}

Place 'testdisk' { param($d)
    Expand-Pinned $Pins.testdisk $x
    Copy-Item -Recurse "$x\testdisk-7.2\*" $d }  # as published; the portable package takes only what DFC runs
Place 'exiftool' { param($d)
    Expand-Pinned $Pins.exiftool $x
    Copy-Item -LiteralPath "$x\exiftool-13.70_64\exiftool(-k).exe" "$d\exiftool.exe"  # "(-k)" means: wait for a key
    Copy-Item -Recurse "$x\exiftool-13.70_64\exiftool_files", "$x\exiftool-13.70_64\README.txt" $d }
Place 'sleuthkit' { param($d)
    Expand-Pinned $Pins.sleuthkit $x
    Copy-Item -Recurse "$x\sleuthkit-4.15.0-win32\bin", "$x\sleuthkit-4.15.0-win32\licenses", "$x\sleuthkit-4.15.0-win32\NEWS.txt", "$x\sleuthkit-4.15.0-win32\README*.txt" $d }
Place 'wireshark' { param($d)
    $msi = Get-Pinned $Pins.wireshark
    # /a = administrative image: unpacks the files, installs nothing (no service, no Npcap, no registry entries)
    $p = Start-Process msiexec.exe -WindowStyle Hidden -Wait -PassThru -ArgumentList '/a', "`"$msi`"", '/qn', "TARGETDIR=`"$x\ws`""
    if ($p.ExitCode -ne 0) { throw "unpacking Wireshark failed ($($p.ExitCode))" }
    # only tshark.exe with the DLLs it imports, and its data folders
    $w = "$x\ws\PFiles64\Wireshark"
    & $VenvPython -I (Join-Path $Root 'packaging\windows\pefiles.py') $w $d tshark.exe
    Assert-Native 'selecting the TShark files'
    foreach ($n in 'COPYING.txt', 'README.txt', 'diameter', 'dtds', 'radius', 'tpncp', 'wimaxasncp', 'wka') { Copy-Item -Recurse "$w\$n" $d } }
Remove-Item -Recurse -Force -LiteralPath $x

if ($Build) { & "$PSScriptRoot\build-engines.ps1" }
elseif (-not (Test-Path (Join-Path $Win 'dfc-tools\mkntfs.exe'))) {
    Write-Host 'Not built yet: ntfsprogs, mtools, e2fsprogs, ewftools, ddrescue, smartctl. Run fetch-tools.ps1 -Build.'
}
