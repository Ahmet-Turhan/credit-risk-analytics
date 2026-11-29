<#
  Stores a secret in Windows Credential Manager (the value is never shown).
  .\tools\set_secret.ps1 claude_reader -Generate   # random strong password
  .\tools\set_secret.ps1 gmail                     # hidden input (Gmail app password)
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
