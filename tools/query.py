"""Salt-okunur analiz sorgusu: claude_reader hesabıyla (yalnızca ai şeması). En fazla 200 satır.
  query.py "SELECT * FROM ai.vw_kpi_overall"
  query.py "EXEC ai.usp_whatif_policy @max_credit_to_goods = 1.25" --save whatif_ctg
--save <konu>: sorgu + sonuç reports/_evidence/YYYYMMDD_HHMM_<konu>/ altına (sıfır halüsinasyon kanıtı).
"""
from __future__ import annotations

import csv
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pyodbc  # noqa: E402

from src.common.config import settings  # noqa: E402
from src.common.secrets import get_secret  # noqa: E402

MAX_ROWS = 200
ALLOWED = re.compile(r"^\s*(SELECT|WITH)\b|^\s*EXEC(UTE)?\s+ai\.usp_whatif_policy\b", re.I)


def connect_reader() -> pyodbc.Connection:
    db = settings()["database"]
    return pyodbc.connect(
        f"DRIVER={{{db['driver']}}};SERVER={db['server']};DATABASE={db['database']};"
        f"UID=claude_reader;PWD={{{get_secret('claude_reader')}}};TrustServerCertificate=yes;"
        "ApplicationIntent=ReadOnly;", autocommit=True, readonly=True)


def run(sql: str) -> tuple[list[str], list[tuple], bool]:
    # İzinleri veritabanı zorlar; bu kontrol sadece yanlışlıkla yazma komutu göndermeyi önler
    if not ALLOWED.match(sql) or ";" in sql.strip().rstrip(";"):
        raise SystemExit("Sadece tek bir SELECT / WITH veya EXEC ai.usp_whatif_policy çalıştırılabilir.")
    with connect_reader() as conn:
        cur = conn.cursor()
        cur.execute(sql)
        while cur.description is None and cur.nextset():
            pass
        cols = [c[0] for c in cur.description]
        rows = cur.fetchmany(MAX_ROWS + 1)
    return cols, [tuple(r) for r in rows[:MAX_ROWS]], len(rows) > MAX_ROWS


def fmt(v) -> str:
    return "" if v is None else str(v)


def main() -> None:
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    sql = args[0]
    topic = args[args.index("--save") + 1] if "--save" in args else None
    cols, rows, truncated = run(sql)

    widths = [min(40, max(len(c), *(len(fmt(r[i])) for r in rows))) if rows else len(c) for i, c in enumerate(cols)]
    print(" | ".join(c.ljust(w) for c, w in zip(cols, widths)))
    print("-+-".join("-" * w for w in widths))
    for r in rows:
        print(" | ".join(fmt(v)[:40].ljust(w) for v, w in zip(r, widths)))
    print(f"({len(rows)} satır{'; 200 ile KESİLDİ – sorguyu süzün' if truncated else ''})")

    if topic:
        safe = re.sub(r"[^a-z0-9_-]+", "_", topic.lower())[:40]
        out = ROOT / "reports" / "_evidence" / f"{datetime.now():%Y%m%d_%H%M}_{safe}"
        out.mkdir(parents=True, exist_ok=True)
        (out / "query.sql").write_text(sql + "\n", encoding="utf-8")
        with (out / "result.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(rows)
        (out / "meta.txt").write_text(f"executed_at={datetime.now():%Y-%m-%d %H:%M:%S}\nuser=claude_reader\n"
                                      f"database={settings()['database']['database']}\nrows={len(rows)}\n"
                                      f"truncated={truncated}\n", encoding="utf-8")
        print(f"Kanıt: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
