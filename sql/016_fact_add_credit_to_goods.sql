-- 016: Üçüncü oran (D-023): credit_to_goods = amt_credit / amt_goods_price.
-- Neden: kredi/gelir ve taksit/gelir bantları lift 1,25'e ulaşmıyor; kredi/mal fiyatı en üst bantta ~1,58.
-- 007 değiştirilmedi (uygulanmış script); değişiklik ayrı göç (migration) scripti olarak eklendi.
-- Tekrar çalıştırılabilir.
USE CreditRiskDW;
GO
IF COL_LENGTH(N'analytics.fact_application', N'credit_to_goods') IS NULL
    ALTER TABLE analytics.fact_application ADD credit_to_goods DECIMAL(10,4) NULL;   -- mal fiyatı boşsa boş (döner krediler)
GO
IF COL_LENGTH(N'analytics.fact_application', N'credit_to_goods_band') IS NULL
    ALTER TABLE analytics.fact_application ADD credit_to_goods_band TINYINT NOT NULL
        CONSTRAINT df_fact_credit_to_goods_band DEFAULT 0;   -- 0 = Unknown
GO
-- ref_ratio_band artık 3 oranı tutar: 'credit_to_income', 'annuity_to_income', 'credit_to_goods'
SELECT name, TYPE_NAME(system_type_id) AS type_name, is_nullable
FROM sys.columns
WHERE object_id = OBJECT_ID(N'analytics.fact_application') AND name LIKE N'credit_to_goods%';
GO
