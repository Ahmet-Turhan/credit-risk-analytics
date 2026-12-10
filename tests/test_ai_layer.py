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


def test_whatif_prev_refusals_rule(db, small_limits):
    """v2 (sql/034): reject if refusals in the last 2 years > limit; no earlier application → not applicable."""
    _load_month(small_limits)                              # ids 1..100; 1..30 defaults
    db.execute("TRUNCATE TABLE analytics.fact_customer_prev")
    db.execute("INSERT INTO analytics.fact_customer_prev (sk_id_curr, has_prev_application, prev_count, "
               "prev_refused_count_2y) SELECT sk_id_curr, 1, 3, CASE WHEN sk_id_curr <= 20 THEN 3 "
               "WHEN sk_id_curr <= 40 THEN 1 ELSE 0 END FROM analytics.fact_application WHERE sk_id_curr <= 90")
    db.execute("INSERT INTO analytics.fact_customer_prev (sk_id_curr, has_prev_application) "
               "SELECT sk_id_curr, 0 FROM analytics.fact_application WHERE sk_id_curr > 90")
    row = db.execute("EXEC ai.usp_whatif_policy @max_prev_refusals_2y = 2").fetchone()
    r = dict(zip([c[0] for c in db.description], row))
    assert (r["rejected"], r["defaults_avoided"], r["rule_not_applicable"]) == (20, 20, 10)
    assert r["rejected_non_defaults"] == 0                 # all 20 rejected defaulted
    row = db.execute("EXEC ai.usp_whatif_policy @max_prev_refusals_2y = 0").fetchone()
    r = dict(zip([c[0] for c in db.description], row))
    assert (r["rejected"], r["defaults_avoided"], r["rejected_non_defaults"]) == (40, 30, 10)
    # combined with the v1 rule: rejected by either (1..30 by credit/goods, 1..20 by refusals)
    row = db.execute("EXEC ai.usp_whatif_policy @max_credit_to_goods = 1.25, @max_prev_refusals_2y = 0").fetchone()
    r = dict(zip([c[0] for c in db.description], row))
    assert r["rejected"] == 40
    with pytest.raises(pyodbc.Error, match="0 or more"):
        db.execute("EXEC ai.usp_whatif_policy @max_prev_refusals_2y = -1").fetchall()
    grid = db.execute("SELECT limit_label, rejected FROM analytics.vw_pbi_whatif_refusal_grid "
                      "ORDER BY max_prev_refusals_2y").fetchall()
    assert [tuple(g) for g in grid] == [("0", 40), ("1", 20), ("2", 20), ("3", 0), ("4", 0), ("5", 0)]
