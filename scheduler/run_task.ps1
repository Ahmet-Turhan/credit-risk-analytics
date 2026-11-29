<#
  Scheduled task runner (called by Task Scheduler). Can also be run by hand:
    .\scheduler\run_task.ps1 monthly_load   # next month file → inbox → load (Mail B on alerts)
    .\scheduler\run_task.ps1 weekly         # weekly fixed-template summary (xlsx + PDF) → Mail B
    .\scheduler\run_task.ps1 ai_review      # if there is a new load: claude -p "/monthly-review" → Gmail DRAFT
  Each run writes logs\scheduler_<task>_<time>.log; failures are reported via Mail B.
#>
param([Parameter(Mandatory = $true)][ValidateSet('monthly_load', 'weekly', 'ai_review')][string]$Task)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
$py = Join-Path $root '.venv\Scripts\python.exe'
$env:PYTHONIOENCODING = 'utf-8'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8   # keep non-ASCII characters intact in the log
$env:CRA_TRIGGER = "scheduler:$Task"
$log = Join-Path $root ("logs\scheduler_{0}_{1}.log" -f $Task, (Get-Date -Format 'yyyyMMdd_HHmmss'))

function Write-Log([string]$text) { Add-Content -Path $log -Value $text -Encoding utf8 }
function Invoke-Step([string]$name, [scriptblock]$cmd) {
    Write-Log "== $name  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
    # PS 5.1: a program's stderr (the Python log) counts as an error in 'Stop' mode → 'Continue' here, decide by exit code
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
            # Simulation: "a new month file arrived" = pending → inbox. In production the file lands in inbox by itself.
            if ((Invoke-Step 'release-next' { & $py -m src.pipeline release-next }) -ne 0) { $state = 'FAILED' }
            # FAILED/WARNING/quarantine alert mails are sent from inside the pipeline (notify.py)
            if ((Invoke-Step 'run' { & $py -m src.pipeline run }) -ne 0) { $state = 'FAILED' }
        }
        'weekly' {
            if ((Invoke-Step 'weekly' { & $py -m src.reporting weekly }) -ne 0) { $state = 'FAILED' }
        }
        'ai_review' {
            # Saves tokens: Claude is not run if there is no new load since the last review
            $marker = Join-Path $root 'logs\last_ai_review_load.txt'
            $latest = (& $py -m src.pipeline latest-load | Select-Object -Last 1).Trim()
            $done = if (Test-Path $marker) { (Get-Content $marker -Raw).Trim() } else { '' }
            if ($latest -eq $done) {
                Write-Log "No new load (load_id=$latest) – AI review skipped."
                $state = 'SKIPPED'
            } else {
                $prompt = '/monthly-review — Automatic (scheduled) run: skip step 8 (slide PNG check). ' +
                          'Run shell commands with the Bash tool (the allowlist is defined with Bash patterns). ' +
                          'In Gmail create ONLY a DRAFT, never send. Finish with a short note of the run_id, findings and draft id.'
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
    Write-Log "ERROR: $($_.Exception.Message)"
    $state = 'FAILED'
}

# Notification: always on failure; "draft ready" after the AI review (fallback: a notice arrives even if the Gmail connector fails)
if ($state -eq 'FAILED' -or ($Task -eq 'ai_review' -and $state -eq 'OK')) {
    & $py -m src.pipeline notify-task $Task $state $log
}
Write-Log "== RESULT $state"
if ($state -eq 'FAILED') { exit 1 } else { exit 0 }
