SET work_mem = '512MB';

DROP TABLE IF EXISTS gold.client_wealth_summary CASCADE;

CREATE TABLE gold.client_wealth_summary AS
WITH trade_agg AS (
    SELECT
        client_id,
        SUM(total_trades)::BIGINT AS total_trades,
        SUM(clean_trades)::BIGINT AS clean_trades,
        SUM(buy_trades)::BIGINT AS buy_trades,
        SUM(sell_trades)::BIGINT AS sell_trades,
        SUM(gross_amount_idr)::NUMERIC(22, 4) AS gross_trade_volume_idr,
        SUM(commission_amount_idr)::NUMERIC(22, 4) AS commission_paid_idr,
        SUM(net_amount_idr)::NUMERIC(22, 4) AS net_trade_volume_idr,
        MAX(month_start) AS last_active_trade_month,
        BOOL_OR(has_dq_issue) AS trade_dq_issue
    FROM gold.monthly_client_trades
    GROUP BY client_id
),
cash_agg AS (
    SELECT
        client_id,
        COUNT(*)::BIGINT AS total_cash_movements,
        COALESCE(SUM(amount) FILTER (WHERE movement_type = 'DEPOSIT' AND status = 'POSTED' AND NOT has_data_quality_issue), 0)::NUMERIC(22, 4) AS posted_deposits_idr,
        COALESCE(SUM(amount) FILTER (WHERE movement_type = 'WITHDRAWAL' AND status = 'POSTED' AND NOT has_data_quality_issue), 0)::NUMERIC(22, 4) AS posted_withdrawals_idr,
        COALESCE(SUM(signed_amount) FILTER (WHERE status = 'POSTED' AND NOT has_data_quality_issue), 0)::NUMERIC(22, 4) AS net_cash_flow_idr,
        MAX(movement_date) AS last_cash_movement_date,
        BOOL_OR(has_data_quality_issue) AS cash_dq_issue
    FROM silver.fact_cash_movements
    WHERE client_id IS NOT NULL
    GROUP BY client_id
),
interaction_agg AS (
    SELECT
        client_id,
        COUNT(*)::BIGINT AS total_interactions,
        COUNT(*) FILTER (WHERE outcome = 'COMPLETED')::BIGINT AS completed_interactions,
        COUNT(*) FILTER (WHERE outcome = 'FOLLOW_UP_REQUIRED')::BIGINT AS follow_up_interactions,
        MAX(interaction_date) AS last_interaction_date,
        BOOL_OR(has_data_quality_issue) AS interaction_dq_issue
    FROM silver.fact_advisory_interactions
    WHERE client_id IS NOT NULL
    GROUP BY client_id
)
SELECT
    c.client_id,
    c.full_name,
    c.city,
    c.province,
    c.account_tier,
    c.risk_profile,
    c.kyc_status,
    c.is_active AS client_is_active,
    c.rep_id,
    r.full_name AS rep_name,
    COALESCE(c.branch_id, r.branch_id) AS branch_id,
    br.branch_name,
    COALESCE(ta.total_trades, 0) AS total_trades,
    COALESCE(ta.clean_trades, 0) AS clean_trades,
    COALESCE(ta.buy_trades, 0) AS buy_trades,
    COALESCE(ta.sell_trades, 0) AS sell_trades,
    COALESCE(ta.gross_trade_volume_idr, 0)::NUMERIC(22, 4) AS gross_trade_volume_idr,
    COALESCE(ta.commission_paid_idr, 0)::NUMERIC(22, 4) AS commission_paid_idr,
    COALESCE(ta.net_trade_volume_idr, 0)::NUMERIC(22, 4) AS net_trade_volume_idr,
    ta.last_active_trade_month,
    COALESCE(ca.total_cash_movements, 0) AS total_cash_movements,
    COALESCE(ca.posted_deposits_idr, 0)::NUMERIC(22, 4) AS posted_deposits_idr,
    COALESCE(ca.posted_withdrawals_idr, 0)::NUMERIC(22, 4) AS posted_withdrawals_idr,
    COALESCE(ca.net_cash_flow_idr, 0)::NUMERIC(22, 4) AS net_cash_flow_idr,
    ca.last_cash_movement_date,
    COALESCE(ia.total_interactions, 0) AS total_interactions,
    COALESCE(ia.completed_interactions, 0) AS completed_interactions,
    COALESCE(ia.follow_up_interactions, 0) AS follow_up_interactions,
    ia.last_interaction_date,
    (
        c.has_data_quality_issue
        OR COALESCE(ta.trade_dq_issue, FALSE)
        OR COALESCE(ca.cash_dq_issue, FALSE)
        OR COALESCE(ia.interaction_dq_issue, FALSE)
    ) AS has_any_dq_issue,
    NOW() AS refreshed_at
FROM silver.dim_clients c
LEFT JOIN silver.dim_sales_reps r
    ON c.rep_id = r.rep_id
LEFT JOIN silver.dim_branches br
    ON COALESCE(c.branch_id, r.branch_id) = br.branch_id
LEFT JOIN trade_agg ta
    ON c.client_id = ta.client_id
LEFT JOIN cash_agg ca
    ON c.client_id = ca.client_id
LEFT JOIN interaction_agg ia
    ON c.client_id = ia.client_id;

ALTER TABLE gold.client_wealth_summary
    ADD PRIMARY KEY (client_id);

CREATE INDEX idx_gold_client_wealth_tier ON gold.client_wealth_summary (account_tier);
CREATE INDEX idx_gold_client_wealth_rep ON gold.client_wealth_summary (rep_id);
CREATE INDEX idx_gold_client_wealth_branch ON gold.client_wealth_summary (branch_id);

ANALYZE gold.client_wealth_summary;