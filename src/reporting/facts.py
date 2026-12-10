"""facts.json collection (zero hallucination, D-014). Source is ONLY ai.* (claude_reader). Python computes nothing.
Each fact: id, value, unit, display_en, display_tr, source_view, query, period, run_id, generated_at.
Tables (for Excel sheets and charts) are stored together with their source query.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from src.common.config import ROOT
from tools.query import connect_reader
from .fmt import display

REPORTS = ROOT / "reports"
WHATIF_SCENARIOS = {f"ctg{k}": f"EXEC ai.usp_whatif_policy @max_credit_to_goods = {v}"
                    for k, v in [("115", "1.15"), ("120", "1.20"), ("125", "1.25"), ("130", "1.30")]}
# v2 (D-047): refusal limit alone and together with the v1 rule; tables "whatifr_*" keep the v1 slide unchanged
WHATIF_REFUSAL_SCENARIOS = {
    **{f"ref{n}": f"EXEC ai.usp_whatif_policy @max_prev_refusals_2y = {n}" for n in (1, 2, 3)},
    "ctg125_ref2": "EXEC ai.usp_whatif_policy @max_credit_to_goods = 1.25, @max_prev_refusals_2y = 2",
}


def unit_of(col: str) -> str:
    """Unit from the column name (for formatting; the value is unchanged)."""
    c = col.lower()
    if c == "z_score":
        return "z"
    if c == "default_rate_improvement":
        return "pp"
    if c in ("total_credit", "avg_credit", "total_credit_loaded"):
        return "amount"
    if "rate" in c or "share" in c or c in ("value", "ref_value_6m", "metric_value_rate"):
        return "rate"
    if c in ("lift", "max_lift", "threshold_lift", "lower_bound", "upper_bound", "threshold", "metric_value") \
            or c.endswith(("_portfolio", "max_credit_to_income", "max_annuity_to_income", "max_credit_to_goods")):
        return "ratio"
    if c in ("applications", "defaults", "events", "approved", "rejected", "defaults_avoided", "rule_not_applicable",
             "rejected_non_defaults", "max_prev_refusals_2y", "applications_hit", "defaults_hit",
             "rows_customers", "rows_with_history",
             "rows_in_file", "rows_clean", "rows_quarantined", "months", "successful_loads", "risk_rank",
             "sort_order", "band_no", "run_id", "load_id"):
        return "count"
    return "text"


def _jsonable(v):
    if isinstance(v, Decimal):
        return float(v) if v != v.to_integral_value() else int(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat(sep=" ") if isinstance(v, datetime) else v.isoformat()
    return v


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(s).lower()).strip("_")


class Collector:
    def __init__(self):
        self.run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.generated_at = datetime.now().isoformat(timespec="seconds")
        self.facts: dict[str, dict] = {}
        self.tables: dict[str, dict] = {}
        self.conn = connect_reader()
        self.period = None

    def query(self, sql: str) -> tuple[list[str], list[list]]:
        cur = self.conn.cursor()
        cur.execute(sql)
        while cur.description is None and cur.nextset():
            pass
        cols = [c[0] for c in cur.description]
        return cols, [[_jsonable(v) for v in r] for r in cur.fetchall()]

    def add(self, fid: str, value, unit: str, view: str, sql: str):
        if fid in self.facts:
            raise ValueError(f"Duplicate fact id: {fid}")
        self.facts[fid] = {"id": fid, "value": value, "unit": unit, "display_en": display(value, unit, "en"),
                           "display_tr": display(value, unit, "tr"), "source_view": view, "query": sql,
                           "period": self.period, "run_id": self.run_id, "generated_at": self.generated_at}

    def table(self, name: str, view: str, sql: str) -> tuple[list[str], list[list]]:
        cols, rows = self.query(sql)
        self.tables[name] = {"source_view": view, "query": sql, "columns": cols,
                             "units": [unit_of(c) for c in cols], "rows": rows}
        return cols, rows

    def collect(self) -> dict:
        # Genel KPI
        sql = "SELECT * FROM ai.vw_kpi_overall"
        cols, rows = self.table("kpi_overall", "ai.vw_kpi_overall", sql)
        k = dict(zip(cols, rows[0]))
        self.period = f"{k['first_month']}..{k['last_month']}"
        for c, v in k.items():
            self.add(f"kpi.{c}", v, unit_of(c), "ai.vw_kpi_overall", sql)

        # Monthly
        sql = "SELECT * FROM ai.vw_kpi_monthly ORDER BY year_month"
        cols, rows = self.table("kpi_monthly", "ai.vw_kpi_monthly", sql)
        for r in rows:
            d = dict(zip(cols, r))
            for c, v in d.items():
                if c != "year_month":
                    self.add(f"month.{_slug(d['year_month'])}.{c}", v, unit_of(c), "ai.vw_kpi_monthly", sql)

        # Anomalies (only flagged ones become facts; all go to the table)
        sql = "SELECT * FROM ai.vw_anomaly_monthly ORDER BY metric, year_month"
        cols, rows = self.table("anomaly_monthly", "ai.vw_anomaly_monthly", sql)
        for r in rows:
            d = dict(zip(cols, r))
            if d["is_anomaly"] == "Yes":
                base = f"anomaly.{_slug(d['year_month'])}.{d['metric']}"
                for c in ("year_month", "value", "ref_value_6m", "z_score", "applications", "ref_months"):
                    self.add(f"{base}.{c}", d[c], "text" if c in ("ref_months", "year_month") else unit_of(c),
                             "ai.vw_anomaly_monthly", sql)

        # Segment risk + top 5 riskiest
        sql = "SELECT * FROM ai.vw_segment_risk ORDER BY dimension, sort_order, segment"
        cols, rows = self.table("segment_risk", "ai.vw_segment_risk", sql)
        for r in rows:
            d = dict(zip(cols, r))
            if d["risk_rank"] is not None and d["risk_rank"] <= 5:
                for c in ("dimension", "segment", "applications", "default_rate", "lift"):
                    self.add(f"seg.top{d['risk_rank']}.{c}", d[c], unit_of(c), "ai.vw_segment_risk", sql)

        # Ratio bands + threshold
        sql = "SELECT * FROM ai.vw_ratio_bands ORDER BY ratio, band_no"
        cols, rows = self.table("ratio_bands", "ai.vw_ratio_bands", sql)
        for r in rows:
            d = dict(zip(cols, r))
            if d["is_threshold_band"] == "Yes":
                for c in ("band_label", "lift", "default_rate", "applications"):
                    self.add(f"threshold.{_slug(d['ratio'])}.{c}", d[c], unit_of(c), "ai.vw_ratio_bands", sql)
        sql = "SELECT ratio, MAX(lift) AS max_lift FROM ai.vw_ratio_bands WHERE band_no > 0 GROUP BY ratio"
        for ratio, ml in self.query(sql)[1]:
            self.add(f"ratio.{_slug(ratio)}.max_lift", ml, "ratio", "ai.vw_ratio_bands", sql)

        # Product comparison
        sql = "SELECT * FROM ai.vw_product_compare ORDER BY contract_type"
        cols, rows = self.table("product_compare", "ai.vw_product_compare", sql)
        for r in rows:
            d = dict(zip(cols, r))
            for c, v in d.items():
                if c != "contract_type":
                    self.add(f"product.{_slug(d['contract_type'])}.{c}", v, unit_of(c), "ai.vw_product_compare", sql)

        # What-if scenarios (calculated in the SQL procedure)
        for key, sql in WHATIF_SCENARIOS.items():
            cols, rows = self.table(f"whatif_{key}", "ai.usp_whatif_policy", sql)
            for c, v in zip(cols, rows[0]):
                if c not in ("from_month", "to_month"):
                    self.add(f"whatif.{key}.{c}", v, unit_of(c), "ai.usp_whatif_policy", sql)

        for key, sql in WHATIF_REFUSAL_SCENARIOS.items():
            cols, rows = self.table(f"whatifr_{key}", "ai.usp_whatif_policy", sql)
            for c, v in zip(cols, rows[0]):
                if c not in ("from_month", "to_month"):
                    self.add(f"whatif.{key}.{c}", v, unit_of(c), "ai.usp_whatif_policy", sql)

        # Credit history (v2): riskiest bands, "No history" per dimension, all refusal bands, thresholds
        sql = "SELECT * FROM ai.vw_history_segment_risk ORDER BY area, dimension, sort_order"
        cols, rows = self.table("history_segment_risk", "ai.vw_history_segment_risk", sql)
        for r in rows:
            d = dict(zip(cols, r))
            if d["risk_rank"] is not None and d["risk_rank"] <= 5:
                for c in ("area", "dimension", "segment", "applications", "default_rate", "lift"):
                    self.add(f"hist.top{d['risk_rank']}.{c}", d[c], unit_of(c), "ai.vw_history_segment_risk", sql)
            if d["segment"] == "No history":
                for c in ("applications", "share_of_applications", "default_rate", "lift"):
                    self.add(f"hist.nohist.{_slug(d['dimension'])}.{c}", d[c], unit_of(c),
                             "ai.vw_history_segment_risk", sql)
            if d["dimension"] == "Refusals (last 2 years)":
                for c in ("applications", "default_rate", "lift"):
                    self.add(f"hist.refusals.{_slug(d['segment'])}.{c}", d[c], unit_of(c),
                             "ai.vw_history_segment_risk", sql)
        sql = "SELECT * FROM ai.vw_history_threshold ORDER BY area, dimension"
        cols, rows = self.table("history_threshold", "ai.vw_history_threshold", sql)
        for r in rows:
            d = dict(zip(cols, r))
            for c in ("has_threshold", "threshold_segment", "threshold_lift", "max_lift"):
                self.add(f"hist.thr.{_slug(d['dimension'])}.{c}", d[c], unit_of(c), "ai.vw_history_threshold", sql)
        sql = ("SELECT COUNT(*) AS feature_sets, SUM(IIF(is_current = 'Yes', 1, 0)) AS feature_sets_current "
               "FROM ai.vw_feature_build_status")
        self.table("feature_build_status", "ai.vw_feature_build_status", "SELECT * FROM ai.vw_feature_build_status")
        cols, rows = self.query(sql)
        for c, v in zip(cols, rows[0]):
            self.add(f"hist.{c}", v, "count", "ai.vw_feature_build_status", sql)

        # Pipeline and data quality
        self.table("etl_status", "ai.vw_etl_status", "SELECT * FROM ai.vw_etl_status ORDER BY run_id DESC")
        self.table("dq_summary", "ai.vw_dq_summary", "SELECT * FROM ai.vw_dq_summary ORDER BY run_id DESC, check_name")
        sql = ("SELECT COUNT(*) AS runs, SUM(IIF(status = 'FAILED', 1, 0)) AS failed_runs, "
               "SUM(IIF(status = 'WARNING', 1, 0)) AS warning_runs, SUM(rows_quarantined) AS rows_quarantined, "
               "SUM(IIF(load_status = 'ROLLED_BACK', 1, 0)) AS rolled_back_runs, "
               "SUM(IIF(is_current = 'Yes', rows_clean, 0)) AS rows_loaded "
               "FROM ai.vw_etl_status")
        cols, rows = self.query(sql)
        for c, v in zip(cols, rows[0]):
            self.add(f"pipeline.{c}", v, "count", "ai.vw_etl_status", sql)
        sql = "SELECT COUNT(*) AS dq_failed FROM ai.vw_dq_summary WHERE status = 'FAIL'"
        self.add("pipeline.dq_failed", self.query(sql)[1][0][0], "count", "ai.vw_dq_summary", sql)

        self.conn.close()
        return {"run_id": self.run_id, "generated_at": self.generated_at, "period": self.period,
                "notes": ["Application dates are simulated (docs/simulation.md); planted anomalies 2026-03, 2026-08.",
                          "Outcome (TARGET) known at application time in monthly files (simplification, D-009)."],
                "facts": self.facts, "tables": self.tables}


def collect() -> Path:
    data = Collector().collect()
    out = REPORTS / data["run_id"]
    out.mkdir(parents=True, exist_ok=True)
    path = out / "facts.json"
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    return path


def latest_facts() -> Path:
    runs = sorted(p for p in REPORTS.glob("2*/facts.json"))
    if not runs:
        raise SystemExit("facts.json not found: run `python -m src.reporting collect` first.")
    return runs[-1]


def load(path: Path | None = None) -> dict:
    return json.loads((path or latest_facts()).read_text(encoding="utf-8"))
