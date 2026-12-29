import pandas as pd
import pytest

from psx_pipeline import extract, transform
from psx_pipeline.models import FACT_COLUMNS


def raw(rows):
    return pd.DataFrame(
        rows, columns=["symbol", "trade_date", "open", "high", "low", "close", "volume"]
    )


def test_standardize_parses_commas_and_dates():
    df = transform.standardize(
        raw([["ogdc", "Dec 18, 2026", "1,213.9", "1,218", "1,213.5", "1,217.6", "4,120,000"]])
    )
    row = df.iloc[0]
    assert row["symbol"] == "OGDC"
    assert str(row["trade_date"]) == "2026-12-18"
    assert row["close"] == pytest.approx(1217.6)
    assert row["volume"] == 4_120_000


def test_validate_flags_bad_rows():
    df = transform.standardize(
        raw(
            [
                ["OGDC", "2026-12-18", "10", "11", "9", "10.5", "100"],  # good
                ["OGDC", "not a date", "10", "11", "9", "10.5", "100"],
                ["OGDC", "2026-12-17", "10", "11", "9", "-", "100"],
                ["OGDC", "2026-12-16", "10", "9", "11", "10", "100"],
                ["OGDC", "2026-12-15", "10", "11", "9", "12", "100"],
                ["OGDC", "2026-12-14", "0", "11", "9", "10", "100"],
            ]
        )
    )
    good, rejects = transform.validate(df)
    assert len(good) == 1
    assert list(rejects["reject_reason"]) == [
        "missing_date",
        "missing_close",
        "high_below_low",
        "close_outside_range",
        "non_positive_price",
    ]


def test_clean_dedupes_and_computes_returns():
    result = transform.clean(
        raw(
            [
                ["HBL", "2026-12-17", "100", "101", "99", "100", "10"],
                ["HBL", "2026-12-18", "100", "111", "99", "110", "10"],
                ["HBL", "2026-12-18", "100", "111", "99", "110", "12"],  # duplicate day
            ]
        )
    )
    p = result.prices
    assert list(p.columns) == FACT_COLUMNS
    assert len(p) == 2
    assert p.iloc[1]["volume"] == 12  # last one wins
    assert pd.isna(p.iloc[0]["daily_return_pct"])
    assert p.iloc[1]["daily_return_pct"] == pytest.approx(10.0)


def test_returns_do_not_leak_across_symbols():
    result = transform.clean(
        raw(
            [
                ["AAA", "2026-12-18", "10", "10", "10", "10", "1"],
                ["BBB", "2026-12-18", "50", "50", "50", "50", "1"],
            ]
        )
    )
    assert result.prices["prev_close"].isna().all()


def test_sample_file_is_fully_clean(sample_csv):
    result = transform.clean(extract.read_sample_csv(sample_csv))
    assert result.summary == {
        "rows_clean": 350,
        "rows_rejected": 0,
        "symbols": 10,
        "rows_over_price_limit": 0,
    }


def test_price_limit_flags_moves_beyond_10_percent():
    result = transform.clean(
        raw(
            [
                ["OGDC", "2026-12-15", "100", "100", "100", "100", "1"],
                ["OGDC", "2026-12-16", "110", "110", "110", "110", "1"],  # +10%: allowed
                ["OGDC", "2026-12-17", "22", "22", "22", "22", "1"],  # 5-for-1 split day
                ["OGDC", "2026-12-18", "22", "22", "22", "22", "1"],
            ]
        )
    )
    assert result.prices["exceeds_price_limit"].tolist() == [False, False, True, False]
    assert result.summary["rows_over_price_limit"] == 1


def test_price_limit_uses_rs_1_floor_for_cheap_stocks():
    flags = transform.exceeds_price_limit(pd.Series([4.9, 5.2]), pd.Series([4.0, 4.0]))
    assert flags.tolist() == [False, True]  # +Rs 0.90 is inside the Rs 1 floor, +Rs 1.20 is not
