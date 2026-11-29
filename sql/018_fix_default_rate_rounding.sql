-- 018: Data fix. etl_run_log.default_rate_loaded used to be truncated by AVG(DECIMAL) (0.080340);
-- the correct value is the rounded rate (0.080341). The value of successful loads is recomputed from clean data.
-- Re-runnable (no change if the value is already correct). Code fix: src/pipeline/load.py (_finish_run).
USE [$(DbName)];
GO
SET XACT_ABORT ON;
BEGIN TRAN;
    UPDATE l
    SET default_rate_loaded = s.dr
    FROM ops.etl_run_log AS l
    CROSS APPLY (SELECT CAST(SUM(CAST(c.target AS INT)) * 1.0 / COUNT(*) AS DECIMAL(9,6)) AS dr
                 FROM clean.application AS c WHERE c.load_id = l.load_id) AS s
    WHERE l.status IN ('SUCCESS', 'WARNING')
      AND s.dr IS NOT NULL
      AND l.default_rate_loaded <> s.dr;
    SELECT @@ROWCOUNT AS updated_rows;
COMMIT;
GO
