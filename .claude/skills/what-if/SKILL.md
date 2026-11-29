---
name: what-if
description: Credit policy scenario – what happens to the approval rate and the default rate if a ratio limit is set. Use for "/what-if <rule>" (e.g. "credit_to_goods 1.2", "credit_to_income 6") or "what if we set this limit" ("şu sınırı koysak ne olur").
---

# /what-if <rule>
1. The calculation runs ONLY in SQL: `tools\query.ps1 "EXEC ai.usp_whatif_policy @max_credit_to_goods = <x>" -Save whatif_<x>`
   Parameters: `@max_credit_to_income`, `@max_annuity_to_income`, `@max_credit_to_goods`, `@from_month`, `@to_month` ('YYYY-MM'). Several limits can be combined.
2. For comparison, run 2–3 neighbouring limits too (same -Save prefix).
3. Answer: approval rate lost vs default rate improvement (percentage points) vs defaults avoided. Copy the values from the output as they are.
4. Note: applications with an empty ratio (e.g. revolving loans – no goods price) are not rejected by this rule (`rule_not_applicable`).
5. Wording of recommendations: a "manual review trigger" is usually safer than "automatic rejection"; never propose a protected attribute (gender/family status) as a rule.
