# Registers the research agent to run every Monday and Thursday at 02:00 (PC must be on).
# Remove it again with:  schtasks /Delete /TN "ResearchAgent" /F
$run = Join-Path $PSScriptRoot "run.ps1"
schtasks /Create /TN "ResearchAgent" /SC WEEKLY /D MON,THU /ST 02:00 /F `
  /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$run`""
