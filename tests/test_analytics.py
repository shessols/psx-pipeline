import pandas as pd
import pytest

from psx_pipeline import analytics, extract, transform


def prices(symbol, closes):
    dates = pd.bdate_range("2026-12-01", periods=len(closes)).date
    return pd.DataFrame({"symbol": symbol, "trade_date": dates, "close": closes})


def test_average_is_empty_until_window_is_full():
    ma = analytics.moving_averages(prices("OGDC", [10, 20, 30, 40]), windows=(3,))
    assert ma["ma_3"].isna().tolist() == [True, True, False, False]
    assert ma["ma_3"].tolist()[2:] == [20.0, 30.0]


def test_close_vs_average_pct():
    ma = analytics.moving_averages(prices("OGDC", [10, 10, 13]), windows=(3,))
    assert ma.iloc[-1]["close_vs_ma_3_pct"] == pytest.approx(18.1818)


def test_windows_do_not_mix_symbols():
    df = pd.concat([prices("AAA", [1, 1, 1]), prices("BBB", [100, 100])])
    ma = analytics.moving_averages(df, windows=(3,))
    assert ma[ma["symbol"] == "BBB"]["ma_3"].isna().all()
    assert ma[ma["symbol"] == "AAA"]["ma_3"].iloc[-1] == 1


def test_rejects_bad_windows():
    with pytest.raises(ValueError):
        analytics.moving_averages(prices("OGDC", [1]), windows=(0,))


def test_sample_data_has_20_day_but_not_50_day_averages(sample_csv):
    clean = transform.clean(extract.read_sample_csv(sample_csv)).prices
    ma = analytics.moving_averages(clean)
    last = ma.groupby("symbol").tail(1)
    assert last["ma_20"].notna().all()  # 35 trading days in the sample
    assert last["ma_50"].isna().all()


def ohlc(symbol, rows):
    return pd.DataFrame(
        [
            {
                "symbol": symbol,
                "trade_date": pd.Timestamp(d).date(),
                "high": h,
                "low": lo,
                "close": c,
                "daily_return_pct": None,
                "volume": 1,
            }
            for d, h, lo, c in rows
        ]
    )


def test_latest_snapshot_uses_highs_and_lows_from_last_year_only():
    df = ohlc(
        "OGDC",
        [
            ("2025-12-01", 500, 400, 450),  # more than a year before the latest day
            ("2026-06-01", 300, 80, 200),
            ("2026-12-18", 220, 190, 200),
        ],
    )
    snap = analytics.latest_snapshot(df).iloc[0]
    assert str(snap["trade_date"]) == "2026-12-18"
    assert snap["high_52w"] == 300
    assert snap["low_52w"] == 80
    assert snap["days_in_window"] == 2
    assert snap["pct_below_52w_high"] == pytest.approx(33.3333)
    assert snap["pct_above_52w_low"] == pytest.approx(150.0)


def test_latest_snapshot_one_row_per_symbol(sample_csv):
    clean = transform.clean(extract.read_sample_csv(sample_csv)).prices
    snap = analytics.latest_snapshot(clean)
    assert len(snap) == 10
    assert (snap["high_52w"] >= snap["close"]).all()
    assert (snap["low_52w"] <= snap["close"]).all()


def day_prices(rows):
    """rows: (symbol, close, volume, daily_return_pct, exceeds_price_limit)."""
    return pd.DataFrame(
        [
            {
                "symbol": s,
                "trade_date": pd.Timestamp("2026-12-18").date(),
                "close": c,
                "volume": v,
                "daily_return_pct": r,
                "exceeds_price_limit": x,
            }
            for s, c, v, r, x in rows
        ]
    )


SECTORS = pd.DataFrame({"symbol": ["hbl", "MCB", "LUCK"], "sector": ["Banks", "Banks", "Cement"]})


def test_sector_returns_weights_by_value_traded():
    prices = day_prices(
        [
            ("HBL", 100.0, 9_000, 2.0, False),  # value 900,000
            ("MCB", 100.0, 1_000, -2.0, False),  # value 100,000
            ("LUCK", 50.0, 10, 1.0, False),
        ]
    )
    out = analytics.sector_returns(prices, SECTORS).set_index("sector")
    banks = out.loc["Banks"]
    assert banks["symbols"] == 2 and banks["advancers"] == 1 and banks["decliners"] == 1
    assert banks["avg_return_pct"] == 0.0
    assert banks["value_weighted_return_pct"] == pytest.approx(1.6)  # (2*0.9) + (-2*0.1)
    assert out.loc["Cement", "value_weighted_return_pct"] == 1.0


def test_sector_returns_skips_split_days_and_buckets_unknown_symbols():
    prices = day_prices(
        [
            ("HBL", 100.0, 1_000, -80.0, True),  # 5-for-1 split, not a real move
            ("MCB", 100.0, 1_000, 1.0, False),
            ("NEWCO", 10.0, 1_000, 3.0, False),
        ]
    )
    out = analytics.sector_returns(prices, SECTORS).set_index("sector")
    assert out.loc["Banks", "symbols"] == 1
    assert out.loc["Banks", "avg_return_pct"] == 1.0
    assert out.loc["UNKNOWN", "avg_return_pct"] == 3.0


def test_sector_returns_on_sample_data(sample_csv):
    from psx_pipeline.pipeline import SYMBOLS_CSV

    clean = transform.clean(extract.read_sample_csv(sample_csv)).prices
    out = analytics.sector_returns(clean, pd.read_csv(SYMBOLS_CSV))
    assert set(out["sector"]) <= set(pd.read_csv(SYMBOLS_CSV)["sector"])
    assert out.groupby("trade_date")["symbols"].sum().max() == 10
