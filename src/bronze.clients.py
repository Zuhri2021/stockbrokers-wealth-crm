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

NUM_CLIENTS = int(os.environ.get("NUM_CLIENTS", "50000"))
ERROR_RATE = float(os.environ.get("ERROR_RATE", "0.015"))  # ~1.5% bad/missing rows
SEED = int(os.environ.get("RANDOM_SEED", "42"))

BRANCH_IDS = [f"BR-{i:03d}" for i in range(1, 11)]
NUM_REPS = int(os.environ.get("NUM_REPS", "100"))
REP_IDS = [f"REP-{i:04d}" for i in range(1, NUM_REPS + 1)]

FIRST_NAMES = [
    "Budi", "Siti", "Rizky", "Ayu", "Dimas", "Nadia", "Fajar", "Putri",
    "Arif", "Dewi", "Hendra", "Laras", "Yoga", "Intan", "Bayu", "Citra",
    "Rama", "Sari", "Galih", "Maya", "Bagus", "Rina", "Taufik", "Wulan",
    "Agung", "Dian", "Eka", "Gilang", " Ratna", "Wahyu",
]

LAST_NAMES = [
    "Santoso", "Wijaya", "Pratama", "Kusuma", "Nugroho", "Hidayat",
    "Setiawan", "Lestari", "Rahmawati", "Gunawan", "Purnomo", "Suryadi",
    "Wibowo", "Utami", "Kurniawan", "Mahendra", "Firmansyah", "Handayani",
]

LOCATIONS = [
    ("Jakarta Selatan", "DKI Jakarta"),
    ("Jakarta Utara", "DKI Jakarta"),
    ("Bandung", "Jawa Barat"),
    ("Semarang", "Jawa Tengah"),
    ("Yogyakarta", "DI Yogyakarta"),
    ("Surabaya", "Jawa Timur"),
    ("Denpasar", "Bali"),
    ("Medan", "Sumatera Utara"),
    ("Makassar", "Sulawesi Selatan"),
]

GENDERS = ["Male", "Female"]
KYC_STATUSES = ["VERIFIED", "VERIFIED", "VERIFIED", "PENDING", "EXPIRED"]
RISK_PROFILES = ["Conservative", "Moderate", "Balanced", "Growth", "Aggressive"]
SEGMENTS = ["Retail", "Affluent", "High Net Worth", "Priority"]

UPSERT_SQL = """
INSERT INTO bronze.clients (
    client_id,
    branch_id,
    rep_id,
    full_name,
    email,
    phone,
    birth_date,
    gender,
    city,
    province,
    kyc_status,
    risk_profile,
    segment,
    created_at_raw,
    source_system
)
VALUES %s
ON CONFLICT (client_id) DO UPDATE SET
    branch_id = EXCLUDED.branch_id,
    rep_id = EXCLUDED.rep_id,
    full_name = EXCLUDED.full_name,
    email = EXCLUDED.email,
    phone = EXCLUDED.phone,
    birth_date = EXCLUDED.birth_date,
    gender = EXCLUDED.gender,
    city = EXCLUDED.city,
    province = EXCLUDED.province,
    kyc_status = EXCLUDED.kyc_status,
    risk_profile = EXCLUDED.risk_profile,
    segment = EXCLUDED.segment,
    created_at_raw = EXCLUDED.created_at_raw,
    source_system = EXCLUDED.source_system,
    ingested_at = NOW();
"""


def random_birth_date(rng: random.Random) -> date:
    # Roughly ages 21 to 70 as of late 2026
    start = date(1956, 1, 1)
    end = date(2005, 12, 31)
    return start + timedelta(days=rng.randint(0, (end - start).days))


def random_created_at_raw(rng: random.Random) -> str:
    start = date(2020, 1, 1)
    end = date(2026, 12, 7)
    d = start + timedelta(days=rng.randint(0, (end - start).days))
    hour = rng.randint(8, 20)
    minute = rng.randint(0, 59)
    second = rng.randint(0, 59)
    # Mix a few string formats typical of raw CRM exports
    fmt = rng.choice(["iso", "slash", "space"])
    if fmt == "iso":
        return f"{d.isoformat()}T{hour:02d}:{minute:02d}:{second:02d}+07:00"
    if fmt == "slash":
        return f"{d.day:02d}/{d.month:02d}/{d.year} {hour:02d}:{minute:02d}"
    return f"{d.isoformat()} {hour:02d}:{minute:02d}:{second:02d}"


def inject_dirty_data(record: dict, rng: random.Random) -> tuple[dict, str]:
    """Mutate a clean client record to simulate realistic bronze missing/bad data."""
    error_type = rng.choice([
        "missing_required_fields",
        "bad_email_and_phone",
        "invalid_birth_date",
        "orphan_branch_or_rep",
        "bad_enums_and_timestamp",
    ])

    if error_type == "missing_required_fields":
        record["full_name"] = rng.choice([None, "", "   "])
        record["email"] = None
    elif error_type == "bad_email_and_phone":
        record["email"] = rng.choice(["broken-email", "user@no_tld", " "])
        record["phone"] = rng.choice(["000", "abc-phone", None])
    elif error_type == "invalid_birth_date":
        # Underage or implausible future/ancient date
        record["birth_date"] = rng.choice([date(2028, 3, 10), date(1895, 1, 1)])
    elif error_type == "orphan_branch_or_rep":
        record["branch_id"] = rng.choice(["BR-999", None])
        record["rep_id"] = rng.choice(["REP-9999", None])
    elif error_type == "bad_enums_and_timestamp":
        record["kyc_status"] = rng.choice(["UNKNOWN_KYC", None, "verified"])
        record["risk_profile"] = rng.choice(["YOLO", None])
        record["created_at_raw"] = rng.choice(["not-a-timestamp", "32/13/2025", None])

    return record, error_type


def generate_clients(num_clients: int, error_rate: float, seed: int) -> tuple[list[tuple], dict[str, int]]:
    rng = random.Random(seed)
    rows: list[tuple] = []
    error_counts: dict[str, int] = {}

    target_errors = max(1, round(num_clients * error_rate)) if num_clients > 0 else 0
    error_indices = set(rng.sample(range(num_clients), min(target_errors, num_clients)))

    for idx in range(num_clients):
        client_id = f"CLT-{idx + 1:06d}"
        first = rng.choice(FIRST_NAMES).strip()
        last = rng.choice(LAST_NAMES).strip()
        full_name = f"{first} {last}"
        city, province = rng.choice(LOCATIONS)
        phone_tail = rng.randint(10000000, 99999999)

        record = {
            "client_id": client_id,
            "branch_id": rng.choice(BRANCH_IDS),
            "rep_id": rng.choice(REP_IDS),
            "full_name": full_name,
            "email": f"{first.lower()}.{last.lower()}.{idx + 1}@mail.id",
            "phone": f"+6281{phone_tail}",
            "birth_date": random_birth_date(rng),
            "gender": rng.choice(GENDERS),
            "city": city,
            "province": province,
            "kyc_status": rng.choice(KYC_STATUSES),
            "risk_profile": rng.choice(RISK_PROFILES),
            "segment": rng.choice(SEGMENTS),
            "created_at_raw": random_created_at_raw(rng),
            "source_system": "CRM_CSV_ID",
        }

        if idx in error_indices:
            record, err_type = inject_dirty_data(record, rng)
            error_counts[err_type] = error_counts.get(err_type, 0) + 1

        rows.append((
            record["client_id"],
            record["branch_id"],
            record["rep_id"],
            record["full_name"],
            record["email"],
            record["phone"],
            record["birth_date"],
            record["gender"],
            record["city"],
            record["province"],
            record["kyc_status"],
            record["risk_profile"],
            record["segment"],
            record["created_at_raw"],
            record["source_system"],
        ))

    return rows, error_counts


def main() -> None:
    rows, error_counts = generate_clients(NUM_CLIENTS, ERROR_RATE, SEED)

    conn = None
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        with conn:
            with conn.cursor() as cur:
                execute_values(cur, UPSERT_SQL, rows, page_size=1000)
                cur.execute("SELECT COUNT(*) FROM bronze.clients;")
                total_in_db = cur.fetchone()[0]

        total_injected = sum(error_counts.values())
        print(f"Upserted {len(rows)} rows (total in bronze.clients: {total_in_db}).")
        print(f"Injected {total_injected} bad/missing rows (~{total_injected/max(1, NUM_CLIENTS)*100:.2f}%):")
        for err_type, cnt in sorted(error_counts.items()):
            print(f"  - {err_type}: {cnt}")

    except Exception as exc:
        print(f"Error seeding bronze.clients: {exc}")
        raise
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    main()