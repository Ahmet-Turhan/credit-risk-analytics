-- 013: Small summary views read by Claude and Excel (ai schema, D-021). claude_reader reads ONLY this schema.
-- Almost no calculation: they reshape the analytics insight views (019, 021) and the ops records.
-- Rates from sums (D-006). No gender / family status (D-019). Re-runnable.
USE [$(DbName)];
GO

/* Overall KPI: 1 row */
CREATE OR ALTER VIEW ai.vw_kpi_overall AS
SELECT COUNT(*)                                                                    AS applications,
       SUM(CAST(f.is_default AS INT))                                              AS defaults,
       CAST(SUM(CAST(f.is_default AS INT)) * 1.0 / COUNT(*) AS DECIMAL(9,6))       AS default_rate,
       SUM(f.amt_credit)                                                           AS total_credit,
       CAST(SUM(f.amt_credit) / SUM(f.amt_income_total) AS DECIMAL(9,4))           AS credit_to_income_portfolio,
       CAST(SUM(IIF(ct.contract_type = 'Revolving loans', 1, 0)) * 1.0 / COUNT(*) AS DECIMAL(9,6)) AS revolving_share,
       MIN(d.year_month)                                                           AS first_month,
       MAX(d.year_month)                                                           AS last_month,
       COUNT(DISTINCT d.year_month)                                                AS months,
       (SELECT COUNT(*) FROM ops.load_file WHERE status = 'SUCCESS')               AS successful_loads,
       (SELECT MAX(finished_at) FROM ops.etl_run_log WHERE status IN ('SUCCESS', 'WARNING')) AS last_load_at
FROM analytics.fact_application f
JOIN analytics.dim_date d           ON d.date_key = f.date_key
JOIN analytics.dim_contract_type ct ON ct.contract_type_key = f.contract_type_key;
GO

/* Monthly KPI: 1 row per month (24) */
CREATE OR ALTER VIEW ai.vw_kpi_monthly AS
SELECT d.year_month,
       COUNT(*)                                                                    AS applications,
       SUM(CAST(f.is_default AS INT))                                              AS defaults,
       CAST(SUM(CAST(f.is_default AS INT)) * 1.0 / COUNT(*) AS DECIMAL(9,6))       AS default_rate,
       SUM(f.amt_credit)                                                           AS total_credit,
       CAST(SUM(f.amt_credit) / SUM(f.amt_income_total) AS DECIMAL(9,4))           AS credit_to_income_portfolio,
       CAST(SUM(IIF(ct.contract_type = 'Revolving loans', 1, 0)) * 1.0 / COUNT(*) AS DECIMAL(9,6)) AS revolving_share,
       CAST(SUM(IIF(f.credit_to_goods_band = 5, 1, 0)) * 1.0 / COUNT(*) AS DECIMAL(9,6))          AS high_credit_to_goods_share
FROM analytics.fact_application f
JOIN analytics.dim_date d           ON d.date_key = f.date_key
JOIN analytics.dim_contract_type ct ON ct.contract_type_key = f.contract_type_key
GROUP BY d.year_month;
GO

/* Segment risk: all data (≈70 rows) */
CREATE OR ALTER VIEW ai.vw_segment_risk AS
SELECT dimension, segment, sort_order, applications, defaults, default_rate, lift, is_small_sample, risk_rank
FROM analytics.vw_pbi_segment_risk;
GO

/* Segment × month: for anomaly root-cause analysis. ≈1,700 rows → filter by year_month / dimension (the query tool caps at 200 rows). */
CREATE OR ALTER VIEW ai.vw_segment_monthly AS
WITH s AS (
    SELECT d.year_month, x.dimension, x.segment, f.is_default
    FROM analytics.fact_application f
    JOIN analytics.dim_date d ON d.date_key = f.date_key
    JOIN analytics.dim_contract_type ct ON ct.contract_type_key = f.contract_type_key
    JOIN analytics.dim_income_type it   ON it.income_type_key = f.income_type_key
    JOIN analytics.dim_education ed     ON ed.education_key = f.education_key
    JOIN analytics.dim_age_band ab      ON ab.age_band_key = f.age_band_key
    JOIN analytics.ref_ratio_band bc    ON bc.ratio_name = 'credit_to_goods' AND bc.band_no = f.credit_to_goods_band
    CROSS APPLY (VALUES ('Contract type', ct.contract_type), ('Income type', it.income_type),
                        ('Education', ed.education), ('Age band', ab.age_band),
                        ('Credit to goods', bc.label)) x (dimension, segment)
)
SELECT year_month, dimension, segment,
       COUNT(*)                                                                   AS applications,
       SUM(CAST(is_default AS INT))                                               AS defaults,
       CAST(SUM(CAST(is_default AS INT)) * 1.0 / COUNT(*) AS DECIMAL(9,6))        AS default_rate,
       CAST(COUNT(*) * 1.0 / SUM(COUNT(*)) OVER (PARTITION BY year_month, dimension) AS DECIMAL(9,6)) AS share_of_month
FROM s
GROUP BY year_month, dimension, segment;
GO

/* Ratio bands + threshold info (≈28 rows) */
CREATE OR ALTER VIEW ai.vw_ratio_bands AS
SELECT s.dimension AS ratio, s.sort_order AS band_no, s.segment AS band_label, b.lower_bound, b.upper_bound,
       s.applications, s.defaults, s.default_rate, s.lift, s.is_small_sample,
       CAST(IIF(t.threshold_band_no = s.sort_order, 'Yes', 'No') AS VARCHAR(3)) AS is_threshold_band
FROM analytics.vw_pbi_segment_risk s
JOIN analytics.ref_ratio_band b
  ON b.band_no = s.sort_order
 AND b.ratio_name = CASE s.dimension WHEN 'Credit to income' THEN 'credit_to_income'
                                     WHEN 'Annuity to income' THEN 'annuity_to_income'
                                     WHEN 'Credit to goods' THEN 'credit_to_goods' END
LEFT JOIN analytics.vw_pbi_ratio_threshold t ON t.ratio = s.dimension
WHERE s.dimension IN ('Credit to income', 'Annuity to income', 'Credit to goods');
GO

/* Product comparison: 1 row per contract type */
CREATE OR ALTER VIEW ai.vw_product_compare AS
SELECT ct.contract_type,
       COUNT(*)                                                                    AS applications,
       CAST(COUNT(*) * 1.0 / SUM(COUNT(*)) OVER () AS DECIMAL(9,6))                AS share_of_applications,
       SUM(CAST(f.is_default AS INT))                                              AS defaults,
       CAST(SUM(CAST(f.is_default AS INT)) * 1.0 / COUNT(*) AS DECIMAL(9,6))       AS default_rate,
       CAST(SUM(f.amt_credit) / COUNT(*) AS DECIMAL(18,2))                         AS avg_credit,
       CAST(SUM(f.amt_credit) / SUM(f.amt_income_total) AS DECIMAL(9,4))           AS credit_to_income_portfolio,
       CAST(SUM(f.amt_annuity) / SUM(IIF(f.amt_annuity IS NULL, NULL, f.amt_income_total)) AS DECIMAL(9,4)) AS annuity_to_income_portfolio
FROM analytics.fact_application f
JOIN analytics.dim_contract_type ct ON ct.contract_type_key = f.contract_type_key
GROUP BY ct.contract_type;
GO

/* Monthly anomaly (D-029): month × metric (72 rows) */
CREATE OR ALTER VIEW ai.vw_anomaly_monthly AS
SELECT year_month, metric, applications, events, value, ref_value_6m, ref_months, z_score,
       CAST(IIF(is_anomaly = 1, 'Yes', 'No') AS VARCHAR(3)) AS is_anomaly
FROM analytics.anomaly_monthly;
GO

/* Pipeline status: last 200 runs */
CREATE OR ALTER VIEW ai.vw_etl_status AS
SELECT TOP (200) run_id, load_id, file_name, period, status, failed_step, rows_in_file, rows_clean,
       rows_quarantined, default_rate_loaded, total_credit_loaded, started_at, finished_at, error_message
FROM ops.etl_run_log
ORDER BY run_id DESC;
GO

/* Data quality: last 200 checks, with period */
CREATE OR ALTER VIEW ai.vw_dq_summary AS
SELECT TOP (200) d.run_id, l.file_name, l.period, d.check_name, d.severity, d.status, d.metric_value, d.threshold,
       d.detail, d.checked_at
FROM ops.dq_check_result d
JOIN ops.etl_run_log l ON l.run_id = d.run_id
ORDER BY d.check_id DESC;
GO
