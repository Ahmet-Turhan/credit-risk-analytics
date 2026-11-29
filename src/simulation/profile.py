"""Source data profile (exploratory; not a business report).
Output: profile.md + columns.csv under reports/_evidence/YYYYMMDD_HHMM_profile/
Usage: .venv\\Scripts\\python.exe -m src.simulation profile
"""
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data" / "source" / "application_train.csv"
EMPLOYED_SENTINEL = 365243  # placeholder day value meaning "not employed / unknown"


def _pct(x: float) -> str:
    return f"{x:.2%}"


def _md(df: pd.DataFrame) -> str:
    """DataFrame → Markdown table (no extra package needed)."""
    head = [df.index.name or ""] + [str(c) for c in df.columns]
    rows = [[str(i)] + [str(v) for v in r] for i, r in zip(df.index, df.itertuples(index=False))]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(r) + " |" for r in rows])


def run() -> Path:
    raw = pd.read_csv(SOURCE, dtype=str, keep_default_na=False)   # text form (XNA, empty, formatting)
    df = pd.read_csv(SOURCE)                                       # typed form
    df.columns = df.columns.str.lower()
    raw.columns = raw.columns.str.lower()
    n = len(df)

    # Per column: empty, XNA, distinct values
    cols = pd.DataFrame({
        "dtype": df.dtypes.astype(str),
        "null_pct": df.isna().mean().round(4),
        "xna_count": (raw == "XNA").sum(),
        "n_unique": df.nunique(),
    })
    cols.index.name = "column"

    dr = df["target"].mean()
    out = ROOT / "reports" / "_evidence" / f"{datetime.now():%Y%m%d_%H%M}_profile"
    out.mkdir(parents=True, exist_ok=True)
    cols.to_csv(out / "columns.csv")

    cti = df["amt_credit"] / df["amt_income_total"]
    ati = df["amt_annuity"] / df["amt_income_total"]
    age = -df["days_birth"] / 365.25
    emp_unknown = (df["days_employed"] == EMPLOYED_SENTINEL)

    def by(col: str) -> str:
        g = df.groupby(df[col].fillna("(null)"))["target"].agg(applications="size", defaults="sum")
        g["default_rate"] = (g["defaults"] / g["applications"]).map(_pct)
        g["small_sample"] = g["applications"] < 1000
        return _md(g.sort_values("applications", ascending=False))

    dec = pd.qcut(cti, 10, labels=False, duplicates="drop") + 1
    g_dec = df.groupby(dec)["target"].agg(applications="size", defaults="sum")
    g_dec["min_cti"] = cti.groupby(dec).min().round(3)
    g_dec["max_cti"] = cti.groupby(dec).max().round(3)
    g_dec["default_rate"] = (g_dec["defaults"] / g_dec["applications"]).map(_pct)
    g_dec.index.name = "cti_decile"

    inc_q = df["amt_income_total"].quantile([0.5, 0.99, 0.999])
    top_null = cols.sort_values("null_pct", ascending=False).head(15)[["null_pct"]]

    md = f"""# Source profile – application_train
Generated: {datetime.now():%Y-%m-%d %H:%M} · Source: data/source/application_train.csv (read-only)
Note: exploratory Python calculation; report numbers come from SQL (D-006).

## Overview
| Metric | Value |
|---|---|
| Rows | {n:,} |
| Columns | {df.shape[1]} |
| Duplicate sk_id_curr | {df['sk_id_curr'].duplicated().sum()} |
| Defaults (target=1) | {int(df['target'].sum()):,} |
| Default rate | {_pct(dr)} |
| Columns with any null | {(cols['null_pct'] > 0).sum()} |
| Columns with null > 50% | {(cols['null_pct'] > 0.5).sum()} |
| days_employed = {EMPLOYED_SENTINEL} (unknown) | {emp_unknown.sum():,} ({_pct(emp_unknown.mean())}) |
| code_gender = XNA | {(raw['code_gender'] == 'XNA').sum()} |
| organization_type = XNA | {(raw['organization_type'] == 'XNA').sum():,} |
| Age min / max (years) | {age.min():.1f} / {age.max():.1f} |
| Income median / p99 / p99.9 / max | {inc_q[0.5]:,.0f} / {inc_q[0.99]:,.0f} / {inc_q[0.999]:,.0f} / {df['amt_income_total'].max():,.0f} |
| credit_to_income median / max | {cti.median():.2f} / {cti.max():.2f} |
| annuity_to_income median / max | {ati.median():.3f} / {ati.max():.3f} |
| amt_annuity null | {df['amt_annuity'].isna().sum()} |

## Default rate by contract type
{by('name_contract_type')}

## Default rate by income type
{by('name_income_type')}

## Default rate by education
{by('name_education_type')}

## credit_to_income deciles (whole source)
{_md(g_dec)}

## Top 15 columns by null share
{_md(top_null)}

Full column list: columns.csv
"""
    (out / "profile.md").write_text(md, encoding="utf-8")
    return out
