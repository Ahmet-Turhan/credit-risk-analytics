-- 011: Bir yüklemeyi tüm katmanlardan geri alır (D-011: aynı ad + farklı içerik / düzeltilmiş dosya).
-- Hepsi tek transaction: ya tamamı silinir ya hiçbiri. etl_run_log geçmiş olarak kalır.
-- Kullanım: EXEC ops.usp_rollback_load @load_id = 5;   (önce tools/backup_db.ps1)
USE [$(DbName)];
GO
CREATE OR ALTER PROCEDURE ops.usp_rollback_load
    @load_id INT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;   -- hata olursa transaction otomatik geri alınır

    IF NOT EXISTS (SELECT 1 FROM ops.load_file WHERE load_id = @load_id)
        THROW 50001, N'load_id not found.', 1;
    IF EXISTS (SELECT 1 FROM ops.load_file WHERE load_id = @load_id AND status = 'ROLLED_BACK')
        THROW 50002, N'This load has already been rolled back.', 1;

    DECLARE @fact INT, @clean INT, @quarantine INT, @raw INT;

    BEGIN TRAN;
        -- Bağımlılık sırası: en üst katmandan aşağı
        DELETE FROM analytics.fact_application   WHERE load_id = @load_id; SET @fact = @@ROWCOUNT;
        DELETE FROM clean.application            WHERE load_id = @load_id; SET @clean = @@ROWCOUNT;
        DELETE FROM ops.quarantine_application   WHERE load_id = @load_id; SET @quarantine = @@ROWCOUNT;
        DELETE FROM raw.application              WHERE load_id = @load_id; SET @raw = @@ROWCOUNT;

        -- Durum değişince benzersiz hash indeksi serbest kalır → düzeltilmiş dosya yeniden yüklenebilir
        UPDATE ops.load_file SET status = 'ROLLED_BACK' WHERE load_id = @load_id;
    COMMIT;

    SELECT @load_id AS load_id, @fact AS fact_deleted, @clean AS clean_deleted,
           @quarantine AS quarantine_deleted, @raw AS raw_deleted;
END;
GO
