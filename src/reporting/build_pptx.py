"""Deck (10 slides, native PowerPoint charts). Numbers from facts.json, text from narrative.json.
Every slide footer cites the source: view · period · run_id. Temp file → verify_numbers → final file."""
from __future__ import annotations

import json
import re
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Inches, Pt

from src.common.config import ROOT
from . import content as C
from .labels import L, METRIC_NAMES

T = json.loads((ROOT / "templates" / "theme.json").read_text(encoding="utf-8"))
rgb = lambda h: RGBColor.from_string(h.lstrip("#"))  # noqa: E731
NAVY, INK2, MUTED, AMBER = rgb(T["ink"]["primary"]), rgb(T["ink"]["secondary"]), rgb(T["ink"]["muted"]), rgb(T["brand"]["amber"])
BLUE, PAGE, BORDER = rgb(T["categorical"][0]), rgb(T["surface"]["page"]), rgb(T["surface"]["border"])
FONT, FONT_T = T["font"]["family"], T["font"]["title"]
W, H = Inches(13.333), Inches(7.5)


class Deck:
    def __init__(self, data: dict, lang: str):
        self.d, self.lang, self.l = data, lang, L[lang]
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = W, H
        self.blank = self.prs.slide_layouts[6]

    # ---------- building blocks
    def _text(self, slide, x, y, w, h, text, size=14, bold=False, color=NAVY, font=FONT, align=None):
        tb = slide.shapes.add_textbox(x, y, w, h)
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = text
        p.font.size, p.font.bold, p.font.color.rgb, p.font.name = Pt(size), bold, color, font
        if align:
            p.alignment = align
        return tf

    def slide(self, title: str, sources: str):
        s = self.prs.slides.add_slide(self.blank)
        bar = s.shapes.add_shape(1, 0, 0, W, Inches(0.12))       # amber top strip
        bar.fill.solid(); bar.fill.fore_color.rgb = AMBER; bar.line.fill.background()
        self._text(s, Inches(0.5), Inches(0.3), Inches(12.3), Inches(0.8), title, 26, True, NAVY, FONT_T)
        foot = f"{self.l['source']}: {sources} · {self.l['period']}: {self.d['period']} · {self.l['run']}: {self.d['run_id']}"
        self._text(s, Inches(0.5), Inches(7.05), Inches(12.3), Inches(0.3), foot, 9, False, MUTED)
        return s

    def bullets(self, s, items, x, y, w, h, size=15, hyp=None):
        tf = s.shapes.add_textbox(x, y, w, h).text_frame
        tf.word_wrap = True
        first = True
        for t in items:
            p = tf.paragraphs[0] if first else tf.add_paragraph()
            first = False
            p.text = "• " + t
            p.font.size, p.font.color.rgb, p.font.name = Pt(size), NAVY, FONT
            p.space_after = Pt(8)
        for t in hyp or []:
            p = tf.add_paragraph()
            p.text = f"{self.l['hyp']}: {t}"
            p.font.size, p.font.italic, p.font.color.rgb, p.font.name = Pt(size - 2), True, INK2, FONT
        return tf

    def table(self, s, head, body, x, y, w, row_h=Inches(0.36), size=11):
        num = re.compile(r"^[%-]?[\d.,]+(%|bn| pp| puan| mlr|M| mn)?$")
        numeric_cols = [all(num.match(str(r[j])) for r in body) for j in range(len(head))]
        shp = s.shapes.add_table(len(body) + 1, len(head), x, y, w, row_h * (len(body) + 1))
        tbl = shp.table
        for j, h in enumerate(head):
            c = tbl.cell(0, j)
            c.text = h
            c.fill.solid(); c.fill.fore_color.rgb = NAVY
            para = c.text_frame.paragraphs[0]
            para.font.size, para.font.bold, para.font.color.rgb = Pt(size), True, RGBColor(255, 255, 255)
        for i, row in enumerate(body, 1):
            for j, v in enumerate(row):
                c = tbl.cell(i, j)
                c.text = str(v)
                c.fill.solid(); c.fill.fore_color.rgb = RGBColor(255, 255, 255) if i % 2 else PAGE
                para = c.text_frame.paragraphs[0]
                para.font.size, para.font.color.rgb = Pt(size), NAVY
                if numeric_cols[j]:                                    # numeric columns right-aligned
                    para.alignment = PP_ALIGN.RIGHT
        return tbl

    def chart(self, s, kind, cats, series: dict, x, y, w, h, fmt="0%", start_zero=True, labels=False,
              label_unit="rate", hide_axis=False):
        """Data labels are written in Python in the same format as the tables (Office swaps the decimal separator
        in a number format for the Windows setting). Axis without decimals ('0%') or hidden (if every bar is labelled)."""
        cd = CategoryChartData()
        cd.categories = cats
        for name, vals in series.items():
            cd.add_series(name, vals)
        ch = s.shapes.add_chart(kind, x, y, w, h, cd).chart
        ch.font.size, ch.font.name = Pt(10), FONT
        ch.has_legend = len(series) > 1
        if ch.has_legend:
            ch.legend.position, ch.legend.include_in_layout = XL_LEGEND_POSITION.TOP, False
        va = ch.value_axis
        va.tick_labels.number_format, va.tick_labels.number_format_is_linked = fmt, False
        va.has_major_gridlines = not hide_axis
        if not hide_axis:
            va.major_gridlines.format.line.color.rgb = BORDER
        va.visible = not hide_axis
        if start_zero:
            va.minimum_scale = 0
        for i, plot_series in enumerate(ch.plots[0].series):
            color = rgb(T["categorical"][i % len(T["categorical"])])
            if kind == XL_CHART_TYPE.LINE:
                plot_series.format.line.color.rgb, plot_series.format.line.width, plot_series.smooth = color, Pt(2.25), False
            else:
                plot_series.format.fill.solid(); plot_series.format.fill.fore_color.rgb = color
        if labels:
            for plot_series, vals in zip(ch.plots[0].series, series.values()):
                for i, v in enumerate(vals):
                    tf = plot_series.points[i].data_label.text_frame
                    tf.text = C.display(v, label_unit, self.lang)
                    tf.paragraphs[0].font.size, tf.paragraphs[0].font.color.rgb = Pt(10), NAVY
        return ch

    def kpi_tile(self, s, x, label, fid):
        box = s.shapes.add_shape(1, x, Inches(1.3), Inches(2.9), Inches(1.2))
        box.fill.solid(); box.fill.fore_color.rgb = PAGE; box.line.color.rgb = BORDER
        self._text(s, x + Inches(0.15), Inches(1.35), Inches(2.6), Inches(0.4), label, 12, False, INK2)
        self._text(s, x + Inches(0.15), Inches(1.7), Inches(2.6), Inches(0.7),
                   self.d["facts"][fid][f"display_{self.lang}"], 26, True, NAVY, FONT_T)

    # ---------- slaytlar
    def build(self, nar: dict) -> Presentation:
        d, l, lang, f = self.d, self.l, self.lang, self.d["facts"]
        fx = lambda fid: f[fid][f"display_{lang}"]  # noqa: E731

        # 1 Kapak
        s = self.prs.slides.add_slide(self.blank)
        bg = s.shapes.add_shape(1, 0, 0, W, H); bg.fill.solid(); bg.fill.fore_color.rgb = NAVY; bg.line.fill.background()
        bar = s.shapes.add_shape(1, Inches(0.8), Inches(3.55), Inches(1.6), Inches(0.08))
        bar.fill.solid(); bar.fill.fore_color.rgb = AMBER; bar.line.fill.background()
        self._text(s, Inches(0.8), Inches(2.2), Inches(11), Inches(1.2), f"{l['title']} · {fx('kpi.last_month')}",
                   40, True, RGBColor(255, 255, 255), FONT_T)
        self._text(s, Inches(0.8), Inches(3.8), Inches(11), Inches(0.5), l["subtitle"], 18, False, RGBColor(220, 226, 235))
        self._text(s, Inches(0.8), Inches(6.6), Inches(11), Inches(0.4),
                   f"{l['period']}: {d['period']} · {l['run']}: {d['run_id']}", 11, False, RGBColor(180, 190, 205))

        # 2 Summary
        s = self.slide(l["summary"], "ai.vw_kpi_overall · ai.vw_anomaly_monthly · ai.usp_whatif_policy")
        self.bullets(s, nar["summary"], Inches(0.6), Inches(1.3), Inches(12), Inches(5.5), 18)

        # 3 KPI
        s = self.slide(l["kpi"], "ai.vw_kpi_overall · ai.vw_kpi_monthly")
        for i, (lab, fid) in enumerate([("applications", "kpi.applications"), ("default_rate", "kpi.default_rate"),
                                        ("defaults", "kpi.defaults"), ("total_credit", "kpi.total_credit")]):
            self.kpi_tile(s, Inches(0.5 + i * 3.1), l[lab], fid)
        m = C.rows_of(d, "kpi_monthly")
        self.chart(s, XL_CHART_TYPE.LINE, [r["year_month"] for r in m], {l["default_rate"]: [r["default_rate"] for r in m]},
                   Inches(0.5), Inches(2.75), Inches(7.6), Inches(4.2))
        self.bullets(s, nar["kpi"], Inches(8.4), Inches(2.8), Inches(4.5), Inches(4.1), 13)

        # 4 Segment
        s = self.slide(l["segments"], "ai.vw_segment_risk")
        top = C.top_segments(d)
        self.chart(s, XL_CHART_TYPE.BAR_CLUSTERED, [f"{r['dimension']}: {r['segment']}" for r in reversed(top)],
                   {l["lift"]: [r["lift"] for r in reversed(top)]}, Inches(0.5), Inches(1.3), Inches(7.4), Inches(3.2),
                   labels=True, label_unit="ratio", hide_axis=True)
        head, body = C.grid(d, "segment_risk", top, ["dimension", "segment", "applications", "default_rate", "lift"], lang)
        self.table(s, head, body, Inches(0.5), Inches(4.7), Inches(7.4), size=10)
        self.bullets(s, nar["segments"], Inches(8.2), Inches(1.3), Inches(4.7), Inches(5.5), 13)

        # 5 Thresholds
        s = self.slide(l["thresholds"], "ai.vw_ratio_bands")
        b = C.ctg_bands(d)
        self.chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, [r["band_label"] for r in b], {l["lift"]: [r["lift"] for r in b]},
                   Inches(0.5), Inches(1.3), Inches(7.4), Inches(3.6), labels=True, label_unit="ratio", hide_axis=True)
        head, body = C.grid(d, "ratio_bands", b, ["band_label", "applications", "default_rate", "lift"], lang)
        self.table(s, head, body, Inches(0.5), Inches(5.0), Inches(7.4), row_h=Inches(0.3), size=10)
        self.bullets(s, nar["thresholds"], Inches(8.2), Inches(1.3), Inches(4.7), Inches(5.5), 13,
                     hyp=nar["hypotheses"].get("thresholds"))

        # 6 Products
        s = self.slide(l["products"], "ai.vw_product_compare · ai.vw_kpi_monthly")
        head, body = C.grid(d, "product_compare", C.rows_of(d, "product_compare"),
                            ["contract_type", "applications", "share_of_applications", "default_rate", "avg_credit",
                             "credit_to_income_portfolio"], lang)
        self.table(s, head, body, Inches(0.5), Inches(1.3), Inches(12.3), size=12)
        self.chart(s, XL_CHART_TYPE.LINE, [r["year_month"] for r in m],
                   {METRIC_NAMES[lang]["revolving_share"]: [r["revolving_share"] for r in m]},
                   Inches(0.5), Inches(2.8), Inches(7.4), Inches(4.1))
        self.bullets(s, nar["products"], Inches(8.2), Inches(2.8), Inches(4.7), Inches(4.1), 13)

        # 7 Anomaliler
        s = self.slide(l["anomalies"], "ai.vw_anomaly_monthly · ai.vw_segment_monthly")
        head, body = C.grid(d, "anomaly_monthly", C.flagged(d), ["year_month", "metric", "value", "ref_value_6m", "z_score"], lang)
        self.table(s, head, body, Inches(0.5), Inches(1.3), Inches(7.4), size=11)
        self.bullets(s, nar["anomalies"], Inches(8.2), Inches(1.3), Inches(4.7), Inches(5.5), 13,
                     hyp=nar["hypotheses"].get("anomalies"))

        # 8 What-if
        s = self.slide(l["whatif"], "ai.usp_whatif_policy")
        wr = C.whatif_rows(d)
        head, body = C.grid(d, "whatif_ctg125", wr, ["max_credit_to_goods", "approval_rate", "approved_default_rate",
                                                     "share_of_defaults_avoided"], lang)
        self.table(s, head, body, Inches(0.5), Inches(1.3), Inches(7.4), size=12)
        # Two rates on different scales → two separate charts (not on one axis)
        cats = [r["max_credit_to_goods"] for r in wr]
        cats = [C.display(c, "ratio", lang) for c in cats]
        self.chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, cats, {l["cols"]["approval_rate"]: [r["approval_rate"] for r in wr]},
                   Inches(0.5), Inches(3.3), Inches(3.6), Inches(3.6), labels=True, hide_axis=True)
        self.chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, cats,
                   {l["cols"]["approved_default_rate"]: [r["approved_default_rate"] for r in wr]},
                   Inches(4.3), Inches(3.3), Inches(3.6), Inches(3.6), labels=True, hide_axis=True)
        self.bullets(s, nar["whatif"], Inches(8.2), Inches(1.3), Inches(4.7), Inches(5.5), 13)

        # 9 Credit history (v2)
        s = self.slide(l["history"], "ai.vw_history_segment_risk · ai.vw_history_threshold · ai.vw_feature_build_status")
        top = C.top_history(d)
        self.chart(s, XL_CHART_TYPE.BAR_CLUSTERED, [f"{r['dimension']}: {r['segment']}" for r in reversed(top)],
                   {l["lift"]: [r["lift"] for r in reversed(top)]}, Inches(0.5), Inches(1.3), Inches(7.4), Inches(3.2),
                   labels=True, label_unit="ratio", hide_axis=True)
        head, body = C.grid(d, "history_segment_risk", top, ["dimension", "segment", "applications", "default_rate",
                                                             "lift"], lang)
        self.table(s, head, body, Inches(0.5), Inches(4.7), Inches(7.4), size=10)
        self.bullets(s, nar["history"], Inches(8.2), Inches(1.3), Inches(4.7), Inches(5.5), 13,
                     hyp=nar["hypotheses"].get("history"))

        # 10 What-if: refusal limit (v2)
        s = self.slide(l["whatif_refusals"], "ai.usp_whatif_policy")
        head, body = C.refusal_grid(d, lang)
        self.table(s, head, body, Inches(0.5), Inches(1.3), Inches(7.4), size=11)
        alone = [r for r in C.refusal_rows(d) if r["max_credit_to_goods"] is None]   # refusal rule only
        cats = [C.display(r["max_prev_refusals_2y"], "count", lang) for r in alone]
        for i, c in enumerate(["approval_rate", "approved_default_rate"]):
            self.chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, cats, {l["cols"][c]: [r[c] for r in alone]},
                       Inches(0.5 + i * 3.8), Inches(3.6), Inches(3.6), Inches(3.3), labels=True, hide_axis=True)
        self.bullets(s, nar["whatif_refusals"], Inches(8.2), Inches(1.3), Inches(4.7), Inches(5.5), 13,
                     hyp=nar["hypotheses"].get("whatif_refusals"))

        # 11 Recommendations
        s = self.slide(l["recommendations"], "facts.json")
        self.bullets(s, nar["recommendations"], Inches(0.6), Inches(1.3), Inches(12), Inches(5.5), 17)

        # 12 Method
        s = self.slide(l["method"], "docs/simulation.md · DATA_DICTIONARY.md")
        self.bullets(s, l["method_lines"], Inches(0.6), Inches(1.3), Inches(12), Inches(5.5), 13)
        return self.prs


def extract_pptx(path: Path) -> tuple[list[tuple[str, str]], list[float]]:
    """For verify: all texts (shapes, tables, chart categories) + chart values."""
    texts, numbers = [], []
    for i, slide in enumerate(Presentation(path).slides, 1):
        for sh in slide.shapes:
            loc = f"slide{i}"
            if sh.has_text_frame:
                texts.append((loc, sh.text_frame.text))
            if sh.has_table:
                for r in sh.table.rows:
                    for c in r.cells:
                        texts.append((loc + ":table", c.text))
            if sh.has_chart:
                for p in sh.chart.plots:
                    texts += [(loc + ":chart", str(c)) for c in p.categories]
                    for se in p.series:
                        texts.append((loc + ":chart", se.name))
                        numbers += [float(v) for v in se.values if v is not None]
                        for i in range(len(se.values)):
                            dl = se.points[i].data_label
                            if dl.has_text_frame:
                                texts.append((loc + ":label", dl.text_frame.text))
    return texts, numbers


def build(data: dict, nar: dict, lang: str, out_dir: Path) -> Path:
    from .verify import Allowed, verify_texts
    out_dir.mkdir(parents=True, exist_ok=True)
    month = data["facts"]["kpi.last_month"]["value"].replace("-", "_")
    final = out_dir / f"credit_risk_review_{month}{'' if lang == 'en' else '_' + lang}.pptx"
    tmp = final.with_suffix(".tmp.pptx")
    Deck(data, lang).build(nar).save(tmp)
    texts, numbers = extract_pptx(tmp)
    allowed = Allowed(data)
    problems = verify_texts(texts, data) + [f"chart value {x} not in facts.json" for x in numbers
                                            if not allowed.number_ok(x)]
    if problems:
        tmp.unlink()
        raise SystemExit("verify_numbers FAILED – pptx not produced:\n  " + "\n  ".join(problems[:30]))
    tmp.replace(final)
    return final
