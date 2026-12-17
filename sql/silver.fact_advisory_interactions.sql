DROP TABLE IF EXISTS silver.fact_advisory_interactions CASCADE;

CREATE TABLE silver.fact_advisory_interactions (
    interaction_id VARCHAR(40) PRIMARY KEY,
    client_id VARCHAR(30) REFERENCES silver.dim_clients(client_id),
    rep_id VARCHAR(30) REFERENCES silver.dim_sales_reps(rep_id),
    branch_id VARCHAR(20) REFERENCES silver.dim_branches(branch_id),
    interaction_timestamp TIMESTAMPTZ,
    interaction_date DATE,
    channel VARCHAR(30) NOT NULL CHECK (channel IN ('CALL', 'MEETING', 'EMAIL', 'CHAT', 'WHATSAPP', 'OTHER')),
    topic VARCHAR(80) NOT NULL,
    outcome VARCHAR(40) NOT NULL CHECK (outcome IN ('COMPLETED', 'FOLLOW_UP_REQUIRED', 'NO_ANSWER', 'DECLINED', 'UNKNOWN')),
    duration_minutes INTEGER NOT NULL DEFAULT 0 CHECK (duration_minutes >= 0),
    has_data_quality_issue BOOLEAN NOT NULL DEFAULT FALSE,
    dq_issue_reason VARCHAR(300),
    source_system VARCHAR(50) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

WITH cleaned AS (
    SELECT
        UPPER(TRIM(i.interaction_id)) AS interaction_id,
        c.client_id AS valid_client_id,
        COALESCE(r.rep_id, c.rep_id) AS valid_rep_id,
        COALESCE(c.branch_id, r.branch_id) AS valid_branch_id,
        CASE
            WHEN i.interaction_ts_raw IS NULL THEN NULL
            WHEN TRIM(i.interaction_ts_raw::TEXT) ~ '^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])[T ]([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]'
            THEN TRIM(i.interaction_ts_raw::TEXT)::TIMESTAMPTZ
            ELSE NULL
        END AS parsed_ts,
        CASE
            WHEN UPPER(TRIM(COALESCE(i.channel, ''))) IN ('CALL', 'PHONE') THEN 'CALL'
            WHEN UPPER(TRIM(COALESCE(i.channel, ''))) IN ('MEETING', 'IN_PERSON', 'VIDEO') THEN 'MEETING'
            WHEN UPPER(TRIM(COALESCE(i.channel, ''))) IN ('EMAIL', 'MAIL') THEN 'EMAIL'
            WHEN UPPER(TRIM(COALESCE(i.channel, ''))) IN ('CHAT', 'LIVE_CHAT', 'PORTAL') THEN 'CHAT'
            WHEN UPPER(TRIM(COALESCE(i.channel, ''))) IN ('WHATSAPP', 'WA') THEN 'WHATSAPP'
            ELSE 'OTHER'
        END AS clean_channel,
        COALESCE(NULLIF(INITCAP(REGEXP_REPLACE(TRIM(COALESCE(i.topic, '')), '\s+', ' ', 'g')), ''), 'General Advisory') AS clean_topic,
        CASE
            WHEN UPPER(TRIM(COALESCE(i.outcome, ''))) IN ('COMPLETED', 'DONE', 'RESOLVED') THEN 'COMPLETED'
            WHEN UPPER(TRIM(COALESCE(i.outcome, ''))) IN ('FOLLOW_UP_REQUIRED', 'FOLLOW_UP', 'FOLLOWUP') THEN 'FOLLOW_UP_REQUIRED'
            WHEN UPPER(TRIM(COALESCE(i.outcome, ''))) IN ('NO_ANSWER', 'MISSED') THEN 'NO_ANSWER'
            WHEN UPPER(TRIM(COALESCE(i.outcome, ''))) IN ('DECLINED', 'REJECTED') THEN 'DECLINED'
            ELSE 'UNKNOWN'
        END AS clean_outcome,
        0::INTEGER AS duration_minutes,
        COALESCE(NULLIF(TRIM(i.source_system), ''), 'CRM_INTERACTION_LOG') AS source_system,
        TRIM(i.client_id) AS raw_client_id,
        TRIM(i.rep_id) AS raw_rep_id,
        TRIM(i.channel) AS raw_channel,
        TRIM(i.outcome) AS raw_outcome,
        TRIM(i.interaction_ts_raw::TEXT) AS raw_ts
    FROM bronze.advisory_interactions i
    LEFT JOIN silver.dim_clients c
        ON UPPER(TRIM(i.client_id)) = c.client_id
    LEFT JOIN silver.dim_sales_reps r
        ON UPPER(TRIM(i.rep_id)) = r.rep_id
    WHERE i.interaction_id IS NOT NULL
      AND TRIM(i.interaction_id) <> ''
)
INSERT INTO silver.fact_advisory_interactions (
    interaction_id,
    client_id,
    rep_id,
    branch_id,
    interaction_timestamp,
    interaction_date,
    channel,
    topic,
    outcome,
    duration_minutes,
    has_data_quality_issue,
    dq_issue_reason,
    source_system,
    updated_at
)
SELECT
    interaction_id,
    valid_client_id,
    valid_rep_id,
    valid_branch_id,
    parsed_ts,
    parsed_ts::DATE,
    clean_channel,
    clean_topic,
    clean_outcome,
    duration_minutes,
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
            CASE WHEN valid_rep_id IS NULL
                 THEN 'invalid_rep_id (' || COALESCE(raw_rep_id, 'NULL') || ')' END,
            CASE WHEN parsed_ts IS NULL
                 THEN 'invalid_interaction_timestamp (' || COALESCE(raw_ts, 'NULL') || ')' END,
            CASE WHEN clean_channel = 'OTHER'
                 THEN 'non_standard_channel (' || COALESCE(raw_channel, 'NULL') || ')' END,
            CASE WHEN clean_outcome = 'UNKNOWN'
                 THEN 'unknown_outcome (' || COALESCE(raw_outcome, 'NULL') || ')' END
        ) AS dq_issue_raw
    FROM cleaned
) flagged
ON CONFLICT (interaction_id) DO UPDATE SET
    client_id              = EXCLUDED.client_id,
    rep_id                 = EXCLUDED.rep_id,
    branch_id              = EXCLUDED.branch_id,
    interaction_timestamp  = EXCLUDED.interaction_timestamp,
    interaction_date       = EXCLUDED.interaction_date,
    channel                = EXCLUDED.channel,
    topic                  = EXCLUDED.topic,
    outcome                = EXCLUDED.outcome,
    duration_minutes       = EXCLUDED.duration_minutes,
    has_data_quality_issue = EXCLUDED.has_data_quality_issue,
    dq_issue_reason        = EXCLUDED.dq_issue_reason,
    source_system          = EXCLUDED.source_system,
    updated_at             = NOW();

CREATE INDEX IF NOT EXISTS idx_silver_interactions_date ON silver.fact_advisory_interactions(interaction_date);
CREATE INDEX IF NOT EXISTS idx_silver_interactions_client ON silver.fact_advisory_interactions(client_id);