"""Gizli bilgiler: SADECE Windows Credential Manager (keyring). Koda, dosyaya, log'a, ekrana yazılmaz."""
from __future__ import annotations

import keyring

SERVICE_PREFIX = "credit-risk-analytics"
# ad → (servis, kullanıcı)
SECRETS = {
    "claude_reader": (f"{SERVICE_PREFIX}/claude_reader", "claude_reader"),
    "gmail": (f"{SERVICE_PREFIX}/gmail", "app_password"),   # Faz 7
}


def get_secret(name: str) -> str:
    service, user = SECRETS[name]
    value = keyring.get_password(service, user)
    if not value:
        raise RuntimeError(f"Gizli bilgi yok: '{name}'. Önce: tools\\set_secret.ps1 {name}")
    return value


def set_secret(name: str, value: str) -> None:
    service, user = SECRETS[name]
    keyring.set_password(service, user, value)


def has_secret(name: str) -> bool:
    service, user = SECRETS[name]
    return bool(keyring.get_password(service, user))
