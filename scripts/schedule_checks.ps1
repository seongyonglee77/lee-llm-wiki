# Register the database checks in Windows Task Scheduler.
# Without -Apply it only shows what it would do.
#   powershell -ExecutionPolicy Bypass -File scripts\schedule_checks.ps1            (preview)
#   powershell -ExecutionPolicy Bypass -File scripts\schedule_checks.ps1 -Apply     (register)
#   powershell -ExecutionPolicy Bypass -File scripts\schedule_checks.ps1 -Remove    (unregister)
# The tasks run while you are logged on, read the database, and write one report in logs\checks\.
# No AI is called and nothing is pushed. Register them on one computer only.
param([switch]$Apply, [switch]$Remove, [string]$Python = 'python')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$suffix = (Split-Path -Leaf $root) -replace '[\\/:*?"<>|]', '_'
$plan = @(
    @{ Name = "llm-wiki-check-quick-$suffix"; Mode = '--quick'; Days = $null; At = '07:00' },
    @{ Name = "llm-wiki-check-full-$suffix";  Mode = '--full';  Days = @('Monday', 'Wednesday', 'Friday'); At = '07:20' }
)
$exe = (Get-Command $Python -ErrorAction Stop).Source
$quiet = Join-Path (Split-Path -Parent $exe) 'pythonw.exe'   # no console window when it runs
if (Test-Path -LiteralPath $quiet) { $exe = $quiet }
foreach ($item in $plan) {
    $when = if ($item.Days) { "$($item.Days -join ', ') $($item.At)" } else { "daily $($item.At)" }
    if ($Remove) {
        if (Get-ScheduledTask -TaskName $item.Name -ErrorAction SilentlyContinue) {
            Unregister-ScheduledTask -TaskName $item.Name -Confirm:$false; "removed: $($item.Name)"
        } else { "not registered: $($item.Name)" }
        continue
    }
    if (-not $Apply) { "would register: $($item.Name)  ($when)  health_check.py $($item.Mode)"; continue }
    $arguments = "-B `"$(Join-Path $PSScriptRoot 'health_check.py')`" $($item.Mode)"
    $action = New-ScheduledTaskAction -Execute $exe -Argument $arguments -WorkingDirectory $root
    $trigger = if ($item.Days) { New-ScheduledTaskTrigger -Weekly -DaysOfWeek $item.Days -At $item.At } else { New-ScheduledTaskTrigger -Daily -At $item.At }
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
    Register-ScheduledTask -TaskName $item.Name -Action $action -Trigger $trigger -Settings $settings -Description 'llm-wiki read-only check (no AI)' -Force | Out-Null
    "registered: $($item.Name)  ($when)"
}
if (-not $Apply -and -not $Remove) { "Nothing changed. Add -Apply to register." }
