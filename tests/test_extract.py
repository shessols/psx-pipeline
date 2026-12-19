import pandas as pd
import pytest
import requests

from psx_pipeline import extract
from psx_pipeline.models import RAW_COLUMNS


def test_parse_psx_html_returns_raw_columns(fixtures_dir):
    html = (fixtures_dir / "psx_historical_OGDC.html").read_text()
    df = extract.parse_psx_html(html, "ogdc")
    assert list(df.columns) == RAW_COLUMNS
    assert len(df) == 3
    assert set(df["symbol"]) == {"OGDC"}
    assert df.iloc[0]["volume"] == "3,456,789"


def test_parse_psx_html_rejects_page_without_table():
    with pytest.raises(extract.ExtractError):
        extract.parse_psx_html("<html><p>maintenance</p></html>", "OGDC")


def test_parse_psx_html_rejects_unknown_headers():
    html = "<table><tr><th>FOO</th></tr><tr><td>1</td></tr></table>"
    with pytest.raises(extract.ExtractError):
        extract.parse_psx_html(html, "OGDC")


def test_read_sample_csv(sample_csv):
    df = extract.read_sample_csv(sample_csv)
    assert list(df.columns) == RAW_COLUMNS
    assert df["symbol"].nunique() == 10


def test_land_raw_writes_dated_file(tmp_path):
    from datetime import date

    path = extract.land_raw("<html/>", tmp_path, "OGDC_2026-12.html", date(2026, 12, 19))
    assert path == tmp_path / "2026-12-19" / "OGDC_2026-12.html"
    assert path.read_text() == "<html/>"


class _FakeResponse:
    def __init__(self, text, status=200):
        self.text, self.status_code = text, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")


class _FakeSession:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    def post(self, url, data, timeout):
        self.calls.append((url, data))
        return self.responses.pop(0)


def test_fetch_psx_month_retries_then_succeeds(monkeypatch):
    monkeypatch.setattr(extract.time, "sleep", lambda s: None)
    session = _FakeSession([_FakeResponse("", 503), _FakeResponse("<table/>")])
    html = extract.fetch_psx_month("ogdc", 2026, 12, session=session)
    assert html == "<table/>"
    assert session.calls[0] == (
        "https://dps.psx.com.pk/historical",
        {"month": 12, "year": 2026, "symbol": "OGDC"},
    )


def test_fetch_psx_month_gives_up(monkeypatch):
    monkeypatch.setattr(extract.time, "sleep", lambda s: None)
    session = _FakeSession([_FakeResponse("", 500)] * 3)
    with pytest.raises(extract.ExtractError):
        extract.fetch_psx_month("OGDC", 2026, 12, session=session)


def test_extract_psx_skips_failed_symbols(monkeypatch, tmp_path, fixtures_dir):
    html = (fixtures_dir / "psx_historical_OGDC.html").read_text()

    def fake_fetch(symbol, year, month, base_url, timeout, session):
        if symbol == "BAD":
            raise extract.ExtractError("boom")
        return html

    monkeypatch.setattr(extract, "fetch_psx_month", fake_fetch)
    df = extract.extract_psx(["OGDC", "BAD"], [(2026, 12)], tmp_path)
    assert isinstance(df, pd.DataFrame)
    assert set(df["symbol"]) == {"OGDC"}
