---
name: anomaly-check
description: Belirli bir ayın anomali analizi ve kök neden araştırması (karışım etkisi mi, segment içi bozulma mı) – "/anomaly-check YYYY-MM" veya "bu ayda ne oldu" denince kullan.
---

# /anomaly-check <YYYY-MM>
1. `tools\query.ps1 "SELECT * FROM ai.vw_anomaly_monthly WHERE year_month = '<ay>'"` – z, referans, `ref_months` (işaretli aylar referansta yok, D-029).
2. Önceki ayla karşılaştır: `tools\query.ps1 "SELECT * FROM ai.vw_segment_monthly WHERE year_month IN ('<önceki>','<ay>') AND dimension IN ('Contract type','Credit to goods') ORDER BY dimension, segment, year_month" -Save anomaly_<ay>`
   Gerekirse 'Income type', 'Education', 'Age band'.
3. Ayrım: (a) Karışım etkisi – bir segmentin adet/payı arttı, segment içi temerrüt oranı sabit. (b) Segment içi bozulma – aynı segmentin temerrüt oranı yükseldi.
4. Bir grubun payı artınca diğerlerinin payı düşer ("yan etki" işaretleri) – bunu ayrıca açıkla.
5. Simülasyonda 2026-03 ve 2026-08 anomalileri bilerek yerleştirildi (docs/simulation.md) – bunu belirt.
6. Kanıt klasörünü (reports/_evidence/…) cevapta göster; doğrulanmamış neden → "hypothesis".
