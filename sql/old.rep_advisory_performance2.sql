DROP TABLE IF EXISTS gold.rep_advisory_performance CASCADE;

CREATE TABLE gold.rep_advisory_performance AS
SELECT
    r.rep_id,
    r.full_name AS rep_name,
    r.branch_id,
    br.branch_name,
    COUNT(c.client_id)::BIGINT AS assigned_clients,
    COUNT(c.client_id) FILTER (WHERE c.client_is_active)::BIGINT AS active_clients,
    COUNT(c.client_id) FILTER (WHERE c.total_trades > 0)::BIGINT AS trading_clients,
    COALESCE(SUM(c.clean_trades), 0)::BIGINT AS total_clean_trades,
    COALESCE(SUM(c.gross_trade_volume_idr), 0)::NUMERIC(22, 4) AS client_gross_volume_idr,
    COALESCE(SUM(c.commission_paid_idr), 0)::NUMERIC(22, 4) AS commission_generated_idr,
    COALESCE(SUM(c.posted_deposits_idr), 0)::NUMERIC(22, 4) AS total_client_deposits_idr,
    COALESCE(SUM(c.net_cash_flow_idr), 0)::NUMERIC(22, 4) AS net_client_cash_flow_idr,
    COALESCE(SUM(c.total_interactions), 0)::BIGINT AS total_interactions,
    COALESCE(SUM(c.completed_interactions), 0)::BIGINT AS completed_interactions,
    COALESCE(SUM(c.follow_up_interactions), 0)::BIGINT AS pending_follow_ups,
    ROUND(
        CASE
            WHEN COALESCE(SUM(c.total_interactions), 0) = 0 THEN 0
            ELSE (SUM(c.completed_interactions)::NUMERIC / SUM(c.total_interactions)) * 100
        END,
        2
    ) AS interaction_completion_pct,
    NOW() AS refreshed_at
FROM silver.dim_sales_reps r
LEFT JOIN silver.dim_branches br
    ON r.branch_id = br.branch_id
LEFT JOIN gold.client_wealth_summary c
    ON r.rep_id = c.rep_id
GROUP BY
    r.rep_id,
    r.full_name,
    r.branch_id,
    br.branch_name;

ALTER TABLE gold.rep_advisory_performance
    ADD PRIMARY KEY (rep_id);

CREATE INDEX idx_gold_rep_perf_branch ON gold.rep_advisory_performance (branch_id);

ANALYZE gold.rep_advisory_performance;