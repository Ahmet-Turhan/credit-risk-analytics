-- 014: Politika senaryosu (What-If). "Bu oranın üstündekileri reddetseydik ne olurdu?"
-- Onay oranı ve temerrüt oranı SADECE burada hesaplanır (PLAN Bölüm 5: approval_rate_whatif). Claude yalnızca yorumlar.
-- Kural: bir sınır verilmişse oran > sınır olan başvuru reddedilir. Oranı boş olan başvuru (ör. döner kredide mal fiyatı yok)
-- o kural için reddedilmez (kural uygulanamaz) – çıktıda ayrıca sayılır.
-- Örnek: EXEC ai.usp_whatif_policy @max_credit_to_goods = 1.25;
USE [$(DbName)];
GO
CREATE OR ALTER PROCEDURE ai.usp_whatif_policy
    @max_credit_to_income  DECIMAL(10,4) = NULL,
    @max_annuity_to_income DECIMAL(10,4) = NULL,
    @max_credit_to_goods   DECIMAL(10,4) = NULL,
    @from_month            CHAR(7)       = NULL,   -- 'YYYY-MM'; boşsa tüm veri
    @to_month              CHAR(7)       = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @max_credit_to_income IS NULL AND @max_annuity_to_income IS NULL AND @max_credit_to_goods IS NULL
        THROW 50030, N'Provide at least one limit (@max_credit_to_income, @max_annuity_to_income, @max_credit_to_goods).', 1;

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
        SELECT COUNT(*)                                      AS applications,
               SUM(CAST(is_default AS INT))                  AS defaults,
               SUM(1 - is_rejected)                          AS approved,
               SUM(IIF(is_rejected = 0, CAST(is_default AS INT), 0)) AS approved_defaults,
               SUM(is_rejected)                              AS rejected,
               SUM(IIF(is_rejected = 1, CAST(is_default AS INT), 0)) AS rejected_defaults,
               SUM(rule_not_applicable)                      AS rule_not_applicable
        FROM f
    )
    SELECT @max_credit_to_income AS max_credit_to_income, @max_annuity_to_income AS max_annuity_to_income,
           @max_credit_to_goods AS max_credit_to_goods,
           COALESCE(@from_month, 'all') AS from_month, COALESCE(@to_month, 'all') AS to_month,
           applications, defaults,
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
END;
GO
