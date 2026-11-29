---
name: kpi-summary
description: Current KPI summary of the loan portfolio (applications, default rate, recent months, product mix) – from the ai views only, short answer in the chat. Use for "/kpi-summary" or "how are the KPIs" ("KPI'lar ne durumda").
---

# /kpi-summary
1. `tools\query.ps1 "SELECT * FROM ai.vw_kpi_overall"`
2. `tools\query.ps1 "SELECT TOP 6 * FROM ai.vw_kpi_monthly ORDER BY year_month DESC"`
3. `tools\query.ps1 "SELECT * FROM ai.vw_anomaly_monthly WHERE is_anomaly = 'Yes'"`
4. Short answer in the user's language (Turkish by default): copy numbers ONLY from the query output as they are (no rounding/recalculation); cite the source view next to each number. Do not compute rates yourself – if needed, compute them in SQL.
5. If a report/file is requested: `/monthly-review`.
