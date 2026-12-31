"""Stage functions shared by the CLI and the Airflow DAG.

Stages hand off through files (not in-memory objects) so each one can be
retried on its own, which is how the Airflow tasks use them.
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path

import pandas as pd

from . import analytics, extract, transform
from .config import Settings

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_CSV = ROOT / "data" / "sample" / "psx_eod_sample.csv"
SYMBOLS_CSV = ROOT / "data" / "reference" / "symbols.csv"


def months_back(run_date: date, n: int) -> list[tuple[int, int]]:
    """The last ``n`` (year, month) pairs ending at run_date's month, oldest first."""
    y, m = run_date.year, run_date.month
    out = []
    for _ in range(n):
        out.append((y, m))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return out[::-1]


def run_extract(
    settings: Settings, run_date: date, source: str = "sample", months: int = 1
) -> Path:
    """Extract raw rows and write them to data/processed/<run_date>/raw.csv."""
    if source == "sample":
        raw = extract.read_sample_csv(SAMPLE_CSV)
    elif source == "psx":
        raw = extract.extract_psx(
            settings.symbols,
            months_back(run_date, months),
            settings.landing_dir,
            settings.base_url,
            settings.request_timeout,
            settings.s3_bucket,
            settings.s3_prefix,
        )
    else:
        raise ValueError(f"Unknown source: {source}")
    out = settings.processed_dir / run_date.isoformat() / "raw.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    raw.to_csv(out, index=False)
    log.info("Extracted %d raw rows from %s", len(raw), source)
    return out


def run_transform(raw_path: Path) -> Path:
    """Clean raw.csv into prices.csv (+ rejects and analytics files) next to it."""
    raw = pd.read_csv(raw_path, dtype=str)
    result = transform.clean(raw)
    prices_path = raw_path.with_name("prices.csv")
    result.prices.to_csv(prices_path, index=False)
    result.rejects.to_csv(raw_path.with_name("rejects.csv"), index=False)
    analytics.moving_averages(result.prices).to_csv(
        raw_path.with_name("moving_averages.csv"), index=False
    )
    analytics.latest_snapshot(result.prices).to_csv(
        raw_path.with_name("latest_snapshot.csv"), index=False
    )
    analytics.sector_returns(result.prices, pd.read_csv(SYMBOLS_CSV)).to_csv(
        raw_path.with_name("sector_returns.csv"), index=False
    )
    log.info("Transform summary: %s", result.summary)
    return prices_path


def run_load(prices_path: Path) -> int:
    """Load prices.csv (and the symbol reference) into Snowflake."""
    from .load_snowflake import load_prices

    prices = pd.read_csv(prices_path, parse_dates=["trade_date"])
    prices["trade_date"] = prices["trade_date"].dt.date
    prices["volume"] = prices["volume"].astype("Int64")
    symbols = pd.read_csv(SYMBOLS_CSV)
    return load_prices(prices, symbols)
