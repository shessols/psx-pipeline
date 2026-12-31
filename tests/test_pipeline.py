from datetime import date

import pandas as pd

from psx_pipeline import cli, pipeline
from psx_pipeline.config import Settings


def test_months_back_crosses_year_boundary():
    assert pipeline.months_back(date(2026, 2, 10), 3) == [(2025, 12), (2026, 1), (2026, 2)]


def test_sample_run_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    assert cli.main(["run", "--date", "2026-12-19"]) == 0
    out = tmp_path / "processed" / "2026-12-19"
    prices = pd.read_csv(out / "prices.csv")
    assert len(prices) == 350
    assert (out / "rejects.csv").exists()
    ma = pd.read_csv(out / "moving_averages.csv")
    assert {"ma_20", "ma_50"} <= set(ma.columns)
    snap = pd.read_csv(out / "latest_snapshot.csv")
    assert len(snap) == 10 and "high_52w" in snap.columns
    sectors = pd.read_csv(out / "sector_returns.csv")
    assert "value_weighted_return_pct" in sectors.columns


def test_settings_reads_symbols_from_env(monkeypatch):
    monkeypatch.setenv("PSX_SYMBOLS", "ogdc, hbl ,")
    assert Settings().symbols == ["OGDC", "HBL"]
