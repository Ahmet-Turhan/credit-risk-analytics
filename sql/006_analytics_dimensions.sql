-- 006: Dimension tables + fixed ratio band table. Re-runnable.
-- Rule: in every dimension key = 0 → 'Unknown' (no empty keys in the fact). Exception: dim_date (below).
-- The other values of categorical dimensions are added by analytics.usp_refresh_dimensions.
USE [$(DbName)];
GO

/* ---------- Date dimension ----------
   NO Unknown row: to mark it as a "date table" in Power BI, dates must be contiguous and non-empty.
   clean.application_date is NOT NULL, so the fact has no rows without a date. */
IF OBJECT_ID(N'analytics.dim_date', N'U') IS NULL
CREATE TABLE analytics.dim_date (
    date_key    INT         NOT NULL CONSTRAINT pk_dim_date PRIMARY KEY,   -- yyyymmdd
    [date]      DATE        NOT NULL CONSTRAINT ux_dim_date_date UNIQUE,
    [year]      SMALLINT    NOT NULL,
    [quarter]   TINYINT     NOT NULL,
    [month]     TINYINT     NOT NULL,
    month_name  VARCHAR(10) NOT NULL,
    year_month  CHAR(7)     NOT NULL,   -- 'YYYY-MM'
    month_start DATE        NOT NULL
);
GO
-- 2024-01-01 … 2027-12-31 (the simulation covers 2024-12 … 2026-11 + margin). Missing days are added.
WITH n AS (
    SELECT TOP (DATEDIFF(DAY, '2024-01-01', '2027-12-31') + 1)
           ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) - 1 AS i
    FROM sys.all_objects a CROSS JOIN sys.all_objects b
), d AS (
    SELECT DATEADD(DAY, i, CAST('2024-01-01' AS DATE)) AS dt FROM n
)
INSERT INTO analytics.dim_date (date_key, [date], [year], [quarter], [month], month_name, year_month, month_start)
SELECT YEAR(dt) * 10000 + MONTH(dt) * 100 + DAY(dt), dt, YEAR(dt), DATEPART(QUARTER, dt), MONTH(dt),
       FORMAT(dt, 'MMMM', 'en-US'),                -- the server language may be Turkish → month names fixed in English
       FORMAT(dt, 'yyyy-MM', 'en-US'), DATEFROMPARTS(YEAR(dt), MONTH(dt), 1)
FROM d
WHERE NOT EXISTS (SELECT 1 FROM analytics.dim_date x WHERE x.[date] = d.dt);
GO

/* ---------- Categorical dimensions ---------- */
IF OBJECT_ID(N'analytics.dim_contract_type', N'U') IS NULL
CREATE TABLE analytics.dim_contract_type (
    contract_type_key SMALLINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_dim_contract_type PRIMARY KEY,
    contract_type     VARCHAR(60) NOT NULL CONSTRAINT ux_dim_contract_type UNIQUE
);
IF OBJECT_ID(N'analytics.dim_income_type', N'U') IS NULL
CREATE TABLE analytics.dim_income_type (
    income_type_key SMALLINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_dim_income_type PRIMARY KEY,
    income_type     VARCHAR(60) NOT NULL CONSTRAINT ux_dim_income_type UNIQUE
);
IF OBJECT_ID(N'analytics.dim_education', N'U') IS NULL
CREATE TABLE analytics.dim_education (
    education_key SMALLINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_dim_education PRIMARY KEY,
    education     VARCHAR(60) NOT NULL CONSTRAINT ux_dim_education UNIQUE,
    sort_order    TINYINT     NOT NULL CONSTRAINT df_dim_education_sort DEFAULT 99   -- unknown new values sort last
);
IF OBJECT_ID(N'analytics.dim_family_status', N'U') IS NULL
CREATE TABLE analytics.dim_family_status (
    family_status_key SMALLINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_dim_family_status PRIMARY KEY,
    family_status     VARCHAR(60) NOT NULL CONSTRAINT ux_dim_family_status UNIQUE
);
IF OBJECT_ID(N'analytics.dim_occupation', N'U') IS NULL
CREATE TABLE analytics.dim_occupation (
    occupation_key SMALLINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_dim_occupation PRIMARY KEY,
    occupation     VARCHAR(60) NOT NULL CONSTRAINT ux_dim_occupation UNIQUE
);
IF OBJECT_ID(N'analytics.dim_gender', N'U') IS NULL
CREATE TABLE analytics.dim_gender (
    gender_key SMALLINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_dim_gender PRIMARY KEY,
    gender     VARCHAR(60) NOT NULL CONSTRAINT ux_dim_gender UNIQUE
);
GO

/* ---------- Fixed dimensions (values defined here) ---------- */
IF OBJECT_ID(N'analytics.dim_region_rating', N'U') IS NULL
CREATE TABLE analytics.dim_region_rating (
    region_rating_key SMALLINT    NOT NULL CONSTRAINT pk_dim_region_rating PRIMARY KEY,  -- = rating (1–3), 0 = Unknown
    region_rating     VARCHAR(20) NOT NULL
);
IF OBJECT_ID(N'analytics.dim_age_band', N'U') IS NULL
CREATE TABLE analytics.dim_age_band (
    age_band_key SMALLINT     NOT NULL CONSTRAINT pk_dim_age_band PRIMARY KEY,
    age_band     VARCHAR(20)  NOT NULL,
    min_age      DECIMAL(5,1) NULL,     -- inclusive
    max_age      DECIMAL(5,1) NULL,     -- exclusive
    sort_order   TINYINT      NOT NULL
);
GO

/* ---------- Fixed ratio bands (D-020) ----------
   analytics.usp_build_ratio_bands fills it ONCE from the first 12 months of history. band_no 0 = Unknown. */
IF OBJECT_ID(N'analytics.ref_ratio_band', N'U') IS NULL
CREATE TABLE analytics.ref_ratio_band (
    ratio_name  VARCHAR(30)   NOT NULL,   -- 'credit_to_income' / 'annuity_to_income'
    band_no     TINYINT       NOT NULL,   -- 0 = Unknown, 1–10 = decile
    lower_bound DECIMAL(10,4) NULL,       -- inclusive
    upper_bound DECIMAL(10,4) NULL,       -- exclusive (NULL in the last band = no upper bound)
    label       VARCHAR(40)   NOT NULL,
    created_at  DATETIME2(0)  NOT NULL CONSTRAINT df_ref_ratio_band_created_at DEFAULT SYSDATETIME(),
    CONSTRAINT pk_ref_ratio_band PRIMARY KEY (ratio_name, band_no),
    CONSTRAINT ck_ref_ratio_band_no CHECK (band_no BETWEEN 0 AND 10)
);
GO

/* ---------- Unknown (0) rows ----------
   IDENTITY_INSERT is switched on temporarily to write 0 into the IDENTITY column. */
IF NOT EXISTS (SELECT 1 FROM analytics.dim_contract_type WHERE contract_type_key = 0)
BEGIN
    SET IDENTITY_INSERT analytics.dim_contract_type ON;
    INSERT analytics.dim_contract_type (contract_type_key, contract_type) VALUES (0, 'Unknown');
    SET IDENTITY_INSERT analytics.dim_contract_type OFF;
END;
IF NOT EXISTS (SELECT 1 FROM analytics.dim_income_type WHERE income_type_key = 0)
BEGIN
    SET IDENTITY_INSERT analytics.dim_income_type ON;
    INSERT analytics.dim_income_type (income_type_key, income_type) VALUES (0, 'Unknown');
    SET IDENTITY_INSERT analytics.dim_income_type OFF;
END;
IF NOT EXISTS (SELECT 1 FROM analytics.dim_education WHERE education_key = 0)
BEGIN
    SET IDENTITY_INSERT analytics.dim_education ON;
    INSERT analytics.dim_education (education_key, education, sort_order) VALUES (0, 'Unknown', 100);
    SET IDENTITY_INSERT analytics.dim_education OFF;
END;
IF NOT EXISTS (SELECT 1 FROM analytics.dim_family_status WHERE family_status_key = 0)
BEGIN
    SET IDENTITY_INSERT analytics.dim_family_status ON;
    INSERT analytics.dim_family_status (family_status_key, family_status) VALUES (0, 'Unknown');
    SET IDENTITY_INSERT analytics.dim_family_status OFF;
END;
IF NOT EXISTS (SELECT 1 FROM analytics.dim_occupation WHERE occupation_key = 0)
BEGIN
    SET IDENTITY_INSERT analytics.dim_occupation ON;
    INSERT analytics.dim_occupation (occupation_key, occupation) VALUES (0, 'Unknown');
    SET IDENTITY_INSERT analytics.dim_occupation OFF;
END;
IF NOT EXISTS (SELECT 1 FROM analytics.dim_gender WHERE gender_key = 0)
BEGIN
    SET IDENTITY_INSERT analytics.dim_gender ON;
    INSERT analytics.dim_gender (gender_key, gender) VALUES (0, 'Unknown');
    SET IDENTITY_INSERT analytics.dim_gender OFF;
END;
GO

/* ---------- Known ordered / fixed values ---------- */
-- Education: logical order (not alphabetical) → sorted correctly in charts
MERGE analytics.dim_education AS t
USING (VALUES ('Lower secondary', 1), ('Secondary / secondary special', 2), ('Incomplete higher', 3),
              ('Higher education', 4), ('Academic degree', 5)) AS s (education, sort_order)
   ON t.education = s.education
WHEN MATCHED AND t.sort_order <> s.sort_order THEN UPDATE SET sort_order = s.sort_order
WHEN NOT MATCHED THEN INSERT (education, sort_order) VALUES (s.education, s.sort_order);

MERGE analytics.dim_region_rating AS t
USING (VALUES (0, 'Unknown'), (1, 'Rating 1'), (2, 'Rating 2'), (3, 'Rating 3')) AS s (k, v)
   ON t.region_rating_key = s.k
WHEN MATCHED AND t.region_rating <> s.v THEN UPDATE SET region_rating = s.v
WHEN NOT MATCHED THEN INSERT (region_rating_key, region_rating) VALUES (s.k, s.v);

-- Age bands. The first band starts at 18 (age rule ≥ 18); the youngest applicant in the data is ~20.5.
MERGE analytics.dim_age_band AS t
USING (VALUES (0, 'Unknown', NULL, NULL, 99),
              (1, '20-29', 18.0, 30.0, 1), (2, '30-39', 30.0, 40.0, 2), (3, '40-49', 40.0, 50.0, 3),
              (4, '50-59', 50.0, 60.0, 4), (5, '60+',   60.0, NULL, 5)) AS s (k, band, mn, mx, so)
   ON t.age_band_key = s.k
WHEN MATCHED THEN UPDATE SET age_band = s.band, min_age = s.mn, max_age = s.mx, sort_order = s.so
WHEN NOT MATCHED THEN INSERT (age_band_key, age_band, min_age, max_age, sort_order)
     VALUES (s.k, s.band, s.mn, s.mx, s.so);
GO
