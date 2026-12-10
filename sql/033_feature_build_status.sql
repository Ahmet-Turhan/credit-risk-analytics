-- 033: Feature build status for pipeline-status and reports (v2 9.4b, D-046). Re-runnable.
-- Latest build per feature set (whatever its status) plus the latest successful one; is_current = the latest
-- successful build covers every application now in the fact table.
USE [$(DbName)];
GO
CREATE OR ALTER VIEW ai.vw_feature_build_status AS
WITH b AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY feature_set ORDER BY feature_build_id DESC) AS rn_all,
              ROW_NUMBER() OVER (PARTITION BY feature_set, IIF(status = 'SUCCESS', 1, 0) ORDER BY feature_build_id DESC) AS rn_status
    FROM ops.feature_build
)
SELECT l.feature_set,
       l.feature_build_id                     AS last_build_id,
       l.status                               AS last_status,
       l.finished_at                          AS last_finished_at,
       l.triggered_by                         AS last_triggered_by,
       LEFT(l.error_message, 300)             AS last_error,
       s.finished_at                          AS last_success_at,
       s.rows_customers, s.rows_with_history, s.excluded_future_rows, s.orphan_child_rows, s.excluded_rule_rows,
       CAST(IIF(s.rows_customers = (SELECT COUNT(*) FROM analytics.fact_application)
                AND l.status = 'SUCCESS', 'Yes', 'No') AS VARCHAR(3)) AS is_current
FROM b AS l
LEFT JOIN b AS s ON s.feature_set = l.feature_set AND s.status = 'SUCCESS' AND s.rn_status = 1
WHERE l.rn_all = 1;
GO
SELECT OBJECT_ID(N'ai.vw_feature_build_status') AS view_id;
GO
