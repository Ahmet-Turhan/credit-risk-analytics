-- 012: Power BI'ın okuduğu view'lar (analytics.vw_pbi_*). Power BI tablolara değil sadece bunlara bağlanır.
-- Sütunlar DATA_DICTIONARY.md'de tanımlı (tests/test_data_dictionary.py kontrol eder). Tekrar çalıştırılabilir.
USE [$(DbName)];
GO

/* ---------- Olay tablosu ---------- */
CREATE OR ALTER VIEW analytics.vw_pbi_fact_application AS
SELECT sk_id_curr, load_id, date_key,
       contract_type_key, income_type_key, education_key, family_status_key, occupation_key, gender_key,
       region_rating_key, age_band_key,
       credit_to_income_band, annuity_to_income_band, credit_to_goods_band,
       is_default, amt_income_total, amt_credit, amt_annuity, amt_goods_price,
       credit_to_income, annuity_to_income, credit_to_goods,
       age_years, employment_years, is_employment_unknown, is_outlier_income,
       ext_source_1, ext_source_2, ext_source_3, cnt_children, flag_own_car, flag_own_realty
FROM analytics.fact_application;
GO

/* ---------- Boyutlar ---------- */
CREATE OR ALTER VIEW analytics.vw_pbi_dim_date AS
SELECT date_key, [date], [year], [quarter], [month], month_name, year_month, month_start
FROM analytics.dim_date;
GO
CREATE OR ALTER VIEW analytics.vw_pbi_dim_contract_type AS
SELECT contract_type_key, contract_type FROM analytics.dim_contract_type;
GO
CREATE OR ALTER VIEW analytics.vw_pbi_dim_income_type AS
SELECT income_type_key, income_type FROM analytics.dim_income_type;
GO
CREATE OR ALTER VIEW analytics.vw_pbi_dim_education AS
SELECT education_key, education, sort_order FROM analytics.dim_education;
GO
CREATE OR ALTER VIEW analytics.vw_pbi_dim_family_status AS
SELECT family_status_key, family_status FROM analytics.dim_family_status;
GO
CREATE OR ALTER VIEW analytics.vw_pbi_dim_occupation AS
SELECT occupation_key, occupation FROM analytics.dim_occupation;
GO
CREATE OR ALTER VIEW analytics.vw_pbi_dim_gender AS
SELECT gender_key, gender FROM analytics.dim_gender;
GO
CREATE OR ALTER VIEW analytics.vw_pbi_dim_region_rating AS
SELECT region_rating_key, region_rating FROM analytics.dim_region_rating;
GO
CREATE OR ALTER VIEW analytics.vw_pbi_dim_age_band AS
SELECT age_band_key, age_band, min_age, max_age, sort_order FROM analytics.dim_age_band;
GO

/* ---------- Oran bantları: her oran ayrı boyut (fact'te 3 ayrı bant sütunu var) ---------- */
CREATE OR ALTER VIEW analytics.vw_pbi_band_credit_to_income AS
SELECT band_no AS credit_to_income_band, label AS credit_to_income_label, lower_bound, upper_bound
FROM analytics.ref_ratio_band WHERE ratio_name = 'credit_to_income';
GO
CREATE OR ALTER VIEW analytics.vw_pbi_band_annuity_to_income AS
SELECT band_no AS annuity_to_income_band, label AS annuity_to_income_label, lower_bound, upper_bound
FROM analytics.ref_ratio_band WHERE ratio_name = 'annuity_to_income';
GO
CREATE OR ALTER VIEW analytics.vw_pbi_band_credit_to_goods AS
SELECT band_no AS credit_to_goods_band, label AS credit_to_goods_label, lower_bound, upper_bound
FROM analytics.ref_ratio_band WHERE ratio_name = 'credit_to_goods';
GO

/* ---------- Pipeline & veri kalitesi (sayfa 5) ---------- */
CREATE OR ALTER VIEW analytics.vw_pbi_etl_run_log AS
SELECT run_id, load_id, file_name, period, started_at, finished_at,
       DATEDIFF(SECOND, started_at, finished_at) AS duration_sec,
       status, failed_step, rows_in_file, rows_raw, rows_clean, rows_quarantined,
       default_rate_loaded, total_credit_loaded, error_message, triggered_by, pipeline_version
FROM ops.etl_run_log;
GO
CREATE OR ALTER VIEW analytics.vw_pbi_dq_check_result AS
SELECT check_id, run_id, check_name, severity, status, metric_value, threshold, detail, checked_at
FROM ops.dq_check_result;
GO
CREATE OR ALTER VIEW analytics.vw_pbi_quarantine_summary AS
SELECT q.load_id, l.file_name, q.reason_code, COUNT(*) AS rows_quarantined
FROM ops.quarantine_application q
JOIN ops.load_file l ON l.load_id = q.load_id
GROUP BY q.load_id, l.file_name, q.reason_code;
GO
