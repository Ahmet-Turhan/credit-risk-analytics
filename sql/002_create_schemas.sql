-- 002: Katman şemaları (D-005, D-021). Tekrar çalıştırılabilir.
USE CreditRiskDW;
GO
-- CREATE SCHEMA batch'teki tek komut olmalı → dinamik SQL
IF SCHEMA_ID(N'raw')       IS NULL EXEC (N'CREATE SCHEMA [raw]');
IF SCHEMA_ID(N'clean')     IS NULL EXEC (N'CREATE SCHEMA [clean]');
IF SCHEMA_ID(N'analytics') IS NULL EXEC (N'CREATE SCHEMA [analytics]');
IF SCHEMA_ID(N'ops')       IS NULL EXEC (N'CREATE SCHEMA [ops]');
IF SCHEMA_ID(N'ai')        IS NULL EXEC (N'CREATE SCHEMA [ai]');
GO
SELECT name FROM sys.schemas WHERE name IN (N'raw', N'clean', N'analytics', N'ops', N'ai') ORDER BY name;
GO
