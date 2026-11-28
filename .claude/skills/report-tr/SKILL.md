---
name: report-tr
description: Son aylık raporun Türkçe sürümü (pptx + docx/PDF) – "/report-tr" veya "raporu Türkçe üret" denince kullan.
---

# /report-tr
1. Son run: `reports/<run_id>/narrative.json` (İngilizce) olmalı; yoksa önce `/monthly-review`.
2. `reports/<run_id>/narrative_tr.json` yaz: aynı yapı, aynı `{fact_id}` yer tutucuları, Türkçe cümleler (sayı yazma). Biçimler otomatik Türkçe olur (%8,07 · 307.511 · 184,2 mlr · 0,65 puan).
3. `.venv\Scripts\python.exe -m src.reporting lint --lang tr`
4. `.venv\Scripts\python.exe -m src.reporting build --pptx --docx --pdf --lang tr` → `*_tr.pptx`, `*_tr.docx`, `*_tr.pdf`.
5. Slaytları PNG'ye aktarıp taşma kontrolü (Türkçe metin daha uzun olabilir).
