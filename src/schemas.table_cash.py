import os
import psycopg2


DB_CONFIG = {
    "host": os.environ.get("PGHOST", "localhost"),
    "port": int(os.environ.get("PGPORT", "5432")),
    "dbname": os.environ.get("PGDATABASE", "crm_project"),
    "user": os.environ.get("PGUSER", "postgres"),
    "password": os.environ.get("PGPASSWORD", "password"),
}

CASH_DDL_SQL = r"""
-- ============================================================================
-- 1. BRONZE LAYER (Raw RDN / Cash Ledger Feed)
-- ============================================================================
CREATE TABLE IF NOT EXISTS bronze.cash_movements (
    movement_id VARCHAR(40) PRIMARY KEY,
    client_id VARCHAR(30),
    branch_id VARCHAR(20),
    rep_id VARCHAR(30),
    reference_trade_id VARCHAR(40),
    movement_type VARCHAR(30),
    direction VARCHAR(10),
    amount NUMERIC(18, 4),
    balance_before NUMERIC(18, 4),
    balance_after NUMERIC(18, 4),
    currency_code VARCHAR(10),
    status VARCHAR(20),
    movement_ts_raw VARCHAR(50),
    source_system VARCHAR(50) NOT NULL DEFAULT 'RDN_LEDGER_FEED',
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 2. SILVER LAYER (Conformed Cash Ledger + Running Balance)
-- ============================================================================
CREATE TABLE IF NOT EXISTS silver.fact_cash_movements (
    movement_id VARCHAR(40) PRIMARY KEY,
    client_id VARCHAR(30) NOT NULL REFERENCES silver.dim_clients(client_id),
    branch_id VARCHAR(20) REFERENCES silver.dim_branches(branch_id),
    rep_id VARCHAR(30) REFERENCES silver.dim_sales_reps(rep_id),
    reference_trade_id VARCHAR(40) REFERENCES silver.fact_stock_trades(trade_id),
    movement_type VARCHAR(30) NOT NULL CHECK (
        movement_type IN ('DEPOSIT', 'WITHDRAWAL', 'TRADE_BUY', 'TRADE_SELL', 'DIVIDEND', 'FEE', 'INTEREST')
    ),
    direction VARCHAR(10) NOT NULL CHECK (direction IN ('CREDIT', 'DEBIT')),
    signed_amount NUMERIC(18, 4) NOT NULL,
    balance_before NUMERIC(18, 4) NOT NULL,
    balance_after NUMERIC(18, 4) NOT NULL,
    currency_code VARCHAR(10) NOT NULL,
    status VARCHAR(20) NOT NULL CHECK (status IN ('SETTLED', 'PENDING', 'REVERSED')),
    movement_ts TIMESTAMPTZ NOT NULL,
    movement_date DATE NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_silver_cash_client_ts
    ON silver.fact_cash_movements(client_id, movement_ts DESC);
CREATE INDEX IF NOT EXISTS idx_silver_cash_date
    ON silver.fact_cash_movements(movement_date);

-- Optional helper view to fetch each client's latest cash balance immediately
CREATE OR REPLACE VIEW silver.vw_client_latest_cash_balance AS
SELECT DISTINCT ON (client_id)
    client_id,
    movement_id AS last_movement_id,
    movement_ts AS last_movement_ts,
    movement_type AS last_movement_type,
    signed_amount AS last_signed_amount,
    balance_after AS last_balance,
    currency_code
FROM silver.fact_cash_movements
WHERE status = 'SETTLED'
ORDER BY client_id, movement_ts DESC, movement_id DESC;

-- ============================================================================
-- 3. GOLD LAYER (Star Schema Fact + Current Cash Balance Snapshot)
-- ============================================================================
CREATE TABLE IF NOT EXISTS gold.fact_cash_movements (
    cash_fact_key BIGSERIAL PRIMARY KEY,
    movement_id VARCHAR(40) NOT NULL UNIQUE,
    date_key INT NOT NULL REFERENCES gold.dim_date(date_key),
    branch_key INT REFERENCES gold.dim_branch(branch_key),
    rep_key INT REFERENCES gold.dim_sales_rep(rep_key),
    client_key INT NOT NULL REFERENCES gold.dim_client(client_key),
    reference_trade_id VARCHAR(40),
    movement_type VARCHAR(30) NOT NULL,
    direction VARCHAR(10) NOT NULL,
    signed_amount NUMERIC(18, 4) NOT NULL,
    balance_before NUMERIC(18, 4) NOT NULL,
    balance_after NUMERIC(18, 4) NOT NULL,
    currency_code VARCHAR(10) NOT NULL,
    status VARCHAR(20) NOT NULL,
    movement_ts TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_gold_cash_client_ts
    ON gold.fact_cash_movements(client_key, movement_ts DESC);

CREATE TABLE IF NOT EXISTS gold.fact_client_cash_snapshot (
    client_key INT PRIMARY KEY REFERENCES gold.dim_client(client_key),
    branch_key INT REFERENCES gold.dim_branch(branch_key),
    rep_key INT REFERENCES gold.dim_sales_rep(rep_key),
    last_movement_id VARCHAR(40) NOT NULL,
    last_movement_ts TIMESTAMPTZ NOT NULL,
    last_balance NUMERIC(18, 4) NOT NULL,
    total_deposits NUMERIC(18, 4) NOT NULL DEFAULT 0,
    total_withdrawals NUMERIC(18, 4) NOT NULL DEFAULT 0,
    total_net_trade_cash NUMERIC(18, 4) NOT NULL DEFAULT 0,
    currency_code VARCHAR(10) NOT NULL DEFAULT 'IDR',
    refreshed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""


def main() -> None:
    conn = None
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        with conn:
            with conn.cursor() as cur:
                cur.execute(CASH_DDL_SQL)
        print("Cash movement tables and view created/verified successfully in crm_project.")
    except Exception as exc:
        print(f"Error creating cash movement objects: {exc}")
        raise
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    main()