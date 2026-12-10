---
name: pipeline-status
description: Load pipeline and data quality status (latest runs, FAILED/WARNING, quarantine, DQ checks). Use for "/pipeline-status" or "load status" ("yükleme durumu").
---

# /pipeline-status
1. `tools\query.ps1 "SELECT TOP 10 * FROM ai.vw_etl_status ORDER BY run_id DESC"`
2. `tools\query.ps1 "SELECT * FROM ai.vw_dq_summary WHERE status <> 'PASS'"`
3. `tools\query.ps1 "SELECT * FROM ai.vw_feature_build_status"` – credit-history features (v2): rebuilt after each pipeline run; `is_current = No` or `last_status = FAILED` means the latest applications show as "Not built" in history views.
4. Short summary in the user's language (Turkish by default): latest load, failed/warning runs and why (`failed_step`, `error_message`), quarantined rows, feature build status (retry: `python -m src.history features`).
5. If FAILED: the file is under `data/rejected/` with a `.reason.txt`; if a corrected file with the same name is put back into `inbox`, the pipeline rolls back the old load and loads it again (D-011).
6. Do not propose or make data changes: this command is read-only.
