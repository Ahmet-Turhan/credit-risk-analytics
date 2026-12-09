"""Credit-history views (v2 9.4a, sql/032) on CreditRiskDW_test: band edges, 'No history' / 'Not built',
segment totals reconcile with the fact table. Synthetic feature rows only (D-038)."""
import pytest

from src.common.db import connect
from src.pipeline.load import process_file
from tests.test_analytics_db import _history_df, history_limits  # noqa: F401  (fixture)
from tests.test_pipeline_db import _inbox_file, db  # noqa: F401  (fixture)

FEATURE_TABLES = {"fact_customer_bureau": "has_bureau, has_bureau_balance",
                  "fact_customer_prev": "has_prev_application", "fact_customer_installments": "has_installments",
                  "fact_customer_pos": "has_pos", "fact_customer_card": "has_credit_card"}


def _ready() -> bool:
    try:
        with connect() as c:
            return c.cursor().execute("SELECT OBJECT_ID('ai.vw_history_segment_risk')").fetchone()[0] is not None
    except Exception:  # noqa: BLE001
        return False


pytestmark = pytest.mark.skipif(not _ready(), reason="run sql 025–032 on the test DB")


@pytest.fixture
def features(db, small_limits, history_limits):
    assert process_file(_inbox_file(small_limits, _history_df(), "applications_history.csv")).status == "SUCCESS"
    for t, cols in FEATURE_TABLES.items():                      # everyone: "No history"
        db.execute(f"TRUNCATE TABLE analytics.{t}")
        db.execute(f"INSERT INTO analytics.{t} (sk_id_curr, {cols}) "
                   f"SELECT sk_id_curr, {', '.join('0' for _ in cols.split(','))} FROM analytics.fact_application")
    # band edges are right-closed: 5% → '0-5%', 20% → '5-20%', 21% → '>20%'
    for cid, paid, late in [(1, 20, 1), (2, 10, 2), (3, 100, 21), (4, 5, 0), (5, 0, 0)]:
        db.execute("UPDATE analytics.fact_customer_installments SET has_installments = 1, inst_count = ?, "
                   "inst_paid_count = ?, inst_late_count = ?, inst_underpaid_count = 0, inst_max_days_late = ? "
                   "WHERE sk_id_curr = ?", max(paid, 1), paid, late, 30 if late else 0, cid)
    db.execute("UPDATE analytics.fact_customer_bureau SET has_bureau = 1, has_bureau_balance = 0, bureau_credit_count = 2, "
               "bureau_active_count = 2, bureau_overdue_now_count = 1, bureau_months_known = 0, bureau_months_dpd = 0 "
               "WHERE sk_id_curr = 1")
    db.execute("UPDATE analytics.fact_customer_card SET has_credit_card = 1, cc_card_count = 1, cc_months = 2, "
               "cc_dpd_months = 0, cc_max_dpd = 0, cc_balance_sum = 0, cc_limit_sum = 0 WHERE sk_id_curr = 1")
    db.execute("DELETE FROM analytics.fact_customer_pos WHERE sk_id_curr = 6")      # build not run for this one
    yield db


def test_bands(features):
    rows = {r[0]: tuple(r[1:]) for r in features.execute(
        "SELECT sk_id_curr, inst_late_share_band, bureau_active_band, bureau_worst_status_band, bureau_overdue_now_band, "
        "cc_utilisation_band, pos_max_dpd_band, history_source_count "
        "FROM analytics.vw_pbi_customer_history WHERE sk_id_curr <= 7")}
    assert rows[1] == ("0-5%", "2", "No monthly status", "Yes", "No limit", "No history", 3)
    assert [rows[i][0] for i in (2, 3, 4, 5, 7)] == ["5-20%", ">20%", "0%", "No paid instalments", "No history"]
    assert rows[6][5] == "Not built" and rows[7][1] == "No history"


def test_segment_totals_and_ai_views(features):
    # every dimension covers every application exactly once
    totals = features.execute("SELECT dimension, SUM(applications), SUM(defaults) FROM ai.vw_history_segment_risk "
                              "GROUP BY dimension").fetchall()
    assert len(totals) == 14
    fact = features.execute("SELECT COUNT(*), SUM(CAST(is_default AS INT)) FROM analytics.fact_application").fetchone()
    assert all((t[1], t[2]) == tuple(fact) for t in totals)
    # small groups flagged, never ranked; no threshold possible with 1,200 rows spread over bands
    small = features.execute("SELECT COUNT(*) FROM ai.vw_history_segment_risk "
                             "WHERE is_small_sample = 'Yes' AND risk_rank IS NOT NULL").fetchone()[0]
    assert small == 0
    thr = features.execute("SELECT COUNT(*), SUM(IIF(has_threshold = 'Yes', 1, 0)) FROM ai.vw_history_threshold").fetchone()
    assert tuple(thr) == (13, 0)
