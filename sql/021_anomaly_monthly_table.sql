-- 021: The anomaly calculation moved to a table (D-029). Reference = previous 6 months NOT flagged for that metric (pooled rate).
-- Why: once an anomaly month entered the reference of later months, normal months raised alarms too ("echo").
-- Months must be computed in order (a month's reference depends on earlier months' flags) → procedure + table, not a view.
-- The pipeline calls analytics.usp_build_anomaly_monthly on every load. 010 (DQ) reads the z-score from here. Re-runnable.
USE [$(DbName)];
GO
IF OBJECT_ID(N'analytics.anomaly_monthly', N'U') IS NULL
CREATE TABLE analytics.anomaly_monthly (
    metric        VARCHAR(40)  NOT NULL,
    month_start   DATE         NOT NULL,
    year_month    CHAR(7)      NOT NULL,
    applications  INT          NOT NULL,
    events        INT          NOT NULL,
    value         DECIMAL(9,6) NOT NULL,
    ref_value_6m  DECIMAL(9,6) NULL,       -- pooled rate of the previous 6 unflagged months
    ref_months    VARCHAR(60)  NULL,       -- months included in the reference (traceability)
    z_score       DECIMAL(9,2) NULL,
    is_anomaly    BIT          NOT NULL,
    computed_at   DATETIME2(0) NOT NULL CONSTRAINT df_anomaly_monthly_computed_at DEFAULT SYSDATETIME(),
    CONSTRAINT pk_anomaly_monthly PRIMARY KEY (metric, month_start)
);
GO

CREATE OR ALTER PROCEDURE analytics.usp_build_anomaly_monthly
    @z_flag DECIMAL(9,4) = 3.0
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    -- Monthly counts (rates from sums)
    DECLARE @m TABLE (metric VARCHAR(40), month_start DATE, year_month CHAR(7), n INT, k INT,
                      PRIMARY KEY (metric, month_start));
    WITH m AS (
        SELECT d.month_start, d.year_month, COUNT(*) AS n,
               SUM(CAST(f.is_default AS INT))                          AS k_default,
               SUM(IIF(ct.contract_type = 'Revolving loans', 1, 0))    AS k_revolving,
               SUM(IIF(f.credit_to_goods_band = 5, 1, 0))              AS k_high_ctg
        FROM analytics.fact_application f
        JOIN analytics.dim_date d           ON d.date_key = f.date_key
        JOIN analytics.dim_contract_type ct ON ct.contract_type_key = f.contract_type_key
        GROUP BY d.month_start, d.year_month
    )
    INSERT @m
    SELECT v.metric, m.month_start, m.year_month, m.n, v.k
    FROM m CROSS APPLY (VALUES ('default_rate', k_default), ('revolving_share', k_revolving),
                               ('high_credit_to_goods_share', k_high_ctg)) v (metric, k);

    DELETE FROM analytics.anomaly_monthly;

    -- Month by month, in order: reference = last 6 months not flagged for this metric
    DECLARE @metric VARCHAR(40), @ms DATE, @ym CHAR(7), @n INT, @k INT,
            @ref_n INT, @ref_k INT, @ref_cnt INT, @ref_list VARCHAR(60), @p FLOAT, @p_ref FLOAT, @z FLOAT;
    DECLARE c CURSOR LOCAL FAST_FORWARD FOR SELECT metric, month_start, year_month, n, k FROM @m ORDER BY metric, month_start;
    OPEN c;
    FETCH NEXT FROM c INTO @metric, @ms, @ym, @n, @k;
    WHILE @@FETCH_STATUS = 0
    BEGIN
        SELECT @ref_n = SUM(applications), @ref_k = SUM(events), @ref_cnt = COUNT(*),
               @ref_list = STRING_AGG(year_month, ',') WITHIN GROUP (ORDER BY month_start)
        FROM (SELECT TOP (6) applications, events, year_month, month_start
              FROM analytics.anomaly_monthly
              WHERE metric = @metric AND month_start < @ms AND is_anomaly = 0
              ORDER BY month_start DESC) r;

        SET @p = CAST(@k AS FLOAT) / @n;
        SET @p_ref = IIF(@ref_cnt = 6, CAST(@ref_k AS FLOAT) / @ref_n, NULL);
        SET @z = IIF(@p_ref > 0 AND @p_ref < 1, (@p - @p_ref) / SQRT(@p_ref * (1 - @p_ref) / @n), NULL);

        INSERT analytics.anomaly_monthly (metric, month_start, year_month, applications, events, value,
                                          ref_value_6m, ref_months, z_score, is_anomaly)
        VALUES (@metric, @ms, @ym, @n, @k, @p, @p_ref, IIF(@ref_cnt = 6, @ref_list, NULL), @z,
                IIF(ABS(@z) > @z_flag, 1, 0));

        FETCH NEXT FROM c INTO @metric, @ms, @ym, @n, @k;
    END;
    CLOSE c; DEALLOCATE c;
    SELECT COUNT(*) AS rows_built, SUM(CAST(is_anomaly AS INT)) AS anomalies FROM analytics.anomaly_monthly;
END;
GO

-- The Power BI view now reads from the table (same columns → the Power BI model is unchanged)
CREATE OR ALTER VIEW analytics.vw_pbi_anomaly_monthly AS
SELECT month_start, year_month, metric, applications, events, value, ref_value_6m, z_score, is_anomaly
FROM analytics.anomaly_monthly;
GO

/* Flagged months only (Executive Overview list) */
CREATE OR ALTER VIEW analytics.vw_pbi_anomaly_flags AS
SELECT year_month, metric, value, ref_value_6m, z_score
FROM analytics.anomaly_monthly
WHERE is_anomaly = 1;
GO
