# Runs one research cycle. Used by the scheduled task; you can also run it by hand.
Set-Location $PSScriptRoot
if (-not $env:ANTHROPIC_API_KEY) { $env:ANTHROPIC_API_KEY = [Environment]::GetEnvironmentVariable("ANTHROPIC_API_KEY", "User") }
try { Invoke-RestMethod http://localhost:11434/api/tags -TimeoutSec 5 | Out-Null }
catch { Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden; Start-Sleep 15 }
& .\.venv\Scripts\python.exe run_cycle.py @args *>> ".\logs\scheduled.log"
