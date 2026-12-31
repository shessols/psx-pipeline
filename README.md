# PSX Daily Price Pipeline

[![CI](https://github.com/shessols/psx-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/shessols/psx-pipeline/actions/workflows/ci.yml)

A batch data pipeline that collects end-of-day stock prices from the **Pakistan Stock
Exchange (PSX)**, cleans and validates them, keeps the raw files in **AWS S3**, and loads
an analytics-ready star schema into **Snowflake**, orchestrated by **Apache Airflow**.

## The problem

PSX publishes daily prices on its Data Portal one symbol and one month at a time, as
HTML tables. That is fine for a person looking up one stock and useless for analysis
across stocks, sectors or time. This project turns it into a clean, de-duplicated,
queryable table that updates itself every trading day.

## Architecture

```mermaid
flowchart LR
    A[PSX Data Portal<br/>historical table] -->|requests, retries| B[Extract]
    B -->|raw HTML, untouched| C[(Local landing<br/>+ S3 raw zone)]
    B --> D[Transform<br/>types, checks, dedupe, returns]
    D -->|bad rows| E[rejects.csv]
    D -->|prices.csv| F[Load<br/>temp stage + MERGE]
    F --> G[(Snowflake<br/>PSX.MARTS)]
    G --> H[FCT_DAILY_PRICE]
    G --> I[DIM_SYMBOL]
    G --> J[V_LATEST_CLOSE]
    G --> L[V_MOVING_AVERAGES]
    G --> M[V_SECTOR_RETURNS]
    K[Airflow DAG<br/>weekdays 12:00 UTC] -.orchestrates.-> B & D & F
```

| Layer | Tool | What it does |
|---|---|---|
| Extract | Python, `requests`, BeautifulSoup | Pulls each symbol-month, retries with backoff, keeps raw HTML |
| Storage (raw) | Local folder, AWS S3 | Raw files are kept as received so any day can be re-parsed |
| Transform | pandas | Types, 7 data-quality rules, de-duplication, previous close and daily % return |
| Warehouse | Snowflake | Star schema, idempotent `MERGE` on `(SYMBOL, TRADE_DATE)` |
| Orchestration | Airflow (TaskFlow API) | `extract -> transform -> load`, retries, weekday schedule |
| Quality | pytest, ruff, GitHub Actions | 32 tests, lint and an offline end-to-end run on every push |

## Data model

```mermaid
erDiagram
    DIM_SYMBOL ||--o{ FCT_DAILY_PRICE : has
    DIM_SYMBOL {
        varchar SYMBOL PK
        varchar COMPANY_NAME
        varchar SECTOR
    }
    FCT_DAILY_PRICE {
        varchar SYMBOL PK
        date TRADE_DATE PK
        number OPEN
        number HIGH
        number LOW
        number CLOSE
        number VOLUME
        number PREV_CLOSE
        number DAILY_RETURN_PCT
    }
```

Data-quality rules (rows that break one go to `rejects.csv` with the reason, never
silently dropped): missing symbol, missing date, missing close, non-positive price,
negative volume, high below low, close outside the day's high-low range.

Days where the close moved further than PSX's daily price limit (10% of the previous close,
or Rs 1 for cheap stocks) are kept but flagged with `exceeds_price_limit`. Normal trading
can't do that, so they are usually splits or bonus shares, and returns across them are not
comparable.

## Run it

Requires Python 3.10+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

# 1. Offline, with the bundled sample data (synthetic, see data/sample/README.md)
PYTHONPATH=src python -m psx_pipeline.cli run

# 2. Live PSX data for the symbols in PSX_SYMBOLS, last 2 months
cp .env.example .env
PYTHONPATH=src python -m psx_pipeline.cli run --source psx --months 2

# 3. ...and load into Snowflake (run sql/snowflake/*.sql once first, fill .env)
pip install -r requirements-extras.txt
PYTHONPATH=src python -m psx_pipeline.cli run --source psx --load

# Tests and lint
pytest -q
ruff check . && ruff format --check .
```

Output lands in `data/processed/<run-date>/` as `raw.csv`, `prices.csv`, `rejects.csv` and
`moving_averages.csv` (20- and 50-trading-day averages of close per symbol) and
`latest_snapshot.csv` (latest close per symbol with its 52-week high and low) and
`sector_returns.csv` (daily sector return, plain and weighted by value traded).

### Airflow

Copy `dags/psx_daily_pipeline.py` into your Airflow `dags/` folder, put `src/` on the
`PYTHONPATH` of the workers, and set the variables from `.env.example` in the Airflow
environment. Set `PSX_SOURCE=sample` to try it without network access.

## Project layout

```
dags/                   Airflow DAG
src/psx_pipeline/       extract, transform, load, CLI
sql/snowflake/          setup, tables, views
data/sample/            synthetic sample data (offline runs and tests)
data/reference/         symbol -> company and sector
tests/                  pytest suite with fixtures
.github/workflows/      CI: lint, tests, offline run
```

## Notes

- No credentials live in the repo. Everything comes from environment variables
  (`.env` is git-ignored; `.env.example` lists what is needed).
- The PSX Data Portal has no official public API. The extractor reads the public
  historical page politely (one request per symbol-month, retries with backoff).
  If the page layout changes, the parser fails loudly instead of loading bad data.

## Roadmap

Planned improvements are listed in [ROADMAP.md](ROADMAP.md).

## Author

Abdullah Sherwani, Data Analyst & Data Engineer
