"""Creates the claude_reader SQL login (or updates its password) using the password in Credential Manager.
The password is sent as a parameter (never on the command line, in a file or a log). Runs with Windows authentication (admin).
Then run sql/015 (user + role). Usage: .venv\\Scripts\\python.exe tools\\create_reader_login.py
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
        # No extra server-level permissions (CONNECT SQL only)
        roles = cur.execute("""SELECT r.name FROM sys.server_role_members m
                               JOIN sys.server_principals r ON r.principal_id = m.role_principal_id
                               JOIN sys.server_principals u ON u.principal_id = m.member_principal_id
                               WHERE u.name = N'claude_reader'""").fetchall()
        print("Server roles:", [r[0] for r in roles] or "none (expected)")


if __name__ == "__main__":
    main()
