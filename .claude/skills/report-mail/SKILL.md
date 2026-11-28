---
name: report-mail
description: Üretilmiş aylık raporu Gmail TASLAĞI olarak hazırlar (Mail A, D-015). Alıcı yalnızca izin listesinden; gönderim her seferinde kullanıcı onayıyla. "/report-mail" veya "raporu mail taslağı yap" denince kullan.
---

# /report-mail
1. Alıcı: SADECE `config/mail_allowlist.local.txt` içindeki adres(ler). Listede olmayan adres istenirse REDDET ve kullanıcıya söyle. Adresi sohbete/kayıtlara yazma.
2. Konu: "Credit Risk Review – <kpi.last_month>" (değer facts.json'dan).
3. Gövde (İngilizce, kısa): narrative.json `summary` maddeleri, `{fact_id}` → facts.json `display_en` ile doldurulmuş (elle sayı yok); dosya konumları (reports/<run_id>/…); "Application dates are simulated" notu; run_id.
4. Gmail bağlantısında `create_draft` ile TASLAK oluştur. EK EKLENEMEZ: bu ortamda dosya referansı sessizce düşüyor (2026-11-29 iki kez denendi; base64 çok pahalı). Gövdede "ekli" deme; dosya yollarını yaz. Ekli rapor gerekiyorsa Mail B (Python, Faz 7).
4b. Taslağı `get_draft` ile kontrol et (alıcı, konu, gövde) – kontrol etmeden "hazır" deme.
5. GÖNDERME. Kullanıcı açıkça "gönder" derse ve izin istemi onaylanırsa gönder.
