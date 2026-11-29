-- 015: Claude analysis account (D-013, D-021). claude_reader ONLY reads the ai schema and runs the What-If procedure.
-- The login (server account) is NOT created here: a password cannot live in a file. tools/create_reader_login.py creates the login
-- with the password from Credential Manager. This script sets up the database role and the user mapping.
-- Ownership chaining: the ai views are owned by dbo → claude_reader reads a view without permissions on the underlying analytics/ops tables,
-- but cannot read those tables directly. Re-runnable.
USE [$(DbName)];
GO
IF DATABASE_PRINCIPAL_ID(N'ai_reader') IS NULL
    CREATE ROLE ai_reader;
GO
GRANT SELECT  ON SCHEMA::ai TO ai_reader;
GRANT EXECUTE ON OBJECT::ai.usp_whatif_policy TO ai_reader;
GO
-- If the login exists, map the user and add it to the role (skipped otherwise; run again after create_reader_login.py)
IF SUSER_ID(N'claude_reader') IS NOT NULL AND DATABASE_PRINCIPAL_ID(N'claude_reader') IS NULL
    CREATE USER claude_reader FOR LOGIN claude_reader WITH DEFAULT_SCHEMA = ai;
GO
IF DATABASE_PRINCIPAL_ID(N'claude_reader') IS NOT NULL
   AND IS_ROLEMEMBER(N'ai_reader', N'claude_reader') = 0
    ALTER ROLE ai_reader ADD MEMBER claude_reader;
GO
-- Check: claude_reader's permissions in the database (expected: SELECT on ai + EXECUTE on what-if, role membership)
SELECT pr.name AS principal, pe.permission_name, pe.class_desc,
       CASE pe.class_desc WHEN 'SCHEMA' THEN SCHEMA_NAME(pe.major_id)
                          WHEN 'OBJECT_OR_COLUMN' THEN OBJECT_SCHEMA_NAME(pe.major_id) + '.' + OBJECT_NAME(pe.major_id)
                          ELSE pe.class_desc END AS target
FROM sys.database_permissions pe
JOIN sys.database_principals pr ON pr.principal_id = pe.grantee_principal_id
WHERE pr.name IN (N'ai_reader', N'claude_reader');
GO
