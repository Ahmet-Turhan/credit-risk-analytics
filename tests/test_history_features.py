"""Customer bureau features (v2 9.1b, sql/025) on CreditRiskDW_test + CreditRiskDW_test_raw.
Synthetic rows only (D-038): the fact table comes from a generated history file (ids 1..1200),
bureau rows are inserted directly into the clean tables of the test history database."""
import pytest

from src.common.config import settings
from src.common.db import connect
from src.history.features import build
from src.pipeline.load import process_file
from tests.test_analytics_db import _history_df, history_limits  # noqa: F401  (fixture)
from tests.test_pipeline_db import _inbox_file, db  # noqa: F401  (fixture)


def _ready() -> bool:
    try:
        with connect() as c:
            return c.cursor().execute("SELECT OBJECT_ID('analytics.usp_build_customer_bureau')").fetchone()[0] is not None
    except Exception:  # noqa: BLE001
        return False


pytestmark = pytest.mark.skipif(not _ready(), reason="run sql 023–025 on the test DB")

# sk_id_curr, sk_id_bureau, credit_active, credit_day_overdue, amt_credit_max_overdue, amt_credit_sum_debt, days_credit_update
BUREAU = [
    (1, 101, "Active", 5, 300, 1000, -10),
    (1, 102, "Closed", 0, None, -50, -200),
    (2, 201, "Active", 0, None, -100, 5),       # updated after the application → excluded (D-035)
    (2, 202, "Closed", 0, None, None, None),     # usable, no monthly status
    (999999, 901, "Active", 0, None, 10, -1),    # not an applicant → no feature row
]
BALANCE = [(101, 0, "0"), (101, -1, "1"), (101, -2, "X"), (101, -3, "C"),
           (102, -5, "0"), (102, -6, "3"),
           (201, 0, "5"),                        # belongs to the excluded credit
           (9999999, 0, "2")]                    # orphan: no bureau parent


@pytest.fixture
def bureau_rows():
    with connect(database=settings()["database"]["raw_database"]) as c:
        cur = c.cursor()
        cur.execute("TRUNCATE TABLE clean.bureau; TRUNCATE TABLE clean.bureau_balance;")
        cur.executemany("INSERT INTO clean.bureau (sk_id_curr, sk_id_bureau, credit_active, credit_day_overdue, "
                        "amt_credit_max_overdue, amt_credit_sum_debt, days_credit_update) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        BUREAU)
        cur.executemany("INSERT INTO clean.bureau_balance (sk_id_bureau, months_balance, status) VALUES (?, ?, ?)",
                        BALANCE)
    yield
    with connect(database=settings()["database"]["raw_database"]) as c:
        c.cursor().execute("TRUNCATE TABLE clean.bureau; TRUNCATE TABLE clean.bureau_balance;")


def test_build_customer_bureau(db, small_limits, history_limits, bureau_rows):
    assert process_file(_inbox_file(small_limits, _history_df(), "applications_history.csv")).status == "SUCCESS"
    r = build("bureau", triggered_by="pytest")
    assert r.status == "SUCCESS", r.error
    assert r.counts == {"rows_customers": 1200, "rows_with_history": 2, "source_rows_used": 3,
                        "child_rows_used": 6, "excluded_future_rows": 1, "orphan_child_rows": 1}

    cols = ("has_bureau, has_bureau_balance, bureau_credit_count, bureau_active_count, bureau_closed_count, "
            "bureau_active_debt, bureau_overdue_now_count, bureau_max_overdue_amt, bureau_worst_status, "
            "bureau_months_known, bureau_months_dpd")
    rows = {x[0]: tuple(x[1:]) for x in db.execute(
        f"SELECT sk_id_curr, {cols} FROM analytics.fact_customer_bureau WHERE sk_id_curr IN (1, 2, 3, 999999)")}
    # 1: two credits; negative debt of the closed credit ignored; worst bucket 3; known months 0,1,0,3
    assert rows[1] == (True, True, 2, 1, 1, 1000, 1, 300, 3, 4, 2)
    # 2: only the closed credit is usable; status 5 of the excluded credit does not leak in
    assert rows[2] == (True, False, 1, 0, 1, 0, 0, None, None, 0, 0)
    # 3: no bureau record → "No history", NULL features (not zeros)
    assert rows[3] == (False, False) + (None,) * 9
    assert 999999 not in rows

    log = db.execute("SELECT TOP 1 status, rows_customers, excluded_future_rows FROM ops.feature_build "
                     "WHERE feature_set = 'bureau' ORDER BY feature_build_id DESC").fetchone()
    assert tuple(log) == ("SUCCESS", 1200, 1)

    # Re-run gives the same table (TRUNCATE + INSERT, re-runnable)
    assert build("bureau").counts == r.counts


# --- previous applications (sql/027) ---
# sk_id_prev, sk_id_curr, name_contract_status, days_decision, flag_last_appl_per_contract, amt_credit
PREV = [
    (11, 1, "Approved", -100, "Y", 5000),
    (12, 1, "Refused", -800, "Y", 9000),        # older than 2 years
    (13, 1, "Refused", -50, "Y", 1000),
    (14, 1, "Refused", -40, "N", 1000),         # superseded application for the same contract → excluded (D-043)
    (21, 2, "Canceled", -3000, "Y", None),
    (22, 2, "Unused offer", -20, "Y", 700),
    (91, 999999, "Approved", -1, "Y", 10),      # not an applicant
]


@pytest.fixture
def prev_rows():
    with connect(database=settings()["database"]["raw_database"]) as c:
        cur = c.cursor()
        cur.execute("TRUNCATE TABLE clean.previous_application;")
        cur.executemany("INSERT INTO clean.previous_application (sk_id_prev, sk_id_curr, name_contract_status, "
                        "days_decision, flag_last_appl_per_contract, amt_credit) VALUES (?, ?, ?, ?, ?, ?)", PREV)
    yield
    with connect(database=settings()["database"]["raw_database"]) as c:
        c.cursor().execute("TRUNCATE TABLE clean.previous_application;")


def test_build_customer_prev(db, small_limits, history_limits, prev_rows):
    assert process_file(_inbox_file(small_limits, _history_df(), "applications_history.csv")).status == "SUCCESS"
    r = build("previous_application", triggered_by="pytest")
    assert r.status == "SUCCESS", r.error
    assert r.counts == {"rows_customers": 1200, "rows_with_history": 2, "source_rows_used": 5,
                        "excluded_future_rows": 0, "excluded_rule_rows": 1}
    cols = ("has_prev_application, prev_count, prev_approved_count, prev_refused_count, prev_canceled_count, "
            "prev_unused_count, prev_refused_count_2y, prev_count_2y, prev_days_since_last, prev_approved_credit_sum")
    rows = {x[0]: tuple(x[1:]) for x in db.execute(
        f"SELECT sk_id_curr, {cols} FROM analytics.fact_customer_prev WHERE sk_id_curr IN (1, 2, 3, 999999)")}
    assert rows[1] == (True, 3, 1, 2, 0, 0, 1, 2, 50, 5000)
    assert rows[2] == (True, 2, 0, 0, 1, 1, 0, 1, 20, 0)
    assert rows[3] == (False,) + (None,) * 9
    assert 999999 not in rows
    log = db.execute("SELECT TOP 1 status, excluded_rule_rows FROM ops.feature_build "
                     "WHERE feature_set = 'previous_application' ORDER BY feature_build_id DESC").fetchone()
    assert tuple(log) == ("SUCCESS", 1)
