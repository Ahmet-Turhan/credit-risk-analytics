"""Number formatting (EN/TR). No calculations; only turns facts.json values into text.
The same function is used for output and for verification → no false alarms from format differences."""
from __future__ import annotations

from decimal import Decimal

UNITS = ("count", "rate", "pp", "ratio", "amount", "z", "text")   # pp = percentage points (difference of rates)


def _num(x) -> float:
    return float(x) if isinstance(x, (int, float, Decimal)) else float(str(x))


def _group(s: str, lang: str) -> str:
    """'1,234.5' (en) → '1.234,5' (tr)."""
    return s.translate(str.maketrans({",": ".", ".": ","})) if lang == "tr" else s


def display(value, unit: str, lang: str = "en") -> str:
    if value is None:
        return "n/a" if lang == "en" else "yok"
    if unit == "text":
        return str(value)
    v = _num(value)
    if unit == "count":
        return _group(f"{v:,.0f}", lang)
    if unit == "rate":
        s = _group(f"{v * 100:,.2f}", lang)
        return f"{s}%" if lang == "en" else f"%{s}"
    if unit == "pp":
        return _group(f"{v * 100:,.2f}", lang) + (" pp" if lang == "en" else " puan")
    if unit == "ratio":
        return _group(f"{v:,.2f}", lang)
    if unit == "z":
        return _group(f"{v:,.1f}", lang)
    if unit == "amount":
        if abs(v) >= 1e9:
            return _group(f"{v / 1e9:,.1f}", lang) + ("bn" if lang == "en" else " mlr")
        if abs(v) >= 1e6:
            return _group(f"{v / 1e6:,.1f}", lang) + ("M" if lang == "en" else " mn")
        return _group(f"{v:,.0f}", lang)
    raise ValueError(f"Bilinmeyen birim: {unit}")
