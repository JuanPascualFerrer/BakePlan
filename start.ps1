param(
    [string]$Model = $(if ($env:BAKEPLAN_MODEL) { $env:BAKEPLAN_MODEL } else { 'qwen3:4b' }),
    [int]$Port = 8501,
    [switch]$NoBrowser
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$projectPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $projectPython)) {
    Write-Host 'Create the environment first: python -m venv .venv'
    Write-Host 'Then: .\.venv\Scripts\python.exe -m pip install -r requirements.txt'
    exit 1
}
$appArguments = @('app.py', '--model', $Model, '--port', $Port)
if ($NoBrowser) { $appArguments += '--no-browser' }
& $projectPython @appArguments
