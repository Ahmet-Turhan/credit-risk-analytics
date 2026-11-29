"""Mail B: allowlist enforced, attachments, errors never stop the pipeline. No real SMTP connection (fake SMTP)."""
import pytest

from src.common import mail
from src.pipeline import notify
from src.pipeline.load import Result

OK = "allowed@example.com"


@pytest.fixture
def fake(tmp_path, monkeypatch):
    allow = tmp_path / "allow.txt"
    allow.write_text(f"# yorum\n{OK}\n", encoding="utf-8")
    cfg = tmp_path / "mail.local.toml"
    cfg.write_text(f'sender = "{OK}"\n', encoding="utf-8")
    monkeypatch.setattr(mail, "ALLOWLIST", allow)
    monkeypatch.setattr(mail, "LOCAL_CFG", cfg)
    monkeypatch.setattr(mail, "get_secret", lambda name: "not-a-real-secret")
    monkeypatch.delenv("CRA_MAIL_DISABLED", raising=False)
    sent = []

    class SMTP:
        def __init__(self, host, port, timeout): self.host = host
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self, context): pass
        def login(self, user, pw): assert pw == "not-a-real-secret"
        def send_message(self, msg): sent.append(msg)

    monkeypatch.setattr(mail.smtplib, "SMTP", SMTP)
    return sent


def test_rejects_address_not_in_allowlist(fake):
    with pytest.raises(mail.MailRejected):
        mail.send("x", "y", to=["stranger@example.com"])
    with pytest.raises(mail.MailRejected):
        mail.send("x", "y", to=[OK, "stranger@example.com"])   # if even one is outside the list, send nothing
    assert fake == []


def test_sends_with_attachment_to_allowlist(fake, tmp_path):
    att = tmp_path / "report.pdf"
    att.write_bytes(b"%PDF-1.4 test")
    assert mail.send("Hello", "body", [att]) is True
    msg = fake[0]
    assert msg["To"] == OK and msg["Subject"].endswith("Hello")
    files = [p.get_filename() for p in msg.iter_attachments()]
    assert files == ["report.pdf"]


def test_missing_attachment_rejected(fake, tmp_path):
    with pytest.raises(mail.MailRejected):
        mail.send("x", "y", [tmp_path / "nope.xlsx"])


def test_smtp_failure_only_logs(fake, monkeypatch):
    def boom(*a, **k): raise OSError("network down")
    monkeypatch.setattr(mail.smtplib, "SMTP", boom)
    assert mail.send_safe("x", "y") is False      # no exception escapes


def test_alert_sends_body_with_dq(fake):
    r = Result(file_name="applications_2026_08.csv", status="WARNING", load_id=7, rows_quarantined=0,
               dq=[("default_rate_zscore", 1, "WARN", None, None, "z = 4.3"), ("row_count", 1, "PASS", None, None, "ok")])
    assert notify.alert(r) is True
    text = fake[0].get_content()
    assert "default_rate_zscore" in text and "row_count" not in text


def test_disabled_does_not_send(fake, monkeypatch):
    monkeypatch.setenv("CRA_MAIL_DISABLED", "1")
    assert mail.send("x", "y") is False and fake == []
