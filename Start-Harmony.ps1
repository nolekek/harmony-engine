$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$pythonPath = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw 'Local Python environment is missing. See START_HERE.txt.'
}
& $pythonPath run_app.py --port 8765
if ($LASTEXITCODE -ne 0) {
    Read-Host 'Launch failed. Press Enter to close'
}
