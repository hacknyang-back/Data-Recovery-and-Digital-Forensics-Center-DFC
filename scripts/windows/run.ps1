<#
Start DFC from this checkout in the background and open it in the default browser.
  run.ps1 [-Port 8760] [-DataDir D:\dfc-data] [-NoBrowser] [-Foreground]
One instance per data folder; when the port is taken the next free one (up to +9) is used and printed.
#>
param([int]$Port = 0, [string]$DataDir, [switch]$NoBrowser, [switch]$Foreground)
. "$PSScriptRoot\common.ps1"
if (-not (Test-Path $VenvPython) -or -not (Test-Path (Join-Path $Root 'frontend\dist\index.html'))) {
    throw 'Run scripts\windows\install.ps1 first.'
}
Set-DfcEnvironment $DataDir
$dfc = @('-m', 'dfc', 'app')
if ($Port) { $dfc += @('--port', "$Port") }
if ($Foreground) { & $VenvPython @dfc; exit $LASTEXITCODE }
$out = Join-Path ([IO.Path]::GetTempPath()) "dfc-run-$PID.json"
$p = Start-Process $VenvPython -ArgumentList $dfc -WindowStyle Hidden -PassThru -RedirectStandardOutput $out -WorkingDirectory $Root
$line = $null
for ($i = 0; $i -lt 300 -and -not $line; $i++) {
    Start-Sleep -Milliseconds 200
    if (Test-Path $out) { $line = Get-Content -LiteralPath $out -TotalCount 1 -ErrorAction SilentlyContinue }
    if (-not $line -and $p.HasExited) { throw "DFC ended right after start (exit code $($p.ExitCode))" }
}
if (-not $line) { throw 'DFC did not answer within 60 seconds.' }
$info = $line | ConvertFrom-Json
if ($info.event -eq 'error') { throw $info.message }
if ($info.event -eq 'already-running') { Write-Host "DFC is already running: $($info.url)" }
else { Write-Host "DFC is running: $($info.url)  (data: $($info.data_dir))"; Write-Host 'Stop it with scripts\windows\stop.ps1' }
if ($info.url -and -not $NoBrowser) { Start-Process $info.url }
