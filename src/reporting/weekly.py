"""Weekly fixed-template summary (Mail B): collect facts → template narrative → xlsx + docx/PDF (incl. verify) → mail.
Claude is not used; nothing is interpreted, current facts are only placed into the template."""
from __future__ import annotations

import json
from pathlib import Path

from src.common.config import ROOT
from src.common.log import get_logger
from src.common.mail import send_safe

from . import facts

log = get_logger()
TEMPLATE = ROOT / "templates" / "narrative_weekly_en.json"


def write_narrative(data: dict, run_dir: Path) -> Path:
    """Writes the template to the run folder as narrative.json ({lastm.X} → month.<last month>.X)."""
    t = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    last = "month." + data["facts"]["kpi.last_month"]["value"].replace("-", "_") + "."
    sections = {s: [x.replace("{lastm.", "{" + last) for x in xs] for s, xs in t["sections"].items()}
    out = {"run_id": data["run_id"], "lang": "en", "kind": "weekly", "sections": sections,
           "hypotheses": t.get("hypotheses", {})}
    p = run_dir / "narrative.json"
    p.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    return p


def build(send: bool = True) -> list[Path]:
    from .build_docx import build as build_docx
    from .build_xlsx import build as build_xlsx
    from .narrative import load as load_narrative

    fpath = facts.collect()
    data, run_dir = facts.load(fpath), fpath.parent
    write_narrative(data, run_dir)
    nar = load_narrative(run_dir, "en", data["facts"])          # lint + doldurma
    xlsx = build_xlsx(data, out_dir=run_dir)                     # runs verify_numbers
    docs = build_docx(data, nar, "en", run_dir, pdf=True, weekly=True)        # runs verify_numbers
    files = [xlsx, docs[-1]]                                     # Excel + PDF
    log.info("Weekly summary ready: %s", [p.name for p in files])
    if send:
        f = data["facts"]
        body = "\n".join([
            f"Weekly credit risk summary – latest month {f['kpi.last_month']['display_en']}.",
            "", *[f"- {s}" for s in nar["summary"]], "",
            "Attached: Excel summary (snapshot, no formulas) and PDF report.",
            f"run_id {data['run_id']} · every number comes from facts.json and passed verify_numbers.",
            "Application dates are simulated (docs/simulation.md).",
            "", "Automatic message from credit-risk-analytics (Mail B)."])
        send_safe(f"Weekly summary – {f['kpi.last_month']['display_en']}", body, files)
    return files
