<#
  Zamanlanmış görev çalıştırıcı (Görev Zamanlayıcı bunu çağırır). Elle de çalışır:
    .\scheduler\run_task.ps1 monthly_load   # sıradaki ay dosyası → inbox → yükleme (uyarı varsa Mail B)
    .\scheduler\run_task.ps1 weekly         # haftalık sabit şablonlu özet (xlsx + PDF) → Mail B
    .\scheduler\run_task.ps1 ai_review      # yeni yükleme varsa: claude -p "/monthly-review" → Gmail TASLAĞI
  Her çalıştırma logs\scheduler_<görev>_<zaman>.log'a yazılır; hata olursa Mail B ile bildirilir.
#>
param([Parameter(Mandatory = $true)][ValidateSet('monthly_load', 'weekly', 'ai_review')][string]$Task)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
$py = Join-Path $root '.venv\Scripts\python.exe'
$env:PYTHONIOENCODING = 'utf-8'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8   # Türkçe karakterler log'da bozulmasın
$env:CRA_TRIGGER = "scheduler:$Task"
$log = Join-Path $root ("logs\scheduler_{0}_{1}.log" -f $Task, (Get-Date -Format 'yyyyMMdd_HHmmss'))

function Write-Log([string]$text) { Add-Content -Path $log -Value $text -Encoding utf8 }
function Invoke-Step([string]$name, [scriptblock]$cmd) {
    Write-Log "== $name  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
    # PS 5.1: programın stderr'i (Python log'u) 'Stop' modunda hata sayılır → bu adımda 'Continue', karar çıkış koduna göre
    $ErrorActionPreference = 'Continue'
    $out = & $cmd 2>&1 | ForEach-Object { "$_" }
    $code = $LASTEXITCODE
    if ($out) { Write-Log ($out -join "`n") }
    Write-Log "== exit $code"
    return $code
}

$state = 'OK'
try {
    switch ($Task) {
        'monthly_load' {
            # Simülasyon: "yeni ay dosyası geldi" = pending → inbox. Gerçekte dosya inbox'a kendisi düşer.
            if ((Invoke-Step 'release-next' { & $py -m src.pipeline release-next }) -ne 0) { $state = 'FAILED' }
            # FAILED/WARNING/karantina için uyarı maili hattın içinden gider (notify.py)
            if ((Invoke-Step 'run' { & $py -m src.pipeline run }) -ne 0) { $state = 'FAILED' }
        }
        'weekly' {
            if ((Invoke-Step 'weekly' { & $py -m src.reporting weekly }) -ne 0) { $state = 'FAILED' }
        }
        'ai_review' {
            # Token tasarrufu: son değerlendirmeden beri yeni yükleme yoksa Claude çalıştırılmaz
            $marker = Join-Path $root 'logs\last_ai_review_load.txt'
            $latest = (& $py -m src.pipeline latest-load | Select-Object -Last 1).Trim()
            $done = if (Test-Path $marker) { (Get-Content $marker -Raw).Trim() } else { '' }
            if ($latest -eq $done) {
                Write-Log "Yeni yükleme yok (load_id=$latest) – AI değerlendirmesi atlandı."
                $state = 'SKIPPED'
            } else {
                $prompt = '/monthly-review — Otomatik (zamanlanmış) çalıştırma: adım 8 (slayt PNG kontrolü) atla. ' +
                          'Kabuk komutlarını Bash aracıyla çalıştır (izin listesi Bash kalıplarıyla tanımlı). ' +
                          'Gmail''de SADECE TASLAK oluştur, asla gönderme. Sonunda run_id, bulgular ve taslak id''sini kısaca yaz.'
                $allowed = @('Read', 'Write', 'Edit', 'Glob', 'Grep', 'Skill',
                             'PowerShell(.venv\Scripts\python.exe -m src.reporting *)', 'PowerShell(tools\query.ps1 *)',
                             'PowerShell(.\tools\query.ps1 *)',
                             'Bash(.venv/Scripts/python.exe -m src.reporting *)', 'Bash(.venv\Scripts\python.exe -m src.reporting *)',
                             'Bash(powershell* tools*query.ps1 *)', 'Bash(tools/query.ps1 *)',
                             'mcp__claude_ai_Gmail__create_draft', 'mcp__claude_ai_Gmail__get_draft')
                $denied = @('mcp__claude_ai_Gmail__send_message', 'mcp__claude_ai_Gmail__forward', 'mcp__claude_ai_Gmail__reply',
                            'mcp__claude_ai_Gmail__delete_draft', 'mcp__claude_ai_Gmail__trash_message', 'mcp__claude_ai_Gmail__trash_thread',
                            'Agent', 'Workflow')
                $code = Invoke-Step 'claude -p /monthly-review' {
                    claude -p $prompt --allowedTools $allowed --disallowedTools $denied --output-format text
                }
                if ($code -eq 0) { Set-Content -Path $marker -Value $latest -Encoding ascii; $state = 'OK' }
                else { $state = 'FAILED' }
            }
        }
    }
} catch {
    Write-Log "HATA: $($_.Exception.Message)"
    $state = 'FAILED'
}

# Bildirim: hata her zaman; AI değerlendirmesi bitince "taslak hazır" (yedek yol: Gmail bağlantısı çalışmasa da haber gelir)
if ($state -eq 'FAILED' -or ($Task -eq 'ai_review' -and $state -eq 'OK')) {
    & $py -m src.pipeline notify-task $Task $state $log
}
Write-Log "== SONUÇ $state"
if ($state -eq 'FAILED') { exit 1 } else { exit 0 }
