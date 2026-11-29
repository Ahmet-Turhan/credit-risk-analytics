"""AI layer (013–015): what-if calculation and claude_reader permissions – CreditRiskDW_test."""
import pyodbc
import pytest

from src.common.secrets import has_secret
from src.pipeline.load import process_file
from tests.conftest import make_rows
from tests.test_pipeline_db import _count, _inbox_file, db  # noqa: F401  (db fixture)

needs_reader = pytest.mark.skipif(not has_secret("claude_reader"), reason="no claude_reader password")


def _load_month(small_limits, n=100):
    df = make_rows(n, 1, "2026-01")
    # 30 rows with credit/goods price 1.40 (all defaults), 70 rows with 1.00 (no defaults)
    df.loc[:29, "AMT_GOODS_PRICE"] = "357142.86"     # 500000 / 357142.86 ≈ 1,40
    df.loc[:29, "TARGET"] = "1"
    df.loc[30:, "TARGET"] = "0"
    df.loc[30:, "AMT_GOODS_PRICE"] = "500000.0"
    r = process_file(_inbox_file(small_limits, df))
    assert r.status in ("SUCCESS", "WARNING"), r.message


def test_whatif_policy_math(db, small_limits):
    _load_month(small_limits)
    row = db.execute("EXEC ai.usp_whatif_policy @max_credit_to_goods = 1.25").fetchone()
    cols = [c[0] for c in db.description]
    r = dict(zip(cols, row))
    assert (r["applications"], r["approved"], r["rejected"]) == (100, 70, 30)
    assert float(r["approval_rate"]) == 0.7
    assert float(r["approved_default_rate"]) == 0.0 and float(r["rejected_default_rate"]) == 1.0
    assert r["defaults_avoided"] == 30 and float(r["share_of_defaults_avoided"]) == 1.0


def test_whatif_requires_a_limit(db):
    with pytest.raises(pyodbc.Error, match="at least one limit"):
        db.execute("EXEC ai.usp_whatif_policy").fetchall()


def test_ai_views_small(db, small_limits):
    _load_month(small_limits)
    for v in ("vw_kpi_overall", "vw_kpi_monthly", "vw_segment_risk", "vw_ratio_bands", "vw_product_compare",
              "vw_anomaly_monthly", "vw_etl_status", "vw_dq_summary"):
        assert _count(db, f"SELECT COUNT(*) FROM ai.{v}") <= 200, v
    assert _count(db, "SELECT applications FROM ai.vw_kpi_overall") == 100


@needs_reader
def test_claude_reader_only_reads_ai(db, small_limits):
    from tools.query import connect_reader
    _load_month(small_limits)
    with connect_reader() as conn:
        cur = conn.cursor()
        assert cur.execute("SELECT applications FROM ai.vw_kpi_overall").fetchone()[0] == 100
        for sql in ("SELECT TOP 1 * FROM clean.application", "SELECT TOP 1 * FROM analytics.fact_application",
                    "SELECT TOP 1 * FROM raw.application", "DELETE FROM ops.etl_run_log",
                    "EXEC analytics.usp_build_anomaly_monthly"):
            with pytest.raises(pyodbc.Error, match="permission was denied|denied"):
                cur.execute(sql)
