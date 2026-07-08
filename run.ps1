# Run the Industrial Vibration Analyzer Dashboard
# Execute from the project root: .\run.ps1

$env:Path = "C:\Users\Elicius\.local\bin;" + $env:Path
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

# Activate the venv
. "$scriptDir\.venv\Scripts\Activate.ps1"

Write-Host "Starting Vibration Analyzer..." -ForegroundColor Cyan
python "$scriptDir\VibrationAnalyzer\main.py"
