DROP TABLE IF EXISTS silver.dim_clients CASCADE;

CREATE TABLE silver.dim_clients (
    client_id VARCHAR(30) PRIMARY KEY,
    branch_id VARCHAR(20) REFERENCES silver.dim_branches(branch_id),
    rep_id VARCHAR(30) REFERENCES silver.dim_sales_reps(rep_id),
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(160),
    phone_number VARCHAR(30),
    city VARCHAR(80),
    province VARCHAR(80),
    date_of_birth DATE,
    age_years INTEGER,
    risk_profile VARCHAR(30) NOT NULL CHECK (risk_profile IN ('CONSERVATIVE', 'MODERATE', 'BALANCED', 'AGGRESSIVE', 'UNKNOWN')),
    kyc_status VARCHAR(20) NOT NULL CHECK (kyc_status IN ('VERIFIED', 'PENDING', 'EXPIRED', 'REJECTED', 'UNKNOWN')),
    account_tier VARCHAR(30) NOT NULL CHECK (account_tier IN ('RETAIL', 'PRIORITY', 'PRIVATE_WEALTH', 'INSTITUTIONAL', 'UNKNOWN')),
    created_at TIMESTAMPTZ,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    has_data_quality_issue BOOLEAN NOT NULL DEFAULT FALSE,
    dq_issue_reason VARCHAR(300),
    source_system VARCHAR(50) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

WITH cleaned AS (
    SELECT
        UPPER(TRIM(c.client_id)) AS client_id,
        b.branch_id AS branch_id,
        r.rep_id AS rep_id,
        INITCAP(REGEXP_REPLACE(TRIM(c.full_name), '\s+', ' ', 'g')) AS full_name,
        CASE
            WHEN c.email IS NULL OR TRIM(c.email) = '' THEN NULL
            WHEN LOWER(TRIM(c.email)) ~ '^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$' THEN LOWER(TRIM(c.email))
            ELSE NULL
        END AS email,
        CASE
            WHEN c.phone IS NULL OR REGEXP_REPLACE(c.phone, '[^0-9]', '', 'g') = '' THEN NULL
            WHEN REGEXP_REPLACE(c.phone, '[^0-9]', '', 'g') LIKE '62%'
                 AND LENGTH(REGEXP_REPLACE(c.phone, '[^0-9]', '', 'g')) BETWEEN 10 AND 15
                 THEN '+' || REGEXP_REPLACE(c.phone, '[^0-9]', '', 'g')
            WHEN REGEXP_REPLACE(c.phone, '[^0-9]', '', 'g') LIKE '0%'
                 AND LENGTH(REGEXP_REPLACE(c.phone, '[^0-9]', '', 'g')) BETWEEN 9 AND 14
                 THEN '+62' || SUBSTRING(REGEXP_REPLACE(c.phone, '[^0-9]', '', 'g') FROM 2)
            ELSE NULL
        END AS phone_number,
        NULLIF(INITCAP(REGEXP_REPLACE(TRIM(COALESCE(c.city, '')), '\s+', ' ', 'g')), '') AS city,
        NULLIF(INITCAP(REGEXP_REPLACE(TRIM(COALESCE(c.province, '')), '\s+', ' ', 'g')), '') AS province,
        CASE
            WHEN c.birth_date IS NULL THEN NULL
            WHEN c.birth_date < DATE '1920-01-01'
              OR c.birth_date > (CURRENT_DATE - INTERVAL '17 years')::DATE THEN NULL
            ELSE c.birth_date
        END AS date_of_birth,
        CASE
            WHEN UPPER(TRIM(COALESCE(c.risk_profile, ''))) IN ('CONSERVATIVE', 'LOW') THEN 'CONSERVATIVE'
            WHEN UPPER(TRIM(COALESCE(c.risk_profile, ''))) IN ('MODERATE', 'MEDIUM') THEN 'MODERATE'
            WHEN UPPER(TRIM(COALESCE(c.risk_profile, ''))) IN ('BALANCED') THEN 'BALANCED'
            WHEN UPPER(TRIM(COALESCE(c.risk_profile, ''))) IN ('AGGRESSIVE', 'HIGH') THEN 'AGGRESSIVE'
            ELSE 'UNKNOWN'
        END AS risk_profile,
        CASE
            WHEN UPPER(TRIM(COALESCE(c.kyc_status, ''))) IN ('VERIFIED', 'APPROVED', 'ACTIVE') THEN 'VERIFIED'
            WHEN UPPER(TRIM(COALESCE(c.kyc_status, ''))) IN ('PENDING', 'IN_REVIEW') THEN 'PENDING'
            WHEN UPPER(TRIM(COALESCE(c.kyc_status, ''))) IN ('EXPIRED') THEN 'EXPIRED'
            WHEN UPPER(TRIM(COALESCE(c.kyc_status, ''))) IN ('REJECTED', 'FAILED') THEN 'REJECTED'
            ELSE 'UNKNOWN'
        END AS kyc_status,
        CASE
            WHEN UPPER(TRIM(COALESCE(c.segment, ''))) IN ('RETAIL', 'REGULAR', 'STANDARD') THEN 'RETAIL'
            WHEN UPPER(TRIM(COALESCE(c.segment, ''))) IN ('PRIORITY', 'PREMIER') THEN 'PRIORITY'
            WHEN UPPER(TRIM(COALESCE(c.segment, ''))) IN ('PRIVATE_WEALTH', 'PRIVATE WEALTH', 'WEALTH', 'VIP') THEN 'PRIVATE_WEALTH'
            WHEN UPPER(TRIM(COALESCE(c.segment, ''))) IN ('INSTITUTIONAL', 'CORPORATE') THEN 'INSTITUTIONAL'
            ELSE 'UNKNOWN'
        END AS account_tier,
        CASE
            WHEN c.created_at_raw IS NOT NULL
             AND TRIM(c.created_at_raw) ~ '^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}'
            THEN TRIM(c.created_at_raw)::TIMESTAMPTZ
            ELSE NULL
        END AS created_at,
        COALESCE(NULLIF(TRIM(c.source_system), ''), 'CRM_CLIENT_MASTER') AS source_system,
        CONCAT_WS(
            '; ',
            CASE WHEN b.branch_id IS NULL
                 THEN 'invalid_branch_id (' || COALESCE(TRIM(c.branch_id), 'NULL') || ')' END,
            CASE WHEN r.rep_id IS NULL
                 THEN 'invalid_rep_id (' || COALESCE(TRIM(c.rep_id), 'NULL') || ')' END,
            CASE WHEN c.email IS NULL OR TRIM(c.email) = '' OR LOWER(TRIM(c.email)) !~ '^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$'
                 THEN 'invalid_email' END,
            CASE WHEN c.phone IS NULL OR TRIM(c.phone) = ''
                 THEN 'missing_phone' END,
            CASE WHEN c.birth_date IS NOT NULL
                  AND (c.birth_date < DATE '1920-01-01' OR c.birth_date > (CURRENT_DATE - INTERVAL '17 years')::DATE)
                 THEN 'invalid_dob (' || c.birth_date::TEXT || ')' END,
            CASE WHEN c.created_at_raw IS NULL
                  OR TRIM(c.created_at_raw) !~ '^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}'
                 THEN 'invalid_created_at (' || COALESCE(TRIM(c.created_at_raw), 'NULL') || ')' END,
            CASE WHEN UPPER(TRIM(COALESCE(c.risk_profile, ''))) NOT IN ('CONSERVATIVE', 'MODERATE', 'BALANCED', 'AGGRESSIVE')
                 THEN 'non_standard_risk_profile' END,
            CASE WHEN UPPER(TRIM(COALESCE(c.kyc_status, ''))) NOT IN ('VERIFIED', 'PENDING', 'EXPIRED', 'REJECTED')
                 THEN 'non_standard_kyc_status' END
        ) AS dq_issue_raw
    FROM bronze.clients c
    LEFT JOIN silver.dim_branches b
        ON UPPER(TRIM(c.branch_id)) = b.branch_id
    LEFT JOIN silver.dim_sales_reps r
        ON UPPER(TRIM(c.rep_id)) = r.rep_id
    WHERE c.client_id IS NOT NULL
      AND TRIM(c.client_id) <> ''
      AND c.full_name IS NOT NULL
      AND TRIM(c.full_name) <> ''
)
INSERT INTO silver.dim_clients (
    client_id,
    branch_id,
    rep_id,
    full_name,
    email,
    phone_number,
    city,
    province,
    date_of_birth,
    age_years,
    risk_profile,
    kyc_status,
    account_tier,
    created_at,
    is_active,
    has_data_quality_issue,
    dq_issue_reason,
    source_system,
    updated_at
)
SELECT
    client_id,
    branch_id,
    rep_id,
    full_name,
    email,
    phone_number,
    city,
    province,
    date_of_birth,
    CASE
        WHEN date_of_birth IS NOT NULL
        THEN EXTRACT(YEAR FROM AGE(CURRENT_DATE, date_of_birth))::INTEGER
        ELSE NULL
    END AS age_years,
    risk_profile,
    kyc_status,
    account_tier,
    created_at,
    (kyc_status = 'VERIFIED') AS is_active,
    (dq_issue_raw <> '') AS has_data_quality_issue,
    NULLIF(dq_issue_raw, '') AS dq_issue_reason,
    source_system,
    NOW() AS updated_at
FROM cleaned
ON CONFLICT (client_id) DO UPDATE SET
    branch_id              = EXCLUDED.branch_id,
    rep_id                 = EXCLUDED.rep_id,
    full_name              = EXCLUDED.full_name,
    email                  = EXCLUDED.email,
    phone_number           = EXCLUDED.phone_number,
    city                   = EXCLUDED.city,
    province               = EXCLUDED.province,
    date_of_birth          = EXCLUDED.date_of_birth,
    age_years              = EXCLUDED.age_years,
    risk_profile           = EXCLUDED.risk_profile,
    kyc_status             = EXCLUDED.kyc_status,
    account_tier           = EXCLUDED.account_tier,
    created_at             = EXCLUDED.created_at,
    is_active              = EXCLUDED.is_active,
    has_data_quality_issue = EXCLUDED.has_data_quality_issue,
    dq_issue_reason        = EXCLUDED.dq_issue_reason,
    source_system          = EXCLUDED.source_system,
    updated_at             = NOW();

CREATE INDEX IF NOT EXISTS idx_silver_clients_rep_id ON silver.dim_clients(rep_id);
CREATE INDEX IF NOT EXISTS idx_silver_clients_branch_id ON silver.dim_clients(branch_id);
CREATE INDEX IF NOT EXISTS idx_silver_clients_dq ON silver.dim_clients(has_data_quality_issue) WHERE has_data_quality_issue = TRUE;