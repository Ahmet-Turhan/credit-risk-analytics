---
name: what-if
description: Credit policy scenario – what happens to the approval rate and the default rate if a ratio limit or a refusal limit is set. Use for "/what-if <rule>" (e.g. "credit_to_goods 1.2", "credit_to_income 6", "refusals 2") or "what if we set this limit" ("şu sınırı koysak ne olur").
---

# /what-if <rule>
1. The calculation runs ONLY in SQL: `tools\query.ps1 "EXEC ai.usp_whatif_policy @max_credit_to_goods = <x>" -Save whatif_<x>`
   Parameters: `@max_credit_to_income`, `@max_annuity_to_income`, `@max_credit_to_goods`, `@max_prev_refusals_2y` (integer: refused earlier applications in the last two years, rejected if above), `@from_month`, `@to_month` ('YYYY-MM'). Several limits can be combined; an application is rejected if any rule rejects it.
2. For comparison, run 2–3 neighbouring limits too (same -Save prefix).
3. Answer: approval rate lost vs default rate improvement (percentage points) vs defaults avoided vs `rejected_non_defaults` (good customers an automatic rejection would turn away). Copy the values from the output as they are.
4. Note: applications with an empty ratio (e.g. revolving loans – no goods price) or, for the refusal rule, without earlier applications are not rejected by that rule (`rule_not_applicable`).
5. Wording of recommendations: a "manual review trigger" is usually safer than "automatic rejection" (`rejected_non_defaults` is then the review workload; how many of them a reviewer would keep is not measurable from this data – say so); never propose a protected attribute (gender/family status) as a rule.
