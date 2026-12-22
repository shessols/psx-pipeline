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
