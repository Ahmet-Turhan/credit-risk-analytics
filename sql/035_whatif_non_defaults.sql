-- 035: What-if reports the good customers an automatic rejection would lose (v2 9.4e, D-048).
-- rejected_non_defaults = rejected − defaults_avoided: the applications a rule would turn away although they did
-- not default; if the rule is used as a manual review trigger instead, this is the review workload that holds them.
-- Same function, procedure and grids as 034 with one more output column. Re-runnable.
USE [$(DbName)];
GO
CREATE OR ALTER FUNCTION ai.fn_whatif_policy (
    @max_credit_to_income  DECIMAL(10,4),
    @max_annuity_to_income DECIMAL(10,4),
    @max_credit_to_goods   DECIMAL(10,4),
    @from_month            CHAR(7),
    @to_month              CHAR(7),
    @max_prev_refusals_2y  INT
)
RETURNS TABLE
AS RETURN
WITH f AS (
    SELECT fa.is_default,
           CASE WHEN (@max_credit_to_income  IS NOT NULL AND fa.credit_to_income  > @max_credit_to_income)
                  OR (@max_annuity_to_income IS NOT NULL AND fa.annuity_to_income > @max_annuity_to_income)
                  OR (@max_credit_to_goods   IS NOT NULL AND fa.credit_to_goods   > @max_credit_to_goods)
                  OR (@max_prev_refusals_2y  IS NOT NULL AND p.prev_refused_count_2y > @max_prev_refusals_2y)
                THEN 1 ELSE 0 END AS is_rejected,
           CASE WHEN (@max_annuity_to_income IS NOT NULL AND fa.annuity_to_income IS NULL)
                  OR (@max_credit_to_goods   IS NOT NULL AND fa.credit_to_goods   IS NULL)
                  OR (@max_prev_refusals_2y  IS NOT NULL AND p.prev_refused_count_2y IS NULL)
                THEN 1 ELSE 0 END AS rule_not_applicable
    FROM analytics.fact_application fa
    JOIN analytics.dim_date d ON d.date_key = fa.date_key
    LEFT JOIN analytics.fact_customer_prev p ON p.sk_id_curr = fa.sk_id_curr
    WHERE (@from_month IS NULL OR d.year_month >= @from_month)
      AND (@to_month   IS NULL OR d.year_month <= @to_month)
), t AS (
    SELECT COUNT(*)                                              AS applications,
           SUM(CAST(is_default AS INT))                          AS defaults,
           SUM(1 - is_rejected)                                  AS approved,
           SUM(IIF(is_rejected = 0, CAST(is_default AS INT), 0)) AS approved_defaults,
           SUM(is_rejected)                                      AS rejected,
           SUM(IIF(is_rejected = 1, CAST(is_default AS INT), 0)) AS rejected_defaults,
           SUM(rule_not_applicable)                              AS rule_not_applicable
    FROM f
)
SELECT applications, defaults,
       CAST(defaults * 1.0 / NULLIF(applications, 0) AS DECIMAL(9,6))               AS baseline_default_rate,
       approved,
       CAST(approved * 1.0 / NULLIF(applications, 0) AS DECIMAL(9,6))               AS approval_rate,
       CAST(approved_defaults * 1.0 / NULLIF(approved, 0) AS DECIMAL(9,6))          AS approved_default_rate,
       rejected,
       CAST(rejected_defaults * 1.0 / NULLIF(rejected, 0) AS DECIMAL(9,6))          AS rejected_default_rate,
       rejected_defaults                                                             AS defaults_avoided,
       rejected - rejected_defaults                                                  AS rejected_non_defaults,
       CAST(rejected_defaults * 1.0 / NULLIF(defaults, 0) AS DECIMAL(9,6))          AS share_of_defaults_avoided,
       CAST((defaults * 1.0 / NULLIF(applications, 0)) - (approved_defaults * 1.0 / NULLIF(approved, 0))
            AS DECIMAL(9,6))                                                         AS default_rate_improvement,
       rule_not_applicable
FROM t;
GO

CREATE OR ALTER PROCEDURE ai.usp_whatif_policy
    @max_credit_to_income  DECIMAL(10,4) = NULL,
    @max_annuity_to_income DECIMAL(10,4) = NULL,
    @max_credit_to_goods   DECIMAL(10,4) = NULL,
    @from_month            CHAR(7)       = NULL,   -- 'YYYY-MM'; all data if empty
    @to_month              CHAR(7)       = NULL,
    @max_prev_refusals_2y  INT           = NULL    -- v2: reject if refusals in the last two years > limit
AS
BEGIN
    SET NOCOUNT ON;
    IF @max_credit_to_income IS NULL AND @max_annuity_to_income IS NULL AND @max_credit_to_goods IS NULL
       AND @max_prev_refusals_2y IS NULL
        THROW 50030, N'Provide at least one limit (@max_credit_to_income, @max_annuity_to_income, @max_credit_to_goods, @max_prev_refusals_2y).', 1;
    IF @max_prev_refusals_2y < 0
        THROW 50031, N'@max_prev_refusals_2y must be 0 or more.', 1;
    SELECT @max_credit_to_income AS max_credit_to_income, @max_annuity_to_income AS max_annuity_to_income,
           @max_credit_to_goods AS max_credit_to_goods, @max_prev_refusals_2y AS max_prev_refusals_2y,
           COALESCE(@from_month, 'all') AS from_month, COALESCE(@to_month, 'all') AS to_month, w.*
    FROM ai.fn_whatif_policy(@max_credit_to_income, @max_annuity_to_income, @max_credit_to_goods,
                             @from_month, @to_month, @max_prev_refusals_2y) AS w;
END;
GO

/* Power BI What-If page: scenario table for credit/goods price limits 1.00 … 1.50 (step 0.05) (11 rows) – unchanged figures */
CREATE OR ALTER VIEW analytics.vw_pbi_whatif_grid AS
SELECT g.max_credit_to_goods, FORMAT(g.max_credit_to_goods, '0.00', 'en-US') AS limit_label, w.*
FROM (VALUES (CAST(1.00 AS DECIMAL(10,4))), (1.05), (1.10), (1.15), (1.20), (1.25),
             (1.30), (1.35), (1.40), (1.45), (1.50)) g (max_credit_to_goods)
CROSS APPLY ai.fn_whatif_policy(NULL, NULL, g.max_credit_to_goods, NULL, NULL, NULL) AS w;
GO

/* Power BI: scenario table for refusal limits 0 … 5 (6 rows), all loaded data */
CREATE OR ALTER VIEW analytics.vw_pbi_whatif_refusal_grid AS
SELECT g.max_prev_refusals_2y, CAST(g.max_prev_refusals_2y AS VARCHAR(2)) AS limit_label, w.*
FROM (VALUES (0), (1), (2), (3), (4), (5)) g (max_prev_refusals_2y)
CROSS APPLY ai.fn_whatif_policy(NULL, NULL, NULL, NULL, NULL, g.max_prev_refusals_2y) AS w;
GO
SELECT COUNT(*) AS grid_columns FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'vw_pbi_whatif_grid' AND COLUMN_NAME = 'rejected_non_defaults';
GO
