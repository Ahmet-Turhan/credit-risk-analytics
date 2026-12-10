"""Credit-history load (v2, D-036/D-041): CSV → raw (BULK INSERT) → clean (typed) in the history database.
Python only orchestrates: file checks, SHA-256, row count, the log row in ops.history_load and reconciliation.
The data never passes through Python; SQL Server reads the file itself (service account needs read access).
Usage: .venv\\Scripts\\python.exe -m src.history load [table ...]
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from pathlib import Path

from src.common.config import settings
from src.common.db import connect
from src.common.log import get_logger

from .profile import SOURCE

# Tables with SQL objects so far (file name without .csv → clean procedure); order = load order
TABLES = {
    "bureau": "clean.usp_load_bureau",
    "bureau_balance": "clean.usp_load_bureau_balance",
    "previous_application": "clean.usp_load_previous_application",
    "installments_payments": "clean.usp_load_installments_payments",
    "POS_CASH_balance": "clean.usp_load_pos_cash_balance",
    "credit_card_balance": "clean.usp_load_credit_card_balance",
}
READ_BLOCK = 16 * 2**20


@dataclass
class FileFacts:
    rows: int
    bytes: int
    sha256: str
    header: list[str]
    crlf: bool


@dataclass
class LoadResult:
    table: str
    status: str = "FAILED"
    counts: dict = field(default_factory=dict)
    error: str | None = None


def scan_file(path: Path) -> FileFacts:
    """One pass: SHA-256, size, data rows (line feeds minus header; no embedded line breaks expected)."""
    sha, lines, size, last = hashlib.sha256(), 0, 0, b""
    with open(path, "rb") as f:
        first = f.readline()
        f.seek(0)
        while block := f.read(READ_BLOCK):
            sha.update(block)
            lines += block.count(b"\n")
            size += len(block)
            last = block[-1:]
    if last and last != b"\n":
        lines += 1                                   # last line without a line feed
    head = first.decode("utf-8-sig").rstrip("\r\n")
    return FileFacts(rows=max(lines - 1, 0), bytes=size, sha256=sha.hexdigest(),
                     header=[c.strip('"').lower() for c in head.split(",")], crlf=first.endswith(b"\r\n"))


def raw_columns(cur, table: str) -> list[str]:
    rows = cur.execute("SELECT column_name FROM INFORMATION_SCHEMA.COLUMNS "
                       "WHERE table_schema = 'raw' AND table_name = ? ORDER BY ordinal_position", table).fetchall()
    return [r[0] for r in rows]


def check_result(facts: FileFacts, rows_raw: int, c: dict, max_quarantine_rate: float) -> str | None:
    """Reconciliation (D-036): file = raw = clean + quarantine, no conversion failures. Returns the error or None."""
    if rows_raw != facts.rows:
        return f"rows_raw {rows_raw} != rows_file {facts.rows}"
    if c["rows_clean"] + c["rows_quarantined"] != rows_raw:
        return f"clean {c['rows_clean']} + quarantine {c['rows_quarantined']} != raw {rows_raw}"
    if c["conversion_failures"]:
        return f"{c['conversion_failures']} values could not be typed"
    if rows_raw and c["rows_quarantined"] / rows_raw > max_quarantine_rate:
        return f"quarantine rate {c['rows_quarantined'] / rows_raw:.2%} > {max_quarantine_rate:.0%}"
    return None


def load_table(name: str, source: Path = SOURCE, triggered_by: str = "manual") -> LoadResult:
    cfg = settings()
    log = get_logger("history")
    res = LoadResult(name)
    path = (source / f"{name}.csv").resolve()
    meta = connect()                                             # analysis DB: load log
    raw = connect(database=cfg["database"]["raw_database"])      # history DB: data
    mc, rc = meta.cursor(), raw.cursor()
    load_id = mc.execute("INSERT INTO ops.history_load (table_name, file_name, triggered_by, pipeline_version) "
                         "OUTPUT inserted.history_load_id VALUES (?, ?, ?, ?)",
                         name, path.name, triggered_by, cfg["pipeline"]["version"]).fetchone()[0]
    try:
        if not path.is_file():
            raise FileNotFoundError(f"{path} not found")
        if "'" in str(path):
            raise ValueError("file path must not contain a quote")
        facts = scan_file(path)
        mc.execute("UPDATE ops.history_load SET file_hash = ?, file_bytes = ?, rows_file = ? WHERE history_load_id = ?",
                   facts.sha256, facts.bytes, facts.rows, load_id)
        expected = raw_columns(rc, name.lower())
        if facts.header != expected:
            raise ValueError(f"header mismatch: file {facts.header} vs raw.{name.lower()} {expected}")

        log.info("%s: BULK INSERT %s rows from %s", name, f"{facts.rows:,}", path.name)
        t0 = time.perf_counter()
        rows_raw = rc.execute("EXEC raw.usp_bulk_insert ?, ?, ?", name.lower(), str(path),
                              "0x0d0a" if facts.crlf else "0x0a").fetchone()[0]
        t1 = time.perf_counter()
        row = rc.execute(f"EXEC {TABLES[name]}").fetchone()
        log.info("%s: timing bulk_insert %.1f s, raw to clean %.1f s", name, t1 - t0, time.perf_counter() - t1)
        res.counts = {"rows_file": facts.rows, "rows_raw": rows_raw, "rows_clean": row.rows_clean,
                      "rows_quarantined": row.rows_quarantined, "conversion_failures": row.conversion_failures}
        res.error = check_result(facts, rows_raw, res.counts, cfg["pipeline"]["max_quarantine_rate"])
        res.status = "FAILED" if res.error else "SUCCESS"
    except Exception as e:                                       # noqa: BLE001 – every error is logged as FAILED
        res.error = f"{type(e).__name__}: {e}"
    mc.execute("UPDATE ops.history_load SET status = ?, finished_at = SYSDATETIME(), rows_raw = ?, rows_clean = ?, "
               "rows_quarantined = ?, conversion_failures = ?, error_message = LEFT(?, 2000) WHERE history_load_id = ?",
               res.status, res.counts.get("rows_raw"), res.counts.get("rows_clean"), res.counts.get("rows_quarantined"),
               res.counts.get("conversion_failures"), res.error, load_id)
    (log.info if res.status == "SUCCESS" else log.error)("%s: %s %s %s", name, res.status, res.counts, res.error or "")
    meta.close()
    raw.close()
    return res


def run(tables: list[str] | None = None, source: Path = SOURCE, triggered_by: str = "manual") -> list[LoadResult]:
    names = tables or list(TABLES)
    unknown = [t for t in names if t not in TABLES]
    if unknown:
        raise ValueError(f"unknown table(s): {unknown}; known: {list(TABLES)}")
    return [load_table(t, source, triggered_by) for t in names]
