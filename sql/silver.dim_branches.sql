DROP TABLE IF EXISTS silver.dim_branches CASCADE;

CREATE TABLE silver.dim_branches (
    branch_id VARCHAR(20) PRIMARY KEY,
    branch_name VARCHAR(120) NOT NULL,
    city VARCHAR(80) NOT NULL,
    province VARCHAR(80) NOT NULL,
    region_group VARCHAR(40) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    source_system VARCHAR(50) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO silver.dim_branches (
    branch_id,
    branch_name,
    city,
    province,
    region_group,
    is_active,
    source_system,
    updated_at
)
SELECT
    UPPER(TRIM(branch_id)) AS branch_id,
    INITCAP(TRIM(branch_name)) AS branch_name,
    INITCAP(TRIM(city)) AS city,
    INITCAP(TRIM(province)) AS province,
    CASE
        WHEN UPPER(TRIM(province)) IN ('DKI JAKARTA', 'JAWA BARAT', 'BANTEN') THEN 'Jabodetabek & West Java'
        WHEN UPPER(TRIM(province)) IN ('JAWA TENGAH', 'DI YOGYAKARTA', 'JAWA TIMUR') THEN 'Central & East Java'
        WHEN UPPER(TRIM(province)) IN ('BALI', 'NUSA TENGGARA BARAT', 'NUSA TENGGARA TIMUR') THEN 'Bali & Nusa Tenggara'
        WHEN UPPER(TRIM(province)) LIKE 'SUMATERA%' THEN 'Sumatra'
        WHEN UPPER(TRIM(province)) LIKE 'SULAWESI%' THEN 'Sulawesi'
        WHEN UPPER(TRIM(province)) LIKE 'KALIMANTAN%' THEN 'Kalimantan'
        ELSE 'Other'
    END AS region_group,
    TRUE AS is_active,
    'CRM_BRANCH_SEED' AS source_system,
    NOW() AS updated_at
FROM bronze.branches
WHERE branch_id IS NOT NULL
  AND TRIM(branch_id) <> ''
  AND branch_name IS NOT NULL
  AND TRIM(branch_name) <> ''
ON CONFLICT (branch_id) DO UPDATE SET
    branch_name   = EXCLUDED.branch_name,
    city          = EXCLUDED.city,
    province      = EXCLUDED.province,
    region_group  = EXCLUDED.region_group,
    is_active     = EXCLUDED.is_active,
    source_system = EXCLUDED.source_system,
    updated_at    = NOW();