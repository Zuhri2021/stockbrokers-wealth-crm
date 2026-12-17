DROP TABLE IF EXISTS silver.fact_cash_movements CASCADE;

CREATE TABLE silver.fact_cash_movements (
    movement_id VARCHAR(40) PRIMARY KEY,
    client_id VARCHAR(30),
    branch_id VARCHAR(20),
    reference_trade_id VARCHAR(40),
    movement_timestamp TIMESTAMPTZ,
    movement_date DATE,
    movement_type VARCHAR(25) NOT NULL CHECK (movement_type IN ('DEPOSIT', 'WITHDRAWAL', 'TRADE_SETTLEMENT', 'DIVIDEND', 'FEE', 'UNKNOWN')),
    amount NUMERIC(20, 4) NOT NULL DEFAULT 0,
    signed_amount NUMERIC(20, 4) NOT NULL DEFAULT 0,
    currency_code CHAR(3) NOT NULL DEFAULT 'IDR',
    status VARCHAR(20) NOT NULL CHECK (status IN ('POSTED', 'PENDING', 'FAILED', 'REVERSED', 'UNKNOWN')),
    has_data_quality_issue BOOLEAN NOT NULL DEFAULT FALSE,
    dq_issue_reason VARCHAR(300),
    source_system VARCHAR(50) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

WITH base AS (
    SELECT
        UPPER(TRIM(m.movement_id)) AS movement_id,
        UPPER(TRIM(m.client_id)) AS norm_client_id,
        UPPER(TRIM(m.reference_trade_id)) AS norm_trade_id,
        TRIM(m.client_id) AS raw_client_id,
        TRIM(m.reference_trade_id) AS raw_trade_id,
        TRIM(m.movement_type) AS raw_type,
        TRIM(m.status) AS raw_status,
        TRIM(m.movement_ts_raw::TEXT) AS raw_ts,
        UPPER(TRIM(COALESCE(m.movement_type, ''))) AS up_type,
        UPPER(TRIM(COALESCE(m.status, ''))) AS up_status,
        COALESCE(m.amount, 0)::NUMERIC(20, 4) AS raw_amount,
        COALESCE(NULLIF(TRIM(m.source_system), ''), 'RDN_CASH_LEDGER') AS source_system
    FROM bronze.cash_movements m
    WHERE m.movement_id IS NOT NULL
      AND TRIM(m.movement_id) <> ''
),
joined AS (
    SELECT
        b.*,
        c.client_id AS valid_client_id,
        c.branch_id AS valid_branch_id,
        t.trade_id AS valid_trade_id,
        CASE
            WHEN b.raw_ts ~ '^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])[T ]([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]'
            THEN b.raw_ts::TIMESTAMPTZ
            ELSE NULL
        END AS parsed_ts,
        CASE
            WHEN b.up_type IN ('DEPOSIT', 'TOP_UP', 'INFLOW') THEN 'DEPOSIT'
            WHEN b.up_type IN ('WITHDRAWAL', 'WITHDRAW', 'OUTFLOW') THEN 'WITHDRAWAL'
            WHEN b.up_type IN ('TRADE_SETTLEMENT', 'SETTLEMENT', 'TRADE') THEN 'TRADE_SETTLEMENT'
            WHEN b.up_type IN ('DIVIDEND', 'DIV') THEN 'DIVIDEND'
            WHEN b.up_type IN ('FEE', 'COMMISSION', 'TAX') THEN 'FEE'
            ELSE 'UNKNOWN'
        END AS clean_type,
        CASE
            WHEN b.up_status IN ('POSTED', 'SETTLED', 'COMPLETED') THEN 'POSTED'
            WHEN b.up_status IN ('PENDING', 'PROCESSING') THEN 'PENDING'
            WHEN b.up_status IN ('FAILED', 'REJECTED') THEN 'FAILED'
            WHEN b.up_status IN ('REVERSED', 'CANCELLED') THEN 'REVERSED'
            ELSE 'UNKNOWN'
        END AS clean_status,
        ABS(b.raw_amount)::NUMERIC(20, 4) AS clean_amount
    FROM base b
    LEFT JOIN silver.dim_clients c
        ON b.norm_client_id = c.client_id
    LEFT JOIN silver.fact_stock_trades t
        ON b.norm_trade_id = t.trade_id
)
INSERT INTO silver.fact_cash_movements (
    movement_id,
    client_id,
    branch_id,
    reference_trade_id,
    movement_timestamp,
    movement_date,
    movement_type,
    amount,
    signed_amount,
    currency_code,
    status,
    has_data_quality_issue,
    dq_issue_reason,
    source_system,
    updated_at
)
SELECT
    movement_id,
    valid_client_id,
    valid_branch_id,
    valid_trade_id,
    parsed_ts,
    parsed_ts::DATE,
    clean_type,
    clean_amount,
    CASE
        WHEN clean_type IN ('DEPOSIT', 'DIVIDEND') THEN clean_amount
        WHEN clean_type IN ('WITHDRAWAL', 'FEE') THEN -clean_amount
        WHEN clean_type = 'TRADE_SETTLEMENT' AND raw_amount < 0 THEN -clean_amount
        WHEN clean_type = 'TRADE_SETTLEMENT' THEN clean_amount
        ELSE raw_amount
    END AS signed_amount,
    'IDR' AS currency_code,
    clean_status,
    (dq_issue_raw <> '') AS has_data_quality_issue,
    NULLIF(dq_issue_raw, '') AS dq_issue_reason,
    source_system,
    NOW() AS updated_at
FROM (
    SELECT
        *,
        CONCAT_WS(
            '; ',
            CASE WHEN valid_client_id IS NULL
                 THEN 'invalid_client_id (' || COALESCE(raw_client_id, 'NULL') || ')' END,
            CASE WHEN norm_trade_id IS NOT NULL AND norm_trade_id <> '' AND valid_trade_id IS NULL
                 THEN 'unmatched_reference_trade_id (' || raw_trade_id || ')' END,
            CASE WHEN parsed_ts IS NULL
                 THEN 'invalid_movement_timestamp (' || COALESCE(raw_ts, 'NULL') || ')' END,
            CASE WHEN clean_type = 'UNKNOWN'
                 THEN 'unknown_movement_type (' || COALESCE(raw_type, 'NULL') || ')' END,
            CASE WHEN clean_status = 'UNKNOWN'
                 THEN 'unknown_status (' || COALESCE(raw_status, 'NULL') || ')' END,
            CASE WHEN raw_amount = 0
                 THEN 'zero_amount' END
        ) AS dq_issue_raw
    FROM joined
) flagged;

-- Add foreign keys and indexes after bulk load
ALTER TABLE silver.fact_cash_movements
    ADD CONSTRAINT fact_cash_movements_client_id_fkey
        FOREIGN KEY (client_id) REFERENCES silver.dim_clients(client_id),
    ADD CONSTRAINT fact_cash_movements_branch_id_fkey
        FOREIGN KEY (branch_id) REFERENCES silver.dim_branches(branch_id),
    ADD CONSTRAINT fact_cash_movements_reference_trade_id_fkey
        FOREIGN KEY (reference_trade_id) REFERENCES silver.fact_stock_trades(trade_id);

CREATE INDEX IF NOT EXISTS idx_silver_cash_date ON silver.fact_cash_movements(movement_date);
CREATE INDEX IF NOT EXISTS idx_silver_cash_client ON silver.fact_cash_movements(client_id);
ANALYZE silver.fact_cash_movements;