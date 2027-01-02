<#
Build the portable package into dist-windows\ (ignored by git): folder, ZIP and SHA256SUMS.txt.
  build.ps1             run install.ps1 and fetch-tools.ps1 -Build first
  build.ps1 -Development   new local folder only, no archive or replacement of older builds
  build.ps1 -Sources    additionally collect the source archives of the copyleft engines (needed before publishing)
The result is not code-signed.
#>
param([switch]$Sources, [switch]$SkipUi, [switch]$Development)
if ($Sources -and $Development) { throw 'Source archives are not part of a development build.' }
. "$PSScriptRoot\common.ps1"
foreach ($n in 'dfc-tools\mkntfs.exe', 'dfc-tools\ewfacquire.exe', 'testdisk\photorec_win.exe', 'exiftool\exiftool.exe', 'sleuthkit\bin\fls.exe', 'wireshark\tshark.exe') {
    if (-not (Test-Path (Join-Path $Win $n))) { throw "tools\win\$n is missing. Run scripts\windows\fetch-tools.ps1 -Build first." }
}
Set-DfcEnvironment (Join-Path ([IO.Path]::GetTempPath()) 'dfc-build')
$pkg = Join-Path $Root 'packaging\windows\package.py'
if ($Sources) { & $VenvPython $pkg --check-sources; Assert-Native 'looking for the engine sources' }  # before the long part
$null = Get-Pinned $Pins.vcredist
if (-not (Test-Path (Join-Path $Dev 'webview2\lib'))) {
    Copy-Item (Get-Pinned $Pins.webview2) (Join-Path $Dl 'webview2.zip')
    New-Item -ItemType Directory -Force (Join-Path $Dev 'webview2') | Out-Null
    & $Tar -xf (Join-Path $Dl 'webview2.zip') -C (Join-Path $Dev 'webview2'); Assert-Native 'extracting WebView2'
}
if (-not $SkipUi) {
    $env:PATH = "$(Join-Path $Dev 'node-v26.14.0-win-x64');$env:PATH"
    Push-Location (Join-Path $Root 'frontend')
    try { & npm.cmd run build; Assert-Native 'UI build' } finally { Pop-Location }
}
if ($Development) {
    & $VenvPython $pkg --development
    Assert-Native 'building the local development folder'
    return
}
& $VenvPython $pkg; Assert-Native 'packaging'
if ($Sources) { & $VenvPython $pkg --sources; Assert-Native 'collecting engine sources' }
Get-Content (Join-Path $Root 'dist-windows\SHA256SUMS.txt')
