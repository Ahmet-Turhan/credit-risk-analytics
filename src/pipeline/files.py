"""File-level steps: name pattern, period, hash, pre-check, moving. No database access (easy to test)."""
from __future__ import annotations

import calendar
import hashlib
import json
import re
import shutil
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from src.common.config import ROOT, settings

MONTHLY_RE = re.compile(r"^applications_(\d{4})_(\d{2})\.csv$")
HISTORY_NAME = "applications_history.csv"


class FileRejected(Exception):
    """File rejected before loading (reason code + description)."""
    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code, self.detail = code, detail


@dataclass(frozen=True)
class Period:
    start: date
    end: date
    label: str          # 'YYYY-MM' or 'history'
    is_history: bool


def parse_period(name: str) -> Period:
    """Period from the file name; FileRejected if the pattern does not match."""
    if name == HISTORY_NAME:
        s, e = settings()["pipeline"]["history_period"]
        return Period(date.fromisoformat(s), date.fromisoformat(e), "history", True)
    m = MONTHLY_RE.match(name)
    if not m or not 1 <= int(m.group(2)) <= 12:
        raise FileRejected("BAD_FILE_NAME", f"Expected: applications_YYYY_MM.csv or {HISTORY_NAME}")
    y, mo = int(m.group(1)), int(m.group(2))
    return Period(date(y, mo, 1), date(y, mo, calendar.monthrange(y, mo)[1]), f"{y}-{mo:02d}", False)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def expected_columns() -> list[str]:
    spec = json.loads((ROOT / "config" / "schema_application.json").read_text(encoding="utf-8"))
    return spec["file_columns"]


def read_and_check(path: Path, period: Period) -> pd.DataFrame:
    """Pre-check (load step 3). If it passes, returns the table read as text."""
    cfg = settings()["pipeline"]
    if path.stat().st_size == 0:
        raise FileRejected("EMPTY_FILE", "File is empty (0 bytes).")
    try:
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
    except pd.errors.EmptyDataError:
        raise FileRejected("EMPTY_FILE", "File has no header/rows.")
    except pd.errors.ParserError as e:
        raise FileRejected("PARSE_ERROR", str(e)[:300])

    expected = expected_columns()
    if list(df.columns) != expected:
        missing = [c for c in expected if c not in df.columns]
        extra = [c for c in df.columns if c not in expected]
        detail = f"missing={missing[:10]} extra={extra[:10]}" if (missing or extra) else "column order differs"
        raise FileRejected("HEADER_MISMATCH", detail)

    lo, hi = ((cfg["history_min_rows"], cfg["history_max_rows"]) if period.is_history
              else (cfg["monthly_min_rows"], cfg["monthly_max_rows"]))
    if not lo <= len(df) <= hi:
        raise FileRejected("ROW_COUNT_OUT_OF_RANGE", f"{len(df)} rows; expected {lo}–{hi}")

    d = pd.to_datetime(df["application_date"], format="%Y-%m-%d", errors="coerce")
    in_period = d.between(pd.Timestamp(period.start), pd.Timestamp(period.end)).mean()
    if in_period < cfg["min_period_date_share"]:
        raise FileRejected("PERIOD_MISMATCH",
                           f"{in_period:.1%} of dates are within {period.start}…{period.end} "
                           f"(at least {cfg['min_period_date_share']:.0%} required)")
    return df


def _free_target(folder: Path, name: str) -> Path:
    """Adds a timestamp if the name already exists (never overwrites)."""
    target = folder / name
    if target.exists():
        target = folder / f"{datetime.now():%Y%m%d_%H%M%S}_{name}"
    return target


def move_to_archive(path: Path, period: Period, archive_root: Path) -> Path:
    folder = archive_root / str(period.start.year)
    folder.mkdir(parents=True, exist_ok=True)
    return Path(shutil.move(str(path), _free_target(folder, path.name)))


def move_to_rejected(path: Path, rejected_root: Path, reason: str) -> Path:
    rejected_root.mkdir(parents=True, exist_ok=True)
    target = Path(shutil.move(str(path), _free_target(rejected_root, path.name)))
    target.with_name(target.name + ".reason.txt").write_text(reason, encoding="utf-8")
    return target
