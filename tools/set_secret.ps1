<#
  Gizli bilgiyi Windows Credential Manager'a yazar (değer ekranda görünmez).
  .\tools\set_secret.ps1 claude_reader -Generate   # rastgele güçlü şifre
  .\tools\set_secret.ps1 gmail                     # gizli giriş (Faz 7: Gmail uygulama şifresi)
#>
param(
    [Parameter(Mandatory = $true, Position = 0)][string]$Name,
    [switch]$Generate,
    [switch]$Force
)
$root = Split-Path $PSScriptRoot -Parent
$py = Join-Path $root '.venv\Scripts\python.exe'
$argsList = @((Join-Path $PSScriptRoot 'set_secret.py'), $Name)
if ($Generate) { $argsList += '--generate' }
if ($Force) { $argsList += '--force' }
& $py @argsList
exit $LASTEXITCODE
