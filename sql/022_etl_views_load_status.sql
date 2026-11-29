-- 022: Adds the CURRENT load status to the run views.
-- Why: the run record of a rolled-back (ROLLED_BACK) load stays SUCCESS; "Rows Loaded" was summing those too
-- (2026-11-29 demo: 332,687 instead of 307,511). The run record stays unchanged as an audit trail; the status is read from load_file.
-- Re-runnable (CREATE OR ALTER). Existing columns are kept, new columns go last.
USE [$(DbName)];
GO
CREATE OR ALTER VIEW analytics.vw_pbi_etl_run_log AS
SELECT r.run_id, r.load_id, r.file_name, r.period, r.started_at, r.finished_at,
       DATEDIFF(SECOND, r.started_at, r.finished_at) AS duration_sec,
       r.status, r.failed_step, r.rows_in_file, r.rows_raw, r.rows_clean, r.rows_quarantined,
       r.default_rate_loaded, r.total_credit_loaded, r.error_message, r.triggered_by, r.pipeline_version,
       l.status AS load_status,                                              -- SUCCESS / ROLLED_BACK / FAILED / NULL
       CASE WHEN l.status = 'SUCCESS' THEN 'Yes' ELSE 'No' END AS is_current  -- is the data still in the fact
FROM ops.etl_run_log r
LEFT JOIN ops.load_file l ON l.load_id = r.load_id;
GO
CREATE OR ALTER VIEW ai.vw_etl_status AS
SELECT TOP (200) r.run_id, r.load_id, r.file_name, r.period, r.status, r.failed_step, r.rows_in_file, r.rows_clean,
       r.rows_quarantined, r.default_rate_loaded, r.total_credit_loaded, r.started_at, r.finished_at, r.error_message,
       l.status AS load_status,
       CASE WHEN l.status = 'SUCCESS' THEN 'Yes' ELSE 'No' END AS is_current
FROM ops.etl_run_log r
LEFT JOIN ops.load_file l ON l.load_id = r.load_id
ORDER BY r.run_id DESC;
GO
