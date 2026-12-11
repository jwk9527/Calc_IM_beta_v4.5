"""Tests for Method_1 USD IM waterfall data prep (visual.py)."""

from datetime import date

import pytest

from get_portfolio.models import NameMetrics, PortfolioResult
from rule_match.method_1_gs_1806.engine import apply_method_1_gs_1806
from rule_match.method_1_gs_1806.visual import (
    OTHERS_KEY,
    build_m1_waterfall_data,
    currency_fx_map,
    segment_key,
)


def _lot(
    *,
    lot_id: str,
    canonical_id: str,
    market: str,
    currency: str,
    signed: float,
    close: float,
    adv60: float | None,
    fx: float | None = None,
    DR_hedge_flag=0,
    DR_pair_id=None,
    DR_leg=None,
    DR_ratio=None,
) -> NameMetrics:
    abs_q = abs(signed)
    return NameMetrics(
        lot_id=lot_id,
        input_ticker=canonical_id,
        canonical_id=canonical_id,
        market=market,
        exchange=market,
        exchange_region="test",
        trading_currency=currency,
        side="short" if signed < 0 else "long",
        quantity=abs_q,
        signed_shares=signed,
        requested_as_of=date(2026, 11, 20),
        used_as_of=date(2026, 11, 20),
        close=close,
        signed_mv=signed * close,
        adv60=adv60,
        s_lq_days60=(abs_q / adv60) if adv60 and adv60 > 0 else None,
        FX_perUSD=fx,
        DR_hedge_flag=DR_hedge_flag,
        DR_pair_id=DR_pair_id,
        DR_leg=DR_leg,
        DR_ratio=DR_ratio,
        status="ok",
    )


def _book(lots: list[NameMetrics], currencies: list[str]) -> PortfolioResult:
    return PortfolioResult(
        requested_as_of=date(2026, 11, 20),
        lots=lots,
        underlyings=[],
        by_currency={},
        mixed_currency=len(currencies) > 1,
        currencies=currencies,
        parameters={},
    )


def test_usd_conversion_and_portfolio_gmv_im():
    lots = [
        _lot(
            lot_id="9988",
            canonical_id="09988.HK",
            market="HK",
            currency="HKD",
            signed=8_000.0,
            close=83.75,
            adv60=78_212_576.55,
            fx=7.9,
            DR_hedge_flag=1,
            DR_pair_id="BABA_9988",
            DR_leg="ORD",
            DR_ratio=8.0,
        ),
        _lot(
            lot_id="BABA",
            canonical_id="BABA.US",
            market="US",
            currency="USD",
            signed=-1_000.0,
            close=85.38,
            adv60=10_203_220.03333333,
            fx=1.0,
            DR_hedge_flag=1,
            DR_pair_id="BABA_9988",
            DR_leg="DR",
            DR_ratio=8.0,
        ),
    ]
    book = _book(lots, ["HKD", "USD"])
    m1 = apply_method_1_gs_1806(book)
    wf = build_m1_waterfall_data(m1, book)

    assert m1.usd_im_total is not None
    assert wf.im_usd == pytest.approx(m1.usd_im_total)
    # GMV: HKD 670000/7.9 + USD 85380/1
    assert wf.gmv_usd == pytest.approx(670_000.0 / 7.9 + 85_380.0)
    fx = currency_fx_map(book)
    assert fx["HKD"][0] == "ok" and fx["HKD"][1] == pytest.approx(7.9)
    assert fx["USD"][0] == "ok" and fx["USD"][1] == pytest.approx(1.0)

    by_key = {s.key: s for s in wf.top_segments}
    hk = by_key[segment_key("09988.HK", "long")]
    us = by_key[segment_key("BABA.US", "short")]
    assert hk.components.boxed_usd == pytest.approx(33_500.0 / 7.9)
    assert us.components.boxed_usd == pytest.approx(0.0)
    assert hk.components.base_usd + hk.components.liquidity_usd + hk.components.boxed_usd == pytest.approx(
        hk.im_usd
    )
    assert us.components.base_usd + us.components.liquidity_usd + us.components.boxed_usd == pytest.approx(
        us.im_usd
    )
    assert wf.others is None  # only two segments
    assert wf.default_selection_key == (hk.key if hk.im_usd >= us.im_usd else us.key)


def test_group_by_canonical_id_and_direction_same_name_both_sides():
    long_lot = _lot(
        lot_id="L1",
        canonical_id="VOD.US",
        market="US",
        currency="USD",
        signed=1_000.0,
        close=10.0,
        adv60=1_000_000.0,
        fx=1.0,
    )
    short_lot = _lot(
        lot_id="S1",
        canonical_id="VOD.US",
        market="US",
        currency="USD",
        signed=-2_000.0,
        close=10.0,
        adv60=1_000_000.0,
        fx=1.0,
    )
    book = _book([long_lot, short_lot], ["USD"])
    m1 = apply_method_1_gs_1806(book)
    wf = build_m1_waterfall_data(m1, book)

    keys = {s.key for s in wf.top_segments}
    assert segment_key("VOD.US", "long") in keys
    assert segment_key("VOD.US", "short") in keys
    assert wf.im_usd == pytest.approx(9_700.0)
    assert wf.gmv_usd == pytest.approx(30_000.0)
    # Both sides are separate top segments; no Others.
    assert len(wf.top_segments) == 2
    assert wf.others is None
    for seg in wf.top_segments:
        c = seg.components
        assert c.base_usd + c.liquidity_usd + c.boxed_usd == pytest.approx(seg.im_usd)


def test_top10_plus_others_and_component_sum():
    # Twelve names, large ADV so LR ~ 0; distinct IM from MDR only.
    # MDR is 25% of |MV| when ADV is ample, so IM falls with signed size.
    lots = [
        _lot(
            lot_id=f"n{i}",
            canonical_id=f"N{i:02d}.US",
            market="US",
            currency="USD",
            signed=float(12_000 - i * 500),
            close=10.0,
            adv60=1e9,
            fx=1.0,
        )
        for i in range(12)
    ]
    book = _book(lots, ["USD"])
    m1 = apply_method_1_gs_1806(book)
    wf = build_m1_waterfall_data(m1, book)

    assert len(wf.top_segments) == 10
    assert wf.others is not None
    assert wf.others.key == OTHERS_KEY
    assert wf.others.selectable is False
    # Last two names: signed 7,000 and 6,500 → MV 70k and 65k → MDR 17,500 + 16,250
    assert wf.others.im_usd == pytest.approx(17_500.0 + 16_250.0)
    assert [s.canonical_id for s in wf.top_segments] == [f"N{i:02d}.US" for i in range(10)]
    assert wf.default_selection_key == segment_key("N00.US", "long")

    mid_sum = sum(s.im_usd for s in wf.top_segments) + wf.others.im_usd
    assert mid_sum == pytest.approx(wf.im_usd)
    assert mid_sum == pytest.approx(m1.usd_im_total)

    for seg in wf.top_segments:
        c = seg.components
        assert c.base_usd + c.liquidity_usd + c.boxed_usd == pytest.approx(c.im_usd)
        assert c.im_usd == pytest.approx(seg.im_usd)


def test_missing_fx_excludes_currency_from_usd_segments():
    lots = [
        _lot(
            lot_id="hk",
            canonical_id="00005.HK",
            market="HK",
            currency="HKD",
            signed=1_000.0,
            close=50.0,
            adv60=1e9,
            fx=None,  # missing → excluded
        ),
        _lot(
            lot_id="us",
            canonical_id="AAA.US",
            market="US",
            currency="USD",
            signed=1_000.0,
            close=10.0,
            adv60=1e9,
            fx=1.0,
        ),
    ]
    book = _book(lots, ["HKD", "USD"])
    m1 = apply_method_1_gs_1806(book)
    wf = build_m1_waterfall_data(m1, book)

    assert m1.usd_im_total == pytest.approx(2_500.0)  # USD leg only
    assert wf.im_usd == pytest.approx(2_500.0)
    assert all(s.canonical_id != "00005.HK" for s in wf.top_segments)
    assert any("HKD" in n and "missing" in n for n in wf.fx_notes)
    assert wf.gmv_usd == pytest.approx(10_000.0)  # USD GMV only


def test_blank_usd_fx_defaults_to_one():
    lot = _lot(
        lot_id="u",
        canonical_id="AAA.US",
        market="US",
        currency="USD",
        signed=100.0,
        close=10.0,
        adv60=1e9,
        fx=None,
    )
    book = _book([lot], ["USD"])
    m1 = apply_method_1_gs_1806(book)
    wf = build_m1_waterfall_data(m1, book)
    assert wf.im_usd == pytest.approx(m1.names[0].im)
    assert wf.gmv_usd == pytest.approx(1_000.0)
