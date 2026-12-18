# Wealth Management & Stockbroker CRM Analytics (v0.1.0)
An end-to-end data engineering and business intelligence pipeline modeling an Indonesian retail & wealth-advisory stockbrokerage. Synthetic client, equity trade, cash movement, and advisor interaction datasets are generated in Python, loaded directly into a PostgreSQL Medallion warehouse (`bronze` -> `silver` -> `gold`), and visualized in a 3-page Power BI report.

## Architecture & Data Flow
1. **Direct Ingestion (`Python` -> `PostgreSQL Bronze`)**: Generates Indonesian brokerage data (`Faker('id_ID')`) and loads straight into `bronze` tables.
2. **Standardization & Upserts (`Silver`)**: Cleans and normalizes entities with `ON CONFLICT DO UPDATE` upserts, `CHECK` constraints, `account_tier` mapping (`RETAIL`, `PRIORITY`, `PRIVATE_WEALTH`, `INSTITUTIONAL`, `UNKNOWN`), and data-quality audit flags.
3. **Analytical Aggregations (`Gold`)**: Builds reporting tables/views for executive KPIs, client segment cash flows/portfolios, and advisor CRM performance.
4. **Reporting Layer (`Power BI`)**: 3-page interactive report with organized DAX measure folders, custom IDR formatting, and drill-through / slicer interactivity.

## Dashboard Previews
### Page 1 — Executive Overview
![Executive Overview](docs/screenshots/executive wealth & brokerage overview.png)

### Page 2 — Client Segmentation & Portfolio Mix
![Client Segmentation](docs/screenshots/client segmentation, retention & liquidity.png)

### Page 3 — Advisor Performance & CRM Execution
![Advisor Performance](docs/screenshots/advisor performance & crm activity.png)

## How to Run Locally
1. Create and activate a virtual environment, then install dependencies:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
2. Copy .env.example to .env and fill in your local PostgreSQL credentials:
    Copy-Item .env.example .env
3. Run your Python ingestion script and SQL scripts (bronze -> silver -> gold), then refresh the .pbix file in Power BI Desktop.
