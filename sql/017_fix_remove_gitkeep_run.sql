-- 017: One-off data fix. inbox/.gitkeep had been processed by mistake (2026-11-28, code bug; fixed).
-- Deletes only that record: no data load (load_id empty), no DQ result. If the conditions do not hold, nothing is deleted.
-- Re-runnable (0 rows the second time).
USE [$(DbName)];
GO
SET XACT_ABORT ON;
BEGIN TRAN;
    DELETE FROM ops.etl_run_log
    WHERE file_name = '.gitkeep'
      AND status = 'FAILED'
      AND failed_step = 'file_name'
      AND load_id IS NULL
      AND NOT EXISTS (SELECT 1 FROM ops.dq_check_result d WHERE d.run_id = ops.etl_run_log.run_id);
    SELECT @@ROWCOUNT AS deleted_rows;
COMMIT;
GO
