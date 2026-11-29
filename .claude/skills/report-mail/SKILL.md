---
name: report-mail
description: Prepares the generated monthly report as a Gmail DRAFT (Mail A, D-015). Recipients only from the allowlist; every send needs the user's approval. Use for "/report-mail" or "make a mail draft of the report" ("raporu mail taslağı yap").
---

# /report-mail
1. Recipients: ONLY the address(es) in `config/mail_allowlist.local.txt`. If an address not on the list is requested, REFUSE and tell the user. Never write the address into the chat or any record.
2. Subject: "Credit Risk Review – <kpi.last_month>" (value from facts.json).
3. Body (English, short): the narrative.json `summary` bullets with `{fact_id}` filled from facts.json `display_en` (no typed numbers); file locations (reports/<run_id>/…); the "Application dates are simulated" note; run_id.
4. Create the DRAFT with the Gmail connector's `create_draft`. NO ATTACHMENTS: in this environment file references are silently dropped (tried twice on 2026-11-29; base64 is too expensive). Do not say "attached" in the body; list the file paths. If a report with attachments is needed, use Mail B (Python).
4b. Check the draft with `get_draft` (recipient, subject, body) – never say "ready" without checking.
5. DO NOT SEND. Send only if the user explicitly says "send" and approves the permission prompt.
