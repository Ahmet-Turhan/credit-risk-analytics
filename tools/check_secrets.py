"""Commit/push öncesi gizli bilgi ve lisanslı veri taraması (PLAN 8, D-018).
  python tools/check_secrets.py            staged dosyalar (pre-commit hook bunu çalıştırır)
  python tools/check_secrets.py --all      takip edilen tüm dosyalar
  python tools/check_secrets.py --history  tüm commit geçmişindeki her dosya sürümü (push öncesi)
Bulgu varsa çıkış kodu 1 → commit durur. Bulgu metni yazılmaz, sadece dosya:satır ve kural adı.
"""
from __future__ import annotations

import re
import subprocess
import sys

# Yasak dosyalar: lisanslı veri, yedek, Power BI önbelleği, yerel ayar
BLOCKED_PATH = [
    (re.compile(r"(^|/)data/(?!.*\.gitkeep$)"), "data/ altında dosya"),
    (re.compile(r"\.(csv|zip|bak|pbix|abf|parquet|xlsx|pptx|docx|pdf)$", re.I), "veri/çıktı dosyası"),
    (re.compile(r"(^|/)\.env(\.|$)"), ".env dosyası"),
    (re.compile(r"\.local\.[a-z]+$"), "yerel (*.local.*) dosya"),
    (re.compile(r"(^|/)(reports|backups|logs)/(?!\.gitkeep$)"), "çıktı klasörü"),
    (re.compile(r"\.pbi/(cache\.abf|localSettings\.json)$"), "Power BI önbelleği"),
]
ALLOWED_PATH = [re.compile(r"^tests/fixtures/.*\.csv$"), re.compile(r"^docs/images/.*\.pdf$")]

# Yasak içerik kalıpları
CONTENT = [
    (re.compile(r"[A-Za-z0-9._%+-]+@(?!example\.com|anthropic\.com|users\.noreply\.github\.com)"
                r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"), "e-posta adresi"),
    (re.compile(r"(?i)(password|passwd|pwd|secret|api[_-]?key|token)\s*[=:]\s*['\"][^'\"\s]{6,}['\"]"), "şifre ataması"),
    (re.compile(r"(?i)\bPWD=[^;{\s]{4,}"), "bağlantı dizesinde şifre"),
    (re.compile(r"sk-ant-[A-Za-z0-9_-]{10,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}"), "API anahtarı"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "özel anahtar"),
]
SELF = "tools/check_secrets.py"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          check=True).stdout


def check_path(path: str) -> list[str]:
    if any(a.search(path) for a in ALLOWED_PATH):
        return []
    return [f"{path}: {why}" for rx, why in BLOCKED_PATH if rx.search(path)]


def check_text(path: str, text: str) -> list[str]:
    if path == SELF or path.startswith("tests/test_check_secrets"):
        return []
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        out += [f"{path}:{i}: {why}" for rx, why in CONTENT if rx.search(line)]
    return out


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "--staged"
    problems: list[str] = []
    if mode == "--history":
        # her commit'teki her dosya sürümü (blob) – geçmişte kalmış sızıntıyı da yakalar
        seen = set()
        for line in git("rev-list", "--all", "--objects").splitlines():
            sha, _, path = line.partition(" ")
            if not path or sha in seen:
                continue
            seen.add(sha)
            if git("cat-file", "-t", sha).strip() != "blob":
                continue
            problems += check_path(path)
            problems += check_text(path, git("cat-file", "-p", sha))
    else:
        files = (git("ls-files") if mode == "--all" else
                 git("diff", "--cached", "--name-only", "--diff-filter=ACMR")).splitlines()
        for path in files:
            problems += check_path(path)
            show = git("show", f":{path}") if mode == "--staged" else open(path, encoding="utf-8",
                                                                           errors="replace").read()
            problems += check_text(path, show)
    problems = sorted(set(problems))
    if problems:
        print("check_secrets: DURDURULDU\n  " + "\n  ".join(problems))
        return 1
    print(f"check_secrets: temiz ({mode})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
