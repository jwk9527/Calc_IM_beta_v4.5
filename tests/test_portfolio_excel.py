"""Concise portfolio Excel roundtrip — no 180-day series, method fields preserved."""

from __future__ import annotations

from datetime import date
from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest

from get_portfolio.models import (
    CurrencyBookMetrics,
    NameMetrics,
    PortfolioResult,
    UnderlyingMetrics,
)
from get_portfolio.portfolio_excel import (
    FORMAT_ID,
    META_SHEET,
    PORTFOLIO_COLUMNS,
    PORTFOLIO_SHEET,
    excel_has_history_series,
    portfolio_excel_bytes,
    read_portfolio_excel,
    write_portfolio_excel,
)
from rule_match.method_1_gs_1806 import apply_method_1_gs_1806
from rule_match.method_2_citi_19 import apply_method_2_citi_19


def _sample_book() -> PortfolioResult:
    lot = NameMetrics(
        lot_id="L1",
        input_ticker="AAPL",
        canonical_id="AAPL.US",
        market="US",
        exchange="US",
        exchange_region="United States",
        trading_currency="USD",
        side="long",
        quantity=800,
        signed_shares=800,
        requested_as_of=date(2026, 11, 20),
        used_as_of=date(2026, 11, 20),
        close=10.0,
        signed_mv=8_000.0,
        adv20=250.0,
        adv60=200.0,
        adv90=180.0,
        vol20=0.2,
        vol60=0.22,
        hv20=0.2,
        hv60=0.22,
        hv90=0.25,
        s_lq_days20=3.2,
        s_lq_days60=4.0,
        s_lq_days90=4.444,
        s_ownership=0.001,
        shares_outstanding=800_000.0,
        mkt_cap=8_000_000.0,
        mkt_cap_currency="USD",
        industrial="Tech",
        status="ok",
    )
    und = UnderlyingMetrics(
        canonical_id="AAPL.US",
        market="US",
        exchange="US",
        exchange_region="United States",
        trading_currency="USD",
        net_signed_shares=800.0,
        abs_net_shares=800.0,
        used_as_of=date(2026, 11, 20),
        close=10.0,
        signed_mv=8_000.0,
        adv20=250.0,
        adv60=200.0,
        adv90=180.0,
        adv20_error=None,
        adv60_error=None,
        adv90_error=None,
        vol20=0.2,
        vol60=0.22,
        hv20=0.2,
        hv60=0.22,
        hv90=0.25,
        hv90_error=None,
        vol_price_adjust="qfq",
        price_source="test",
        vol_source="test",
        s_lq_days20=3.2,
        s_lq_days60=4.0,
        s_lq_days90=4.444,
        s_ownership=0.001,
        shares_outstanding=800_000.0,
        shares_outstanding_as_of="2026-10-01",
        shares_outstanding_source="test",
        shares_outstanding_is_historical=True,
        mkt_cap=8_000_000.0,
        mkt_cap_currency="USD",
        mkt_cap_as_of="2026-11-20",
        mkt_cap_source="test",
        mkt_cap_is_historical=True,
        lot_count=1,
        industrial="Tech",
        status="ok",
    )
    hk = UnderlyingMetrics(
        canonical_id="00700.HK",
        market="HK",
        exchange="HKEX",
        exchange_region="Hong Kong",
        trading_currency="HKD",
        net_signed_shares=-500.0,
        abs_net_shares=500.0,
        used_as_of=date(2026, 11, 20),
        close=400.0,
        signed_mv=-200_000.0,
        adv20=1_000_000.0,
        adv60=900_000.0,
        adv90=800_000.0,
        adv20_error=None,
        adv60_error=None,
        adv90_error=None,
        vol20=0.3,
        vol60=0.28,
        hv20=0.3,
        hv60=0.28,
        hv90=0.35,
        hv20_error=None,
        hv60_error=None,
        hv90_error=None,
        vol_price_adjust="qfq",
        price_source="test",
        vol_source="test",
        s_lq_days20=0.0005,
        s_lq_days60=0.000556,
        s_lq_days90=0.000625,
        s_ownership=None,
        shares_outstanding=None,
        shares_outstanding_as_of=None,
        shares_outstanding_source=None,
        shares_outstanding_is_historical=None,
        mkt_cap=3_000_000_000_000.0,
        mkt_cap_currency="HKD",
        mkt_cap_as_of=None,
        mkt_cap_source="test",
        mkt_cap_is_historical=None,
        lot_count=1,
        industrial="",
        status="ok",
    )
    lot_hk = NameMetrics(
        lot_id="L2",
        input_ticker="00700.HK",
        canonical_id="00700.HK",
        market="HK",
        exchange="HKEX",
        exchange_region="Hong Kong",
        trading_currency="HKD",
        side="short",
        quantity=500,
        signed_shares=-500,
        requested_as_of=date(2026, 11, 20),
        used_as_of=date(2026, 11, 20),
        close=400.0,
        signed_mv=-200_000.0,
        adv60=900_000.0,
        adv90=800_000.0,
        hv90=0.35,
        status="ok",
    )
    book_usd = CurrencyBookMetrics(
        trading_currency="USD",
        n_underlyings=1,
        lmv=8_000.0,
        smv=0.0,
        gmv=8_000.0,
        nmv=8_000.0,
        p_ls_weighted_mkt_cap=8_000_000.0,
        p_ls_weighted_vol=0.22,
        p_ls_weighted_vol_20=0.2,
        p_ls_weighted_vol_60=0.22,
        p_neutrality=1.0,
    )
    book_hkd = CurrencyBookMetrics(
        trading_currency="HKD",
        n_underlyings=1,
        lmv=0.0,
        smv=-200_000.0,
        gmv=200_000.0,
        nmv=-200_000.0,
        p_ls_weighted_mkt_cap=3_000_000_000_000.0,
        p_ls_weighted_vol=0.28,
        p_ls_weighted_vol_20=0.3,
        p_ls_weighted_vol_60=0.28,
        p_neutrality=-1.0,
    )
    return PortfolioResult(
        requested_as_of=date(2026, 11, 20),
        lots=[lot, lot_hk],
        underlyings=[und, hk],
        by_currency={"HKD": book_hkd, "USD": book_usd},
        mixed_currency=True,
        currencies=["HKD", "USD"],
        parameters={"adv60_window_trading_days": 60},
        cross_currency_note="no FX",
    )


def test_roundtrip_preserves_method_inputs(tmp_path: Path):
    original = _sample_book()
    path = tmp_path / "portfolio_list.xlsx"
    write_portfolio_excel(path, original)

    # Concise workbook shape.
    sheets = pd.read_excel(path, sheet_name=None, engine="openpyxl")
    assert set(sheets) == {PORTFOLIO_SHEET, META_SHEET}
    assert list(sheets[PORTFOLIO_SHEET].columns) == PORTFOLIO_COLUMNS
    assert "hv20" in PORTFOLIO_COLUMNS and "hv60" in PORTFOLIO_COLUMNS and "hv90" in PORTFOLIO_COLUMNS
    assert "adv20" in PORTFOLIO_COLUMNS and "adv60" in PORTFOLIO_COLUMNS and "adv90" in PORTFOLIO_COLUMNS
    assert "vol20" not in PORTFOLIO_COLUMNS  # Excel uses HV*, vol* are internal aliases
    assert "DR_ratio" in PORTFOLIO_COLUMNS
    assert len(sheets[PORTFOLIO_SHEET]) == 2
    meta = dict(zip(sheets[META_SHEET]["key"], sheets[META_SHEET]["value"].astype(str)))
    assert meta["format"] == FORMAT_ID
    assert meta["requested_as_of"] == "2026-11-20"
    assert not excel_has_history_series(path)

    loaded = read_portfolio_excel(path)
    assert loaded.requested_as_of == date(2026, 11, 20)
    assert {u.canonical_id for u in loaded.underlyings} == {"AAPL.US", "00700.HK"}

    by_id = {u.canonical_id: u for u in loaded.underlyings}
    aapl = by_id["AAPL.US"]
    assert aapl.net_signed_shares == pytest.approx(800.0)
    assert aapl.close == pytest.approx(10.0)
    assert aapl.signed_mv == pytest.approx(8_000.0)
    assert aapl.adv60 == pytest.approx(200.0)
    assert aapl.adv90 == pytest.approx(180.0)
    assert aapl.hv20 == pytest.approx(0.2)
    assert aapl.hv60 == pytest.approx(0.22)
    assert aapl.hv90 == pytest.approx(0.25)
    assert aapl.vol20 == pytest.approx(0.2)  # internal alias of HV20
    assert aapl.vol60 == pytest.approx(0.22)
    assert aapl.mkt_cap == pytest.approx(8_000_000.0)
    assert aapl.mkt_cap_currency == "USD"
    assert aapl.industrial == "Tech"
    assert aapl.s_lq_days60 == pytest.approx(4.0)
    assert aapl.trading_currency == "USD"

    # M1 / M2 must run with zero API calls from the reloaded book.
    m1_orig = apply_method_1_gs_1806(original)
    m1_load = apply_method_1_gs_1806(loaded)
    assert len(m1_load.names) == len(m1_orig.names)
    for a, b in zip(
        sorted(m1_orig.names, key=lambda x: x.canonical_id),
        sorted(m1_load.names, key=lambda x: x.canonical_id),
    ):
        assert a.canonical_id == b.canonical_id
        assert a.status == b.status
        if a.im is not None:
            assert b.im == pytest.approx(a.im)
        assert (a.adv60 or None) == pytest.approx(b.adv60) if a.adv60 is not None else b.adv60 is None

    m2_orig = apply_method_2_citi_19(original)
    m2_load = apply_method_2_citi_19(loaded)
    for a, b in zip(
        sorted(m2_orig.names, key=lambda x: x.canonical_id),
        sorted(m2_load.names, key=lambda x: x.canonical_id),
    ):
        assert a.canonical_id == b.canonical_id
        assert a.status == b.status
        if a.im is not None:
            assert b.im == pytest.approx(a.im, rel=1e-9, abs=1e-6)


def test_excel_bytes_roundtrip_and_no_history_sheet():
    original = _sample_book()
    raw = portfolio_excel_bytes(original)
    loaded = read_portfolio_excel(BytesIO(raw))
    assert len(loaded.underlyings) == 2
    sheets = pd.read_excel(BytesIO(raw), sheet_name=None, engine="openpyxl")
    forbidden = {"history", "bars", "ohlc", "daily", "lookback", "timeseries"}
    assert forbidden.isdisjoint({n.lower() for n in sheets})
    # portfolio sheet must not embed OHLCV columns
    cols = {c.lower() for c in sheets[PORTFOLIO_SHEET].columns}
    assert "volume" not in cols
    assert "open" not in cols
    assert "high" not in cols
    assert "low" not in cols


def test_rejects_history_sheet(tmp_path: Path):
    path = tmp_path / "fat.xlsx"
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        pd.DataFrame(
            [{"canonical_id": "AAPL.US", "market": "US", "signed_shares": 1, "close": 10}]
        ).to_excel(writer, sheet_name=PORTFOLIO_SHEET, index=False)
        pd.DataFrame(
            [{"date": "2026-01-01", "close": 10, "volume": 1}]
        ).to_excel(writer, sheet_name="history", index=False)
    with pytest.raises(ValueError, match="history"):
        read_portfolio_excel(path)


def test_quantity_side_alternative(tmp_path: Path):
    path = tmp_path / "qty_side.xlsx"
    df = pd.DataFrame(
        [
            {
                "ticker": "AAPL",
                "market": "US",
                "quantity": 100,
                "side": "short",
                "close": 50.0,
                "adv60": 1000.0,
                "adv90": 900.0,
                "hv20": 0.18,
                "hv60": 0.19,
                "hv90": 0.2,
                "mkt_cap": 1e12,
                "mkt_cap_currency": "USD",
                "used_as_of": "2026-11-20",
                "status": "ok",
            }
        ]
    )
    meta = pd.DataFrame(
        [{"key": "requested_as_of", "value": "2026-11-20"}, {"key": "format", "value": FORMAT_ID}]
    )
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=PORTFOLIO_SHEET, index=False)
        meta.to_excel(writer, sheet_name=META_SHEET, index=False)
    loaded = read_portfolio_excel(path)
    u = loaded.underlyings[0]
    assert u.canonical_id == "AAPL.US"
    assert u.net_signed_shares == pytest.approx(-100.0)
    assert u.signed_mv == pytest.approx(-5_000.0)
    assert u.trading_currency == "USD"
