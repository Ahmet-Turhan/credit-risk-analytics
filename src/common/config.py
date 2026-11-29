"""Reads settings from config/settings.toml. Contains no secrets."""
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
    # Overrides such as the test database
    if db := os.environ.get("CRA_DATABASE"):
        cfg["database"]["database"] = db
    # Credit-history source tables live in a separate, unbacked-up database (D-041)
    cfg["database"]["raw_database"] = cfg["database"]["database"] + "_raw"
    return cfg


def path(name: str) -> Path:
    """Absolute path of a folder under [paths] (created if missing)."""
    p = ROOT / settings()["paths"][name]
    p.mkdir(parents=True, exist_ok=True)
    return p
