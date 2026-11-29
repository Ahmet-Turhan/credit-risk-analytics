"""History load (v2 9.1): file scan, reconciliation and BULK INSERT → raw → clean on CreditRiskDW_test_raw.
Synthetic CSV files only (D-038). SQL Server reads them itself, so the temporary folder gets read access
for the service account (removed with the folder)."""
import subprocess

import pytest

from src.common.config import settings
from src.common.db import connect
from src.history.load import FileFacts, check_result, load_table, scan_file
from tools.gen_history_sql import ROOT, SPEC, script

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


# --- previous_application (generated sql/026) ---
PREV_COLUMNS = [c for c, _ in SPEC["previous_application"]["columns"]]


def _prev_line(**values) -> str:
    row = {c: "" for c in PREV_COLUMNS} | {"name_contract_status": "Approved", "flag_last_appl_per_contract": "Y",
                                            "days_decision": "-10", "name_seller_industry": "\"Clothing, other\""}
    row |= {k: str(v) for k, v in values.items()}
    return ",".join(row[c] for c in PREV_COLUMNS)


def test_generated_script_is_current():
    for table, spec in SPEC.items():
        on_disk = (ROOT / "sql" / spec["script"]).read_bytes().replace(b"\r\n", b"\n").decode("utf-8")
        assert on_disk == script(table, spec), f"run tools/gen_history_sql.py ({spec['script']})"


@needs_db
def test_load_previous_application(bulk_dir):
    _write(bulk_dir, "previous_application", [
        ",".join(c.upper() for c in PREV_COLUMNS),
        _prev_line(sk_id_prev=1, sk_id_curr=365243, cnt_payment="12.0", days_first_drawing="365243.0",
                   days_last_due_1st_version="300.0", rate_down_payment="-1.4978763414307847e-05",
                   amt_annuity="1730.435", hour_appr_process_start=15),
        _prev_line(sk_id_prev=2, sk_id_curr=100001, days_decision="-73.0"),
        _prev_line(sk_id_prev="", sk_id_curr=100001),                       # missing key → quarantine
    ] + [_prev_line(sk_id_prev=10 + i, sk_id_curr=100002) for i in range(20)])
    r = load_table("previous_application", source=bulk_dir, triggered_by="pytest")
    assert r.status == "SUCCESS", r.error
    assert (r.counts["rows_clean"], r.counts["rows_quarantined"]) == (22, 1)
    rows = {x.sk_id_prev: x for x in _raw_query("SELECT * FROM clean.previous_application")}
    a = rows[1]
    assert a.sk_id_curr == 365243                              # an id, not the placeholder
    assert a.cnt_payment == 12 and a.days_first_drawing is None and a.days_last_due_1st_version == 300
    assert float(a.rate_down_payment) == -0.00001498 and float(a.amt_annuity) == 1730.44
    assert rows[2].days_decision == -73 and rows[2].name_seller_industry == "Clothing, other"

    _write(bulk_dir, "previous_application", [",".join(c.upper() for c in PREV_COLUMNS),
                                              _prev_line(sk_id_prev=1, sk_id_curr=1, cnt_payment="12.5")])
    r = load_table("previous_application", source=bulk_dir)
    assert r.status == "FAILED" and "typed" in r.error         # 12.5 is not a whole number


@needs_db
def test_load_pos_cash_balance_mixed_case_name(bulk_dir):
    """File name keeps the Kaggle spelling (POS_CASH_balance.csv); SQL objects are lower case."""
    _write(bulk_dir, "POS_CASH_balance", ["SK_ID_PREV,SK_ID_CURR,MONTHS_BALANCE,CNT_INSTALMENT,CNT_INSTALMENT_FUTURE,"
                                          "NAME_CONTRACT_STATUS,SK_DPD,SK_DPD_DEF",
                                          "1803195,182943,-31,48.0,45.0,Active,0,0",
                                          "1715348,367990,-33,36.0,35.0,Active,5,0",
                                          "1715348,367990,-34,,,Signed,0,0"])
    r = load_table("POS_CASH_balance", source=bulk_dir, triggered_by="pytest")
    assert r.status == "SUCCESS", r.error
    assert r.counts["rows_clean"] == 3
    rows = _raw_query("SELECT cnt_instalment, sk_dpd FROM clean.pos_cash_balance ORDER BY months_balance DESC")
    assert [tuple(x) for x in rows] == [(48, 0), (36, 5), (None, 0)]
