# Architecture

## Data flow

```mermaid
flowchart LR
    subgraph Source
        K[(Kaggle<br/>application_train.csv)]
        H[(Kaggle<br/>6 credit-history CSVs<br/>~58M rows)]
    end
    subgraph RawDB["SQL Server · CreditRiskDW_raw (not backed up)"]
        HR[raw text → clean typed<br/>BULK INSERT · columnstore]
    end
    subgraph Simulation["Simulation (Python)"]
        S[src.simulation build<br/>24 monthly files<br/>seed 42 + planted anomalies]
    end
    subgraph Pipeline["Load pipeline (Python)"]
        P[src.pipeline run<br/>hash · schema · row rules<br/>one transaction per file]
    end
    subgraph SQL["SQL Server · CreditRiskDW"]
        R[raw<br/>exact copy] --> C[clean<br/>typed + quarantine]
        C --> A[analytics<br/>fact + dims + bands<br/>anomaly_monthly]
        F[analytics.fact_customer_*<br/>1 row per application]
        A --> V1[analytics.vw_pbi_*]
        F --> V1
        F --> V2
        A --> V2[ai.* views<br/>what-if procedure]
        O[ops<br/>run log · DQ checks]
    end
    subgraph Outputs
        PBI[Power BI<br/>9 pages · PBIP]
        X[Excel snapshot]
        AI[Claude<br/>facts.json → narrative<br/>pptx · docx · pdf]
        M[Mail<br/>alerts · weekly summary<br/>Gmail draft]
    end

    K --> S --> P --> R
    H -- src.history load --> HR -- src.history features --> F
    P -. logs .-> O
    V1 --> PBI
    V2 --> X
    V2 --> AI --> M
    O --> M
```

## Layers

| Layer | Purpose | Rule |
|---|---|---|
| `raw` | Exact copy of each file, tagged with `load_id` | INSERT only |
| `clean` | Typed columns; rows that break a rule go to `ops.quarantine_application` with a reason | > 5% quarantined → whole file rolled back |
| `analytics` | Star schema: `fact_application`, dimensions, fixed ratio bands, monthly anomaly table | All business calculations live here |
| `ai` | Read-only views and the what-if procedure for Claude and Excel | Only schema the `claude_reader` login can read |
| `ops` | Run log, file registry, data-quality results, history loads and feature builds | Every load is traceable and reversible |
| `CreditRiskDW_raw` (v2) | Six credit-history tables as text (`raw`) and typed (`clean`) copies | Reloadable from the CSV files, never backed up; only the feature build reads it (D-041) |
| `analytics.fact_customer_*` (v2) | Customer features per source, one row per application; "No history" kept separate | Rebuilt after each pipeline run; only information dated before the application (D-035, D-046) |

## Zero-hallucination reporting

```mermaid
flowchart LR
    V[ai.* views] -->|collect| F[facts.json<br/>id · value · display · source view · query · run_id]
    F --> N[narrative.json<br/>sentences with {fact_id} placeholders]
    N -->|lint: no hand-written numbers| B[build pptx / docx / xlsx]
    F --> B
    B -->|verify_numbers| OUT[Report files]
```

- Every number in a report is looked up from `facts.json`; the narrative only contains placeholders.
- `lint` rejects any number typed into the narrative (except method constants such as the 1.25 threshold).
- `verify_numbers` re-reads the finished files (text, tables and chart labels) and fails the build if any number does not match a fact.

## Automation

| Task | Schedule | What it does |
|---|---|---|
| `CRA_MonthlyLoad` | 1st of month 08:00 | Next monthly file → inbox → load pipeline; alert mail on FAILED / WARNING / quarantine |
| `CRA_MonthlyAIReview` | 1st of month 10:00 | Only if there is a new load: headless Claude runs `/monthly-review` with a narrow tool allowlist and creates a Gmail **draft** |
| `CRA_WeeklySummary` | Monday 09:00 | Fixed-template summary (no LLM): Excel + PDF attached, sent by Python SMTP |

Mail recipients are restricted to a local allowlist in code; secrets live only in Windows Credential Manager.
