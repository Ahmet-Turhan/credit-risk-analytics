---
name: monthly-review
description: Monthly credit risk review – collect facts.json, analyse anomalies and segments, write the narrative with {fact_id} placeholders, build pptx + docx/PDF + xlsx, verify, prepare a Gmail DRAFT. Use for "/monthly-review" or "monthly report" ("aylık rapor").
---

# /monthly-review

Rules (CLAUDE.md "Zero hallucination" and "Analysis rules"): NEVER type numbers, only `{fact_id}`; source is `ai.*` only; unproven interpretations go to `hypotheses`; gender/family status NEVER in recommendations; minimum group 1,000. Policy rules (ratio limits, refusal limit) are recommended as **manual review triggers**, not automatic rejection: cite `whatif.<key>.rejected_non_defaults` (good customers an automatic rejection would lose = review workload) next to `defaults_avoided` (D-048).

## Steps
1. Collect: `.venv\Scripts\python.exe -m src.reporting collect` → note the `reports/<run_id>/facts.json` path in the output.
2. Status: `tools\query.ps1 "SELECT * FROM ai.vw_etl_status"` – report any FAILED / WARNING.
3. Anomalies: `tools\query.ps1 "SELECT * FROM ai.vw_anomaly_monthly WHERE is_anomaly = 'Yes'"`.
   Root cause for each flagged month: `tools\query.ps1 "SELECT * FROM ai.vw_segment_monthly WHERE year_month IN ('<previous month>','<month>') AND dimension = '<dimension>'" -Save <topic>`
   (mix or within-segment deterioration? – count/share change vs segment default rate).
4. Look up the fact ids: the `facts` keys in facts.json (e.g. `kpi.default_rate`, `anomaly.2026_08.default_rate.z_score`, `seg.top1.lift`, `whatif.ctg125.approval_rate`; v2 credit history: `hist.top1.lift`, `hist.refusals.3.lift`, `hist.nohist.active_bureau_credits.lift`, `hist.thr.card_utilisation.threshold_segment`, `whatif.ref2.approval_rate`, `whatif.ctg125_ref2.defaults_avoided`, `hist.feature_sets_current`). If a number needed in the text has no fact: add it to SQL/an ai view first (approved script), then collect again – never type it by hand.
5. Write `reports/<run_id>/narrative.json` (format: the docstring at the top of `src/reporting/narrative.py`). Sections: summary, kpi, segments, thresholds, products, anomalies, whatif, history, whatif_refusals, recommendations; `hypotheses` per section. `history` uses `hist.*` facts, `whatif_refusals` the `whatif.ref1..3` and `whatif.ctg125_ref2` facts. Never write decision IDs such as D-0xx in the narrative (verify reads them as numbers).
6. Check: `.venv\Scripts\python.exe -m src.reporting lint` (typed number / unknown fact → fix).
7. Build: `.venv\Scripts\python.exe -m src.reporting build --xlsx --pptx --docx --pdf` (no output is created unless it passes verify_numbers).
8. Visual check: export the slides to PNG (PowerPoint COM `Slide.Export`) and look for overflow/overlap.
9. Mail: follow `/report-mail` – recipients ONLY from `config/mail_allowlist.local.txt`; a DRAFT in Gmail; sending only with the user's approval.
10. Add a short note to PROGRESS.md (run_id, findings, warnings).
