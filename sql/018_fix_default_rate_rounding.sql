-- 018: Veri düzeltmesi. etl_run_log.default_rate_loaded eskiden AVG(DECIMAL) ile kesiliyordu (0,080340);
-- doğru değer yuvarlanmış oran (0,080341). Başarılı yüklemelerin değeri temiz veriden yeniden hesaplanır.
-- Tekrar çalıştırılabilir (değer zaten doğruysa değişmez). Kod düzeltmesi: src/pipeline/load.py (_finish_run).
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
