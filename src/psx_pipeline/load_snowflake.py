"""Load clean prices into Snowflake.

Each load is idempotent: rows go into a temporary staging table first, then a
MERGE upserts them into FCT_DAILY_PRICE on (SYMBOL, TRADE_DATE). Re-running a
day never creates duplicates.
"""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from .config import snowflake_params
from .models import FACT_COLUMNS, PRIMARY_KEY

log = logging.getLogger(__name__)

FACT_TABLE = "FCT_DAILY_PRICE"
DIM_TABLE = "DIM_SYMBOL"


def merge_sql(
    target: str, staging: str, columns: list[str], keys: list[str], audit_col: str = "LOADED_AT"
) -> str:
    """Build a MERGE that upserts ``staging`` into ``target`` and stamps ``audit_col``."""
    cols = [c.upper() for c in columns]
    key_set = {k.upper() for k in keys}
    on = " AND ".join(f"t.{k} = s.{k}" for k in cols if k in key_set)
    updates = ", ".join(f"{c} = s.{c}" for c in cols if c not in key_set)
    insert_cols = ", ".join(cols)
    insert_vals = ", ".join(f"s.{c}" for c in cols)
    return (
        f"MERGE INTO {target} t USING {staging} s ON {on} "
        f"WHEN MATCHED THEN UPDATE SET {updates}, {audit_col} = CURRENT_TIMESTAMP() "
        f"WHEN NOT MATCHED THEN INSERT ({insert_cols}) VALUES ({insert_vals})"
    )


def _prepare(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    out = df[columns].copy()
    out.columns = [c.upper() for c in columns]
    return out


def upsert(
    conn: Any,
    df: pd.DataFrame,
    target: str,
    columns: list[str],
    keys: list[str],
    audit_col: str = "LOADED_AT",
) -> int:
    """Stage ``df`` and MERGE it into ``target``. Returns rows staged."""
    from snowflake.connector.pandas_tools import write_pandas

    if df.empty:
        log.info("Nothing to load into %s", target)
        return 0
    staging = f"STG_{target}"
    cur = conn.cursor()
    try:
        cur.execute(f"CREATE OR REPLACE TEMPORARY TABLE {staging} LIKE {target}")
        ok, _, nrows, _ = write_pandas(
            conn, _prepare(df, columns), staging, quote_identifiers=False, use_logical_type=True
        )
        if not ok:
            raise RuntimeError(f"write_pandas failed for {staging}")
        cur.execute(merge_sql(target, staging, columns, keys, audit_col))
        log.info("Merged %d rows into %s", nrows, target)
        return nrows
    finally:
        cur.close()


def load_prices(prices: pd.DataFrame, symbols: pd.DataFrame | None = None, conn: Any = None) -> int:
    """Upsert the symbol dimension (if given) and the daily price fact."""
    own_conn = conn is None
    if own_conn:
        import snowflake.connector

        conn = snowflake.connector.connect(**snowflake_params())
    try:
        if symbols is not None:
            upsert(
                conn,
                symbols,
                DIM_TABLE,
                ["symbol", "company_name", "sector"],
                ["symbol"],
                audit_col="UPDATED_AT",
            )
        return upsert(conn, prices, FACT_TABLE, FACT_COLUMNS, PRIMARY_KEY)
    finally:
        if own_conn:
            conn.close()
