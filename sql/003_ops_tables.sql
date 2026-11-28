-- 003: İzleme (ops) tabloları. Tekrar çalıştırılabilir.
USE CreditRiskDW;
GO

-- Script sürümleri: tools/run_sql.ps1 yazar
IF OBJECT_ID(N'ops.schema_version', N'U') IS NULL
CREATE TABLE ops.schema_version (
    script_name VARCHAR(100) NOT NULL CONSTRAINT pk_schema_version PRIMARY KEY,
    checksum    CHAR(64)     NOT NULL,                       -- SHA-256 (dosya içeriği)
    applied_at  DATETIME2(0) NOT NULL CONSTRAINT df_schema_version_applied_at DEFAULT SYSDATETIME(),
    applied_by  SYSNAME      NOT NULL CONSTRAINT df_schema_version_applied_by DEFAULT SUSER_SNAME()
);
GO

-- Her yüklenen dosya = 1 satır (load_id tüm katmanlarda iz sürer)
IF OBJECT_ID(N'ops.load_file', N'U') IS NULL
CREATE TABLE ops.load_file (
    load_id      INT IDENTITY(1,1) NOT NULL CONSTRAINT pk_load_file PRIMARY KEY,
    file_name    VARCHAR(260) NOT NULL,
    period_start DATE         NULL,
    period_end   DATE         NULL,
    file_hash    CHAR(64)     NOT NULL,
    row_count    INT          NULL,
    status       VARCHAR(20)  NOT NULL CONSTRAINT df_load_file_status DEFAULT 'LOADING',
    loaded_at    DATETIME2(0) NOT NULL CONSTRAINT df_load_file_loaded_at DEFAULT SYSDATETIME(),
    CONSTRAINT ck_load_file_status CHECK (status IN ('LOADING', 'SUCCESS', 'FAILED', 'ROLLED_BACK')),
    CONSTRAINT ck_load_file_period CHECK (period_end IS NULL OR period_end >= period_start)
);
GO
-- Aynı içerik (hash) yalnızca bir kez başarılı yüklenebilir (D-011)
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ux_load_file_hash_success')
CREATE UNIQUE INDEX ux_load_file_hash_success ON ops.load_file (file_hash) WHERE status = 'SUCCESS';
GO

-- Pipeline çalıştırma kaydı (reddedilen dosyada load_id boş kalır)
IF OBJECT_ID(N'ops.etl_run_log', N'U') IS NULL
CREATE TABLE ops.etl_run_log (
    run_id              INT IDENTITY(1,1) NOT NULL CONSTRAINT pk_etl_run_log PRIMARY KEY,
    load_id             INT           NULL CONSTRAINT fk_etl_run_log_load REFERENCES ops.load_file (load_id),
    file_name           VARCHAR(260)  NOT NULL,
    file_hash           CHAR(64)      NULL,
    period              CHAR(7)       NULL,          -- 'YYYY-MM' veya 'history'
    started_at          DATETIME2(0)  NOT NULL CONSTRAINT df_etl_run_log_started_at DEFAULT SYSDATETIME(),
    finished_at         DATETIME2(0)  NULL,
    status              VARCHAR(10)   NOT NULL CONSTRAINT df_etl_run_log_status DEFAULT 'RUNNING',
    failed_step         VARCHAR(50)   NULL,
    rows_in_file        INT           NULL,
    rows_raw            INT           NULL,
    rows_clean          INT           NULL,
    rows_quarantined    INT           NULL,
    default_rate_loaded DECIMAL(9,6)  NULL,
    total_credit_loaded DECIMAL(18,2) NULL,
    error_message       NVARCHAR(2000) NULL,
    triggered_by        VARCHAR(50)   NULL,          -- manual / scheduler
    pipeline_version    VARCHAR(20)   NULL,
    CONSTRAINT ck_etl_run_log_status CHECK (status IN ('RUNNING', 'SUCCESS', 'WARNING', 'FAILED', 'SKIPPED'))
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_etl_run_log_load_id')
CREATE INDEX ix_etl_run_log_load_id ON ops.etl_run_log (load_id);
GO

-- Reddedilen satırlar (satır, ham hali ve sebebiyle saklanır)
IF OBJECT_ID(N'ops.quarantine_application', N'U') IS NULL
CREATE TABLE ops.quarantine_application (
    quarantine_id     BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT pk_quarantine_application PRIMARY KEY,
    load_id           INT           NOT NULL CONSTRAINT fk_quarantine_load REFERENCES ops.load_file (load_id),
    source_row_number INT           NOT NULL,
    sk_id_curr_raw    VARCHAR(100)  NULL,
    reason_code       VARCHAR(50)   NOT NULL,
    reason_detail     NVARCHAR(400) NULL,
    raw_row_json      NVARCHAR(MAX) NULL,
    created_at        DATETIME2(0)  NOT NULL CONSTRAINT df_quarantine_created_at DEFAULT SYSDATETIME()
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_quarantine_application_load_id')
CREATE INDEX ix_quarantine_application_load_id ON ops.quarantine_application (load_id);
GO

-- Veri kalitesi kontrol sonuçları
IF OBJECT_ID(N'ops.dq_check_result', N'U') IS NULL
CREATE TABLE ops.dq_check_result (
    check_id     INT IDENTITY(1,1) NOT NULL CONSTRAINT pk_dq_check_result PRIMARY KEY,
    run_id       INT           NOT NULL CONSTRAINT fk_dq_check_run REFERENCES ops.etl_run_log (run_id),
    check_name   VARCHAR(100)  NOT NULL,
    severity     VARCHAR(10)   NOT NULL,             -- CRITICAL / WARNING / INFO
    status       VARCHAR(4)    NOT NULL,
    metric_value DECIMAL(18,6) NULL,
    threshold    DECIMAL(18,6) NULL,
    detail       NVARCHAR(400) NULL,
    checked_at   DATETIME2(0)  NOT NULL CONSTRAINT df_dq_check_checked_at DEFAULT SYSDATETIME(),
    CONSTRAINT ck_dq_check_status   CHECK (status IN ('PASS', 'WARN', 'FAIL')),
    CONSTRAINT ck_dq_check_severity CHECK (severity IN ('CRITICAL', 'WARNING', 'INFO'))
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_dq_check_result_run_id')
CREATE INDEX ix_dq_check_result_run_id ON ops.dq_check_result (run_id);
GO
