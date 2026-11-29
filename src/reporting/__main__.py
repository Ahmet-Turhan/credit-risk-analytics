"""Reporting commands:
  python -m src.reporting collect                       ai.* → reports/<run_id>/facts.json
  python -m src.reporting build --xlsx                  latest facts.json → reports/excel/…xlsx (incl. verify)
  python -m src.reporting build --pptx --docx [--pdf] [--lang tr]
                                                        latest run's facts.json + narrative.json → reports/<run_id>/
  python -m src.reporting verify <file>                 checks an xlsx/pptx/docx against the latest facts.json
  python -m src.reporting weekly [--no-send]           weekly fixed-template summary (xlsx + PDF) → Mail B
  python -m src.reporting lint                          checks the latest run's narrative.json (typed numbers, unknown facts)
"""
import sys
from pathlib import Path

from . import facts


def main() -> int:
    args = sys.argv[1:]
    cmd = args[0] if args else ""
    lang = args[args.index("--lang") + 1] if "--lang" in args else "en"
    if cmd == "collect":
        p = facts.collect()
        d = facts.load(p)
        print(f"facts.json: {p} · {len(d['facts'])} facts · {len(d['tables'])} tables · period {d['period']}")
        return 0
    if cmd == "weekly":
        from .weekly import build as weekly
        for p in weekly(send="--no-send" not in args):
            print("Weekly:", p)
        return 0
    if cmd in ("build", "lint"):
        fpath = facts.latest_facts()
        data, run_dir = facts.load(fpath), fpath.parent
        if "--xlsx" in args:
            from .build_xlsx import build
            print("Excel:", build(data), "(verify_numbers passed)")
        if cmd == "lint" or "--pptx" in args or "--docx" in args:
            from .narrative import load as load_narrative
            nar = load_narrative(run_dir, lang, data["facts"])
            if cmd == "lint":
                print(f"narrative ({lang}): PASSED – {sum(len(v) for v in nar.values())} sentences")
            if "--pptx" in args:
                from .build_pptx import build as build_pptx
                print("Deck:", build_pptx(data, nar, lang, run_dir), "(verify_numbers passed)")
            if "--docx" in args:
                from .build_docx import build as build_docx
                for p in build_docx(data, nar, lang, run_dir, pdf="--pdf" in args):
                    print("Rapor:", p)
        return 0
    if cmd == "verify" and len(args) > 1:
        from .verify import verify_texts, verify_xlsx
        path, data = Path(args[1]), facts.load()
        if path.suffix == ".xlsx":
            problems = verify_xlsx(path, data)
        elif path.suffix == ".pptx":
            from .build_pptx import extract_pptx
            from .verify import Allowed
            texts, nums = extract_pptx(path)
            allowed = Allowed(data)
            problems = verify_texts(texts, data) + [f"chart {x}" for x in nums if not allowed.number_ok(x)]
        else:
            from .build_docx import extract_docx
            problems = verify_texts(extract_docx(path), data)
        print("verify_numbers:", "PASSED" if not problems else "FAILED\n  " + "\n  ".join(problems))
        return 1 if problems else 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main())
