"""Analyst-facing metrics computed from clean daily prices.

The same logic runs in Snowflake as the V_MOVING_AVERAGES view
(sql/snowflake/03_views.sql), so local output and the warehouse agree.
"""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd

from .models import PRIMARY_KEY

DEFAULT_WINDOWS = (20, 50)


def moving_averages(prices: pd.DataFrame, windows: Sequence[int] = DEFAULT_WINDOWS) -> pd.DataFrame:
    """Simple moving averages of close per symbol, in trading days.

    A window's average stays empty until the symbol has that many trading days,
    so a 50-day average never quietly uses fewer days.
    """
    if not windows or any(w < 1 for w in windows):
        raise ValueError(f"Windows must be positive integers, got {windows!r}")
    out = prices.sort_values(PRIMARY_KEY)[["symbol", "trade_date", "close"]].reset_index(drop=True)
    by_symbol = out.groupby("symbol")["close"]
    for w in windows:
        out[f"ma_{w}"] = by_symbol.transform(lambda s, w=w: s.rolling(w, min_periods=w).mean())
        out[f"ma_{w}"] = out[f"ma_{w}"].round(4)
    first = windows[0]
    out[f"close_vs_ma_{first}_pct"] = ((out["close"] / out[f"ma_{first}"] - 1) * 100).round(4)
    return out


def latest_snapshot(prices: pd.DataFrame) -> pd.DataFrame:
    """One row per symbol: its latest close plus the 52-week high and low.

    The 52-week range uses the day's HIGH and LOW (not just closes) over the
    365 calendar days ending on that symbol's latest trade date. Mirrors the
    V_LATEST_CLOSE view in Snowflake.
    """
    df = prices.copy()
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    latest = df.sort_values("trade_date").groupby("symbol").tail(1).set_index("symbol")
    window_start = latest["trade_date"] - pd.DateOffset(years=1)
    in_window = df[df["trade_date"] > df["symbol"].map(window_start)]
    year = in_window.groupby("symbol").agg(
        high_52w=("high", "max"), low_52w=("low", "min"), days_in_window=("close", "size")
    )
    out = latest[["trade_date", "close", "daily_return_pct", "volume"]].join(year)
    out["pct_below_52w_high"] = ((1 - out["close"] / out["high_52w"]) * 100).round(4)
    out["pct_above_52w_low"] = ((out["close"] / out["low_52w"] - 1) * 100).round(4)
    out["trade_date"] = out["trade_date"].dt.date
    return out.reset_index().sort_values("symbol").reset_index(drop=True)
