<# Stop the DFC started by run.ps1 (same data folder). Running jobs are kept as "interrupted" and can be resumed. #>
param([string]$DataDir)
. "$PSScriptRoot\common.ps1"
Set-DfcEnvironment $DataDir
& $VenvPython -m dfc stop
exit $LASTEXITCODE
