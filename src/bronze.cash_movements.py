import io
import os
import time
import numpy as np
import psycopg2


DB_CONFIG = {
    "host": os.environ.get("PGHOST", "localhost"),
    "port": int(os.environ.get("PGPORT", "5432")),
    "dbname": os.environ.get("PGDATABASE", "crm_project"),
    "user": os.environ.get("PGUSER", "postgres"),
    "password": os.environ.get("PGPASSWORD", "password"),
}

TOTAL_ROWS = int(os.environ.get("NUM_CASH_MOVEMENTS", "500000"))
CHUNK_SIZE = int(os.environ.get("CHUNK_SIZE", "100000"))
NUM_CLIENTS = int(os.environ.get("NUM_CLIENTS", "50000"))
NUM_REPS = int(os.environ.get("NUM_REPS", "100"))
ERROR_RATE = float(os.environ.get("ERROR_RATE", "0.015"))  # ~1.5% dirty rows
SEED = int(os.environ.get("RANDOM_SEED", "42"))

BRANCH_IDS = np.array([f"BR-{i:03d}" for i in range(1, 11)])
REP_IDS = np.array([f"REP-{i:04d}" for i in range(1, NUM_REPS + 1)])
CLIENT_IDS = np.array([f"CLT-{i:06d}" for i in range(1, NUM_CLIENTS + 1)])

MOVEMENT_TYPES = np.array([
    "DEPOSIT",
    "WITHDRAWAL",
    "TRADE_BUY",
    "TRADE_SELL",
    "DIVIDEND",
    "FEE",
    "INTEREST",
])

# Probability weights across movement types
MOVEMENT_PROBS = np.array([0.14, 0.08, 0.34, 0.31, 0.05, 0.05, 0.03])


def format_timestamps_iso(epoch_seconds: np.ndarray) -> list[str]:
    """Convert UTC epoch seconds into ISO timestamp strings with +07:00 (WIB)."""
    wib_sec = epoch_seconds + 7 * 3600
    dt64 = wib_sec.astype("datetime64[s]")
    iso_arr = np.datetime_as_string(dt64, unit="s")
    return [f"{s}+07:00" for s in iso_arr]


def generate_chunk_csv_buffer(
    start_idx: int,
    n: int,
    rng: np.random.Generator,
    start_epoch: int,
    end_epoch: int,
    running_balances: np.ndarray,
) -> io.StringIO:
    """Generate a chunk of cash ledger rows with running balance tracking."""
    client_idx = rng.integers(0, len(CLIENT_IDS), size=n)
    client_ids = CLIENT_IDS[client_idx]
    rep_ids = REP_IDS[rng.integers(0, len(REP_IDS), size=n)]
    branch_ids = BRANCH_IDS[rng.integers(0, len(BRANCH_IDS), size=n)]

    m_types = rng.choice(MOVEMENT_TYPES, size=n, p=MOVEMENT_PROBS)

    # Direction & base amount (IDR) per movement type
    directions = np.where(
        np.isin(m_types, ["DEPOSIT", "TRADE_SELL", "DIVIDEND", "INTEREST"]),
        "CREDIT",
        "DEBIT",
    )

    amounts = np.zeros(n, dtype=np.float64)
    is_deposit = m_types == "DEPOSIT"
    is_withdrawal = m_types == "WITHDRAWAL"
    is_trade = np.isin(m_types, ["TRADE_BUY", "TRADE_SELL"])
    is_dividend = m_types == "DIVIDEND"
    is_fee = m_types == "FEE"
    is_interest = m_types == "INTEREST"

    amounts[is_deposit] = np.round(rng.uniform(5_000_000, 250_000_000, size=is_deposit.sum()), 2)
    amounts[is_withdrawal] = np.round(rng.uniform(2_000_000, 100_000_000, size=is_withdrawal.sum()), 2)
    amounts[is_trade] = np.round(rng.uniform(500_000, 150_000_000, size=is_trade.sum()), 2)
    amounts[is_dividend] = np.round(rng.uniform(100_000, 25_000_000, size=is_dividend.sum()), 2)
    amounts[is_fee] = np.round(rng.uniform(15_000, 500_000, size=is_fee.sum()), 2)
    amounts[is_interest] = np.round(rng.uniform(10_000, 2_000_000, size=is_interest.sum()), 2)

    signed_amounts = np.where(directions == "CREDIT", amounts, -amounts)

    # Track per-client running balance across chunks
    bal_before = running_balances[client_idx].copy()
    bal_after = np.maximum(0.0, np.round(bal_before + signed_amounts, 2))
    running_balances[client_idx] = bal_after

    # Link trade movements to synthetic trade IDs (1..10,000,000)
    trade_nums = rng.integers(1, 10_000_001, size=n)
    ref_trade_ids = [
        f"TRD-{t:010d}" if mt in ("TRADE_BUY", "TRADE_SELL") else ""
        for mt, t in zip(m_types.tolist(), trade_nums.tolist())
    ]

    statuses = rng.choice(
        ["SETTLED", "SETTLED", "SETTLED", "SETTLED", "PENDING", "FAILED"],
        size=n,
    )

    epochs = np.sort(rng.integers(start_epoch, end_epoch, size=n))
    ts_strings = format_timestamps_iso(epochs)

    client_list = client_ids.tolist()
    rep_list = rep_ids.tolist()
    branch_list = branch_ids.tolist()
    type_list = m_types.tolist()
    dir_list = directions.tolist()
    amt_list = amounts.tolist()
    before_list = np.round(bal_before, 2).tolist()
    after_list = bal_after.tolist()
    curr_list = ["IDR"] * n
    status_list = statuses.tolist()
    src_list = ["RDN_LEDGER_FEED"] * n

    # Inject ~1.5% realistic bronze ledger/data errors
    error_mask = rng.random(size=n) < ERROR_RATE
    error_positions = np.flatnonzero(error_mask)
    for pos in error_positions:
        err_kind = int(rng.integers(0, 5))
        if err_kind == 0:
            # Balance math mismatch: balance_after doesn't match balance_before +/- amount
            after_list[pos] = round(float(before_list[pos]) + 999_999.0, 2)
        elif err_kind == 1:
            # Negative or zero amount
            amt_list[pos] = -250_000.0
        elif err_kind == 2:
            # Orphan client or invalid movement_type
            client_list[pos] = "CLT-999999"
            type_list[pos] = "UNKNOWN_TXN"
        elif err_kind == 3:
            # Mismatched direction or bad status
            dir_list[pos] = "SIDEWAYS"
            status_list[pos] = "UNKNOWN_STAT"
        elif err_kind == 4:
            # Invalid timestamp string
            ts_strings[pos] = "BAD_TS_2026"

    buf = io.StringIO()
    for i in range(n):
        movement_id = f"CSH-{start_idx + i + 1:010d}"
        buf.write(
            f"{movement_id}\t{client_list[i]}\t{branch_list[i]}\t{rep_list[i]}\t"
            f"{ref_trade_ids[i]}\t{type_list[i]}\t{dir_list[i]}\t{amt_list[i]}\t"
            f"{before_list[i]}\t{after_list[i]}\t{curr_list[i]}\t{status_list[i]}\t"
            f"{ts_strings[i]}\t{src_list[i]}\n"
        )
    buf.seek(0)
    return buf


def main() -> None:
    t0 = time.perf_counter()
    rng = np.random.default_rng(SEED)

    # Seed initial client cash balances (e.g., Rp 10M to Rp 500M) so early debits don't hit zero immediately
    running_balances = np.round(rng.uniform(10_000_000, 500_000_000, size=NUM_CLIENTS), 2)

    start_epoch = int(np.datetime64("2024-01-01T00:00:00", "s").astype("int64"))
    end_epoch = int(np.datetime64("2026-12-08T16:00:00", "s").astype("int64"))

    copy_sql = """
        COPY bronze.cash_movements (
            movement_id,
            client_id,
            branch_id,
            rep_id,
            reference_trade_id,
            movement_type,
            direction,
            amount,
            balance_before,
            balance_after,
            currency_code,
            status,
            movement_ts_raw,
            source_system
        )
        FROM STDIN WITH (FORMAT CSV, DELIMITER E'\\t', NULL '')
    """

    conn = None
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        with conn:
            with conn.cursor() as cur:
                cur.execute("TRUNCATE TABLE bronze.cash_movements;")

                loaded = 0
                while loaded < TOTAL_ROWS:
                    n = min(CHUNK_SIZE, TOTAL_ROWS - loaded)
                    buf = generate_chunk_csv_buffer(
                        loaded, n, rng, start_epoch, end_epoch, running_balances
                    )
                    cur.copy_expert(copy_sql, buf)
                    loaded += n
                    elapsed = time.perf_counter() - t0
                    print(f"Loaded {loaded:,} / {TOTAL_ROWS:,} rows ({elapsed:.1f}s)")

                cur.execute("SELECT COUNT(*) FROM bronze.cash_movements;")
                final_count = cur.fetchone()[0]

        total_elapsed = time.perf_counter() - t0
        print(f"Done. Total rows in bronze.cash_movements: {final_count:,} in {total_elapsed:.1f}s.")

    except Exception as exc:
        print(f"Error loading bronze.cash_movements: {exc}")
        raise
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    main()