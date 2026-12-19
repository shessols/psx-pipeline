import sys
import types

import pandas as pd
import pytest

from psx_pipeline import load_snowflake
from psx_pipeline.models import FACT_COLUMNS, PRIMARY_KEY


def test_merge_sql_matches_on_keys_and_updates_the_rest():
    sql = load_snowflake.merge_sql("FCT", "STG", ["symbol", "trade_date", "close"], PRIMARY_KEY)
    assert "ON t.SYMBOL = s.SYMBOL AND t.TRADE_DATE = s.TRADE_DATE" in sql
    assert "UPDATE SET CLOSE = s.CLOSE, LOADED_AT = CURRENT_TIMESTAMP()" in sql
    assert "INSERT (SYMBOL, TRADE_DATE, CLOSE) VALUES (s.SYMBOL, s.TRADE_DATE, s.CLOSE)" in sql


class FakeCursor:
    def __init__(self, log):
        self.log = log

    def execute(self, sql):
        self.log.append(sql)

    def close(self):
        pass


class FakeConn:
    def __init__(self):
        self.sql = []

    def cursor(self):
        return FakeCursor(self.sql)


@pytest.fixture
def fake_write_pandas(monkeypatch):
    """Stand in for snowflake.connector.pandas_tools so tests need no Snowflake account."""
    written = []

    def write_pandas(conn, df, table, **kwargs):
        written.append((table, df))
        return True, 1, len(df), None

    pandas_tools = types.ModuleType("snowflake.connector.pandas_tools")
    pandas_tools.write_pandas = write_pandas
    monkeypatch.setitem(sys.modules, "snowflake", types.ModuleType("snowflake"))
    monkeypatch.setitem(sys.modules, "snowflake.connector", types.ModuleType("snowflake.connector"))
    monkeypatch.setitem(sys.modules, "snowflake.connector.pandas_tools", pandas_tools)
    return written


def _prices():
    return pd.DataFrame(
        [["OGDC", pd.Timestamp("2026-12-18").date(), 1, 2, 1, 2, 10, 1, 100.0]],
        columns=FACT_COLUMNS,
    )


def test_load_prices_stages_then_merges(fake_write_pandas):
    conn = FakeConn()
    symbols = pd.DataFrame([["OGDC", "Oil & Gas Development", "E&P"]],
                           columns=["symbol", "company_name", "sector"])
    n = load_snowflake.load_prices(_prices(), symbols, conn=conn)
    assert n == 1
    assert [t for t, _ in fake_write_pandas] == ["STG_DIM_SYMBOL", "STG_FCT_DAILY_PRICE"]
    staged = fake_write_pandas[1][1]
    assert list(staged.columns) == [c.upper() for c in FACT_COLUMNS]
    assert conn.sql[0] == "CREATE OR REPLACE TEMPORARY TABLE STG_DIM_SYMBOL LIKE DIM_SYMBOL"
    assert "UPDATED_AT = CURRENT_TIMESTAMP()" in conn.sql[1]
    assert conn.sql[3].startswith("MERGE INTO FCT_DAILY_PRICE t USING STG_FCT_DAILY_PRICE s")


def test_empty_frame_is_a_no_op(fake_write_pandas):
    conn = FakeConn()
    assert load_snowflake.load_prices(_prices().iloc[0:0], conn=conn) == 0
    assert conn.sql == []


def test_missing_credentials_are_reported(monkeypatch):
    from psx_pipeline import config

    for var in ["SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER", "SNOWFLAKE_PASSWORD"]:
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(RuntimeError, match="SNOWFLAKE_ACCOUNT"):
        config.snowflake_params()
