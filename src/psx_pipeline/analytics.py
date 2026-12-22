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
