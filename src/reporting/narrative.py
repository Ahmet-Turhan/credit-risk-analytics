"""Anlatı metni (D-014 adım 2–3): Claude narrative.json'u {fact_id} yer tutucularıyla yazar, sayı yazmaz.
Bu modül yer tutucuları facts.json gösterimiyle doldurur. Elle yazılmış sayı (yöntem sabitleri hariç) → hata.

narrative.json biçimi:
{"run_id": "...", "lang": "en",
 "sections": {"summary": ["... {kpi.default_rate} ..."], "kpi": [...], "segments": [...], "thresholds": [...],
              "products": [...], "anomalies": [...], "whatif": [...], "recommendations": [...]},
 "hypotheses": {"anomalies": ["..."], "thresholds": ["..."]}}   # emin olunmayan yorumlar, bölüm bazında;
                                                                  # çıktıda "Hypothesis" etiketiyle basılır
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .verify import METHOD_CONSTANTS, TOKEN, _norm

PLACEHOLDER = re.compile(r"\{([a-z0-9_.]+)\}")
SECTIONS = ("summary", "kpi", "segments", "thresholds", "products", "anomalies", "whatif", "recommendations")


class NarrativeError(Exception):
    pass


def lint(text: str) -> list[str]:
    """Yer tutucu dışında kalan elle yazılmış sayılar (yöntem sabitleri hariç)."""
    bare = PLACEHOLDER.sub("", text)
    return sorted({_norm(t) for t in TOKEN.findall(bare)} - METHOD_CONSTANTS)


def fill(text: str, facts: dict, lang: str) -> str:
    def sub(m):
        fid = m.group(1)
        if fid not in facts:
            raise NarrativeError(f"Bilinmeyen olgu: {{{fid}}}")
        return facts[fid][f"display_{lang}"]
    return PLACEHOLDER.sub(sub, text)


def load(run_dir: Path, lang: str, facts: dict) -> dict:
    path = run_dir / ("narrative.json" if lang == "en" else f"narrative_{lang}.json")
    if not path.exists():
        raise NarrativeError(f"{path.name} yok: Claude önce anlatıyı yazmalı (/monthly-review).")
    n = json.loads(path.read_text(encoding="utf-8"))
    problems = []
    texts = [(f"{s}[{i}]", t) for s in SECTIONS for i, t in enumerate(n["sections"].get(s, []))]
    hyp = n.get("hypotheses", {})
    hyp = {"anomalies": hyp} if isinstance(hyp, list) else hyp
    texts += [(f"hypotheses.{s}[{i}]", t) for s, ts in hyp.items() for i, t in enumerate(ts)]
    for loc, t in texts:
        if bad := lint(t):
            problems.append(f"{loc}: elle yazılmış sayı {bad} → {{fact_id}} kullanın")
    if problems:
        raise NarrativeError("Anlatıda sayı var:\n  " + "\n  ".join(problems))
    out = {s: [fill(t, facts, lang) for t in n["sections"].get(s, [])] for s in SECTIONS}
    out["hypotheses"] = {s: [fill(t, facts, lang) for t in ts] for s, ts in hyp.items()}
    return out
