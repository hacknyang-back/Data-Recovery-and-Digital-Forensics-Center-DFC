<#
Compile the engines that have no official Windows binary, from pinned official source, into tools\win\dfc-tools:
ntfsprogs (mkntfs, ntfscp, ntfsinfo), GNU mtools, e2fsprogs (mke2fs, debugfs), libewf's ewftools; ddrescue and smartctl
come from the Cygwin distribution. The compiler lives in a private Cygwin under tools\dev\cygwin: no administrator
rights, no registry entries, no shortcuts.
#>
. "$PSScriptRoot\common.ps1"
$cyg = Join-Path $Dev 'cygwin'
$setup = Join-Path $Dl 'setup-x86_64.exe'
New-Item -ItemType Directory -Force $Dl, $cyg | Out-Null
if (-not (Test-Path (Join-Path $cyg 'bin\gcc.exe'))) {
    & $Curl -fsSL -o $setup https://cygwin.com/setup-x86_64.exe; Assert-Native 'Cygwin setup download'
    $want = ((& $Curl -fsSL https://cygwin.com/sha512.sum) | Where-Object { $_ -match 'setup-x86_64\.exe$' }) -split '\s+' | Select-Object -First 1
    if ((Get-FileHash $setup -Algorithm SHA512).Hash -ne $want) { throw 'Cygwin setup: SHA-512 differs from cygwin.com/sha512.sum' }
    $packages = 'gcc-core,gcc-g++,make,patch,autoconf,automake,libtool,pkg-config,gettext-devel,flex,bison,zlib-devel,' +
                'libssl-devel,libbz2-devel,libgcrypt-devel,libgnutls-devel,libuuid-devel,libiconv-devel,ddrescue,smartmontools'
    $p = Start-Process $setup -WindowStyle Hidden -Wait -PassThru -ArgumentList '-q', '-B', '-n', '--no-write-registry', '-O',
        '-s', 'https://mirrors.kernel.org/sourceware/cygwin/', '-R', "`"$cyg`"", '-l', "`"$Dl\cygpkgs`"", '-P', $packages
    if ($p.ExitCode -ne 0) { throw "Cygwin setup failed ($($p.ExitCode))" }
}
$src = Join-Path $Dl 'src'
foreach ($s in $SourcePins) { Get-Pinned $s $src | Out-Null }
$unix = { param($p) '/cygdrive/' + $p.Substring(0, 1).ToLower() + $p.Substring(2).Replace('\', '/') }
& (Join-Path $cyg 'bin\bash.exe') (& $unix (Join-Path $Root 'packaging\windows\build-engines.sh')) (& $unix $src) (& $unix (Join-Path $Win 'dfc-tools'))
Assert-Native 'building the engines'
