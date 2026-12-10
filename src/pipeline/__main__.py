"""Command line:
  python -m src.pipeline release-next   moves the next file pending → inbox
  python -m src.pipeline run            processes the files in inbox
  python -m src.pipeline status         latest loads
  python -m src.pipeline build-analytics processes loads not yet moved to the fact table
  python -m src.pipeline latest-load    load_id of the latest successful load (for the scheduler)
  python -m src.pipeline notify-task <task> <status> <log>   scheduled task result → Mail B
  python -m src.pipeline notify-test    REAL test mail to the allowed address (Mail B)
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

from src.common.config import path as cfg_path, settings
from src.common.db import connect
from . import files


def _order(p: Path) -> tuple:
    # history always first, then the months in order
    return (0, "") if p.name == files.HISTORY_NAME else (1, p.name)


def release_next() -> int:
    pending = sorted(cfg_path("pending").glob("applications_*.csv"), key=_order)
    if not pending:
        print("pending is empty: no file to release.")
        return 0
    target = cfg_path("inbox") / pending[0].name
    shutil.move(str(pending[0]), target)
    print(f"Released → {target.relative_to(cfg_path('inbox').parents[1])}")
    return 0


def refresh_features(trigger: str) -> list:
    """Rebuilds every credit-history feature set once (v2 9.4b, D-046). A failure never undoes the load:
    it is logged in ops.feature_build, mailed as a warning (Mail B) and does not change the exit code."""
    if not settings().get("history", {}).get("build_features_after_load", False):
        return []
    from src.history import features
    from . import notify
    try:
        results = features.run(triggered_by=trigger)
    except Exception as e:   # e.g. history database missing
        results = [features.BuildResult("all", error=f"{type(e).__name__}: {e}")]
    for r in results:
        print(f"  features {r.feature_set:<20} {r.status:<8} {r.error or ''}")
    if any(r.status != "SUCCESS" for r in results):
        notify.alert_features(results)
    return results


def run() -> int:
    from .load import process_file
    # hidden files such as .gitkeep are skipped
    inbox = sorted((p for p in cfg_path("inbox").iterdir() if p.is_file() and not p.name.startswith(".")),
                   key=_order)
    if not inbox:
        print("inbox is empty.")
        return 0
    results = [process_file(p) for p in inbox]
    print("\nSummary:")
    for r in results:
        print(f"  {r.status:<8} {r.file_name:<30} load_id={r.load_id} clean={r.rows_clean} "
              f"quarantined={r.rows_quarantined} {r.message[:120]}")
    if any(r.status in ("SUCCESS", "WARNING") for r in results):
        refresh_features("pipeline:run")
    return 1 if any(r.status == "FAILED" for r in results) else 0


def status() -> int:
    with connect() as conn:
        rows = conn.cursor().execute("""
            SELECT TOP 15 run_id, load_id, file_name, period, status, failed_step, rows_in_file, rows_clean,
                   rows_quarantined, default_rate_loaded, FORMAT(started_at, 'yyyy-MM-dd HH:mm')
            FROM ops.etl_run_log ORDER BY run_id DESC""").fetchall()
    print(f"{'run':>4} {'load':>5} {'file':<28} {'period':<8} {'status':<8} {'step':<12} "
          f"{'rows':>7} {'clean':>7} {'quar':>5} {'def_rate':>8}  started")
    for x in rows:
        print(f"{x[0]:>4} {x[1] or '':>5} {x[2]:<28} {x[3] or '':<8} {x[4]:<8} {x[5] or '':<12} "
              f"{x[6] or '':>7} {x[7] or '':>7} {x[8] if x[8] is not None else '':>5} "
              f"{x[9] if x[9] is not None else '':>8}  {x[10]}")
    return 0


def build_analytics() -> int:
    """Processes successful loads not yet moved to the fact table (e.g. history loaded before the analytics layer existed).
    Each load runs in its own transaction; on error nothing is kept for that load."""
    from .load import run_analytics_steps
    with connect() as conn:
        todo = [r[0] for r in conn.cursor().execute("""
            SELECT l.load_id FROM ops.load_file l
            WHERE l.status = 'SUCCESS'
              AND (SELECT COUNT(*) FROM clean.application c WHERE c.load_id = l.load_id)
                > (SELECT COUNT(*) FROM analytics.fact_application f WHERE f.load_id = l.load_id)
            ORDER BY l.load_id""").fetchall()]
    if not todo:
        print("Fact is up to date: no loads to process.")
        return 0
    for load_id in todo:
        conn = connect(autocommit=False)
        try:
            n = run_analytics_steps(conn.cursor(), load_id)
            conn.commit()
            print(f"load_id={load_id}: fact rows={n}")
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    refresh_features("pipeline:build-analytics")
    return 0


def notify_test() -> int:
    from .load import Result
    from . import notify
    notify.alert(Result(file_name="TEST", status="WARNING", message="notify-test"))
    return 0


def latest_load() -> int:
    with connect() as conn:
        v = conn.cursor().execute("SELECT MAX(load_id) FROM ops.load_file "
                                  "WHERE status = 'SUCCESS'").fetchone()[0]
    print(v or 0)
    return 0


def notify_task() -> int:
    """Scheduled task notification: task name, status (OK/FAILED/INFO), last lines of the log file."""
    from src.common.mail import send_safe
    task, state, log_path = sys.argv[2], sys.argv[3], Path(sys.argv[4])
    tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-60:] if log_path.exists() else []
    body = "\n".join([f"Scheduled task: {task}", f"Result: {state}", f"Log: {log_path}", "", "Last log lines:",
                      *tail, "", "Automatic message from credit-risk-analytics (Mail B)."])
    send_safe(f"{state}: scheduled task {task}", body)
    return 0


COMMANDS = {"release-next": release_next, "run": run, "status": status, "build-analytics": build_analytics,
            "notify-test": notify_test, "latest-load": latest_load, "notify-task": notify_task}

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd not in COMMANDS:
        sys.exit(__doc__)
    sys.exit(COMMANDS[cmd]())
