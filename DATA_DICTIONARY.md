# Data Dictionary – v1

Semantic layer for Power BI (`analytics.vw_pbi_*`). Every view column is listed here; `tests/test_data_dictionary.py` fails if a column is missing.
Source data: Kaggle Home Credit `application_train` + simulated `application_date` (see `docs/simulation.md`).

## 1. Metrics (single source of truth: SQL; Power BI uses `DIVIDE(SUM, SUM)`)
| Metric | Formula | Notes |
|---|---|---|
| `applications` | `COUNT(*)` of fact rows | 1 row = 1 application |
| `defaults` | `SUM(is_default)` | `TARGET = 1` in source |
| `default_rate` | `defaults / applications` | Main KPI. **Never average rates**; always ratio of sums. |
| `lift` | `segment default_rate / overall default_rate` | 1.5 = 50% riskier than average. Groups < 1,000 applications are flagged "small sample". |
| `credit_to_income` | `amt_credit / amt_income_total` | DECIMAL(10,4) |
| `annuity_to_income` | `amt_annuity / amt_income_total` | Annuity period not documented in source → stated as assumption in reports. |
| `credit_to_goods` | `amt_credit / amt_goods_price` | > 1 = loan exceeds goods price (D-023). Empty for revolving loans (no goods price). |
| `age_years` | `-days_birth / 365.25` | |
| `employment_years` | `-days_employed / 365.25` | `365243` (pensioner/unknown) → NULL + `is_employment_unknown = 1` |
| Threshold | first fixed band where `lift ≥ 1.25` | D-007 |
| Anomaly z-score | `(p_month − p_ref) / sqrt(p_ref(1−p_ref)/n_month)`, ref = previous 6 months pooled | Binomial standard error (D-026); `|z| > 2` → warning |

**Rules:** missing / `XNA` categories → `Unknown` (key 0). Gender and family status are descriptive only and never used in recommendations (D-019).

## 2. Ratio bands (`analytics.ref_ratio_band`, fixed – D-020, D-025)
| Ratio | Method | Interval |
|---|---|---|
| `credit_to_income`, `annuity_to_income` | 10 deciles (NTILE) from the history period 2024-12…2025-11, computed **once** | `[lower, upper)`; band 1 has no lower, band 10 no upper bound |
| `credit_to_goods` | Fixed business bands: ≤1.00 · 1.00–1.10 · 1.10–1.20 · 1.20–1.25 · >1.25 | Right-closed `(lower, upper]` (stored as `+0.0001` because ratios have 4 decimals) |
| all | band 0 = `Unknown` (ratio is empty) | |

## 3. Views

### analytics.vw_pbi_fact_application
Grain: one application. Relationships: every `*_key` / `*_band` → matching dimension (many-to-one, single direction).
| Column | Description |
|---|---|
| `sk_id_curr` | Application ID (source key) |
| `load_id` | Load that delivered the row (`ops.load_file`) |
| `date_key` | Simulated application date, `yyyymmdd` → `vw_pbi_dim_date` |
| `contract_type_key` | → `vw_pbi_dim_contract_type` |
| `income_type_key` | → `vw_pbi_dim_income_type` |
| `education_key` | → `vw_pbi_dim_education` |
| `family_status_key` | → `vw_pbi_dim_family_status` (descriptive only) |
| `occupation_key` | → `vw_pbi_dim_occupation` |
| `gender_key` | → `vw_pbi_dim_gender` (descriptive only) |
| `region_rating_key` | Region rating of client (1–3) → `vw_pbi_dim_region_rating` |
| `age_band_key` | → `vw_pbi_dim_age_band` |
| `credit_to_income_band` | → `vw_pbi_band_credit_to_income` |
| `annuity_to_income_band` | → `vw_pbi_band_annuity_to_income` |
| `credit_to_goods_band` | → `vw_pbi_band_credit_to_goods` |
| `is_default` | 1 = client had payment difficulties (`TARGET`) |
| `amt_income_total` | Client income |
| `amt_credit` | Credit amount |
| `amt_annuity` | Loan annuity (can be empty) |
| `amt_goods_price` | Price of goods financed (empty for revolving loans) |
| `credit_to_income` | Ratio, see §1 |
| `annuity_to_income` | Ratio, see §1 |
| `credit_to_goods` | Ratio, see §1 |
| `age_years` | Age at application, 1 decimal |
| `employment_years` | Years employed, 1 decimal; empty if unknown |
| `is_employment_unknown` | 1 = `days_employed` was 365243 or empty |
| `is_outlier_income` | 1 = income > 1,000,000 (warning flag, row kept) |
| `ext_source_1` | External score 1 (0–1, often empty) |
| `ext_source_2` | External score 2 (0–1) |
| `ext_source_3` | External score 3 (0–1, often empty) |
| `cnt_children` | Number of children |
| `flag_own_car` | 1 = owns a car |
| `flag_own_realty` | 1 = owns real estate |

### analytics.vw_pbi_dim_date
Mark as date table in Power BI. Range 2024-01-01…2027-12-31, no gaps, no Unknown row.
| Column | Description |
|---|---|
| `date_key` | `yyyymmdd` |
| `date` | Calendar date |
| `year` | Year |
| `quarter` | 1–4 |
| `month` | 1–12 |
| `month_name` | English month name |
| `year_month` | `YYYY-MM` (sort/label for monthly charts) |
| `month_start` | First day of month |

### analytics.vw_pbi_dim_contract_type
| Column | Description |
|---|---|
| `contract_type_key` | Key (0 = Unknown) |
| `contract_type` | Cash loans / Revolving loans |

### analytics.vw_pbi_dim_income_type
| Column | Description |
|---|---|
| `income_type_key` | Key (0 = Unknown) |
| `income_type` | Working, Pensioner, … |

### analytics.vw_pbi_dim_education
| Column | Description |
|---|---|
| `education_key` | Key (0 = Unknown) |
| `education` | Education level |
| `sort_order` | Logical order (Lower secondary = 1 … Academic degree = 5); use "Sort by column" |

### analytics.vw_pbi_dim_family_status
| Column | Description |
|---|---|
| `family_status_key` | Key (0 = Unknown) |
| `family_status` | Family status (descriptive only) |

### analytics.vw_pbi_dim_occupation
| Column | Description |
|---|---|
| `occupation_key` | Key (0 = Unknown; ~31% of source is empty) |
| `occupation` | Occupation type |

### analytics.vw_pbi_dim_gender
| Column | Description |
|---|---|
| `gender_key` | Key (0 = Unknown, incl. source `XNA`) |
| `gender` | `F` / `M` (descriptive only) |

### analytics.vw_pbi_dim_region_rating
| Column | Description |
|---|---|
| `region_rating_key` | 1–3 (0 = Unknown) |
| `region_rating` | Label, e.g. "Rating 1" |

### analytics.vw_pbi_dim_age_band
| Column | Description |
|---|---|
| `age_band_key` | Key (0 = Unknown) |
| `age_band` | 20-29 … 60+ (first band starts at 18, the minimum allowed age) |
| `min_age` | Inclusive lower age |
| `max_age` | Exclusive upper age (empty = no limit) |
| `sort_order` | Display order |

### analytics.vw_pbi_band_credit_to_income
| Column | Description |
|---|---|
| `credit_to_income_band` | Band number (0 = Unknown, 1–10 deciles) |
| `credit_to_income_label` | e.g. `D03 1.82–2.27` |
| `lower_bound` | Inclusive lower bound (empty for band 1) |
| `upper_bound` | Exclusive upper bound (empty for band 10) |

### analytics.vw_pbi_band_annuity_to_income
| Column | Description |
|---|---|
| `annuity_to_income_band` | Band number (0 = Unknown, 1–10 deciles) |
| `annuity_to_income_label` | e.g. `D05 0.14–0.16` |
| `lower_bound` | Inclusive lower bound |
| `upper_bound` | Exclusive upper bound |

### analytics.vw_pbi_band_credit_to_goods
| Column | Description |
|---|---|
| `credit_to_goods_band` | Band number (0 = Unknown, 1–5 fixed) |
| `credit_to_goods_label` | ≤1.00 · 1.00–1.10 · 1.10–1.20 · 1.20–1.25 · >1.25 |
| `lower_bound` | Stored lower bound (+0.0001, right-closed bands) |
| `upper_bound` | Stored upper bound (+0.0001) |

### analytics.vw_pbi_etl_run_log
One row per pipeline run (Pipeline & Data Quality page).
| Column | Description |
|---|---|
| `run_id` | Run ID |
| `load_id` | Load created by the run (empty if rejected before loading or skipped) |
| `file_name` | Input file |
| `period` | `YYYY-MM` or `history` |
| `started_at` | Start time |
| `finished_at` | End time |
| `duration_sec` | Duration in seconds |
| `status` | SUCCESS / WARNING / FAILED / SKIPPED / RUNNING |
| `failed_step` | Step that failed (file_name, file_check, clean, analytics, dq_checks, …) |
| `rows_in_file` | Data rows in file |
| `rows_raw` | Rows in raw layer for this load |
| `rows_clean` | Rows accepted into clean |
| `rows_quarantined` | Rows rejected by row rules |
| `default_rate_loaded` | Default rate of accepted rows (computed in SQL) |
| `total_credit_loaded` | Sum of `amt_credit` of accepted rows |
| `error_message` | Error / warning text |
| `triggered_by` | manual / scheduler / pytest |
| `pipeline_version` | Code version from settings |
| `load_status` | Current state of the load in `ops.load_file`: SUCCESS / ROLLED_BACK / FAILED (empty if no load) |
| `is_current` | Yes = the load's rows are still in the fact table (rolled-back loads = No; 022) |

### analytics.vw_pbi_dq_check_result
| Column | Description |
|---|---|
| `check_id` | ID |
| `run_id` | → `vw_pbi_etl_run_log` |
| `check_name` | reconciliation_raw_clean_quarantine, reconciliation_clean_fact, quarantine_rate, default_rate_zscore |
| `severity` | CRITICAL / WARNING / INFO |
| `status` | PASS / WARN / FAIL |
| `metric_value` | Measured value (difference, rate or z-score) |
| `threshold` | Threshold used |
| `detail` | Human-readable detail |
| `checked_at` | Time of check |

### analytics.vw_pbi_quarantine_summary
| Column | Description |
|---|---|
| `load_id` | Load |
| `file_name` | Input file |
| `reason_code` | MISSING_ID, INVALID_ID, DUPLICATE_IN_FILE, DUPLICATE_EXISTING, INVALID_TARGET, INVALID_DATE, INVALID_AMOUNT, INVALID_AGE, INVALID_TYPE |
| `rows_quarantined` | Rows with this reason |

### analytics.vw_pbi_anomaly_monthly
Month × metric, computed in SQL (D-026, D-029) by `analytics.usp_build_anomaly_monthly` into `analytics.anomaly_monthly`. Reference = pooled rate of the previous 6 **unflagged** months for that metric (flagged months are excluded so an anomaly does not echo into later months); empty until 6 such months exist.
| Column | Description |
|---|---|
| `month_start` | First day of month → `vw_pbi_dim_date` |
| `year_month` | `YYYY-MM` |
| `metric` | `default_rate`, `revolving_share`, `high_credit_to_goods_share` (credit_to_goods band 5, >1.25) |
| `applications` | Applications in month (n) |
| `events` | Count of the event (defaults / revolving loans / high credit-to-goods) |
| `value` | `events / applications` |
| `ref_value_6m` | Pooled rate of previous 6 months |
| `z_score` | `(value − ref) / sqrt(ref(1−ref)/n)` |
| `is_anomaly` | 1 = `|z| > 3` (DQ warning uses 2; display flag uses 3 to limit false alarms across 3 metrics × many months) |

### analytics.vw_pbi_anomaly_flags
Only flagged rows of `vw_pbi_anomaly_monthly`.
| Column | Description |
|---|---|
| `year_month` | `YYYY-MM` |
| `metric` | Metric name |
| `value` | Month value |
| `ref_value_6m` | Reference value |
| `z_score` | z-score |

### analytics.vw_pbi_segment_risk
All loaded data, one row per dimension × segment. Gender and family status excluded (D-019).
| Column | Description |
|---|---|
| `dimension` | Contract type, Income type, Education, Occupation, Region rating, Age band, Credit to income, Annuity to income, Credit to goods |
| `segment` | Segment / band label |
| `sort_order` | Logical order (band number, education order, …) |
| `applications` | Applications |
| `defaults` | Defaults |
| `default_rate` | `defaults / applications` |
| `lift` | `default_rate / overall default_rate` |
| `is_small_sample` | `Yes` = fewer than 1,000 applications (text, locale-independent) |
| `risk_rank` | Rank by default rate among segments with ≥ 1,000 applications (Unknown excluded); 1 = riskiest |
| `display_rank` | Table order: adequate samples first (default rate descending), small samples last |

### analytics.vw_pbi_ratio_threshold
One row per ratio: first fixed band where lift ≥ 1.25 with ≥ 1,000 applications (D-007).
| Column | Description |
|---|---|
| `ratio` | Credit to income / Annuity to income / Credit to goods |
| `has_threshold` | `Yes` = a band reaches lift 1.25 (text) |
| `threshold_band_no` | First band reaching it |
| `threshold_label` | Band label, or "No band reaches lift 1.25" |
| `threshold_lift` | Lift of that band |
| `max_lift` | Highest band lift for the ratio |

### analytics.vw_pbi_top_segments
Top 5 rows of `vw_pbi_segment_risk` by `risk_rank` (≥ 1,000 applications, Unknown excluded).
| Column | Description |
|---|---|
| `risk_rank` | 1 = riskiest |
| `dimension` | Dimension name |
| `segment` | Segment label |
| `applications` | Applications |
| `default_rate` | Default rate |
| `lift` | Lift vs overall |

## 4. AI layer (`ai` schema – read by `claude_reader` via `tools/query.ps1`, max 200 rows per query)
| Object | Grain / rows | Notes |
|---|---|---|
| `ai.vw_kpi_overall` | 1 row | applications, defaults, default_rate, total_credit, credit_to_income_portfolio (SUM/SUM), revolving_share, first/last month, successful_loads, last_load_at |
| `ai.vw_kpi_monthly` | 1 row per month | + high_credit_to_goods_share |
| `ai.vw_segment_risk` | dimension × segment (~70) | = `analytics.vw_pbi_segment_risk` (gender/family status excluded) |
| `ai.vw_segment_monthly` | month × dimension × segment (~570) | **filter by `year_month` / `dimension`**; contract type, income type, education, age band, credit-to-goods band; `share_of_month` for mix analysis |
| `ai.vw_ratio_bands` | ratio × band (~27) | bounds, lift, `is_threshold_band` |
| `ai.vw_product_compare` | 1 row per contract type | share, default rate, avg credit, portfolio ratios |
| `ai.vw_anomaly_monthly` | month × metric (72) | from `analytics.anomaly_monthly` (D-029), incl. `ref_months` |
| `ai.vw_etl_status` | last 200 runs | pipeline status |
| `ai.vw_dq_summary` | last 200 checks | with file and period |
| `ai.vw_history_segment_risk` | area × dimension × band (~75) | = `analytics.vw_pbi_history_segment_risk` (v2) |
| `ai.vw_history_threshold` | 1 row per history dimension (13) | = `analytics.vw_pbi_history_threshold` (v2) |
| `ai.vw_feature_build_status` | 1 row per feature set | latest build (`last_status`, `last_error`, `last_triggered_by`) and latest successful one (counts); `is_current` = `Yes` if the latest build succeeded and covers every application in the fact table |
| `ai.usp_whatif_policy` | 1 row | `@max_credit_to_income`, `@max_annuity_to_income`, `@max_credit_to_goods`, `@max_prev_refusals_2y` (v2: refused earlier applications in the last two years; applicants without earlier applications are not applicable), `@from_month`, `@to_month` → approval_rate, approved/rejected default rate, defaults_avoided, rejected_non_defaults, default_rate_improvement. Rejects rows with ratio **> limit**; rows with an empty ratio are not rejected by that rule (`rule_not_applicable`). |

### analytics.vw_pbi_whatif_grid
What-If page: one row per credit-to-goods limit (1.00 … 1.50, step 0.05), all loaded data. Same calculation as `ai.usp_whatif_policy` (`ai.fn_whatif_policy`).
| Column | Description |
|---|---|
| `max_credit_to_goods` | Limit: applications with credit-to-goods **above** it are rejected |
| `limit_label` | Limit as text (slicer) |
| `applications` | All applications |
| `defaults` | All defaults |
| `baseline_default_rate` | Default rate without the rule |
| `approved` | Applications kept |
| `approval_rate` | `approved / applications` |
| `approved_default_rate` | Default rate of kept applications |
| `rejected` | Applications rejected by the rule |
| `rejected_default_rate` | Default rate of rejected applications |
| `defaults_avoided` | Defaults among rejected applications |
| `rejected_non_defaults` | `rejected − defaults_avoided`: good customers an automatic rejection would lose (review workload if the rule is a manual review trigger, D-048) |
| `share_of_defaults_avoided` | `defaults_avoided / defaults` |
| `default_rate_improvement` | `baseline_default_rate − approved_default_rate` (percentage points) |
| `rule_not_applicable` | Applications without goods price (revolving) – never rejected by this rule |

## 5. Credit-history sources (v2 – draft)

Status: draft from the source profile of 2026-11-29 (exploratory, `python -m src.history profile`). Loaded once as a snapshot (D-034); only information dated on or before the application is used (D-035). Feature names and definitions are proposals and are finalised in the sub-phase that builds them.

### Sources

| Table | Grain | Keys | Rows | Train customers with records | Parent-key match | Notes |
|---|---|---|---|---|---|---|
| bureau | credit reported by other institutions | `sk_id_bureau` (unique), `sk_id_curr` | 1,716,428 | 85.7% | – | `days_credit_enddate` > 0 for 602,603 rows (planned end); `days_credit_update` > 0 for 17 rows (excluded, D-035); negative `amt_credit_sum_debt` occurs |
| bureau_balance | month × bureau credit | `sk_id_bureau`, `months_balance` (−96…0) | 27,299,925 | via bureau | 88.6% of rows | `status` 0–5 = DPD bucket, C = closed, X = unknown; rows without a bureau parent cannot reach a customer |
| previous_application | earlier Home Credit application | `sk_id_prev` (unique), `sk_id_curr` | 1,670,214 | 94.6% | – | 365243 placeholder in five `days_*` columns; many XNA/XAP; `rate_down_payment` uses scientific notation (9,403 rows) |
| POS_CASH_balance | month × previous POS/cash loan | `sk_id_prev`, `sk_id_curr`, `months_balance` (−96…−1) | 10,001,358 | 94.1% | 96.6% of rows | `sk_dpd`, `sk_dpd_def` days past due |
| installments_payments | instalment payment | `sk_id_prev`, `sk_id_curr` | 13,605,401 | 94.8% | 90.8% of rows | `days_entry_payment` / `amt_payment` empty for 0.02% of rows |
| credit_card_balance | month × previous credit card | `sk_id_prev`, `sk_id_curr`, `months_balance` (−96…−1) | 3,840,312 | 28.3% | 71.8% of rows | negative balances occur; credit limit can be 0 |

Rows of `application_test` customers (~15% of each table) are loaded but get no features (D-033). Child tables that carry `sk_id_curr` are aggregated by it directly, so rows without a matching `sk_id_prev` still count; bureau_balance has no `sk_id_curr` and depends on its bureau parent (D-037).

### Planned customer features (one row per `sk_id_curr`, D-037)

| Area | Feature (proposal) | Definition |
|---|---|---|
| History flags | `has_bureau`, `has_prev_application`, ... | Customer has at least one record; otherwise the "No history" category |
| Bureau | *final, see "Bureau features" below* | |
| Previous applications | *final, see "Previous-application features" below* | |
| Instalments, POS, card | *final, see "Repayment features" below* | |

Segment rates over these features follow section 1 (sums, not averages of rates; minimum group 1,000).

### Bureau features – `analytics.fact_customer_bureau` (final, 9.1b)

Built by `analytics.usp_build_customer_bureau` (sql/025, `python -m src.history features bureau`); each build is logged in `ops.feature_build`. One row per application in `analytics.fact_application` (D-034). A *usable credit* is a `bureau` row of that applicant with `days_credit_update` ≤ 0 or empty; credits updated after the application are dropped completely, including their monthly rows (D-035, D-042).

| Column | Definition | No history |
|---|---|---|
| `has_bureau` | 1 if the applicant has at least one usable credit | 0 |
| `has_bureau_balance` | 1 if those credits have at least one month with status 0–5 | 0 |
| `bureau_credit_count` | Usable credits | NULL |
| `bureau_active_count` / `bureau_closed_count` | Usable credits with `credit_active` = Active / Closed (Sold and Bad debt are in the total only) | NULL |
| `bureau_active_debt` | SUM of `amt_credit_sum_debt` over active credits; empty or negative debt counts as 0 | NULL |
| `bureau_overdue_now_count` | Credits with `credit_day_overdue` > 0 | NULL |
| `bureau_max_overdue_amt` | MAX of `amt_credit_max_overdue`; NULL if never reported | NULL |
| `bureau_worst_status` | Highest days-past-due bucket (0–5) in any month of any usable credit; NULL without monthly status | NULL |
| `bureau_months_known` | Months with status 0–5 (C and X are not counted) | NULL |
| `bureau_months_dpd` | Months with status 1–5. DPD month share of a segment = `SUM(bureau_months_dpd) / SUM(bureau_months_known)` | NULL |

`ops.feature_build` also records `excluded_future_rows` (bureau rows with `days_credit_update` > 0, all customers) and `orphan_child_rows` (bureau_balance rows without a bureau parent). The build fails (THROW, nothing changed) unless rows = applications and the credit counts add up to the usable credits.

### Previous-application features – `analytics.fact_customer_prev` (final, 9.2)

Source table loaded by the generated script sql/026 (`tools/gen_history_sql.py`, spec `config/schema_history.json`). Built by `analytics.usp_build_customer_prev` (sql/027, `python -m src.history features previous_application`), logged in `ops.feature_build`. One row per application in `analytics.fact_application`. A *usable application* is an earlier application of that applicant with `days_decision` ≤ 0 and `flag_last_appl_per_contract` = Y; superseded applications for the same contract (N) are dropped and counted as `excluded_rule_rows` (D-043).

| Column | Definition | No history |
|---|---|---|
| `has_prev_application` | 1 if the applicant has at least one usable earlier application | 0 |
| `prev_count` | Usable earlier applications | NULL |
| `prev_approved_count` / `prev_refused_count` / `prev_canceled_count` / `prev_unused_count` | By `name_contract_status` (Approved / Refused / Canceled / Unused offer). Refusal share of a segment = `SUM(prev_refused_count) / SUM(prev_count)` | NULL |
| `prev_refused_count_2y` / `prev_count_2y` | The same, limited to `days_decision` ≥ −730 (last two years) | NULL |
| `prev_days_since_last` | `−MAX(days_decision)`: days since the latest earlier decision | NULL |
| `prev_approved_credit_sum` | SUM of `amt_credit` over approved applications (empty = 0) | NULL |

### Repayment features – `analytics.fact_customer_installments`, `_pos`, `_card` (final, 9.3)

Source tables loaded by the generated scripts sql/028–030. Built by sql/031 (`python -m src.history features installments | pos | credit_card`), logged in `ops.feature_build`. Each table has one row per application in `analytics.fact_application`. These sources carry `sk_id_curr` and are aggregated by it directly; rows without a `previous_application` parent still count and are reported as `orphan_child_rows`. Rows dated after the application (`days_*` > 0, `months_balance` > 0) are dropped (D-035).

**Instalments** – payment rows are first combined per instalment (`sk_id_prev` × `num_instalment_version` × `num_instalment_number`), because one instalment can be paid in several rows (D-044).

| Column | Definition | No history |
|---|---|---|
| `has_installments` | 1 if the applicant has at least one instalment | 0 |
| `inst_count` | Instalments | NULL |
| `inst_paid_count` | Instalments with at least one payment | NULL |
| `inst_late_count` | Last payment after the due day (`days_instalment`). Late share = `SUM(inst_late_count) / SUM(inst_paid_count)` | NULL |
| `inst_underpaid_count` | Paid instalments whose payments add up to less than `amt_instalment`. Share = `/ SUM(inst_paid_count)` | NULL |
| `inst_max_days_late` | Largest delay of the last payment in days; 0 = never late | NULL |

**POS / cash loans** (monthly rows of `POS_CASH_balance`)

| Column | Definition | No history |
|---|---|---|
| `has_pos` | 1 if the applicant has at least one monthly row | 0 |
| `pos_loan_count` | Distinct loans (`sk_id_prev`) | NULL |
| `pos_months` / `pos_dpd_months` | Monthly rows / rows with `sk_dpd` > 0. DPD month share = `SUM(pos_dpd_months) / SUM(pos_months)` | NULL |
| `pos_max_dpd` | MAX of `sk_dpd` (days past due) | NULL |

**Credit cards** (monthly rows of `credit_card_balance`)

| Column | Definition | No history |
|---|---|---|
| `has_credit_card` | 1 if the applicant has at least one monthly row | 0 |
| `cc_card_count` | Distinct cards (`sk_id_prev`) | NULL |
| `cc_months` / `cc_dpd_months` | Monthly rows / rows with `sk_dpd` > 0 | NULL |
| `cc_max_dpd` | MAX of `sk_dpd` | NULL |
| `cc_balance_sum` / `cc_limit_sum` | Over months with a limit > 0: SUM of positive balances / SUM of limits. Utilisation = `SUM(cc_balance_sum) / SUM(cc_limit_sum)` | NULL |

### analytics.vw_pbi_customer_history
One row per application: the customer features of section 5 in fixed business bands (D-045). Bands are right-closed (`0-5%` = above 0 up to and including 5%). `_sort`: −1 = Not built (feature build not run after a load), 0 = No history, 1 = history exists but the measure does not apply, 2+ = ordered bands from low to high expected risk.
| Column | Description |
|---|---|
| `sk_id_curr` | Application ID (1:1 with `vw_pbi_fact_application`) |
| `is_default` | 1 = default |
| `history_source_count` | Sources with records (bureau, previous applications, instalments, POS, card): 0–5 |
| `bureau_active_band` | Active bureau credits: No history · 0 · 1 · 2 · 3-4 · 5+ |
| `bureau_active_sort` | Order of `bureau_active_band` |
| `bureau_overdue_now_band` | Bureau credit overdue now: No history · No · Yes |
| `bureau_overdue_now_sort` | Order of `bureau_overdue_now_band` |
| `bureau_worst_status_band` | Worst bureau DPD bucket: No history · No monthly status · 0 (never late) · 1 (1-30 days) · 2-5 (over 30 days) |
| `bureau_worst_status_sort` | Order of `bureau_worst_status_band` |
| `bureau_dpd_share_band` | Bureau months with DPD / known months: No history · No monthly status · 0% · 0-10% · >10% |
| `bureau_dpd_share_sort` | Order of `bureau_dpd_share_band` |
| `prev_refused_2y_band` | Refused applications in the last 2 years: No history · 0 · 1 · 2 · 3+ |
| `prev_refused_2y_sort` | Order of `prev_refused_2y_band` |
| `prev_refused_share_band` | Refused / all earlier applications: No history · 0% · 0-25% · 25-50% · >50% |
| `prev_refused_share_sort` | Order of `prev_refused_share_band` |
| `prev_recency_band` | Time since the last earlier application: No history · > 2 years · 1-2 years · 3-12 months · <= 3 months |
| `prev_recency_sort` | Order of `prev_recency_band` |
| `inst_late_share_band` | Late / paid instalments: No history · No paid instalments · 0% · 0-5% · 5-20% · >20% |
| `inst_late_share_sort` | Order of `inst_late_share_band` |
| `inst_underpaid_share_band` | Underpaid / paid instalments: No history · No paid instalments · 0% · 0-5% · >5% |
| `inst_underpaid_share_sort` | Order of `inst_underpaid_share_band` |
| `inst_max_days_late_band` | Largest delay in days: No history · No paid instalments · 0 · 1-10 · 11-30 · >30 |
| `inst_max_days_late_sort` | Order of `inst_max_days_late_band` |
| `pos_max_dpd_band` | POS / cash max days past due: No history · 0 · 1-30 · >30 |
| `pos_max_dpd_sort` | Order of `pos_max_dpd_band` |
| `cc_utilisation_band` | Card balance / limit: No history · No limit · <= 30% · 30-70% · 70-100% · >100% |
| `cc_utilisation_sort` | Order of `cc_utilisation_band` |
| `cc_max_dpd_band` | Card max days past due: No history · 0 · 1-30 · >30 |
| `cc_max_dpd_sort` | Order of `cc_max_dpd_band` |

### analytics.vw_pbi_history_segment_risk
Separate from `vw_pbi_segment_risk` (v1 figures unchanged, D-045). One row per area × dimension × band; every dimension covers every application once.
| Column | Description |
|---|---|
| `area` | Coverage, Bureau, Previous, Instalments, POS, Card |
| `dimension` | Banded feature (e.g. Late instalment share); Coverage = `history_source_count` |
| `segment` | Band label |
| `sort_order` | Band order (see `vw_pbi_customer_history`) |
| `applications` | Applications |
| `defaults` | Defaults |
| `default_rate` | `defaults / applications` |
| `lift` | `default_rate / overall default_rate` |
| `share_of_applications` | Share of all applications in this band (per dimension) |
| `is_small_sample` | `Yes` = fewer than 1,000 applications |
| `risk_rank` | Rank by default rate among bands with ≥ 1,000 applications, No history / Not built excluded; 1 = riskiest |
| `display_rank` | Table order: adequate samples first (default rate descending), small samples last |

### analytics.vw_pbi_history_threshold
One row per history dimension: the first ordered band (`sort_order` ≥ 2) with lift ≥ 1.25 and ≥ 1,000 applications (D-007). Input for the single history rule of the what-if (9.4c).
| Column | Description |
|---|---|
| `area` | Feature area |
| `dimension` | Banded feature |
| `has_threshold` | `Yes` = a band reaches lift 1.25 |
| `threshold_segment` | First band reaching it, or "No band reaches lift 1.25" |
| `threshold_lift` | Lift of that band |
| `max_lift` | Highest lift among ordered bands with ≥ 1,000 applications |
| `applications_hit` | Applications in the threshold band and above (what a rule at that band would reject) |
| `defaults_hit` | Defaults among them |

### analytics.vw_pbi_whatif_refusal_grid
What-If (v2, D-047): one row per limit on refused earlier applications in the last two years (0 … 5), all loaded data. Same calculation as `ai.usp_whatif_policy` (`ai.fn_whatif_policy`). Applications with refusals **above** the limit are rejected; applicants without earlier applications are never rejected by this rule.
| Column | Description |
|---|---|
| `max_prev_refusals_2y` | Limit (refusals allowed) |
| `limit_label` | Limit as text (slicer) |
| `applications` | All applications |
| `defaults` | All defaults |
| `baseline_default_rate` | Default rate without the rule |
| `approved` | Applications kept |
| `approval_rate` | `approved / applications` |
| `approved_default_rate` | Default rate of kept applications |
| `rejected` | Applications rejected by the rule |
| `rejected_default_rate` | Default rate of rejected applications |
| `defaults_avoided` | Defaults among rejected applications |
| `rejected_non_defaults` | `rejected − defaults_avoided`: good customers an automatic rejection would lose (review workload if the rule is a manual review trigger, D-048) |
| `share_of_defaults_avoided` | `defaults_avoided / defaults` |
| `default_rate_improvement` | `baseline_default_rate − approved_default_rate` (percentage points) |
| `rule_not_applicable` | Applications without earlier applications (or without a built feature row) |
