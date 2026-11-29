-- 025: Customer-level bureau features in $(DbName), built from $(RawDbName) (v2 9.1b, D-035/D-037/D-041). Re-runnable.
-- One row per application in analytics.fact_application; customers without bureau records get has_bureau = 0
-- and NULL features ("No history", not zero). Rates are stored as numerator + denominator so segments use SUM/SUM.
USE [$(DbName)];
GO

IF OBJECT_ID(N'analytics.fact_customer_bureau', N'U') IS NULL
CREATE TABLE analytics.fact_customer_bureau (
    sk_id_curr                INT           NOT NULL,
    has_bureau                BIT           NOT NULL,   -- at least one usable bureau credit
    has_bureau_balance        BIT           NOT NULL,   -- at least one monthly status 0–5 for those credits
    bureau_credit_count       INT           NULL,
    bureau_active_count       INT           NULL,       -- credit_active = 'Active'
    bureau_closed_count       INT           NULL,       -- credit_active = 'Closed'
    bureau_active_debt        DECIMAL(18,2) NULL,       -- SUM of debt over active credits (empty/negative = 0)
    bureau_overdue_now_count  INT           NULL,       -- credit_day_overdue > 0
    bureau_max_overdue_amt    DECIMAL(18,2) NULL,       -- MAX of amt_credit_max_overdue (NULL if never reported)
    bureau_worst_status       TINYINT       NULL,       -- worst days-past-due bucket 0–5 ever (bureau_balance)
    bureau_months_known       INT           NULL,       -- months with status 0–5
    bureau_months_dpd         INT           NULL,       -- months with status 1–5 (share = dpd / known)
    built_at                  DATETIME2(0)  NOT NULL CONSTRAINT df_fact_customer_bureau_built_at DEFAULT SYSDATETIME(),
    CONSTRAINT pk_fact_customer_bureau PRIMARY KEY CLUSTERED (sk_id_curr),
    CONSTRAINT ck_fact_customer_bureau_status CHECK (bureau_worst_status BETWEEN 0 AND 5)
);
GO

-- One row per feature build (backed up with the analysis DB; the raw DB is not)
IF OBJECT_ID(N'ops.feature_build', N'U') IS NULL
CREATE TABLE ops.feature_build (
    feature_build_id      INT IDENTITY(1,1) NOT NULL CONSTRAINT pk_feature_build PRIMARY KEY,
    feature_set           VARCHAR(30)    NOT NULL,
    started_at            DATETIME2(0)   NOT NULL CONSTRAINT df_feature_build_started_at DEFAULT SYSDATETIME(),
    finished_at           DATETIME2(0)   NULL,
    status                VARCHAR(10)    NOT NULL CONSTRAINT df_feature_build_status DEFAULT 'RUNNING',
    rows_customers        INT            NULL,      -- = applications in fact_application
    rows_with_history     INT            NULL,
    source_rows_used      BIGINT         NULL,      -- parent rows behind the features
    child_rows_used       BIGINT         NULL,      -- child rows behind the features
    excluded_future_rows  BIGINT         NULL,      -- observed after the application (D-035), all customers
    orphan_child_rows     BIGINT         NULL,      -- child rows without a parent, all customers (D-037)
    error_message         NVARCHAR(2000) NULL,
    triggered_by          VARCHAR(50)    NULL,
    pipeline_version      VARCHAR(20)    NULL,
    CONSTRAINT ck_feature_build_status CHECK (status IN ('RUNNING', 'SUCCESS', 'FAILED'))
);
GO

-- Rebuilds analytics.fact_customer_bureau in one transaction and returns the counts for ops.feature_build.
-- Usable credit = bureau row of an applicant in the fact table, not updated after the application.
CREATE OR ALTER PROCEDURE analytics.usp_build_customer_bureau
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    -- Step 1: usable bureau credits of known applicants (point-in-time rule, D-035)
    CREATE TABLE #credit (
        sk_id_bureau INT NOT NULL PRIMARY KEY,
        sk_id_curr   INT NOT NULL
    );
    INSERT INTO #credit (sk_id_bureau, sk_id_curr)
    SELECT b.sk_id_bureau, b.sk_id_curr
    FROM [$(RawDbName)].clean.bureau AS b
    WHERE (b.days_credit_update IS NULL OR b.days_credit_update <= 0)
      AND EXISTS (SELECT 1 FROM analytics.fact_application AS f WHERE f.sk_id_curr = b.sk_id_curr);

    -- Step 2: bureau_balance → one row per credit (D-037), then per customer
    CREATE TABLE #balance (
        sk_id_curr    INT     NOT NULL PRIMARY KEY,
        worst_status  TINYINT NULL,
        months_known  INT     NOT NULL,
        months_dpd    INT     NOT NULL,
        rows_used     BIGINT  NOT NULL
    );
    WITH per_credit AS (
        SELECT bb.sk_id_bureau,
               MAX(CASE WHEN bb.status BETWEEN '0' AND '5' THEN CAST(bb.status AS TINYINT) END) AS worst_status,
               SUM(CASE WHEN bb.status BETWEEN '0' AND '5' THEN 1 ELSE 0 END)                AS months_known,
               SUM(CASE WHEN bb.status BETWEEN '1' AND '5' THEN 1 ELSE 0 END)                AS months_dpd,
               COUNT_BIG(*)                                                                  AS rows_used
        FROM [$(RawDbName)].clean.bureau_balance AS bb
        GROUP BY bb.sk_id_bureau
    )
    INSERT INTO #balance (sk_id_curr, worst_status, months_known, months_dpd, rows_used)
    SELECT c.sk_id_curr, MAX(p.worst_status), SUM(p.months_known), SUM(p.months_dpd), SUM(p.rows_used)
    FROM per_credit AS p
    JOIN #credit AS c ON c.sk_id_bureau = p.sk_id_bureau
    GROUP BY c.sk_id_curr;

    -- Step 3: bureau → one row per customer
    CREATE TABLE #bureau (
        sk_id_curr          INT           NOT NULL PRIMARY KEY,
        credit_count        INT           NOT NULL,
        active_count        INT           NOT NULL,
        closed_count        INT           NOT NULL,
        active_debt         DECIMAL(18,2) NULL,
        overdue_now_count   INT           NOT NULL,
        max_overdue_amt     DECIMAL(18,2) NULL
    );
    INSERT INTO #bureau
    SELECT b.sk_id_curr,
           COUNT(*),
           SUM(CASE WHEN b.credit_active = 'Active' THEN 1 ELSE 0 END),
           SUM(CASE WHEN b.credit_active = 'Closed' THEN 1 ELSE 0 END),
           SUM(CASE WHEN b.credit_active = 'Active' THEN IIF(b.amt_credit_sum_debt > 0, b.amt_credit_sum_debt, 0) ELSE 0 END),
           SUM(CASE WHEN b.credit_day_overdue > 0 THEN 1 ELSE 0 END),
           MAX(b.amt_credit_max_overdue)
    FROM [$(RawDbName)].clean.bureau AS b
    JOIN #credit AS c ON c.sk_id_bureau = b.sk_id_bureau
    GROUP BY b.sk_id_curr;

    -- Step 4: one row per application (left join → "No history" = NULL features)
    BEGIN TRANSACTION;
    TRUNCATE TABLE analytics.fact_customer_bureau;
    INSERT INTO analytics.fact_customer_bureau WITH (TABLOCK)
        (sk_id_curr, has_bureau, has_bureau_balance, bureau_credit_count, bureau_active_count, bureau_closed_count,
         bureau_active_debt, bureau_overdue_now_count, bureau_max_overdue_amt,
         bureau_worst_status, bureau_months_known, bureau_months_dpd)
    SELECT f.sk_id_curr,
           IIF(b.sk_id_curr IS NULL, 0, 1),
           IIF(bl.months_known > 0, 1, 0),
           b.credit_count, b.active_count, b.closed_count, b.active_debt, b.overdue_now_count, b.max_overdue_amt,
           bl.worst_status,
           CASE WHEN b.sk_id_curr IS NOT NULL THEN ISNULL(bl.months_known, 0) END,
           CASE WHEN b.sk_id_curr IS NOT NULL THEN ISNULL(bl.months_dpd, 0) END
    FROM analytics.fact_application AS f
    LEFT JOIN #bureau  AS b  ON b.sk_id_curr = f.sk_id_curr
    LEFT JOIN #balance AS bl ON bl.sk_id_curr = f.sk_id_curr;

    -- Reconciliation: one row per application; all usable credits counted exactly once
    DECLARE @fact INT = (SELECT COUNT(*) FROM analytics.fact_application),
            @rows INT = (SELECT COUNT(*) FROM analytics.fact_customer_bureau),
            @credits BIGINT = (SELECT COUNT_BIG(*) FROM #credit),
            @counted BIGINT = (SELECT ISNULL(SUM(CAST(bureau_credit_count AS BIGINT)), 0) FROM analytics.fact_customer_bureau);
    IF @rows <> @fact OR @counted <> @credits
    BEGIN
        DECLARE @msg NVARCHAR(400) = CONCAT('usp_build_customer_bureau: rows ', @rows, ' vs fact ', @fact,
                                            '; credits counted ', @counted, ' vs usable ', @credits);
        THROW 50101, @msg, 1;
    END;
    COMMIT;

    SELECT @rows AS rows_customers,
           (SELECT COUNT(*) FROM analytics.fact_customer_bureau WHERE has_bureau = 1) AS rows_with_history,
           @credits AS source_rows_used,
           (SELECT ISNULL(SUM(rows_used), 0) FROM #balance) AS child_rows_used,
           (SELECT COUNT_BIG(*) FROM [$(RawDbName)].clean.bureau WHERE days_credit_update > 0) AS excluded_future_rows,
           (SELECT COUNT_BIG(*) FROM [$(RawDbName)].clean.bureau_balance AS bb
             WHERE NOT EXISTS (SELECT 1 FROM [$(RawDbName)].clean.bureau AS b WHERE b.sk_id_bureau = bb.sk_id_bureau)
           ) AS orphan_child_rows;
END;
GO
SELECT OBJECT_ID(N'analytics.fact_customer_bureau') AS table_id, OBJECT_ID(N'analytics.usp_build_customer_bureau') AS proc_id;
GO
