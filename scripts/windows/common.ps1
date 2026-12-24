# Shared by the DFC Windows scripts (Windows PowerShell 5.1 or newer). Dot-sourced, does nothing by itself.
# Everything lands inside this checkout: tools\ (ignored by git), .venv, frontend\node_modules, frontend\dist.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Tools = Join-Path $Root 'tools'
$Dl = Join-Path $Tools 'dl'
$Dev = Join-Path $Tools 'dev'
$Win = Join-Path $Tools 'win'
$Tar = Join-Path $env:SystemRoot 'System32\tar.exe'
$Curl = Join-Path $env:SystemRoot 'System32\curl.exe'
$VenvPython = Join-Path $Root '.venv\Scripts\python.exe'

# Official downloads, pinned. SHA-256 compared with the publisher's own list where it has one (docs\windows\ENGINE_COMPATIBILITY.md).
$Pins = @{
    uv        = @{ File = 'uv-x86_64-pc-windows-msvc.zip'; Sha = '4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f'
                   Url  = 'https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip' }
    node      = @{ File = 'node-v26.14.0-win-x64.zip'; Sha = '3a86e25cddbf8d669289f91130c59ba6b0d4a0f4726a5a1d85f26ea50806920c'
                   Url  = 'https://nodejs.org/dist/v26.14.0/node-v26.14.0-win-x64.zip' }
    testdisk  = @{ File = 'testdisk-7.2.win64.zip'; Sha = 'e97e203ce77b6b1a3a37d01beccf069dc6c4632b579ffbb82ae739cdda229f38'
                   Url  = 'https://www.cgsecurity.org/testdisk-7.2.win64.zip' }
    exiftool  = @{ File = 'exiftool-13.70_64.zip'; Sha = 'e57d6ad01bbfe958f42fecdf9d5ff9aaa8ab6307910fc7a9fef0a34454fabd77'
                   Url  = 'https://sourceforge.net/projects/exiftool/files/exiftool-13.70_64.zip/download' }
    sleuthkit = @{ File = 'sleuthkit-4.15.0-win32.zip'; Sha = 'c2ebab8105b893d97bd8ce35b88e01985e2a106efc97f03adf95840a631b20ce'
                   Url  = 'https://github.com/sleuthkit/sleuthkit/releases/download/sleuthkit-4.15.0/sleuthkit-4.15.0-win32.zip' }
    wireshark = @{ File = 'Wireshark-5.0.1-x64.msi'; Sha = '578e9e500028f9ddcaf641ee87a14013470e5251415d70f1b9657848dbe63955'
                   Url  = 'https://2.na.dl.wireshark.org/win64/Wireshark-5.0.1-x64.msi' }
    webview2  = @{ File = 'webview2.nupkg'; Sha = 'ce932a5fc2e49a050839434eec3d31f8ff0b7cb8e2ffcc79cb541b256f4b1f2b'
                   Url  = 'https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.4402.50/microsoft.web.webview2.1.0.4402.50.nupkg' }
    vcredist  = @{ File = 'VC_redist.x64.exe'; Sha = 'cc0ff0eb1dc3f5188ae6300faef32bf5beeba4bdd6e8e445a9184072096b713b'
                   Url  = 'https://download.visualstudio.microsoft.com/download/pr/ced55bd0-7b56-4221-832d-ba87f2f40e8c/CC0FF0EB1DC3F5188AE6300FAEF32BF5BEEBA4BDD6E8E445A9184072096B713B/VC_redist.x64.exe' }
}

# Sources for the engines without an official Windows binary (built by build-engines.ps1).
$SourcePins = @(
    @{ File = 'ntfs-3g-2026.12.17.tar.gz'; Sha = 'ef5265214fb71bcd3afebc03f6b2da613431d15c6500c3135a2dcf45591e026a'
       Url  = 'https://github.com/tuxera/ntfs-3g/archive/refs/tags/2026.12.17.tar.gz' }
    @{ File = 'mtools-4.0.50.tar.gz'; Sha = '7f078accae7551c6b3a316ccd8296357329f7bbbc09583dcd1a2bbaeb081a7a4'
       Url  = 'https://ftp.gnu.org/gnu/mtools/mtools-4.0.50.tar.gz' }
    @{ File = 'e2fsprogs-1.47.4.tar.gz'; Sha = 'da274408bebbfd13a5a2fc3cfc66e3ffff17c48534673aa67f88d49b99123b96'
       Url  = 'https://mirrors.edge.kernel.org/pub/linux/kernel/people/tytso/e2fsprogs/v1.47.4/e2fsprogs-1.47.4.tar.gz' }
    @{ File = 'libewf-experimental-20260924.tar.gz'; Sha = 'e2da4fdb8999b855948863d1bcb11e9427af959e789093491ed94dca397905b5'
       Url  = 'https://github.com/libyal/libewf/releases/download/20260924/libewf-experimental-20260924.tar.gz' }
)

function Assert-Native([string]$What) {
    if ($LASTEXITCODE -ne 0) { throw "$What failed (exit code $LASTEXITCODE)" }
}

# Download once, always compare the SHA-256, never keep a file that differs.
function Get-Pinned($Pin, [string]$Folder = $Dl) {
    New-Item -ItemType Directory -Force $Folder | Out-Null
    $path = Join-Path $Folder $Pin.File
    if (-not (Test-Path -LiteralPath $path)) {
        Write-Host "download $($Pin.File)"
        & $Curl -fsSL --retry 3 -o "$path.part" $Pin.Url
        Assert-Native "download of $($Pin.Url)"
        Move-Item -LiteralPath "$path.part" $path
    }
    $sha = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLower()
    if ($sha -ne $Pin.Sha) {
        Move-Item -LiteralPath $path "$path.rejected" -Force
        throw "$($Pin.File): SHA-256 is $sha, expected $($Pin.Sha). The file was set aside as $path.rejected"
    }
    return $path
}

function Expand-Pinned($Pin, [string]$Folder) {
    $zip = Get-Pinned $Pin
    New-Item -ItemType Directory -Force $Folder | Out-Null
    & $Tar -xf $zip -C $Folder
    Assert-Native "extracting $($Pin.File)"
}

# Run DFC's Python with only DFC's own settings.
function Set-DfcEnvironment([string]$DataDir) {
    $env:PYTHONPATH = Join-Path $Root 'backend'
    $env:PYTHONUTF8 = '1'
    $env:PYTHONNOUSERSITE = '1'
    Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
    if ($DataDir) { $env:DFC_DATA_DIR = [IO.Path]::GetFullPath($DataDir) }
    # A development checkout never shares a data folder with an installed DFC.
    elseif (-not $env:DFC_DATA_DIR) { $env:DFC_DATA_DIR = Join-Path $env:LOCALAPPDATA 'HackNyang\DFC-dev' }
}
