<#
  Registers 3 scheduled tasks in Windows Task Scheduler (\CreditRisk\ folder). Re-runnable.
    CRA_MonthlyLoad      1st of month 08:00   → run_task.ps1 monthly_load
    CRA_MonthlyAIReview  1st of month 10:00   → run_task.ps1 ai_review (skipped if there is no new load)
    CRA_WeeklySummary    every Monday 09:00   → run_task.ps1 weekly
  Tasks run while the user is logged on (no password stored). A missed task runs at startup; tasks wake the PC from sleep.
  To remove: .\scheduler\register_tasks.ps1 -Remove
#>
param([switch]$Remove)

$ErrorActionPreference = 'Stop'
$folder = '\CreditRisk\'
$runner = Join-Path $PSScriptRoot 'run_task.ps1'
$user = "$env:USERDOMAIN\$env:USERNAME"

$tasks = @(
    @{ Name = 'CRA_MonthlyLoad';     Task = 'monthly_load'; Sched = @('/SC', 'MONTHLY', '/D', '1', '/ST', '08:00') },
    @{ Name = 'CRA_MonthlyAIReview'; Task = 'ai_review';    Sched = @('/SC', 'MONTHLY', '/D', '1', '/ST', '10:00') },
    @{ Name = 'CRA_WeeklySummary';   Task = 'weekly';       Sched = @('/SC', 'WEEKLY', '/D', 'MON', '/ST', '09:00') }
)

if ($Remove) {
    foreach ($t in $tasks) {
        try { Unregister-ScheduledTask -TaskPath $folder -TaskName $t.Name -Confirm:$false -ErrorAction Stop; "Removed: $($t.Name)" }
        catch { "Not found: $($t.Name)" }
    }
    exit 0
}

$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2) -MultipleInstances IgnoreNew
foreach ($t in $tasks) {
    $cmd = "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$runner`" -Task $($t.Task)"
    # PowerShell 5.1 has no monthly trigger → create with schtasks, apply settings afterwards
    $schArgs = @('/Create', '/F', '/TN', "$folder$($t.Name)", '/TR', $cmd, '/RU', $user, '/IT') + $t.Sched
    & schtasks.exe @schArgs | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "schtasks error: $($t.Name)" }
    Set-ScheduledTask -TaskPath $folder -TaskName $t.Name -Settings $settings | Out-Null
    $info = Get-ScheduledTask -TaskPath $folder -TaskName $t.Name | Get-ScheduledTaskInfo
    "{0,-22} next run: {1}" -f $t.Name, $info.NextRunTime
}
