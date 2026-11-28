<#
  Salt-okunur analiz sorgusu (claude_reader, yalnızca ai şeması, en fazla 200 satır).
  Örnek: .\tools\query.ps1 "SELECT * FROM ai.vw_kpi_overall"
         .\tools\query.ps1 "EXEC ai.usp_whatif_policy @max_credit_to_goods = 1.25" -Save whatif_ctg
#>
param(
    [Parameter(Mandatory = $true, Position = 0)][string]$Sql,
    [string]$Save
)
$root = Split-Path $PSScriptRoot -Parent
$py = Join-Path $root '.venv\Scripts\python.exe'
$env:PYTHONIOENCODING = 'utf-8'
$argsList = @((Join-Path $PSScriptRoot 'query.py'), $Sql)
if ($Save) { $argsList += @('--save', $Save) }
& $py @argsList
exit $LASTEXITCODE
