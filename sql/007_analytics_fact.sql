-- 007: Fact table (1 row = 1 application). Clustered columnstore: fast and compressed for analytical queries.
-- Filled by analytics.usp_build_fact. Re-runnable.
USE [$(DbName)];
GO
IF OBJECT_ID(N'analytics.fact_application', N'U') IS NULL
CREATE TABLE analytics.fact_application (
    sk_id_curr             INT           NOT NULL,
    load_id                INT           NOT NULL CONSTRAINT fk_fact_load          REFERENCES ops.load_file (load_id),
    date_key               INT           NOT NULL CONSTRAINT fk_fact_date          REFERENCES analytics.dim_date (date_key),
    -- 8 dimension keys; 0 = Unknown when there is no value
    contract_type_key      SMALLINT      NOT NULL CONSTRAINT fk_fact_contract_type REFERENCES analytics.dim_contract_type (contract_type_key),
    income_type_key        SMALLINT      NOT NULL CONSTRAINT fk_fact_income_type   REFERENCES analytics.dim_income_type (income_type_key),
    education_key          SMALLINT      NOT NULL CONSTRAINT fk_fact_education     REFERENCES analytics.dim_education (education_key),
    family_status_key      SMALLINT      NOT NULL CONSTRAINT fk_fact_family_status REFERENCES analytics.dim_family_status (family_status_key),
    occupation_key         SMALLINT      NOT NULL CONSTRAINT fk_fact_occupation    REFERENCES analytics.dim_occupation (occupation_key),
    gender_key             SMALLINT      NOT NULL CONSTRAINT fk_fact_gender        REFERENCES analytics.dim_gender (gender_key),
    region_rating_key      SMALLINT      NOT NULL CONSTRAINT fk_fact_region_rating REFERENCES analytics.dim_region_rating (region_rating_key),
    age_band_key           SMALLINT      NOT NULL CONSTRAINT fk_fact_age_band      REFERENCES analytics.dim_age_band (age_band_key),
    -- Measures
    is_default             TINYINT       NOT NULL CONSTRAINT ck_fact_is_default CHECK (is_default IN (0, 1)),
    amt_income_total       DECIMAL(18,2) NOT NULL,
    amt_credit             DECIMAL(18,2) NOT NULL,
    amt_annuity            DECIMAL(18,2) NULL,
    amt_goods_price        DECIMAL(18,2) NULL,
    credit_to_income       DECIMAL(10,4) NOT NULL,
    annuity_to_income      DECIMAL(10,4) NULL,       -- empty if annuity is empty
    credit_to_income_band  TINYINT       NOT NULL,   -- ref_ratio_band.band_no (0 = Unknown)
    annuity_to_income_band TINYINT       NOT NULL,
    age_years              DECIMAL(5,1)  NOT NULL,
    employment_years       DECIMAL(5,1)  NULL,       -- days_employed = 365243 → NULL
    is_employment_unknown  BIT           NOT NULL,
    is_outlier_income      BIT           NOT NULL,
    ext_source_1           DECIMAL(9,6)  NULL,
    ext_source_2           DECIMAL(9,6)  NULL,
    ext_source_3           DECIMAL(9,6)  NULL,
    cnt_children           TINYINT       NULL,
    flag_own_car           BIT           NULL,
    flag_own_realty        BIT           NULL,
    loaded_at              DATETIME2(0)  NOT NULL CONSTRAINT df_fact_loaded_at DEFAULT SYSDATETIME(),
    CONSTRAINT pk_fact_application PRIMARY KEY NONCLUSTERED (sk_id_curr)
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'cci_fact_application')
CREATE CLUSTERED COLUMNSTORE INDEX cci_fact_application ON analytics.fact_application;
GO
-- Rollback (usp_rollback_load) deletes by load_id
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_fact_application_load_id')
CREATE NONCLUSTERED INDEX ix_fact_application_load_id ON analytics.fact_application (load_id);
GO
