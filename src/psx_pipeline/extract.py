"""Extract PSX end-of-day prices.

Two sources:

* ``fetch_psx_month`` pulls one month of daily OHLCV for one symbol from the PSX
  Data Portal's historical page (``POST {base_url}/historical`` with
  ``month``, ``year`` and ``symbol``). The response is an HTML table.
* ``read_sample_csv`` reads the bundled sample file, so the pipeline and tests
  run anywhere, with no network.

Raw responses are kept as-is in a local landing folder (and optionally S3)
before any parsing, so a bad parse can always be replayed.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup

from .models import RAW_COLUMNS

log = logging.getLogger(__name__)

# Header names seen in the PSX table, mapped to our column names.
HEADER_MAP = {
    "time": "trade_date",
    "date": "trade_date",
    "open": "open",
    "high": "high",
    "low": "low",
    "close": "close",
    "volume": "volume",
}


class ExtractError(RuntimeError):
    """Raised when a source returns something we cannot parse."""


def fetch_psx_month(
    symbol: str,
    year: int,
    month: int,
    base_url: str = "https://dps.psx.com.pk",
    timeout: int = 20,
    session: requests.Session | None = None,
    retries: int = 3,
) -> str:
    """Return the raw HTML for one symbol-month from the PSX Data Portal."""
    http = session or requests.Session()
    payload = {"month": month, "year": year, "symbol": symbol.upper()}
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            resp = http.post(f"{base_url}/historical", data=payload, timeout=timeout)
            resp.raise_for_status()
            return resp.text
        except requests.RequestException as exc:  # network or HTTP error
            last_error = exc
            log.warning(
                "PSX fetch failed (%s %s-%02d, try %d): %s", symbol, year, month, attempt, exc
            )
            time.sleep(2 ** (attempt - 1))
    raise ExtractError(f"Could not fetch {symbol} {year}-{month:02d}") from last_error


def parse_psx_html(html: str, symbol: str) -> pd.DataFrame:
    """Parse the PSX historical HTML table into raw rows (strings kept as text)."""
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table")
    if table is None:
        raise ExtractError(f"No table in PSX response for {symbol}")

    headers = [th.get_text(strip=True).lower() for th in table.find_all("th")]
    columns = [HEADER_MAP.get(h) for h in headers]
    if "trade_date" not in columns or "close" not in columns:
        raise ExtractError(f"Unexpected PSX table headers for {symbol}: {headers}")

    rows = []
    for tr in table.find_all("tr"):
        cells = [td.get_text(strip=True) for td in tr.find_all("td")]
        if len(cells) != len(columns):
            continue  # header row or malformed row
        rows.append({col: val for col, val in zip(columns, cells, strict=True) if col})

    df = pd.DataFrame(rows)
    df["symbol"] = symbol.upper()
    for col in RAW_COLUMNS:
        if col not in df.columns:
            df[col] = None
    return df[RAW_COLUMNS]


def read_sample_csv(path: str | Path) -> pd.DataFrame:
    """Read the bundled sample file (same raw columns as the PSX parser returns)."""
    df = pd.read_csv(path, dtype=str)
    missing = set(RAW_COLUMNS) - set(df.columns)
    if missing:
        raise ExtractError(f"Sample file is missing columns: {sorted(missing)}")
    return df[RAW_COLUMNS]


def land_raw(content: str, landing_dir: Path, name: str, run_date: date | None = None) -> Path:
    """Write a raw response to data/landing/<run_date>/<name> and return the path."""
    run_date = run_date or datetime.now(timezone.utc).date()
    target = landing_dir / run_date.isoformat() / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target


def upload_to_s3(path: Path, bucket: str, prefix: str) -> str:
    """Copy a landed file to S3. Needs boto3 and AWS credentials in the environment."""
    import boto3  # imported here so the core pipeline runs without AWS installed

    key = f"{prefix.rstrip('/')}/{path.parent.name}/{path.name}"
    boto3.client("s3").upload_file(str(path), bucket, key)
    return f"s3://{bucket}/{key}"


def extract_psx(
    symbols: Iterable[str],
    months: Iterable[tuple[int, int]],
    landing_dir: Path,
    base_url: str = "https://dps.psx.com.pk",
    timeout: int = 20,
    s3_bucket: str | None = None,
    s3_prefix: str = "psx/raw",
) -> pd.DataFrame:
    """Fetch, land and parse every (symbol, month). Failed symbols are logged and skipped."""
    session = requests.Session()
    frames = []
    for symbol in symbols:
        for year, month in months:
            try:
                html = fetch_psx_month(symbol, year, month, base_url, timeout, session)
            except ExtractError as exc:
                log.error("%s", exc)
                continue
            path = land_raw(html, landing_dir, f"{symbol}_{year}-{month:02d}.html")
            if s3_bucket:
                upload_to_s3(path, s3_bucket, s3_prefix)
            frames.append(parse_psx_html(html, symbol))
    if not frames:
        raise ExtractError("No data extracted for any symbol")
    return pd.concat(frames, ignore_index=True)
