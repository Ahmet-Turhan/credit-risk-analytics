-- 031: Customer-level repayment features in $(DbName), built from $(RawDbName) (v2 9.3, D-035/D-037/D-044). Re-runnable.
-- One table per source, one row per application in analytics.fact_application; no records → has_* = 0, NULL features.
-- These tables carry sk_id_curr, so they are aggregated by it directly; rows without a previous_application
-- parent still count and are reported as orphan_child_rows. Shares are stored as numerator + denominator.
USE [$(DbName)];
GO

IF OBJECT_ID(N'analytics.fact_customer_installments', N'U') IS NULL
CREATE TABLE analytics.fact_customer_installments (
    sk_id_curr             INT           NOT NULL,
    has_installments       BIT           NOT NULL,
    inst_count             INT           NULL,       -- instalments (sk_id_prev × version × number)
    inst_paid_count        INT           NULL,       -- instalments with at least one payment
    inst_late_count        INT           NULL,       -- last payment after the due day (late share = late / paid)
    inst_underpaid_count   INT           NULL,       -- sum of payments below the instalment amount (share = / paid)
    inst_max_days_late     INT           NULL,       -- largest delay of the last payment in days (0 = never late)
    built_at               DATETIME2(0)  NOT NULL CONSTRAINT df_fact_customer_installments_built_at DEFAULT SYSDATETIME(),
    CONSTRAINT pk_fact_customer_installments PRIMARY KEY CLUSTERED (sk_id_curr)
);
GO
IF OBJECT_ID(N'analytics.fact_customer_pos', N'U') IS NULL
CREATE TABLE analytics.fact_customer_pos (
    sk_id_curr             INT           NOT NULL,
    has_pos                BIT           NOT NULL,
    pos_loan_count         INT           NULL,       -- distinct POS / cash loans
    pos_months             INT           NULL,       -- monthly rows
    pos_dpd_months         INT           NULL,       -- months with sk_dpd > 0 (share = / pos_months)
    pos_max_dpd            INT           NULL,       -- MAX of sk_dpd
    built_at               DATETIME2(0)  NOT NULL CONSTRAINT df_fact_customer_pos_built_at DEFAULT SYSDATETIME(),
    CONSTRAINT pk_fact_customer_pos PRIMARY KEY CLUSTERED (sk_id_curr)
);
GO
IF OBJECT_ID(N'analytics.fact_customer_card', N'U') IS NULL
CREATE TABLE analytics.fact_customer_card (
    sk_id_curr             INT           NOT NULL,
    has_credit_card        BIT           NOT NULL,
    cc_card_count          INT           NULL,       -- distinct cards
    cc_months              INT           NULL,       -- monthly rows
    cc_dpd_months          INT           NULL,       -- months with sk_dpd > 0 (share = / cc_months)
    cc_max_dpd             INT           NULL,       -- MAX of sk_dpd
    cc_balance_sum         DECIMAL(18,2) NULL,       -- SUM of positive balances in months with a limit > 0
    cc_limit_sum           DECIMAL(18,2) NULL,       -- SUM of limits > 0 (utilisation = balance_sum / limit_sum)
    built_at               DATETIME2(0)  NOT NULL CONSTRAINT df_fact_customer_card_built_at DEFAULT SYSDATETIME(),
    CONSTRAINT pk_fact_customer_card PRIMARY KEY CLUSTERED (sk_id_curr)
);
GO

-- Instalments: payment rows → one row per instalment (split payments, D-044) → one row per customer.
CREATE OR ALTER PROCEDURE analytics.usp_build_customer_installments
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    CREATE TABLE #inst (
        sk_id_curr     INT    NOT NULL PRIMARY KEY,
        inst_count     INT    NOT NULL,
        paid_count     INT    NOT NULL,
        late_count     INT    NOT NULL,
        underpaid_count INT   NOT NULL,
        max_days_late  INT    NULL,
        rows_used      BIGINT NOT NULL
    );
    WITH per_instalment AS (
        SELECT i.sk_id_curr, i.sk_id_prev, i.num_instalment_version, i.num_instalment_number,
               MIN(i.days_instalment)    AS due_day,
               MAX(i.amt_instalment)     AS due_amt,
               SUM(i.amt_payment)        AS paid_amt,
               MAX(i.days_entry_payment) AS last_payment_day,
               COUNT_BIG(*)              AS rows_used
        FROM [$(RawDbName)].clean.installments_payments AS i
        WHERE (i.days_instalment IS NULL OR i.days_instalment <= 0)
          AND (i.days_entry_payment IS NULL OR i.days_entry_payment <= 0)
          AND EXISTS (SELECT 1 FROM analytics.fact_application AS f WHERE f.sk_id_curr = i.sk_id_curr)
        GROUP BY i.sk_id_curr, i.sk_id_prev, i.num_instalment_version, i.num_instalment_number
    )
    INSERT INTO #inst
    SELECT sk_id_curr,
           COUNT(*),
           SUM(CASE WHEN last_payment_day IS NOT NULL THEN 1 ELSE 0 END),
           SUM(CASE WHEN last_payment_day > due_day THEN 1 ELSE 0 END),
           SUM(CASE WHEN last_payment_day IS NOT NULL AND paid_amt < due_amt THEN 1 ELSE 0 END),
           MAX(CASE WHEN last_payment_day IS NOT NULL THEN IIF(last_payment_day > due_day, last_payment_day - due_day, 0) END),
           SUM(rows_used)
    FROM per_instalment
    GROUP BY sk_id_curr;

    BEGIN TRANSACTION;
    TRUNCATE TABLE analytics.fact_customer_installments;
    INSERT INTO analytics.fact_customer_installments WITH (TABLOCK)
        (sk_id_curr, has_installments, inst_count, inst_paid_count, inst_late_count, inst_underpaid_count, inst_max_days_late)
    SELECT f.sk_id_curr, IIF(x.sk_id_curr IS NULL, 0, 1),
           x.inst_count, x.paid_count, x.late_count, x.underpaid_count, x.max_days_late
    FROM analytics.fact_application AS f
    LEFT JOIN #inst AS x ON x.sk_id_curr = f.sk_id_curr;

    DECLARE @fact INT = (SELECT COUNT(*) FROM analytics.fact_application),
            @rows INT = (SELECT COUNT(*) FROM analytics.fact_customer_installments),
            @usable BIGINT = (SELECT ISNULL(SUM(CAST(inst_count AS BIGINT)), 0) FROM #inst),
            @counted BIGINT = (SELECT ISNULL(SUM(CAST(inst_count AS BIGINT)), 0) FROM analytics.fact_customer_installments);
    IF @rows <> @fact OR @counted <> @usable
    BEGIN
        DECLARE @msg NVARCHAR(400) = CONCAT('usp_build_customer_installments: rows ', @rows, ' vs fact ', @fact,
                                            '; instalments counted ', @counted, ' vs usable ', @usable);
        THROW 50103, @msg, 1;
    END;
    COMMIT;

    SELECT @rows AS rows_customers,
           (SELECT COUNT(*) FROM analytics.fact_customer_installments WHERE has_installments = 1) AS rows_with_history,
           @usable AS source_rows_used,                                   -- instalments
           (SELECT ISNULL(SUM(rows_used), 0) FROM #inst) AS child_rows_used,  -- payment rows behind them
           (SELECT COUNT_BIG(*) FROM [$(RawDbName)].clean.installments_payments
             WHERE days_instalment > 0 OR days_entry_payment > 0) AS excluded_future_rows,
           (SELECT COUNT_BIG(*) FROM [$(RawDbName)].clean.installments_payments AS i
             WHERE NOT EXISTS (SELECT 1 FROM [$(RawDbName)].clean.previous_application AS p WHERE p.sk_id_prev = i.sk_id_prev)
           ) AS orphan_child_rows;
END;
GO

CREATE OR ALTER PROCEDURE analytics.usp_build_customer_pos
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    CREATE TABLE #pos (
        sk_id_curr  INT NOT NULL PRIMARY KEY,
        loan_count  INT NOT NULL,
        months      INT NOT NULL,
        dpd_months  INT NOT NULL,
        max_dpd     INT NULL
    );
    INSERT INTO #pos
    SELECT p.sk_id_curr, COUNT(DISTINCT p.sk_id_prev), COUNT(*),
           SUM(CASE WHEN p.sk_dpd > 0 THEN 1 ELSE 0 END), MAX(p.sk_dpd)
    FROM [$(RawDbName)].clean.pos_cash_balance AS p
    WHERE p.months_balance <= 0
      AND EXISTS (SELECT 1 FROM analytics.fact_application AS f WHERE f.sk_id_curr = p.sk_id_curr)
    GROUP BY p.sk_id_curr;

    BEGIN TRANSACTION;
    TRUNCATE TABLE analytics.fact_customer_pos;
    INSERT INTO analytics.fact_customer_pos WITH (TABLOCK)
        (sk_id_curr, has_pos, pos_loan_count, pos_months, pos_dpd_months, pos_max_dpd)
    SELECT f.sk_id_curr, IIF(x.sk_id_curr IS NULL, 0, 1), x.loan_count, x.months, x.dpd_months, x.max_dpd
    FROM analytics.fact_application AS f
    LEFT JOIN #pos AS x ON x.sk_id_curr = f.sk_id_curr;

    DECLARE @fact INT = (SELECT COUNT(*) FROM analytics.fact_application),
            @rows INT = (SELECT COUNT(*) FROM analytics.fact_customer_pos),
            @usable BIGINT = (SELECT ISNULL(SUM(CAST(months AS BIGINT)), 0) FROM #pos),
            @counted BIGINT = (SELECT ISNULL(SUM(CAST(pos_months AS BIGINT)), 0) FROM analytics.fact_customer_pos);
    IF @rows <> @fact OR @counted <> @usable
    BEGIN
        DECLARE @msg NVARCHAR(400) = CONCAT('usp_build_customer_pos: rows ', @rows, ' vs fact ', @fact,
                                            '; months counted ', @counted, ' vs usable ', @usable);
        THROW 50104, @msg, 1;
    END;
    COMMIT;

    SELECT @rows AS rows_customers,
           (SELECT COUNT(*) FROM analytics.fact_customer_pos WHERE has_pos = 1) AS rows_with_history,
           @usable AS source_rows_used,
           (SELECT COUNT_BIG(*) FROM [$(RawDbName)].clean.pos_cash_balance WHERE months_balance > 0) AS excluded_future_rows,
           (SELECT COUNT_BIG(*) FROM [$(RawDbName)].clean.pos_cash_balance AS c
             WHERE NOT EXISTS (SELECT 1 FROM [$(RawDbName)].clean.previous_application AS p WHERE p.sk_id_prev = c.sk_id_prev)
           ) AS orphan_child_rows;
END;
GO

CREATE OR ALTER PROCEDURE analytics.usp_build_customer_card
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    CREATE TABLE #card (
        sk_id_curr   INT           NOT NULL PRIMARY KEY,
        card_count   INT           NOT NULL,
        months       INT           NOT NULL,
        dpd_months   INT           NOT NULL,
        max_dpd      INT           NULL,
        balance_sum  DECIMAL(18,2) NOT NULL,
        limit_sum    DECIMAL(18,2) NOT NULL
    );
    INSERT INTO #card
    SELECT c.sk_id_curr, COUNT(DISTINCT c.sk_id_prev), COUNT(*),
           SUM(CASE WHEN c.sk_dpd > 0 THEN 1 ELSE 0 END), MAX(c.sk_dpd),
           SUM(CASE WHEN c.amt_credit_limit_actual > 0 AND c.amt_balance > 0 THEN c.amt_balance ELSE 0 END),
           SUM(CASE WHEN c.amt_credit_limit_actual > 0 THEN c.amt_credit_limit_actual ELSE 0 END)
    FROM [$(RawDbName)].clean.credit_card_balance AS c
    WHERE c.months_balance <= 0
      AND EXISTS (SELECT 1 FROM analytics.fact_application AS f WHERE f.sk_id_curr = c.sk_id_curr)
    GROUP BY c.sk_id_curr;

    BEGIN TRANSACTION;
    TRUNCATE TABLE analytics.fact_customer_card;
    INSERT INTO analytics.fact_customer_card WITH (TABLOCK)
        (sk_id_curr, has_credit_card, cc_card_count, cc_months, cc_dpd_months, cc_max_dpd, cc_balance_sum, cc_limit_sum)
    SELECT f.sk_id_curr, IIF(x.sk_id_curr IS NULL, 0, 1),
           x.card_count, x.months, x.dpd_months, x.max_dpd, x.balance_sum, x.limit_sum
    FROM analytics.fact_application AS f
    LEFT JOIN #card AS x ON x.sk_id_curr = f.sk_id_curr;

    DECLARE @fact INT = (SELECT COUNT(*) FROM analytics.fact_application),
            @rows INT = (SELECT COUNT(*) FROM analytics.fact_customer_card),
            @usable BIGINT = (SELECT ISNULL(SUM(CAST(months AS BIGINT)), 0) FROM #card),
            @counted BIGINT = (SELECT ISNULL(SUM(CAST(cc_months AS BIGINT)), 0) FROM analytics.fact_customer_card);
    IF @rows <> @fact OR @counted <> @usable
    BEGIN
        DECLARE @msg NVARCHAR(400) = CONCAT('usp_build_customer_card: rows ', @rows, ' vs fact ', @fact,
                                            '; months counted ', @counted, ' vs usable ', @usable);
        THROW 50105, @msg, 1;
    END;
    COMMIT;

    SELECT @rows AS rows_customers,
           (SELECT COUNT(*) FROM analytics.fact_customer_card WHERE has_credit_card = 1) AS rows_with_history,
           @usable AS source_rows_used,
           (SELECT COUNT_BIG(*) FROM [$(RawDbName)].clean.credit_card_balance WHERE months_balance > 0) AS excluded_future_rows,
           (SELECT COUNT_BIG(*) FROM [$(RawDbName)].clean.credit_card_balance AS c
             WHERE NOT EXISTS (SELECT 1 FROM [$(RawDbName)].clean.previous_application AS p WHERE p.sk_id_prev = c.sk_id_prev)
           ) AS orphan_child_rows;
END;
GO
SELECT OBJECT_ID(N'analytics.usp_build_customer_installments') AS inst_proc,
       OBJECT_ID(N'analytics.usp_build_customer_pos') AS pos_proc,
       OBJECT_ID(N'analytics.usp_build_customer_card') AS card_proc;
GO
