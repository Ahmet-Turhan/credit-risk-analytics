---
name: kpi-summary
description: Kredi portföyünün güncel KPI özeti (başvuru, temerrüt oranı, son aylar, ürün karışımı) – sadece ai view'larından, sohbet içinde kısa cevap. "/kpi-summary" veya "KPI'lar ne durumda" denince kullan.
---

# /kpi-summary
1. `tools\query.ps1 "SELECT * FROM ai.vw_kpi_overall"`
2. `tools\query.ps1 "SELECT TOP 6 * FROM ai.vw_kpi_monthly ORDER BY year_month DESC"`
3. `tools\query.ps1 "SELECT * FROM ai.vw_anomaly_monthly WHERE is_anomaly = 'Yes'"`
4. Türkçe, kısa cevap: sayıları SADECE sorgu çıktısından aynen aktar (yuvarlama/yeniden hesap yok); her sayının yanında kaynak view. Oranları kendin hesaplama – gerekiyorsa SQL'de hesaplat.
5. Rapor/dosya isteniyorsa `/monthly-review`.
