<# Is DFC running for this data folder, where, and which version? #>
param([string]$DataDir)
. "$PSScriptRoot\common.ps1"
Set-DfcEnvironment $DataDir
& $VenvPython -m dfc status
$os = Get-CimInstance Win32_OperatingSystem
Write-Host ("{0} {1} build {2}, long paths: {3}, elevated: {4}" -f $os.Caption, $os.OSArchitecture, $os.BuildNumber,
    [bool](Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' -Name LongPathsEnabled -ErrorAction SilentlyContinue).LongPathsEnabled,
    ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole('Administrators'))
