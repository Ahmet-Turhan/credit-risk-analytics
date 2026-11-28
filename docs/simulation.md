# Simulation – monthly application flow

The Kaggle `application_train` file has **no application date**. To demonstrate a monthly pipeline, monitoring and anomaly detection, each application is assigned a simulated date. **This is a simplification and must be stated in every report.**

## Method
| Item | Value |
|---|---|
| Source | `data/source/application_train.csv` (307,511 rows, read-only) |
| Period | 2024-12 … 2026-11 (24 months) |
| Seed | 42 (`numpy.random.default_rng`) – same seed → identical files |
| New rows | **None.** No value is changed; only `application_date` is added as the first column. |
| Day of month | Random day in the assigned month **matching the real `WEEKDAY_APPR_PROCESS_START`** |
| Target | Monthly files contain `TARGET` (D-009: in reality the outcome is known months later) |
| Code | `python -m src.simulation build` → `src/simulation/build_months.py` |
| Tests | `tests/test_simulation.py` (determinism, date range, weekday, anomaly shift, reconciliation) |

**Output** (`data/pending/`): `applications_history.csv` (first 12 months, 151,442 rows) + `applications_2025_12.csv` … `applications_2026_11.csv` (12,554–15,835 rows each) + `manifest.json` (rows, period, SHA-256). Total = source rows (checked in code and test).

Month assignment: every row has equal weight for all 24 months, except the planted anomaly groups below, whose weight for one month is multiplied. This moves *which* rows land in a month; the total row count never changes.

## Planted anomalies
| Month | Group | Weight | What changes | Expected story |
|---|---|---|---|---|
| **2026-03** | Revolving loans | ×2.0 | Revolving share ≈ 16.5% (normal ≈ 9.3%) | Product-mix shift. Default rate dips slightly, because revolving loans default less (5.5% vs 8.4%) – a "good-looking" month caused by mix, not by better risk. |
| **2026-08** | `amt_credit / amt_goods_price > 1.25` (credit exceeds goods price by >25%) | ×3.0 | Share ≈ 30.5% (normal ≈ 12.7%); default rate ≈ 8.8% (normal ≈ 8.0%) | Risk concentration: more loans financed well above the goods price → default rate rises. |

**Change from the original plan (D-024):** 2026-08 was planned as a *credit-to-income* concentration. The profile showed the top credit-to-income decile defaults **less** than average (7.1% vs 8.1%), so that anomaly would not raise risk. It was replaced with credit-to-goods, which has the strongest risk gradient among the ratios (top band lift ≈ 1.58).

## Source profile findings (2026-11-28)
Full output: `reports/_evidence/*_profile/` (local only).

- 307,511 rows, 0 duplicate IDs, default rate 8.07%.
- 41 of 122 columns are > 50% empty (building features); empty is normal, not an error.
- `days_employed = 365243` in 55,374 rows (18.0%) = pensioners/unknown → NULL + flag.
- `organization_type = XNA` in the same 55,374 rows; `code_gender = XNA` in 4 rows → `Unknown`.
- Income outliers: p99.9 = 900,000 but max = 117,000,000 → `is_outlier_income`.
- **Affordability ratios are weak risk separators** (D-023): no credit-to-income or annuity-to-income decile reaches lift 1.25 (max ≈ 1.14 / 1.10). Credit-to-goods was added as a third ratio.
- Type traps for loading (Phase 3): scientific notation in `ext_source_2`, counts written as `"1.0"`, decimals in `days_registration`.

## Note for anomaly detection (Phase 4/6)
With a rolling 6-month **sample** standard deviation, pure noise already produced |z| ≈ 3 in two non-anomaly months (2025-11 revolving share, 2025-12 credit-to-goods share). Recommendation: use the **binomial** standard error `sqrt(p(1-p)/n)` for rate metrics, or a stricter threshold, to avoid false alarms.
