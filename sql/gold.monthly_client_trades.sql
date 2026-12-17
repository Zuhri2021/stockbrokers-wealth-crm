SET work_mem = '1GB';
SET maintenance_work_mem = '1GB';

DROP TABLE IF EXISTS gold.monthly_client_trades CASCADE;

CREATE TABLE gold.monthly_client_trades AS
SELECT
    DATE_TRUNC('month', t.trade_date)::DATE AS month_start,
    t.client_id,
    COUNT(*) AS total_trades,
    COUNT(*) FILTER (WHERE NOT t.has_data_quality_issue) AS clean_trades,
    COUNT(*) FILTER (WHERE t.side = 'BUY') AS buy_trades,
    COUNT(*) FILTER (WHERE t.side = 'SELL') AS sell_trades,
    COALESCE(SUM(t.gross_amount) FILTER (WHERE NOT t.has_data_quality_issue), 0)::NUMERIC(22, 4) AS gross_amount_idr,
    COALESCE(SUM(t.commission_amount) FILTER (WHERE NOT t.has_data_quality_issue), 0)::NUMERIC(22, 4) AS commission_amount_idr,
    COALESCE(SUM(t.net_amount) FILTER (WHERE NOT t.has_data_quality_issue), 0)::NUMERIC(22, 4) AS net_amount_idr,
    BOOL_OR(t.has_data_quality_issue) AS has_dq_issue
FROM silver.fact_stock_trades t
WHERE t.client_id IS NOT NULL
  AND t.trade_date IS NOT NULL
GROUP BY
    DATE_TRUNC('month', t.trade_date)::DATE,
    t.client_id;

ALTER TABLE gold.monthly_client_trades
    ADD PRIMARY KEY (month_start, client_id);

CREATE INDEX idx_gold_monthly_trades_client
    ON gold.monthly_client_trades (client_id);

ANALYZE gold.monthly_client_trades;