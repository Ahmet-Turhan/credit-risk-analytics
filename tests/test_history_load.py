"""History load (v2 9.1): file scan, reconciliation and BULK INSERT → raw → clean on CreditRiskDW_test_raw.
Synthetic CSV files only (D-038). SQL Server reads them itself, so the temporary folder gets read access
for the service account (removed with the folder)."""
import subprocess

import pytest

from src.common.config import settings
from src.common.db import connect
from src.history.load import FileFacts, check_result, load_table, scan_file

BUREAU_HEADER = ("SK_ID_CURR,SK_ID_BUREAU,CREDIT_ACTIVE,CREDIT_CURRENCY,DAYS_CREDIT,CREDIT_DAY_OVERDUE,"
                 "DAYS_CREDIT_ENDDATE,DAYS_ENDDATE_FACT,AMT_CREDIT_MAX_OVERDUE,CNT_CREDIT_PROLONG,AMT_CREDIT_SUM,"
                 "AMT_CREDIT_SUM_DEBT,AMT_CREDIT_SUM_LIMIT,AMT_CREDIT_SUM_OVERDUE,CREDIT_TYPE,DAYS_CREDIT_UPDATE,AMT_ANNUITY")


def _raw_db_ready() -> bool:
    try:
        with connect(database=settings()["database"]["raw_database"]) as c:
            return c.cursor().execute("SELECT OBJECT_ID('clean.usp_load_bureau')").fetchone()[0] is not None
    except Exception:  # noqa: BLE001
        return False


needs_db = pytest.mark.skipif(not _raw_db_ready(), reason="CreditRiskDW_test_raw missing (run sql 023–024 on the test DB)")


@pytest.fixture
def bulk_dir(tmp_path):
    """Temporary folder that SQL Server's service account can read."""
    subprocess.run(["icacls", str(tmp_path), "/grant", r"NT Service\MSSQLSERVER:(OI)(CI)R"],
                   check=True, capture_output=True)
    return tmp_path


def _write(folder, name, lines, eol="\n"):
    (folder / f"{name}.csv").write_bytes((eol.join(lines) + eol).encode("utf-8"))


def _raw_query(sql):
    with connect(database=settings()["database"]["raw_database"]) as c:
        return c.cursor().execute(sql).fetchall()


def test_scan_file(tmp_path):
    p = tmp_path / "t.csv"
    p.write_bytes(b"A,B\r\n1,2\r\n3,4")                   # CRLF, no final line break
    f = scan_file(p)
    assert (f.rows, f.header, f.crlf, f.bytes) == (2, ["a", "b"], True, 13)


def test_check_result():
    facts = FileFacts(rows=10, bytes=0, sha256="", header=[], crlf=False)
    ok = {"rows_clean": 9, "rows_quarantined": 1, "conversion_failures": 0}
    assert check_result(facts, 10, ok, 0.2) is None
    assert "rows_raw" in check_result(facts, 9, ok, 0.2)
    assert "quarantine rate" in check_result(facts, 10, ok, 0.05)
    assert "typed" in check_result(facts, 10, ok | {"conversion_failures": 2}, 0.2)


@needs_db
def test_load_bureau(bulk_dir):
    _write(bulk_dir, "bureau", [
        BUREAU_HEADER,
        "100001,5000001,Closed,currency 1,-857,0,-492.0,-553.0,,0,112500.0,0.0,0.0,0.0,Consumer credit,-155,0.0",
        "100001,5000002,Active,currency 1,-100,0,365243,,1.5e3,0,8.17e-08,-4705600.32,-586406.115,0.0,"
        "\"Loan for business development\",5,",
        "100002,5000003,Active,currency 2,-10,0,31199,,,1,135000,,,0,Credit card,-1,",
        "abc,5000004,Active,currency 1,-1,0,,,,0,1,,,0,Microloan,-1,",   # invalid key → quarantine
    ] + [f"100003,{6000000 + i},Closed,currency 1,-5,0,,,,0,1,,,0,Microloan,-1," for i in range(20)],
        eol="\r\n")                                    # 20 filler rows: quarantine 1/24 < 5%
    r = load_table("bureau", source=bulk_dir, triggered_by="pytest")
    assert r.status == "SUCCESS", r.error
    assert r.counts == {"rows_file": 24, "rows_raw": 24, "rows_clean": 23, "rows_quarantined": 1, "conversion_failures": 0}
    rows = {x.sk_id_bureau: x for x in _raw_query("SELECT * FROM clean.bureau")}
    b = rows[5000002]
    assert b.days_credit_enddate is None                       # 365243 → NULL (D-035)
    assert float(b.amt_credit_max_overdue) == 1500.0           # scientific notation
    assert float(b.amt_credit_sum_debt) == -4705600.32 and float(b.amt_credit_sum_limit) == -586406.12
    assert b.days_credit_update == 5 and b.amt_annuity is None
    assert rows[5000001].days_credit_enddate == -492       # "-492.0" in the source
    assert rows[5000003].days_credit_enddate == 31199          # planned date stays (contract term)
    assert _raw_query("SELECT key_raw FROM ops.quarantine_history WHERE table_name = 'bureau'")[0][0] == "abc|5000004"
    with connect() as c:
        log = c.cursor().execute("SELECT TOP 1 status, rows_file, file_hash FROM ops.history_load "
                                 "WHERE table_name = 'bureau' ORDER BY history_load_id DESC").fetchone()
    assert log.status == "SUCCESS" and log.rows_file == 24 and len(log.file_hash) == 64


@needs_db
def test_load_bureau_balance_bad_status_fails(bulk_dir):
    _write(bulk_dir, "bureau_balance", ["SK_ID_BUREAU,MONTHS_BALANCE,STATUS",
                                        "5000001,0,C", "5000001,-1,0", "5000001,-2,X", "5000002,0,5"])
    assert load_table("bureau_balance", source=bulk_dir).status == "SUCCESS"
    _write(bulk_dir, "bureau_balance", ["SK_ID_BUREAU,MONTHS_BALANCE,STATUS", "5000001,0,Z"])
    r = load_table("bureau_balance", source=bulk_dir)
    assert r.status == "FAILED" and "typed" in r.error


@needs_db
def test_header_mismatch_and_malformed_row_fail(bulk_dir):
    _write(bulk_dir, "bureau_balance", ["SK_ID_BUREAU,STATUS,MONTHS_BALANCE", "5000001,C,0"])
    r = load_table("bureau_balance", source=bulk_dir)
    assert r.status == "FAILED" and "header mismatch" in r.error
    _write(bulk_dir, "bureau_balance", ["SK_ID_BUREAU,MONTHS_BALANCE,STATUS", "5000001,0,C", "5000001,-1,C,extra"])
    r = load_table("bureau_balance", source=bulk_dir)
    assert r.status == "FAILED"
