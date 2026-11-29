-- 014: Policy scenario (What-If). "What if we had rejected applications above this ratio?"
-- The calculation lives in ONE place: ai.fn_whatif_policy (inline table-valued function). The procedure (Claude) and the Power BI scenario table
-- (analytics.vw_pbi_whatif_grid) use the same function (D-006). Claude only interprets.
-- Rule: if a limit is given, applications with ratio > limit are rejected. Applications with an empty ratio (e.g. revolving loans have no goods price)
-- are not rejected by that rule (rule not applicable) – counted separately in the output.
-- Example: EXEC ai.usp_whatif_policy @max_credit_to_goods = 1.25;
USE [$(DbName)];
GO
CREATE OR ALTER FUNCTION ai.fn_whatif_policy (
    @max_credit_to_income  DECIMAL(10,4),
    @max_annuity_to_income DECIMAL(10,4),
    @max_credit_to_goods   DECIMAL(10,4),
    @from_month            CHAR(7),
    @to_month              CHAR(7)
)
RETURNS TABLE
AS RETURN
WITH f AS (
    SELECT fa.is_default,
           CASE WHEN (@max_credit_to_income  IS NOT NULL AND fa.credit_to_income  > @max_credit_to_income)
                  OR (@max_annuity_to_income IS NOT NULL AND fa.annuity_to_income > @max_annuity_to_income)
                  OR (@max_credit_to_goods   IS NOT NULL AND fa.credit_to_goods   > @max_credit_to_goods)
                THEN 1 ELSE 0 END AS is_rejected,
           CASE WHEN (@max_annuity_to_income IS NOT NULL AND fa.annuity_to_income IS NULL)
                  OR (@max_credit_to_goods   IS NOT NULL AND fa.credit_to_goods   IS NULL)
                THEN 1 ELSE 0 END AS rule_not_applicable
    FROM analytics.fact_application fa
    JOIN analytics.dim_date d ON d.date_key = fa.date_key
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
    @to_month              CHAR(7)       = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @max_credit_to_income IS NULL AND @max_annuity_to_income IS NULL AND @max_credit_to_goods IS NULL
        THROW 50030, N'Provide at least one limit (@max_credit_to_income, @max_annuity_to_income, @max_credit_to_goods).', 1;
    SELECT @max_credit_to_income AS max_credit_to_income, @max_annuity_to_income AS max_annuity_to_income,
           @max_credit_to_goods AS max_credit_to_goods,
           COALESCE(@from_month, 'all') AS from_month, COALESCE(@to_month, 'all') AS to_month, w.*
    FROM ai.fn_whatif_policy(@max_credit_to_income, @max_annuity_to_income, @max_credit_to_goods,
                             @from_month, @to_month) AS w;
END;
GO

/* Power BI What-If page: scenario table for credit/goods price limits 1.00 … 1.50 (step 0.05) (11 rows) */
CREATE OR ALTER VIEW analytics.vw_pbi_whatif_grid AS
SELECT g.max_credit_to_goods, FORMAT(g.max_credit_to_goods, '0.00', 'en-US') AS limit_label, w.*
FROM (VALUES (CAST(1.00 AS DECIMAL(10,4))), (1.05), (1.10), (1.15), (1.20), (1.25),
             (1.30), (1.35), (1.40), (1.45), (1.50)) g (max_credit_to_goods)
CROSS APPLY ai.fn_whatif_policy(NULL, NULL, g.max_credit_to_goods, NULL, NULL) AS w;
GO
