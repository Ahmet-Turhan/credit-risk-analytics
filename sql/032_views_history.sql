-- 032: Credit-history views (v2 9.4a, D-037/D-045). Re-runnable.
-- Fixed business bands for the customer features (one definition, here), a separate history segment-risk view
-- (the v1 vw_pbi_segment_risk stays unchanged) and the first band reaching lift ≥ 1.25 per dimension.
-- Rates are SUM/COUNT over applications; never an average of rates (D-006). Minimum group 1,000 (D-007).
-- sort_order: 0 = No history, 1 = has history but the measure does not apply, 2+ = ordered bands (low → high risk).
USE [$(DbName)];
GO

/* ---------- One row per application: banded history features ----------
   A missing feature row (build not run after a load) shows as 'Not built' (sort -1) instead of disappearing. */
CREATE OR ALTER VIEW analytics.vw_pbi_customer_history AS
WITH c AS (
    SELECT f.sk_id_curr, f.is_default,
           b.has_bureau, b.has_bureau_balance, b.bureau_active_count, b.bureau_overdue_now_count,
           b.bureau_worst_status, b.bureau_months_known, b.bureau_months_dpd,
           p.has_prev_application, p.prev_count, p.prev_refused_count, p.prev_refused_count_2y, p.prev_days_since_last,
           i.has_installments, i.inst_paid_count, i.inst_late_count, i.inst_underpaid_count, i.inst_max_days_late,
           s.has_pos, s.pos_max_dpd,
           k.has_credit_card, k.cc_max_dpd, k.cc_balance_sum, k.cc_limit_sum,
           CAST(b.bureau_months_dpd AS FLOAT) / NULLIF(b.bureau_months_known, 0) AS bureau_dpd_share,
           CAST(p.prev_refused_count AS FLOAT) / NULLIF(p.prev_count, 0)         AS prev_refused_share,
           CAST(i.inst_late_count AS FLOAT) / NULLIF(i.inst_paid_count, 0)       AS inst_late_share,
           CAST(i.inst_underpaid_count AS FLOAT) / NULLIF(i.inst_paid_count, 0)  AS inst_underpaid_share,
           CAST(k.cc_balance_sum AS FLOAT) / NULLIF(k.cc_limit_sum, 0)           AS cc_utilisation
    FROM analytics.fact_application AS f
    LEFT JOIN analytics.fact_customer_bureau       AS b ON b.sk_id_curr = f.sk_id_curr
    LEFT JOIN analytics.fact_customer_prev         AS p ON p.sk_id_curr = f.sk_id_curr
    LEFT JOIN analytics.fact_customer_installments AS i ON i.sk_id_curr = f.sk_id_curr
    LEFT JOIN analytics.fact_customer_pos          AS s ON s.sk_id_curr = f.sk_id_curr
    LEFT JOIN analytics.fact_customer_card         AS k ON k.sk_id_curr = f.sk_id_curr
)
SELECT c.sk_id_curr, c.is_default,
       CAST(  ISNULL(CAST(c.has_bureau AS INT), 0) + ISNULL(CAST(c.has_prev_application AS INT), 0)
            + ISNULL(CAST(c.has_installments AS INT), 0) + ISNULL(CAST(c.has_pos AS INT), 0)
            + ISNULL(CAST(c.has_credit_card AS INT), 0) AS TINYINT) AS history_source_count,   -- BIT cannot be added
       x.*
FROM c
CROSS APPLY (SELECT
    -- Bureau
    CASE WHEN c.has_bureau IS NULL THEN 'Not built' WHEN c.has_bureau = 0 THEN 'No history'
         WHEN c.bureau_active_count = 0 THEN '0' WHEN c.bureau_active_count = 1 THEN '1'
         WHEN c.bureau_active_count = 2 THEN '2' WHEN c.bureau_active_count <= 4 THEN '3-4' ELSE '5+' END AS bureau_active_band,
    CASE WHEN c.has_bureau IS NULL THEN -1 WHEN c.has_bureau = 0 THEN 0
         WHEN c.bureau_active_count = 0 THEN 2 WHEN c.bureau_active_count = 1 THEN 3
         WHEN c.bureau_active_count = 2 THEN 4 WHEN c.bureau_active_count <= 4 THEN 5 ELSE 6 END AS bureau_active_sort,
    CASE WHEN c.has_bureau IS NULL THEN 'Not built' WHEN c.has_bureau = 0 THEN 'No history'
         WHEN c.bureau_overdue_now_count = 0 THEN 'No' ELSE 'Yes' END AS bureau_overdue_now_band,
    CASE WHEN c.has_bureau IS NULL THEN -1 WHEN c.has_bureau = 0 THEN 0
         WHEN c.bureau_overdue_now_count = 0 THEN 2 ELSE 3 END AS bureau_overdue_now_sort,
    CASE WHEN c.has_bureau IS NULL THEN 'Not built' WHEN c.has_bureau = 0 THEN 'No history'
         WHEN c.has_bureau_balance = 0 THEN 'No monthly status'
         WHEN c.bureau_worst_status = 0 THEN '0 (never late)' WHEN c.bureau_worst_status = 1 THEN '1 (1-30 days)'
         ELSE '2-5 (over 30 days)' END AS bureau_worst_status_band,
    CASE WHEN c.has_bureau IS NULL THEN -1 WHEN c.has_bureau = 0 THEN 0 WHEN c.has_bureau_balance = 0 THEN 1
         WHEN c.bureau_worst_status = 0 THEN 2 WHEN c.bureau_worst_status = 1 THEN 3 ELSE 4 END AS bureau_worst_status_sort,
    CASE WHEN c.has_bureau IS NULL THEN 'Not built' WHEN c.has_bureau = 0 THEN 'No history'
         WHEN c.has_bureau_balance = 0 THEN 'No monthly status'
         WHEN c.bureau_dpd_share = 0 THEN '0%' WHEN c.bureau_dpd_share <= 0.10 THEN '0-10%' ELSE '>10%' END AS bureau_dpd_share_band,
    CASE WHEN c.has_bureau IS NULL THEN -1 WHEN c.has_bureau = 0 THEN 0 WHEN c.has_bureau_balance = 0 THEN 1
         WHEN c.bureau_dpd_share = 0 THEN 2 WHEN c.bureau_dpd_share <= 0.10 THEN 3 ELSE 4 END AS bureau_dpd_share_sort,
    -- Previous applications
    CASE WHEN c.has_prev_application IS NULL THEN 'Not built' WHEN c.has_prev_application = 0 THEN 'No history'
         WHEN c.prev_refused_count_2y = 0 THEN '0' WHEN c.prev_refused_count_2y = 1 THEN '1'
         WHEN c.prev_refused_count_2y = 2 THEN '2' ELSE '3+' END AS prev_refused_2y_band,
    CASE WHEN c.has_prev_application IS NULL THEN -1 WHEN c.has_prev_application = 0 THEN 0
         WHEN c.prev_refused_count_2y = 0 THEN 2 WHEN c.prev_refused_count_2y = 1 THEN 3
         WHEN c.prev_refused_count_2y = 2 THEN 4 ELSE 5 END AS prev_refused_2y_sort,
    CASE WHEN c.has_prev_application IS NULL THEN 'Not built' WHEN c.has_prev_application = 0 THEN 'No history'
         WHEN c.prev_refused_share = 0 THEN '0%' WHEN c.prev_refused_share <= 0.25 THEN '0-25%'
         WHEN c.prev_refused_share <= 0.50 THEN '25-50%' ELSE '>50%' END AS prev_refused_share_band,
    CASE WHEN c.has_prev_application IS NULL THEN -1 WHEN c.has_prev_application = 0 THEN 0
         WHEN c.prev_refused_share = 0 THEN 2 WHEN c.prev_refused_share <= 0.25 THEN 3
         WHEN c.prev_refused_share <= 0.50 THEN 4 ELSE 5 END AS prev_refused_share_sort,
    CASE WHEN c.has_prev_application IS NULL THEN 'Not built' WHEN c.has_prev_application = 0 THEN 'No history'
         WHEN c.prev_days_since_last > 730 THEN '> 2 years' WHEN c.prev_days_since_last > 365 THEN '1-2 years'
         WHEN c.prev_days_since_last > 90 THEN '3-12 months' ELSE '<= 3 months' END AS prev_recency_band,
    CASE WHEN c.has_prev_application IS NULL THEN -1 WHEN c.has_prev_application = 0 THEN 0
         WHEN c.prev_days_since_last > 730 THEN 2 WHEN c.prev_days_since_last > 365 THEN 3
         WHEN c.prev_days_since_last > 90 THEN 4 ELSE 5 END AS prev_recency_sort,
    -- Instalments
    CASE WHEN c.has_installments IS NULL THEN 'Not built' WHEN c.has_installments = 0 THEN 'No history'
         WHEN c.inst_paid_count = 0 THEN 'No paid instalments'
         WHEN c.inst_late_share = 0 THEN '0%' WHEN c.inst_late_share <= 0.05 THEN '0-5%'
         WHEN c.inst_late_share <= 0.20 THEN '5-20%' ELSE '>20%' END AS inst_late_share_band,
    CASE WHEN c.has_installments IS NULL THEN -1 WHEN c.has_installments = 0 THEN 0 WHEN c.inst_paid_count = 0 THEN 1
         WHEN c.inst_late_share = 0 THEN 2 WHEN c.inst_late_share <= 0.05 THEN 3
         WHEN c.inst_late_share <= 0.20 THEN 4 ELSE 5 END AS inst_late_share_sort,
    CASE WHEN c.has_installments IS NULL THEN 'Not built' WHEN c.has_installments = 0 THEN 'No history'
         WHEN c.inst_paid_count = 0 THEN 'No paid instalments'
         WHEN c.inst_underpaid_share = 0 THEN '0%' WHEN c.inst_underpaid_share <= 0.05 THEN '0-5%' ELSE '>5%' END AS inst_underpaid_share_band,
    CASE WHEN c.has_installments IS NULL THEN -1 WHEN c.has_installments = 0 THEN 0 WHEN c.inst_paid_count = 0 THEN 1
         WHEN c.inst_underpaid_share = 0 THEN 2 WHEN c.inst_underpaid_share <= 0.05 THEN 3 ELSE 4 END AS inst_underpaid_share_sort,
    CASE WHEN c.has_installments IS NULL THEN 'Not built' WHEN c.has_installments = 0 THEN 'No history'
         WHEN c.inst_paid_count = 0 THEN 'No paid instalments'
         WHEN c.inst_max_days_late = 0 THEN '0' WHEN c.inst_max_days_late <= 10 THEN '1-10'
         WHEN c.inst_max_days_late <= 30 THEN '11-30' ELSE '>30' END AS inst_max_days_late_band,
    CASE WHEN c.has_installments IS NULL THEN -1 WHEN c.has_installments = 0 THEN 0 WHEN c.inst_paid_count = 0 THEN 1
         WHEN c.inst_max_days_late = 0 THEN 2 WHEN c.inst_max_days_late <= 10 THEN 3
         WHEN c.inst_max_days_late <= 30 THEN 4 ELSE 5 END AS inst_max_days_late_sort,
    -- POS / cash loans
    CASE WHEN c.has_pos IS NULL THEN 'Not built' WHEN c.has_pos = 0 THEN 'No history'
         WHEN c.pos_max_dpd = 0 THEN '0' WHEN c.pos_max_dpd <= 30 THEN '1-30' ELSE '>30' END AS pos_max_dpd_band,
    CASE WHEN c.has_pos IS NULL THEN -1 WHEN c.has_pos = 0 THEN 0
         WHEN c.pos_max_dpd = 0 THEN 2 WHEN c.pos_max_dpd <= 30 THEN 3 ELSE 4 END AS pos_max_dpd_sort,
    -- Credit cards
    CASE WHEN c.has_credit_card IS NULL THEN 'Not built' WHEN c.has_credit_card = 0 THEN 'No history'
         WHEN c.cc_utilisation IS NULL THEN 'No limit'
         WHEN c.cc_utilisation <= 0.30 THEN '<= 30%' WHEN c.cc_utilisation <= 0.70 THEN '30-70%'
         WHEN c.cc_utilisation <= 1.00 THEN '70-100%' ELSE '>100%' END AS cc_utilisation_band,
    CASE WHEN c.has_credit_card IS NULL THEN -1 WHEN c.has_credit_card = 0 THEN 0 WHEN c.cc_utilisation IS NULL THEN 1
         WHEN c.cc_utilisation <= 0.30 THEN 2 WHEN c.cc_utilisation <= 0.70 THEN 3
         WHEN c.cc_utilisation <= 1.00 THEN 4 ELSE 5 END AS cc_utilisation_sort,
    CASE WHEN c.has_credit_card IS NULL THEN 'Not built' WHEN c.has_credit_card = 0 THEN 'No history'
         WHEN c.cc_max_dpd = 0 THEN '0' WHEN c.cc_max_dpd <= 30 THEN '1-30' ELSE '>30' END AS cc_max_dpd_band,
    CASE WHEN c.has_credit_card IS NULL THEN -1 WHEN c.has_credit_card = 0 THEN 0
         WHEN c.cc_max_dpd = 0 THEN 2 WHEN c.cc_max_dpd <= 30 THEN 3 ELSE 4 END AS cc_max_dpd_sort
) AS x;
GO

/* ---------- History segment risk: area × dimension × band (separate from the v1 segment view, D-045) ---------- */
CREATE OR ALTER VIEW analytics.vw_pbi_history_segment_risk AS
WITH s AS (
    SELECT d.area, d.dimension, d.segment, d.sort_order, h.is_default
    FROM analytics.vw_pbi_customer_history AS h
    CROSS APPLY (VALUES
        ('Coverage',     'History sources',            CAST(h.history_source_count AS VARCHAR(30)), CAST(h.history_source_count AS INT) + 2),
        ('Bureau',       'Active bureau credits',      h.bureau_active_band,        h.bureau_active_sort),
        ('Bureau',       'Bureau overdue now',         h.bureau_overdue_now_band,   h.bureau_overdue_now_sort),
        ('Bureau',       'Bureau worst status',        h.bureau_worst_status_band,  h.bureau_worst_status_sort),
        ('Bureau',       'Bureau DPD month share',     h.bureau_dpd_share_band,     h.bureau_dpd_share_sort),
        ('Previous',     'Refusals (last 2 years)',    h.prev_refused_2y_band,      h.prev_refused_2y_sort),
        ('Previous',     'Refusal share',              h.prev_refused_share_band,   h.prev_refused_share_sort),
        ('Previous',     'Last application',           h.prev_recency_band,         h.prev_recency_sort),
        ('Instalments',  'Late instalment share',      h.inst_late_share_band,      h.inst_late_share_sort),
        ('Instalments',  'Underpaid instalment share', h.inst_underpaid_share_band, h.inst_underpaid_share_sort),
        ('Instalments',  'Max days late',              h.inst_max_days_late_band,   h.inst_max_days_late_sort),
        ('POS',          'POS max DPD',                h.pos_max_dpd_band,          h.pos_max_dpd_sort),
        ('Card',         'Card utilisation',           h.cc_utilisation_band,       h.cc_utilisation_sort),
        ('Card',         'Card max DPD',               h.cc_max_dpd_band,           h.cc_max_dpd_sort)
    ) AS d (area, dimension, segment, sort_order)
), g AS (
    SELECT area, dimension, segment, MIN(sort_order) AS sort_order,
           COUNT(*) AS applications, SUM(CAST(is_default AS INT)) AS defaults
    FROM s GROUP BY area, dimension, segment
), o AS (
    SELECT CAST(SUM(CAST(is_default AS INT)) AS FLOAT) / NULLIF(COUNT(*), 0) AS p FROM analytics.fact_application
)
SELECT g.area, g.dimension, g.segment, g.sort_order, g.applications, g.defaults,
       CAST(CAST(g.defaults AS FLOAT) / g.applications AS DECIMAL(9,6))           AS default_rate,
       CAST(CAST(g.defaults AS FLOAT) / g.applications / o.p AS DECIMAL(9,4))    AS lift,
       CAST(CAST(g.applications AS FLOAT) / SUM(g.applications) OVER (PARTITION BY g.dimension) AS DECIMAL(9,6)) AS share_of_applications,
       CAST(IIF(g.applications < 1000, 'Yes', 'No') AS VARCHAR(3))                AS is_small_sample,
       -- Risk rank among history segments with enough samples (1 = riskiest; No history / Not built excluded)
       CASE WHEN g.applications >= 1000 AND g.sort_order >= 1
            THEN RANK() OVER (PARTITION BY IIF(g.applications >= 1000 AND g.sort_order >= 1, 1, 0)
                              ORDER BY CAST(g.defaults AS FLOAT) / g.applications DESC) END AS risk_rank,
       ROW_NUMBER() OVER (ORDER BY IIF(g.applications < 1000, 1, 0),
                                   CAST(g.defaults AS FLOAT) / g.applications DESC, g.dimension, g.segment) AS display_rank
FROM g CROSS JOIN o;
GO

/* ---------- First ordered band with lift ≥ 1.25 and ≥ 1,000 applications, per dimension (D-007) ----------
   Ordered bands only (sort_order ≥ 2); input for the single history rule of the what-if (9.4c). */
CREATE OR ALTER VIEW analytics.vw_pbi_history_threshold AS
WITH r AS (
    SELECT area, dimension, segment, sort_order, applications, defaults, default_rate, lift
    FROM analytics.vw_pbi_history_segment_risk
    WHERE sort_order >= 2 AND area <> 'Coverage'
), first_hit AS (
    SELECT dimension, MIN(sort_order) AS sort_order FROM r WHERE lift >= 1.25 AND applications >= 1000 GROUP BY dimension
), at_or_above AS (   -- applications and defaults from the threshold band upwards (what a rule at that band would hit)
    SELECT r.dimension, SUM(r.applications) AS applications_hit,
           SUM(r.defaults) AS defaults_hit
    FROM r JOIN first_hit f ON f.dimension = r.dimension AND r.sort_order >= f.sort_order
    GROUP BY r.dimension
)
SELECT x.area, x.dimension,
       CAST(IIF(f.sort_order IS NULL, 'No', 'Yes') AS VARCHAR(3))     AS has_threshold,
       COALESCE(r.segment, 'No band reaches lift 1.25')               AS threshold_segment,
       r.lift                                                         AS threshold_lift,
       (SELECT MAX(lift) FROM r r2 WHERE r2.dimension = x.dimension AND r2.applications >= 1000) AS max_lift,
       a.applications_hit, a.defaults_hit
FROM (SELECT DISTINCT area, dimension FROM analytics.vw_pbi_history_segment_risk WHERE area <> 'Coverage') AS x   -- every dimension, even without ordered bands
LEFT JOIN first_hit   AS f ON f.dimension = x.dimension
LEFT JOIN r                ON r.dimension = f.dimension AND r.sort_order = f.sort_order
LEFT JOIN at_or_above AS a ON a.dimension = x.dimension;
GO

/* ---------- ai views (read by claude_reader; ≈70 and 13 rows) ---------- */
CREATE OR ALTER VIEW ai.vw_history_segment_risk AS
SELECT area, dimension, segment, sort_order, applications, defaults, default_rate, lift,
       share_of_applications, is_small_sample, risk_rank
FROM analytics.vw_pbi_history_segment_risk;
GO
CREATE OR ALTER VIEW ai.vw_history_threshold AS
SELECT area, dimension, has_threshold, threshold_segment, threshold_lift, max_lift, applications_hit, defaults_hit
FROM analytics.vw_pbi_history_threshold;
GO
-- Latest successful build per feature set (freshness check for reports and pipeline-status)
CREATE OR ALTER VIEW ai.vw_feature_build_status AS
SELECT feature_set, feature_build_id, finished_at, rows_customers, rows_with_history,
       excluded_future_rows, orphan_child_rows, excluded_rule_rows,
       CAST(IIF(rows_customers = (SELECT COUNT(*) FROM analytics.fact_application), 'Yes', 'No') AS VARCHAR(3)) AS is_current
FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY feature_set ORDER BY feature_build_id DESC) AS rn
      FROM ops.feature_build WHERE status = 'SUCCESS') AS b
WHERE rn = 1;
GO
SELECT OBJECT_ID(N'ai.vw_history_segment_risk') AS seg_view, OBJECT_ID(N'ai.vw_history_threshold') AS thr_view;
GO
