<#
  3 zamanlanmış görevi Windows Görev Zamanlayıcı'ya kaydeder (\CreditRisk\ klasörü). Tekrar çalıştırılabilir.
    CRA_MonthlyLoad      her ayın 1'i 08:00   → run_task.ps1 monthly_load
    CRA_MonthlyAIReview  her ayın 1'i 10:00   → run_task.ps1 ai_review (yeni yükleme yoksa atlar)
    CRA_WeeklySummary    her Pazartesi 09:00  → run_task.ps1 weekly
  Görevler oturum açıkken çalışır (şifre saklanmaz). Kaçırılan görev bilgisayar açılınca çalışır; uykudan uyandırır.
  Kaldırmak: .\scheduler\register_tasks.ps1 -Remove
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
        try { Unregister-ScheduledTask -TaskPath $folder -TaskName $t.Name -Confirm:$false -ErrorAction Stop; "Kaldırıldı: $($t.Name)" }
        catch { "Yok: $($t.Name)" }
    }
    exit 0
}

$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2) -MultipleInstances IgnoreNew
foreach ($t in $tasks) {
    $cmd = "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$runner`" -Task $($t.Task)"
    # PowerShell 5.1'de aylık tetikleyici yok → schtasks ile oluştur, ayarları sonra uygula
    $schArgs = @('/Create', '/F', '/TN', "$folder$($t.Name)", '/TR', $cmd, '/RU', $user, '/IT') + $t.Sched
    & schtasks.exe @schArgs | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "schtasks hatası: $($t.Name)" }
    Set-ScheduledTask -TaskPath $folder -TaskName $t.Name -Settings $settings | Out-Null
    $info = Get-ScheduledTask -TaskPath $folder -TaskName $t.Name | Get-ScheduledTaskInfo
    "{0,-22} sonraki çalışma: {1}" -f $t.Name, $info.NextRunTime
}
