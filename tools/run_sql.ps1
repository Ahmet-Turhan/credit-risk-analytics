<#
  Runs the sql/NNN_*.sql scripts in order and records them in ops.schema_version (name + SHA-256).
  - A script already applied with the same checksum is skipped (-Force runs it again).
  - Takes an automatic backup before a script that deletes or alters data (tools/backup_db.ps1).
  - Stops at the first error.
  Examples:
    .\tools\run_sql.ps1 -DryRun                  # show what would run
    .\tools\run_sql.ps1 -Only 001,002,003        # only these
    .\tools\run_sql.ps1                          # all pending scripts
#>
[CmdletBinding()]
param(
    [string[]]$Only,          # script number prefixes (e.g. 001, 011)
    [switch]$Force,           # run even if the checksum is unchanged
    [switch]$DryRun,          # list without running
    [switch]$SkipBackup,      # skip the automatic backup (always skipped if the DB does not exist)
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

# common sqlcmd arguments: Windows auth, trust certificate (local), stop on error, UTF-8
$base = @('-S', $Server, '-E', '-C', '-b', '-I', '-f', '65001', '-l', '15')

function Invoke-SqlQuery([string]$query) {
    $out = & sqlcmd @base -d master -h -1 -W -Q "SET NOCOUNT ON; $query"
    if ($LASTEXITCODE -ne 0) { throw "sqlcmd query error: $out" }
    return $out
}

# Applied scripts (empty if the DB or table does not exist)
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
if (-not $scripts) { Write-Log 'No scripts to run.'; exit 0 }

$applied  = Get-Applied
$pending  = New-Object System.Collections.Generic.List[object]   # written later if the schema_version table does not exist yet
$backedUp = $false

foreach ($s in $scripts) {
    $hash = (Get-FileHash $s.FullName -Algorithm SHA256).Hash.ToLower()
    if ($applied.ContainsKey($s.Name) -and $applied[$s.Name] -eq $hash -and -not $Force) {
        Write-Log "SKIPPED  $($s.Name) (already applied with the same checksum)"; continue
    }
    $state = if ($applied.ContainsKey($s.Name)) { 'CHANGED' } else { 'NEW' }
    if ($DryRun) { Write-Log "WOULD RUN ($state)  $($s.Name)"; continue }

    # Script that deletes/alters data → backup first (once per session)
    $risky = (Get-Content $s.FullName -Raw) -match '(?i)\b(DELETE|DROP|TRUNCATE|UPDATE|ALTER\s+TABLE)\b'
    if ($risky -and -not $SkipBackup -and -not $backedUp -and (Test-DbExists)) {
        Write-Log "BACKUP   $($s.Name) deletes/alters data → backup_db.ps1"
        & (Join-Path $PSScriptRoot 'backup_db.ps1') -Server $Server -Database $Database
        if ($LASTEXITCODE -ne 0) { Write-Log 'ERROR    Backup failed, stopped.'; exit 1 }
        $backedUp = $true
    }

    Write-Log "RUNNING ($state)  $($s.Name)"
    $out = & sqlcmd @base -d master -v "DbName=$Database" -i $s.FullName   # scripts use USE [$(DbName)]
    $out | ForEach-Object { Add-Content -Path $log -Value "    $_" -Encoding UTF8 }
    if ($LASTEXITCODE -ne 0) {
        $out | Write-Host
        Write-Log "ERROR    $($s.Name) (exit $LASTEXITCODE). Later scripts were not run."
        exit 1
    }
    $pending.Add([pscustomobject]@{ Name = $s.Name; Hash = $hash })

    # if schema_version exists, record the pending ones (001/002 are recorded once 003 creates the table)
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
    Write-Log "DONE     $($s.Name)"
}
if ($pending.Count) { Write-Log "WARNING  ops.schema_version missing; not recorded: $($pending.Name -join ', ')" }
Write-Log "Finished. Log: $log"
