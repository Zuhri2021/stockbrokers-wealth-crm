DROP TABLE IF EXISTS silver.fact_stock_trades CASCADE;

CREATE TABLE silver.fact_stock_trades (
    trade_id VARCHAR(40) PRIMARY KEY,
    client_id VARCHAR(30) REFERENCES silver.dim_clients(client_id),
    ticker VARCHAR(20) REFERENCES silver.dim_securities(ticker),
    branch_id VARCHAR(20) REFERENCES silver.dim_branches(branch_id),
    rep_id VARCHAR(30) REFERENCES silver.dim_sales_reps(rep_id),
    trade_timestamp TIMESTAMPTZ,
    trade_date DATE,
    side VARCHAR(10) NOT NULL CHECK (side IN ('BUY', 'SELL', 'UNKNOWN')),
    quantity NUMERIC(18, 2) NOT NULL DEFAULT 0,
    price NUMERIC(18, 4) NOT NULL DEFAULT 0,
    gross_amount NUMERIC(20, 4) NOT NULL DEFAULT 0,
    commission_amount NUMERIC(20, 4) NOT NULL DEFAULT 0,
    net_amount NUMERIC(20, 4) NOT NULL DEFAULT 0,
    currency_code CHAR(3) NOT NULL DEFAULT 'IDR',
    has_data_quality_issue BOOLEAN NOT NULL DEFAULT FALSE,
    dq_issue_reason VARCHAR(300),
    source_system VARCHAR(50) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

WITH parsed AS (
    SELECT
        UPPER(TRIM(t.trade_id)) AS trade_id,
        c.client_id AS valid_client_id,
        sec.ticker AS valid_ticker,
        COALESCE(c.branch_id, r.branch_id) AS valid_branch_id,
        COALESCE(c.rep_id, r.rep_id) AS valid_rep_id,
        -- Safe timestamp parse if stored as text or timestamptz
        CASE
            WHEN t.trade_timestamp_raw IS NULL THEN NULL
            WHEN TRIM(t.trade_timestamp_raw::TEXT) ~ '^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}'
            THEN TRIM(t.trade_timestamp_raw::TEXT)::TIMESTAMPTZ
            ELSE NULL
        END AS parsed_ts,
        CASE
            WHEN UPPER(TRIM(COALESCE(t.side, ''))) IN ('BUY', 'B') THEN 'BUY'
            WHEN UPPER(TRIM(COALESCE(t.side, ''))) IN ('SELL', 'S') THEN 'SELL'
            ELSE 'UNKNOWN'
        END AS clean_side,
        COALESCE(t.quantity, 0)::NUMERIC(18, 2) AS raw_qty,
        COALESCE(t.price, 0)::NUMERIC(18, 4) AS raw_price,
        COALESCE(NULLIF(TRIM(t.source_system), ''), 'IDX_TRADE_FEED') AS source_system,
        -- Keep raw values for DQ diagnostics
        TRIM(t.client_id) AS raw_client_id,
        TRIM(t.ticker) AS raw_ticker,
        TRIM(t.side) AS raw_side
    FROM bronze.stock_trades t
    LEFT JOIN silver.dim_clients c
        ON UPPER(TRIM(t.client_id)) = c.client_id
    LEFT JOIN silver.dim_securities sec
        ON CASE
               WHEN UPPER(TRIM(t.ticker)) ~ '^[A-Z]{4}\.JK$' THEN UPPER(TRIM(t.ticker))
               WHEN UPPER(TRIM(t.ticker)) ~ '^[A-Z]{4}$' THEN UPPER(TRIM(t.ticker)) || '.JK'
               ELSE UPPER(TRIM(t.ticker))
           END = sec.ticker
    LEFT JOIN silver.dim_sales_reps r
        ON c.rep_id = r.rep_id
    WHERE t.trade_id IS NOT NULL
      AND TRIM(t.trade_id) <> ''
),
calculated AS (
    SELECT
        trade_id,
        valid_client_id AS client_id,
        valid_ticker AS ticker,
        valid_branch_id AS branch_id,
        valid_rep_id AS rep_id,
        parsed_ts AS trade_timestamp,
        parsed_ts::DATE AS trade_date,
        clean_side AS side,
        GREATEST(raw_qty, 0::NUMERIC(18, 2)) AS quantity,
        GREATEST(raw_price, 0::NUMERIC(18, 4)) AS price,
        ROUND(GREATEST(raw_qty, 0::NUMERIC(18, 2)) * GREATEST(raw_price, 0::NUMERIC(18, 4)), 4) AS gross_amount,
        -- Standard Indonesian equity brokerage fee proxy (0.15% buy / 0.25% sell)
        ROUND(
            GREATEST(raw_qty, 0::NUMERIC(18, 2)) * GREATEST(raw_price, 0::NUMERIC(18, 4))
            * CASE
                  WHEN clean_side = 'BUY' THEN 0.0015
                  WHEN clean_side = 'SELL' THEN 0.0025
                  ELSE 0.0015
              END,
            4
        ) AS commission_amount,
        source_system,
        CONCAT_WS(
            '; ',
            CASE WHEN valid_client_id IS NULL
                 THEN 'invalid_client_id (' || COALESCE(raw_client_id, 'NULL') || ')' END,
            CASE WHEN valid_ticker IS NULL
                 THEN 'invalid_ticker (' || COALESCE(raw_ticker, 'NULL') || ')' END,
            CASE WHEN parsed_ts IS NULL
                 THEN 'invalid_trade_timestamp' END,
            CASE WHEN clean_side = 'UNKNOWN'
                 THEN 'unknown_side (' || COALESCE(raw_side, 'NULL') || ')' END,
            CASE WHEN raw_qty <= 0
                 THEN 'non_positive_quantity (' || raw_qty::TEXT || ')' END,
            CASE WHEN raw_price <= 0
                 THEN 'non_positive_price (' || raw_price::TEXT || ')' END
        ) AS dq_issue_raw
    FROM parsed
)
INSERT INTO silver.fact_stock_trades (
    trade_id,
    client_id,
    ticker,
    branch_id,
    rep_id,
    trade_timestamp,
    trade_date,
    side,
    quantity,
    price,
    gross_amount,
    commission_amount,
    net_amount,
    currency_code,
    has_data_quality_issue,
    dq_issue_reason,
    source_system,
    updated_at
)
SELECT
    trade_id,
    client_id,
    ticker,
    branch_id,
    rep_id,
    trade_timestamp,
    trade_date,
    side,
    quantity,
    price,
    gross_amount,
    commission_amount,
    CASE
        WHEN side = 'BUY' THEN gross_amount + commission_amount
        WHEN side = 'SELL' THEN gross_amount - commission_amount
        ELSE gross_amount
    END AS net_amount,
    'IDR' AS currency_code,
    (dq_issue_raw <> '') AS has_data_quality_issue,
    NULLIF(dq_issue_raw, '') AS dq_issue_reason,
    source_system,
    NOW() AS updated_at
FROM calculated
ON CONFLICT (trade_id) DO UPDATE SET
    client_id              = EXCLUDED.client_id,
    ticker                 = EXCLUDED.ticker,
    branch_id              = EXCLUDED.branch_id,
    rep_id                 = EXCLUDED.rep_id,
    trade_timestamp        = EXCLUDED.trade_timestamp,
    trade_date             = EXCLUDED.trade_date,
    side                   = EXCLUDED.side,
    quantity               = EXCLUDED.quantity,
    price                  = EXCLUDED.price,
    gross_amount           = EXCLUDED.gross_amount,
    commission_amount      = EXCLUDED.commission_amount,
    net_amount             = EXCLUDED.net_amount,
    currency_code          = EXCLUDED.currency_code,
    has_data_quality_issue = EXCLUDED.has_data_quality_issue,
    dq_issue_reason        = EXCLUDED.dq_issue_reason,
    source_system          = EXCLUDED.source_system,
    updated_at             = NOW();

CREATE INDEX IF NOT EXISTS idx_silver_trades_date ON silver.fact_stock_trades(trade_date);
CREATE INDEX IF NOT EXISTS idx_silver_trades_client ON silver.fact_stock_trades(client_id);
CREATE INDEX IF NOT EXISTS idx_silver_trades_ticker ON silver.fact_stock_trades(ticker);
CREATE INDEX IF NOT EXISTS idx_silver_trades_dq ON silver.fact_stock_trades(has_data_quality_issue) WHERE has_data_quality_issue = TRUE;