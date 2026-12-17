import os
import random
from datetime import date, timedelta
import psycopg2
from psycopg2.extras import execute_values


DB_CONFIG = {
    "host": os.environ.get("PGHOST", "localhost"),
    "port": int(os.environ.get("PGPORT", "5432")),
    "dbname": os.environ.get("PGDATABASE", "crm_project"),
    "user": os.environ.get("PGUSER", "postgres"),
    "password": os.environ.get("PGPASSWORD", "password"),
}

# Adjust total reps as needed (e.g., 100 -> ~1-2 dirty rows)
NUM_REPS = int(os.environ.get("NUM_REPS", "100"))
ERROR_RATE = float(os.environ.get("ERROR_RATE", "0.015"))  # 1.5% (~1-2%)
SEED = int(os.environ.get("RANDOM_SEED", "42"))

BRANCH_IDS = [f"BR-{i:03d}" for i in range(1, 11)]

FIRST_NAMES = [
    "Budi", "Siti", "Rizky", "Ayu", "Dimas", "Nadia", "Fajar", "Putri",
    "Arif", "Dewi", "Hendra", "Laras", "Yoga", "Intan", "Bayu", "Citra",
    "Rama", "Sari", "Galih", "Maya", "Bagus", "Rina", "Taufik", "Wulan",
]

LAST_NAMES = [
    "Santoso", "Wijaya", "Pratama", "Kusuma", "Nugroho", "Hidayat",
    "Setiawan", "Lestari", "Rahmawati", "Gunawan", "Purnomo", "Suryadi",
    "Wibowo", "Utami", "Kurniawan", "Mahendra", "Firmansyah", "Handayani",
]

ROLES = [
    "Junior Wealth Advisor",
    "Wealth Advisor",
    "Senior Wealth Advisor",
    "Relationship Manager",
    "Senior Relationship Manager",
    "Equity Sales Executive",
]

STATUSES = ["ACTIVE", "ACTIVE", "ACTIVE", "ACTIVE", "ON_LEAVE", "INACTIVE"]

UPSERT_SQL = """
INSERT INTO bronze.sales_reps (
    rep_id,
    branch_id,
    full_name,
    email,
    role_title,
    hire_date,
    status,
    source_system
)
VALUES %s
ON CONFLICT (rep_id) DO UPDATE SET
    branch_id = EXCLUDED.branch_id,
    full_name = EXCLUDED.full_name,
    email = EXCLUDED.email,
    role_title = EXCLUDED.role_title,
    hire_date = EXCLUDED.hire_date,
    status = EXCLUDED.status,
    source_system = EXCLUDED.source_system,
    ingested_at = NOW();
"""


def random_hire_date(rng: random.Random) -> date:
    start = date(2015, 1, 1)
    end = date(2026, 11, 30)
    span_days = (end - start).days
    return start + timedelta(days=rng.randint(0, span_days))


def inject_dirty_data(record: dict, rng: random.Random) -> tuple[dict, str]:
    """Mutate a clean rep record to simulate realistic bronze-layer ingestion errors."""
    error_type = rng.choice([
        "invalid_branch",
        "bad_email",
        "future_hire_date",
        "messy_casing_whitespace",
        "missing_role_or_status",
    ])

    if error_type == "invalid_branch":
        record["branch_id"] = rng.choice(["BR-999", "UNKNOWN", None])
    elif error_type == "bad_email":
        record["email"] = rng.choice([
            "not-an-email",
            f"{record['full_name'].split()[0].lower()}@invalid-domain",
            "",
        ])
    elif error_type == "future_hire_date":
        record["hire_date"] = date(2029, 6, 15)
    elif error_type == "messy_casing_whitespace":
        record["full_name"] = f"  {record['full_name'].upper()}  "
        record["status"] = rng.choice(["active", "Inactive ", "UNKNOWN_STATUS"])
    elif error_type == "missing_role_or_status":
        record["role_title"] = None
        record["status"] = None

    return record, error_type


def generate_sales_reps(num_reps: int, error_rate: float, seed: int) -> tuple[list[tuple], list[str]]:
    rng = random.Random(seed)
    rows: list[tuple] = []
    injected_logs: list[str] = []

    target_errors = max(1, round(num_reps * error_rate)) if num_reps > 0 else 0
    error_indices = set(rng.sample(range(num_reps), min(target_errors, num_reps)))

    for idx in range(num_reps):
        rep_id = f"REP-{idx + 1:04d}"
        first = rng.choice(FIRST_NAMES)
        last = rng.choice(LAST_NAMES)
        full_name = f"{first} {last}"
        email_slug = f"{first.lower()}.{last.lower()}{idx + 1}"
        record = {
            "rep_id": rep_id,
            "branch_id": rng.choice(BRANCH_IDS),
            "full_name": full_name,
            "email": f"{email_slug}@wealthcrm.co.id",
            "role_title": rng.choice(ROLES),
            "hire_date": random_hire_date(rng),
            "status": rng.choice(STATUSES),
            "source_system": "CRM_EXPORT_ID",
        }

        if idx in error_indices:
            record, err_type = inject_dirty_data(record, rng)
            injected_logs.append(f"{rep_id} -> {err_type}")

        rows.append((
            record["rep_id"],
            record["branch_id"],
            record["full_name"],
            record["email"],
            record["role_title"],
            record["hire_date"],
            record["status"],
            record["source_system"],
        ))

    return rows, injected_logs


def main() -> None:
    rows, injected_logs = generate_sales_reps(NUM_REPS, ERROR_RATE, SEED)

    conn = None
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        with conn:
            with conn.cursor() as cur:
                execute_values(cur, UPSERT_SQL, rows)
                cur.execute("SELECT COUNT(*) FROM bronze.sales_reps;")
                total_in_db = cur.fetchone()[0]

        print(f"Upserted {len(rows)} rows (total in bronze.sales_reps: {total_in_db}).")
        print(f"Injected {len(injected_logs)} error rows (~{len(injected_logs)/max(1, NUM_REPS)*100:.1f}%):")
        for item in injected_logs:
            print("  -", item)

    except Exception as exc:
        print(f"Error seeding bronze.sales_reps: {exc}")
        raise
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    main()