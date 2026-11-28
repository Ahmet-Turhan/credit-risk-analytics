"""verify_numbers (D-014): çıktıdaki HER sayı facts.json'da olmalı; yoksa çıktı reddedilir.
- Sayısal hücre: facts.json'daki bir değere (olgu veya tablo hücresi) eşit olmalı.
- Metin: içindeki her sayı belirteci, facts.json'daki bir değerin EN/TR gösteriminden veya yöntem sabitlerinden gelmeli.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

from .fmt import display

TOKEN = re.compile(r"\d[\d.,]*")
# Yöntem sabitleri (DATA_DICTIONARY.md): veri değil, kural. Metinde geçmeleri serbest.
METHOD_CONSTANTS = {"1.25", "1,25", "1,000", "1.000", "1000", "6", "2", "3", "12", "24", "200", "0", "1", "10",
                    "5", "100", "18", "365243", "365.25", "365,25"}


def _norm(tok: str) -> str:
    return tok.rstrip(".,")


def _tokens(text: str) -> set[str]:
    return {_norm(t) for t in TOKEN.findall(text or "")}


class Allowed:
    def __init__(self, data: dict):
        self.values: list[float] = []
        self.tokens: set[str] = set(METHOD_CONSTANTS)
        strings = [data.get("run_id", ""), data.get("generated_at", ""), data.get("period", ""), *data.get("notes", [])]
        for f in data["facts"].values():
            self._value(f["value"])
            strings += [f["display_en"], f["display_tr"], str(f["value"])]
        for t in data["tables"].values():
            for row in t["rows"]:
                for v, u in zip(row, t["units"]):
                    self._value(v)
                    strings += [str(v), display(v, u, "en"), display(v, u, "tr")] if v is not None else []
        for s in strings:
            self.tokens |= _tokens(str(s))

    def _value(self, v):
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            self.values.append(float(v))

    def number_ok(self, x: float) -> bool:
        return any(math.isclose(x, v, rel_tol=1e-9, abs_tol=1e-9) for v in self.values)

    def text_bad_tokens(self, text: str) -> list[str]:
        return sorted(t for t in _tokens(text) if t not in self.tokens)


def verify_xlsx(path: Path, data: dict) -> list[str]:
    from openpyxl import load_workbook
    allowed, problems = Allowed(data), []
    wb = load_workbook(path)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                v = c.value
                if v is None:
                    continue
                if isinstance(c.value, str) and c.value.startswith("="):
                    problems.append(f"{ws.title}!{c.coordinate}: formül var (formülsüz snapshot olmalı)")
                elif isinstance(v, bool):
                    continue
                elif isinstance(v, (int, float)):
                    if not allowed.number_ok(float(v)):
                        problems.append(f"{ws.title}!{c.coordinate}: {v} facts.json'da yok")
                elif isinstance(v, str):
                    for t in allowed.text_bad_tokens(v):
                        problems.append(f"{ws.title}!{c.coordinate}: '{t}' (metin: {v[:60]!r})")
    return problems


def verify_texts(texts: list[tuple[str, str]], data: dict) -> list[str]:
    """(konum, metin) listesi için – pptx/docx (6c) aynı kuralı kullanır."""
    allowed = Allowed(data)
    return [f"{loc}: '{t}' (metin: {txt[:60]!r})" for loc, txt in texts for t in allowed.text_bad_tokens(txt)]
