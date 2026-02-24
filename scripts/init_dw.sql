-- ============================================================
-- Retail Data Warehouse Schema
-- ============================================================

-- ─── Raw / Landing Zone ─────────────────────────────────────
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS marts;
CREATE SCHEMA IF NOT EXISTS audit;

-- Audit log for every pipeline run
CREATE TABLE IF NOT EXISTS audit.pipeline_runs (
    id              SERIAL PRIMARY KEY,
    dag_id          VARCHAR(250)  NOT NULL,
    run_id          VARCHAR(250)  NOT NULL,
    start_time      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    end_time        TIMESTAMPTZ,
    status          VARCHAR(50)   NOT NULL DEFAULT 'running',
    rows_extracted  INTEGER,
    rows_loaded     INTEGER,
    error_message   TEXT,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

-- Raw sales events from API
CREATE TABLE IF NOT EXISTS raw.sales_events (
    id              SERIAL PRIMARY KEY,
    source_id       VARCHAR(100)  NOT NULL,
    event_date      DATE          NOT NULL,
    store_id        VARCHAR(50)   NOT NULL,
    product_id      VARCHAR(50)   NOT NULL,
    category        VARCHAR(100),
    quantity        INTEGER       NOT NULL,
    unit_price      NUMERIC(12,2) NOT NULL,
    discount_pct    NUMERIC(5,2)  DEFAULT 0,
    customer_id     VARCHAR(100),
    region          VARCHAR(100),
    raw_payload     JSONB,
    ingested_at     TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    pipeline_run_id INTEGER REFERENCES audit.pipeline_runs(id)
);

CREATE INDEX IF NOT EXISTS idx_sales_events_date    ON raw.sales_events(event_date);
CREATE INDEX IF NOT EXISTS idx_sales_events_store   ON raw.sales_events(store_id);
CREATE INDEX IF NOT EXISTS idx_sales_events_product ON raw.sales_events(product_id);
-- Prevent duplicate ingestion
CREATE UNIQUE INDEX IF NOT EXISTS idx_sales_events_source_id ON raw.sales_events(source_id, event_date);

-- ─── Staging ─────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS staging.sales_cleaned (
    id              SERIAL PRIMARY KEY,
    source_id       VARCHAR(100)  NOT NULL,
    event_date      DATE          NOT NULL,
    store_id        VARCHAR(50)   NOT NULL,
    product_id      VARCHAR(50)   NOT NULL,
    category        VARCHAR(100),
    quantity        INTEGER       NOT NULL,
    unit_price      NUMERIC(12,2) NOT NULL,
    discount_pct    NUMERIC(5,2)  NOT NULL DEFAULT 0,
    gross_revenue   NUMERIC(14,2) NOT NULL,
    net_revenue     NUMERIC(14,2) NOT NULL,
    customer_id     VARCHAR(100),
    region          VARCHAR(100),
    processed_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

-- ─── Marts ───────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS marts.daily_sales_summary (
    id              SERIAL PRIMARY KEY,
    report_date     DATE          NOT NULL,
    store_id        VARCHAR(50)   NOT NULL,
    category        VARCHAR(100),
    region          VARCHAR(100),
    total_orders    INTEGER       NOT NULL DEFAULT 0,
    total_quantity  INTEGER       NOT NULL DEFAULT 0,
    gross_revenue   NUMERIC(14,2) NOT NULL DEFAULT 0,
    net_revenue     NUMERIC(14,2) NOT NULL DEFAULT 0,
    avg_order_value NUMERIC(14,2),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    UNIQUE (report_date, store_id, category, region)
);

CREATE TABLE IF NOT EXISTS marts.product_performance (
    id              SERIAL PRIMARY KEY,
    report_date     DATE          NOT NULL,
    product_id      VARCHAR(50)   NOT NULL,
    category        VARCHAR(100),
    total_units_sold INTEGER      NOT NULL DEFAULT 0,
    gross_revenue   NUMERIC(14,2) NOT NULL DEFAULT 0,
    net_revenue     NUMERIC(14,2) NOT NULL DEFAULT 0,
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    UNIQUE (report_date, product_id)
);
