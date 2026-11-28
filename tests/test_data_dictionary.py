"""Sözlük kapsam testi: her Power BI view sütunu DATA_DICTIONARY.md'de kendi başlığı altında tanımlı olmalı."""
import re
from pathlib import Path

from src.common.db import connect

ROOT = Path(__file__).resolve().parents[1]


def _sections() -> dict[str, str]:
    text = (ROOT / "DATA_DICTIONARY.md").read_text(encoding="utf-8")
    parts = re.split(r"^### (analytics\.vw_pbi_\w+)\s*$", text, flags=re.M)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}


def test_every_view_column_documented():
    with connect() as conn:
        rows = conn.cursor().execute("""
            SELECT TABLE_SCHEMA + '.' + TABLE_NAME, COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = 'analytics' AND TABLE_NAME LIKE 'vw[_]pbi[_]%'""").fetchall()
    assert rows, "view bulunamadı (012 çalıştı mı?)"
    sections = _sections()
    missing = [f"{v}.{c}" for v, c in rows if f"| `{c}` |" not in sections.get(v, "")]
    assert not missing, f"Sözlükte eksik: {missing}"
    extra = set(sections) - {v for v, _ in rows}
    assert not extra, f"Sözlükte olup veritabanında olmayan view: {extra}"
