INSERT INTO silver.dim_securities (
    ticker,
    base_symbol,
    company_name,
    sector,
    source_system
)
SELECT DISTINCT ON (UPPER(TRIM(ticker)))
    UPPER(TRIM(ticker)) AS ticker,
    COALESCE(NULLIF(SPLIT_PART(UPPER(TRIM(ticker)), '-', 1), ''), UPPER(TRIM(ticker))) AS base_symbol,
    UPPER(TRIM(ticker)) AS company_name,
    'Unknown' AS sector,
    'BRONZE_STOCK_TRADES' AS source_system
FROM bronze.stock_trades
WHERE ticker IS NOT NULL
  AND TRIM(ticker) <> ''
ON CONFLICT (ticker) DO UPDATE
SET
    base_symbol   = EXCLUDED.base_symbol,
    company_name  = EXCLUDED.company_name,
    sector        = EXCLUDED.sector,
    source_system = EXCLUDED.source_system;