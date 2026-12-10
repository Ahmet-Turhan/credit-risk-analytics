<#
  Runs the sql/NNN_*.sql scripts in order and records them in ops.schema_version (name + SHA-256).
  - A script already applied with the same checksum is skipped (-Force runs it again).
  - Takes an automatic backup before a script that deletes or alters data (tools/backup_db.ps1).
  - Stops at the first error.
  Examples:
    .\tools\run_sql.ps1 -DryRun                  # show what would run
    .\tools\run_sql.ps1 -Only 001,002,003        # only these
    .\tools\run_sql.ps1                          # all pending scripts
    .\tools\run_sql.ps1 -Rebaseline -DryRun      # changed scripts: comment-only or not?
  -Rebaseline: for applied scripts whose checksum changed, updates ops.schema_version WITHOUT running them,
  but only if (1) the version at -BaseRef (default HEAD) matches the applied checksum and (2) it differs from
  the working file only in comments/whitespace. Anything else is refused and must be run normally.
  Note: objects in the DB keep their old comments in their stored definitions until the script runs again.
#>
[CmdletBinding()]
param(
    [string[]]$Only,          # script number prefixes (e.g. 001, 011)
    [switch]$Force,           # run even if the checksum is unchanged
    [switch]$DryRun,          # list without running
    [switch]$SkipBackup,      # skip the automatic backup (always skipped if the DB does not exist)
    [switch]$Rebaseline,      # record new checksums of comment-only changes without running (see above)
    [string]$BaseRef = 'HEAD',# git revision that holds the applied version (for -Rebaseline)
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
# '-File' passes "026,027" as one string; '-Command' turns 026 into the number 26 → split and pad to 3 digits
if ($Only) {
    $Only = @($Only | ForEach-Object { "$_" -split ',' } | ForEach-Object { $_.Trim().PadLeft(3, '0') } | Where-Object { $_ })
    $scripts = $scripts | Where-Object { $Only -contains $_.Name.Substring(0, 3) }
}
if (-not $scripts) { Write-Log 'No scripts to run.'; exit 0 }

$applied  = Get-Applied

# ---------- -Rebaseline: comment-only changes get a new checksum without running
function Get-Sha256([byte[]]$bytes) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try { return (-join ($sha.ComputeHash($bytes) | ForEach-Object { $_.ToString('x2') })) } finally { $sha.Dispose() }
}

# Raw bytes of a file at a git revision (PowerShell pipes would re-encode them)
function Get-GitBytes([string]$gitArgs) {
    $psi = New-Object System.Diagnostics.ProcessStartInfo 'git', $gitArgs
    $psi.WorkingDirectory = $root; $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $p = [System.Diagnostics.Process]::Start($psi)
    $ms = New-Object System.IO.MemoryStream
    $p.StandardOutput.BaseStream.CopyTo($ms); $p.WaitForExit()
    if ($p.ExitCode -ne 0) { return $null }
    return ,$ms.ToArray()   # comma: return the array as one object
}

# SQL without comments, whitespace collapsed outside string literals
function Get-SqlCode([byte[]]$bytes) {
    $t = [System.Text.Encoding]::UTF8.GetString($bytes).TrimStart([char]0xFEFF)
    $t = [regex]::Replace($t, "N?'(?:[^']|'')*'|/\*[\s\S]*?\*/|--[^\r\n]*",
        { param($m) if ($m.Value -match "^N?'") { $m.Value } else { ' ' } })
    $t = [regex]::Replace($t, "N?'(?:[^']|'')*'|\s+",
        { param($m) if ($m.Value -match "^N?'") { $m.Value } else { ' ' } })
    return $t.Trim()
}

if ($Rebaseline) {
    $refused = 0; $todo = @()
    foreach ($s in $scripts) {
        if (-not $applied.ContainsKey($s.Name)) { continue }                 # never applied → must run normally
        $bytes = [System.IO.File]::ReadAllBytes($s.FullName)
        $hash  = Get-Sha256 $bytes
        if ($applied[$s.Name] -eq $hash) { continue }
        $spec = "${BaseRef}:sql/$($s.Name)"
        # the applied file may have had LF (blob) or CRLF (checkout filters) line endings
        $baseBytes = $null
        foreach ($opt in 'blob', '--filters') {                              # no pipeline: it would unroll byte arrays
            $cand = Get-GitBytes "cat-file $opt $spec"
            if ($cand -and (Get-Sha256 $cand) -eq $applied[$s.Name]) { $baseBytes = $cand; break }
        }
        if (-not $baseBytes) {
            Write-Log "REFUSED  $($s.Name) ($BaseRef does not match the applied checksum)"; $refused++; continue
        }
        if ((Get-SqlCode $baseBytes) -ne (Get-SqlCode $bytes)) {
            Write-Log "REFUSED  $($s.Name) (code changed, not only comments → run it normally)"; $refused++; continue
        }
        $todo += [pscustomobject]@{ Name = $s.Name; Hash = $hash }
        Write-Log ("{0}  {1} (comment-only change)" -f $(if ($DryRun) { 'WOULD REBASELINE' } else { 'REBASELINE' }), $s.Name)
    }
    if ($todo -and -not $DryRun) {
        if (-not $SkipBackup) {
            Write-Log "BACKUP   before updating ops.schema_version → backup_db.ps1"
            & (Join-Path $PSScriptRoot 'backup_db.ps1') -Server $Server -Database $Database
            if ($LASTEXITCODE -ne 0) { Write-Log 'ERROR    Backup failed, stopped.'; exit 1 }
        }
        foreach ($t in $todo) {
            Invoke-SqlQuery ("UPDATE $Database.ops.schema_version SET checksum = '{1}' WHERE script_name = '{0}';" -f $t.Name, $t.Hash) | Out-Null
            Write-Log "DONE     $($t.Name) checksum updated"
        }
    }
    Write-Log "Rebaseline: $($todo.Count) script(s), $refused refused. Log: $log"
    if ($refused) { exit 1 } else { exit 0 }
}
$pending  = New-Object System.Collections.Generic.List[object]   # written later if the schema_version table does not exist yet
$backedUp = $false

# Checksums of the file with its own, LF and CRLF line endings: git checkouts (core.autocrlf) may rewrite
# the line endings of an applied script without changing it (9.5)
function Get-EolHashes([string]$path) {
    $enc = New-Object System.Text.UTF8Encoding $false          # a BOM stays as the U+FEFF character
    $lf = $enc.GetString([System.IO.File]::ReadAllBytes($path)) -replace "`r`n", "`n"
    $variants = @($lf, ($lf -replace "`n", "`r`n")) | ForEach-Object { Get-Sha256 $enc.GetBytes($_) }
    return @((Get-FileHash $path -Algorithm SHA256).Hash.ToLower()) + $variants
}

foreach ($s in $scripts) {
    $hash = (Get-FileHash $s.FullName -Algorithm SHA256).Hash.ToLower()
    if ($applied.ContainsKey($s.Name) -and (Get-EolHashes $s.FullName) -contains $applied[$s.Name] -and -not $Force) {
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
    # scripts use USE [$(DbName)]; credit-history scripts also [$(RawDbName)] (D-041)
    $out = & sqlcmd @base -d master -v "DbName=$Database" "RawDbName=$($Database)_raw" -i $s.FullName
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
