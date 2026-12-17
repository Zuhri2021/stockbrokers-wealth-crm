import os
import psycopg2
from psycopg2.extras import execute_values


DB_CONFIG = {
    "host": os.environ.get("PGHOST", "localhost"),
    "port": int(os.environ.get("PGPORT", "5432")),
    "dbname": os.environ.get("PGDATABASE", "crm_project"),
    "user": os.environ.get("PGUSER", "postgres"),
    "password": os.environ.get("PGPASSWORD", "password"),
}

UPSERT_SQL = """
INSERT INTO bronze.branches (
    branch_id,
    branch_code,
    branch_name,
    city,
    province,
    region,
    postal_code,
    address_line,
    phone_number,
    branch_status,
    opened_date,
    source_system
)
VALUES %s
ON CONFLICT (branch_id) DO UPDATE SET
    branch_code = EXCLUDED.branch_code,
    branch_name = EXCLUDED.branch_name,
    city = EXCLUDED.city,
    province = EXCLUDED.province,
    region = EXCLUDED.region,
    postal_code = EXCLUDED.postal_code,
    address_line = EXCLUDED.address_line,
    phone_number = EXCLUDED.phone_number,
    branch_status = EXCLUDED.branch_status,
    opened_date = EXCLUDED.opened_date,
    source_system = EXCLUDED.source_system,
    ingested_at = NOW();
"""

BRANCHES_DATA = [
    ("BR-001", "JKT-SCBD", "Jakarta SCBD Flagship", "Jakarta Selatan", "DKI Jakarta", "Jawa", "12190", "Jl. Jend. Sudirman Kav. 52-53, SCBD", "+62-21-5150101", "ACTIVE", "2014-03-10", "MANUAL_SEED_ID"),
    ("BR-002", "JKT-KUN", "Jakarta Kuningan Wealth Hub", "Jakarta Selatan", "DKI Jakarta", "Jawa", "12940", "Jl. H.R. Rasuna Said Kav. X-5, Kuningan", "+62-21-5290202", "ACTIVE", "2016-07-18", "MANUAL_SEED_ID"),
    ("BR-003", "JKT-PIK", "Jakarta PIK Avenue", "Jakarta Utara", "DKI Jakarta", "Jawa", "14470", "Jl. Pantai Indah Kapuk Boulevard", "+62-21-5880303", "ACTIVE", "2019-11-04", "MANUAL_SEED_ID"),
    ("BR-004", "BDG-DGO", "Bandung Dago", "Bandung", "Jawa Barat", "Jawa", "40135", "Jl. Ir. H. Juanda No. 112, Coblong", "+62-22-2500404", "ACTIVE", "2015-05-12", "MANUAL_SEED_ID"),
    ("BR-005", "SMG-PMD", "Semarang Pemuda", "Semarang", "Jawa Tengah", "Jawa", "50138", "Jl. Pemuda No. 88, Sekayu", "+62-24-3540505", "ACTIVE", "2017-09-20", "MANUAL_SEED_ID"),
    ("BR-006", "YGY-SDK", "Yogyakarta Sudirman", "Yogyakarta", "DI Yogyakarta", "Jawa", "55224", "Jl. Jend. Sudirman No. 45, Gondokusuman", "+62-27-4560606", "ACTIVE", "2018-02-14", "MANUAL_SEED_ID"),
    ("BR-007", "SBY-EMB", "Surabaya Embong Malang", "Surabaya", "Jawa Timur", "Jawa", "60261", "Jl. Embong Malang No. 64, Genteng", "+62-31-5310707", "ACTIVE", "2015-08-25", "MANUAL_SEED_ID"),
    ("BR-008", "DPS-RNY", "Denpasar Renon", "Denpasar", "Bali", "Bali & Nusa Tenggara", "80235", "Jl. Raya Puputan No. 140, Renon", "+62-36-1230808", "ACTIVE", "2019-06-03", "MANUAL_SEED_ID"),
    ("BR-009", "MDN-DPN", "Medan Diponegoro", "Medan", "Sumatera Utara", "Sumatera", "20152", "Jl. Pangeran Diponegoro No. 29", "+62-61-4520909", "ACTIVE", "2017-04-11", "MANUAL_SEED_ID"),
    ("BR-010", "MKS-SDK", "Makassar Sudirman", "Makassar", "Sulawesi Selatan", "Sulawesi", "90114", "Jl. Jend. Sudirman No. 32, Makassar", "+62-41-1870110", "ACTIVE", "2020-01-22", "MANUAL_SEED_ID"),
]


def main() -> None:
    conn = None
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        with conn:
            with conn.cursor() as cur:
                execute_values(cur, UPSERT_SQL, BRANCHES_DATA)
                cur.execute(
                    """
                    SELECT branch_id, branch_code, branch_name, city, province, branch_status
                    FROM bronze.branches
                    ORDER BY branch_id;
                    """
                )
                rows = cur.fetchall()

        print(f"Seeded/updated {len(rows)} rows in bronze.branches:")
        for row in rows:
            print(" ", row)

    except Exception as exc:
        print(f"Error seeding bronze.branches: {exc}")
        raise
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    main()