---
name: segment-risk
description: Segment risk by one dimension (default rate, lift, small samples). Use for "/segment-risk <dimension>" (e.g. Occupation, Age band, Credit to goods) or "which segment is risky" ("hangi segment riskli").
---

# /segment-risk <dimension>
1. Dimensions: Contract type, Income type, Education, Occupation, Region rating, Age band, Credit to income, Annuity to income, Credit to goods. (No gender / family status – D-019.)
2. `tools\query.ps1 "SELECT * FROM ai.vw_segment_risk WHERE dimension = '<dimension>' ORDER BY lift DESC" -Save segment_<dimension>`
3. Interpretation: segments with lift ≥ 1.25 and ≥ 1,000 applications are "risky"; mention `is_small_sample = 'Yes'` segments separately and draw no conclusions from them.
4. For change over time: `ai.vw_segment_monthly` (5 dimensions only; filter by `year_month`).
5. Copy numbers from the query as they are; any cause-and-effect claim → "hypothesis".
