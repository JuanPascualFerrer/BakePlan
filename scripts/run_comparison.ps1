# Sequential model comparison on one machine. Run from the repository root.
# For each model: unload every Ollama model, run one timed warm-up through the
# agent, then the 18 acceptance checks of validate_live.py with a separate report.
# A background monitor samples `ollama ps` and GPU memory every 10 s so that any
# overlap with another model or client is visible afterwards.
param(
    [string[]]$Models = @('qwen3:4b', 'qwen3:8b', 'llama3.1:8b'),
    [string]$OutDir = 'docs/comparison-2026-12-10',
    [string]$Tag = 'r1'
)
$ErrorActionPreference = 'Stop'
# `powershell -File` passes 'a,b,c' as one string; accept both forms.
$Models = @($Models | ForEach-Object { $_ -split ',' } | Where-Object { $_ })
$python = '.\.venv\Scripts\python.exe'
New-Item -ItemType Directory -Force $OutDir | Out-Null
# Absolute path: Start-Job runs in another working directory.
$monitorLog = Join-Path (Resolve-Path $OutDir).Path "monitor-$Tag.log"
$monitor = Start-Job -ArgumentList $monitorLog -ScriptBlock {
    param($log)
    while ($true) {
        $stamp = Get-Date -Format 'HH:mm:ss'
        $ps = (ollama ps | Select-Object -Skip 1) -join ' | '
        $gpu = nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader
        Add-Content -Path $log -Value "$stamp ollama=[$ps] gpu=[$gpu]"
        Start-Sleep -Seconds 10
    }
}
try {
    foreach ($model in $Models) {
        $slug = $model -replace '[:.]', '-'
        foreach ($loaded in (ollama ps | Select-Object -Skip 1)) {
            $name = ($loaded -split '\s+')[0]
            if ($name) { ollama stop $name }
        }
        while ((ollama ps | Select-Object -Skip 1 | Where-Object { $_.Trim() }).Count -gt 0) { Start-Sleep -Seconds 1 }
        $report = Join-Path $OutDir "$slug-$Tag.json"
        $warm = Join-Path $OutDir "$slug-$Tag-warmup.json"
        Write-Host "=== $model ($Tag) $(Get-Date -Format 'HH:mm:ss')"
        & $python scripts/compare_models.py warmup --model $model --output $warm
        & $python scripts/validate_live.py --model $model --output $report
        Write-Host "exit code $LASTEXITCODE; ollama ps after run:"
        ollama ps
        ollama stop $model
    }
} finally {
    Stop-Job $monitor; Remove-Job $monitor
}
