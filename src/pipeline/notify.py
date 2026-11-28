"""Uyarı bildirimi (Mail B): FAILED / WARNING / karantina → izinli adrese mail.
Mail hatası yüklemeyi asla durdurmaz (send_safe sadece log'a yazar)."""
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
    # dq satırı: (check_name, ..., status, ..., ..., message)
    if bad := [x for x in r.dq if len(x) > 5 and x[2] != "PASS"]:
        lines += ["", "Data quality checks (non-PASS):"]
        lines += [f"  - [{x[2]}] {x[0]}: {x[5]}" for x in bad]
    lines += ["", "Details: python -m src.pipeline status  ·  logs/pipeline.log",
              "FAILED files are moved to data/rejected/ with a .reason.txt file.",
              "", "Automatic message from credit-risk-analytics (Mail B)."]
    return "\n".join(lines)


def alert(result) -> bool:
    try:
        log.warning("UYARI     %s → %s (load_id=%s, karantina=%s) %s",
                    result.file_name, result.status, result.load_id, result.rows_quarantined, result.message)
        return send_safe(f"{result.status}: {result.file_name}", _body(result))
    except Exception as e:   # bildirim hiçbir zaman yüklemeyi bozmaz
        log.error("Bildirim hatası: %s", e)
        return False
