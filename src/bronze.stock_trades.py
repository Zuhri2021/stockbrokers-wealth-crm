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

TOTAL_ROWS = int(os.environ.get("NUM_TRADES", "10000000"))
CHUNK_SIZE = int(os.environ.get("CHUNK_SIZE", "500000"))
NUM_CLIENTS = int(os.environ.get("NUM_CLIENTS", "50000"))
NUM_REPS = int(os.environ.get("NUM_REPS", "100"))
ERROR_RATE = float(os.environ.get("ERROR_RATE", "0.015"))  # ~1.5% dirty rows
SEED = int(os.environ.get("RANDOM_SEED", "42"))

# IDX KOMPAS100 tickers + baseline reference prices (IDR)
TICKERS_AND_BASE_PRICES = [
    ("BBCA", 9850), ("BBRI", 4680), ("BMRI", 6450), ("BBNI", 4920), ("BBTN", 1320),
    ("BRIS", 2940), ("ARTO", 2680), ("BBYB", 290), ("BFIN", 960), ("PNLF", 410),
    ("AMMN", 8800), ("MDKA", 2340), ("MBMA", 540), ("EMAS", 1150), ("NCKL", 920),
    ("INCO", 3850), ("ANTM", 1520), ("TINS", 1180), ("ARCI", 310), ("PSAB", 260),
    ("TPIA", 7900), ("BRPT", 1040), ("INKP", 7650), ("SMGR", 3620), ("AADI", 7850),
    ("ADRO", 2540), ("ADMR", 1340), ("PTBA", 2780), ("ITMG", 25900), ("HRUM", 1260),
    ("BUMI", 135), ("BRMS", 390), ("INDY", 1560), ("TOBA", 480), ("SGER", 590),
    ("RMKE", 460), ("MEDC", 1310), ("PGAS", 1580), ("AKRA", 1460), ("ELSA", 470),
    ("ENRG", 240), ("RAJA", 2180), ("PTRO", 2150), ("DEWA", 95), ("BULL", 155),
    ("PGEO", 1080), ("CUAN", 7600), ("ASII", 5025), ("UNTR", 26400), ("BNBR", 65),
    ("IMPC", 340), ("SMIL", 320), ("JSMR", 4680), ("ICBP", 11450), ("INDF", 7150),
    ("MYOR", 2650), ("CMRY", 5200), ("CPIN", 4960), ("JPFA", 1780), ("UNVR", 2120),
    ("GGRM", 14200), ("AMRT", 2980), ("DSNG", 940), ("LSIP", 1020), ("TAPG", 840),
    ("ACES", 820), ("MAPI", 1510), ("MAPA", 980), ("ERAA", 430), ("BUVA", 85),
    ("MINA", 75), ("KPIG", 145), ("HRTA", 410), ("KLBF", 1540), ("MIKA", 2890),
    ("HEAL", 1360), ("TLKM", 2840), ("ISAT", 2460), ("EXCL", 2320), ("TOWR", 780),
    ("WIFI", 420), ("EMTK", 460), ("SCMA", 155), ("GOTO", 68), ("BUKA", 125),
    ("WIRG", 105), ("BSDE", 1120), ("PWON", 440), ("CTRA", 1240), ("SMRA", 590),
    ("KIJA", 195), ("BKSL", 78), ("SSIA", 1180), ("PANI", 6400), ("ESSA", 890),
]

BRANCH_IDS = np.array([f"BR-{i:03d}" for i in range(1, 11)])
REP_IDS = np.array([f"REP-{i:04d}" for i in range(1, NUM_REPS + 1)])
CLIENT_IDS = np.array([f"CLT-{i:06d}" for i in range(1, NUM_CLIENTS + 1)])
TICKERS = np.array([t[0] for t in TICKERS_AND_BASE_PRICES])
BASE_PRICES = np.array([t[1] for t in TICKERS_AND_BASE_PRICES], dtype=np.float64)

SIDES = np.array(["BUY", "SELL"])
ORDER_TYPES = np.array(["LIMIT", "MARKET", "LIMIT", "LIMIT"])  # Mostly LIMIT like IDX orders


def get_tick_size_vectorized(prices: np.ndarray) -> np.ndarray:
    """IDX minimum price increment (tick size) by share price bracket (IDR)."""
    ticks = np.ones_like(prices, dtype=np.int64)
    ticks = np.where((prices >= 200) & (prices < 500), 2, ticks)
    ticks = np.where((prices >= 500) & (prices < 2000), 5, ticks)
    ticks = np.where((prices >= 2000) & (prices < 5000), 10, ticks)
    ticks = np.where(prices >= 5000, 25, ticks)
    return ticks


def snap_to_tick(raw_prices: np.ndarray) -> np.ndarray:
    """Round prices to valid IDX tick increments (minimum price Rp 50)."""
    clipped = np.maximum(50.0, raw_prices)
    ticks = get_tick_size_vectorized(clipped)
    snapped = np.round(clipped / ticks) * ticks
    # Re-check bracket in rounding boundary cases and enforce >= 50
    ticks2 = get_tick_size_vectorized(snapped)
    snapped = np.maximum(50.0, np.round(snapped / ticks2) * ticks2)
    return snapped.astype(np.int64)


def format_timestamps_iso(epoch_seconds: np.ndarray) -> list[str]:
    """Convert epoch seconds (UTC) into ISO timestamp strings with +07:00 (WIB)."""
    # Shift by +7 hours for Jakarta time display
    wib_sec = epoch_seconds + 7 * 3600
    dt64 = wib_sec.astype("datetime64[s]")
    # Format as YYYY-MM-DDTHH:MM:SS+07:00
    iso_arr = np.datetime_as_string(dt64, unit="s")
    return [f"{s}+07:00" for s in iso_arr]


def generate_chunk_csv_buffer(
    start_idx: int,
    n: int,
    rng: np.random.Generator,
    start_epoch: int,
    end_epoch: int,
) -> io.StringIO:
    """Generate a chunk of stock trade rows respecting open-close range, tick size, and 100-share lots."""
    sec_idx = rng.integers(0, len(TICKERS), size=n)
    tickers = TICKERS[sec_idx]
    base = BASE_PRICES[sec_idx]

    # 1. Open price around base price (+/- 25%), snapped to IDX tick size
    open_raw = base * rng.uniform(0.75, 1.25, size=n)
    open_price = snap_to_tick(open_raw)

    # 2. Intraday range (closing price - open price): typically within -8% to +8% of open,
    # snapped to the tick size corresponding to open_price
    open_ticks = get_tick_size_vectorized(open_price)
    pct_move = rng.normal(loc=0.0, scale=0.03, size=n)
    pct_move = np.clip(pct_move, -0.10, 0.10)
    raw_close = open_price * (1.0 + pct_move)
    close_price = snap_to_tick(raw_close)

    # Execution price lies between open_price and close_price (inclusive), snapped to tick size
    low_p = np.minimum(open_price, close_price)
    high_p = np.maximum(open_price, close_price)
    exec_raw = low_p + rng.random(size=n) * (high_p - low_p)
    price = snap_to_tick(exec_raw)

    # 3. Lot sizing: 1 lot = 100 shares (lots mostly 1 to 200, occasional larger blocks)
    lots = np.where(
        rng.random(size=n) < 0.95,
        rng.integers(1, 201, size=n),
        rng.integers(201, 2001, size=n),
    )
    quantity = lots * 100  # Exact multiple of 100 shares

    sides = SIDES[rng.integers(0, len(SIDES), size=n)]
    order_types = ORDER_TYPES[rng.integers(0, len(ORDER_TYPES), size=n)]

    # Approximate IDX brokerage fee (~0.15% buy / ~0.25% sell) and seller final tax (0.1% on SELL)
    gross_val = quantity.astype(np.float64) * price.astype(np.float64)
    fee_rate = np.where(sides == "BUY", 0.0015, 0.0025)
    fee_amount = np.round(gross_val * fee_rate, 2)
    tax_amount = np.where(sides == "SELL", np.round(gross_val * 0.001, 2), 0.0)

    epochs = rng.integers(start_epoch, end_epoch, size=n)
    ts_strings = format_timestamps_iso(epochs)

    client_ids = CLIENT_IDS[rng.integers(0, len(CLIENT_IDS), size=n)].tolist()
    rep_ids = REP_IDS[rng.integers(0, len(REP_IDS), size=n)].tolist()
    branch_ids = BRANCH_IDS[rng.integers(0, len(BRANCH_IDS), size=n)].tolist()
    ticker_list = tickers.tolist()
    side_list = sides.tolist()
    order_type_list = order_types.tolist()
    qty_list = quantity.tolist()
    price_list = price.tolist()
    fee_list = fee_amount.tolist()
    tax_list = tax_amount.tolist()
    curr_list = ["IDR"] * n
    src_list = ["OMS_IDX_FEED"] * n

    # 4. Inject ~1.5% realistic bronze errors
    error_mask = rng.random(size=n) < ERROR_RATE
    error_positions = np.flatnonzero(error_mask)
    for pos in error_positions:
        err_kind = int(rng.integers(0, 6))
        if err_kind == 0:
            # Non-lot quantity (not a multiple of 100) or zero/negative
            qty_list[pos] = int(rng.choice([50, 125, 10, -100, 0]))
        elif err_kind == 1:
            # Price off-tick (e.g., +1 on a >= Rp 5,000 stock where tick is Rp 25)
            price_list[pos] = int(price_list[pos]) + 1
        elif err_kind == 2:
            # Orphan client/branch/rep
            client_ids[pos] = "CLT-999999"
            branch_ids[pos] = "BR-999"
        elif err_kind == 3:
            # Bad side or missing order_type
            side_list[pos] = "HOLD"
            order_type_list[pos] = ""
        elif err_kind == 4:
            # Bad timestamp string
            ts_strings[pos] = "INVALID_TS"
        elif err_kind == 5:
            # Missing currency / negative fee
            curr_list[pos] = ""
            fee_list[pos] = -500.0

    buf = io.StringIO()
    for i in range(n):
        trade_id = f"TRD-{start_idx + i + 1:010d}"
        buf.write(
            f"{trade_id}\t{client_ids[i]}\t{rep_ids[i]}\t{branch_ids[i]}\t"
            f"{ticker_list[i]}\t{side_list[i]}\t{order_type_list[i]}\t"
            f"{qty_list[i]}\t{price_list[i]}\t{fee_list[i]}\t{tax_list[i]}\t"
            f"{curr_list[i]}\t{ts_strings[i]}\t{src_list[i]}\n"
        )
    buf.seek(0)
    return buf


def main() -> None:
    t0 = time.perf_counter()
    rng = np.random.default_rng(SEED)

    # Trade window: 2024-01-01 to 2026-12-08 (UTC epoch seconds)
    start_epoch = int(np.datetime64("2024-01-01T00:00:00", "s").astype("int64"))
    end_epoch = int(np.datetime64("2026-12-08T16:00:00", "s").astype("int64"))

    copy_sql = """
        COPY bronze.stock_trades (
            trade_id,
            client_id,
            rep_id,
            branch_id,
            ticker,
            side,
            order_type,
            quantity,
            price,
            fee_amount,
            tax_amount,
            currency_code,
            trade_timestamp_raw,
            source_system
        )
        FROM STDIN WITH (FORMAT CSV, DELIMITER E'\\t', NULL '')
    """

    conn = None
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        with conn:
            with conn.cursor() as cur:
                # Truncate first if re-running a fresh 10M load so trade_id PKs don't conflict
                cur.execute("TRUNCATE TABLE bronze.stock_trades;")

                loaded = 0
                while loaded < TOTAL_ROWS:
                    n = min(CHUNK_SIZE, TOTAL_ROWS - loaded)
                    buf = generate_chunk_csv_buffer(loaded, n, rng, start_epoch, end_epoch)
                    cur.copy_expert(copy_sql, buf)
                    loaded += n
                    elapsed = time.perf_counter() - t0
                    print(f"Loaded {loaded:,} / {TOTAL_ROWS:,} rows ({elapsed:.1f}s)")

                cur.execute("SELECT COUNT(*) FROM bronze.stock_trades;")
                final_count = cur.fetchone()[0]

        total_elapsed = time.perf_counter() - t0
        print(f"Done. Total rows in bronze.stock_trades: {final_count:,} in {total_elapsed:.1f}s.")

    except Exception as exc:
        print(f"Error loading bronze.stock_trades: {exc}")
        raise
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    main()