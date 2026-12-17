import os
import random
import psycopg2
from psycopg2.extras import execute_values


DB_CONFIG = {
    "host": os.environ.get("PGHOST", "localhost"),
    "port": int(os.environ.get("PGPORT", "5432")),
    "dbname": os.environ.get("PGDATABASE", "crm_project"),
    "user": os.environ.get("PGUSER", "postgres"),
    "password": os.environ.get("PGPASSWORD", "password"),
}

ERROR_RATE = float(os.environ.get("ERROR_RATE", "0.015"))  # ~1-2% dirty rows
SEED = int(os.environ.get("RANDOM_SEED", "42"))

# IDX KOMPAS100 constituent universe: (ticker, company_name, sector, industry)
KOMPAS100_STOCKS = [
    ("BBCA", "PT Bank Central Asia Tbk", "Financials", "Banks"),
    ("BBRI", "PT Bank Rakyat Indonesia (Persero) Tbk", "Financials", "Banks"),
    ("BMRI", "PT Bank Mandiri (Persero) Tbk", "Financials", "Banks"),
    ("BBNI", "PT Bank Negara Indonesia (Persero) Tbk", "Financials", "Banks"),
    ("BBTN", "PT Bank Tabungan Negara (Persero) Tbk", "Financials", "Banks"),
    ("BRIS", "PT Bank Syariah Indonesia Tbk", "Financials", "Banks"),
    ("ARTO", "PT Bank Jago Tbk", "Financials", "Banks"),
    ("BBYB", "PT Bank Neo Commerce Tbk", "Financials", "Banks"),
    ("BFIN", "PT BFI Finance Indonesia Tbk", "Financials", "Consumer Finance"),
    ("PNLF", "PT Panin Financial Tbk", "Financials", "Diversified Financials"),
    ("AMMN", "PT Amman Mineral Internasional Tbk", "Basic Materials", "Metals & Mining"),
    ("MDKA", "PT Merdeka Copper Gold Tbk", "Basic Materials", "Metals & Mining"),
    ("MBMA", "PT Merdeka Battery Materials Tbk", "Basic Materials", "Metals & Mining"),
    ("EMAS", "PT Merdeka Gold Resources Tbk", "Basic Materials", "Metals & Mining"),
    ("NCKL", "PT Trimegah Bangun Persada Tbk", "Basic Materials", "Metals & Mining"),
    ("INCO", "PT Vale Indonesia Tbk", "Basic Materials", "Metals & Mining"),
    ("ANTM", "PT Aneka Tambang Tbk", "Basic Materials", "Metals & Mining"),
    ("TINS", "PT Timah Tbk", "Basic Materials", "Metals & Mining"),
    ("ARCI", "PT Archi Indonesia Tbk", "Basic Materials", "Metals & Mining"),
    ("PSAB", "PT J Resources Asia Pasifik Tbk", "Basic Materials", "Metals & Mining"),
    ("TPIA", "PT Chandra Asri Pacific Tbk", "Basic Materials", "Chemicals"),
    ("BRPT", "PT Barito Pacific Tbk", "Basic Materials", "Chemicals"),
    ("INKP", "PT Indah Kiat Pulp & Paper Tbk", "Basic Materials", "Paper & Forest Products"),
    ("SMGR", "PT Semen Indonesia (Persero) Tbk", "Basic Materials", "Construction Materials"),
    ("AADI", "PT Adaro Andalan Indonesia Tbk", "Energy", "Coal & Consumable Fuels"),
    ("ADRO", "PT Alamtri Resources Indonesia Tbk", "Energy", "Coal & Consumable Fuels"),
    ("ADMR", "PT Alamtri Minerals Indonesia Tbk", "Basic Materials", "Metals & Mining"),
    ("PTBA", "PT Bukit Asam Tbk", "Energy", "Coal & Consumable Fuels"),
    ("ITMG", "PT Indo Tambangraya Megah Tbk", "Energy", "Coal & Consumable Fuels"),
    ("HRUM", "PT Harum Energy Tbk", "Energy", "Coal & Consumable Fuels"),
    ("BUMI", "PT Bumi Resources Tbk", "Energy", "Coal & Consumable Fuels"),
    ("BRMS", "PT Bumi Resources Minerals Tbk", "Basic Materials", "Metals & Mining"),
    ("INDY", "PT Indika Energy Tbk", "Energy", "Coal & Consumable Fuels"),
    ("TOBA", "PT TBS Energi Utama Tbk", "Energy", "Coal & Consumable Fuels"),
    ("SGER", "PT Sumber Global Energy Tbk", "Energy", "Coal & Consumable Fuels"),
    ("RMKE", "PT RMK Energy Tbk", "Energy", "Coal & Consumable Fuels"),
    ("MEDC", "PT Medco Energi Internasional Tbk", "Energy", "Oil, Gas & Consumable Fuels"),
    ("PGAS", "PT Perusahaan Gas Negara Tbk", "Utilities", "Gas Utilities"),
    ("AKRA", "PT AKR Corporindo Tbk", "Energy", "Oil & Gas Refining & Marketing"),
    ("ELSA", "PT Elnusa Tbk", "Energy", "Oil & Gas Equipment & Services"),
    ("ENRG", "PT Energi Mega Persada Tbk", "Energy", "Oil, Gas & Consumable Fuels"),
    ("RAJA", "PT Rukun Raharja Tbk", "Energy", "Oil, Gas & Consumable Fuels"),
    ("PTRO", "PT Petrosea Tbk", "Energy", "Oil & Gas Equipment & Services"),
    ("DEWA", "PT Darma Henwa Tbk", "Energy", "Oil & Gas Equipment & Services"),
    ("BULL", "PT Buana Lintas Lautan Tbk", "Energy", "Oil & Gas Storage & Transportation"),
    ("PGEO", "PT Pertamina Geothermal Energy Tbk", "Utilities", "Renewable Electricity"),
    ("CUAN", "PT Petrindo Jaya Kreasi Tbk", "Energy", "Coal & Consumable Fuels"),
    ("ASII", "PT Astra International Tbk", "Industrials", "Conglomerates"),
    ("UNTR", "PT United Tractors Tbk", "Industrials", "Industrial Machinery"),
    ("BNBR", "PT Bakrie & Brothers Tbk", "Industrials", "Conglomerates"),
    ("IMPC", "PT Impack Pratama Industri Tbk", "Industrials", "Building Products"),
    ("SMIL", "PT Sarana Mitra Luas Tbk", "Industrials", "Industrial Equipment Rental"),
    ("JSMR", "PT Jasa Marga (Persero) Tbk", "Industrials", "Highways & Railtracks"),
    ("ICBP", "PT Indofood CBP Sukses Makmur Tbk", "Consumer Non-Cyclicals", "Packaged Foods & Meats"),
    ("INDF", "PT Indofood Sukses Makmur Tbk", "Consumer Non-Cyclicals", "Packaged Foods & Meats"),
    ("MYOR", "PT Mayora Indah Tbk", "Consumer Non-Cyclicals", "Packaged Foods & Meats"),
    ("CMRY", "PT Cisarua Mountain Dairy Tbk", "Consumer Non-Cyclicals", "Packaged Foods & Meats"),
    ("CPIN", "PT Charoen Pokphand Indonesia Tbk", "Consumer Non-Cyclicals", "Packaged Foods & Meats"),
    ("JPFA", "PT Japfa Comfeed Indonesia Tbk", "Consumer Non-Cyclicals", "Packaged Foods & Meats"),
    ("UNVR", "PT Unilever Indonesia Tbk", "Consumer Non-Cyclicals", "Household Products"),
    ("GGRM", "PT Gudang Garam Tbk", "Consumer Non-Cyclicals", "Tobacco"),
    ("AMRT", "PT Sumber Alfaria Trijaya Tbk", "Consumer Non-Cyclicals", "Food Retail"),
    ("DSNG", "PT Dharma Satya Nusantara Tbk", "Consumer Non-Cyclicals", "Plantations & Agricultural Products"),
    ("LSIP", "PT PP London Sumatra Indonesia Tbk", "Consumer Non-Cyclicals", "Plantations & Agricultural Products"),
    ("TAPG", "PT Triputra Agro Persada Tbk", "Consumer Non-Cyclicals", "Plantations & Agricultural Products"),
    ("ACES", "PT Aspirasi Hidup Indonesia Tbk", "Consumer Cyclicals", "Home Improvement Retail"),
    ("MAPI", "PT Mitra Adiperkasa Tbk", "Consumer Cyclicals", "Apparel & Specialty Retail"),
    ("MAPA", "PT MAP Aktif Adiperkasa Tbk", "Consumer Cyclicals", "Footwear & Apparel Retail"),
    ("ERAA", "PT Erajaya Swasembada Tbk", "Consumer Cyclicals", "Specialty Retail"),
    ("BUVA", "PT Bukit Uluwatu Villa Tbk", "Consumer Cyclicals", "Hotels, Resorts & Cruise Lines"),
    ("MINA", "PT Sanurhasta Mitra Tbk", "Consumer Cyclicals", "Hotels, Resorts & Cruise Lines"),
    ("KPIG", "PT MNC Tourism Indonesia Tbk", "Consumer Cyclicals", "Hotels, Resorts & Cruise Lines"),
    ("HRTA", "PT Hartadinata Abadi Tbk", "Consumer Cyclicals", "Apparel, Accessories & Luxury Goods"),
    ("KLBF", "PT Kalbe Farma Tbk", "Healthcare", "Pharmaceuticals"),
    ("MIKA", "PT Mitra Keluarga Karyasehat Tbk", "Healthcare", "Healthcare Facilities"),
    ("HEAL", "PT Medikaloka Hermina Tbk", "Healthcare", "Healthcare Facilities"),
    ("TLKM", "PT Telkom Indonesia (Persero) Tbk", "Communication Services", "Integrated Telecom Services"),
    ("ISAT", "PT Indosat Tbk", "Communication Services", "Wireless Telecom Services"),
    ("EXCL", "PT XLSMART Telecom Sejahtera Tbk", "Communication Services", "Wireless Telecom Services"),
    ("TOWR", "PT Sarana Menara Nusantara Tbk", "Infrastructure", "Telecom Tower Infrastructure"),
    ("WIFI", "PT Solusi Sinergi Digital Tbk", "Communication Services", "Alternative Carriers"),
    ("EMTK", "PT Elang Mahkota Teknologi Tbk", "Technology", "Broadcasting & Digital Media"),
    ("SCMA", "PT Surya Citra Media Tbk", "Communication Services", "Broadcasting"),
    ("GOTO", "PT GoTo Gojek Tokopedia Tbk", "Technology", "Interactive Media & Services"),
    ("BUKA", "PT Bukalapak.com Tbk", "Technology", "Broadline Retail"),
    ("WIRG", "PT WIR ASIA Tbk", "Technology", "Application Software"),
    ("BSDE", "PT Bumi Serpong Damai Tbk", "Properties & Real Estate", "Real Estate Development"),
    ("PWON", "PT Pakuwon Jati Tbk", "Properties & Real Estate", "Real Estate Development"),
    ("CTRA", "PT Ciputra Development Tbk", "Properties & Real Estate", "Real Estate Development"),
    ("SMRA", "PT Summarecon Agung Tbk", "Properties & Real Estate", "Real Estate Development"),
    ("KIJA", "PT Kawasan Industri Jababeka Tbk", "Properties & Real Estate", "Industrial Real Estate"),
    ("BKSL", "PT Sentul City Tbk", "Properties & Real Estate", "Real Estate Development"),
    ("SSIA", "PT Surya Semesta Internusa Tbk", "Properties & Real Estate", "Industrial Real Estate"),
    ("PANI", "PT Pantai Indah Kapuk Dua Tbk", "Properties & Real Estate", "Real Estate Development"),
    ("ESSA", "PT ESSA Industries Indonesia Tbk", "Basic Materials", "Chemicals"),
]

UPSERT_SQL = """
INSERT INTO bronze.securities (
    ticker,
    exchange_code,
    company_name,
    sector,
    industry,
    currency_code,
    is_active,
    source_system
)
VALUES %s
ON CONFLICT (ticker) DO UPDATE SET
    exchange_code = EXCLUDED.exchange_code,
    company_name = EXCLUDED.company_name,
    sector = EXCLUDED.sector,
    industry = EXCLUDED.industry,
    currency_code = EXCLUDED.currency_code,
    is_active = EXCLUDED.is_active,
    source_system = EXCLUDED.source_system,
    ingested_at = NOW();
"""


def inject_dirty_data(record: dict, rng: random.Random) -> tuple[dict, str]:
    """Mutate a KOMPAS100 security row to simulate realistic bronze ingestion errors."""
    error_type = rng.choice([
        "missing_company_or_sector",
        "bad_currency_or_exchange",
        "non_standard_active_flag",
        "whitespace_and_casing",
    ])

    if error_type == "missing_company_or_sector":
        record["company_name"] = rng.choice([None, ""])
        record["sector"] = None
    elif error_type == "bad_currency_or_exchange":
        record["currency_code"] = rng.choice(["USD", "XXX", None])
        record["exchange_code"] = rng.choice(["IDX", "JKT", ""])
    elif error_type == "non_standard_active_flag":
        record["is_active"] = rng.choice(["YES", "1", "MAYBE", None])
    elif error_type == "whitespace_and_casing":
        record["company_name"] = f"  {record['company_name'].lower()}  "
        record["sector"] = f" {record['sector'].upper()} "

    return record, error_type


def generate_securities(error_rate: float, seed: int) -> tuple[list[tuple], list[str]]:
    rng = random.Random(seed)
    rows: list[tuple] = []
    injected_logs: list[str] = []

    total_stocks = len(KOMPAS100_STOCKS)
    target_errors = max(1, round(total_stocks * error_rate)) if total_stocks > 0 else 0
    error_indices = set(rng.sample(range(total_stocks), min(target_errors, total_stocks)))

    for idx, (ticker, company_name, sector, industry) in enumerate(KOMPAS100_STOCKS):
        record = {
            "ticker": ticker,
            "exchange_code": "IDX",
            "company_name": company_name,
            "sector": sector,
            "industry": industry,
            "currency_code": "IDR",
            "is_active": "TRUE",
            "source_system": "IDX_KOMPAS100_SEED",
        }

        if idx in error_indices:
            record, err_type = inject_dirty_data(record, rng)
            injected_logs.append(f"{ticker} -> {err_type}")

        rows.append((
            record["ticker"],
            record["exchange_code"],
            record["company_name"],
            record["sector"],
            record["industry"],
            record["currency_code"],
            record["is_active"],
            record["source_system"],
        ))

    return rows, injected_logs


def main() -> None:
    rows, injected_logs = generate_securities(ERROR_RATE, SEED)

    conn = None
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        with conn:
            with conn.cursor() as cur:
                execute_values(cur, UPSERT_SQL, rows)
                cur.execute("SELECT COUNT(*) FROM bronze.securities;")
                total_in_db = cur.fetchone()[0]

        print(f"Upserted {len(rows)} KOMPAS100 rows (total in bronze.securities: {total_in_db}).")
        print(f"Injected {len(injected_logs)} dirty rows (~{len(injected_logs)/max(1, len(rows))*100:.1f}%):")
        for item in injected_logs:
            print("  -", item)

    except Exception as exc:
        print(f"Error seeding bronze.securities: {exc}")
        raise
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    main()