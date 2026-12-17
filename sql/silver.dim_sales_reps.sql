DROP TABLE IF EXISTS silver.dim_sales_reps CASCADE;

CREATE TABLE silver.dim_sales_reps (
    rep_id VARCHAR(30) PRIMARY KEY,
    branch_id VARCHAR(20) REFERENCES silver.dim_branches(branch_id),
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(160),
    role_title VARCHAR(100) NOT NULL,
    hire_date DATE,
    status VARCHAR(20) NOT NULL CHECK (status IN ('ACTIVE', 'ON_LEAVE', 'INACTIVE', 'UNKNOWN')),
    has_data_quality_issue BOOLEAN NOT NULL DEFAULT FALSE,
    dq_issue_reason VARCHAR(250),
    source_system VARCHAR(50) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

WITH cleaned AS (
    SELECT
        UPPER(TRIM(s.rep_id)) AS rep_id,
        CASE
            WHEN b.branch_id IS NOT NULL THEN b.branch_id
            ELSE NULL
        END AS branch_id,
        INITCAP(REGEXP_REPLACE(TRIM(s.full_name), '\s+', ' ', 'g')) AS full_name,
        CASE
            WHEN s.email IS NULL OR TRIM(s.email) = '' THEN NULL
            WHEN LOWER(TRIM(s.email)) ~ '^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$' THEN LOWER(TRIM(s.email))
            ELSE NULL
        END AS email,
        COALESCE(NULLIF(TRIM(s.role_title), ''), 'Unassigned Advisor') AS role_title,
        CASE
            WHEN s.hire_date IS NULL THEN NULL
            WHEN s.hire_date > CURRENT_DATE THEN NULL
            ELSE s.hire_date
        END AS hire_date,
        CASE
            WHEN UPPER(TRIM(COALESCE(s.status, ''))) IN ('ACTIVE', 'ACT') THEN 'ACTIVE'
            WHEN UPPER(TRIM(COALESCE(s.status, ''))) IN ('ON_LEAVE', 'ON LEAVE', 'LEAVE') THEN 'ON_LEAVE'
            WHEN UPPER(TRIM(COALESCE(s.status, ''))) IN ('INACTIVE', 'INACT', 'TERMINATED') THEN 'INACTIVE'
            ELSE 'UNKNOWN'
        END AS status,
        'CRM_EXPORT_ID' AS source_system,
        CONCAT_WS(
            '; ',
            CASE WHEN b.branch_id IS NULL
                 THEN 'invalid_or_missing_branch_id (' || COALESCE(TRIM(s.branch_id), 'NULL') || ')' END,
            CASE WHEN s.email IS NULL OR TRIM(s.email) = '' OR LOWER(TRIM(s.email)) !~ '^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$'
                 THEN 'invalid_email (' || COALESCE(TRIM(s.email), 'NULL') || ')' END,
            CASE WHEN s.hire_date IS NOT NULL AND s.hire_date > CURRENT_DATE
                 THEN 'future_hire_date (' || s.hire_date::TEXT || ')' END,
            CASE WHEN s.role_title IS NULL OR TRIM(s.role_title) = ''
                 THEN 'missing_role_title' END,
            CASE WHEN s.status IS NULL OR UPPER(TRIM(s.status)) NOT IN ('ACTIVE', 'ON_LEAVE', 'INACTIVE')
                 THEN 'non_standard_status (' || COALESCE(TRIM(s.status), 'NULL') || ')' END,
            CASE WHEN s.full_name IS NOT NULL AND (s.full_name <> TRIM(s.full_name) OR s.full_name = UPPER(s.full_name))
                 THEN 'casing_or_whitespace_cleaned' END
        ) AS dq_issue_raw
    FROM bronze.sales_reps s
    LEFT JOIN silver.dim_branches b
        ON UPPER(TRIM(s.branch_id)) = b.branch_id
    WHERE s.rep_id IS NOT NULL
      AND TRIM(s.rep_id) <> ''
      AND s.full_name IS NOT NULL
      AND TRIM(s.full_name) <> ''
)
INSERT INTO silver.dim_sales_reps (
    rep_id,
    branch_id,
    full_name,
    email,
    role_title,
    hire_date,
    status,
    has_data_quality_issue,
    dq_issue_reason,
    source_system,
    updated_at
)
SELECT
    rep_id,
    branch_id,
    full_name,
    email,
    role_title,
    hire_date,
    status,
    (dq_issue_raw <> '') AS has_data_quality_issue,
    NULLIF(dq_issue_raw, '') AS dq_issue_reason,
    source_system,
    NOW() AS updated_at
FROM cleaned
ON CONFLICT (rep_id) DO UPDATE SET
    branch_id              = EXCLUDED.branch_id,
    full_name              = EXCLUDED.full_name,
    email                  = EXCLUDED.email,
    role_title             = EXCLUDED.role_title,
    hire_date              = EXCLUDED.hire_date,
    status                 = EXCLUDED.status,
    has_data_quality_issue = EXCLUDED.has_data_quality_issue,
    dq_issue_reason        = EXCLUDED.dq_issue_reason,
    source_system          = EXCLUDED.source_system,
    updated_at             = NOW();