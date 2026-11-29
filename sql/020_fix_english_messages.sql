-- 020: Data fix (D-017: system messages that reach reports are in English). Translates old Turkish DQ/quarantine texts.
-- Code side: messages in 008 (generator), 009, 010, 011 and src/pipeline were translated to English. Re-runnable.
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
