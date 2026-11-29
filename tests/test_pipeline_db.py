"""End-to-end load scenarios – on CreditRiskDW_test (emptied before each test)."""
from decimal import Decimal

import pytest

from src.common.config import settings
from src.common.db import connect
from src.pipeline.load import process_file
from tests.conftest import make_rows

TABLES_IN_DELETE_ORDER = ["ops.dq_check_result", "ops.etl_run_log", "analytics.anomaly_monthly", "analytics.fact_application",
                          "analytics.ref_ratio_band",
                          "clean.application", "ops.quarantine_application", "raw.application", "ops.load_file"]


@pytest.fixture
def db(small_limits):
    name = settings()["database"]["database"]
    assert name.endswith("_test"), f"Tests only run on the test DB, connected to: {name}"
    conn = connect()
    cur = conn.cursor()
    for t in TABLES_IN_DELETE_ORDER:
        cur.execute(f"DELETE FROM {t}")
    yield cur
    conn.close()


def _inbox_file(tmp, df, name="applications_2026_01.csv"):
    p = tmp / "inbox"
    p.mkdir(exist_ok=True)
    df.to_csv(p / name, index=False)
    return p / name


def _count(cur, sql, *a):
    return cur.execute(sql, *a).fetchone()[0]


def test_good_file_loads(db, small_limits):
    r = process_file(_inbox_file(small_limits, make_rows(100, 1, "2026-01")))
    assert r.status == "SUCCESS", r.message
    assert (r.rows_clean, r.rows_quarantined) == (100, 0)
    assert _count(db, "SELECT COUNT(*) FROM clean.application WHERE load_id = ?", r.load_id) == 100
    assert _count(db, "SELECT status FROM ops.load_file WHERE load_id = ?", r.load_id) == "SUCCESS"
    assert _count(db, "SELECT default_rate_loaded FROM ops.etl_run_log WHERE run_id = ?", r.run_id) == Decimal("0.100000")
    assert _count(db, "SELECT COUNT(*) FROM ops.dq_check_result WHERE run_id = ? AND status = 'FAIL'", r.run_id) == 0
    assert (small_limits / "archive" / "2026" / "applications_2026_01.csv").exists()


def test_type_traps_convert(db, small_limits):
    df = make_rows(20, 1, "2026-01")
    df.loc[0, "EXT_SOURCE_2"] = "8.173616518884397e-08"   # scientific notation
    df.loc[0, "CNT_FAM_MEMBERS"] = "3.0"                  # count as "x.0"
    df.loc[0, "DAYS_REGISTRATION"] = "-1186.000000000001" # fractional days
    df.loc[0, "DAYS_EMPLOYED"] = "365243"                 # bilinmiyor
    df.loc[0, "CODE_GENDER"] = "XNA"
    r = process_file(_inbox_file(small_limits, df))
    assert r.status == "SUCCESS", r.message
    row = db.execute("""SELECT ext_source_2, cnt_fam_members, days_registration, days_employed,
                               is_employment_unknown, code_gender FROM clean.application WHERE sk_id_curr = 1""").fetchone()
    assert float(row[0]) == 0.0 and row[1] == 3 and row[2] == -1186
    assert row[3] is None and row[4] is True and row[5] == "Unknown"


def test_same_file_twice_skipped(db, small_limits):
    df = make_rows(50, 1, "2026-01")
    assert process_file(_inbox_file(small_limits, df)).status == "SUCCESS"
    r2 = process_file(_inbox_file(small_limits, df))
    assert r2.status == "SKIPPED"
    assert _count(db, "SELECT COUNT(*) FROM clean.application") == 50


def test_corrected_file_replaces_previous(db, small_limits):
    first = process_file(_inbox_file(small_limits, make_rows(50, 1, "2026-01")))
    fixed = make_rows(60, 1, "2026-01")          # same name, different content (10 more rows)
    second = process_file(_inbox_file(small_limits, fixed))
    assert second.status == "SUCCESS", second.message
    assert _count(db, "SELECT status FROM ops.load_file WHERE load_id = ?", first.load_id) == "ROLLED_BACK"
    assert _count(db, "SELECT COUNT(*) FROM clean.application") == 60
    assert _count(db, "SELECT COUNT(*) FROM raw.application WHERE load_id = ?", first.load_id) == 0


def test_bad_rows_quarantined_with_reasons(db, small_limits):
    df = make_rows(100, 1, "2026-01")
    df.loc[1, "TARGET"] = "2"                    # INVALID_TARGET
    df.loc[2, "AMT_CREDIT"] = "0"                # INVALID_AMOUNT
    df.loc[3, "AMT_ANNUITY"] = "abc"             # INVALID_TYPE
    df.loc[4, "SK_ID_CURR"] = df.loc[5, "SK_ID_CURR"]  # DUPLICATE_IN_FILE (ikincisi)
    r = process_file(_inbox_file(small_limits, df))
    assert r.status == "WARNING", r.message      # karantina > 0 → DQ WARN
    assert (r.rows_clean, r.rows_quarantined) == (96, 4)
    reasons = dict(db.execute("SELECT reason_code, COUNT(*) FROM ops.quarantine_application GROUP BY reason_code").fetchall())
    assert reasons == {"INVALID_TARGET": 1, "INVALID_AMOUNT": 1, "INVALID_TYPE": 1, "DUPLICATE_IN_FILE": 1}
    detail = _count(db, "SELECT reason_detail FROM ops.quarantine_application WHERE reason_code = 'INVALID_TYPE'")
    assert "amt_annuity" in detail
    assert _count(db, "SELECT COUNT(*) FROM ops.quarantine_application WHERE raw_row_json IS NULL") == 0


def test_too_many_bad_rows_fails_and_rolls_back(db, small_limits):
    df = make_rows(100, 1, "2026-01")
    df.loc[:9, "TARGET"] = "9"                   # %10 > %5
    r = process_file(_inbox_file(small_limits, df))
    assert r.status == "FAILED" and "Quarantine rate" in r.message
    assert _count(db, "SELECT COUNT(*) FROM raw.application") == 0
    assert _count(db, "SELECT COUNT(*) FROM clean.application") == 0
    assert _count(db, "SELECT status FROM ops.load_file WHERE load_id = ?", r.load_id) == "FAILED"
    assert _count(db, "SELECT failed_step FROM ops.etl_run_log WHERE run_id = ?", r.run_id) == "clean"
    assert (small_limits / "rejected" / "applications_2026_01.csv.reason.txt").exists()


@pytest.mark.parametrize("case", ["bad_name", "bad_header", "empty"])
def test_rejected_files_logged(db, small_limits, case):
    df = make_rows(50, 1, "2026-01")
    if case == "bad_name":
        p = _inbox_file(small_limits, df, "january.csv")
    elif case == "bad_header":
        p = _inbox_file(small_limits, df.drop(columns=["AMT_CREDIT"]))
    else:
        p = _inbox_file(small_limits, df)
        p.write_bytes(b"")
    r = process_file(p)
    assert r.status == "FAILED"
    assert _count(db, "SELECT status FROM ops.etl_run_log WHERE run_id = ?", r.run_id) == "FAILED"
    assert _count(db, "SELECT COUNT(*) FROM ops.load_file") == 0
    assert not p.exists() and (small_limits / "rejected" / p.name).exists()


def test_zscore_warns_on_shifted_month(db, small_limits):
    # 6-month reference (10% defaults) + a month with 30% defaults → |z| > 2 → WARNING
    for i, m in enumerate(["2025-07", "2025-08", "2025-09", "2025-10", "2025-11", "2025-12"]):
        r = process_file(_inbox_file(small_limits, make_rows(200, 10_000 * (i + 1), m),
                                     f"applications_{m.replace('-', '_')}.csv"))
        assert r.status == "SUCCESS", r.message
    df = make_rows(200, 900_000, "2026-01")
    df["TARGET"] = ["1" if i % 10 < 3 else "0" for i in range(200)]
    r = process_file(_inbox_file(small_limits, df))
    assert r.status == "WARNING" and "default_rate_zscore" in r.message
