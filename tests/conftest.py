"""Ortak test ayarları: testler HER ZAMAN CreditRiskDW_test'e bağlanır, gerçek DB'ye değil."""
import os

os.environ["CRA_DATABASE"] = "CreditRiskDW_test"
os.environ["CRA_TRIGGER"] = "pytest"
os.environ["CRA_MAIL_DISABLED"] = "1"     # testler asla gerçek mail göndermez

import json
from pathlib import Path

import pandas as pd
import pytest

from src.common import config

config.settings.cache_clear()
ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "config" / "schema_application.json").read_text(encoding="utf-8"))


def _value(col: str, typ: str) -> str:
    """Kurallara uyan örnek değer (sütun tipine göre)."""
    special = {"amt_income_total": "180000.0", "amt_credit": "500000.0", "amt_annuity": "25000.5",
               "amt_goods_price": "450000.0", "days_birth": "-12000", "days_employed": "-2000",
               "days_registration": "-3000.0", "name_contract_type": "Cash loans",
               "flag_own_car": "N", "flag_own_realty": "Y", "weekday_appr_process_start": "MONDAY",
               "cnt_fam_members": "2.0", "ext_source_2": "0.5"}
    if col in special:
        return special[col]
    if typ.startswith("VARCHAR"):
        return "Some value"
    if typ == "BIT":
        return "0"
    if typ in ("INT", "SMALLINT", "TINYINT"):
        return "1"
    return "0.25"


def make_rows(n: int, start_id: int, period: str) -> pd.DataFrame:
    """period 'YYYY-MM' içinde n geçerli satır."""
    row = {s["source"]: _value(s["column"], s["clean_type"]) for s in SPEC["columns"]}
    df = pd.DataFrame([row] * n)
    df["SK_ID_CURR"] = [str(start_id + i) for i in range(n)]
    df["TARGET"] = ["1" if i % 10 == 0 else "0" for i in range(n)]    # %10 temerrüt
    days = pd.Period(period, "M").days_in_month
    df.insert(0, "application_date", [f"{period}-{(i % days) + 1:02d}" for i in range(n)])
    return df[SPEC["file_columns"]]


@pytest.fixture
def small_limits(tmp_path):
    """Küçük test dosyaları için satır sınırları + geçici klasörler."""
    cfg = config.settings()
    saved_p, saved_paths = dict(cfg["pipeline"]), dict(cfg["paths"])
    cfg["pipeline"].update(monthly_min_rows=10, monthly_max_rows=5000)
    for k in ("pending", "inbox", "archive", "rejected"):
        cfg["paths"][k] = str(tmp_path / k)
    yield tmp_path
    cfg["pipeline"].clear(); cfg["pipeline"].update(saved_p)
    cfg["paths"].clear(); cfg["paths"].update(saved_paths)
