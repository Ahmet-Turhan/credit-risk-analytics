-- 023: Credit-history database $(RawDbName) (D-041) and the history load log in $(DbName). Re-runnable.
-- $(RawDbName) holds the six source tables (raw text + clean typed); it is reloadable from data/source and never backed up.
USE master;
GO
IF DB_ID(N'$(RawDbName)') IS NULL
    CREATE DATABASE [$(RawDbName)] COLLATE Latin1_General_100_CI_AS_SC_UTF8;
GO
IF (SELECT recovery_model_desc FROM sys.databases WHERE name = N'$(RawDbName)') <> 'SIMPLE'
    ALTER DATABASE [$(RawDbName)] SET RECOVERY SIMPLE;
GO
IF (SELECT SUSER_SNAME(owner_sid) FROM sys.databases WHERE name = N'$(RawDbName)') <> 'sa'
    ALTER AUTHORIZATION ON DATABASE::[$(RawDbName)] TO sa;
GO

USE [$(RawDbName)];
GO
IF SCHEMA_ID(N'raw') IS NULL EXEC (N'CREATE SCHEMA raw AUTHORIZATION dbo;');
IF SCHEMA_ID(N'clean') IS NULL EXEC (N'CREATE SCHEMA clean AUTHORIZATION dbo;');
IF SCHEMA_ID(N'ops') IS NULL EXEC (N'CREATE SCHEMA ops AUTHORIZATION dbo;');
GO
-- Rows whose key columns are missing or not integers (reconciliation: raw = clean + quarantine)
IF OBJECT_ID(N'ops.quarantine_history', N'U') IS NULL
CREATE TABLE ops.quarantine_history (
    quarantine_id BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_quarantine_history PRIMARY KEY,
    table_name    VARCHAR(50)    NOT NULL,
    key_raw       VARCHAR(200)   NULL,
    reason_code   VARCHAR(50)    NOT NULL,
    raw_row_json  NVARCHAR(MAX)  NULL,
    created_at    DATETIME2(0)   NOT NULL CONSTRAINT df_quarantine_history_created_at DEFAULT SYSDATETIME()
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_quarantine_history_table')
CREATE INDEX ix_quarantine_history_table ON ops.quarantine_history (table_name);
GO

-- Replaces the contents of raw.<table> with a CSV file in one transaction (D-036).
-- The file must be readable by the SQL Server service account. Returns rows_raw.
CREATE OR ALTER PROCEDURE raw.usp_bulk_insert
    @table          SYSNAME,
    @path           NVARCHAR(400),
    @row_terminator VARCHAR(10) = '0x0a'
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF OBJECT_ID(N'raw.' + QUOTENAME(@table), N'U') IS NULL
        THROW 50001, 'usp_bulk_insert: unknown raw table.', 1;
    IF @path LIKE N'%''%' OR @path NOT LIKE N'%.csv'
        THROW 50002, 'usp_bulk_insert: invalid file path.', 1;
    IF @row_terminator NOT IN ('0x0a', '0x0d0a')
        THROW 50003, 'usp_bulk_insert: invalid row terminator.', 1;

    DECLARE @target NVARCHAR(300) = N'raw.' + QUOTENAME(@table);
    DECLARE @sql NVARCHAR(MAX) =
        N'TRUNCATE TABLE ' + @target + N';' +
        N' BULK INSERT ' + @target + N' FROM N''' + @path + N''' WITH (FORMAT = ''CSV'', FIRSTROW = 2,' +
        N' FIELDTERMINATOR = '','', FIELDQUOTE = ''"'', ROWTERMINATOR = ''' + @row_terminator + N''',' +
        N' CODEPAGE = ''65001'', TABLOCK, MAXERRORS = 0, BATCHSIZE = 1048576);';   -- any bad row fails the file

    BEGIN TRANSACTION;
    EXEC sys.sp_executesql @sql;
    COMMIT;

    DECLARE @n BIGINT;
    SET @sql = N'SELECT @n = COUNT_BIG(*) FROM ' + @target + N';';
    EXEC sys.sp_executesql @sql, N'@n BIGINT OUTPUT', @n = @n OUTPUT;
    SELECT @n AS rows_raw;
END;
GO

-- Load log in the analysis database (backed up, unlike the raw database)
USE [$(DbName)];
GO
IF OBJECT_ID(N'ops.history_load', N'U') IS NULL
CREATE TABLE ops.history_load (
    history_load_id     INT IDENTITY(1,1) NOT NULL CONSTRAINT pk_history_load PRIMARY KEY,
    table_name          VARCHAR(50)    NOT NULL,
    file_name           VARCHAR(260)   NOT NULL,
    file_hash           CHAR(64)       NULL,
    file_bytes          BIGINT         NULL,
    started_at          DATETIME2(0)   NOT NULL CONSTRAINT df_history_load_started_at DEFAULT SYSDATETIME(),
    finished_at         DATETIME2(0)   NULL,
    status              VARCHAR(10)    NOT NULL CONSTRAINT df_history_load_status DEFAULT 'RUNNING',
    rows_file           BIGINT         NULL,
    rows_raw            BIGINT         NULL,
    rows_clean          BIGINT         NULL,
    rows_quarantined    BIGINT         NULL,
    conversion_failures BIGINT         NULL,       -- non-empty raw values that could not be typed
    error_message       NVARCHAR(2000) NULL,
    triggered_by        VARCHAR(50)    NULL,
    pipeline_version    VARCHAR(20)    NULL,
    CONSTRAINT ck_history_load_status CHECK (status IN ('RUNNING', 'SUCCESS', 'FAILED'))
);
GO
SELECT DB_ID(N'$(RawDbName)') AS raw_db_id, OBJECT_ID(N'ops.history_load') AS history_load_id;
GO
