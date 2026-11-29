"""Simulation tests: unit tests on synthetic data + reconciliation of the real output (if present)."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.simulation import build_months as bm

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def synthetic() -> pd.DataFrame:
    # 24,000-row fake source: 10% revolving loans, 15% high credit/goods price
    rng = np.random.default_rng(0)
    n = 24_000
    goods = rng.uniform(100_000, 500_000, n).round(1)
    ratio = np.where(rng.random(n) < 0.15, 1.4, 1.1)
    return pd.DataFrame({
        "SK_ID_CURR": np.arange(100_000, 100_000 + n).astype(str),
        "NAME_CONTRACT_TYPE": np.where(rng.random(n) < 0.10, "Revolving loans", "Cash loans"),
        "AMT_CREDIT": (goods * ratio).round(1).astype(str),
        "AMT_GOODS_PRICE": goods.astype(str),
        "WEEKDAY_APPR_PROCESS_START": rng.choice(bm.WEEKDAYS, n),
    })


def test_deterministic(synthetic):
    assert bm.assign_dates(synthetic).equals(bm.assign_dates(synthetic))


def test_dates_in_range_and_weekday_matches(synthetic):
    d = bm.assign_dates(synthetic)
    assert d.notna().all()
    assert d.min() >= pd.Timestamp("2024-12-01") and d.max() <= pd.Timestamp("2026-11-30")
    assert (d.dt.day_name().str.upper() == synthetic["WEEKDAY_APPR_PROCESS_START"]).all()


def test_anomaly_months_shift(synthetic):
    d = bm.assign_dates(synthetic)
    period = d.dt.strftime("%Y-%m")
    f = bm.anomaly_flags(synthetic)
    rev_share = f["is_revolving"].groupby(period).mean()
    ctg_share = f["is_high_ctg"].groupby(period).mean()
    others = [m for m in rev_share.index if m not in ("2026-03", "2026-08")]
    # In the anomaly month the share is clearly above the highest of the other months
    assert rev_share["2026-03"] > rev_share[others].max() * 1.4
    assert ctg_share["2026-08"] > ctg_share[others].max() * 1.6


def test_bad_weekday_rejected(synthetic):
    bad = synthetic.head(10).copy()
    bad.loc[bad.index[0], "WEEKDAY_APPR_PROCESS_START"] = "FUNDAY"
    with pytest.raises(ValueError):
        bm.assign_dates(bad)


@pytest.mark.skipif(not (ROOT / "data/pending/manifest.json").exists(), reason="no simulation output")
def test_real_output_reconciles():
    m = json.loads((ROOT / "data/pending/manifest.json").read_text(encoding="utf-8"))
    assert sum(f["rows"] for f in m["files"]) == m["source_rows"]
    assert len(m["files"]) == 13
    monthly = [f for f in m["files"] if f["file"] != "applications_history.csv"]
    assert all(5_000 <= f["rows"] <= 25_000 for f in monthly)   # D-010 file size range
    # Files move pending → inbox → archive/YYYY over time; wherever they are, the content must be unchanged
    for f in m["files"]:
        found = [p for p in [ROOT / "data/pending" / f["file"], ROOT / "data/inbox" / f["file"],
                             *(ROOT / "data/archive").glob(f"*/{f['file']}")] if p.exists()]
        assert found, f"{f['file']} not found in pending/inbox/archive"
        assert bm._sha256(found[0]) == f["sha256"]
