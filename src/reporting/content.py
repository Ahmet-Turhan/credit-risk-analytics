"""Shared content selection for pptx and docx: which rows/columns of the facts.json tables are shown.
No calculations: only filtering and ordering (values stay unchanged)."""
from __future__ import annotations

from .fmt import display  # noqa: F401 (also used by build_pptx)
from .labels import L, METRIC_NAMES


def rows_of(data: dict, table: str) -> list[dict]:
    t = data["tables"][table]
    return [dict(zip(t["columns"], r)) for r in t["rows"]]


def unit_map(data: dict, table: str) -> dict:
    t = data["tables"][table]
    return dict(zip(t["columns"], t["units"]))


def grid(data: dict, table: str, rows: list[dict], cols: list[str], lang: str) -> tuple[list[str], list[list[str]]]:
    """Header + formatted cells."""
    units = unit_map(data, table)
    head = [L[lang]["cols"].get(c, c) for c in cols]
    body = [[METRIC_NAMES[lang].get(r[c], r[c]) if c == "metric" else display(r[c], units[c], lang) for c in cols]
            for r in rows]
    return head, body


def top_segments(data):
    return sorted((r for r in rows_of(data, "segment_risk") if r["risk_rank"] is not None and r["risk_rank"] <= 5),
                  key=lambda r: r["risk_rank"])


def ctg_bands(data):
    return [r for r in rows_of(data, "ratio_bands") if r["ratio"] == "Credit to goods" and r["band_no"] > 0]


def flagged(data):
    return sorted((r for r in rows_of(data, "anomaly_monthly") if r["is_anomaly"] == "Yes"),
                  key=lambda r: (r["year_month"], r["metric"]))


def whatif_rows(data):
    return [rows_of(data, k)[0] for k in sorted(data["tables"]) if k.startswith("whatif_")]


def sources(*views: str) -> str:
    return " · ".join(views)
