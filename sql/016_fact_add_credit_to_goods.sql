-- 016: Third ratio (D-023): credit_to_goods = amt_credit / amt_goods_price.
-- Why: credit/income and annuity/income bands never reach lift 1.25; credit/goods price reaches ~1.58 in the top band.
-- 007 was not changed (already applied); the change is a separate migration script.
-- Re-runnable.
USE [$(DbName)];
GO
IF COL_LENGTH(N'analytics.fact_application', N'credit_to_goods') IS NULL
    ALTER TABLE analytics.fact_application ADD credit_to_goods DECIMAL(10,4) NULL;   -- empty if the goods price is empty (revolving loans)
GO
IF COL_LENGTH(N'analytics.fact_application', N'credit_to_goods_band') IS NULL
    ALTER TABLE analytics.fact_application ADD credit_to_goods_band TINYINT NOT NULL
        CONSTRAINT df_fact_credit_to_goods_band DEFAULT 0;   -- 0 = Unknown
GO
-- ref_ratio_band now holds 3 ratios: 'credit_to_income', 'annuity_to_income', 'credit_to_goods'
SELECT name, TYPE_NAME(system_type_id) AS type_name, is_nullable
FROM sys.columns
WHERE object_id = OBJECT_ID(N'analytics.fact_application') AND name LIKE N'credit_to_goods%';
GO
