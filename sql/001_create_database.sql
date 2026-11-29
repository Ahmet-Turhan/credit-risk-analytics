-- 001: CreditRiskDW database (D-004). The name comes from the sqlcmd variable $(DbName) (for the test DB). Re-runnable.
USE master;
GO
IF DB_ID(N'$(DbName)') IS NULL
    CREATE DATABASE [$(DbName)] COLLATE Latin1_General_100_CI_AS_SC_UTF8;
GO
-- Keep the log file small: SIMPLE recovery
IF (SELECT recovery_model_desc FROM sys.databases WHERE name = N'$(DbName)') <> 'SIMPLE'
    ALTER DATABASE [$(DbName)] SET RECOVERY SIMPLE;
GO
-- Owner 'sa': the DB keeps an owner even if the Windows account changes or is deleted
IF (SELECT SUSER_SNAME(owner_sid) FROM sys.databases WHERE name = N'$(DbName)') <> 'sa'
    ALTER AUTHORIZATION ON DATABASE::[$(DbName)] TO sa;
GO
-- Check: are collation and recovery model as expected?
SELECT name, collation_name, recovery_model_desc, SUSER_SNAME(owner_sid) AS owner_name
FROM sys.databases WHERE name = N'$(DbName)';
GO
