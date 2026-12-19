"""Clean and validate raw PSX rows, then add derived columns.

Rows that fail a check are not dropped silently: they come back in
``CleanResult.rejects`` with a ``reject_reason`` so they can be inspected.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .models import FACT_COLUMNS, PRICE_COLUMNS, PRIMARY_KEY, RAW_COLUMNS


@dataclass
class CleanResult:
    prices: pd.DataFrame
    rejects: pd.DataFrame

    @property
    def summary(self) -> dict[str, int]:
        return {
            "rows_clean": len(self.prices),
            "rows_rejected": len(self.rejects),
            "symbols": int(self.prices["symbol"].nunique()) if len(self.prices) else 0,
        }


def _to_number(series: pd.Series) -> pd.Series:
    """'3,456,789' -> 3456789.0 ; '-' or '' -> NaN."""
    cleaned = series.astype("string").str.replace(",", "", regex=False).str.strip()
    return pd.to_numeric(cleaned, errors="coerce")


def standardize(raw: pd.DataFrame) -> pd.DataFrame:
    """Cast raw string columns to proper types. Does not drop anything."""
    df = raw[RAW_COLUMNS].copy()
    df["symbol"] = df["symbol"].astype("string").str.strip().str.upper()
    df["trade_date"] = pd.to_datetime(df["trade_date"], errors="coerce", format="mixed").dt.date
    for col in PRICE_COLUMNS:
        df[col] = _to_number(df[col]).round(4)
    df["volume"] = _to_number(df["volume"]).astype("Int64")
    return df


def validate(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split typed rows into (good, rejects). Each reject gets the first rule it broke."""
    checks = [
        ("missing_symbol", df["symbol"].isna() | (df["symbol"] == "")),
        ("missing_date", df["trade_date"].isna()),
        ("missing_close", df["close"].isna()),
        ("non_positive_price", (df[PRICE_COLUMNS] <= 0).any(axis=1)),
        ("negative_volume", df["volume"].fillna(0) < 0),
        ("high_below_low", df["high"] < df["low"]),
        (
            "close_outside_range",
            (df["close"] > df["high"]) | (df["close"] < df["low"]),
        ),
    ]
    reason = pd.Series(pd.NA, index=df.index, dtype="string")
    for name, mask in checks:
        reason = reason.mask(reason.isna() & mask.fillna(False), name)
    bad = reason.notna()
    rejects = df[bad].assign(reject_reason=reason[bad])
    return df[~bad].copy(), rejects


def add_returns(df: pd.DataFrame) -> pd.DataFrame:
    """Add previous close and daily % return per symbol (needs sorted, de-duplicated rows)."""
    out = df.sort_values(PRIMARY_KEY).reset_index(drop=True)
    out["prev_close"] = out.groupby("symbol")["close"].shift(1)
    out["daily_return_pct"] = ((out["close"] / out["prev_close"] - 1) * 100).round(4)
    return out


def clean(raw: pd.DataFrame) -> CleanResult:
    """Full transform: standardize -> validate -> de-duplicate -> derive."""
    typed = standardize(raw)
    good, rejects = validate(typed)
    # Same symbol/day seen twice (e.g. overlapping pulls): keep the last one we got.
    good = good.drop_duplicates(subset=PRIMARY_KEY, keep="last")
    prices = add_returns(good)[FACT_COLUMNS]
    return CleanResult(prices=prices, rejects=rejects.reset_index(drop=True))
