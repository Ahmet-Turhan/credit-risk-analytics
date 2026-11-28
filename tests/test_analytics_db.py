"""Analitik katman (009): boyutlar, sabit bantlar, fact mutabakatı – CreditRiskDW_test."""
import pandas as pd
import pytest

from src.common.config import settings
from src.pipeline.load import process_file
from tests.conftest import make_rows
from tests.test_pipeline_db import _count, _inbox_file, db  # noqa: F401  (db fixture)

HISTORY_MONTHS = pd.period_range("2024-12", "2025-11", freq="M").strftime("%Y-%m")
CTG_CASES = [(1.0, 1), (1.05, 2), (1.10, 2), (1.15, 3), (1.25, 4), (1.30, 5)]   # (oran, beklenen bant)


@pytest.fixture
def history_limits(small_limits):
    cfg = settings()["pipeline"]
    saved = (cfg["history_min_rows"], cfg["history_max_rows"])
    cfg["history_min_rows"], cfg["history_max_rows"] = 10, 5000
    yield
    cfg["history_min_rows"], cfg["history_max_rows"] = saved


def _history_df(n_per_month: int = 100) -> pd.DataFrame:
    df = pd.concat([make_rows(n_per_month, 1 + i * n_per_month, m) for i, m in enumerate(HISTORY_MONTHS)],
                   ignore_index=True)
    i = pd.Series(range(len(df)))
    credit = 200_000 + i * 997                                   # farklı kredi/gelir değerleri
    ratio = pd.Series([CTG_CASES[k % len(CTG_CASES)][0] for k in i])
    df["AMT_CREDIT"] = credit.map(lambda v: f"{v:.1f}")
    df["AMT_GOODS_PRICE"] = (credit / ratio).round(2).map(lambda v: f"{v:.2f}")
    df["AMT_ANNUITY"] = (10_000 + i * 13).map(lambda v: f"{v:.1f}")
    return df


def test_history_builds_bands_dims_and_fact(db, small_limits, history_limits):
    r = process_file(_inbox_file(small_limits, _history_df(), "applications_history.csv"))
    assert r.status == "SUCCESS", r.message

    # Bantlar: 2 oran × (Unknown + 10 dilim) + credit_to_goods (Unknown + 5 sabit)
    bands = dict(db.execute("SELECT ratio_name, COUNT(*) FROM analytics.ref_ratio_band GROUP BY ratio_name").fetchall())
    assert bands == {"credit_to_income": 11, "annuity_to_income": 11, "credit_to_goods": 6}

    # Fact = clean; temerrüt sayısı aynı
    assert _count(db, "SELECT COUNT(*) FROM analytics.fact_application") == 1200
    assert _count(db, "SELECT SUM(CAST(is_default AS INT)) FROM analytics.fact_application") == \
           _count(db, "SELECT SUM(CAST(target AS INT)) FROM clean.application")
    assert _count(db, "SELECT status FROM ops.dq_check_result WHERE run_id = ? AND check_name = "
                      "'reconciliation_clean_fact'", r.run_id) == "PASS"

    # Dilimler ~eşit (her biri 1200/10 = 120)
    sizes = [x[0] for x in db.execute("SELECT COUNT(*) FROM analytics.fact_application "
                                      "GROUP BY credit_to_income_band").fetchall()]
    assert len(sizes) == 10 and min(sizes) >= 100

    # Sabit kredi/mal fiyatı bantları: sağdan kapalı sınırlar (1,10 → bant 2, 1,25 → bant 4)
    got = dict(db.execute("SELECT credit_to_goods, MIN(credit_to_goods_band) FROM analytics.fact_application "
                          "GROUP BY credit_to_goods").fetchall())
    for ratio, band in CTG_CASES:
        assert [b for x, b in got.items() if abs(float(x) - ratio) < 1e-4] == [band], (ratio, got)

    # Boyutlar: yeni değer eklendi, fact'te Unknown olmayan anahtar
    assert _count(db, "SELECT COUNT(*) FROM analytics.fact_application WHERE contract_type_key = 0") == 0
    assert _count(db, "SELECT COUNT(*) FROM analytics.fact_application WHERE age_band_key = 0") == 0


def test_bands_stay_fixed_after_new_month(db, small_limits, history_limits):
    assert process_file(_inbox_file(small_limits, _history_df(), "applications_history.csv")).status == "SUCCESS"
    before = db.execute("SELECT ratio_name, band_no, lower_bound, created_at FROM analytics.ref_ratio_band "
                        "ORDER BY 1, 2").fetchall()
    month = make_rows(200, 900_000, "2025-12")
    month["AMT_CREDIT"] = "9999999.0"                               # çok farklı dağılım
    r = process_file(_inbox_file(small_limits, month, "applications_2025_12.csv"))
    assert r.status in ("SUCCESS", "WARNING"), r.message
    after = db.execute("SELECT ratio_name, band_no, lower_bound, created_at FROM analytics.ref_ratio_band "
                       "ORDER BY 1, 2").fetchall()
    assert [tuple(x) for x in before] == [tuple(x) for x in after]
    assert _count(db, "SELECT MIN(credit_to_income_band) FROM analytics.fact_application WHERE load_id = ?",
                  r.load_id) == 10                                   # en üst dilime düşer


def test_corrected_file_rebuilds_fact(db, small_limits):
    process_file(_inbox_file(small_limits, make_rows(50, 1, "2026-01")))
    r = process_file(_inbox_file(small_limits, make_rows(70, 1, "2026-01")))
    assert r.status == "SUCCESS", r.message
    assert _count(db, "SELECT COUNT(*) FROM analytics.fact_application") == 70


def test_anomaly_does_not_echo_into_later_months(db, small_limits):
    # 6 normal ay (%10) → sıçrama ayı (%40) → normal ay (%10): sadece sıçrama işaretlenir (D-029)
    months = ["2025-07", "2025-08", "2025-09", "2025-10", "2025-11", "2025-12", "2026-01", "2026-02"]
    for i, m in enumerate(months):
        df = make_rows(400, 10_000 * (i + 1), m)
        if m == "2026-01":
            df["TARGET"] = ["1" if k % 10 < 4 else "0" for k in range(400)]
        r = process_file(_inbox_file(small_limits, df, f"applications_{m.replace('-', '_')}.csv"))
        assert r.status in ("SUCCESS", "WARNING"), r.message
    flagged = [x[0] for x in db.execute("SELECT year_month FROM analytics.anomaly_monthly "
                                        "WHERE metric = 'default_rate' AND is_anomaly = 1").fetchall()]
    assert flagged == ["2026-01"]
    ref = _count(db, "SELECT ref_months FROM analytics.anomaly_monthly "
                     "WHERE metric = 'default_rate' AND year_month = '2026-02'")
    assert "2026-01" not in ref
    # DQ uyarısı da aynı tablodan: sıçrama ayı WARN, sonraki ay PASS
    dq = dict(db.execute("""SELECT l.period, d.status FROM ops.dq_check_result d
                            JOIN ops.etl_run_log l ON l.run_id = d.run_id
                            WHERE d.check_name = 'default_rate_zscore'""").fetchall())
    assert dq["2026-01"] == "WARN" and dq["2026-02"] == "PASS"
