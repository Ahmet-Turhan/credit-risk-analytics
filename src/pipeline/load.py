"""End-to-end load of one file. Business logic lives in SQL procedures; this module only orchestrates.

Transaction rule: the data steps (rolling back the old load, raw, clean, DQ) run in one transaction.
On error all data is rolled back; ops.load_file / ops.etl_run_log records are kept on a separate connection.
"""
from __future__ import annotations

import os
import traceback
from dataclasses import dataclass, field
from pathlib import Path

import pyodbc

from src.common.config import path as cfg_path, settings
from src.common.db import connect, scalar
from src.common.log import get_logger
from . import files, notify

log = get_logger()

def run_analytics_steps(cur: pyodbc.Cursor, load_id: int) -> int:
    """Analytics layer: dimensions → bands (once) → fact → monthly anomaly table. Returns the fact row count."""
    cfg = settings()["pipeline"]
    hs, he = cfg["history_period"]
    cur.execute("EXEC analytics.usp_refresh_dimensions")
    cur.execute("EXEC analytics.usp_build_ratio_bands @history_start = ?, @history_end = ?, @min_rows = ?",
                hs, he, cfg["history_min_rows"])
    n = cur.execute("EXEC analytics.usp_build_fact @load_id = ?", load_id).fetchone()[0]
    cur.execute("EXEC analytics.usp_build_anomaly_monthly @z_flag = ?", cfg["anomaly_z_flag"]).fetchall()
    return n


class LoadFailed(Exception):
    def __init__(self, step: str, message: str):
        super().__init__(message)
        self.step = step


@dataclass
class Result:
    file_name: str
    status: str                      # SUCCESS / WARNING / FAILED / SKIPPED
    load_id: int | None = None
    run_id: int | None = None
    rows_in_file: int | None = None
    rows_clean: int | None = None
    rows_quarantined: int | None = None
    message: str = ""
    dq: list = field(default_factory=list)


def _start_run(ops: pyodbc.Cursor, name: str, file_hash: str | None, period: str | None) -> int:
    cfg = settings()["pipeline"]
    return scalar(ops, """
        INSERT INTO ops.etl_run_log (file_name, file_hash, period, triggered_by, pipeline_version)
        OUTPUT inserted.run_id VALUES (?, ?, ?, ?, ?)""",
        name, file_hash, period, os.environ.get("CRA_TRIGGER", "manual"), cfg["version"])


def _finish_run(ops: pyodbc.Cursor, r: Result, step: str | None = None) -> None:
    ops.execute("""
        UPDATE ops.etl_run_log SET finished_at = SYSDATETIME(), status = ?, failed_step = ?, load_id = ?,
               rows_in_file = ?, rows_clean = ?, rows_quarantined = ?, error_message = ?,
               rows_raw = (SELECT COUNT(*) FROM raw.application WHERE load_id = ?)
        WHERE run_id = ?""",
        r.status, step, r.load_id, r.rows_in_file, r.rows_clean, r.rows_quarantined,
        (r.message or None) and r.message[:2000], r.load_id, r.run_id)
    if r.load_id and r.status in ("SUCCESS", "WARNING"):
        # Summary values are computed in SQL (D-006)
        ops.execute("""
            UPDATE l SET default_rate_loaded = s.dr, total_credit_loaded = s.tc
            FROM ops.etl_run_log AS l
            CROSS APPLY (SELECT CAST(SUM(CAST(target AS INT)) * 1.0 / COUNT(*) AS DECIMAL(9,6)) AS dr,   -- yuvarlar (AVG decimal keser)
                                SUM(amt_credit) AS tc
                         FROM clean.application WHERE load_id = ?) AS s
            WHERE l.run_id = ?""", r.load_id, r.run_id)


def _insert_raw(cur: pyodbc.Cursor, df, load_id: int) -> None:
    cols = [c.lower() for c in df.columns]
    sql = (f"INSERT INTO raw.application (load_id, source_row_number, {', '.join(cols)}) "
           f"VALUES (?, ?, {', '.join('?' * len(cols))})")
    chunk = settings()["pipeline"]["chunk_size"]
    cur.fast_executemany = True
    values = df.to_numpy(dtype=object)
    for start in range(0, len(values), chunk):
        rows = [[load_id, start + i + 1, *(v if v != "" else None for v in row)]   # empty text → NULL
                for i, row in enumerate(values[start:start + chunk])]
        cur.executemany(sql, rows)


def _quarantine_summary(cur: pyodbc.Cursor, load_id: int) -> str:
    rows = cur.execute("""SELECT TOP 10 reason_code, COUNT(*) FROM ops.quarantine_application
                          WHERE load_id = ? GROUP BY reason_code ORDER BY COUNT(*) DESC""", load_id).fetchall()
    return ", ".join(f"{c}={n}" for c, n in rows)


def process_file(path: Path) -> Result:
    cfg = settings()["pipeline"]
    ops_conn = connect(autocommit=True)      # records: kept in every case
    ops = ops_conn.cursor()
    r = Result(file_name=path.name, status="FAILED")
    step = "file_name"
    period = None
    try:
        # 1) Name pattern
        try:
            period = files.parse_period(path.name)
        except files.FileRejected as e:
            r.run_id = _start_run(ops, path.name, None, None)
            raise LoadFailed(step, str(e))

        # 2) Hash: skip if the same content was already loaded successfully
        step = "hash"
        file_hash = files.sha256(path)
        r.run_id = _start_run(ops, path.name, file_hash, period.label)
        done = scalar(ops, "SELECT load_id FROM ops.load_file WHERE file_hash = ? AND status = 'SUCCESS'", file_hash)
        if done:
            r.status, r.load_id, r.message = "SKIPPED", None, f"Same content already loaded (load_id={done})."
            _finish_run(ops, r)
            files.move_to_archive(path, period, cfg_path("archive"))
            log.info("SKIPPED   %s – %s", path.name, r.message)
            return r

        # 3) Pre-check
        step = "file_check"
        try:
            df = files.read_and_check(path, period)
        except files.FileRejected as e:
            raise LoadFailed(step, str(e))
        r.rows_in_file = len(df)

        # Same name + different content → the old load is rolled back inside this transaction (D-011)
        replace_id = scalar(ops, "SELECT MAX(load_id) FROM ops.load_file WHERE file_name = ? AND status = 'SUCCESS'",
                            path.name)

        r.load_id = scalar(ops, """
            INSERT INTO ops.load_file (file_name, period_start, period_end, file_hash, row_count)
            OUTPUT inserted.load_id VALUES (?, ?, ?, ?, ?)""",
            path.name, period.start, period.end, file_hash, len(df))
        ops.execute("UPDATE ops.etl_run_log SET load_id = ? WHERE run_id = ?", r.load_id, r.run_id)

        # 4–8) Data steps: one transaction
        data_conn = connect(autocommit=False)
        cur = data_conn.cursor()
        try:
            if replace_id:
                step = "rollback_previous"
                cur.execute("EXEC ops.usp_rollback_load @load_id = ?", replace_id).fetchall()
                log.info("REPLACE  %s – previous load_id=%s rolled back", path.name, replace_id)

            step = "raw_insert"
            _insert_raw(cur, df, r.load_id)

            step = "clean"
            rows_raw, r.rows_clean, r.rows_quarantined = cur.execute(
                "EXEC clean.usp_load_application @load_id = ?, @outlier_income_limit = ?",
                r.load_id, cfg["outlier_income_limit"]).fetchone()
            if rows_raw != len(df):
                raise LoadFailed(step, f"raw row count {rows_raw} != file {len(df)}")
            q_rate = r.rows_quarantined / rows_raw
            if q_rate > cfg["max_quarantine_rate"]:
                raise LoadFailed(step, f"Quarantine rate {q_rate:.2%} > {cfg['max_quarantine_rate']:.0%} "
                                       f"({_quarantine_summary(cur, r.load_id)})")

            step = "analytics"
            run_analytics_steps(cur, r.load_id)

            step = "dq_checks"
            cur.execute("EXEC ops.usp_run_dq_checks @run_id = ?, @load_id = ?, @max_quarantine_rate = ?, "
                        "@zscore_warn = ?", r.run_id, r.load_id, cfg["max_quarantine_rate"], cfg["zscore_warn"])
            r.dq = [tuple(x) for x in cur.fetchall()]
            cur.nextset()
            overall = cur.fetchone()[0]
            if overall == "FAIL":
                failed = "; ".join(f"{x[0]}: {x[5]}" for x in r.dq if x[2] == "FAIL")
                raise LoadFailed(step, f"DQ FAIL – {failed}")

            step = "commit"
            cur.execute("UPDATE ops.load_file SET status = 'SUCCESS' WHERE load_id = ?", r.load_id)
            data_conn.commit()
        except Exception:
            try:
                data_conn.rollback()
            except pyodbc.Error:
                pass   # the server may already have rolled back the transaction (XACT_ABORT)
            raise
        finally:
            data_conn.close()

        warn = [f"{x[0]}: {x[5]}" for x in r.dq if x[2] == "WARN"]
        r.status = "WARNING" if warn else "SUCCESS"
        r.message = "; ".join(warn)
        _finish_run(ops, r)
        files.move_to_archive(path, period, cfg_path("archive"))
        log.info("%-9s %s – load_id=%s clean=%s quarantined=%s %s", r.status, path.name, r.load_id,
                 r.rows_clean, r.rows_quarantined, r.message)

    except Exception as e:
        failed_step = e.step if isinstance(e, LoadFailed) else step
        r.status = "FAILED"
        r.message = str(e) if isinstance(e, LoadFailed) else f"{type(e).__name__}: {e}"
        if r.load_id:
            ops.execute("UPDATE ops.load_file SET status = 'FAILED' WHERE load_id = ?", r.load_id)
        if r.run_id:
            _finish_run(ops, r, failed_step)
        if path.exists():
            files.move_to_rejected(path, cfg_path("rejected"), f"[{failed_step}] {r.message}")
        log.error("FAILED    %s – [%s] %s", path.name, failed_step, r.message)
        if not isinstance(e, LoadFailed):
            log.debug(traceback.format_exc())
    finally:
        ops_conn.close()

    if r.status in ("FAILED", "WARNING") or (r.rows_quarantined or 0) > 0:
        notify.alert(r)
    return r
