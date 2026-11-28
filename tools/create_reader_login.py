"""claude_reader SQL login'ini Credential Manager'daki şifreyle oluşturur / şifresini günceller.
Şifre parametre olarak gönderilir (komut satırında, dosyada, log'da görünmez). Windows kimliği (yönetici) ile çalışır.
Sonra sql/015 çalıştırılır (kullanıcı + rol). Kullanım: .venv\\Scripts\\python.exe tools\\create_reader_login.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.common.db import connect  # noqa: E402
from src.common.secrets import get_secret  # noqa: E402

SQL = """
DECLARE @sql NVARCHAR(MAX);
IF SUSER_ID(N'claude_reader') IS NULL
    SET @sql = N'CREATE LOGIN claude_reader WITH PASSWORD = ' + QUOTENAME(@pwd, '''')
             + N', DEFAULT_DATABASE = CreditRiskDW, CHECK_POLICY = ON, CHECK_EXPIRATION = OFF';
ELSE
    SET @sql = N'ALTER LOGIN claude_reader WITH PASSWORD = ' + QUOTENAME(@pwd, '''');
EXEC sys.sp_executesql @sql;
SELECT name, is_disabled, default_database_name, type_desc FROM sys.server_principals WHERE name = N'claude_reader';
"""


def main() -> None:
    pwd = get_secret("claude_reader")
    with connect() as conn:
        cur = conn.cursor()
        row = cur.execute("DECLARE @pwd NVARCHAR(128) = ?;" + SQL, pwd).fetchone()
        print(f"Login: {row[0]} · disabled={row[1]} · default_db={row[2]} · {row[3]}")
        # Sunucu düzeyinde ekstra yetki olmamalı (sadece CONNECT SQL)
        roles = cur.execute("""SELECT r.name FROM sys.server_role_members m
                               JOIN sys.server_principals r ON r.principal_id = m.role_principal_id
                               JOIN sys.server_principals u ON u.principal_id = m.member_principal_id
                               WHERE u.name = N'claude_reader'""").fetchall()
        print("Sunucu rolleri:", [r[0] for r in roles] or "yok (beklenen)")


if __name__ == "__main__":
    main()
