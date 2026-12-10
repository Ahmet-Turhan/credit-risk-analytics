"""Generates the Power BI project (PBIP: TMDL model + PBIR report) from the database views.

Sources: analytics.vw_pbi_* (columns from INFORMATION_SCHEMA), templates/theme.json (colours).
The skeleton must be created with Power BI Desktop (powerbi/CreditRisk.*): schema versions and the base theme come from it.
Power BI Desktop must be CLOSED before running. Model, pages and theme are rewritten from scratch.
Usage: .venv\\Scripts\\python.exe tools\\build_pbip.py
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.common.db import connect  # noqa: E402

PBI = ROOT / "powerbi"
SM = PBI / "CreditRisk.SemanticModel" / "definition"
RPT = PBI / "CreditRisk.Report"
THEME = json.loads((ROOT / "templates" / "theme.json").read_text(encoding="utf-8"))
NS = uuid.UUID("6f1c2a4e-1d1b-4c55-9a51-3b0f0e0c7a11")   # fixed → same input gives the same lineageTag
VISUAL_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.4.0/schema.json"
PAGE_W, PAGE_H = 1280, 720

# ---------------------------------------------------------------- model definition
# Banded history features in analytics.vw_pbi_customer_history (<name>_band sorted by <name>_sort, sql/032)
HISTORY_BANDS = ["bureau_active", "bureau_overdue_now", "bureau_worst_status", "bureau_dpd_share",
                 "prev_refused_2y", "prev_refused_share", "prev_recency", "inst_late_share", "inst_underpaid_share",
                 "inst_max_days_late", "pos_max_dpd", "cc_utilisation", "cc_max_dpd"]

# (model table name, view, hidden columns, sort: {column: sort-by column})
TABLES = [
    ("Applications", "vw_pbi_fact_application", "*", {}),
    ("Date", "vw_pbi_dim_date", {"date_key", "month_start"}, {"month_name": "month"}),
    ("Contract Type", "vw_pbi_dim_contract_type", {"contract_type_key"}, {}),
    ("Income Type", "vw_pbi_dim_income_type", {"income_type_key"}, {}),
    ("Education", "vw_pbi_dim_education", {"education_key", "sort_order"}, {"education": "sort_order"}),
    ("Family Status", "vw_pbi_dim_family_status", {"family_status_key"}, {}),
    ("Occupation", "vw_pbi_dim_occupation", {"occupation_key"}, {}),
    ("Gender", "vw_pbi_dim_gender", {"gender_key"}, {}),
    ("Region Rating", "vw_pbi_dim_region_rating", {"region_rating_key"}, {}),
    ("Age Band", "vw_pbi_dim_age_band", {"age_band_key", "sort_order", "min_age", "max_age"}, {"age_band": "sort_order"}),
    ("Band Credit to Income", "vw_pbi_band_credit_to_income", {"credit_to_income_band", "lower_bound", "upper_bound"},
     {"credit_to_income_label": "credit_to_income_band"}),
    ("Band Annuity to Income", "vw_pbi_band_annuity_to_income", {"annuity_to_income_band", "lower_bound", "upper_bound"},
     {"annuity_to_income_label": "annuity_to_income_band"}),
    ("Band Credit to Goods", "vw_pbi_band_credit_to_goods", {"credit_to_goods_band", "lower_bound", "upper_bound"},
     {"credit_to_goods_label": "credit_to_goods_band"}),
    ("Anomaly Monthly", "vw_pbi_anomaly_monthly", {"month_start"}, {}),
    ("Anomaly Flags", "vw_pbi_anomaly_flags", set(), {}),
    ("Segment Risk", "vw_pbi_segment_risk", {"sort_order"}, {"segment": "sort_order"}),
    ("Top Segments", "vw_pbi_top_segments", set(), {}),
    ("Ratio Threshold", "vw_pbi_ratio_threshold", set(), {}),
    ("ETL Run Log", "vw_pbi_etl_run_log", set(), {}),
    ("DQ Check Result", "vw_pbi_dq_check_result", set(), {}),
    ("Quarantine Summary", "vw_pbi_quarantine_summary", set(), {}),
    ("What-If Grid", "vw_pbi_whatif_grid", {"max_credit_to_goods"}, {"limit_label": "max_credit_to_goods"}),
    # v2 (9.4d): banded credit-history features, 1:1 with Applications; each band sorted by its _sort column
    ("Customer History", "vw_pbi_customer_history",
     {"sk_id_curr", "is_default", *(f"{b}_sort" for b in HISTORY_BANDS)},
     {f"{b}_band": f"{b}_sort" for b in HISTORY_BANDS}),
    ("What-If Refusal Grid", "vw_pbi_whatif_refusal_grid", {"max_prev_refusals_2y"},
     {"limit_label": "max_prev_refusals_2y"}),
]

# (many-side table, column, one-side table, column)
RELATIONSHIPS = [
    ("Applications", "date_key", "Date", "date_key"),
    ("Applications", "contract_type_key", "Contract Type", "contract_type_key"),
    ("Applications", "income_type_key", "Income Type", "income_type_key"),
    ("Applications", "education_key", "Education", "education_key"),
    ("Applications", "family_status_key", "Family Status", "family_status_key"),
    ("Applications", "occupation_key", "Occupation", "occupation_key"),
    ("Applications", "gender_key", "Gender", "gender_key"),
    ("Applications", "region_rating_key", "Region Rating", "region_rating_key"),
    ("Applications", "age_band_key", "Age Band", "age_band_key"),
    ("Applications", "credit_to_income_band", "Band Credit to Income", "credit_to_income_band"),
    ("Applications", "annuity_to_income_band", "Band Annuity to Income", "annuity_to_income_band"),
    ("Applications", "credit_to_goods_band", "Band Credit to Goods", "credit_to_goods_band"),
    ("Anomaly Monthly", "month_start", "Date", "date"),
    ("DQ Check Result", "run_id", "ETL Run Log", "run_id"),
    ("Applications", "sk_id_curr", "Customer History", "sk_id_curr"),
]

FMT_PCT, FMT_INT, FMT_DEC = "0.00%", "#,0", "0.00"
# What-if scenario tables: (measure prefix, model table, default limit label)
WHATIF_GRIDS = [("WI", "What-If Grid", "1.25"), ("WIR", "What-If Refusal Grid", "2")]
# (name, DAX, format, folder) — rates are always DIVIDE(SUM, SUM) (D-006)
MEASURES = [
    ("Total Applications", "COUNTROWS(Applications)", FMT_INT, "Core"),
    ("Defaults", "SUM(Applications[Is Default])", FMT_INT, "Core"),
    ("Default Rate", "DIVIDE([Defaults], [Total Applications])", FMT_PCT, "Core"),
    ("Total Credit", "SUM(Applications[Amt Credit])", FMT_INT, "Core"),
    ("Overall Default Rate", "CALCULATE([Default Rate], ALLEXCEPT(Applications, 'Date'))", FMT_PCT, "Core"),
    ("Lift", "DIVIDE([Default Rate], [Overall Default Rate])", FMT_DEC, "Core"),
    ("Small Sample", "IF([Total Applications] < 1000, \"Small sample (<1,000)\")", None, "Core"),
    # Average of the selected period (axis filter removed, month filter kept) → reference line
    ("Period Avg Default Rate", "IF(NOT ISBLANK([Default Rate]), CALCULATE([Default Rate], ALLSELECTED('Date')))", FMT_PCT, "Core"),
    # Small sample (D-007): not hidden; grey + sorted last
    ("Bar Color", f"IF([Total Applications] < 1000, \"{THEME['emphasis']['context']}\", \"{THEME['categorical'][0]}\")", None, "Format"),
    ("Sort Key", "IF([Total Applications] < 1000, [Default Rate] - 1, [Default Rate])", "0.0000", "Format"),
    ("Credit to Income (Portfolio)", "DIVIDE(SUM(Applications[Amt Credit]), SUM(Applications[Amt Income Total]))", FMT_DEC, "Ratios"),
    ("Revolving Share", "DIVIDE(CALCULATE([Total Applications], 'Contract Type'[Contract Type] = \"Revolving loans\"), [Total Applications])", FMT_PCT, "Ratios"),
    ("Period Avg Revolving Share", "IF(NOT ISBLANK([Revolving Share]), CALCULATE([Revolving Share], ALLSELECTED('Date')))", FMT_PCT, "Ratios"),
    ("High Credit to Goods Share", "DIVIDE(CALCULATE([Total Applications], Applications[Credit To Goods Band] = 5), [Total Applications])", FMT_PCT, "Ratios"),
    ("Default Rate Cash", "CALCULATE([Default Rate], 'Contract Type'[Contract Type] = \"Cash loans\")", FMT_PCT, "Ratios"),
    ("Default Rate Revolving", "CALCULATE([Default Rate], 'Contract Type'[Contract Type] = \"Revolving loans\")", FMT_PCT, "Ratios"),
    *[(f"{prefix} {n}", f"VAR lim = SELECTEDVALUE('{grid}'[Limit Label], \"{default}\") RETURN "
       f"CALCULATE(MAX('{grid}'[{c}]), '{grid}'[Limit Label] = lim)", FMT_PCT, "What-If")
      for prefix, grid, default in WHATIF_GRIDS
      for n, c in [("Approval Rate", "Approval Rate"), ("Approved Default Rate", "Approved Default Rate"),
                   ("Baseline Default Rate", "Baseline Default Rate"),
                   ("Share of Defaults Avoided", "Share Of Defaults Avoided")]],
    ("Runs", "COUNTROWS('ETL Run Log')", FMT_INT, "DQ"),
    *[(f"{m} Text", f"FORMAT({expr}, \"{fmt}\", \"en-US\")" + (f" & \"{sfx}\"" if sfx else ""), None, "Display")
      for m, expr, fmt, sfx in [(*t, None) if len(t) == 3 else t for t in [
        ("Total Applications", "[Total Applications]", "#,0"),
        ("Default Rate", "[Default Rate]", "0.00%"),
        ("Defaults", "[Defaults]", "#,0"),
        ("Total Credit", "[Total Credit] / 1e9", "#,0.0", "bn"),
        ("Revolving Share", "[Revolving Share]", "0.00%"),
        ("Default Rate Cash", "[Default Rate Cash]", "0.00%"),
        ("Default Rate Revolving", "[Default Rate Revolving]", "0.00%"),
        ("High Credit to Goods Share", "[High Credit to Goods Share]", "0.00%"),
        ("Runs", "[Runs] + 0", "#,0"),
        ("Failed Runs", "[Failed Runs]", "#,0"),
        ("Rows Loaded", "[Rows Loaded] + 0", "#,0"),
        ("Rows Quarantined", "[Rows Quarantined] + 0", "#,0"),
        *[(f"{prefix} {n}", f"[{prefix} {n}]", "0.00%") for prefix, *_ in WHATIF_GRIDS
          for n in ("Approval Rate", "Approved Default Rate", "Baseline Default Rate", "Share of Defaults Avoided")],
    ]]],
    ("Failed Runs", "CALCULATE([Runs], 'ETL Run Log'[Status] = \"FAILED\") + 0", FMT_INT, "DQ"),
    # Only loads that are still current (rolled-back ones excluded, 022)
    ("Rows Loaded", "CALCULATE(SUM('ETL Run Log'[Rows Clean]), 'ETL Run Log'[Is Current] = \"Yes\")", FMT_INT, "DQ"),
    ("Rows Quarantined", "CALCULATE(SUM('ETL Run Log'[Rows Quarantined]), 'ETL Run Log'[Is Current] = \"Yes\")", FMT_INT, "DQ"),
    ("Last Load", "\"Last load: \" & FORMAT(CALCULATE(MAX('ETL Run Log'[Finished At]), 'ETL Run Log'[Status] IN {\"SUCCESS\", \"WARNING\"}), \"yyyy-mm-dd hh:nn\")", None, "DQ"),
]


# ---------------------------------------------------------------- helpers
def nice(col: str) -> str:
    """snake_case → 'Title Case' (model column name)."""
    return " ".join(w.upper() if w in ("id", "dq", "etl") else w.capitalize() for w in col.split("_"))


def q(name: str) -> str:
    """TMDL/DAX name quoting."""
    return name if name.replace("_", "").isalnum() else "'" + name.replace("'", "''") + "'"


def tag(*parts: str) -> str:
    return str(uuid.uuid5(NS, "|".join(parts)))


def hexid(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:20]


def tmdl_type(sql_type: str, scale: int | None) -> str:
    if sql_type in ("int", "smallint", "tinyint", "bigint"):
        return "int64"
    if sql_type == "bit":
        return "boolean"
    if sql_type in ("date", "datetime", "datetime2"):
        return "dateTime"
    if sql_type in ("float", "real"):
        return "double"
    if sql_type == "decimal":
        return "decimal" if scale == 2 else "double"     # amounts fixed decimal, rates double
    return "string"


def view_columns() -> dict[str, list[tuple[str, str, int | None]]]:
    with connect() as conn:
        rows = conn.cursor().execute("""
            SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE, NUMERIC_SCALE FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = 'analytics' AND TABLE_NAME LIKE 'vw[_]pbi[_]%'
            ORDER BY TABLE_NAME, ORDINAL_POSITION""").fetchall()
    out: dict[str, list] = {}
    for t, c, dt, sc in rows:
        out.setdefault(t, []).append((c, dt, sc))
    return out


# ---------------------------------------------------------------- semantic model (TMDL)
def write_model(cols: dict) -> None:
    tables_dir = SM / "tables"
    if tables_dir.exists():
        shutil.rmtree(tables_dir)
    tables_dir.mkdir(parents=True)

    for name, view, hidden, sort_by in TABLES:
        if view not in cols:
            raise SystemExit(f"View not found: analytics.{view} (were sql/012 and 019 run?)")
        L = [f"table {q(name)}", f"\tlineageTag: {tag('t', name)}", ""]
        if name == "Date":
            L.insert(1, "\tdataCategory: Time")
        for c, dt, sc in cols[view]:
            typ = tmdl_type(dt, sc)
            L += [f"\tcolumn {q(nice(c))}", f"\t\tdataType: {typ}"]
            if name == "Date" and c == "date":
                L.append("\t\tisKey")
                L.append("\t\tformatString: yyyy-mm-dd")
            elif typ == "dateTime":
                L.append("\t\tformatString: yyyy-mm-dd hh:nn")
            elif typ == "double" and ("rate" in c or "share" in c or c in ("value", "ref_value_6m")):
                L.append(f"\t\tformatString: {FMT_PCT}")
            elif typ == "double" and "lift" in c:
                L.append(f"\t\tformatString: {FMT_DEC}")
            elif c == "z_score":   # may be decimal or double; must not be rounded to an integer
                L.append("\t\tformatString: 0.0")
            elif typ == "double":
                L.append("\t\tformatString: 0.0000")
            elif typ in ("int64", "decimal") and not c.endswith(("_key", "_id", "_band", "_no", "year", "month", "quarter")):
                L.append(f"\t\tformatString: {FMT_INT}")
            if hidden == "*" or c in hidden:
                L.append("\t\tisHidden")
            if c in sort_by:
                L.append(f"\t\tsortByColumn: {q(nice(sort_by[c]))}")
            L += [f"\t\tlineageTag: {tag('c', name, c)}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {c}", "",
                  "\t\tannotation SummarizationSetBy = Automatic", ""]
        L += [f"\tpartition {q(name)} = m", "\t\tmode: import", "\t\tsource =", "\t\t\t\tlet",
              "\t\t\t\t    Source = Sql.Database(SqlServer, SqlDatabase),",
              f"\t\t\t\t    Data = Source{{[Schema=\"analytics\",Item=\"{view}\"]}}[Data]",
              "\t\t\t\tin", "\t\t\t\t    Data", "", "\tannotation PBI_ResultType = Table", ""]
        (tables_dir / f"{name}.tmdl").write_text("\n".join(L), encoding="utf-8")

    # Measures table (calculated table, one hidden column)
    L = ["table _Measures", f"\tlineageTag: {tag('t', '_Measures')}", ""]
    for name, dax, fmt, folder in MEASURES:
        L += [f"\tmeasure {q(name)} = {dax}"]
        if fmt:
            L.append(f"\t\tformatString: {fmt}")
        L += [f"\t\tdisplayFolder: {folder}", f"\t\tlineageTag: {tag('m', name)}", ""]
    L += ["\tcolumn Value", "\t\tdataType: int64", "\t\tisHidden", "\t\tisNameInferred",
          f"\t\tlineageTag: {tag('c', '_Measures', 'Value')}", "\t\tsummarizeBy: none", "\t\tsourceColumn: [Value]", "",
          "\tpartition _Measures = calculated", "\t\tmode: import", "\t\tsource = ROW(\"Value\", 0)", ""]
    (tables_dir / "_Measures.tmdl").write_text("\n".join(L), encoding="utf-8")

    # Connection parameters (server/DB in one place)
    (SM / "expressions.tmdl").write_text("\n".join([
        f'expression SqlServer = "localhost" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]',
        f"\tlineageTag: {tag('e', 'SqlServer')}", "", "\tannotation PBI_ResultType = Text", "",
        f'expression SqlDatabase = "CreditRiskDW" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]',
        f"\tlineageTag: {tag('e', 'SqlDatabase')}", "", "\tannotation PBI_ResultType = Text", ""]), encoding="utf-8")

    rel = []
    for ft, fc, tt, tc in RELATIONSHIPS:
        rel += [f"relationship {tag('r', ft, fc, tt, tc)}", f"\tfromColumn: {q(ft)}.{q(nice(fc))}",
                f"\ttoColumn: {q(tt)}.{q(nice(tc))}", ""]
    (SM / "relationships.tmdl").write_text("\n".join(rel), encoding="utf-8")

    # model.tmdl: auto date tables off (we have our own Date table) + table order
    model = (SM / "model.tmdl").read_text(encoding="utf-8")
    model = model.replace("annotation __PBI_TimeIntelligenceEnabled = 1", "annotation __PBI_TimeIntelligenceEnabled = 0")
    # Report in English (D-017): culture en-US → 151K / 91bn, True/False
    model = model.replace("culture: tr-TR", "culture: en-US").replace("sourceQueryCulture: tr-TR", "sourceQueryCulture: en-US")
    model = model.replace("ref cultureInfo tr-TR", "ref cultureInfo en-US")
    cult = SM / "cultures"
    for f in cult.glob("*.tmdl"):
        f.unlink()
    (cult / "en-US.tmdl").write_text("cultureInfo en-US\n\n", encoding="utf-8")
    model = "\n".join(l for l in model.splitlines() if not l.startswith("ref table ")).rstrip() + "\n\n"
    model += "\n".join(f"ref table {q(n)}" for n, *_ in TABLES) + "\nref table _Measures\n"
    (SM / "model.tmdl").write_text(model, encoding="utf-8")


# ---------------------------------------------------------------- tema
def write_theme() -> str:
    t = THEME
    solid = lambda c: {"solid": {"color": c}}  # noqa: E731
    theme = {
        "name": t["name"],
        "dataColors": t["categorical"] + t["sequential"][3:],
        "foreground": t["ink"]["primary"], "foregroundNeutralSecondary": t["ink"]["secondary"],
        "foregroundNeutralTertiary": t["ink"]["muted"],
        "background": t["surface"]["card"], "backgroundLight": t["surface"]["page"], "backgroundNeutral": t["surface"]["border"],
        "tableAccent": t["categorical"][0],
        "good": t["status"]["good"], "neutral": t["status"]["warning"], "bad": t["status"]["critical"],
        "minimum": t["sequential"][0], "center": t["sequential"][2], "maximum": t["sequential"][4],
        "textClasses": {
            "callout": {"fontSize": 26, "fontFace": t["font"]["title"], "color": t["ink"]["primary"]},
            "title": {"fontSize": 12, "fontFace": t["font"]["title"], "color": t["ink"]["primary"]},
            "header": {"fontSize": 12, "fontFace": t["font"]["title"], "color": t["ink"]["primary"]},
            "label": {"fontSize": 10, "fontFace": t["font"]["family"], "color": t["ink"]["secondary"]},
        },
        "visualStyles": {
            "lineChart": {"*": {"lineStyles": [{"lineChartType": "linear", "strokeWidth": 2, "showMarker": True,
                                                "markerSize": 4}]}},
            "page": {"*": {"background": [{"color": solid(t["surface"]["page"]), "transparency": 0}],
                           "outspace": [{"color": solid(t["surface"]["page"]), "transparency": 0}]}},
            "*": {"*": {
                "background": [{"show": True, "color": solid(t["surface"]["card"]), "transparency": 0}],
                "border": [{"show": True, "color": solid(t["surface"]["border"]), "radius": 6}],
                "dropShadow": [{"show": False}],
                "title": [{"fontColor": solid(t["ink"]["primary"]), "fontSize": 11}],
                "valueAxis": [{"gridlineColor": solid(t["surface"]["grid"]), "labelColor": solid(t["ink"]["secondary"])}],
                "categoryAxis": [{"labelColor": solid(t["ink"]["secondary"])}],
            }},
        },
    }
    (PBI / "theme_navy_amber.json").write_text(json.dumps(theme, indent=2, ensure_ascii=False), encoding="utf-8")
    reg = RPT / "StaticResources" / "RegisteredResources"
    reg.mkdir(parents=True, exist_ok=True)
    fname = "NavyAmber.json"
    shutil.copy(PBI / "theme_navy_amber.json", reg / fname)

    rj = RPT / "definition" / "report.json"
    report = json.loads(rj.read_text(encoding="utf-8"))
    base = report["themeCollection"]["baseTheme"]
    report["themeCollection"]["customTheme"] = {"name": fname, "reportVersionAtImport": base["reportVersionAtImport"],
                                                "type": "RegisteredResources"}
    report["resourcePackages"] = [p for p in report["resourcePackages"] if p["name"] != "RegisteredResources"]
    report["resourcePackages"].append({"name": "RegisteredResources", "type": "RegisteredResources",
                                       "items": [{"name": fname, "path": fname, "type": "CustomTheme"}]})
    rj.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return fname


# ---------------------------------------------------------------- rapor (PBIR)
def lit(v) -> dict:
    if isinstance(v, bool):
        return {"expr": {"Literal": {"Value": "true" if v else "false"}}}
    if isinstance(v, (int, float)):
        return {"expr": {"Literal": {"Value": f"{v}D"}}}
    return {"expr": {"Literal": {"Value": f"'{v}'"}}}


def col(table: str, column: str) -> dict:
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": nice(column)}}


def meas(name: str) -> dict:
    return {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": name}}


def proj(field: dict) -> dict:
    kind = "Column" if "Column" in field else "Measure"
    ent, prop = field[kind]["Expression"]["SourceRef"]["Entity"], field[kind]["Property"]
    return {"field": field, "queryRef": f"{ent}.{prop}", "nativeQueryRef": prop}


class Page:
    HEADER_H = 64          # header band; content starts at CONTENT_Y
    CONTENT_Y = 84

    def __init__(self, title: str, subtitle: str, slicer: bool = True):
        self.title, self.id, self.visuals, self.z = title, hexid("page", title), [], 0
        self.interactions = []   # [{"source": visual, "target": visual, "type": "NoFilter"}]
        self.text(title, subtitle)
        self.visual("card", (1040, 10, 220, 56), {"Values": [meas("Last Load")]},
                    objects={"labels": [{"properties": {"fontSize": lit(10)}}],
                             "categoryLabels": [{"properties": {"show": lit(False)}}]})
        if slicer:   # single label: slicer header ("Year Month"); visual title off → no overlap
            self.visual("slicer", (820, 6, 200, 64), {"Values": [col("Date", "year_month")]},
                        objects={"data": [{"properties": {"mode": lit("Dropdown")}}]})

    def visual(self, vtype, pos, roles, title=None, objects=None, sort=None, labels=False):
        x, y, w, h = pos
        self.z += 1000
        name = hexid(self.title, vtype, str(pos))
        v = {"visualType": vtype,
             "query": {"queryState": {r: {"projections": [proj(f) for f in fs]} for r, fs in roles.items()}},
             "objects": dict(objects or {}),
             "visualContainerObjects": {}}
        if sort:
            field, direction = sort
            v["query"]["sortDefinition"] = {"sort": [{"field": field, "direction": direction}]}
        if labels:
            v["objects"]["labels"] = [{"properties": {"show": lit(True)}}]
        if title:
            v["visualContainerObjects"]["title"] = [{"properties": {"show": lit(True), "text": lit(title)}}]
            # Desktop adds an automatic subtitle ("Lift, Default Rate, …" from the fields) → off
            v["visualContainerObjects"]["subTitle"] = [{"properties": {"show": lit(False)}}]
        v = {k: val for k, val in v.items() if val != {}}   # drop empty blocks
        self.visuals.append({"$schema": VISUAL_SCHEMA, "name": name,
                             "position": {"x": x, "y": y, "z": self.z, "width": w, "height": h, "tabOrder": self.z},
                             "visual": v})
        return name

    def text(self, title: str, subtitle: str):
        self.z += 1000
        runs = [{"textRuns": [{"value": title, "textStyle": {"fontFamily": THEME["font"]["title"], "fontSize": "18pt",
                                                             "color": THEME["ink"]["primary"]}}]},
                {"textRuns": [{"value": subtitle, "textStyle": {"fontSize": "9pt", "color": THEME["ink"]["secondary"]}}]}]
        self.visuals.append({"$schema": VISUAL_SCHEMA, "name": hexid(self.title, "header"),
                             "position": {"x": 12, "y": 4, "z": self.z, "width": 800, "height": self.HEADER_H + 6,
                                          "tabOrder": self.z},
                             "visual": {"visualType": "textbox",
                                        "objects": {"general": [{"properties": {"paragraphs": runs}}]},
                                        "visualContainerObjects": {
                                            "background": [{"properties": {"show": lit(False)}}],
                                            "border": [{"properties": {"show": lit(False)}}]}}})

    def cards(self, measures, y=CONTENT_Y, h=104):
        w = (PAGE_W - 40 - 20 * (len(measures) - 1)) // len(measures)
        for i, m in enumerate(measures):
            self.visual("card", (20 + i * (w + 20), y, w, h), {"Values": [meas(f"{m} Text")]}, title=m,
                        objects={"categoryLabels": [{"properties": {"show": lit(False)}}]})

    def trend(self, pos, measure, avg_measure, title, series=None):
        """Monthly rate line: axis from 0, solid line, selected-period average as a grey dashed reference."""
        roles = {"Category": [col("Date", "year_month")], "Y": [meas(measure)]}
        objects = {"valueAxis": [{"properties": {"start": lit(0)}}],
                   "lineStyles": [{"properties": {"lineChartType": lit("linear"), "strokeWidth": lit(2)}}],
                   "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}]}
        if series:
            roles["Series"] = [col(*series)]
        if avg_measure:
            roles["Y"].append(meas(avg_measure))
            ref = f"_Measures.{avg_measure}"
            objects["lineStyles"].append({"properties": {"lineStyle": lit("dashed"), "showMarker": lit(False)},
                                          "selector": {"metadata": ref}})
            objects["dataPoint"] = [{"properties": {"fill": {"solid": {"color": lit(THEME["emphasis"]["context"])}}},
                                     "selector": {"metadata": ref}}]
        self.visual("lineChart", pos, roles, title=title, objects=objects)

    def segment_bar(self, pos, table, column, title):
        """Default rate per segment; small samples grey and last (D-007), application count in the tooltip."""
        color = {"expr": {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": "Bar Color"}}}
        self.visual("clusteredBarChart", pos,
                    {"Category": [col(table, column)], "Y": [meas("Default Rate")],
                     "Tooltips": [meas("Total Applications"), meas("Small Sample"), meas("Sort Key")]},
                    title=title, sort=(meas("Sort Key"), "Descending"), labels=True,
                    objects={"dataPoint": [{"properties": {"fill": {"solid": {"color": color}}},
                                            "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]})


    def band_lift(self, pos, column, title):
        """Lift per history band in band order (No history first); small samples grey (D-007)."""
        color = {"expr": {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": "Bar Color"}}}
        self.visual("clusteredColumnChart", pos,
                    {"Category": [col("Customer History", column)], "Y": [meas("Lift")],
                     "Tooltips": [meas("Default Rate"), meas("Total Applications"), meas("Small Sample")]},
                    title=title, sort=(col("Customer History", column), "Ascending"), labels=True,
                    objects={"valueAxis": [{"properties": {"start": lit(0)}}],
                             "dataPoint": [{"properties": {"fill": {"solid": {"color": color}}},
                                            "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]})

    def band_grid(self, charts):
        """Two rows of three band charts."""
        for i, (column, title) in enumerate(charts):
            self.band_lift((20 + (i % 3) * 420, self.CONTENT_Y + (i // 3) * 318, 400, 302), column, title)


def whatif_page(title: str, subtitle: str, grid: str, prefix: str, default: str) -> Page:
    """What-if page: limit slicer, 4 cards, two curves over all limits, scenario table (one calculation: ai.fn_whatif_policy)."""
    p = Page(title, subtitle, slicer=False)
    limit_slicer = p.visual("slicer", (820, 6, 200, 64), {"Values": [col(grid, "limit_label")]},
              objects={"data": [{"properties": {"mode": lit("Dropdown")}}],
                       "selection": [{"properties": {"singleSelect": lit(True)}}]})
    p.cards([f"{prefix} Approval Rate", f"{prefix} Approved Default Rate", f"{prefix} Baseline Default Rate",
             f"{prefix} Share of Defaults Avoided"])
    for i, (m, ttl) in enumerate([(f"{prefix} Approval Rate", "Approval rate by limit"),
                                  (f"{prefix} Approved Default Rate", "Default rate of approved applications by limit")]):
        curve = p.visual("lineChart", (20 + i * 630, 204, 610, 280),
                  {"Category": [col(grid, "limit_label")], "Y": [meas(m)]}, title=ttl, labels=True,
                  sort=(col(grid, "limit_label"), "Ascending"),
                  objects={"valueAxis": [{"properties": {"start": lit(0)}}],
                           "lineStyles": [{"properties": {"lineChartType": lit("linear")}}]})
        # The curve shows every limit; the limit selection only changes the cards and the table
        p.interactions.append({"source": limit_slicer, "target": curve, "type": "NoFilter"})
    p.visual("tableEx", (20, 500, 1240, 206),
             {"Values": [col(grid, c) for c in ("limit_label", "approval_rate", "approved_default_rate",
                                               "rejected_default_rate", "defaults_avoided", "rejected_non_defaults",
                                               "share_of_defaults_avoided", "default_rate_improvement")]},
             title=f"Scenario grid (all loaded data; default selection {default})",
             sort=(col(grid, "limit_label"), "Ascending"))
    return p


def build_pages() -> list[Page]:
    src = "Source: CreditRiskDW analytics.vw_pbi_* · simulated application dates (docs/simulation.md)"
    Y = Page.CONTENT_Y

    p1 = Page("Executive Overview", src)
    p1.cards(["Total Applications", "Default Rate", "Defaults", "Total Credit"])
    p1.trend((20, 204, 680, 250), "Default Rate", "Period Avg Default Rate", "Default rate by month")
    p1.visual("tableEx", (720, 204, 540, 250),
              {"Values": [col("Anomaly Flags", c) for c in ("year_month", "metric", "value", "ref_value_6m", "z_score")]},
              title="Flagged months (|z| > 3 vs previous 6 months)")
    p1.visual("tableEx", (20, 470, 1240, 236),
              {"Values": [col("Top Segments", c) for c in ("risk_rank", "dimension", "segment", "applications",
                                                          "default_rate", "lift")]},
              title="Top 5 riskiest segments (all loaded data, ≥1,000 applications; gender/family status excluded)",
              sort=(col("Top Segments", "risk_rank"), "Ascending"))

    p2 = Page("Segment Risk", "Lift = segment default rate / overall · grey bars = fewer than 1,000 applications")
    for i, (tbl, c, ttl) in enumerate([("Income Type", "income_type", "Default rate by income type"),
                                       ("Age Band", "age_band", "Default rate by age band"),
                                       ("Occupation", "occupation", "Default rate by occupation")]):
        p2.segment_bar((20 + i * 420, Y, 400, 340), tbl, c, ttl)
    p2.visual("tableEx", (20, 440, 1240, 266),
              {"Values": [col("Segment Risk", c) for c in ("display_rank", "dimension", "segment", "applications",
                                                          "default_rate", "lift", "is_small_sample")]},
              title="Segment risk table (all loaded data; small samples listed last)",
              sort=(col("Segment Risk", "display_rank"), "Ascending"))

    p3 = Page("Affordability Thresholds", "Lift by fixed ratio band (D-020, D-025) · threshold = first band with lift ≥ 1.25")
    for i, (tbl, c, ttl) in enumerate([("Band Credit to Income", "credit_to_income_label", "Lift by credit-to-income decile"),
                                       ("Band Annuity to Income", "annuity_to_income_label", "Lift by annuity-to-income decile"),
                                       ("Band Credit to Goods", "credit_to_goods_label", "Lift by credit-to-goods band")]):
        p3.visual("clusteredColumnChart", (20 + i * 420, Y, 400, 380),
                  {"Category": [col(tbl, c)], "Y": [meas("Lift")], "Tooltips": [meas("Total Applications")]},
                  title=ttl, sort=(col(tbl, c), "Ascending"), labels=True)
    p3.visual("tableEx", (20, 480, 1240, 226),
              {"Values": [col("Ratio Threshold", c) for c in ("ratio", "has_threshold", "threshold_label",
                                                             "threshold_lift", "max_lift")]},
              title="Threshold per ratio (all loaded data)")

    p4 = Page("Cash vs Revolving", "Product mix and risk by contract type · " + src)
    p4.cards(["Revolving Share", "Default Rate Cash", "Default Rate Revolving", "High Credit to Goods Share"])
    p4.trend((20, 204, 610, 250), "Default Rate", None, "Default rate by month and contract type",
             series=("Contract Type", "contract_type"))
    p4.visual("columnChart", (650, 204, 610, 250),
              {"Category": [col("Date", "year_month")], "Y": [meas("Total Applications")],
               "Series": [col("Contract Type", "contract_type")]}, title="Applications by month and contract type",
              objects={"valueAxis": [{"properties": {"labelDisplayUnits": lit(1)}}]})
    p4.trend((20, 470, 1240, 236), "Revolving Share", "Period Avg Revolving Share", "Revolving share by month")

    p5 = Page("Pipeline & Data Quality", "ops.etl_run_log · ops.dq_check_result · ops.quarantine_application",
              slicer=False)
    p5.cards(["Runs", "Failed Runs", "Rows Loaded", "Rows Quarantined"])
    p5.visual("tableEx", (20, 204, 1240, 256),
              {"Values": [col("ETL Run Log", c) for c in ("run_id", "file_name", "period", "status", "load_status", "failed_step",
                                                         "rows_in_file", "rows_clean", "rows_quarantined",
                                                         "default_rate_loaded", "started_at", "duration_sec")]},
              title="Pipeline runs", sort=(col("ETL Run Log", "run_id"), "Descending"))
    p5.visual("tableEx", (20, 476, 800, 230),
              {"Values": [col("DQ Check Result", c) for c in ("run_id", "check_name", "severity", "status",
                                                             "metric_value", "detail")]},
              title="Data quality checks", sort=(col("DQ Check Result", "run_id"), "Descending"))
    p5.visual("tableEx", (840, 476, 420, 230),
              {"Values": [col("Quarantine Summary", c) for c in ("file_name", "reason_code", "rows_quarantined")]},
              title="Quarantined rows by reason")
    p6 = whatif_page("What-If: Credit-to-Goods Limit",
                     "Applications with credit-to-goods above the limit are rejected · better used as a manual review trigger (D-048) · "
                     "calculation in SQL (ai.fn_whatif_policy)",
                     "What-If Grid", "WI", "1.25")

    hist = ("Lift = band default rate / overall · bands fixed (D-045) · grey = fewer than 1,000 applications · "
            "point-in-time features (D-035)")
    p7 = Page("Credit History", hist)
    p7.band_grid([("prev_refused_2y_band", "Refused applications in the last 2 years"),
                  ("prev_refused_share_band", "Refused share of earlier applications"),
                  ("prev_recency_band", "Time since the last earlier application"),
                  ("bureau_active_band", "Active credits at other lenders (bureau)"),
                  ("bureau_overdue_now_band", "Bureau credit overdue now"),
                  ("bureau_dpd_share_band", "Bureau months with days past due")])
    p8 = Page("Repayment Behaviour", hist)
    p8.band_grid([("inst_late_share_band", "Late instalments (share of paid)"),
                  ("inst_max_days_late_band", "Largest instalment delay (days)"),
                  ("inst_underpaid_share_band", "Underpaid instalments (share of paid)"),
                  ("pos_max_dpd_band", "POS / cash loans: max days past due"),
                  ("cc_utilisation_band", "Credit card utilisation (balance / limit)"),
                  ("cc_max_dpd_band", "Credit card: max days past due")])
    p9 = whatif_page("What-If: Refusal Limit",
                     "Applications with more refusals in the last 2 years than the limit are rejected · "
                     "no earlier application = not applicable (D-047) · better used as a manual review trigger (D-048)",
                     "What-If Refusal Grid", "WIR", "2")
    return [p1, p2, p3, p4, p5, p6, p7, p8, p9]


def write_report(pages: list[Page]) -> None:
    pdir = RPT / "definition" / "pages"
    old = json.loads((pdir / "pages.json").read_text(encoding="utf-8"))
    page_schema = None
    for d in pdir.iterdir():
        if d.is_dir():
            if page_schema is None and (d / "page.json").exists():
                page_schema = json.loads((d / "page.json").read_text(encoding="utf-8"))["$schema"]
            shutil.rmtree(d)
    page_schema = page_schema or "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json"
    for p in pages:
        d = pdir / p.id
        (d / "visuals").mkdir(parents=True)
        page = {"$schema": page_schema, "name": p.id, "displayName": p.title,
                "displayOption": "FitToPage", "height": PAGE_H, "width": PAGE_W}
        if p.interactions:
            page["visualInteractions"] = p.interactions
        (d / "page.json").write_text(json.dumps(page, indent=2, ensure_ascii=False), encoding="utf-8")
        for v in p.visuals:
            vd = d / "visuals" / v["name"]
            vd.mkdir()
            (vd / "visual.json").write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding="utf-8")
    (pdir / "pages.json").write_text(json.dumps({"$schema": old["$schema"], "pageOrder": [p.id for p in pages],
                                                 "activePageName": pages[0].id}, indent=2), encoding="utf-8")


def main() -> None:
    if not (SM / "model.tmdl").exists() or not (RPT / "definition" / "report.json").exists():
        raise SystemExit("Skeleton not found: save powerbi/CreditRisk.pbip with Power BI Desktop first.")
    write_model(view_columns())
    theme = write_theme()
    pages = build_pages()
    write_report(pages)
    print(f"Model: {len(TABLES) + 1} tables, {len(RELATIONSHIPS)} relationships, {len(MEASURES)} measures · theme {theme} · "
          f"{len(pages)} pages, {sum(len(p.visuals) for p in pages)} visuals")


if __name__ == "__main__":
    main()
