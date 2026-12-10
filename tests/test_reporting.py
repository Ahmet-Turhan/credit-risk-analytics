"""Reporting: formatting, verify_numbers catching a changed number, collecting facts from the test DB."""
import pytest
from openpyxl import load_workbook

from src.common.secrets import has_secret
from src.reporting import build_xlsx
from src.reporting.fmt import display
from src.reporting.verify import verify_texts, verify_xlsx
from tests.conftest import make_rows
from tests.test_pipeline_db import _inbox_file, db  # noqa: F401
from src.pipeline.load import process_file


@pytest.mark.parametrize("v,u,en,tr", [
    (307511, "count", "307,511", "307.511"), (0.080729, "rate", "8.07%", "%8,07"),
    (1.5134, "ratio", "1.51", "1,51"), (184207084195.5, "amount", "184.2bn", "184,2 mlr"),
    (29.16, "z", "29.2", "29,2"), (0.006453, "pp", "0.65 pp", "0,65 puan"), (None, "rate", "n/a", "yok")])
def test_display(v, u, en, tr):
    assert display(v, u, "en") == en and display(v, u, "tr") == tr


def _data():
    facts = {}
    for fid, v, u in [("kpi.applications", 1000, "count"), ("kpi.default_rate", 0.08, "rate"),
                      ("kpi.last_month", "2026-01", "text"), ("kpi.first_month", "2026-01", "text")]:
        facts[fid] = {"id": fid, "value": v, "unit": u, "display_en": display(v, u, "en"),
                      "display_tr": display(v, u, "tr"), "source_view": "ai.vw_kpi_overall",
                      "query": "SELECT * FROM ai.vw_kpi_overall", "period": "2026-01", "run_id": "r1",
                      "generated_at": "2026-01-31T00:00:00"}
    table = {"source_view": "ai.x", "query": "SELECT 1", "columns": ["year_month", "applications", "default_rate"],
             "units": ["text", "count", "rate"], "rows": [["2026-01", 1000, 0.08]]}
    return {"run_id": "r1", "generated_at": "2026-01-31T00:00:00", "period": "2026-01", "notes": [],
            "facts": facts, "tables": {k: table for _, k, _ in build_xlsx.SHEETS}}


def test_xlsx_passes_then_tampering_is_caught(tmp_path):
    path = build_xlsx.build(_data(), out_dir=tmp_path)
    assert verify_xlsx(path, _data()) == []
    wb = load_workbook(path)
    ws = wb["Monthly Trend"]
    ws["C5"] = 0.0812                      # change the number
    ws["A30"] = "Default rate rose to 9.99%"  # text with an invented number
    wb.save(path)
    problems = verify_xlsx(path, _data())
    assert any("0.0812" in p for p in problems) and any("'9.99'" in p for p in problems)


def test_formula_is_rejected(tmp_path):
    path = build_xlsx.build(_data(), out_dir=tmp_path)
    wb = load_workbook(path)
    wb["Monthly Trend"]["E5"] = "=B5*2"
    wb.save(path)
    assert any("formula" in p for p in verify_xlsx(path, _data()))


def test_texts_allow_facts_and_constants():
    texts = [("s1", "Default rate 8.07% vs lift ≥ 1.25 on 1,000 applications"), ("s2", "TR: %8,07 temerrüt")]
    data = _data()
    data["facts"]["kpi.default_rate"].update(value=0.0807, display_en="8.07%", display_tr="%8,07")
    assert verify_texts(texts, data) == []
    assert verify_texts([("s3", "Default rate 8.1%")], data) == ["s3: '8.1' (metin: 'Default rate 8.1%')"]


@pytest.mark.skipif(not has_secret("claude_reader"), reason="no claude_reader password")
def test_collect_from_test_db(db, small_limits):
    from src.reporting.facts import Collector
    r = process_file(_inbox_file(small_limits, make_rows(100, 1, "2026-01")))
    assert r.status == "SUCCESS", r.message
    data = Collector().collect()
    assert data["facts"]["kpi.applications"]["value"] == 100
    assert data["facts"]["kpi.default_rate"]["display_en"] == "10.00%"
    assert data["facts"]["whatif.ctg125.applications"]["source_view"] == "ai.usp_whatif_policy"
    # v2: refusal scenarios in their own tables (v1 what-if slide unchanged), history views and build status
    assert "whatifr_ref2" in data["tables"] and not any(k.startswith("whatif_ref") for k in data["tables"])
    f = data["facts"]
    assert f["whatif.ref2.rejected_non_defaults"]["value"] == f["whatif.ref2.rejected"]["value"] -         f["whatif.ref2.defaults_avoided"]["value"]
    assert f["hist.feature_sets"]["source_view"] == "ai.vw_feature_build_status"
    assert "history_segment_risk" in data["tables"] and "history_threshold" in data["tables"]
    assert all(f["query"] and f["run_id"] == data["run_id"] for f in data["facts"].values())


def test_narrative_rejects_handwritten_numbers_and_unknown_facts(tmp_path):
    import json
    from src.reporting.narrative import NarrativeError, load as load_narrative
    facts = _data()["facts"]
    good = {"sections": {"summary": ["Default rate {kpi.default_rate} on {kpi.applications} applications; lift 1.25 rule."]},
            "hypotheses": {"anomalies": ["Maybe a campaign."]}}
    (tmp_path / "narrative.json").write_text(json.dumps(good), encoding="utf-8")
    out = load_narrative(tmp_path, "en", facts)
    assert out["summary"] == ["Default rate 8.00% on 1,000 applications; lift 1.25 rule."]
    for bad in ({"sections": {"summary": ["Default rate is 8.4% this month"]}},
                {"sections": {"summary": ["Rate {kpi.not_a_fact}"]}}):
        (tmp_path / "narrative.json").write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(NarrativeError):
            load_narrative(tmp_path, "en", facts)
