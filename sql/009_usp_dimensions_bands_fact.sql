-- 009: Analytics layer procedures. Pipeline order: refresh_dimensions → build_ratio_bands → build_fact.
-- Re-runnable (CREATE OR ALTER); the procedures can also be called again (they add what is missing).
USE [$(DbName)];
GO

/* ===== 1) Adds new category values to the dimensions (key 0 = 'Unknown' already exists) ===== */
CREATE OR ALTER PROCEDURE analytics.usp_refresh_dimensions
AS
BEGIN
    SET NOCOUNT ON;
    INSERT analytics.dim_contract_type (contract_type)
    SELECT DISTINCT c.name_contract_type FROM clean.application c
    WHERE NOT EXISTS (SELECT 1 FROM analytics.dim_contract_type d WHERE d.contract_type = c.name_contract_type);

    INSERT analytics.dim_income_type (income_type)
    SELECT DISTINCT c.name_income_type FROM clean.application c
    WHERE NOT EXISTS (SELECT 1 FROM analytics.dim_income_type d WHERE d.income_type = c.name_income_type);

    INSERT analytics.dim_education (education)          -- sort_order defaults to 99 (the 5 known values are in 006)
    SELECT DISTINCT c.name_education_type FROM clean.application c
    WHERE NOT EXISTS (SELECT 1 FROM analytics.dim_education d WHERE d.education = c.name_education_type);

    INSERT analytics.dim_family_status (family_status)
    SELECT DISTINCT c.name_family_status FROM clean.application c
    WHERE NOT EXISTS (SELECT 1 FROM analytics.dim_family_status d WHERE d.family_status = c.name_family_status);

    INSERT analytics.dim_occupation (occupation)
    SELECT DISTINCT c.occupation_type FROM clean.application c
    WHERE NOT EXISTS (SELECT 1 FROM analytics.dim_occupation d WHERE d.occupation = c.occupation_type);

    INSERT analytics.dim_gender (gender)
    SELECT DISTINCT c.code_gender FROM clean.application c
    WHERE NOT EXISTS (SELECT 1 FROM analytics.dim_gender d WHERE d.gender = c.code_gender);
END;
GO

/* ===== 2) Ratio bands – built ONCE, then fixed (D-020, D-025) =====
   credit_to_income, annuity_to_income: 10 equal slices (NTILE) of the history period. Interval [lower, upper).
   credit_to_goods: fixed business bands, closed on the right (lower, upper]; at 4 decimals (a, b] = [a+0.0001, b+0.0001).
   If the history period has < @min_rows rows, no slice bands are built (band 0 = Unknown in the fact):
   bands must come from the full history file, not from small/partial data (pipeline: history_min_rows). */
CREATE OR ALTER PROCEDURE analytics.usp_build_ratio_bands
    @history_start DATE,
    @history_end   DATE,
    @min_rows      INT = 100000
AS
BEGIN
    SET NOCOUNT ON;

    -- Fixed bands: credit_to_goods
    IF NOT EXISTS (SELECT 1 FROM analytics.ref_ratio_band WHERE ratio_name = 'credit_to_goods')
        INSERT analytics.ref_ratio_band (ratio_name, band_no, lower_bound, upper_bound, label) VALUES
            ('credit_to_goods', 0, NULL,   NULL,   'Unknown'),
            ('credit_to_goods', 1, NULL,   1.0001, N'≤1.00'),
            ('credit_to_goods', 2, 1.0001, 1.1001, N'1.00–1.10'),
            ('credit_to_goods', 3, 1.1001, 1.2001, N'1.10–1.20'),
            ('credit_to_goods', 4, 1.2001, 1.2501, N'1.20–1.25'),
            ('credit_to_goods', 5, 1.2501, NULL,   N'>1.25');

    -- Slice bands: from the history period
    DECLARE @ratios TABLE (ratio_name VARCHAR(30));
    INSERT @ratios VALUES ('credit_to_income'), ('annuity_to_income');

    IF (SELECT COUNT(*) FROM clean.application WHERE application_date BETWEEN @history_start AND @history_end) < @min_rows
        RETURN;

    WITH v AS (   -- exactly the same expression and rounding as the fact (DECIMAL(10,4))
        SELECT 'credit_to_income' AS ratio_name, CAST(amt_credit / amt_income_total AS DECIMAL(10,4)) AS x
        FROM clean.application WHERE application_date BETWEEN @history_start AND @history_end
        UNION ALL
        SELECT 'annuity_to_income', CAST(amt_annuity / amt_income_total AS DECIMAL(10,4))
        FROM clean.application WHERE application_date BETWEEN @history_start AND @history_end AND amt_annuity IS NOT NULL
    ), t AS (
        SELECT ratio_name, x, NTILE(10) OVER (PARTITION BY ratio_name ORDER BY x) AS band_no FROM v
    ), b AS (
        SELECT ratio_name, band_no, MIN(x) AS band_min FROM t GROUP BY ratio_name, band_no
    ), bounds AS (
        SELECT ratio_name, band_no,
               IIF(band_no = 1, NULL, band_min)                                      AS lower_bound,
               LEAD(band_min) OVER (PARTITION BY ratio_name ORDER BY band_no)        AS upper_bound
        FROM b
    )
    INSERT analytics.ref_ratio_band (ratio_name, band_no, lower_bound, upper_bound, label)
    SELECT ratio_name, band_no, lower_bound, upper_bound,
           CONCAT('D', FORMAT(band_no, '00'), ' ',
                  CASE WHEN lower_bound IS NULL THEN CONCAT('<', FORMAT(upper_bound, '0.00', 'en-US'))
                       WHEN upper_bound IS NULL THEN CONCAT(N'≥', FORMAT(lower_bound, '0.00', 'en-US'))
                       ELSE CONCAT(FORMAT(lower_bound, '0.00', 'en-US'), N'–', FORMAT(upper_bound, '0.00', 'en-US')) END)
    FROM bounds
    WHERE ratio_name IN (SELECT ratio_name FROM @ratios)
      AND NOT EXISTS (SELECT 1 FROM analytics.ref_ratio_band r WHERE r.ratio_name = bounds.ratio_name)
    UNION ALL
    SELECT r.ratio_name, 0, NULL, NULL, 'Unknown' FROM @ratios r
    WHERE NOT EXISTS (SELECT 1 FROM analytics.ref_ratio_band x WHERE x.ratio_name = r.ratio_name);
END;
GO

/* ===== 3) Adds a load's clean rows to the fact (skips rows already there) ===== */
CREATE OR ALTER PROCEDURE analytics.usp_build_fact
    @load_id INT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    WITH src AS (
        SELECT c.*,
               CAST(c.amt_credit  / c.amt_income_total AS DECIMAL(10,4))              AS r_cti,
               CAST(c.amt_annuity / c.amt_income_total AS DECIMAL(10,4))              AS r_ati,
               CAST(c.amt_credit  / NULLIF(c.amt_goods_price, 0) AS DECIMAL(10,4))    AS r_ctg,
               CAST(-c.days_birth / 365.25 AS DECIMAL(5,1))                           AS age,
               CAST(-c.days_employed / 365.25 AS DECIMAL(5,1))                        AS emp_years
        FROM clean.application c
        WHERE c.load_id = @load_id
          AND NOT EXISTS (SELECT 1 FROM analytics.fact_application f WHERE f.sk_id_curr = c.sk_id_curr)
    )
    INSERT analytics.fact_application (
        sk_id_curr, load_id, date_key,
        contract_type_key, income_type_key, education_key, family_status_key, occupation_key, gender_key,
        region_rating_key, age_band_key,
        is_default, amt_income_total, amt_credit, amt_annuity, amt_goods_price,
        credit_to_income, annuity_to_income, credit_to_goods,
        credit_to_income_band, annuity_to_income_band, credit_to_goods_band,
        age_years, employment_years, is_employment_unknown, is_outlier_income,
        ext_source_1, ext_source_2, ext_source_3, cnt_children, flag_own_car, flag_own_realty)
    SELECT
        s.sk_id_curr, s.load_id,
        YEAR(s.application_date) * 10000 + MONTH(s.application_date) * 100 + DAY(s.application_date),
        ISNULL(ct.contract_type_key, 0), ISNULL(it.income_type_key, 0), ISNULL(ed.education_key, 0),
        ISNULL(fs.family_status_key, 0), ISNULL(oc.occupation_key, 0), ISNULL(ge.gender_key, 0),
        IIF(s.region_rating_client BETWEEN 1 AND 3, s.region_rating_client, 0),
        ISNULL(ab.age_band_key, 0),
        s.target, s.amt_income_total, s.amt_credit, s.amt_annuity, s.amt_goods_price,
        s.r_cti, s.r_ati, s.r_ctg,
        ISNULL(b1.band_no, 0), ISNULL(b2.band_no, 0), ISNULL(b3.band_no, 0),
        s.age, s.emp_years, s.is_employment_unknown, s.is_outlier_income,
        s.ext_source_1, s.ext_source_2, s.ext_source_3, s.cnt_children, s.flag_own_car, s.flag_own_realty
    FROM src s
    LEFT JOIN analytics.dim_contract_type ct ON ct.contract_type = s.name_contract_type
    LEFT JOIN analytics.dim_income_type   it ON it.income_type   = s.name_income_type
    LEFT JOIN analytics.dim_education     ed ON ed.education     = s.name_education_type
    LEFT JOIN analytics.dim_family_status fs ON fs.family_status = s.name_family_status
    LEFT JOIN analytics.dim_occupation    oc ON oc.occupation    = s.occupation_type
    LEFT JOIN analytics.dim_gender        ge ON ge.gender        = s.code_gender
    OUTER APPLY (SELECT TOP 1 a.age_band_key FROM analytics.dim_age_band a
                 WHERE a.age_band_key > 0 AND s.age >= a.min_age AND (a.max_age IS NULL OR s.age < a.max_age)) ab
    -- Band = highest band_no whose lower bound ≤ value (0 if the value is empty)
    OUTER APPLY (SELECT MAX(band_no) AS band_no FROM analytics.ref_ratio_band
                 WHERE ratio_name = 'credit_to_income' AND band_no > 0 AND s.r_cti IS NOT NULL
                   AND (lower_bound IS NULL OR s.r_cti >= lower_bound)) b1
    OUTER APPLY (SELECT MAX(band_no) AS band_no FROM analytics.ref_ratio_band
                 WHERE ratio_name = 'annuity_to_income' AND band_no > 0 AND s.r_ati IS NOT NULL
                   AND (lower_bound IS NULL OR s.r_ati >= lower_bound)) b2
    OUTER APPLY (SELECT MAX(band_no) AS band_no FROM analytics.ref_ratio_band
                 WHERE ratio_name = 'credit_to_goods' AND band_no > 0 AND s.r_ctg IS NOT NULL
                   AND (lower_bound IS NULL OR s.r_ctg >= lower_bound)) b3;

    -- Reconciliation: this load's clean row count = fact row count
    DECLARE @c INT = (SELECT COUNT(*) FROM clean.application WHERE load_id = @load_id),
            @f INT = (SELECT COUNT(*) FROM analytics.fact_application WHERE load_id = @load_id);
    IF @c <> @f
    BEGIN
        DECLARE @msg NVARCHAR(200) = CONCAT(N'fact reconciliation failed: clean=', @c, N' fact=', @f);
        THROW 50020, @msg, 1;
    END;
    SELECT @f AS fact_rows;
END;
GO
