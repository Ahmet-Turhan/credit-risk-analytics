<#
  sql/NNN_*.sql scriptlerini sırayla çalıştırır ve ops.schema_version'a (ad + SHA-256) yazar.
  - Aynı checksum ile zaten uygulanmış script atlanır (-Force ile yeniden çalışır).
  - Silme/değişiklik içeren scriptten önce otomatik yedek alır (tools/backup_db.ps1).
  - İlk hatada durur.
  Örnekler:
    .\tools\run_sql.ps1 -DryRun                  # ne çalışacağını göster
    .\tools\run_sql.ps1 -Only 001,002,003        # sadece bunlar
    .\tools\run_sql.ps1                          # bekleyen tüm scriptler
#>
[CmdletBinding()]
param(
    [string[]]$Only,          # script numarası önekleri (ör. 001, 011)
    [switch]$Force,           # checksum aynı olsa da çalıştır
    [switch]$DryRun,          # çalıştırmadan listele
    [switch]$SkipBackup,      # otomatik yedeği atla (DB yoksa zaten atlanır)
    [string]$Server = 'localhost',
    [string]$Database = 'CreditRiskDW'
)
$ErrorActionPreference = 'Stop'
$root   = Split-Path $PSScriptRoot -Parent
$sqlDir = Join-Path $root 'sql'
$logDir = Join-Path $root 'logs'
$log    = Join-Path $logDir ("run_sql_{0:yyyyMMdd}.log" -f (Get-Date))
New-Item -ItemType Directory -Force $logDir | Out-Null

function Write-Log([string]$msg) {
    $line = "{0:yyyy-MM-dd HH:mm:ss}  {1}" -f (Get-Date), $msg
    Write-Host $line
    Add-Content -Path $log -Value $line -Encoding UTF8
}

# sqlcmd ortak argümanları: Windows kimliği, sertifikaya güven (yerel), hatada dur, UTF-8
$base = @('-S', $Server, '-E', '-C', '-b', '-I', '-f', '65001', '-l', '15')

function Invoke-SqlQuery([string]$query) {
    $out = & sqlcmd @base -d master -h -1 -W -Q "SET NOCOUNT ON; $query"
    if ($LASTEXITCODE -ne 0) { throw "sqlcmd sorgu hatası: $out" }
    return $out
}

# Uygulanmış scriptler (DB veya tablo yoksa boş)
function Get-Applied {
    $q = "IF DB_ID('$Database') IS NOT NULL AND OBJECT_ID('$Database.ops.schema_version') IS NOT NULL " +
         "EXEC('SELECT script_name + ''|'' + checksum FROM $Database.ops.schema_version');"
    $map = @{}
    foreach ($row in (Invoke-SqlQuery $q)) {
        if ($row -match '^(.+)\|([0-9a-f]{64})$') { $map[$Matches[1]] = $Matches[2] }
    }
    return $map
}

function Test-DbExists { (Invoke-SqlQuery "SELECT CASE WHEN DB_ID('$Database') IS NULL THEN 0 ELSE 1 END;") -match '1' }

$scripts = Get-ChildItem $sqlDir -Filter '*.sql' | Where-Object Name -match '^\d{3}_' | Sort-Object Name
if ($Only) { $scripts = $scripts | Where-Object { $Only -contains $_.Name.Substring(0, 3) } }
if (-not $scripts) { Write-Log 'Çalıştırılacak script yok.'; exit 0 }

$applied  = Get-Applied
$pending  = New-Object System.Collections.Generic.List[object]   # schema_version tablosu henüz yoksa sonra yazılır
$backedUp = $false

foreach ($s in $scripts) {
    $hash = (Get-FileHash $s.FullName -Algorithm SHA256).Hash.ToLower()
    if ($applied.ContainsKey($s.Name) -and $applied[$s.Name] -eq $hash -and -not $Force) {
        Write-Log "ATLANDI  $($s.Name) (aynı checksum zaten uygulanmış)"; continue
    }
    $state = if ($applied.ContainsKey($s.Name)) { 'DEĞİŞMİŞ' } else { 'YENİ' }
    if ($DryRun) { Write-Log "ÇALIŞACAK ($state)  $($s.Name)"; continue }

    # Silme/değişiklik içeren script → önce yedek (oturumda bir kez)
    $risky = (Get-Content $s.FullName -Raw) -match '(?i)\b(DELETE|DROP|TRUNCATE|UPDATE|ALTER\s+TABLE)\b'
    if ($risky -and -not $SkipBackup -and -not $backedUp -and (Test-DbExists)) {
        Write-Log "YEDEK    $($s.Name) değişiklik/silme içeriyor → backup_db.ps1"
        & (Join-Path $PSScriptRoot 'backup_db.ps1') -Server $Server -Database $Database
        if ($LASTEXITCODE -ne 0) { Write-Log 'HATA     Yedek alınamadı, durduruldu.'; exit 1 }
        $backedUp = $true
    }

    Write-Log "ÇALIŞIYOR ($state)  $($s.Name)"
    $out = & sqlcmd @base -d master -v "DbName=$Database" -i $s.FullName   # scriptler USE [$(DbName)] kullanır
    $out | ForEach-Object { Add-Content -Path $log -Value "    $_" -Encoding UTF8 }
    if ($LASTEXITCODE -ne 0) {
        $out | Write-Host
        Write-Log "HATA     $($s.Name) (exit $LASTEXITCODE). Sonraki scriptler çalıştırılmadı."
        exit 1
    }
    $pending.Add([pscustomobject]@{ Name = $s.Name; Hash = $hash })

    # schema_version varsa bekleyenleri yaz (001/002, tablo 003'te oluşunca yazılır)
    $hasTable = (Invoke-SqlQuery "SELECT CASE WHEN OBJECT_ID('$Database.ops.schema_version') IS NULL THEN 0 ELSE 1 END;") -match '1'
    if ($hasTable) {
        foreach ($p in $pending) {
            $merge = ("MERGE $Database.ops.schema_version AS t USING (SELECT '{0}' AS n, '{1}' AS c) AS s ON t.script_name = s.n " +
                "WHEN MATCHED THEN UPDATE SET checksum = s.c, applied_at = SYSDATETIME(), applied_by = SUSER_SNAME() " +
                "WHEN NOT MATCHED THEN INSERT (script_name, checksum) VALUES (s.n, s.c);") -f $p.Name, $p.Hash
            Invoke-SqlQuery $merge | Out-Null
        }
        $pending.Clear()
    }
    Write-Log "TAMAM    $($s.Name)"
}
if ($pending.Count) { Write-Log "UYARI    ops.schema_version yok; kaydedilemeyen: $($pending.Name -join ', ')" }
Write-Log "Bitti. Log: $log"
