import os
import psycopg2


DB_CONFIG = {
    "host": os.environ.get("PGHOST", "localhost"),
    "port": int(os.environ.get("PGPORT", "5432")),
    "dbname": os.environ.get("PGDATABASE", "crm_project"),
    "user": os.environ.get("PGUSER", "postgres"),
    "password": os.environ.get("PGPASSWORD", "password"),
}

DDL_SQL = """
-- ============================================================================
-- 1. SCHEMAS
-- ============================================================================
CREATE SCHEMA IF NOT EXISTS bronze;
CREATE SCHEMA IF NOT EXISTS silver;
CREATE SCHEMA IF NOT EXISTS gold;

-- ============================================================================
-- 2. BRONZE LAYER (Raw / Near-Source Ingestion)
-- ============================================================================
CREATE TABLE IF NOT EXISTS bronze.branches (
    branch_id VARCHAR(20) PRIMARY KEY,
    branch_code VARCHAR(20) NOT NULL UNIQUE,
    branch_name VARCHAR(120) NOT NULL,
    city VARCHAR(80),
    province VARCHAR(80),
    region VARCHAR(40),
    postal_code VARCHAR(10),
    address_line TEXT,
    phone_number VARCHAR(30),
    branch_status VARCHAR(20) DEFAULT 'ACTIVE',
    opened_date DATE,
    source_system VARCHAR(50) NOT NULL DEFAULT 'MANUAL_SEED_ID',
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS bronze.sales_reps (
    rep_id VARCHAR(30) PRIMARY KEY,
    branch_id VARCHAR(20),
    full_name VARCHAR(120),
    email VARCHAR(120),
    role_title VARCHAR(80),
    hire_date DATE,
    status VARCHAR(20),
    source_system VARCHAR(50) NOT NULL DEFAULT 'CRM_EXPORT',
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS bronze.clients (
    client_id VARCHAR(30) PRIMARY KEY,
    branch_id VARCHAR(20),
    rep_id VARCHAR(30),
    full_name VARCHAR(150),
    email VARCHAR(150),
    phone VARCHAR(40),
    birth_date DATE,
    gender VARCHAR(20),
    city VARCHAR(80),
    province VARCHAR(80),
    kyc_status VARCHAR(30),
    risk_profile VARCHAR(30),
    segment VARCHAR(40),
    created_at_raw VARCHAR(50),
    source_system VARCHAR(50) NOT NULL DEFAULT 'CRM_CSV',
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS bronze.securities (
    ticker VARCHAR(25) PRIMARY KEY,
    exchange_code VARCHAR(20),
    company_name VARCHAR(180),
    sector VARCHAR(80),
    industry VARCHAR(100),
    currency_code VARCHAR(10),
    is_active VARCHAR(10),
    source_system VARCHAR(50) NOT NULL DEFAULT 'MARKET_FEED',
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS bronze.stock_trades (
    trade_id VARCHAR(40) PRIMARY KEY,
    client_id VARCHAR(30),
    rep_id VARCHAR(30),
    branch_id VARCHAR(20),
    ticker VARCHAR(25),
    side VARCHAR(10),
    order_type VARCHAR(20),
    quantity NUMERIC(18, 4),
    price NUMERIC(18, 4),
    fee_amount NUMERIC(18, 4),
    tax_amount NUMERIC(18, 4),
    currency_code VARCHAR(10),
    trade_timestamp_raw VARCHAR(50),
    source_system VARCHAR(50) NOT NULL DEFAULT 'OMS_LOG',
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS bronze.advisory_interactions (
    interaction_id VARCHAR(40) PRIMARY KEY,
    client_id VARCHAR(30),
    rep_id VARCHAR(30),
    channel VARCHAR(30),
    topic VARCHAR(100),
    outcome VARCHAR(60),
    notes TEXT,
    interaction_ts_raw VARCHAR(50),
    source_system VARCHAR(50) NOT NULL DEFAULT 'CRM_ACTIVITY',
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 3. SILVER LAYER (Conformed, Typed & Deduplicated Entities)
-- ============================================================================
CREATE TABLE IF NOT EXISTS silver.dim_branches (
    branch_id VARCHAR(20) PRIMARY KEY,
    branch_code VARCHAR(20) NOT NULL UNIQUE,
    branch_name VARCHAR(120) NOT NULL,
    city VARCHAR(80) NOT NULL,
    province VARCHAR(80) NOT NULL,
    region VARCHAR(40) NOT NULL,
    postal_code VARCHAR(10),
    address_line TEXT,
    phone_number VARCHAR(30),
    branch_status VARCHAR(20) NOT NULL,
    opened_date DATE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS silver.dim_sales_reps (
    rep_id VARCHAR(30) PRIMARY KEY,
    branch_id VARCHAR(20) REFERENCES silver.dim_branches(branch_id),
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(120),
    role_title VARCHAR(80),
    hire_date DATE,
    status VARCHAR(20) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS silver.dim_clients (
    client_id VARCHAR(30) PRIMARY KEY,
    branch_id VARCHAR(20) REFERENCES silver.dim_branches(branch_id),
    rep_id VARCHAR(30) REFERENCES silver.dim_sales_reps(rep_id),
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(150),
    phone VARCHAR(40),
    birth_date DATE,
    gender VARCHAR(20),
    city VARCHAR(80),
    province VARCHAR(80),
    kyc_status VARCHAR(30) NOT NULL,
    risk_profile VARCHAR(30) NOT NULL,
    segment VARCHAR(40) NOT NULL,
    onboarded_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS silver.dim_securities (
    ticker VARCHAR(25) PRIMARY KEY,
    exchange_code VARCHAR(20) NOT NULL,
    company_name VARCHAR(180) NOT NULL,
    sector VARCHAR(80),
    industry VARCHAR(100),
    currency_code VARCHAR(10) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS silver.fact_stock_trades (
    trade_id VARCHAR(40) PRIMARY KEY,
    client_id VARCHAR(30) NOT NULL REFERENCES silver.dim_clients(client_id),
    rep_id VARCHAR(30) REFERENCES silver.dim_sales_reps(rep_id),
    branch_id VARCHAR(20) REFERENCES silver.dim_branches(branch_id),
    ticker VARCHAR(25) NOT NULL REFERENCES silver.dim_securities(ticker),
    side VARCHAR(10) NOT NULL CHECK (side IN ('BUY', 'SELL')),
    order_type VARCHAR(20) NOT NULL,
    quantity NUMERIC(18, 4) NOT NULL CHECK (quantity > 0),
    price NUMERIC(18, 4) NOT NULL CHECK (price >= 0),
    gross_value NUMERIC(18, 4) NOT NULL,
    fee_amount NUMERIC(18, 4) NOT NULL DEFAULT 0,
    tax_amount NUMERIC(18, 4) NOT NULL DEFAULT 0,
    net_cash_impact NUMERIC(18, 4) NOT NULL,
    currency_code VARCHAR(10) NOT NULL,
    trade_ts TIMESTAMPTZ NOT NULL,
    trade_date DATE NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_silver_trades_date ON silver.fact_stock_trades(trade_date);
CREATE INDEX IF NOT EXISTS idx_silver_trades_client ON silver.fact_stock_trades(client_id);
CREATE INDEX IF NOT EXISTS idx_silver_trades_ticker ON silver.fact_stock_trades(ticker);

CREATE TABLE IF NOT EXISTS silver.fact_advisory_interactions (
    interaction_id VARCHAR(40) PRIMARY KEY,
    client_id VARCHAR(30) NOT NULL REFERENCES silver.dim_clients(client_id),
    rep_id VARCHAR(30) REFERENCES silver.dim_sales_reps(rep_id),
    channel VARCHAR(30) NOT NULL,
    topic VARCHAR(100) NOT NULL,
    outcome VARCHAR(60),
    notes TEXT,
    interaction_ts TIMESTAMPTZ NOT NULL,
    interaction_date DATE NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 4. GOLD LAYER (Star Schema for BI & Wealth Advisory Analytics)
-- ============================================================================
CREATE TABLE IF NOT EXISTS gold.dim_date (
    date_key INT PRIMARY KEY,
    full_date DATE NOT NULL UNIQUE,
    day_of_month INT NOT NULL,
    day_name VARCHAR(15) NOT NULL,
    day_of_week INT NOT NULL,
    week_of_year INT NOT NULL,
    month_num INT NOT NULL,
    month_name VARCHAR(15) NOT NULL,
    quarter_num INT NOT NULL,
    year_num INT NOT NULL,
    is_weekend BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS gold.dim_branch (
    branch_key SERIAL PRIMARY KEY,
    branch_id VARCHAR(20) NOT NULL UNIQUE,
    branch_code VARCHAR(20) NOT NULL UNIQUE,
    branch_name VARCHAR(120) NOT NULL,
    city VARCHAR(80) NOT NULL,
    province VARCHAR(80) NOT NULL,
    region VARCHAR(40) NOT NULL,
    branch_status VARCHAR(20) NOT NULL,
    opened_date DATE
);

CREATE TABLE IF NOT EXISTS gold.dim_sales_rep (
    rep_key SERIAL PRIMARY KEY,
    rep_id VARCHAR(30) NOT NULL UNIQUE,
    branch_id VARCHAR(20),
    full_name VARCHAR(120) NOT NULL,
    role_title VARCHAR(80),
    hire_date DATE,
    status VARCHAR(20) NOT NULL
);

CREATE TABLE IF NOT EXISTS gold.dim_client (
    client_key SERIAL PRIMARY KEY,
    client_id VARCHAR(30) NOT NULL UNIQUE,
    full_name VARCHAR(150) NOT NULL,
    gender VARCHAR(20),
    city VARCHAR(80),
    province VARCHAR(80),
    kyc_status VARCHAR(30) NOT NULL,
    risk_profile VARCHAR(30) NOT NULL,
    segment VARCHAR(40) NOT NULL,
    onboarded_date DATE
);

CREATE TABLE IF NOT EXISTS gold.dim_security (
    security_key SERIAL PRIMARY KEY,
    ticker VARCHAR(25) NOT NULL UNIQUE,
    exchange_code VARCHAR(20) NOT NULL,
    company_name VARCHAR(180) NOT NULL,
    sector VARCHAR(80),
    industry VARCHAR(100),
    currency_code VARCHAR(10) NOT NULL
);

CREATE TABLE IF NOT EXISTS gold.fact_trades (
    trade_fact_key BIGSERIAL PRIMARY KEY,
    trade_id VARCHAR(40) NOT NULL UNIQUE,
    date_key INT NOT NULL REFERENCES gold.dim_date(date_key),
    branch_key INT REFERENCES gold.dim_branch(branch_key),
    rep_key INT REFERENCES gold.dim_sales_rep(rep_key),
    client_key INT NOT NULL REFERENCES gold.dim_client(client_key),
    security_key INT NOT NULL REFERENCES gold.dim_security(security_key),
    side VARCHAR(10) NOT NULL,
    order_type VARCHAR(20) NOT NULL,
    quantity NUMERIC(18, 4) NOT NULL,
    price NUMERIC(18, 4) NOT NULL,
    gross_value NUMERIC(18, 4) NOT NULL,
    fee_amount NUMERIC(18, 4) NOT NULL,
    tax_amount NUMERIC(18, 4) NOT NULL,
    net_cash_impact NUMERIC(18, 4) NOT NULL,
    currency_code VARCHAR(10) NOT NULL,
    trade_ts TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS gold.fact_advisory_activity (
    advisory_fact_key BIGSERIAL PRIMARY KEY,
    interaction_id VARCHAR(40) NOT NULL UNIQUE,
    date_key INT NOT NULL REFERENCES gold.dim_date(date_key),
    branch_key INT REFERENCES gold.dim_branch(branch_key),
    rep_key INT REFERENCES gold.dim_sales_rep(rep_key),
    client_key INT NOT NULL REFERENCES gold.dim_client(client_key),
    channel VARCHAR(30) NOT NULL,
    topic VARCHAR(100) NOT NULL,
    outcome VARCHAR(60),
    interaction_ts TIMESTAMPTZ NOT NULL
);
"""


def main() -> None:
    conn = None
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        with conn:
            with conn.cursor() as cur:
                cur.execute(DDL_SQL)
                cur.execute(
                    """
                    SELECT table_schema, table_name
                    FROM information_schema.tables
                    WHERE table_schema IN ('bronze', 'silver', 'gold')
                    ORDER BY
                        CASE table_schema
                            WHEN 'bronze' THEN 1
                            WHEN 'silver' THEN 2
                            WHEN 'gold' THEN 3
                        END,
                        table_name;
                    """
                )
                tables = cur.fetchall()

        print(f"Created/verified {len(tables)} tables across bronze, silver, and gold:")
        for schema_name, table_name in tables:
            print(f"  {schema_name}.{table_name}")

    except Exception as exc:
        print(f"Error creating schemas/tables: {exc}")
        raise
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    main()
