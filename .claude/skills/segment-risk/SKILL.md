---
name: segment-risk
description: Bir boyuta göre segment riski (temerrüt oranı, lift, küçük örneklem) – "/segment-risk <boyut>" (ör. Occupation, Age band, Credit to goods) veya "hangi segment riskli" denince kullan.
---

# /segment-risk <boyut>
1. Boyutlar: Contract type, Income type, Education, Occupation, Region rating, Age band, Credit to income, Annuity to income, Credit to goods. (Cinsiyet / aile durumu yok – D-019.)
2. `tools\query.ps1 "SELECT * FROM ai.vw_segment_risk WHERE dimension = '<boyut>' ORDER BY lift DESC" -Save segment_<boyut>`
3. Yorum: lift ≥ 1,25 ve ≥ 1.000 başvuru olanlar "riskli"; `is_small_sample = 'Yes'` olanları ayrıca belirt, sonuç çıkarma.
4. Zaman içinde değişim istenirse: `ai.vw_segment_monthly` (yalnızca 5 boyut; `year_month` ile süz).
5. Sayıları sorgudan aynen aktar; neden-sonuç iddiası → "hypothesis".
