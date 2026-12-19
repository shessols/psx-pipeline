"""Generate the synthetic sample file in data/sample/.

The numbers are made up (a seeded random walk from rough price levels), so the
pipeline can run without network access. They are NOT real PSX prices.

    python scripts/make_sample_data.py
"""

from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

START_LEVELS = {
    "OGDC": 210.0,
    "PPL": 170.0,
    "HBL": 160.0,
    "MCB": 250.0,
    "LUCK": 330.0,
    "ENGRO": 300.0,
    "FFC": 330.0,
    "HUBC": 140.0,
    "SYS": 150.0,
    "TRG": 70.0,
}
START, END = date(2026, 11, 2), date(2026, 12, 18)
OUT = Path(__file__).resolve().parents[1] / "data" / "sample" / "psx_eod_sample.csv"


def trading_days(start: date, end: date):
    d = start
    while d <= end:
        if d.weekday() < 5:  # PSX trades Monday to Friday
            yield d
        d += timedelta(days=1)


def main() -> None:
    rng = random.Random(42)
    rows = []
    for symbol, level in START_LEVELS.items():
        close = level
        for d in trading_days(START, END):
            open_ = round(close * (1 + rng.uniform(-0.01, 0.01)), 2)
            close = round(open_ * (1 + rng.gauss(0, 0.015)), 2)
            high = round(max(open_, close) * (1 + rng.uniform(0, 0.012)), 2)
            low = round(min(open_, close) * (1 - rng.uniform(0, 0.012)), 2)
            volume = int(rng.lognormvariate(13, 0.6))
            rows.append([symbol, d.isoformat(), open_, high, low, close, f"{volume:,}"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["symbol", "trade_date", "open", "high", "low", "close", "volume"])
        w.writerows(rows)
    print(f"wrote {len(rows)} rows to {OUT}")


if __name__ == "__main__":
    main()
