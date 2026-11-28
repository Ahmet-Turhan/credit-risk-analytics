-- 020: Veri düzeltmesi (D-017: rapora düşen sistem mesajları İngilizce). Eski Türkçe DQ/karantina metinleri çevrilir.
-- Kod tarafı: 008 (üretici), 009, 010, 011 ve src/pipeline mesajları İngilizceye çevrildi. Tekrar çalıştırılabilir.
USE [$(DbName)];
GO
SET XACT_ABORT ON;
BEGIN TRAN;
    UPDATE ops.dq_check_result
    SET detail = N'Multi-month file (history): skipped'
    WHERE detail = N'Çok aylı dosya (history): atlandı';
    DECLARE @n1 INT = @@ROWCOUNT;

    UPDATE ops.dq_check_result
    SET detail = REPLACE(detail, N'Referans yetersiz (önceki 6 ay satırı=', N'Insufficient reference (rows in previous 6 months=')
    WHERE detail LIKE N'Referans yetersiz%';
    DECLARE @n2 INT = @@ROWCOUNT;

    UPDATE ops.quarantine_application
    SET reason_detail = REPLACE(reason_detail, N'Çevrilemeyen: ', N'Unconvertible: ')
    WHERE reason_detail LIKE N'Çevrilemeyen:%';
    SELECT @n1 + @n2 AS dq_updated, @@ROWCOUNT AS quarantine_updated;
COMMIT;
GO
