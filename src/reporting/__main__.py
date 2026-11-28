"""Raporlama komutları:
  python -m src.reporting collect            ai.* → reports/<run_id>/facts.json
  python -m src.reporting build --xlsx       son facts.json → reports/excel/credit_risk_summary_YYYY_MM.xlsx (verify dahil)
  python -m src.reporting verify <dosya>     bir çıktıyı son facts.json ile doğrular
"""
import sys
from pathlib import Path

from . import facts


def main() -> int:
    args = sys.argv[1:]
    cmd = args[0] if args else ""
    if cmd == "collect":
        p = facts.collect()
        d = facts.load(p)
        print(f"facts.json: {p} · {len(d['facts'])} olgu · {len(d['tables'])} tablo · dönem {d['period']}")
        return 0
    if cmd == "build":
        data = facts.load()
        if "--xlsx" in args:
            from .build_xlsx import build
            print("Excel:", build(data), "(verify_numbers geçti)")
        return 0
    if cmd == "verify" and len(args) > 1:
        from .verify import verify_xlsx
        problems = verify_xlsx(Path(args[1]), facts.load())
        print("verify_numbers:", "GEÇTİ" if not problems else "BAŞARISIZ\n  " + "\n  ".join(problems))
        return 1 if problems else 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main())
