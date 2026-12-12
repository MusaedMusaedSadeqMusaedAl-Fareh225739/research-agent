# Keeps Windows from going to sleep on idle while a process runs (default: the research cycle).
# Uses SetThreadExecutionState: no power setting is changed, and the request ends when this script ends.
# Closing the lid or pressing the power button still puts the laptop to sleep.
param([int]$ProcessId)
Add-Type -Namespace Win32 -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint esFlags);'
$ES_CONTINUOUS = [uint32]2147483648; $ES_SYSTEM_REQUIRED = [uint32]1
[Win32.Power]::SetThreadExecutionState($ES_CONTINUOUS -bor $ES_SYSTEM_REQUIRED) | Out-Null
try { while (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue) { Start-Sleep -Seconds 60 } }
finally { [Win32.Power]::SetThreadExecutionState($ES_CONTINUOUS) | Out-Null }
