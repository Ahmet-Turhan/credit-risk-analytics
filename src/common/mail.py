"""Mail B (D-015): Python ile SMTP gönderimi – sadece uyarılar ve sabit şablonlu raporlar.
Kurallar:
  - Alıcılar SADECE config/mail_allowlist.local.txt; liste dışı adres → MailRejected (gönderim yok).
  - Gönderen adres config/mail.local.toml'da (GitHub'a gitmez); şifre SADECE Credential Manager ("gmail").
  - CRA_MAIL_DISABLED=1 (testler) → gönderilmez, sadece log.
"""
from __future__ import annotations

import mimetypes
import os
import smtplib
import ssl
import tomllib
from email.message import EmailMessage
from pathlib import Path

from .config import ROOT, settings
from .log import get_logger
from .secrets import get_secret

log = get_logger()
ALLOWLIST = ROOT / "config" / "mail_allowlist.local.txt"
LOCAL_CFG = ROOT / "config" / "mail.local.toml"


class MailRejected(Exception):
    """İzin listesi / yapılandırma ihlali: gönderim yapılmadı."""


def allowlist() -> set[str]:
    if not ALLOWLIST.exists():
        raise MailRejected(f"{ALLOWLIST.name} yok: izinli alıcı tanımlı değil.")
    lines = (ln.strip().lower() for ln in ALLOWLIST.read_text(encoding="utf-8").splitlines())
    return {ln for ln in lines if ln and not ln.startswith("#")}


def sender() -> str:
    if not LOCAL_CFG.exists():
        raise MailRejected(f"{LOCAL_CFG.name} yok: gönderen adres tanımlı değil.")
    return tomllib.loads(LOCAL_CFG.read_text(encoding="utf-8"))["sender"]


def _mask(addr: str) -> str:
    # log'a tam adres yazılmaz
    name, _, domain = addr.partition("@")
    return f"{name[:2]}***@{domain}"


def build_message(subject: str, body: str, to: list[str], attachments: list[Path] = ()) -> EmailMessage:
    allowed = allowlist()
    to = [a.strip().lower() for a in to]
    if not to:
        raise MailRejected("Alıcı yok.")
    if bad := [a for a in to if a not in allowed]:
        raise MailRejected(f"İzin listesinde olmayan alıcı: {', '.join(_mask(a) for a in bad)}")
    cfg = settings()["mail"]
    attachments = [Path(p) for p in attachments]
    if missing := [p.name for p in attachments if not p.exists()]:
        raise MailRejected(f"Ek bulunamadı: {missing}")
    total_mb = sum(p.stat().st_size for p in attachments) / 1_048_576
    if total_mb > cfg["max_attachment_mb"]:
        raise MailRejected(f"Ekler çok büyük: {total_mb:.1f} MB > {cfg['max_attachment_mb']} MB")

    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender(), ", ".join(to), f"{cfg['subject_prefix']} {subject}"
    msg.set_content(body)
    for p in attachments:
        ctype, _ = mimetypes.guess_type(p.name)
        maintype, subtype = (ctype or "application/octet-stream").split("/", 1)
        msg.add_attachment(p.read_bytes(), maintype=maintype, subtype=subtype, filename=p.name)
    return msg


def send(subject: str, body: str, attachments: list[Path] = (), to: list[str] | None = None) -> bool:
    """Gönderir; True = gönderildi. İzin ihlali → MailRejected (yükseltilir). SMTP hatası → yükseltilir."""
    msg = build_message(subject, body, to if to is not None else sorted(allowlist()), attachments)
    names = [Path(p).name for p in attachments]
    if os.environ.get("CRA_MAIL_DISABLED") == "1" or not settings()["mail"]["enabled"]:
        log.info("MAIL (kapalı) %s · ekler=%s", msg["Subject"], names)
        return False
    cfg = settings()["mail"]
    with smtplib.SMTP(cfg["smtp_host"], cfg["smtp_port"], timeout=30) as s:
        s.starttls(context=ssl.create_default_context())
        s.login(msg["From"], get_secret("gmail"))
        s.send_message(msg)
    log.info("MAIL gönderildi %s → %d alıcı · ekler=%s", msg["Subject"], len(msg["To"].split(",")), names)
    return True


def send_safe(subject: str, body: str, attachments: list[Path] = (), to: list[str] | None = None) -> bool:
    """Hat içinden çağrılır: hiçbir hata dışarı çıkmaz, sadece log'a yazılır."""
    try:
        return send(subject, body, attachments, to)
    except Exception as e:
        log.error("MAIL gönderilemedi (%s): %s", type(e).__name__, e)
        return False
