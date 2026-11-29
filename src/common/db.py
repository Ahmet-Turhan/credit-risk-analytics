"""SQL Server connection (Windows authentication; no password)."""
from __future__ import annotations

import pyodbc

from .config import settings


def connect(autocommit: bool = True, database: str | None = None) -> pyodbc.Connection:
    """database: default = the analysis database; settings()["database"]["raw_database"] for history (D-041)."""
    db = settings()["database"]
    conn_str = (
        f"DRIVER={{{db['driver']}}};SERVER={db['server']};DATABASE={database or db['database']};"
        "Trusted_Connection=yes;TrustServerCertificate=yes;"   # local server, self-signed certificate
    )
    return pyodbc.connect(conn_str, autocommit=autocommit)


def scalar(cur: pyodbc.Cursor, sql: str, *params):
    row = cur.execute(sql, *params).fetchone()
    return row[0] if row else None
