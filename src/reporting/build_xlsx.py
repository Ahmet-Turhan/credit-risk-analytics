"""Excel summary: facts.json only → formula-free snapshot, Excel Tables, theme colours.
Written to a temp file first; if verify_numbers fails, no final file is created."""
from __future__ import annotations

import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from src.common.config import ROOT
from .verify import verify_xlsx

THEME = json.loads((ROOT / "templates" / "theme.json").read_text(encoding="utf-8"))
NAVY, INK2 = THEME["ink"]["primary"].lstrip("#"), THEME["ink"]["secondary"].lstrip("#")
NUMFMT = {"count": "#,##0", "rate": "0.00%", "pp": "0.00%", "ratio": "0.00", "z": "0.0", "amount": "#,##0", "text": "@"}

SHEETS = [  # (sheet, table, title)
    ("Monthly Trend", "kpi_monthly", "Monthly KPIs"),
    ("Anomalies", "anomaly_monthly", "Monthly anomaly checks (binomial z vs previous 6 unflagged months; flag |z| > 3)"),
    ("Segment Risk", "segment_risk", "Default rate and lift by segment (gender/family status excluded)"),
    ("Thresholds", "ratio_bands", "Fixed ratio bands; threshold = first band with lift ≥ 1.25"),
    ("Products", "product_compare", "Cash vs revolving loans"),
    ("What-If", "whatif_ctg125", "Policy scenario: reject credit-to-goods > 1.25 (ai.usp_whatif_policy)"),
    ("Credit History", "history_segment_risk", "Credit-history bands: default rate and lift (fixed bands)"),
    ("History Thresholds", "history_threshold", "First credit-history band with lift ≥ 1.25 (≥ 1,000 applications)"),
    ("Feature Builds", "feature_build_status", "Credit-history feature builds (latest per feature set)"),
    ("Pipeline", "etl_status", "Pipeline runs"),
    ("Data Quality", "dq_summary", "Data quality checks"),
]


def _title(ws, text: str, sub: str):
    ws["A1"] = text
    ws["A1"].font = Font(name=THEME["font"]["title"], size=14, bold=True, color=NAVY)
    ws["A2"] = sub
    ws["A2"].font = Font(size=9, italic=True, color=INK2)


def _table(ws, name: str, t: dict, top: int = 4):
    cols, units = t["columns"], t["units"]
    for j, c in enumerate(cols, 1):
        cell = ws.cell(row=top, column=j, value=c)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=NAVY)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for i, row in enumerate(t["rows"], top + 1):
        for j, (v, u) in enumerate(zip(row, units), 1):
            cell = ws.cell(row=i, column=j, value=v)
            cell.number_format = NUMFMT[u] if isinstance(v, (int, float)) else "@"
    last = top + max(len(t["rows"]), 1)
    ref = f"A{top}:{get_column_letter(len(cols))}{last}"
    tab = Table(displayName=name, ref=ref)
    tab.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=True)
    ws.add_table(tab)
    for j, c in enumerate(cols, 1):
        width = max([len(str(c))] + [len(str(r[j - 1])) for r in t["rows"][:200] if r[j - 1] is not None])
        ws.column_dimensions[get_column_letter(j)].width = min(max(10, width + 2), 48)
    ws.freeze_panes = ws.cell(row=top + 1, column=1)
    ws.cell(row=last + 2, column=1, value=f"Source: {t['source_view']} · query: {t['query']}").font = \
        Font(size=8, italic=True, color=INK2)


def build(data: dict, out_dir: Path | None = None) -> Path:
    month = data["facts"]["kpi.last_month"]["value"]
    out_dir = out_dir or ROOT / "reports" / "excel"
    out_dir.mkdir(parents=True, exist_ok=True)
    final = out_dir / f"credit_risk_summary_{month.replace('-', '_')}.xlsx"
    tmp = final.with_suffix(".tmp.xlsx")

    wb = Workbook()
    ws = wb.active
    ws.title = "About"
    _title(ws, "Credit Risk Summary", f"Run {data['run_id']} · generated {data['generated_at']} · period {data['period']}")
    lines = ["Every number in this workbook comes from facts.json, collected from the ai.* views of CreditRiskDW "
             "(read-only account claude_reader). No formulas: values are a snapshot.",
             "Rates are ratios of sums (never averages of rates). Minimum group size 1,000 applications.",
             *data["notes"],
             "Sheets: KPI Overview · " + " · ".join(s for s, _, _ in SHEETS) + " · What-If Refusals"]
    for i, line in enumerate(lines, 4):
        ws.cell(row=i, column=1, value=line).alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width = 120

    # KPI Overview: portfolio-level KPI facts
    ws = wb.create_sheet("KPI Overview")
    _title(ws, "KPI Overview", "Overall portfolio, all loaded months")
    kpi = [f for f in data["facts"].values() if f["id"].startswith("kpi.")]
    _table(ws, "KPI", {"columns": ["metric", "value", "display", "source_view"],
                       "units": ["text", "text", "text", "text"],   # value format set below from each fact's unit
                       "rows": [[f["id"][4:], f["value"], f["display_en"], f["source_view"]] for f in kpi],
                       "source_view": "ai.vw_kpi_overall", "query": kpi[0]["query"]})
    for i, f in enumerate(kpi, 5):   # value column uses the fact's own unit
        if isinstance(f["value"], (int, float)):
            ws.cell(row=i, column=2).number_format = NUMFMT[f["unit"]]

    for sheet, key, sub in SHEETS:
        ws = wb.create_sheet(sheet)
        _title(ws, sheet, sub)
        _table(ws, key.replace("_", "").title()[:30], data["tables"][key])

    # v2: refusal-limit scenarios (one row each, same columns) stacked into one table
    keys = [k for k in sorted(data["tables"]) if k.startswith("whatifr_")]
    if keys:
        ws = wb.create_sheet("What-If Refusals")
        _title(ws, "What-If Refusals", "Reject if refusals in the last 2 years > limit (alone and with credit-to-goods "
                                       "> 1.25); rejected_non_defaults = good customers turned away")
        first = data["tables"][keys[0]]
        _table(ws, "WhatIfRefusals", {**first, "rows": [data["tables"][k]["rows"][0] for k in keys],
                                      "query": " | ".join(data["tables"][k]["query"] for k in keys)})

    wb.save(tmp)
    problems = verify_xlsx(tmp, data)
    if problems:
        tmp.unlink()
        raise SystemExit("verify_numbers FAILED – Excel not produced:\n  " + "\n  ".join(problems[:30]))
    tmp.replace(final)
    return final
