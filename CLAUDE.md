# Credit Risk Analytics – Instructions for Claude Code

AI-assisted credit risk analysis on the Home Credit dataset: Python → SQL Server (raw → clean → analytics / ai) → Power BI + Excel → Claude (commentary, anomalies, what-if → pptx / docx / xlsx → Gmail draft).
Design decisions: [docs/DECISIONS.md](docs/DECISIONS.md) · architecture: [docs/architecture.md](docs/architecture.md) · metrics: [DATA_DICTIONARY.md](DATA_DICTIONARY.md).

## Actions that require explicit approval
- Installing packages (any new package is also pinned in `requirements.txt`).
- Deleting files or data, changing many files at once, or changing the database schema or data.
- Sending real e-mail, publishing anything (pushing, making the repository public), or any change to security settings.
- A request that would break the rules below is flagged and confirmed before it is carried out.

## Environment
- SQL Server: default instance on `localhost` (SQL Server 2025 Developer). Other local instances are not used.
- Database `CreditRiskDW` (`Latin1_General_100_CI_AS_SC_UTF8`, SIMPLE recovery). The server collation differs, so temporary tables use `COLLATE DATABASE_DEFAULT`.
- Python: only `.venv\Scripts\python.exe`.
- Tests run against `CreditRiskDW_test` (forced in `tests/conftest.py`).

## Layers and single source of truth
- `raw` (exact copy, INSERT only) → `clean` (typed) → `analytics` (fact / dimensions) → `ai` (views for Claude and Excel) · `ops` (monitoring).
- Calculations live in SQL. Power BI computes rates as `DIVIDE(SUM, SUM)`, never as an average of rates. Excel is a formula-free snapshot. Python does not compute business metrics.
- Ratio bands are fixed in `analytics.ref_ratio_band` (first 12 months) and are not recomputed.
- Secondary tables are first aggregated with `GROUP BY sk_id_curr` before joining; row counts are checked after every join.

## Least privilege for SQL
- Analysis queries: only `tools/query.ps1` (login `claude_reader`, schema `ai` only, max 200 rows). Raw and clean tables are never pulled into the conversation.
- Changes: only numbered scripts `sql/NNN_*.sql` run by `tools/run_sql.ps1`, after approval. The runner backs up the database before scripts that delete or alter data.
- Scripts are re-runnable (`IF NOT EXISTS`, `CREATE OR ALTER`).

## Naming
- snake_case, lower case, English. Prefixes: `fact_`, `dim_`, `ref_`, `vw_`, `usp_`. Scripts: `NNN_description.sql`.
- Code comments and documentation are in English.

## Zero hallucination
- Every number in a report or presentation comes from `facts.json`; the narrative uses `{fact_id}` placeholders and contains no typed numbers.
- `lint` and `verify_numbers` must pass before any output is produced. Every slide and page cites source view · period · run_id.
- Ad-hoc analysis queries are saved under `reports/_evidence/`. Interpretations that are not proven are labelled as hypotheses.

## Analysis rules
- Metric definitions: `DATA_DICTIONARY.md`. Minimum group size 1,000 applications.
- Gender and family status are descriptive only and never used in recommendations.
- Reports state that application dates are simulated and that anomalies were planted (`docs/simulation.md`).

## Mail
- Recipients only from `config/mail_allowlist.local.txt` (git-ignored); the code rejects any other address.
- Gmail connector: drafts are allowed; every send needs explicit approval. Python mail (Mail B): alerts and fixed-template reports only.

## Secrets and licensing
- Secrets live only in Windows Credential Manager (`tools/set_secret.ps1`); never in code, `.env`, config files, logs or the conversation.
- `data/`, `reports/`, `logs/`, `backups/`, `*.pbix` and the Power BI data cache are never committed. `tools/check_secrets.py` runs as a pre-commit and pre-push hook.
- The Kaggle data may not be redistributed; the README links to the download page.

## Outputs
- Reports in English (`--lang tr` for Turkish), theme `templates/theme.json` (Navy & Amber).
- Commit messages in English.
