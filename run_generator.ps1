# Run the MQTT Packet Generator (Test Simulator)
# Execute from the project root: .\run_generator.ps1

$env:Path = "C:\Users\Elicius\.local\bin;" + $env:Path
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

. "$scriptDir\.venv\Scripts\Activate.ps1"

Write-Host "Starting MQTT Packet Generator (Simulated ESP32)..." -ForegroundColor Yellow
python "$scriptDir\VibrationAnalyzer\mqtt_generator.py"
