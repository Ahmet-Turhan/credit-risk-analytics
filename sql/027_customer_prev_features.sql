-- 027: Customer-level previous-application features in $(DbName), built from $(RawDbName) (v2 9.2, D-035/D-037/D-043).
-- One row per application in analytics.fact_application; no earlier application → has_prev_application = 0, NULL features.
-- Shares are stored as numerator + denominator (segment rate = SUM/SUM). Re-runnable.
USE [$(DbName)];
GO

IF OBJECT_ID(N'analytics.fact_customer_prev', N'U') IS NULL
CREATE TABLE analytics.fact_customer_prev (
    sk_id_curr                INT           NOT NULL,
    has_prev_application      BIT           NOT NULL,   -- at least one usable earlier application
    prev_count                INT           NULL,       -- usable earlier applications
    prev_approved_count       INT           NULL,       -- name_contract_status = Approved
    prev_refused_count        INT           NULL,       -- Refused (refusal share = refused / prev_count)
    prev_canceled_count       INT           NULL,       -- Canceled
    prev_unused_count         INT           NULL,       -- Unused offer
    prev_refused_count_2y     INT           NULL,       -- Refused with days_decision >= -730
    prev_count_2y             INT           NULL,       -- usable applications with days_decision >= -730
    prev_days_since_last      INT           NULL,       -- days between the latest earlier decision and the application
    prev_approved_credit_sum  DECIMAL(18,2) NULL,       -- SUM of amt_credit over approved applications
    built_at                  DATETIME2(0)  NOT NULL CONSTRAINT df_fact_customer_prev_built_at DEFAULT SYSDATETIME(),
    CONSTRAINT pk_fact_customer_prev PRIMARY KEY CLUSTERED (sk_id_curr)
);
GO

-- Rows dropped by a feature-set rule other than the point-in-time rule (here: superseded applications)
IF COL_LENGTH(N'ops.feature_build', N'excluded_rule_rows') IS NULL
    ALTER TABLE ops.feature_build ADD excluded_rule_rows BIGINT NULL;
GO

-- Usable application = row of an applicant in the fact table, decided on or before day 0 (D-035),
-- and the last application for its contract (flag_last_appl_per_contract = 'Y', D-043).
CREATE OR ALTER PROCEDURE analytics.usp_build_customer_prev
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    CREATE TABLE #prev (
        sk_id_curr          INT           NOT NULL PRIMARY KEY,
        prev_count          INT           NOT NULL,
        approved_count      INT           NOT NULL,
        refused_count       INT           NOT NULL,
        canceled_count      INT           NOT NULL,
        unused_count        INT           NOT NULL,
        refused_count_2y    INT           NOT NULL,
        count_2y            INT           NOT NULL,
        days_since_last     INT           NULL,
        approved_credit_sum DECIMAL(18,2) NOT NULL
    );
    INSERT INTO #prev
    SELECT p.sk_id_curr,
           COUNT(*),
           SUM(CASE WHEN p.name_contract_status = 'Approved' THEN 1 ELSE 0 END),
           SUM(CASE WHEN p.name_contract_status = 'Refused' THEN 1 ELSE 0 END),
           SUM(CASE WHEN p.name_contract_status = 'Canceled' THEN 1 ELSE 0 END),
           SUM(CASE WHEN p.name_contract_status = 'Unused offer' THEN 1 ELSE 0 END),
           SUM(CASE WHEN p.name_contract_status = 'Refused' AND p.days_decision >= -730 THEN 1 ELSE 0 END),
           SUM(CASE WHEN p.days_decision >= -730 THEN 1 ELSE 0 END),
           -MAX(p.days_decision),
           SUM(CASE WHEN p.name_contract_status = 'Approved' THEN ISNULL(p.amt_credit, 0) ELSE 0 END)
    FROM [$(RawDbName)].clean.previous_application AS p
    WHERE p.days_decision <= 0
      AND p.flag_last_appl_per_contract = 'Y'
      AND EXISTS (SELECT 1 FROM analytics.fact_application AS f WHERE f.sk_id_curr = p.sk_id_curr)
    GROUP BY p.sk_id_curr;

    BEGIN TRANSACTION;
    TRUNCATE TABLE analytics.fact_customer_prev;
    INSERT INTO analytics.fact_customer_prev WITH (TABLOCK)
        (sk_id_curr, has_prev_application, prev_count, prev_approved_count, prev_refused_count, prev_canceled_count,
         prev_unused_count, prev_refused_count_2y, prev_count_2y, prev_days_since_last, prev_approved_credit_sum)
    SELECT f.sk_id_curr, IIF(p.sk_id_curr IS NULL, 0, 1),
           p.prev_count, p.approved_count, p.refused_count, p.canceled_count, p.unused_count,
           p.refused_count_2y, p.count_2y, p.days_since_last, p.approved_credit_sum
    FROM analytics.fact_application AS f
    LEFT JOIN #prev AS p ON p.sk_id_curr = f.sk_id_curr;

    -- Reconciliation: one row per application; every usable application counted exactly once
    DECLARE @fact INT = (SELECT COUNT(*) FROM analytics.fact_application),
            @rows INT = (SELECT COUNT(*) FROM analytics.fact_customer_prev),
            @usable BIGINT = (SELECT ISNULL(SUM(CAST(prev_count AS BIGINT)), 0) FROM #prev),
            @counted BIGINT = (SELECT ISNULL(SUM(CAST(prev_count AS BIGINT)), 0) FROM analytics.fact_customer_prev);
    IF @rows <> @fact OR @counted <> @usable
    BEGIN
        DECLARE @msg NVARCHAR(400) = CONCAT('usp_build_customer_prev: rows ', @rows, ' vs fact ', @fact,
                                            '; applications counted ', @counted, ' vs usable ', @usable);
        THROW 50102, @msg, 1;
    END;
    COMMIT;

    SELECT @rows AS rows_customers,
           (SELECT COUNT(*) FROM analytics.fact_customer_prev WHERE has_prev_application = 1) AS rows_with_history,
           @usable AS source_rows_used,
           (SELECT COUNT_BIG(*) FROM [$(RawDbName)].clean.previous_application WHERE days_decision > 0) AS excluded_future_rows,
           (SELECT COUNT_BIG(*) FROM [$(RawDbName)].clean.previous_application
             WHERE flag_last_appl_per_contract <> 'Y' OR flag_last_appl_per_contract IS NULL) AS excluded_rule_rows;
END;
GO
SELECT OBJECT_ID(N'analytics.fact_customer_prev') AS table_id, OBJECT_ID(N'analytics.usp_build_customer_prev') AS proc_id;
GO
