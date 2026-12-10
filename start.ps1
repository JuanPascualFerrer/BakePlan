$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$projectPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $projectPython)) {
    Write-Host 'Create the environment first: python -m venv .venv'
    Write-Host 'Then: .\.venv\Scripts\python.exe -m pip install -r requirements.txt'
    exit 1
}
& $projectPython app.py
