"""Live-fetch market/parent handling and the Step-1 A–Y result table (no network)."""

from datetime import date
from io import BytesIO

import pandas as pd

import get_portfolio.engine as engine
from demo_page import portfolio_app
from get_portfolio.models import PositionInput
from get_portfolio.portfolio_excel import FIXED_AY_COLUMNS, portfolio_rows

AY_EXPECTED = [
    "ticker", "canonical_id", "market", "exchange", "exchange_region", "trading_currency",
    "industrial", "signed_shares", "used_as_of", "close", "signed_mv", "adv20", "adv60",
    "adv90", "hv20", "hv60", "hv90", "shares_outstanding", "mkt_cap", "mkt_cap_currency",
    "s_lq_days20", "s_lq_days60", "s_lq_days90", "s_ownership", "parent_country",
]

SAMPLE_ROWS = [
    {"ticker": "AIZ", "quantity": 10000, "side": "long", "market": "US", "industrial": "保险"},
    {"ticker": "C", "quantity": 10000, "side": "short", "market": "US", "industrial": "银行页"},
    {"ticker": "CSGP", "quantity": 10000, "side": "short", "market": "US", "industrial": "房地产服务"},
    {"ticker": "EXE", "quantity": 10000, "side": "long", "market": "US", "industrial": "油气供应链"},
    {"ticker": "VRTX", "quantity": 10000, "side": "short", "market": "US", "industrial": "生物科技于制药"},
    {"ticker": "301217", "quantity": 10000, "side": "long", "market": "CN", "industrial": "金属与矿业"},
    {"ticker": "601360", "quantity": 10000, "side": "short", "market": "CN", "industrial": "银行页"},
    {"ticker": "688981", "quantity": 10000, "side": "long", "market": "CN", "industrial": "半导体"},
    {"ticker": "600930", "quantity": 10000, "side": "long", "market": "CN", "industrial": "公共电力事业"},
    {"ticker": "981.HK", "quantity": 10000, "side": "short", "market": "CN", "industrial": "半导体"},
]


def _stub_fetch(monkeypatch, fail: set[str] | None = None):
    seen: list[tuple[str, str]] = []
    fail = fail or set()

    def fake(parsed, as_of, force_refresh=False):
        seen.append((parsed.canonical_id, parsed.market))
        if parsed.canonical_id in fail:
            return {"error": "stubbed fetch failure", "notes": []}
        return {"error": "stubbed: no network in tests", "notes": []}

    monkeypatch.setattr(engine, "_fetch_one", fake)
    return seen


def test_981_hk_cn_proceeds_as_hk_listing(monkeypatch):
    seen = _stub_fetch(monkeypatch)
    positions = [PositionInput(**r) for r in SAMPLE_ROWS]
    result = engine.build_portfolio(positions, date(2026, 12, 4))
    assert ("00981.HK", "HK") in seen
    lot = next(x for x in result.lots if x.input_ticker == "981.HK")
    assert lot.canonical_id == "00981.HK"
    assert lot.market == "HK"
    assert lot.trading_currency == "HKD"
    assert "suffix implies" not in (lot.error or "")
    assert lot.parent_country == "CN"
    # Every other name was still attempted.
    assert len(result.lots) == len(SAMPLE_ROWS)


def test_failed_ticker_does_not_abort_book(monkeypatch):
    seen = _stub_fetch(monkeypatch, fail={"00981.HK"})
    positions = [PositionInput(**r) for r in SAMPLE_ROWS] + [
        PositionInput(ticker="", quantity=1, side="long")
    ]
    result = engine.build_portfolio(positions, date(2026, 12, 4))
    assert len(seen) == len(SAMPLE_ROWS)
    ay = portfolio_app.portfolio_ay_frame(result)
    row = ay[ay["canonical_id"] == "00981.HK"].iloc[0]
    assert row["market"] == "HK"
    assert row["parent_country"] == "CN"


def test_ay_columns_match_excel_order(monkeypatch):
    _stub_fetch(monkeypatch)
    result = engine.build_portfolio([PositionInput(**r) for r in SAMPLE_ROWS], date(2026, 12, 4))
    ay = portfolio_app.portfolio_ay_frame(result)
    assert list(ay.columns) == AY_EXPECTED == FIXED_AY_COLUMNS
    assert len(ay) == len(result.underlyings)
    expected = pd.DataFrame(portfolio_rows(result), columns=FIXED_AY_COLUMNS)
    pd.testing.assert_frame_equal(ay, expected)
    others = ay[ay["canonical_id"] != "00981.HK"]
    assert set(others["parent_country"]) <= {"US", "HK", "CN"}


def test_excel_import_keeps_sheet_identity():
    from get_portfolio.portfolio_excel import read_portfolio_excel

    frame = pd.DataFrame(
        [
            {"ticker": "BABA", "canonical_id": "BABA.US", "market": "US", "exchange": "US",
             "exchange_region": "United States", "trading_currency": "USD",
             "signed_shares": -1000, "close": 85.38, "parent_country": "CN"},
            {"ticker": "981.HK", "canonical_id": "00981.HK", "market": "CN", "exchange": "HKEX",
             "exchange_region": "Hong Kong", "trading_currency": "HKD",
             "signed_shares": -10000, "close": 10.0},
        ]
    )
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        frame.to_excel(writer, sheet_name="portfolio", index=False)
    buf.seek(0)
    result = read_portfolio_excel(buf)
    by_id = {u.canonical_id: u for u in result.underlyings}
    assert by_id["BABA.US"].market == "US"
    assert by_id["BABA.US"].parent_country == "CN"
    # Explicit Excel listing columns are kept even if the sheet market differs.
    smic = by_id["00981.HK"]
    assert smic.exchange == "HKEX"
    assert smic.trading_currency == "HKD"
    assert smic.market == "CN"
