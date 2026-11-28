---
name: pipeline-status
description: Yükleme hattı ve veri kalitesi durumu (son çalıştırmalar, FAILED/WARNING, karantina, DQ kontrolleri) – "/pipeline-status" veya "yükleme durumu" denince kullan.
---

# /pipeline-status
1. `tools\query.ps1 "SELECT TOP 10 * FROM ai.vw_etl_status ORDER BY run_id DESC"`
2. `tools\query.ps1 "SELECT * FROM ai.vw_dq_summary WHERE status <> 'PASS'"`
3. Kısa Türkçe özet: son yükleme, başarısız/uyarılı çalıştırmalar ve sebebi (`failed_step`, `error_message`), karantina satırları.
4. FAILED varsa: dosya `data/rejected/` altında + `.reason.txt`; düzeltilmiş dosya aynı adla tekrar `inbox`'a konursa hat eskisini geri alıp yeniden yükler (D-011).
5. Veri değişikliği önerme/yapma: bu komut salt-okunurdur.
