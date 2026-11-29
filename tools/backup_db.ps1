<#
  Full CreditRiskDW backup → backups\CreditRiskDW_yyyyMMdd_HHmmss.bak (compressed + checksum + verify).
  Note: the backup is written by the SQL Server service account (NT Service\MSSQLSERVER). If that account
  cannot write to backups\, the script fails and prints the fix.
  Example: .\tools\backup_db.ps1
#>
[CmdletBinding()]
param(
    [string]$Server = 'localhost',
    [string]$Database = 'CreditRiskDW'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$dir  = Join-Path $root 'backups'
New-Item -ItemType Directory -Force $dir | Out-Null
$file = Join-Path $dir ("{0}_{1:yyyyMMdd_HHmmss}.bak" -f $Database, (Get-Date))
$base = @('-S', $Server, '-E', '-C', '-b', '-f', '65001', '-l', '15', '-d', 'master')

$q = "BACKUP DATABASE [$Database] TO DISK = N'$file' WITH INIT, COMPRESSION, CHECKSUM, STATS = 25; " +
     "RESTORE VERIFYONLY FROM DISK = N'$file' WITH CHECKSUM;"
$out = & sqlcmd @base -Q $q
if ($LASTEXITCODE -ne 0) {
    $out | Write-Host
    if ("$out" -match 'Operating system error 5|Access is denied|Erişim engellendi') {
        Write-Host "`nThe service account cannot write to the folder. Run once in an elevated PowerShell:"
        Write-Host "  icacls `"$dir`" /grant `"NT Service\MSSQLSERVER:(OI)(CI)M`""
    }
    exit 1
}
$size = [math]::Round((Get-Item $file).Length / 1MB, 1)
Write-Host "Backup complete and verified: $file ($size MB)"
exit 0
