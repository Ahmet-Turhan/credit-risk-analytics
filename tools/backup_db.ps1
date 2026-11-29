<#
  Full backup → backups\<Database>_yyyyMMdd_HHmmss[_<Label>].bak (compressed + checksum + verify).
  Retention (D-040): labelled backups (e.g. _v1.0) are permanent; of the unlabelled ones only the newest
  -Keep (default 2) per database are kept, older ones are moved to the Recycle Bin (not deleted).
  Note: the backup is written by the SQL Server service account (NT Service\MSSQLSERVER). If that account
  cannot write to backups\, the script fails and prints the fix.
  Examples:
    .\tools\backup_db.ps1                         # backup + retention
    .\tools\backup_db.ps1 -Label v2.0              # permanent backup (only with the owner's approval)
    .\tools\backup_db.ps1 -RotateOnly -WhatIf      # show what retention would move
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$Server = 'localhost',
    [string]$Database = 'CreditRiskDW',
    [ValidatePattern('^[A-Za-z0-9.\-]*$')][string]$Label = '',
    [ValidateRange(1, 50)][int]$Keep = 2,
    [switch]$RotateOnly
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$dir  = Join-Path $root 'backups'
New-Item -ItemType Directory -Force $dir | Out-Null
$suffix = if ($Label) { "_$Label" } else { '' }
$file = Join-Path $dir ("{0}_{1:yyyyMMdd_HHmmss}{2}.bak" -f $Database, (Get-Date), $suffix)

# Unlabelled backups of this database beyond the newest $Keep → Recycle Bin
function Invoke-Retention {
    Add-Type -AssemblyName Microsoft.VisualBasic
    $rx = '^' + [regex]::Escape($Database) + '_\d{8}_\d{6}\.bak$'
    $old = Get-ChildItem $dir -File | Where-Object Name -match $rx | Sort-Object Name -Descending | Select-Object -Skip $Keep
    foreach ($f in $old) {
        if ($PSCmdlet.ShouldProcess($f.Name, 'Move to Recycle Bin')) {
            [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($f.FullName, 'OnlyErrorDialogs', 'SendToRecycleBin')
            Write-Host "Retention: moved to Recycle Bin: $($f.Name)"
        }
    }
}
if ($RotateOnly) { Invoke-Retention; exit 0 }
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
Invoke-Retention
exit 0
