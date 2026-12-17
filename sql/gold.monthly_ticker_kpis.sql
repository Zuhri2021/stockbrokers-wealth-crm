SET work_mem = '1GB';

DROP TABLE IF EXISTS gold.monthly_ticker_kpis CASCADE;

CREATE TABLE gold.monthly_ticker_kpis AS
SELECT
    DATE_TRUNC('month', t.trade_date)::DATE AS month_start,
    t.ticker,
    COALESCE(s.company_name, t.ticker) AS company_name,
    COALESCE(s.sector, 'UNKNOWN') AS sector,
    COUNT(DISTINCT t.client_id)::BIGINT AS active_clients,
    COUNT(*)::BIGINT AS total_trades,
    COUNT(*) FILTER (WHERE NOT t.has_data_quality_issue)::BIGINT AS clean_trades,
    COUNT(*) FILTER (WHERE t.side = 'BUY')::BIGINT AS buy_trades,
    COUNT(*) FILTER (WHERE t.side = 'SELL')::BIGINT AS sell_trades,
    COALESCE(SUM(t.quantity) FILTER (WHERE NOT t.has_data_quality_issue), 0)::BIGINT AS total_shares_traded,
    COALESCE(SUM(t.gross_amount) FILTER (WHERE NOT t.has_data_quality_issue), 0)::NUMERIC(22, 4) AS gross_turnover_idr,
    COALESCE(SUM(t.commission_amount) FILTER (WHERE NOT t.has_data_quality_issue), 0)::NUMERIC(22, 4) AS commission_revenue_idr,
    COALESCE(SUM(t.net_amount) FILTER (WHERE NOT t.has_data_quality_issue), 0)::NUMERIC(22, 4) AS net_turnover_idr,
    NOW() AS refreshed_at
FROM silver.fact_stock_trades t
LEFT JOIN silver.dim_securities s
    ON t.ticker = s.ticker
WHERE t.trade_date IS NOT NULL
  AND t.ticker IS NOT NULL
GROUP BY
    DATE_TRUNC('month', t.trade_date)::DATE,
    t.ticker,
    COALESCE(s.company_name, t.ticker),
    COALESCE(s.sector, 'UNKNOWN');

ALTER TABLE gold.monthly_ticker_kpis
    ADD PRIMARY KEY (month_start, ticker);

CREATE INDEX idx_gold_monthly_ticker_sector ON gold.monthly_ticker_kpis (sector);

ANALYZE gold.monthly_ticker_kpis;