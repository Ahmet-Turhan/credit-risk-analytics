-- 024: bureau + bureau_balance in $(RawDbName) (v2 9.1, D-035/D-036/D-041). Re-runnable.
-- raw.*   : exact text copy of the CSV columns (Kaggle order, lower case); empty field → NULL.
-- clean.* : typed copy; the 365243 placeholder in day columns → NULL (D-035); rows without valid keys → quarantine.
-- clean.vw_*_typed holds every conversion once; the load procedure and the conversion check both read it.
USE [$(RawDbName)];
GO

IF OBJECT_ID(N'raw.bureau', N'U') IS NULL
CREATE TABLE raw.bureau (
    sk_id_curr             VARCHAR(100) NULL,
    sk_id_bureau           VARCHAR(100) NULL,
    credit_active          VARCHAR(100) NULL,
    credit_currency        VARCHAR(100) NULL,
    days_credit            VARCHAR(100) NULL,
    credit_day_overdue     VARCHAR(100) NULL,
    days_credit_enddate    VARCHAR(100) NULL,
    days_enddate_fact      VARCHAR(100) NULL,
    amt_credit_max_overdue VARCHAR(100) NULL,
    cnt_credit_prolong     VARCHAR(100) NULL,
    amt_credit_sum         VARCHAR(100) NULL,
    amt_credit_sum_debt    VARCHAR(100) NULL,
    amt_credit_sum_limit   VARCHAR(100) NULL,
    amt_credit_sum_overdue VARCHAR(100) NULL,
    credit_type            VARCHAR(100) NULL,
    days_credit_update     VARCHAR(100) NULL,
    amt_annuity            VARCHAR(100) NULL,
    INDEX cci_raw_bureau CLUSTERED COLUMNSTORE
);
GO
IF OBJECT_ID(N'raw.bureau_balance', N'U') IS NULL
CREATE TABLE raw.bureau_balance (
    sk_id_bureau   VARCHAR(100) NULL,
    months_balance VARCHAR(100) NULL,
    status         VARCHAR(100) NULL,
    INDEX cci_raw_bureau_balance CLUSTERED COLUMNSTORE
);
GO

IF OBJECT_ID(N'clean.bureau', N'U') IS NULL
CREATE TABLE clean.bureau (
    sk_id_curr             INT           NOT NULL,
    sk_id_bureau           INT           NOT NULL,
    credit_active          VARCHAR(20)   NULL,
    credit_currency        VARCHAR(20)   NULL,
    days_credit            INT           NULL,
    credit_day_overdue     INT           NULL,
    days_credit_enddate    INT           NULL,     -- planned end date, may be > 0 (contract term, D-035)
    days_enddate_fact      INT           NULL,
    amt_credit_max_overdue DECIMAL(18,2) NULL,
    cnt_credit_prolong     INT           NULL,
    amt_credit_sum         DECIMAL(18,2) NULL,
    amt_credit_sum_debt    DECIMAL(18,2) NULL,     -- can be negative in the source
    amt_credit_sum_limit   DECIMAL(18,2) NULL,     -- can be negative in the source
    amt_credit_sum_overdue DECIMAL(18,2) NULL,
    credit_type            VARCHAR(60)   NULL,
    days_credit_update     INT           NULL,     -- > 0 = observed after the application → excluded from features (D-035)
    amt_annuity            DECIMAL(18,2) NULL,
    INDEX cci_clean_bureau CLUSTERED COLUMNSTORE
);
GO
IF OBJECT_ID(N'clean.bureau_balance', N'U') IS NULL
CREATE TABLE clean.bureau_balance (
    sk_id_bureau   INT      NOT NULL,
    months_balance SMALLINT NOT NULL,
    status         CHAR(1)  NULL,                  -- 0–5 = days-past-due bucket, C = closed, X = unknown
    INDEX cci_clean_bureau_balance CLUSTERED COLUMNSTORE
);
GO

CREATE OR ALTER VIEW clean.vw_bureau_typed AS
SELECT
    t.*,
    CASE WHEN t.sk_id_curr IS NULL OR t.sk_id_bureau IS NULL THEN 1 ELSE 0 END AS is_invalid_key,
    CONCAT(r.sk_id_curr, '|', r.sk_id_bureau) AS key_raw,
    -- non-empty values that could not be typed (the 365243 placeholder is not a failure)
      IIF(r.days_credit IS NOT NULL AND (n.days_credit IS NULL OR n.days_credit <> ROUND(n.days_credit, 0)), 1, 0)
    + IIF(r.credit_day_overdue IS NOT NULL AND (n.credit_day_overdue IS NULL OR n.credit_day_overdue <> ROUND(n.credit_day_overdue, 0)), 1, 0)
    + IIF(r.days_credit_enddate IS NOT NULL AND (n.days_credit_enddate IS NULL OR n.days_credit_enddate <> ROUND(n.days_credit_enddate, 0)), 1, 0)
    + IIF(r.days_enddate_fact IS NOT NULL AND (n.days_enddate_fact IS NULL OR n.days_enddate_fact <> ROUND(n.days_enddate_fact, 0)), 1, 0)
    + IIF(r.amt_credit_max_overdue IS NOT NULL AND t.amt_credit_max_overdue IS NULL, 1, 0)
    + IIF(r.cnt_credit_prolong IS NOT NULL AND (n.cnt_credit_prolong IS NULL OR n.cnt_credit_prolong <> ROUND(n.cnt_credit_prolong, 0)), 1, 0)
    + IIF(r.amt_credit_sum         IS NOT NULL AND t.amt_credit_sum IS NULL, 1, 0)
    + IIF(r.amt_credit_sum_debt    IS NOT NULL AND t.amt_credit_sum_debt IS NULL, 1, 0)
    + IIF(r.amt_credit_sum_limit   IS NOT NULL AND t.amt_credit_sum_limit IS NULL, 1, 0)
    + IIF(r.amt_credit_sum_overdue IS NOT NULL AND t.amt_credit_sum_overdue IS NULL, 1, 0)
    + IIF(r.days_credit_update IS NOT NULL AND (n.days_credit_update IS NULL OR n.days_credit_update <> ROUND(n.days_credit_update, 0)), 1, 0)
    + IIF(r.amt_annuity            IS NOT NULL AND t.amt_annuity IS NULL, 1, 0)
    + IIF(LEN(r.credit_active) > 20 OR LEN(r.credit_currency) > 20 OR LEN(r.credit_type) > 60, 1, 0)
      AS conversion_failures,
    (SELECT r.* FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS raw_row_json
FROM raw.bureau AS r
CROSS APPLY (SELECT
    TRY_CAST(r.days_credit AS DECIMAL(19,4)) AS days_credit,
    TRY_CAST(r.credit_day_overdue AS DECIMAL(19,4)) AS credit_day_overdue,
    TRY_CAST(r.days_credit_enddate AS DECIMAL(19,4)) AS days_credit_enddate,
    TRY_CAST(r.days_enddate_fact AS DECIMAL(19,4)) AS days_enddate_fact,
    TRY_CAST(r.cnt_credit_prolong AS DECIMAL(19,4)) AS cnt_credit_prolong,
    TRY_CAST(r.days_credit_update AS DECIMAL(19,4)) AS days_credit_update
) AS n          -- integers may be written as "-492.0" in the source
CROSS APPLY (SELECT
    TRY_CAST(r.sk_id_curr AS INT)                                AS sk_id_curr,
    TRY_CAST(r.sk_id_bureau AS INT)                              AS sk_id_bureau,
    CAST(r.credit_active AS VARCHAR(20))                         AS credit_active,
    CAST(r.credit_currency AS VARCHAR(20))                       AS credit_currency,
    NULLIF(CASE WHEN n.days_credit = ROUND(n.days_credit, 0) THEN CAST(n.days_credit AS INT) END, 365243) AS days_credit,
    CASE WHEN n.credit_day_overdue = ROUND(n.credit_day_overdue, 0) THEN CAST(n.credit_day_overdue AS INT) END AS credit_day_overdue,
    NULLIF(CASE WHEN n.days_credit_enddate = ROUND(n.days_credit_enddate, 0) THEN CAST(n.days_credit_enddate AS INT) END, 365243) AS days_credit_enddate,
    NULLIF(CASE WHEN n.days_enddate_fact = ROUND(n.days_enddate_fact, 0) THEN CAST(n.days_enddate_fact AS INT) END, 365243) AS days_enddate_fact,
    COALESCE(TRY_CAST(r.amt_credit_max_overdue AS DECIMAL(18,2)), TRY_CAST(TRY_CAST(r.amt_credit_max_overdue AS FLOAT) AS DECIMAL(18,2))) AS amt_credit_max_overdue,
    CASE WHEN n.cnt_credit_prolong = ROUND(n.cnt_credit_prolong, 0) THEN CAST(n.cnt_credit_prolong AS INT) END AS cnt_credit_prolong,
    COALESCE(TRY_CAST(r.amt_credit_sum AS DECIMAL(18,2)), TRY_CAST(TRY_CAST(r.amt_credit_sum AS FLOAT) AS DECIMAL(18,2))) AS amt_credit_sum,
    COALESCE(TRY_CAST(r.amt_credit_sum_debt AS DECIMAL(18,2)), TRY_CAST(TRY_CAST(r.amt_credit_sum_debt AS FLOAT) AS DECIMAL(18,2))) AS amt_credit_sum_debt,
    COALESCE(TRY_CAST(r.amt_credit_sum_limit AS DECIMAL(18,2)), TRY_CAST(TRY_CAST(r.amt_credit_sum_limit AS FLOAT) AS DECIMAL(18,2))) AS amt_credit_sum_limit,
    COALESCE(TRY_CAST(r.amt_credit_sum_overdue AS DECIMAL(18,2)), TRY_CAST(TRY_CAST(r.amt_credit_sum_overdue AS FLOAT) AS DECIMAL(18,2))) AS amt_credit_sum_overdue,
    CAST(r.credit_type AS VARCHAR(60))                           AS credit_type,
    NULLIF(CASE WHEN n.days_credit_update = ROUND(n.days_credit_update, 0) THEN CAST(n.days_credit_update AS INT) END, 365243) AS days_credit_update,
    COALESCE(TRY_CAST(r.amt_annuity AS DECIMAL(18,2)), TRY_CAST(TRY_CAST(r.amt_annuity AS FLOAT) AS DECIMAL(18,2))) AS amt_annuity
) AS t;
GO

CREATE OR ALTER VIEW clean.vw_bureau_balance_typed AS
SELECT
    t.*,
    CASE WHEN t.sk_id_bureau IS NULL OR t.months_balance IS NULL THEN 1 ELSE 0 END AS is_invalid_key,
    CONCAT(r.sk_id_bureau, '|', r.months_balance) AS key_raw,
    IIF(r.status IS NOT NULL AND r.status NOT IN ('0', '1', '2', '3', '4', '5', 'C', 'X'), 1, 0) AS conversion_failures,
    (SELECT r.* FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS raw_row_json
FROM raw.bureau_balance AS r
CROSS APPLY (SELECT
    TRY_CAST(r.sk_id_bureau AS INT)          AS sk_id_bureau,
    TRY_CAST(r.months_balance AS SMALLINT)   AS months_balance,
    CASE WHEN r.status IN ('0', '1', '2', '3', '4', '5', 'C', 'X') THEN CAST(r.status AS CHAR(1)) END AS status
) AS t;
GO

-- raw → clean for one table, in one transaction. Returns rows_clean, rows_quarantined, conversion_failures.
CREATE OR ALTER PROCEDURE clean.usp_load_bureau
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    BEGIN TRANSACTION;
    TRUNCATE TABLE clean.bureau;
    DELETE FROM ops.quarantine_history WHERE table_name = 'bureau';

    INSERT INTO clean.bureau WITH (TABLOCK)
        (sk_id_curr, sk_id_bureau, credit_active, credit_currency, days_credit, credit_day_overdue,
         days_credit_enddate, days_enddate_fact, amt_credit_max_overdue, cnt_credit_prolong, amt_credit_sum,
         amt_credit_sum_debt, amt_credit_sum_limit, amt_credit_sum_overdue, credit_type, days_credit_update, amt_annuity)
    SELECT sk_id_curr, sk_id_bureau, credit_active, credit_currency, days_credit, credit_day_overdue,
           days_credit_enddate, days_enddate_fact, amt_credit_max_overdue, cnt_credit_prolong, amt_credit_sum,
           amt_credit_sum_debt, amt_credit_sum_limit, amt_credit_sum_overdue, credit_type, days_credit_update, amt_annuity
    FROM clean.vw_bureau_typed
    WHERE is_invalid_key = 0;

    INSERT INTO ops.quarantine_history (table_name, key_raw, reason_code, raw_row_json)
    SELECT 'bureau', key_raw, 'invalid_key', raw_row_json
    FROM clean.vw_bureau_typed
    WHERE is_invalid_key = 1;
    COMMIT;

    SELECT (SELECT COUNT_BIG(*) FROM clean.bureau) AS rows_clean,
           (SELECT COUNT_BIG(*) FROM ops.quarantine_history WHERE table_name = 'bureau') AS rows_quarantined,
           (SELECT ISNULL(SUM(CAST(conversion_failures AS BIGINT)), 0) FROM clean.vw_bureau_typed WHERE is_invalid_key = 0) AS conversion_failures;
END;
GO

CREATE OR ALTER PROCEDURE clean.usp_load_bureau_balance
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    BEGIN TRANSACTION;
    TRUNCATE TABLE clean.bureau_balance;
    DELETE FROM ops.quarantine_history WHERE table_name = 'bureau_balance';

    INSERT INTO clean.bureau_balance WITH (TABLOCK) (sk_id_bureau, months_balance, status)
    SELECT sk_id_bureau, months_balance, status
    FROM clean.vw_bureau_balance_typed
    WHERE is_invalid_key = 0;

    INSERT INTO ops.quarantine_history (table_name, key_raw, reason_code, raw_row_json)
    SELECT 'bureau_balance', key_raw, 'invalid_key', raw_row_json
    FROM clean.vw_bureau_balance_typed
    WHERE is_invalid_key = 1;
    COMMIT;

    SELECT (SELECT COUNT_BIG(*) FROM clean.bureau_balance) AS rows_clean,
           (SELECT COUNT_BIG(*) FROM ops.quarantine_history WHERE table_name = 'bureau_balance') AS rows_quarantined,
           (SELECT ISNULL(SUM(CAST(conversion_failures AS BIGINT)), 0) FROM clean.vw_bureau_balance_typed WHERE is_invalid_key = 0) AS conversion_failures;
END;
GO
