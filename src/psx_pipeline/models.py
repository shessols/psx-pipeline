"""Column contracts for each stage of the pipeline.

raw     -> strings, exactly as the source gave them
clean   -> typed, validated, one row per (symbol, trade_date)
fact    -> clean + derived columns, loaded to Snowflake FCT_DAILY_PRICE
"""

RAW_COLUMNS = ["symbol", "trade_date", "open", "high", "low", "close", "volume"]

PRICE_COLUMNS = ["open", "high", "low", "close"]

FACT_COLUMNS = [
    "symbol",
    "trade_date",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "prev_close",
    "daily_return_pct",
    "exceeds_price_limit",
]

PRIMARY_KEY = ["symbol", "trade_date"]
