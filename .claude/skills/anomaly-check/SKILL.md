---
name: anomaly-check
description: Anomaly analysis and root-cause investigation for one month (mix effect or within-segment deterioration). Use for "/anomaly-check YYYY-MM" or "what happened this month" ("bu ayda ne oldu").
---

# /anomaly-check <YYYY-MM>
1. `tools\query.ps1 "SELECT * FROM ai.vw_anomaly_monthly WHERE year_month = '<month>'"` – z, reference, `ref_months` (flagged months are excluded from the reference, D-029).
2. Compare with the previous month: `tools\query.ps1 "SELECT * FROM ai.vw_segment_monthly WHERE year_month IN ('<previous>','<month>') AND dimension IN ('Contract type','Credit to goods') ORDER BY dimension, segment, year_month" -Save anomaly_<month>`
   If needed also 'Income type', 'Education', 'Age band'.
3. Distinguish: (a) Mix effect – a segment's count/share rose while its default rate stayed flat. (b) Within-segment deterioration – the same segment's default rate rose.
4. When one group's share rises, the others' shares fall ("side effect" flags) – explain this separately.
5. State that the 2026-03 and 2026-08 anomalies were planted in the simulation on purpose (docs/simulation.md).
6. Show the evidence folder (reports/_evidence/…) in the answer; an unproven cause → "hypothesis".
