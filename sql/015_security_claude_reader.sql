-- 015: Claude analiz hesabı (D-013, D-021). claude_reader YALNIZCA ai şemasını okur ve What-If yordamını çalıştırır.
-- Login (sunucu hesabı) bu scriptte OLUŞTURULMAZ: şifre dosyada olamaz. Login'i tools/create_reader_login.py
-- Credential Manager'daki şifreyle açar. Bu script veritabanı rolünü ve kullanıcı eşlemesini kurar.
-- Sahiplik zinciri: ai view'ları dbo'ya ait → claude_reader alttaki analytics/ops tablolarına izin almadan view'u okur,
-- ama o tabloları doğrudan okuyamaz. Tekrar çalıştırılabilir.
USE [$(DbName)];
GO
IF DATABASE_PRINCIPAL_ID(N'ai_reader') IS NULL
    CREATE ROLE ai_reader;
GO
GRANT SELECT  ON SCHEMA::ai TO ai_reader;
GRANT EXECUTE ON OBJECT::ai.usp_whatif_policy TO ai_reader;
GO
-- Login varsa kullanıcıyı eşle ve role ekle (login yoksa atlanır; create_reader_login.py sonrası tekrar çalıştırılır)
IF SUSER_ID(N'claude_reader') IS NOT NULL AND DATABASE_PRINCIPAL_ID(N'claude_reader') IS NULL
    CREATE USER claude_reader FOR LOGIN claude_reader WITH DEFAULT_SCHEMA = ai;
GO
IF DATABASE_PRINCIPAL_ID(N'claude_reader') IS NOT NULL
   AND IS_ROLEMEMBER(N'ai_reader', N'claude_reader') = 0
    ALTER ROLE ai_reader ADD MEMBER claude_reader;
GO
-- Kontrol: claude_reader'ın veritabanındaki izinleri (beklenen: ai şeması SELECT + what-if EXECUTE, rol üyeliği)
SELECT pr.name AS principal, pe.permission_name, pe.class_desc,
       CASE pe.class_desc WHEN 'SCHEMA' THEN SCHEMA_NAME(pe.major_id)
                          WHEN 'OBJECT_OR_COLUMN' THEN OBJECT_SCHEMA_NAME(pe.major_id) + '.' + OBJECT_NAME(pe.major_id)
                          ELSE pe.class_desc END AS target
FROM sys.database_permissions pe
JOIN sys.database_principals pr ON pr.principal_id = pe.grantee_principal_id
WHERE pr.name IN (N'ai_reader', N'claude_reader');
GO
