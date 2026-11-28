<#
  CreditRiskDW tam yedeği → backups\CreditRiskDW_yyyyMMdd_HHmmss.bak (sıkıştırılmış + checksum + doğrulama).
  Not: Yedeği SQL Server servis hesabı yazar (NT Service\MSSQLSERVER). Bu hesabın backups\ klasörüne
  yazma izni yoksa hata verir; çözümü hata mesajında yazar.
  Örnek: .\tools\backup_db.ps1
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
        Write-Host "`nServis hesabının klasöre yazma izni yok. Yönetici PowerShell'de bir kez çalıştırın:"
        Write-Host "  icacls `"$dir`" /grant `"NT Service\MSSQLSERVER:(OI)(CI)M`""
    }
    exit 1
}
$size = [math]::Round((Get-Item $file).Length / 1MB, 1)
Write-Host "Yedek tamam ve doğrulandı: $file ($size MB)"
exit 0
