import os
import random
from datetime import datetime, timedelta, timezone
import psycopg2
from psycopg2.extras import execute_values


DB_CONFIG = {
    "host": os.environ.get("PGHOST", "localhost"),
    "port": int(os.environ.get("PGPORT", "5432")),
    "dbname": os.environ.get("PGDATABASE", "crm_project"),
    "user": os.environ.get("PGUSER", "postgres"),
    "password": os.environ.get("PGPASSWORD", "password"),
}

NUM_INTERACTIONS = int(os.environ.get("NUM_INTERACTIONS", "25000"))
NUM_CLIENTS = int(os.environ.get("NUM_CLIENTS", "50000"))
NUM_REPS = int(os.environ.get("NUM_REPS", "100"))
ERROR_RATE = float(os.environ.get("ERROR_RATE", "0.015"))  # ~1.5% dirty rows
SEED = int(os.environ.get("RANDOM_SEED", "42"))

CLIENT_IDS = [f"CLT-{i:06d}" for i in range(1, NUM_CLIENTS + 1)]
REP_IDS = [f"REP-{i:04d}" for i in range(1, NUM_REPS + 1)]

CHANNELS = ["Phone Call", "WhatsApp", "In-Person Meeting", "Video Call", "Email", "Client Portal"]

TOPICS = [
    "Portfolio Rebalancing",
    "IDX KOMPAS100 Outlook",
    "Risk Profile Review",
    "Dividend Income Strategy",
    "IPO & Corporate Action Briefing",
    "Cash Allocation & Liquidity",
    "Tax & Fee Clarification",
    "Onboarding & KYC Follow-Up",
]

OUTCOMES = [
    "Trade Executed",
    "Follow-Up Scheduled",
    "Proposal Sent",
    "No Action Required",
    "Client Declined",
    "Escalated to Senior Advisor",
]

NOTES_TEMPLATES = [
    "Reviewed client portfolio exposure across IDX banking and mining stocks; client comfortable with current weightings.",
    "Discussed quarterly dividend yield expectations and cash buffer before next market window.",
    "Walked through risk tolerance questionnaire following recent market volatility.",
    "Shared research summary on KOMPAS100 blue-chip names; client requested follow-up next week.",
    "Confirmed KYC document renewal status and updated preferred communication channel.",
    "Explained brokerage commission and sell-tax breakdown on recent equity orders.",
]

UPSERT_SQL = """
INSERT INTO bronze.advisory_interactions (
    interaction_id,
    client_id,
    rep_id,
    channel,
    topic,
    outcome,
    notes,
    interaction_ts_raw,
    source_system
)
VALUES %s
ON CONFLICT (interaction_id) DO UPDATE SET
    client_id = EXCLUDED.client_id,
    rep_id = EXCLUDED.rep_id,
    channel = EXCLUDED.channel,
    topic = EXCLUDED.topic,
    outcome = EXCLUDED.outcome,
    notes = EXCLUDED.notes,
    interaction_ts_raw = EXCLUDED.interaction_ts_raw,
    source_system = EXCLUDED.source_system,
    ingested_at = NOW();
"""


def random_interaction_ts_raw(rng: random.Random) -> str:
    wib = timezone(timedelta(hours=7))
    start = datetime(2024, 1, 1, 8, 0, 0, tzinfo=wib)
    end = datetime(2026, 12, 8, 17, 0, 0, tzinfo=wib)
    delta_sec = int((end - start).total_seconds())
    dt = start + timedelta(seconds=rng.randint(0, delta_sec))

    fmt = rng.choice(["iso", "space", "slash"])
    if fmt == "iso":
        return dt.isoformat()
    if fmt == "slash":
        return dt.strftime("%d/%m/%Y %H:%M:%S")
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def inject_dirty_data(record: dict, rng: random.Random) -> tuple[dict, str]:
    """Mutate a clean interaction row to simulate realistic bronze ingestion errors."""
    error_type = rng.choice([
        "orphan_client_or_rep",
        "missing_channel_or_topic",
        "invalid_timestamp_raw",
        "unknown_outcome_and_casing",
        "empty_notes_and_whitespace",
    ])

    if error_type == "orphan_client_or_rep":
        record["client_id"] = rng.choice(["CLT-999999", None])
        record["rep_id"] = rng.choice(["REP-9999", None])
    elif error_type == "missing_channel_or_topic":
        record["channel"] = rng.choice([None, "", "   "])
        record["topic"] = None
    elif error_type == "invalid_timestamp_raw":
        record["interaction_ts_raw"] = rng.choice(["NOT_A_DATE", "2026-13-45 99:00:00", None])
    elif error_type == "unknown_outcome_and_casing":
        record["outcome"] = rng.choice(["UNKNOWN_OUTCOME", "trade executed ", None])
        record["channel"] = record["channel"].lower() if record["channel"] else "phone call"
    elif error_type == "empty_notes_and_whitespace":
        record["notes"] = rng.choice([None, "", "   "])

    return record, error_type


def generate_interactions(
    num_interactions: int,
    error_rate: float,
    seed: int,
) -> tuple[list[tuple], dict[str, int]]:
    rng = random.Random(seed)
    rows: list[tuple] = []
    error_counts: dict[str, int] = {}

    target_errors = max(1, round(num_interactions * error_rate)) if num_interactions > 0 else 0
    error_indices = set(rng.sample(range(num_interactions), min(target_errors, num_interactions)))

    for idx in range(num_interactions):
        interaction_id = f"ADV-{idx + 1:08d}"
        record = {
            "interaction_id": interaction_id,
            "client_id": rng.choice(CLIENT_IDS),
            "rep_id": rng.choice(REP_IDS),
            "channel": rng.choice(CHANNELS),
            "topic": rng.choice(TOPICS),
            "outcome": rng.choice(OUTCOMES),
            "notes": rng.choice(NOTES_TEMPLATES),
            "interaction_ts_raw": random_interaction_ts_raw(rng),
            "source_system": "CRM_ADVISORY_LOG",
        }

        if idx in error_indices:
            record, err_type = inject_dirty_data(record, rng)
            error_counts[err_type] = error_counts.get(err_type, 0) + 1

        rows.append((
            record["interaction_id"],
            record["client_id"],
            record["rep_id"],
            record["channel"],
            record["topic"],
            record["outcome"],
            record["notes"],
            record["interaction_ts_raw"],
            record["source_system"],
        ))

    return rows, error_counts


def main() -> None:
    rows, error_counts = generate_interactions(NUM_INTERACTIONS, ERROR_RATE, SEED)

    conn = None
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        with conn:
            with conn.cursor() as cur:
                execute_values(cur, UPSERT_SQL, rows, page_size=2500)
                cur.execute("SELECT COUNT(*) FROM bronze.advisory_interactions;")
                total_in_db = cur.fetchone()[0]

        total_injected = sum(error_counts.values())
        print(f"Upserted {len(rows):,} rows (total in bronze.advisory_interactions: {total_in_db:,}).")
        print(f"Injected {total_injected:,} dirty rows (~{total_injected/max(1, NUM_INTERACTIONS)*100:.2f}%):")
        for err_type, cnt in sorted(error_counts.items()):
            print(f"  - {err_type}: {cnt:,}")

    except Exception as exc:
        print(f"Error seeding bronze.advisory_interactions: {exc}")
        raise
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    main()