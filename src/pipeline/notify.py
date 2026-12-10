"""Alert notification (Mail B): FAILED / WARNING / quarantine → mail to the allowed address.
A mail error never stops a load (send_safe only logs)."""
from __future__ import annotations

from src.common.log import get_logger
from src.common.mail import send_safe

log = get_logger()


def _body(r) -> str:
    lines = [f"File:        {r.file_name}",
             f"Status:      {r.status}",
             f"load_id:     {r.load_id}",
             f"run_id:      {r.run_id}",
             f"Rows:        {r.rows_in_file} in file · {r.rows_clean} clean · {r.rows_quarantined} quarantined",
             f"Message:     {r.message or '-'}"]
    # dq row: (check_name, ..., status, ..., ..., message)
    if bad := [x for x in r.dq if len(x) > 5 and x[2] != "PASS"]:
        lines += ["", "Data quality checks (non-PASS):"]
        lines += [f"  - [{x[2]}] {x[0]}: {x[5]}" for x in bad]
    lines += ["", "Details: python -m src.pipeline status  ·  logs/pipeline.log",
              "FAILED files are moved to data/rejected/ with a .reason.txt file.",
              "", "Automatic message from credit-risk-analytics (Mail B)."]
    return "\n".join(lines)


def alert(result) -> bool:
    try:
        log.warning("ALERT     %s → %s (load_id=%s, quarantined=%s) %s",
                    result.file_name, result.status, result.load_id, result.rows_quarantined, result.message)
        return send_safe(f"{result.status}: {result.file_name}", _body(result))
    except Exception as e:   # a notification never breaks a load
        log.error("Notification error: %s", e)
        return False


def alert_features(results) -> bool:
    """Feature build after a load failed (v2 9.4b). The load itself stays committed."""
    bad = [r for r in results if r.status != "SUCCESS"]
    try:
        for r in bad:
            log.warning("ALERT     features %s → %s %s", r.feature_set, r.status, r.error)
        lines = ["The monthly load was committed, but rebuilding the credit-history features failed.",
                 "Reports and Power BI show these customers as 'Not built' until the next successful build.", ""]
        lines += [f"  - {r.feature_set}: {r.status} {r.error or ''}" for r in bad]
        lines += ["", "Retry: python -m src.history features  ·  status: ai.vw_feature_build_status",
                  "", "Automatic message from credit-risk-analytics (Mail B)."]
        names = ", ".join(r.feature_set for r in bad)
        return send_safe(f"WARNING: feature build failed ({names})", "\n".join(lines))
    except Exception as e:   # a notification never breaks a load
        log.error("Notification error: %s", e)
        return False
