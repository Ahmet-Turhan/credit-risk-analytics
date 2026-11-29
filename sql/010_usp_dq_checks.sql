-- 010: Data quality checks (load step 8). Results are written to ops.dq_check_result.
-- Usage: EXEC ops.usp_run_dq_checks @run_id = 1, @load_id = 1;
-- Returns: check rows + overall status (PASS / WARN / FAIL).
-- Z-score: analytics.anomaly_monthly (021, binomial standard error; the reference excludes flagged months).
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

    -- 1) Reconciliation: raw = clean + quarantine (no lost/duplicate rows)
    INSERT @r VALUES ('reconciliation_raw_clean_quarantine', 'CRITICAL',
        IIF(@raw = @clean + @quar AND @raw > 0, 'PASS', 'FAIL'),
        @raw - @clean - @quar, 0,
        CONCAT(N'raw=', @raw, N' clean=', @clean, N' quarantine=', @quar));

    -- 1b) Fact reconciliation: every clean row is in the fact
    DECLARE @fact INT = (SELECT COUNT(*) FROM analytics.fact_application WHERE load_id = @load_id);
    INSERT @r VALUES ('reconciliation_clean_fact', 'CRITICAL',
        IIF(@fact = @clean, 'PASS', 'FAIL'), @clean - @fact, 0,
        CONCAT(N'clean=', @clean, N' fact=', @fact));

    -- 2) Quarantine rate
    DECLARE @qrate DECIMAL(18,6) = IIF(@raw = 0, 0, CAST(@quar AS DECIMAL(18,6)) / @raw);
    INSERT @r VALUES ('quarantine_rate', 'CRITICAL',
        CASE WHEN @qrate > @max_quarantine_rate THEN 'FAIL' WHEN @quar > 0 THEN 'WARN' ELSE 'PASS' END,
        @qrate, @max_quarantine_rate, CONCAT(N'quarantined=', @quar));

    -- 3) Monthly default rate z-score: from analytics.anomaly_monthly (D-029; reference = previous 6 unflagged months)
    IF DATEDIFF(MONTH, @ps, @pe) = 0
    BEGIN
        DECLARE @z DECIMAL(9,2), @val DECIMAL(9,6), @ref DECIMAL(9,6), @refm VARCHAR(60);
        SELECT @z = z_score, @val = value, @ref = ref_value_6m, @refm = ref_months
        FROM analytics.anomaly_monthly WHERE metric = 'default_rate' AND month_start = @ps;

        IF @z IS NOT NULL
            INSERT @r VALUES ('default_rate_zscore', 'WARNING',
                IIF(ABS(@z) > @zscore_warn, 'WARN', 'PASS'), @z, @zscore_warn,
                CONCAT(N'month=', FORMAT(@val, 'P2', 'en-US'), N' ref6m=', FORMAT(@ref, 'P2', 'en-US'),
                       N' ref_months=', @refm));
        ELSE
            INSERT @r VALUES ('default_rate_zscore', 'INFO', 'PASS', NULL, @zscore_warn,
                              N'Insufficient reference (fewer than 6 unflagged prior months)');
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
