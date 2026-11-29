"""Secrets: ONLY Windows Credential Manager (keyring). Never written to code, files, logs or the screen."""
from __future__ import annotations

import keyring

SERVICE_PREFIX = "credit-risk-analytics"
# name → (service, user)
SECRETS = {
    "claude_reader": (f"{SERVICE_PREFIX}/claude_reader", "claude_reader"),
    "gmail": (f"{SERVICE_PREFIX}/gmail", "app_password"),   # Mail B
}


def get_secret(name: str) -> str:
    service, user = SECRETS[name]
    value = keyring.get_password(service, user)
    if not value:
        raise RuntimeError(f"Secret not found: '{name}'. First run: tools\\set_secret.ps1 {name}")
    return value


def set_secret(name: str, value: str) -> None:
    service, user = SECRETS[name]
    keyring.set_password(service, user, value)


def has_secret(name: str) -> bool:
    service, user = SECRETS[name]
    return bool(keyring.get_password(service, user))
