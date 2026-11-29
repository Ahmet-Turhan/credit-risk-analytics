-- 011: Rolls a load back from every layer (D-011: same name + different content / corrected file).
-- One transaction: either everything is deleted or nothing. etl_run_log is kept as history.
-- Usage: EXEC ops.usp_rollback_load @load_id = 5;   (run tools/backup_db.ps1 first)
USE [$(DbName)];
GO
CREATE OR ALTER PROCEDURE ops.usp_rollback_load
    @load_id INT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;   -- on error the transaction is rolled back automatically

    IF NOT EXISTS (SELECT 1 FROM ops.load_file WHERE load_id = @load_id)
        THROW 50001, N'load_id not found.', 1;
    IF EXISTS (SELECT 1 FROM ops.load_file WHERE load_id = @load_id AND status = 'ROLLED_BACK')
        THROW 50002, N'This load has already been rolled back.', 1;

    DECLARE @fact INT, @clean INT, @quarantine INT, @raw INT;

    BEGIN TRAN;
        -- Dependency order: from the top layer down
        DELETE FROM analytics.fact_application   WHERE load_id = @load_id; SET @fact = @@ROWCOUNT;
        DELETE FROM clean.application            WHERE load_id = @load_id; SET @clean = @@ROWCOUNT;
        DELETE FROM ops.quarantine_application   WHERE load_id = @load_id; SET @quarantine = @@ROWCOUNT;
        DELETE FROM raw.application              WHERE load_id = @load_id; SET @raw = @@ROWCOUNT;

        -- The status change frees the unique hash index → the corrected file can be loaded again
        UPDATE ops.load_file SET status = 'ROLLED_BACK' WHERE load_id = @load_id;
    COMMIT;

    SELECT @load_id AS load_id, @fact AS fact_deleted, @clean AS clean_deleted,
           @quarantine AS quarantine_deleted, @raw AS raw_deleted;
END;
GO
