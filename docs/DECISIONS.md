# Decision log

Design decisions referenced in code and documentation as `D-xxx`. Each entry gives the decision and why it was made.
Metric definitions live in [DATA_DICTIONARY.md](../DATA_DICTIONARY.md); the overall design is in [architecture.md](architecture.md).

## Data and scope

**D-001 · Dataset and scope**
Use the Kaggle *Home Credit Default Risk* dataset. Phase one uses only `application_train` (~307k rows, 122 columns); the other six tables were added in v2 (D-033). `application_test` is not used because it has no target.
*Why:* one well-understood table is enough to build and validate the full pipeline before adding joins.

**D-002 · Project location**
The project lives in a single local working folder that also holds shared, user-level Claude Code instructions.
*Why:* shared conventions are loaded automatically for every project in that folder.

**D-008 · Simulated monthly arrivals**
The source has no application dates, so each application is assigned a date in 24 months (2024-12 to 2026-11, seed 42). The first 12 months form `applications_history.csv`; the remaining 12 arrive as monthly files. Two anomalies are planted (2026-03 revolving share, 2026-08 credit-to-goods concentration, see D-024). No rows are invented; only the month assignment is steered.
*Why:* a monthly load pipeline and anomaly detection need a time dimension; planting known anomalies makes detection testable.

**D-009 · Target known at load time**
Monthly files include `TARGET`, although in reality the outcome is known months later.
*Why:* keeps the portfolio demo self-contained; documented as a simplification in the README.

## Database

**D-003 · SQL Server instance**
Use the default local instance (SQL Server 2025 Developer). Other local instances are not used.
*Why:* one explicit target avoids accidental writes to the wrong server.

**D-004 · Database settings**
Database `CreditRiskDW`, collation `Latin1_General_100_CI_AS_SC_UTF8`, recovery model `SIMPLE`.
*Why:* UTF-8 collation stores any text safely; `SIMPLE` recovery suits a rebuildable analytics database.

**D-005 · Layers**
`raw` → `clean` → `analytics`, plus `ops` (monitoring) and `ai` (views read by Claude and Excel).
*Why:* each layer has one job: exact copy, typed and validated data, business model, audit trail, controlled AI access.

**D-006 · Single source of truth**
All business calculations happen in SQL. Power BI computes rates only as `DIVIDE(SUM, SUM)`; Excel is a formula-free snapshot; Python only reads and formats; Claude never produces numbers.
*Why:* every consumer shows the same number for the same question.

**D-007 · Metric conventions**
Minimum group size 1,000 applications; NULL / `XNA` → `Unknown`; a ratio's risk threshold is the first band where lift ≥ 1.25.
*Why:* small groups produce noisy rates; one explicit threshold rule keeps findings comparable.

**D-020 · Fixed ratio bands**
Decile boundaries are computed once from the 12-month history and frozen in `analytics.ref_ratio_band`.
*Why:* recomputing bands every month would shift the boundaries and make months incomparable.

**D-023 · Third ratio: credit-to-goods**
Add `credit_to_goods = amt_credit / amt_goods_price` to the fact table and bands (script 016).
*Why:* credit-to-income and annuity-to-income never reach lift 1.25 (max ~1.14 / ~1.10); credit-to-goods reaches ~1.5 in its top band. The weak separators are kept and reported as a finding.

**D-025 · Business bands for credit-to-goods**
Fixed bands ≤1.00 · 1.00–1.10 · 1.10–1.20 · 1.20–1.25 · >1.25 (right-closed) instead of deciles.
*Why:* about 35% of applications have a ratio of exactly 1.00, so decile boundaries collapse.

## Load pipeline and data quality

**D-010 · Data-quality rules**
Rows are rejected only for critical problems: missing or duplicate ID, invalid target, date outside the file period, zero/negative income or credit, age outside 18–100, or a non-empty value that cannot be converted to its type. Files must contain 5,000–25,000 rows; more than 5% quarantined rows fails the whole file.
*Why:* strict on what would corrupt results, tolerant of normal missing values.

**D-011 · Idempotent, reversible loads**
A file whose SHA-256 was already loaded is skipped. A file with the same name but different content first rolls back the previous load (inside the same transaction) and then reloads.
*Why:* re-running the pipeline is always safe, and a corrected file replaces the wrong one cleanly.

**D-026 · Binomial z-score**
Anomaly and data-quality z-scores use the binomial standard error: `z = (p − p_ref) / sqrt(p_ref(1 − p_ref) / n)`, with a pooled reference.
*Why:* using the standard deviation of six monthly rates produced false alarms around |z| ≈ 3 from noise alone.

**D-028 · Anomaly flag threshold**
Display flag at |z| > 3; the data-quality warning stays at |z| > 2.
*Why:* with three metrics over many months, |z| > 2 produces two to three false flags by chance.

**D-029 · Reference excludes flagged months**
The reference for each metric is the previous six months that were **not** flagged for that metric. Computed month by month into `analytics.anomaly_monthly` by `usp_build_anomaly_monthly`; the DQ check reads its z-score from there.
*Why:* when an anomalous month entered later references, 8 of 13 flags were "echo" alarms.

**D-024 · Planted 2026-08 anomaly**
The 2026-08 scenario triples the weight of credit-to-goods > 1.25 applications (2026-03 doubles revolving loans).
*Why:* the original idea (high credit-to-income) would not raise risk, because the top credit-to-income band defaults *less* than average. Details: [simulation.md](simulation.md).

## Reporting and AI

**D-012 · Power BI**
Power BI Desktop, Import mode, PBIP format, five analysis pages plus a What-If page, "Navy & Amber" theme.
*Why:* PBIP is text-based, so the model and report can be versioned and reviewed in Git.

**D-027 · Report generated from code**
`tools/build_pbip.py` generates the semantic model (TMDL) and report pages (PBIR); a Desktop-created skeleton supplies schema versions. KPI cards use `FORMAT(..., "en-US")` text measures.
*Why:* reproducible layout and formatting; cards do not depend on the viewer's regional settings.

**D-013 · Read-only AI access to SQL**
Claude queries SQL Server only through the `claude_reader` login. Schema or data changes happen only through numbered, reviewed scripts.
*Why:* least privilege; an AI assistant cannot modify data by accident.

**D-021 · Separate `ai` schema**
Views for Claude and Excel live in their own `ai` schema.
*Why:* access can be granted with a single "read schema `ai`" permission; raw, clean and fact tables stay technically unreachable.

**D-030 · Generated reader password**
The `claude_reader` password is generated randomly and stored only in Windows Credential Manager; it is passed to SQL as a parameter. The what-if procedure accepts a `@max_credit_to_goods` limit.
*Why:* nobody needs to know the password, and it never appears in files or logs.

**D-014 · Zero-hallucination reporting**
Numbers in reports come from `facts.json` (each fact records its source view, query and run ID). The narrative uses `{fact_id}` placeholders; a linter rejects typed numbers, and `verify_numbers` checks every number in the finished pptx/docx/xlsx. Every slide and page cites its source.
*Why:* an LLM can write the story, but it cannot change or invent a figure.

**D-019 · Protected attributes**
Gender and family status are reported descriptively but never used in recommendations.
*Why:* fair-lending practice; rules based on protected attributes are not acceptable.

## Mail and automation

**D-015 · Two mail channels**
*Mail A*: Claude with the Gmail connector creates **drafts** only; sending always needs explicit approval. *Mail B*: Python with a Gmail app password (Credential Manager) sends alerts and fixed-template reports. Recipients come only from a local allowlist, enforced in code.
*Why:* AI-written content is reviewed by a human before it leaves; automated mail is limited to predictable content.

**D-031 · Attachments via Mail B**
The Gmail connector silently drops file attachments, so Mail A drafts contain text and file paths only; reports with attachments go through Mail B. The what-if logic exists once, in `ai.fn_whatif_policy`, used by both the procedure and the Power BI scenario table.
*Why:* verified behaviour of the connector; one implementation of the policy calculation.

**D-016 · Scheduling**
Windows Task Scheduler runs the recurring jobs; AI-written reports run through `claude -p` and only create drafts.
*Why:* built into Windows, no extra services.

**D-032 · Automation design**
Tasks run while the user is logged in (no stored password). The weekly summary is fixed-template (no LLM, no token cost). The monthly AI review runs only when there is a new load, with a narrow tool allowlist, and only creates a Gmail draft. Every task writes a log; failures and AI-review completion are reported via Mail B.
*Why:* predictable cost and behaviour for unattended runs.

## Credit history (v2)

**D-033 · v2 scope**
All six credit-history tables (bureau, bureau_balance, previous_application, POS_CASH_balance, installments_payments, credit_card_balance; ~58M rows) are loaded in full into `raw` and `clean` of the separate history database (D-041), including rows of `application_test` customers. Customer features are computed only for applicants present in the analytics layer.
*Why:* `raw` stays an exact copy and row counts reconcile with the source files; filtering happens once, at the feature step.

**D-034 · History snapshot**
The credit-history tables are loaded once as a snapshot, not split into the simulated monthly files. Every feature table and view joins to `analytics.fact_application`, so only applications that have already arrived are visible.
*Why:* the tables have no calendar dates to simulate, and the join keeps the simulated timeline consistent (no history shows up for an applicant before their application is loaded).

**D-035 · Point-in-time rule**
Only information dated on or before the application (day 0) is used. Observed events dated after it (e.g. 17 rows of `bureau.days_credit_update` > 0) are excluded from features and counted by a data-quality check. Planned contract dates may lie in the future (`bureau.days_credit_enddate`, `previous_application.days_last_due_1st_version`); they are treated as contract terms known at signing, never as observed events. The placeholder 365243 means "not applicable" and becomes NULL.
*Why:* prevents target leakage; the profile showed which date columns can legitimately be positive.

**D-036 · Bulk loading**
`BULK INSERT` (`FORMAT = 'CSV'`, `TABLOCK`) loads each file into a text-only `raw` table; a set-based procedure converts it into a typed `clean` table. Both use clustered columnstore indexes. One transaction per table, with the reconciliation source = raw = clean + quarantine. pandas is not used for loading. The SQL Server service account gets read-only access to `data/source`.
*Why:* row-by-row inserts from Python would take hours for 58M rows; columnstore compresses the text-heavy tables and suits aggregation.

**D-037 · Customer-level features**
Secondary tables are aggregated in SQL to one row per `sk_id_curr` before any join (bureau_balance first per `sk_id_bureau`). Child rows whose parent key is missing are dropped from parent-based features and counted. Customers without records get a "No history" category instead of zeros. Power BI and the `ai` schema receive only customer-level and segment views, never raw history rows.
*Why:* avoids row multiplication in joins, keeps "no history" distinguishable from "clean history", and keeps the Power BI model small.

**D-038 · Synthetic test data for v2**
Tests for the credit-history layer use rows generated in code; no sample of the Kaggle files is stored in the repository.
*Why:* the data may not be redistributed (D-018), and synthetic rows make edge cases explicit.

**D-039 · Scheduled tasks during development**
The `\CreditRisk\` scheduled tasks are disabled (not removed) while the working folder is on a development branch and re-enabled after the merge.
*Why:* the tasks run whatever code is checked out; unfinished code must not write to the database.

**D-040 · Backup policy**
A backup is taken only before risky steps: scripts that delete or alter data (`run_sql.ps1`, once per run), one-off data fixes, a merge into `main`, and other steps where a rollback point is clearly needed. Every backup uses `COMPRESSION`, `CHECKSUM` and `RESTORE VERIFYONLY`. Labelled backups (e.g. `CreditRiskDW_20261129_185817_v1.0.bak`; a label is added only with the owner's approval) are permanent. Of the unlabelled backups, the newest 2 per database are kept; after each successful backup older ones are moved to the Recycle Bin, not deleted. Only the analysis database is backed up (D-041).
*Why:* v2 backups are much larger; the release baseline plus two recent states cover the rollback of the current step without filling the disk.

**D-041 · Separate database for credit-history sources**
The six credit-history tables (`raw` text copy and `clean` typed copy) live in their own database `<DbName>_raw` (`CreditRiskDW_raw`; tests: `CreditRiskDW_test_raw`), SIMPLE recovery, never backed up. Customer-level features (one row per `sk_id_curr`) are materialized from it into tables of the analysis database, so Power BI, the `ai` views and `claude_reader` never query the raw database. SQL scripts reach it through the sqlcmd variable `$(RawDbName)`, Python through `settings()["database"]["raw_database"]`. Recovery: restore the analysis database from its backup and reload the raw database from `data/source`.
*Why:* ~58M rows that can be reloaded from the CSV files would multiply backup size and time; materialized features keep the backed-up database self-contained and avoid cross-database permissions for the read-only login.

**D-042 · Bureau feature rules**
A bureau credit with `days_credit_update` > 0 is excluded as a whole, together with its monthly rows. Empty or negative active debt counts as 0. Rates are stored as numerator and denominator (`bureau_months_dpd`, `bureau_months_known`), never as a per-customer share. The feature table has no foreign key to the fact table and is rebuilt completely (TRUNCATE + INSERT) from the current fact table.
*Why:* a partly updated credit cannot be split into "before" and "after" the application; a negative balance is a credit in the customer's favour, not debt; segment rates must be SUM/SUM (D-006); a full rebuild stays consistent with loads and rollbacks of the fact table.

**D-043 · Previous-application rules and generated history scripts**
Only the last application per contract (`flag_last_appl_per_contract` = Y) is counted; superseded ones are logged in `ops.feature_build.excluded_rule_rows`. The load scripts of the remaining history tables are generated from `config/schema_history.json` by `tools/gen_history_sql.py` (same shape as the hand-written bureau script 024); a test fails if a generated script is out of date.
*Why:* the Kaggle description says several applications for one contract can exist by mistake, so counting them would inflate application and refusal counts; generating 37+ column conversions avoids copy-paste errors.

**D-044 · Repayment feature rules**
Instalment payment rows are combined per instalment before any customer feature: an instalment is late if its *last* payment came after the due day, and underpaid if the sum of its payments is below the instalment amount. POS, card and instalment features are stored in three tables (one per source) with the same "No history" rule as bureau. Card utilisation uses only months with a limit > 0 and counts negative balances as 0.
*Why:* one instalment is often paid in several rows, so a row-level check would mark split payments as underpaid; one table per source keeps "no POS history" and "no card" distinguishable and keeps each build log readable.

**D-045 · Credit-history segments**
Customer features are grouped into fixed business bands, defined once in `analytics.vw_pbi_customer_history`, with "No history" and "measure does not apply" as separate categories. Their risk view (`vw_pbi_history_segment_risk`) is separate from the v1 segment view, so v1 figures and the monthly report's top segments do not change. The what-if gets one history rule, chosen from `vw_pbi_history_threshold` (first band with lift ≥ 1.25 and ≥ 1,000 applications).
*Why:* most customers sit at 0 for these measures, so deciles would collapse (as with credit-to-goods, D-025); keeping v2 separate makes the comparison with v1 explicit and easy to roll back; choosing the rule from data keeps it explainable.

**D-046 · Feature rebuild after loads**
`python -m src.pipeline run` (and `build-analytics`) rebuilds every credit-history feature set once at the end, if at least one file loaded successfully (`[history] build_features_after_load`). A failed build does not undo or fail the load: it is logged in `ops.feature_build`, mailed as a warning (Mail B) and shown by `ai.vw_feature_build_status`; affected applications appear as "Not built" until the next successful build.
*Why:* one rebuild per run instead of per file (~45 s each); the load result is already verified and committed, so a feature problem should be visible, not destructive.

**D-047 · What-if refusal rule**
The what-if accepts `@max_prev_refusals_2y`: applications with more refused earlier applications in the last two years than the limit are rejected; applicants without earlier applications are not applicable (never rejected by this rule). It was chosen from `vw_pbi_history_threshold` (evidence `reports/_evidence/20261209_1340_*`): bands rise steadily (lift 0.89 · 1.24 · 1.49 · 1.76 for 0 · 1 · 2 · 3+), it applies to about 95% of applicants and an integer limit is easy to explain. The function `ai.fn_whatif_policy` gained the parameter, so the procedure and both Power BI grids were recreated together (sql/034).
*Why:* refusal share reaches a higher lift but is misleading for small denominators (one application, one refusal = 100%); card utilisation applies to only 28% of applicants.

**D-048 · Policy rules as manual review triggers**
Reports and skills recommend policy rules (ratio limits, refusal limit) as triggers for manual review rather than automatic rejection. The what-if returns `rejected_non_defaults` (rejected applications that did not default), so a report can state the cost of automatic rejection and the review workload from SQL.
*Why:* even the riskiest bands repay in most cases (e.g. 3+ refusals: about 86% did not default), so automatic rejection loses many good customers; how well a reviewer would separate them cannot be measured from this data, so no benefit of manual review is claimed.

**D-049 · Columnstore kept for the raw history tables**
Measured in 9.5 on 3M synthetic `bureau_balance` rows: with the clustered columnstore `raw` table, BULK INSERT took about 19 s and raw → clean about 18 s; with a heap about 10 s and 8 s, but the heap used 81 MB instead of 9 MB. The columnstore is kept, and the loader logs both phase timings.
*Why:* the credit-history snapshot is loaded once (D-034), so a heap would save roughly seven minutes once while making the raw database several times larger.

## Repository

**D-017 · Language**
Identifiers, code comments, documentation and reports are in English; reports can also be generated in Turkish (`--lang tr`).
*Why:* the repository is public. (Originally code comments were Turkish; translated before publication.)

**D-018 · Publishing**
The repository started private and is made public only after review. Raw data, `.pbix` files, Power BI data cache and secrets are never committed; a secret scan runs before every commit and push (`tools/check_secrets.py`).
*Why:* the Kaggle data may not be redistributed, and credentials must never reach Git.

**D-022 · Commit identity**
Commits use GitHub's private "noreply" e-mail address. The repository was created on the GitHub website (no GitHub CLI).
*Why:* the author's personal e-mail is not exposed in public history.
