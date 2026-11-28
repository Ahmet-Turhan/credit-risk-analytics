"""Raporlama komutları:
  python -m src.reporting collect                       ai.* → reports/<run_id>/facts.json
  python -m src.reporting build --xlsx                  son facts.json → reports/excel/…xlsx (verify dahil)
  python -m src.reporting build --pptx --docx [--pdf] [--lang tr]
                                                        son run'ın facts.json + narrative.json → reports/<run_id>/
  python -m src.reporting verify <dosya>                xlsx/pptx/docx'i son facts.json ile doğrular
  python -m src.reporting weekly [--no-send]           haftalık sabit şablonlu özet (xlsx + PDF) → Mail B
  python -m src.reporting lint                          son run'ın narrative.json'unu kontrol eder (elle sayı, bilinmeyen olgu)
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
        print(f"facts.json: {p} · {len(d['facts'])} olgu · {len(d['tables'])} tablo · dönem {d['period']}")
        return 0
    if cmd == "weekly":
        from .weekly import build as weekly
        for p in weekly(send="--no-send" not in args):
            print("Haftalık:", p)
        return 0
    if cmd in ("build", "lint"):
        fpath = facts.latest_facts()
        data, run_dir = facts.load(fpath), fpath.parent
        if "--xlsx" in args:
            from .build_xlsx import build
            print("Excel:", build(data), "(verify_numbers geçti)")
        if cmd == "lint" or "--pptx" in args or "--docx" in args:
            from .narrative import load as load_narrative
            nar = load_narrative(run_dir, lang, data["facts"])
            if cmd == "lint":
                print(f"narrative ({lang}): GEÇTİ – {sum(len(v) for v in nar.values())} cümle")
            if "--pptx" in args:
                from .build_pptx import build as build_pptx
                print("Sunum:", build_pptx(data, nar, lang, run_dir), "(verify_numbers geçti)")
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
        print("verify_numbers:", "GEÇTİ" if not problems else "BAŞARISIZ\n  " + "\n  ".join(problems))
        return 1 if problems else 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main())
