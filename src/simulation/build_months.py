"""Simülasyon: kaynak başvurulara 24 aylık başvuru tarihi atar ve aylık dosyalar üretir (D-008, D-024).

- Yeni satır uydurulmaz, hiçbir değer değiştirilmez; sadece `application_date` eklenir.
- Tarih, başvurunun gerçek haftanın günüyle (WEEKDAY_APPR_PROCESS_START) uyumlu seçilir.
- Yerleştirilmiş anomaliler: belirli satır gruplarının o aya düşme olasılığı artırılır (ağırlık).
Çıktı: data/pending/applications_history.csv (ilk 12 ay) + applications_YYYY_MM.csv (sonraki 12 ay)
       + data/pending/manifest.json
Kullanım: .venv\\Scripts\\python.exe -m src.simulation build [--force]
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data" / "source" / "application_train.csv"
PENDING = ROOT / "data" / "pending"

SEED = 42
MONTHS = pd.period_range("2024-12", "2026-11", freq="M")
HISTORY_MONTHS = 12

# Yerleştirilmiş anomaliler: (ay, satır seçici adı, ağırlık çarpanı)
REVOLVING_BOOST = ("2026-03", 2.0)   # döner kredilerin o aya düşme ağırlığı ×2
HIGH_CTG_BOOST = ("2026-08", 3.0)    # kredi/mal fiyatı > 1,25 olanların ağırlığı ×3
HIGH_CTG_LIMIT = 1.25                # kredi, mal fiyatını %25'ten fazla aşıyor

WEEKDAYS = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]


def anomaly_flags(df: pd.DataFrame) -> pd.DataFrame:
    """Anomali gruplarını işaretler (df: metin sütunlu kaynak)."""
    credit = pd.to_numeric(df["AMT_CREDIT"], errors="coerce")
    goods = pd.to_numeric(df["AMT_GOODS_PRICE"], errors="coerce")
    return pd.DataFrame({
        "is_revolving": df["NAME_CONTRACT_TYPE"].eq("Revolving loans").to_numpy(),
        "is_high_ctg": (credit / goods > HIGH_CTG_LIMIT).fillna(False).to_numpy(),
    }, index=df.index)


def assign_dates(df: pd.DataFrame, seed: int = SEED) -> pd.Series:
    """Her satıra bir application_date (Timestamp) atar. Aynı seed → aynı sonuç."""
    rng = np.random.default_rng(seed)
    flags = anomaly_flags(df)
    month_idx = {str(m): i for i, m in enumerate(MONTHS)}

    # 1) Ay ataması: satır grubu (profil) başına ağırlık vektörü
    month_of_row = np.empty(len(df), dtype=np.int64)
    profiles = flags["is_revolving"].astype(int) * 2 + flags["is_high_ctg"].astype(int)
    for prof in sorted(profiles.unique()):
        w = np.ones(len(MONTHS))
        if prof & 2:
            w[month_idx[REVOLVING_BOOST[0]]] *= REVOLVING_BOOST[1]
        if prof & 1:
            w[month_idx[HIGH_CTG_BOOST[0]]] *= HIGH_CTG_BOOST[1]
        pos = np.flatnonzero(profiles.to_numpy() == prof)
        month_of_row[pos] = rng.choice(len(MONTHS), size=len(pos), p=w / w.sum())

    # 2) Gün ataması: o ayın, başvurunun haftanın gününe denk gelen günlerinden biri
    weekday = df["WEEKDAY_APPR_PROCESS_START"].map({d: i for i, d in enumerate(WEEKDAYS)}).to_numpy()
    if np.isnan(weekday.astype(float)).any():
        raise ValueError("WEEKDAY_APPR_PROCESS_START içinde beklenmeyen değer var.")
    dates = np.empty(len(df), dtype="datetime64[ns]")
    for mi, m in enumerate(MONTHS):
        days = pd.date_range(m.start_time, m.end_time.normalize(), freq="D")
        for wd in range(7):
            pool = days[days.day_of_week == wd].to_numpy()
            pos = np.flatnonzero((month_of_row == mi) & (weekday == wd))
            if len(pos):
                dates[pos] = pool[rng.integers(0, len(pool), size=len(pos))]
    return pd.Series(dates, index=df.index, name="application_date")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build(force: bool = False) -> dict:
    PENDING.mkdir(parents=True, exist_ok=True)
    existing = list(PENDING.glob("applications_*.csv"))
    if existing and not force:
        sys.exit(f"data/pending içinde {len(existing)} dosya var. Yeniden üretmek için --force kullanın.")
    for p in existing:
        p.unlink()   # deterministik çıktı: aynı seed ile birebir yeniden üretilir

    # Metin olarak oku: değerler kaynaktaki biçimiyle (ör. "1.0", "8.17e-08", boş) aynen yazılır
    src = pd.read_csv(SOURCE, dtype=str, keep_default_na=False)
    src.insert(0, "application_date", assign_dates(src).dt.strftime("%Y-%m-%d"))
    src = src.sort_values(["application_date", "SK_ID_CURR"], kind="stable")
    period = src["application_date"].str[:7]

    hist = [str(m) for m in MONTHS[:HISTORY_MONTHS]]
    files = {"applications_history.csv": src[period.isin(hist)]}
    for m in MONTHS[HISTORY_MONTHS:]:
        files[f"applications_{m.year}_{m.month:02d}.csv"] = src[period == str(m)]

    manifest = {"seed": SEED, "source_rows": len(src), "files": []}
    for name, part in files.items():
        path = PENDING / name
        part.to_csv(path, index=False, lineterminator="\n", encoding="utf-8")
        manifest["files"].append({"file": name, "rows": len(part),
                                  "period_start": part["application_date"].min(),
                                  "period_end": part["application_date"].max(),
                                  "sha256": _sha256(path)})
    total = sum(f["rows"] for f in manifest["files"])
    if total != len(src):
        raise RuntimeError(f"Satır mutabakatı tutmadı: {total} != {len(src)}")
    (PENDING / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


def main() -> None:
    m = build(force="--force" in sys.argv)
    for f in m["files"]:
        print(f"{f['file']:<30} {f['rows']:>7,}  {f['period_start']} … {f['period_end']}")
    print(f"Toplam {sum(f['rows'] for f in m['files']):,} = kaynak {m['source_rows']:,}")
