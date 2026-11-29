"""check_secrets: yasak dosya ve içerik kalıpları yakalanıyor, normal metin geçiyor."""
from tools.check_secrets import check_path, check_text


def test_blocked_paths():
    for p in ["data/source/application_train.csv", "data/archive/2026/x.csv", "backups/db.bak",
              "powerbi/CreditRisk.SemanticModel/.pbi/cache.abf", "config/mail.local.toml", ".env",
              "reports/20261129/facts.json", "report.pbix"]:
        assert check_path(p), p


def test_allowed_paths():
    for p in ["data/inbox/.gitkeep", "tests/fixtures/sample.csv", "src/common/mail.py", "config/settings.toml"]:
        assert check_path(p) == [], p


def test_content_patterns():
    user, dom = "someone", "gmail.com"
    assert check_text("a.py", f"to = '{user}@{dom}'")
    assert check_text("a.py", 'password = "' + "hunter2abc" + '"')
    assert check_text("a.py", "DRIVER=x;PWD=" + "Secr3tValue;")
    assert check_text("a.py", "key = sk-ant-" + "abcdefghijklmnop")


def test_clean_text_passes():
    for t in ["Data from each file is loaded once.", "Co-Authored-By: Claude <noreply@anthropic.com>",
              "allowed@example.com", "password = get_secret('gmail')", "PWD={pwd}"]:
        assert check_text("a.py", t) == [], t
