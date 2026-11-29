"""Profile of the six credit-history source tables (exploratory; not a business report).
Reads each CSV in chunks as text, so a 27M-row file never sits in memory at once.
Per column: empty values, XNA/XAP, numeric parse failures, scientific notation, min/max, max text length,
values > 0 in DAYS_*/MONTHS_* columns (leakage check), the 365243 placeholder, distinct values of text columns.
Per table: key coverage against application_train and the parent tables.
Output: reports/_evidence/YYYYMMDD_HHMM_history_profile/ (profile.md + columns.csv)
Usage: .venv\\Scripts\\python.exe -m src.history profile
"""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data" / "source"
TABLES = ["bureau", "bureau_balance", "previous_application",
          "POS_CASH_balance", "installments_payments", "credit_card_balance"]
# (table, key column, parent table) – parent keys are collected from the parent file
PARENTS = {"bureau_balance": ("sk_id_bureau", "bureau"),
           "POS_CASH_balance": ("sk_id_prev", "previous_application"),
           "installments_payments": ("sk_id_prev", "previous_application"),
           "credit_card_balance": ("sk_id_prev", "previous_application")}
OWN_KEY = {"bureau": "sk_id_bureau", "previous_application": "sk_id_prev"}
DAYS_SENTINEL = 365243          # placeholder day value meaning "not applicable / unknown"
MAX_DISTINCT = 60               # distinct text values kept per column
CHUNK = 2_000_000


class ColumnStats:
    """Running statistics of one column over all chunks."""

    def __init__(self, name: str):
        self.name, self.rows, self.empty, self.xna, self.fail, self.sci = name, 0, 0, 0, 0, 0
        self.fraction, self.positive, self.sentinel, self.max_len = 0, 0, 0, 0
        self.min = self.max = None
        self.values: set[str] | None = set()

    def add(self, s: pd.Series) -> None:
        filled = s != ""
        num = pd.to_numeric(s.where(filled), errors="coerce")
        bad = filled & num.isna()
        ok = num.dropna()
        self.rows += len(s)
        self.empty += int((~filled).sum())
        self.xna += int(s.isin(["XNA", "XAP"]).sum())
        self.fail += int(bad.sum())
        self.sci += int((filled & ~bad & s.str.contains("e", case=False, regex=False)).sum())
        self.fraction += int((ok % 1 != 0).sum())
        self.sentinel += int((ok == DAYS_SENTINEL).sum())
        if self.name.startswith(("days_", "months_")):
            self.positive += int(((ok > 0) & (ok != DAYS_SENTINEL)).sum())
        if len(ok):
            lo, hi = ok.min(), ok.max()
            self.min = lo if self.min is None else min(self.min, lo)
            self.max = hi if self.max is None else max(self.max, hi)
        if filled.any():
            self.max_len = max(self.max_len, int(s.str.len().max()))
        if self.values is not None and bad.any():
            self.values |= set(s[bad].unique())
            if len(self.values) > MAX_DISTINCT:
                self.values = None

    @property
    def kind(self) -> str:
        if self.fail:
            return "text"
        return "decimal" if self.fraction or self.sci else "integer"

    def row(self) -> dict:
        return {"column": self.name, "kind": self.kind, "rows": self.rows, "empty": self.empty,
                "empty_pct": round(self.empty / self.rows, 4) if self.rows else 0, "xna_xap": self.xna,
                "non_numeric": self.fail, "scientific": self.sci, "min": self.min, "max": self.max,
                "max_len": self.max_len, "days_positive": self.positive, "sentinel_365243": self.sentinel,
                "distinct_text": "" if self.kind != "text" else
                ("> %d" % MAX_DISTINCT if self.values is None else "|".join(sorted(self.values)))}


def profile_table(path: Path, chunk: int = CHUNK) -> tuple[list[dict], dict[str, pd.Series], dict]:
    """Column statistics + key columns (as integers) + file facts for one CSV."""
    t0 = time.perf_counter()
    stats: dict[str, ColumnStats] = {}
    keys: dict[str, list[pd.Series]] = {}
    with open(path, "rb") as f:
        first = f.readline()
    for part in pd.read_csv(path, dtype=str, keep_default_na=False, chunksize=chunk):
        part.columns = part.columns.str.lower()
        for c in part.columns:
            stats.setdefault(c, ColumnStats(c)).add(part[c])
            if c.startswith("sk_id_"):
                keys.setdefault(c, []).append(pd.to_numeric(part[c], errors="coerce"))
    info = {"bytes": path.stat().st_size, "crlf": first.endswith(b"\r\n"),
            "bom": first.startswith(b"\xef\xbb\xbf"), "seconds": round(time.perf_counter() - t0, 1)}
    return [s.row() for s in stats.values()], {k: pd.concat(v, ignore_index=True) for k, v in keys.items()}, info


def coverage(keys: pd.Series, reference: pd.Series) -> dict:
    """Share of rows / distinct keys found in a reference key set."""
    ref = set(reference.dropna().astype("int64"))
    found = keys.isin(ref)
    distinct = keys.drop_duplicates()
    d_found = distinct.isin(ref)
    return {"rows": len(keys), "rows_matched": int(found.sum()), "distinct": len(distinct),
            "distinct_matched": int(d_found.sum())}


def _md(df: pd.DataFrame) -> str:
    """DataFrame → Markdown table (no extra package needed)."""
    head = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join("" if pd.isna(v) else str(v) for v in r) + " |"
                              for r in df.itertuples(index=False)])


def run() -> Path:
    app = pd.read_csv(SOURCE / "application_train.csv", usecols=["SK_ID_CURR"])["SK_ID_CURR"]
    out = ROOT / "reports" / "_evidence" / f"{datetime.now():%Y%m%d_%H%M}_history_profile"
    out.mkdir(parents=True, exist_ok=True)
    all_cols, own_keys, sections, overview = [], {}, [], []

    for name in TABLES:
        rows, keys, info = profile_table(SOURCE / f"{name}.csv")
        df = pd.DataFrame(rows)
        df.insert(0, "table", name)
        all_cols.append(df)
        if name in OWN_KEY:
            own_keys[name] = keys[OWN_KEY[name]]
        n = rows[0]["rows"]
        cov = coverage(keys["sk_id_curr"], app) if "sk_id_curr" in keys else None
        line = {"table": name, "rows": n, "columns": len(rows), "MB": round(info["bytes"] / 2**20, 1),
                "line_end": "CRLF" if info["crlf"] else "LF", "bom": info["bom"], "read_s": info["seconds"]}
        if cov:
            line |= {"curr_rows_in_train": f"{cov['rows_matched'] / cov['rows']:.1%}",
                     "train_customers": cov["distinct_matched"],
                     "train_customer_share": f"{cov['distinct_matched'] / app.nunique():.1%}"}
        if name in OWN_KEY:
            k = keys[OWN_KEY[name]]
            line["own_key_duplicates"] = int(k.duplicated().sum())
        if name in PARENTS:
            col, parent = PARENTS[name]
            pc = coverage(keys[col], own_keys[parent])
            line["parent_key_match"] = f"{pc['rows_matched'] / pc['rows']:.2%}"
        overview.append(line)

        leak = df[df["days_positive"] > 0][["column", "days_positive", "max"]]
        text = df[df["kind"] == "text"][["column", "empty", "xna_xap", "max_len", "distinct_text"]]
        sections.append(f"## {name}\n\nRows: {n:,} · read in {info['seconds']} s\n\n"
                        f"### Columns\n{_md(df.drop(columns=['table', 'distinct_text']))}\n\n"
                        f"### Text columns\n{_md(text) if len(text) else '(none)'}\n\n"
                        f"### DAYS_/MONTHS_ values > 0 (excluding 365243)\n{_md(leak) if len(leak) else '(none)'}\n")

    cols = pd.concat(all_cols, ignore_index=True)
    cols.to_csv(out / "columns.csv", index=False)
    md = (f"# Source profile – credit-history tables\n"
          f"Generated: {datetime.now():%Y-%m-%d %H:%M} · Source: data/source/*.csv (read-only)\n"
          f"Note: exploratory Python calculation; report numbers come from SQL (D-006).\n\n"
          f"## Overview\n{_md(pd.DataFrame(overview))}\n\n" + "\n".join(sections))
    (out / "profile.md").write_text(md, encoding="utf-8")
    return out
