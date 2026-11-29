"""History profile: column statistics and key coverage on a small synthetic CSV (no Kaggle data)."""
import pandas as pd

from src.history.profile import coverage, profile_table


def test_profile_table_stats(tmp_path):
    path = tmp_path / "t.csv"
    path.write_text("SK_ID_CURR,DAYS_CREDIT,AMT,STATUS\n"
                    "1,-10,1.5,Active\n"
                    "2,5,8.17e-08,XNA\n"
                    "3,365243,,Closed\n", encoding="utf-8", newline="\n")
    rows, keys, info = profile_table(path, chunk=2)          # chunk=2 → statistics must add up over chunks
    s = {r["column"]: r for r in rows}
    assert s["sk_id_curr"]["kind"] == "integer" and s["sk_id_curr"]["rows"] == 3
    assert s["days_credit"]["days_positive"] == 1             # 5 counts, the 365243 placeholder does not
    assert s["days_credit"]["sentinel_365243"] == 1
    assert s["amt"]["kind"] == "decimal" and s["amt"]["scientific"] == 1 and s["amt"]["empty"] == 1
    assert s["status"]["kind"] == "text" and s["status"]["xna_xap"] == 1
    assert s["status"]["distinct_text"] == "Active|Closed|XNA"
    assert list(keys["sk_id_curr"]) == [1, 2, 3] and not info["crlf"]


def test_coverage():
    c = coverage(pd.Series([1, 1, 2, 9]), pd.Series([1, 2, 3]))
    assert c == {"rows": 4, "rows_matched": 3, "distinct": 3, "distinct_matched": 2}
