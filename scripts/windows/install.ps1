<#
Prepare this checkout on Windows 10/11 x64: Python 3.12, Node.js, dependencies, UI build, engines.
Nothing is installed system-wide, no administrator rights, no registry or PATH changes.
  powershell -ExecutionPolicy Bypass -File scripts\windows\install.ps1 [-SkipEngines]
#>
param([switch]$SkipEngines)
. "$PSScriptRoot\common.ps1"

if (-not [Environment]::Is64BitOperatingSystem) { throw '64-bit Windows 10 or 11 is required.' }

$uv = Join-Path $Dev 'uv\uv.exe'
if (-not (Test-Path $uv)) { Expand-Pinned $Pins.uv (Join-Path $Dev 'uv') }
$env:UV_PYTHON_INSTALL_DIR = Join-Path $Dev 'python'
$env:UV_CACHE_DIR = Join-Path $Dev 'uv-cache'
$env:UV_PYTHON_PREFERENCE = 'only-managed'
if (-not (Test-Path $VenvPython)) {
    & $uv python install 3.12.16 --no-bin --no-registry; Assert-Native 'Python 3.12 download'
    & $uv venv --python 3.12.16 (Join-Path $Root '.venv'); Assert-Native 'creating .venv'
}
& $uv pip install --python $VenvPython -r (Join-Path $Root 'backend\requirements.txt'); Assert-Native 'Python dependencies'
& $uv pip check --python $VenvPython; Assert-Native 'Python dependency check'

$node = Join-Path $Dev 'node-v26.14.0-win-x64'
if (-not (Test-Path (Join-Path $node 'node.exe'))) { Expand-Pinned $Pins.node $Dev }
$env:PATH = "$node;$env:PATH"
Push-Location (Join-Path $Root 'frontend')
try {
    & (Join-Path $node 'npm.cmd') ci --no-audit --no-fund; Assert-Native 'npm ci'
    & (Join-Path $node 'npm.cmd') run build; Assert-Native 'UI build'
} finally { Pop-Location }

if (-not $SkipEngines) { & "$PSScriptRoot\fetch-tools.ps1" }
Set-DfcEnvironment
& $VenvPython -m dfc engines
Write-Host "`nReady. Start with: powershell -ExecutionPolicy Bypass -File scripts\windows\run.ps1"
