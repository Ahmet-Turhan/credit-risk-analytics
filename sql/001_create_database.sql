-- 001: CreditRiskDW veritabanı (D-004). Tekrar çalıştırılabilir.
USE master;
GO
IF DB_ID(N'CreditRiskDW') IS NULL
    CREATE DATABASE CreditRiskDW COLLATE Latin1_General_100_CI_AS_SC_UTF8;
GO
-- Log dosyası şişmesin: SIMPLE recovery
IF (SELECT recovery_model_desc FROM sys.databases WHERE name = N'CreditRiskDW') <> 'SIMPLE'
    ALTER DATABASE CreditRiskDW SET RECOVERY SIMPLE;
GO
-- Sahip 'sa': Windows hesabı değişse/silinse de DB sahipsiz kalmaz
IF (SELECT SUSER_SNAME(owner_sid) FROM sys.databases WHERE name = N'CreditRiskDW') <> 'sa'
    ALTER AUTHORIZATION ON DATABASE::CreditRiskDW TO sa;
GO
-- Kontrol: collation ve recovery beklenen değerde mi?
SELECT name, collation_name, recovery_model_desc, SUSER_SNAME(owner_sid) AS owner_name
FROM sys.databases WHERE name = N'CreditRiskDW';
GO
