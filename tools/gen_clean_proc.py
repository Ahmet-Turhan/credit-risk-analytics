"""Generates sql/008_usp_load_clean.sql from config/schema_application.json.
The conversion/check code for 122 columns is not hand-written; the schema file is the single source.
Usage: .venv\\Scripts\\python.exe tools\\gen_clean_proc.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "config" / "schema_application.json").read_text(encoding="utf-8"))["columns"]
YN_COLS = {"flag_own_car", "flag_own_realty"}
SPECIAL = {"sk_id_curr", "target"}          # have their own rejection rules


def conv(col: str, typ: str) -> tuple[str, str]:
    """(conversion expression, 'not empty but not convertible' condition)"""
    v = f"NULLIF(LTRIM(RTRIM(r.{col})), '')"
    f = f"TRY_CAST({v} AS FLOAT)"
    if typ.startswith("VARCHAR"):
        # empty / XNA → 'Unknown' (D-007); longer than 60 characters → error
        return (f"CASE WHEN {v} IS NULL OR r.{col} = 'XNA' THEN 'Unknown' ELSE LEFT({v}, 60) END",
                f"LEN(r.{col}) > 60")
    if col in YN_COLS:
        return (f"CASE {v} WHEN 'Y' THEN CAST(1 AS BIT) WHEN 'N' THEN CAST(0 AS BIT) END",
                f"{v} IS NOT NULL AND c.{col} IS NULL")
    if typ == "BIT":
        return (f"CASE {f} WHEN 0 THEN CAST(0 AS BIT) WHEN 1 THEN CAST(1 AS BIT) END",
                f"{v} IS NOT NULL AND c.{col} IS NULL")
    if typ in ("INT", "SMALLINT", "TINYINT"):
        if col.startswith("days_"):   # day counts may have decimals → round
            expr = f"TRY_CAST(ROUND({f}, 0) AS {typ})"
        else:                         # counts look like "1.0" → via FLOAT, must be whole numbers
            expr = f"CASE WHEN {f} = ROUND({f}, 0) THEN TRY_CAST({f} AS {typ}) END"
        return expr, f"{v} IS NOT NULL AND c.{col} IS NULL"
    if typ.startswith("DECIMAL"):     # FLOAT fallback for scientific notation (8.17e-08)
        return (f"COALESCE(TRY_CAST({v} AS {typ}), TRY_CAST({f} AS {typ}))",
                f"{v} IS NOT NULL AND c.{col} IS NULL")
    raise ValueError(f"Unknown type: {col} {typ}")


def main() -> None:
    cols = [s for s in SPEC if s["column"] not in SPECIAL]
    conv_lines, err_lines, names = [], [], [s["column"] for s in cols]
    for s in cols:
        expr, err = conv(s["column"], s["clean_type"])
        conv_lines.append(f"        {expr} AS {s['column']}")
        err_lines.append(f"        IIF({err}, '{s['column']},', '')")

    insert_cols = ",\n        ".join(names)
    select_cols = ",\n        ".join(
        "NULLIF(c.days_employed, 365243)" if n == "days_employed" else f"c.{n}" for n in names)

    sql = f"""-- 008: raw → clean conversion + row rules + quarantine (load step 5).
-- THIS FILE IS GENERATED: tools/gen_clean_proc.py (source: config/schema_application.json). Do not edit by hand.
-- Usage: EXEC clean.usp_load_application @load_id = 1, @outlier_income_limit = 1000000;
-- The caller (Python) owns the transaction; the quarantine > 5% decision is also made there.
USE [$(DbName)];
GO
CREATE OR ALTER PROCEDURE clean.usp_load_application
    @load_id              INT,
    @outlier_income_limit DECIMAL(18,2) = 1000000
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @period_start DATE, @period_end DATE;
    SELECT @period_start = period_start, @period_end = period_end FROM ops.load_file WHERE load_id = @load_id;
    IF @period_start IS NULL
        THROW 50010, N'load_id not found or its period is empty.', 1;
    IF EXISTS (SELECT 1 FROM clean.application WHERE load_id = @load_id)
       OR EXISTS (SELECT 1 FROM ops.quarantine_application WHERE load_id = @load_id)
        THROW 50011, N'This load has already been processed.', 1;

    /* 1) Type conversion: c = converted values, e = list of non-empty columns that failed to convert */
    SELECT r.raw_row_id, r.source_row_number, r.sk_id_curr AS sk_id_curr_raw,
        TRY_CAST(ROUND(TRY_CAST(NULLIF(r.sk_id_curr, '') AS FLOAT), 0) AS INT) AS sk_id_curr,
        TRY_CAST(TRY_CAST(NULLIF(r.target, '') AS FLOAT) AS TINYINT)          AS target,
        TRY_CONVERT(DATE, NULLIF(r.application_date, ''), 23)                  AS application_date,
        c.*, e.err_cols,
        CAST(NULL AS VARCHAR(50))   AS reason_code,
        CAST(NULL AS NVARCHAR(400)) AS reason_detail
    INTO #conv
    FROM raw.application AS r
    CROSS APPLY (SELECT
{",\n".join(conv_lines)}
    ) AS c
    CROSS APPLY (SELECT CONCAT(
{",\n".join(err_lines)}
    ) AS err_cols) AS e
    WHERE r.load_id = @load_id;

    /* 2) Row rules: the first matching rule is the reason */
    WITH d AS (
        SELECT reason_code, reason_detail, sk_id_curr, sk_id_curr_raw, target, application_date,
               amt_income_total, amt_credit, days_birth, err_cols,
               ROW_NUMBER() OVER (PARTITION BY sk_id_curr ORDER BY source_row_number) AS dup_no
        FROM #conv
    )
    UPDATE d SET
        reason_code = CASE
            WHEN NULLIF(sk_id_curr_raw, '') IS NULL                       THEN 'MISSING_ID'
            WHEN sk_id_curr IS NULL                                        THEN 'INVALID_ID'
            WHEN dup_no > 1                                                THEN 'DUPLICATE_IN_FILE'
            WHEN EXISTS (SELECT 1 FROM clean.application x WHERE x.sk_id_curr = d.sk_id_curr)
                                                                           THEN 'DUPLICATE_EXISTING'
            WHEN target IS NULL OR target NOT IN (0, 1)                    THEN 'INVALID_TARGET'
            WHEN application_date IS NULL
                 OR application_date NOT BETWEEN @period_start AND @period_end THEN 'INVALID_DATE'
            WHEN amt_income_total IS NULL OR amt_income_total <= 0
                 OR amt_credit IS NULL OR amt_credit <= 0                  THEN 'INVALID_AMOUNT'
            WHEN days_birth IS NULL OR -days_birth / 365.25 < 18
                 OR -days_birth / 365.25 > 100                             THEN 'INVALID_AGE'
            WHEN err_cols <> ''                                            THEN 'INVALID_TYPE'
        END,
        reason_detail = CASE WHEN err_cols <> '' THEN LEFT(N'Unconvertible: ' + err_cols, 400) END;

    /* 3) Quarantine: the raw row is stored as JSON */
    INSERT INTO ops.quarantine_application (load_id, source_row_number, sk_id_curr_raw, reason_code, reason_detail, raw_row_json)
    SELECT @load_id, q.source_row_number, LEFT(q.sk_id_curr_raw, 100), q.reason_code, q.reason_detail,
           (SELECT r.* FROM raw.application AS r WHERE r.raw_row_id = q.raw_row_id
            FOR JSON PATH, WITHOUT_ARRAY_WRAPPER)
    FROM #conv AS q
    WHERE q.reason_code IS NOT NULL;

    /* 4) Clean rows */
    INSERT INTO clean.application (
        sk_id_curr, load_id, application_date, target,
        {insert_cols},
        is_employment_unknown, is_outlier_income)
    SELECT
        c.sk_id_curr, @load_id, c.application_date, c.target,
        {select_cols},
        IIF(c.days_employed IS NULL OR c.days_employed = 365243, 1, 0),   -- 365243 = bilinmiyor/emekli
        IIF(c.amt_income_total > @outlier_income_limit, 1, 0)             -- warning only: the row is kept
    FROM #conv AS c
    WHERE c.reason_code IS NULL;

    SELECT COUNT(*)                                            AS rows_raw,
           SUM(IIF(reason_code IS NULL, 1, 0))                 AS rows_clean,
           SUM(IIF(reason_code IS NOT NULL, 1, 0))             AS rows_quarantined
    FROM #conv;
END;
GO
"""
    (ROOT / "sql" / "008_usp_load_clean.sql").write_text(sql, encoding="utf-8")
    print("sql/008_usp_load_clean.sql generated:", len(cols), "columns")


if __name__ == "__main__":
    main()
