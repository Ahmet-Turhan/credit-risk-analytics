---
name: monthly-review
description: Aylık kredi riski değerlendirmesi – facts.json topla, anomalileri ve segmentleri analiz et, {fact_id} yer tutuculu anlatıyı yaz, pptx + docx/PDF + xlsx üret, doğrula, Gmail TASLAĞI hazırla. "/monthly-review" veya "aylık rapor" denince kullan.
---

# /monthly-review

Kurallar (CLAUDE.md "Sıfır halüsinasyon" ve "Analiz kuralları"): sayı YAZMA, sadece `{fact_id}`; kaynak yalnızca `ai.*`; emin olmadığın yorum `hypotheses`'e; cinsiyet/aile durumu öneride YOK; min. grup 1.000.

## Adımlar
1. Toplama: `.venv\Scripts\python.exe -m src.reporting collect` → çıktıdaki `reports/<run_id>/facts.json` yolunu not et.
2. Durum: `tools\query.ps1 "SELECT * FROM ai.vw_etl_status"` – FAILED / WARNING varsa rapora yaz.
3. Anomaliler: `tools\query.ps1 "SELECT * FROM ai.vw_anomaly_monthly WHERE is_anomaly = 'Yes'"`.
   Her işaretli ay için kök neden: `tools\query.ps1 "SELECT * FROM ai.vw_segment_monthly WHERE year_month IN ('<önceki ay>','<ay>') AND dimension = '<boyut>'" -Save <konu>`
   (karışım mı, segment içi bozulma mı? – adet/pay değişimi vs segment temerrüt oranı).
4. Olgu kimliklerini gör: facts.json'daki `facts` anahtarları (ör. `kpi.default_rate`, `anomaly.2026_08.default_rate.z_score`, `seg.top1.lift`, `whatif.ctg125.approval_rate`). Metinde gereken her sayı için olgu yoksa: önce SQL/ai view'a ekle (onaylı script), sonra tekrar topla – asla elle yazma.
5. `reports/<run_id>/narrative.json` yaz (biçim: `src/reporting/narrative.py` başındaki açıklama). Bölümler: summary, kpi, segments, thresholds, products, anomalies, whatif, recommendations; `hypotheses` bölüm bazında.
6. Kontrol: `.venv\Scripts\python.exe -m src.reporting lint` (elle sayı / bilinmeyen olgu → düzelt).
7. Üret: `.venv\Scripts\python.exe -m src.reporting build --xlsx --pptx --docx --pdf` (her çıktı verify_numbers'tan geçmeden oluşmaz).
8. Görsel kontrol: slaytları PNG'ye aktar (PowerPoint COM `Slide.Export`), taşma/çakışma var mı bak.
9. Mail: `/report-mail` adımları – alıcı SADECE `config/mail_allowlist.local.txt`; Gmail'de TASLAK; gönderim kullanıcı onayıyla.
10. PROGRESS.md'ye kısa not (run_id, bulgular, uyarılar).
