"""Stores a secret in Credential Manager. The value is never printed or logged.
  set_secret.py claude_reader --generate   generate a strong random password (nobody needs to know it)
  set_secret.py gmail                      hidden input (not shown while typing)
"""
import getpass
import secrets
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.common.secrets import SECRETS, has_secret, set_secret  # noqa: E402


def strong_password(length: int = 32) -> str:
    # SQL Server password policy: upper/lower case, digit, symbol. No quotes/brackets (safe in SQL).
    alphabet = string.ascii_letters + string.digits + "!#$%*+-=?@^_~"
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        if (any(c.islower() for c in pw) and any(c.isupper() for c in pw)
                and any(c.isdigit() for c in pw) and any(not c.isalnum() for c in pw)):
            return pw


def main() -> None:
    args = sys.argv[1:]
    if not args or args[0] not in SECRETS:
        sys.exit(f"Usage: set_secret.py <{'|'.join(SECRETS)}> [--generate] [--force]")
    name = args[0]
    if has_secret(name) and "--force" not in args:
        sys.exit(f"'{name}' is already stored. Add --force to replace it.")
    if "--generate" in args:
        value = strong_password()
    else:
        value = getpass.getpass(f"{name} value (hidden): ")
        if not value or value != getpass.getpass("Tekrar: "):
            sys.exit("Empty or did not match; not stored.")
    set_secret(name, value)
    print(f"'{name}' stored in Credential Manager (value not shown).")


if __name__ == "__main__":
    main()
