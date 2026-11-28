"""Ayarları config/settings.toml'dan okur. Şifre içermez."""
from __future__ import annotations

import os
import tomllib
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@lru_cache(maxsize=1)
def settings() -> dict:
    with (ROOT / "config" / "settings.toml").open("rb") as f:
        cfg = tomllib.load(f)
    # Test veritabanı gibi geçersiz kılmalar
    if db := os.environ.get("CRA_DATABASE"):
        cfg["database"]["database"] = db
    return cfg


def path(name: str) -> Path:
    """[paths] altındaki klasörün mutlak yolu (yoksa oluşturur)."""
    p = ROOT / settings()["paths"][name]
    p.mkdir(parents=True, exist_ok=True)
    return p
