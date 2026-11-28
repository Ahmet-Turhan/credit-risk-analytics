-- 017: Tek seferlik veri düzeltmesi. inbox/.gitkeep yanlışlıkla işlenmişti (2026-11-28, kod hatası; düzeltildi).
-- Sadece o kaydı siler: veri yüklemesi yok (load_id boş), DQ sonucu yok. Koşullar tutmazsa hiçbir şey silinmez.
-- Tekrar çalıştırılabilir (ikinci seferde 0 satır).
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
