"""Gizli bilgiyi Credential Manager'a yazar. Değer ekrana/log'a basılmaz.
  set_secret.py claude_reader --generate   güçlü rastgele şifre üret (kimsenin bilmesi gerekmez)
  set_secret.py gmail                      gizli giriş (yazarken görünmez)
"""
import getpass
import secrets
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.common.secrets import SECRETS, has_secret, set_secret  # noqa: E402


def strong_password(length: int = 32) -> str:
    # SQL Server parola politikası: büyük/küçük harf, rakam, sembol. Tırnak/köşeli parantez yok (SQL'de sorun çıkarmaz).
    alphabet = string.ascii_letters + string.digits + "!#$%*+-=?@^_~"
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        if (any(c.islower() for c in pw) and any(c.isupper() for c in pw)
                and any(c.isdigit() for c in pw) and any(not c.isalnum() for c in pw)):
            return pw


def main() -> None:
    args = sys.argv[1:]
    if not args or args[0] not in SECRETS:
        sys.exit(f"Kullanım: set_secret.py <{'|'.join(SECRETS)}> [--generate] [--force]")
    name = args[0]
    if has_secret(name) and "--force" not in args:
        sys.exit(f"'{name}' zaten kayıtlı. Değiştirmek için --force ekleyin.")
    if "--generate" in args:
        value = strong_password()
    else:
        value = getpass.getpass(f"{name} değeri (görünmez): ")
        if not value or value != getpass.getpass("Tekrar: "):
            sys.exit("Boş veya eşleşmedi; kaydedilmedi.")
    set_secret(name, value)
    print(f"'{name}' Credential Manager'a kaydedildi (değer gösterilmez).")


if __name__ == "__main__":
    main()
