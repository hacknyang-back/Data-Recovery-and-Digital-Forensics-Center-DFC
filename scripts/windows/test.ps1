<# All three checks, even when one fails (same set as scripts/test.sh). Uses throw-away data folders only. #>
. "$PSScriptRoot\common.ps1"
if (-not (Test-Path -LiteralPath $VenvPython) -or -not (Test-Path -LiteralPath (Join-Path $Root 'frontend\node_modules\.bin\tsc.cmd'))) {
    throw 'Run scripts\windows\install.ps1 first.'
}
$ErrorActionPreference = 'Continue'
$env:PATH = "$(Join-Path $Dev 'node-v26.14.0-win-x64');$env:PATH"
$failed = @()
# The browser test of every screen runs when Playwright is there (docs/windows/BUILD.md); otherwise pytest skips it.
$browser = Join-Path $Dev 'playwright'
if (Test-Path -LiteralPath $browser) {
    $env:NODE_PATH = Join-Path $browser 'node_modules'
    $env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $browser 'browsers'
}
$data = Join-Path ([IO.Path]::GetTempPath()) "dfc-check-$PID"
Set-DfcEnvironment $data
Push-Location (Join-Path $Root 'frontend')  # the screens that are tested are the ones in the source, not an older build
$LASTEXITCODE = 1
& npm.cmd run build; if ($LASTEXITCODE -ne 0) { $failed += 'build' }
Pop-Location
Push-Location (Join-Path $Root 'backend')
$LASTEXITCODE = 1  # a program that cannot even be started must count as failed
& $VenvPython -m pytest -q tests; if ($LASTEXITCODE -ne 0) { $failed += 'pytest' }
Pop-Location
Push-Location (Join-Path $Root 'frontend')
$LASTEXITCODE = 1
& 'node_modules\.bin\tsc.cmd' --noEmit -p .; if ($LASTEXITCODE -ne 0) { $failed += 'tsc' }
Pop-Location
$LASTEXITCODE = 1
& $VenvPython -m dfc accuracy; if ($LASTEXITCODE -ne 0) { $failed += 'accuracy' }
if (Test-Path $data) { Remove-Item -Recurse -Force -LiteralPath $data }
if ($failed) { Write-Host "FAILED: $($failed -join ', ')"; exit 1 }
Write-Host 'all checks passed'
