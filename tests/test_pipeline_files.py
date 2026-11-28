"""Dosya ön kontrolleri (veritabanı gerektirmez)."""
from datetime import date

import pytest

from src.pipeline import files
from tests.conftest import make_rows


def test_parse_period_monthly_and_history():
    p = files.parse_period("applications_2026_02.csv")
    assert (p.start, p.end, p.label, p.is_history) == (date(2026, 2, 1), date(2026, 2, 28), "2026-02", False)
    h = files.parse_period("applications_history.csv")
    assert h.is_history and h.label == "history"


@pytest.mark.parametrize("name", ["applications_2026_13.csv", "apps_2026_01.csv", "applications_2026_1.csv",
                                  "applications_2026_01.txt"])
def test_bad_names_rejected(name):
    with pytest.raises(files.FileRejected) as e:
        files.parse_period(name)
    assert e.value.code == "BAD_FILE_NAME"


def _write(tmp_path, df, name="applications_2026_01.csv"):
    p = tmp_path / name
    df.to_csv(p, index=False)
    return p


def test_valid_file_passes(small_limits):
    p = _write(small_limits, make_rows(50, 1, "2026-01"))
    assert len(files.read_and_check(p, files.parse_period(p.name))) == 50


def test_empty_file(small_limits):
    p = small_limits / "applications_2026_01.csv"
    p.write_bytes(b"")
    with pytest.raises(files.FileRejected, match="EMPTY_FILE"):
        files.read_and_check(p, files.parse_period(p.name))


def test_header_mismatch(small_limits):
    df = make_rows(50, 1, "2026-01").rename(columns={"AMT_CREDIT": "AMT_KREDI"})
    p = _write(small_limits, df)
    with pytest.raises(files.FileRejected, match="HEADER_MISMATCH"):
        files.read_and_check(p, files.parse_period(p.name))


def test_column_order_mismatch(small_limits):
    df = make_rows(50, 1, "2026-01")
    cols = list(df.columns)
    cols[1], cols[2] = cols[2], cols[1]
    p = _write(small_limits, df[cols])
    with pytest.raises(files.FileRejected, match="column order"):
        files.read_and_check(p, files.parse_period(p.name))


def test_row_count_out_of_range(small_limits):
    p = _write(small_limits, make_rows(5, 1, "2026-01"))
    with pytest.raises(files.FileRejected, match="ROW_COUNT_OUT_OF_RANGE"):
        files.read_and_check(p, files.parse_period(p.name))


def test_wrong_month_inside_file(small_limits):
    p = _write(small_limits, make_rows(50, 1, "2026-02"), "applications_2026_01.csv")
    with pytest.raises(files.FileRejected, match="PERIOD_MISMATCH"):
        files.read_and_check(p, files.parse_period(p.name))
