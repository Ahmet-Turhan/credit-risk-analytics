---
name: what-if
description: Kredi politikası senaryosu – oran sınırı konursa onay oranı ve temerrüt oranı ne olur. "/what-if <kural>" (ör. "credit_to_goods 1.2", "credit_to_income 6") veya "şu sınırı koysak ne olur" denince kullan.
---

# /what-if <kural>
1. Hesap SADECE SQL'de: `tools\query.ps1 "EXEC ai.usp_whatif_policy @max_credit_to_goods = <x>" -Save whatif_<x>`
   Parametreler: `@max_credit_to_income`, `@max_annuity_to_income`, `@max_credit_to_goods`, `@from_month`, `@to_month` ('YYYY-MM'). Birden çok sınır birlikte verilebilir.
2. Karşılaştırma için 2–3 komşu sınır daha çalıştır (aynı -Save öneki).
3. Cevap: onay oranı kaybı vs temerrüt oranı iyileşmesi (yüzde puan) vs önlenen temerrüt. Değerleri çıktıdan aynen aktar.
4. Not: oranı boş olan başvurular (ör. döner kredi – mal fiyatı yok) bu kuralla reddedilmez (`rule_not_applicable`).
5. Öneri dili: "otomatik ret" yerine çoğunlukla "manuel inceleme tetikleyicisi" daha güvenli; korunan özellik (cinsiyet/aile durumu) kural olarak önerilmez.
