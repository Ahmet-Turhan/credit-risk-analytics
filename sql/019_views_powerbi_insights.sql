-- 019: Hesaplı içgörü view'ları (tek doğruluk kaynağı: SQL). Power BI ve Faz 6'daki ai.* view'ları bunları okur.
-- Tüm oranlar toplamlardan (SUM/COUNT); oran ortalaması yok. Tekrar çalıştırılabilir.
USE [$(DbName)];
GO

/* ---------- Aylık anomali (D-026): binom z-skoru, referans = önceki 6 ayın birleşik oranı ----------
   Uzun format: ay × metrik. Önceki 6 ay tam değilse z boş. */
CREATE OR ALTER VIEW analytics.vw_pbi_anomaly_monthly AS
WITH m AS (
    SELECT d.month_start, d.year_month,
           COUNT(*)                                                    AS n,
           SUM(CAST(f.is_default AS INT))                              AS k_default,
           SUM(IIF(ct.contract_type = 'Revolving loans', 1, 0))        AS k_revolving,
           SUM(IIF(f.credit_to_goods_band = 5, 1, 0))                  AS k_high_ctg
    FROM analytics.fact_application f
    JOIN analytics.dim_date d           ON d.date_key = f.date_key
    JOIN analytics.dim_contract_type ct ON ct.contract_type_key = f.contract_type_key
    GROUP BY d.month_start, d.year_month
), u AS (
    SELECT month_start, year_month, n, v.metric, v.k
    FROM m
    CROSS APPLY (VALUES ('default_rate', k_default), ('revolving_share', k_revolving),
                        ('high_credit_to_goods_share', k_high_ctg)) v (metric, k)
), w AS (
    SELECT u.*,
           SUM(k) OVER (PARTITION BY metric ORDER BY month_start ROWS BETWEEN 6 PRECEDING AND 1 PRECEDING) AS k_ref,
           SUM(n) OVER (PARTITION BY metric ORDER BY month_start ROWS BETWEEN 6 PRECEDING AND 1 PRECEDING) AS n_ref,
           COUNT(*) OVER (PARTITION BY metric ORDER BY month_start ROWS BETWEEN 6 PRECEDING AND 1 PRECEDING) AS ref_months
    FROM u
), z AS (
    SELECT w.*,
           CAST(k AS FLOAT) / n AS p,
           IIF(ref_months = 6, CAST(k_ref AS FLOAT) / n_ref, NULL) AS p_ref
    FROM w
)
SELECT month_start, year_month, metric, n AS applications, k AS events,
       CAST(p AS DECIMAL(9,6))                                                   AS value,
       CAST(p_ref AS DECIMAL(9,6))                                               AS ref_value_6m,
       CAST(IIF(p_ref > 0 AND p_ref < 1, (p - p_ref) / SQRT(p_ref * (1 - p_ref) / n), NULL) AS DECIMAL(9,2)) AS z_score,
       CAST(IIF(p_ref > 0 AND p_ref < 1 AND ABS((p - p_ref) / SQRT(p_ref * (1 - p_ref) / n)) > 3, 1, 0) AS BIT) AS is_anomaly
FROM z;
GO

/* Sadece işaretli aylar (Executive Overview listesi) */
CREATE OR ALTER VIEW analytics.vw_pbi_anomaly_flags AS
SELECT year_month, metric, value, ref_value_6m, z_score
FROM analytics.vw_pbi_anomaly_monthly
WHERE is_anomaly = 1;
GO

/* ---------- Segment riski: tüm yüklü veri, boyut × segment ----------
   Cinsiyet ve aile durumu YOK (D-019: öneride kullanılmaz). Küçük örneklem = < 1.000 başvuru. */
CREATE OR ALTER VIEW analytics.vw_pbi_segment_risk AS
WITH s AS (
    SELECT 'Contract type' AS dimension, d.contract_type AS segment, 0 AS sort_order, f.is_default
    FROM analytics.fact_application f JOIN analytics.dim_contract_type d ON d.contract_type_key = f.contract_type_key
    UNION ALL
    SELECT 'Income type', d.income_type, 0, f.is_default
    FROM analytics.fact_application f JOIN analytics.dim_income_type d ON d.income_type_key = f.income_type_key
    UNION ALL
    SELECT 'Education', d.education, d.sort_order, f.is_default
    FROM analytics.fact_application f JOIN analytics.dim_education d ON d.education_key = f.education_key
    UNION ALL
    SELECT 'Occupation', d.occupation, 0, f.is_default
    FROM analytics.fact_application f JOIN analytics.dim_occupation d ON d.occupation_key = f.occupation_key
    UNION ALL
    SELECT 'Region rating', d.region_rating, d.region_rating_key, f.is_default
    FROM analytics.fact_application f JOIN analytics.dim_region_rating d ON d.region_rating_key = f.region_rating_key
    UNION ALL
    SELECT 'Age band', d.age_band, d.sort_order, f.is_default
    FROM analytics.fact_application f JOIN analytics.dim_age_band d ON d.age_band_key = f.age_band_key
    UNION ALL
    SELECT 'Credit to income', b.label, b.band_no, f.is_default
    FROM analytics.fact_application f JOIN analytics.ref_ratio_band b
      ON b.ratio_name = 'credit_to_income' AND b.band_no = f.credit_to_income_band
    UNION ALL
    SELECT 'Annuity to income', b.label, b.band_no, f.is_default
    FROM analytics.fact_application f JOIN analytics.ref_ratio_band b
      ON b.ratio_name = 'annuity_to_income' AND b.band_no = f.annuity_to_income_band
    UNION ALL
    SELECT 'Credit to goods', b.label, b.band_no, f.is_default
    FROM analytics.fact_application f JOIN analytics.ref_ratio_band b
      ON b.ratio_name = 'credit_to_goods' AND b.band_no = f.credit_to_goods_band
), g AS (
    SELECT dimension, segment, MIN(sort_order) AS sort_order,
           COUNT(*) AS applications, SUM(CAST(is_default AS INT)) AS defaults
    FROM s GROUP BY dimension, segment
), o AS (
    SELECT CAST(SUM(CAST(is_default AS INT)) AS FLOAT) / NULLIF(COUNT(*), 0) AS p FROM analytics.fact_application
)
SELECT g.dimension, g.segment, g.sort_order, g.applications, g.defaults,
       CAST(CAST(g.defaults AS FLOAT) / g.applications AS DECIMAL(9,6))           AS default_rate,
       CAST(CAST(g.defaults AS FLOAT) / g.applications / o.p AS DECIMAL(9,4))    AS lift,
       CAST(IIF(g.applications < 1000, 'Yes', 'No') AS VARCHAR(3))                AS is_small_sample,   -- metin: raporda dil ayarından bağımsız
       -- Yeterli örneklemli segmentler arasında risk sırası (1 = en riskli; Unknown hariç)
       CASE WHEN g.applications >= 1000 AND g.segment <> 'Unknown'
            THEN RANK() OVER (PARTITION BY IIF(g.applications >= 1000 AND g.segment <> 'Unknown', 1, 0)
                              ORDER BY CAST(g.defaults AS FLOAT) / g.applications DESC) END AS risk_rank,
       -- Tablo sırası: önce yeterli örneklem (lift azalan), küçük örneklemler en sonda (D-007: gizlenmez, işaretlenir)
       ROW_NUMBER() OVER (ORDER BY IIF(g.applications < 1000, 1, 0),
                                   CAST(g.defaults AS FLOAT) / g.applications DESC, g.dimension, g.segment) AS display_rank
FROM g CROSS JOIN o;
GO

/* ---------- Eşik: lift ≥ 1,25'in ilk aşıldığı sabit bant (D-007), oran başına bir satır ---------- */
CREATE OR ALTER VIEW analytics.vw_pbi_ratio_threshold AS
WITH r AS (
    SELECT dimension AS ratio, segment AS band_label, sort_order AS band_no, applications, default_rate, lift
    FROM analytics.vw_pbi_segment_risk
    WHERE dimension IN ('Credit to income', 'Annuity to income', 'Credit to goods') AND sort_order > 0
), first_hit AS (
    SELECT ratio, MIN(band_no) AS band_no FROM r WHERE lift >= 1.25 AND applications >= 1000 GROUP BY ratio
)
SELECT x.ratio,
       CAST(IIF(f.band_no IS NULL, 'No', 'Yes') AS VARCHAR(3))       AS has_threshold,
       f.band_no                                                      AS threshold_band_no,
       COALESCE(r.band_label, 'No band reaches lift 1.25')           AS threshold_label,
       r.lift                                                         AS threshold_lift,
       (SELECT MAX(lift) FROM r r2 WHERE r2.ratio = x.ratio)          AS max_lift
FROM (SELECT DISTINCT ratio FROM r) x
LEFT JOIN first_hit f ON f.ratio = x.ratio
LEFT JOIN r ON r.ratio = f.ratio AND r.band_no = f.band_no;
GO

/* ---------- En riskli 5 segment (Executive Overview) ---------- */
CREATE OR ALTER VIEW analytics.vw_pbi_top_segments AS
SELECT risk_rank, dimension, segment, applications, default_rate, lift
FROM analytics.vw_pbi_segment_risk
WHERE risk_rank <= 5;
GO
