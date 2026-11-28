-- 010: Veri kalitesi kontrolleri (PLAN 7.3 adım 8). Sonuçlar ops.dq_check_result'a yazılır.
-- Kullanım: EXEC ops.usp_run_dq_checks @run_id = 1, @load_id = 1;
-- Dönüş: kontrol satırları + genel durum (PASS / WARN / FAIL).
-- Z-skoru: binom standart hatası sqrt(p(1-p)/n) (docs/simulation.md notu: örneklem std'si sahte alarm üretiyordu).
USE [$(DbName)];
GO
CREATE OR ALTER PROCEDURE ops.usp_run_dq_checks
    @run_id              INT,
    @load_id             INT,
    @max_quarantine_rate DECIMAL(9,6) = 0.05,
    @zscore_warn         DECIMAL(9,4) = 2.0
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @raw INT, @clean INT, @quar INT, @ps DATE, @pe DATE;
    SELECT @ps = period_start, @pe = period_end FROM ops.load_file WHERE load_id = @load_id;
    SELECT @raw   = COUNT(*) FROM raw.application            WHERE load_id = @load_id;
    SELECT @clean = COUNT(*) FROM clean.application          WHERE load_id = @load_id;
    SELECT @quar  = COUNT(*) FROM ops.quarantine_application WHERE load_id = @load_id;

    DECLARE @r TABLE (check_name VARCHAR(100), severity VARCHAR(10), status VARCHAR(4),
                      metric_value DECIMAL(18,6), threshold DECIMAL(18,6), detail NVARCHAR(400));

    -- 1) Mutabakat: ham = temiz + karantina (kayıp/çift satır yok)
    INSERT @r VALUES ('reconciliation_raw_clean_quarantine', 'CRITICAL',
        IIF(@raw = @clean + @quar AND @raw > 0, 'PASS', 'FAIL'),
        @raw - @clean - @quar, 0,
        CONCAT(N'raw=', @raw, N' clean=', @clean, N' quarantine=', @quar));

    -- 1b) Fact mutabakatı: temiz satırların hepsi fact'te (Faz 4)
    DECLARE @fact INT = (SELECT COUNT(*) FROM analytics.fact_application WHERE load_id = @load_id);
    INSERT @r VALUES ('reconciliation_clean_fact', 'CRITICAL',
        IIF(@fact = @clean, 'PASS', 'FAIL'), @clean - @fact, 0,
        CONCAT(N'clean=', @clean, N' fact=', @fact));

    -- 2) Karantina oranı
    DECLARE @qrate DECIMAL(18,6) = IIF(@raw = 0, 0, CAST(@quar AS DECIMAL(18,6)) / @raw);
    INSERT @r VALUES ('quarantine_rate', 'CRITICAL',
        CASE WHEN @qrate > @max_quarantine_rate THEN 'FAIL' WHEN @quar > 0 THEN 'WARN' ELSE 'PASS' END,
        @qrate, @max_quarantine_rate, CONCAT(N'quarantined=', @quar));

    -- 3) Ayın temerrüt oranı, önceki 6 ayın birleşik oranına göre z-skoru (sadece tek aylık dosyalar)
    IF DATEDIFF(MONTH, @ps, @pe) = 0
    BEGIN
        DECLARE @n INT, @p FLOAT, @ref_n INT, @p_ref FLOAT;
        SELECT @n = COUNT(*), @p = AVG(CAST(target AS FLOAT)) FROM clean.application WHERE load_id = @load_id;
        SELECT @ref_n = COUNT(*), @p_ref = AVG(CAST(target AS FLOAT))      -- AVG(0/1) = SUM/COUNT
        FROM clean.application
        WHERE application_date >= DATEADD(MONTH, -6, @ps) AND application_date < @ps;

        IF @ref_n >= 1000 AND @n > 0 AND @p_ref > 0 AND @p_ref < 1
        BEGIN
            DECLARE @z FLOAT = (@p - @p_ref) / SQRT(@p_ref * (1 - @p_ref) / @n);
            INSERT @r VALUES ('default_rate_zscore', 'WARNING',
                IIF(ABS(@z) > @zscore_warn, 'WARN', 'PASS'), @z, @zscore_warn,
                CONCAT(N'month=', FORMAT(@p, 'P2', 'en-US'), N' ref6m=', FORMAT(@p_ref, 'P2', 'en-US'),
                       N' n=', @n, N' ref_n=', @ref_n));
        END
        ELSE
            INSERT @r VALUES ('default_rate_zscore', 'INFO', 'PASS', NULL, @zscore_warn,
                              CONCAT(N'Insufficient reference (rows in previous 6 months=', @ref_n, N')'));
    END
    ELSE
        INSERT @r VALUES ('default_rate_zscore', 'INFO', 'PASS', NULL, @zscore_warn, N'Multi-month file (history): skipped');

    INSERT INTO ops.dq_check_result (run_id, check_name, severity, status, metric_value, threshold, detail)
    SELECT @run_id, check_name, severity, status, metric_value, threshold, detail FROM @r;

    SELECT check_name, severity, status, metric_value, threshold, detail FROM @r;
    SELECT CASE WHEN EXISTS (SELECT 1 FROM @r WHERE status = 'FAIL') THEN 'FAIL'
                WHEN EXISTS (SELECT 1 FROM @r WHERE status = 'WARN') THEN 'WARN'
                ELSE 'PASS' END AS overall_status;
END;
GO
