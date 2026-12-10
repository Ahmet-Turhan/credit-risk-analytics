"""Detailed report (docx + optional PDF via Word). Numbers from facts.json, text from narrative.json.
A source note ends every section; "Assumptions & Method" at the end. Temp file → verify_numbers → final file."""
from __future__ import annotations

import json
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from src.common.config import ROOT
from . import content as C
from .labels import L

T = json.loads((ROOT / "templates" / "theme.json").read_text(encoding="utf-8"))
NAVY = RGBColor.from_string(T["ink"]["primary"].lstrip("#"))
INK2 = RGBColor.from_string(T["ink"]["secondary"].lstrip("#"))


def _shade(cell, hex_color: str):
    tc = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), hex_color.lstrip("#"))
    tc.append(shd)


class Report:
    def __init__(self, data: dict, lang: str, weekly: bool = False):
        self.d, self.lang, self.l = data, lang, L[lang]
        if weekly:   # weekly fixed template: different title
            self.l = {**self.l, "title": "Weekly Summary", "detail": "Fixed-template report"}
        self.doc = Document()
        st = self.doc.styles["Normal"]
        st.font.name, st.font.size = T["font"]["family"], Pt(10.5)
        for name in ("Heading 1", "Heading 2", "Title"):
            self.doc.styles[name].font.color.rgb = NAVY

    def p(self, text, italic=False, size=None, color=None):
        para = self.doc.add_paragraph()
        run = para.add_run(text)
        run.italic = italic
        if size:
            run.font.size = Pt(size)
        if color:
            run.font.color.rgb = color
        return para

    def bullets(self, items, hyp=None):
        for t in items:
            self.doc.add_paragraph(t, style="List Bullet")
        for t in hyp or []:
            para = self.doc.add_paragraph(style="List Bullet")
            r = para.add_run(f"{self.l['hyp']}: {t}")
            r.italic = True

    def table(self, head, body):
        t = self.doc.add_table(rows=1, cols=len(head))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for j, h in enumerate(head):
            c = t.rows[0].cells[j]
            c.text = h
            _shade(c, T["ink"]["primary"])
            r = c.paragraphs[0].runs[0]
            r.font.bold, r.font.color.rgb, r.font.size = True, RGBColor(255, 255, 255), Pt(9)
        for row in body:
            cells = t.add_row().cells
            for j, v in enumerate(row):
                cells[j].text = str(v)
                cells[j].paragraphs[0].runs[0].font.size = Pt(9)
        return t

    def source(self, views: str):
        self.p(f"{self.l['source']}: {views} · {self.l['period']}: {self.d['period']} · {self.l['run']}: {self.d['run_id']}",
               italic=True, size=8, color=INK2)

    def build(self, nar: dict) -> Document:
        d, l, lang = self.d, self.l, self.lang
        f = d["facts"]
        self.doc.add_heading(f"{l['title']} · {f['kpi.last_month'][f'display_{lang}']}", level=0)
        self.p(f"{l['subtitle']} · {l['detail']}", size=11, color=INK2)
        self.p(f"{l['period']}: {d['period']} · {l['run']}: {d['run_id']} · {l['generated']}: {d['generated_at']}",
               size=9, color=INK2)

        self.doc.add_heading(l["summary"], 1); self.bullets(nar["summary"])

        self.doc.add_heading(l["kpi"], 1)
        rows = [[l[k], f[fid][f"display_{lang}"]] for k, fid in
                [("applications", "kpi.applications"), ("defaults", "kpi.defaults"),
                 ("default_rate", "kpi.default_rate"), ("total_credit", "kpi.total_credit")]]
        self.table(["", ""], rows); self.bullets(nar["kpi"])
        head, body = C.grid(d, "kpi_monthly", C.rows_of(d, "kpi_monthly"),
                            ["year_month", "applications", "default_rate"], lang)
        self.table(head, body); self.source("ai.vw_kpi_overall · ai.vw_kpi_monthly")

        self.doc.add_heading(l["segments"], 1); self.bullets(nar["segments"])
        head, body = C.grid(d, "segment_risk", C.top_segments(d), ["dimension", "segment", "applications",
                                                                   "default_rate", "lift"], lang)
        self.table(head, body); self.source("ai.vw_segment_risk")

        self.doc.add_heading(l["thresholds"], 1); self.bullets(nar["thresholds"], nar["hypotheses"].get("thresholds"))
        bands = [r for r in C.rows_of(d, "ratio_bands") if r["band_no"] > 0]
        head, body = C.grid(d, "ratio_bands", bands, ["ratio", "band_label", "applications", "default_rate", "lift"], lang)
        self.table(head, body); self.source("ai.vw_ratio_bands")

        self.doc.add_heading(l["products"], 1); self.bullets(nar["products"])
        head, body = C.grid(d, "product_compare", C.rows_of(d, "product_compare"),
                            ["contract_type", "applications", "share_of_applications", "default_rate", "avg_credit",
                             "credit_to_income_portfolio"], lang)
        self.table(head, body); self.source("ai.vw_product_compare")

        self.doc.add_heading(l["anomalies"], 1); self.bullets(nar["anomalies"], nar["hypotheses"].get("anomalies"))
        head, body = C.grid(d, "anomaly_monthly", C.flagged(d), ["year_month", "metric", "value", "ref_value_6m",
                                                                 "z_score"], lang)
        self.table(head, body); self.source("ai.vw_anomaly_monthly · ai.vw_segment_monthly")

        self.doc.add_heading(l["whatif"], 1); self.bullets(nar["whatif"])
        head, body = C.grid(d, "whatif_ctg125", C.whatif_rows(d), ["max_credit_to_goods", "approval_rate",
                                                                   "approved_default_rate", "share_of_defaults_avoided"], lang)
        self.table(head, body); self.source("ai.usp_whatif_policy")

        self.doc.add_heading(l["history"], 1); self.bullets(nar["history"], nar["hypotheses"].get("history"))
        head, body = C.grid(d, "history_segment_risk", C.top_history(d), ["area", "dimension", "segment",
                                                                          "applications", "default_rate", "lift"], lang)
        self.table(head, body); self.source("ai.vw_history_segment_risk · ai.vw_history_threshold")

        self.doc.add_heading(l["whatif_refusals"], 1)
        self.bullets(nar["whatif_refusals"], nar["hypotheses"].get("whatif_refusals"))
        head, body = C.refusal_grid(d, lang)
        self.table(head, body); self.source("ai.usp_whatif_policy")

        self.doc.add_heading(l["recommendations"], 1); self.bullets(nar["recommendations"])
        self.doc.add_heading(l["method"], 1); self.bullets(l["method_lines"])
        return self.doc


def extract_docx(path: Path) -> list[tuple[str, str]]:
    doc = Document(path)
    texts = [(f"para{i}", p.text) for i, p in enumerate(doc.paragraphs)]
    for ti, t in enumerate(doc.tables):
        texts += [(f"table{ti}", c.text) for r in t.rows for c in r.cells]
    return texts


def build(data: dict, nar: dict, lang: str, out_dir: Path, pdf: bool = False, weekly: bool = False) -> list[Path]:
    from .verify import verify_texts
    out_dir.mkdir(parents=True, exist_ok=True)
    month = data["facts"]["kpi.last_month"]["value"].replace("-", "_")
    final = out_dir / f"credit_risk_{'weekly' if weekly else 'report'}_{month}{'' if lang == 'en' else '_' + lang}.docx"
    tmp = final.with_suffix(".tmp.docx")
    Report(data, lang, weekly).build(nar).save(tmp)
    problems = verify_texts(extract_docx(tmp), data)
    if problems:
        tmp.unlink()
        raise SystemExit("verify_numbers FAILED – docx not produced:\n  " + "\n  ".join(problems[:30]))
    tmp.replace(final)
    out = [final]
    if pdf:
        from docx2pdf import convert       # Word gerekir (Office kurulu)
        convert(str(final), str(final.with_suffix(".pdf")))
        out.append(final.with_suffix(".pdf"))
    return out
