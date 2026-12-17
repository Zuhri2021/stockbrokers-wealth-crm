DROP TABLE IF EXISTS silver.dim_securities CASCADE;

CREATE TABLE silver.dim_securities (
    ticker VARCHAR(20) PRIMARY KEY,
    base_symbol VARCHAR(12) NOT NULL,
    company_name VARCHAR(160) NOT NULL,
    sector VARCHAR(80) NOT NULL,
    sub_sector VARCHAR(80),
    exchange_code VARCHAR(10) NOT NULL DEFAULT 'IDX',
    currency_code CHAR(3) NOT NULL DEFAULT 'IDR',
    lot_size INTEGER NOT NULL DEFAULT 100 CHECK (lot_size > 0),
    is_kompas100 BOOLEAN NOT NULL DEFAULT TRUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    has_data_quality_issue BOOLEAN NOT NULL DEFAULT FALSE,
    dq_issue_reason VARCHAR(250),
    source_system VARCHAR(50) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

WITH cleaned AS (
    SELECT
        CASE
            WHEN UPPER(TRIM(s.ticker)) ~ '^[A-Z]{4}\.JK$' THEN UPPER(TRIM(s.ticker))
            WHEN UPPER(TRIM(s.ticker)) ~ '^[A-Z]{4}$' THEN UPPER(TRIM(s.ticker)) || '.JK'
            ELSE UPPER(TRIM(s.ticker))
        END AS ticker,
        LEFT(REGEXP_REPLACE(UPPER(TRIM(s.ticker)), '\.JK$', ''), 12) AS base_symbol,
        REGEXP_REPLACE(TRIM(s.company_name), '\s+', ' ', 'g') AS company_name,
        COALESCE(NULLIF(INITCAP(REGEXP_REPLACE(TRIM(s.sector), '\s+', ' ', 'g')), ''), 'Unclassified') AS sector,
        NULL::VARCHAR(80) AS sub_sector,
        'IDX' AS exchange_code,
        'IDR' AS currency_code,
        100 AS lot_size,
        TRUE AS is_kompas100,
        TRUE AS is_active,
        'IDX_REF_MASTER' AS source_system,
        CONCAT_WS(
            '; ',
            CASE WHEN UPPER(TRIM(s.ticker)) !~ '^[A-Z]{4}(\.JK)?$'
                 THEN 'non_standard_ticker (' || COALESCE(TRIM(s.ticker), 'NULL') || ')' END,
            CASE WHEN s.sector IS NULL OR TRIM(s.sector) = ''
                 THEN 'missing_sector' END,
            CASE WHEN s.company_name IS NULL OR TRIM(s.company_name) = ''
                 THEN 'missing_company_name' END
        ) AS dq_issue_raw
    FROM bronze.securities s
    WHERE s.ticker IS NOT NULL
      AND TRIM(s.ticker) <> ''
      AND s.company_name IS NOT NULL
      AND TRIM(s.company_name) <> ''
)
INSERT INTO silver.dim_securities (
    ticker,
    base_symbol,
    company_name,
    sector,
    sub_sector,
    exchange_code,
    currency_code,
    lot_size,
    is_kompas100,
    is_active,
    has_data_quality_issue,
    dq_issue_reason,
    source_system,
    updated_at
)
SELECT
    ticker,
    base_symbol,
    company_name,
    sector,
    sub_sector,
    exchange_code,
    currency_code,
    lot_size,
    is_kompas100,
    is_active,
    (dq_issue_raw <> '') AS has_data_quality_issue,
    NULLIF(dq_issue_raw, '') AS dq_issue_reason,
    source_system,
    NOW() AS updated_at
FROM cleaned
ON CONFLICT (ticker) DO UPDATE SET
    base_symbol            = EXCLUDED.base_symbol,
    company_name           = EXCLUDED.company_name,
    sector                 = EXCLUDED.sector,
    sub_sector             = EXCLUDED.sub_sector,
    exchange_code          = EXCLUDED.exchange_code,
    currency_code          = EXCLUDED.currency_code,
    lot_size               = EXCLUDED.lot_size,
    is_kompas100           = EXCLUDED.is_kompas100,
    is_active              = EXCLUDED.is_active,
    has_data_quality_issue = EXCLUDED.has_data_quality_issue,
    dq_issue_reason        = EXCLUDED.dq_issue_reason,
    source_system          = EXCLUDED.source_system,
    updated_at             = NOW();