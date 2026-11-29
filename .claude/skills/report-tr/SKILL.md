---
name: report-tr
description: Turkish version of the latest monthly report (pptx + docx/PDF). Use for "/report-tr" or "build the report in Turkish" ("raporu Türkçe üret").
---

# /report-tr
1. Latest run: `reports/<run_id>/narrative.json` (English) must exist; otherwise run `/monthly-review` first.
2. Write `reports/<run_id>/narrative_tr.json`: same structure, same `{fact_id}` placeholders, Turkish sentences (no typed numbers). Number formats switch to Turkish automatically (%8,07 · 307.511 · 184,2 mlr · 0,65 puan).
3. `.venv\Scripts\python.exe -m src.reporting lint --lang tr`
4. `.venv\Scripts\python.exe -m src.reporting build --pptx --docx --pdf --lang tr` → `*_tr.pptx`, `*_tr.docx`, `*_tr.pdf`.
5. Export the slides to PNG and check for overflow (Turkish text can be longer).
