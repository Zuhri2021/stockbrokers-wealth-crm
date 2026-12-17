CREATE SCHEMA IF NOT EXISTS silver;

DROP TABLE IF EXISTS silver.dim_clients CASCADE;

CREATE TABLE silver.dim_clients (
    client_id     VARCHAR(30)  PRIMARY KEY,
    full_name     VARCHAR(150) NOT NULL,
    account_tier  VARCHAR(30)  NOT NULL CHECK (
        account_tier IN ('RETAIL', 'PRIORITY', 'AFFLUENT', 'HIGH NET WORTH', 'UNKNOWN')
    ),
    risk_profile  VARCHAR(30)  NOT NULL CHECK (
        risk_profile IN ('CONSERVATIVE', 'MODERATE', 'AGGRESSIVE')
    ),
    updated_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

INSERT INTO silver.dim_clients (
    client_id,
    full_name,
    account_tier,
    risk_profile,
    updated_at
)
SELECT
    TRIM(client_id) AS client_id,
    TRIM(client_id) AS full_name,
    CASE UPPER(TRIM(segment))
        WHEN 'RETAIL'         THEN 'RETAIL'
        WHEN 'PRIORITY'       THEN 'PRIORITY'
        WHEN 'AFFLUENT'       THEN 'AFFLUENT'
        WHEN 'HIGH NET WORTH' THEN 'HIGH NET WORTH'
        ELSE 'UNKNOWN'
    END AS account_tier,
    'MODERATE' AS risk_profile,
    NOW() AS updated_at
FROM bronze.clients
WHERE client_id IS NOT NULL;