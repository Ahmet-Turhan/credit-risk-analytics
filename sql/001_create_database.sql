-- 001: CreditRiskDW veritabanı (D-004). Ad sqlcmd değişkeni $(DbName) ile gelir (test DB için). Tekrar çalıştırılabilir.
USE master;
GO
IF DB_ID(N'$(DbName)') IS NULL
    CREATE DATABASE [$(DbName)] COLLATE Latin1_General_100_CI_AS_SC_UTF8;
GO
-- Log dosyası şişmesin: SIMPLE recovery
IF (SELECT recovery_model_desc FROM sys.databases WHERE name = N'$(DbName)') <> 'SIMPLE'
    ALTER DATABASE [$(DbName)] SET RECOVERY SIMPLE;
GO
-- Sahip 'sa': Windows hesabı değişse/silinse de DB sahipsiz kalmaz
IF (SELECT SUSER_SNAME(owner_sid) FROM sys.databases WHERE name = N'$(DbName)') <> 'sa'
    ALTER AUTHORIZATION ON DATABASE::[$(DbName)] TO sa;
GO
-- Kontrol: collation ve recovery beklenen değerde mi?
SELECT name, collation_name, recovery_model_desc, SUSER_SNAME(owner_sid) AS owner_name
FROM sys.databases WHERE name = N'$(DbName)';
GO
