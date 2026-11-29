"""Customer-level credit-history features (v2, D-037): runs the SQL build procedure and logs it in ops.feature_build.
All calculations live in SQL; Python only starts the build and records the result.
Usage: .venv\\Scripts\\python.exe -m src.history features [set ...]
"""
from __future__ import annotations

from dataclasses import dataclass, field

from src.common.config import settings
from src.common.db import connect
from src.common.log import get_logger

# Feature set → build procedure (in the analysis database); order = build order
FEATURE_SETS = {
    "bureau": "analytics.usp_build_customer_bureau",
    "previous_application": "analytics.usp_build_customer_prev",
    "installments": "analytics.usp_build_customer_installments",
    "pos": "analytics.usp_build_customer_pos",
    "credit_card": "analytics.usp_build_customer_card",
}
# Counts a procedure may return; each one is stored in the ops.feature_build column of the same name
COUNT_COLUMNS = ("rows_customers", "rows_with_history", "source_rows_used", "child_rows_used",
                 "excluded_future_rows", "orphan_child_rows", "excluded_rule_rows")


@dataclass
class BuildResult:
    feature_set: str
    status: str = "FAILED"
    counts: dict = field(default_factory=dict)
    error: str | None = None


def build(name: str, triggered_by: str = "manual") -> BuildResult:
    cfg = settings()
    log = get_logger("history")
    res = BuildResult(name)
    conn = connect()
    cur = conn.cursor()
    build_id = cur.execute("INSERT INTO ops.feature_build (feature_set, triggered_by, pipeline_version) "
                           "OUTPUT inserted.feature_build_id VALUES (?, ?, ?)",
                           name, triggered_by, cfg["pipeline"]["version"]).fetchone()[0]
    try:
        row = cur.execute(f"EXEC {FEATURE_SETS[name]}").fetchone()
        counts = {d[0]: v for d, v in zip(row.cursor_description, row)}
        unknown = set(counts) - set(COUNT_COLUMNS)
        if unknown:
            raise ValueError(f"unexpected count columns: {sorted(unknown)}")
        res.counts, res.status = counts, "SUCCESS"
    except Exception as e:                                       # noqa: BLE001 – every error is logged as FAILED
        res.error = f"{type(e).__name__}: {e}"
    sets = "".join(f"{c} = ?, " for c in res.counts)                 # names checked against COUNT_COLUMNS
    cur.execute(f"UPDATE ops.feature_build SET {sets}status = ?, finished_at = SYSDATETIME(), "
                "error_message = LEFT(?, 2000) WHERE feature_build_id = ?",
                *res.counts.values(), res.status, res.error, build_id)
    (log.info if res.status == "SUCCESS" else log.error)("features %s: %s %s %s", name, res.status, res.counts,
                                                          res.error or "")
    conn.close()
    return res


def run(sets: list[str] | None = None, triggered_by: str = "manual") -> list[BuildResult]:
    names = sets or list(FEATURE_SETS)
    unknown = [s for s in names if s not in FEATURE_SETS]
    if unknown:
        raise ValueError(f"unknown feature set(s): {unknown}; known: {list(FEATURE_SETS)}")
    return [build(s, triggered_by) for s in names]
