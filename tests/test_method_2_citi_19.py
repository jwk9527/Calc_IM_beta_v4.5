"""Focused unit tests for Method_2_CITI_19. Does not import Method 1 formulas."""

from datetime import date

import pytest

from get_portfolio.models import NameMetrics, PortfolioResult, UnderlyingMetrics
from rule_match.method_2_citi_19 import apply_method_2_citi_19
from rule_match.method_2_citi_19.config import (
    DEVELOPED_PARAMS,
    EMERGING_PARAMS,
    METHOD_ID,
    market_group_for,
    industry_basket_key,
    map_industry_to_sector,
    sector_tag,
)
from rule_match.method_2_citi_19.formulas import (
    concentration_shock,
    liquidity_addon,
    market_shock,
    minimum_margin,
    packaged_base,
    position_concentration_addon,
    sector_concentration_addon,
    small_cap_multiplier,
    tranche_t,
    volatility_addon,
)
from rule_match.method_2_citi_19.visual import build_m2_waterfall_data


def test_method_2_does_not_import_method_1():
    import rule_match.method_2_citi_19 as pkg
    import rule_match.method_2_citi_19.config as cfg
    import rule_match.method_2_citi_19.engine as eng
    import rule_match.method_2_citi_19.formulas as fml
    for mod in (pkg, cfg, eng, fml):
        assert "method_1_gs_1806" not in getattr(mod, "__file__", "")
        assert not any("method_1" in name for name in dir(mod) if "gs_1806" in name)
        assert "rule_match.method_1_gs_1806" not in getattr(mod, "__dict__", {})


def test_developed_and_emerging_market_shock_with_gains_factor():
    m_dm = market_shock(100.0, 40.0, 0.25, 0.50)
    assert abs(m_dm - 0.25 * max(100 - 0.50 * 40, 40 - 0.50 * 100)) < 1e-12
    assert abs(m_dm - 20.0) < 1e-12
    m_em = market_shock(100.0, 40.0, 0.3125, 0.25)
    assert abs(m_em - 0.3125 * max(100 - 0.25 * 40, 40 - 0.25 * 100)) < 1e-12
    assert abs(m_em - 28.125) < 1e-12
    m_dm_short = market_shock(40.0, 100.0, 0.25, 0.50)
    assert abs(m_dm_short - 20.0) < 1e-12


def test_min_margin_and_concentration_shock():
    assert abs(minimum_margin(1_000.0, 0.125) - 125.0) < 1e-12
    assert abs(minimum_margin(1_000.0, 0.188) - 188.0) < 1e-12
    assert abs(concentration_shock(400.0) - 200.0) < 1e-12


@pytest.mark.parametrize(
    "r, expected",
    [
        (0.0, 1.0),
        (0.249999, 1.0),
        (0.25, 1.125),
        (0.499999, 1.125),
        (0.50, 1.25),
        (0.749999, 1.25),
        (0.75, 1.5),
        (1.0, 1.5),
        (None, 1.0),
    ],
)
def test_small_cap_multiplier_breakpoints_step_up(r, expected):
    assert small_cap_multiplier(r) == expected


def test_liquidity_official_example_and_edges():
    v = 10_000_000.0
    amount, flag = liquidity_addon(d=2.0, v_i=v, base_rate_value=0.0)
    assert flag is None
    assert abs(amount - 450_000.0) < 1e-8
    scaled, _ = liquidity_addon(d=2.0, v_i=v, base_rate_value=0.20)
    assert abs(scaled - 450_000.0) < 1e-8
    zero, _ = liquidity_addon(d=0.5, v_i=v, base_rate_value=0.0)
    assert zero == 0.0
    below, _ = liquidity_addon(d=0.4, v_i=v, base_rate_value=0.0)
    assert below == 0.0
    full, _ = liquidity_addon(d=5.0, v_i=v, base_rate_value=0.25)
    assert abs(full - v) < 1e-8
    above, _ = liquidity_addon(d=8.0, v_i=v, base_rate_value=0.0)
    assert abs(above - v) < 1e-8
    missing, flag = liquidity_addon(d=None, v_i=v, base_rate_value=0.10, d_missing=True)
    assert "missing ADV90" in (flag or "")
    assert abs(missing - v) < 1e-8


def test_missing_hv90_vol_addon_is_zero():
    amount, flag = volatility_addon(hv90=None, v_i=1_000.0, base_rate_value=0.2, missing=True)
    assert amount == 0.0
    assert "missing HV90" in (flag or "")
    zero, flag = volatility_addon(hv90=0.80, v_i=1_000.0, base_rate_value=0.0)
    assert flag is None and zero == 0.0
    pos, _ = volatility_addon(hv90=0.90, v_i=1_000.0, base_rate_value=0.0)
    assert abs(pos - 50.0) < 1e-12
    scaled, _ = volatility_addon(hv90=0.90, v_i=1_000.0, base_rate_value=0.20)
    assert abs(scaled - 50.0) < 1e-12


def test_tranche_function_and_position_full_notional():
    assert tranche_t(0.04, 0.05, 0.15) == 0.0
    assert abs(tranche_t(0.10, 0.05, 0.15) - 0.05) < 1e-12
    assert abs(tranche_t(0.40, 0.30, 0.50) - 0.10) < 1e-12
    a0 = position_concentration_addon(p_i=1.0, gmv=100.0, base_rate_value=0.0)
    assert abs(a0 - 60.0) < 1e-12
    a_s = position_concentration_addon(p_i=1.0, gmv=100.0, base_rate_value=0.25)
    assert abs(a_s - 60.0) < 1e-12
    s_s = sector_concentration_addon(p_k=1.0, gmv=100.0, base_rate_value=0.25)
    assert abs(s_s - 10.0) < 1e-12


def _underlying(
    canonical_id: str,
    market: str,
    currency: str,
    net: float,
    close: float,
    *,
    adv90: float | None = 1_000_000_000.0,
    hv90: float | None = 0.20,
    mkt_cap: float | None = 50_000_000_000.0,
    mkt_cap_currency: str | None = None,
    industrial: str | None = None,
    status: str = "ok",
    error: str | None = None,
    adv90_error: str | None = None,
    hv90_error: str | None = None,
    fx: float | None = None,
) -> UnderlyingMetrics:
    signed = net * close
    abs_net = abs(net)
    adv_ok = adv90 is not None and adv90 > 0
    if fx is None:
        fx = 1.0 if currency == "USD" else None
    return UnderlyingMetrics(
        canonical_id=canonical_id,
        market=market,
        exchange=market,
        exchange_region="test",
        trading_currency=currency,
        net_signed_shares=net,
        abs_net_shares=abs_net,
        used_as_of=date(2026, 11, 20),
        close=close,
        signed_mv=signed,
        adv20=adv90,
        adv60=adv90,
        adv90=adv90,
        adv20_error=None,
        adv60_error=None,
        adv90_error=adv90_error,
        vol20=hv90,
        vol60=hv90,
        hv90=hv90,
        hv90_error=hv90_error,
        vol_price_adjust="test",
        price_source="test",
        vol_source="test",
        s_lq_days20=(abs_net / adv90) if adv_ok else None,
        s_lq_days60=(abs_net / adv90) if adv_ok else None,
        s_lq_days90=(abs_net / adv90) if adv_ok else None,
        s_ownership=None,
        shares_outstanding=None,
        shares_outstanding_as_of=None,
        shares_outstanding_source=None,
        shares_outstanding_is_historical=None,
        mkt_cap=mkt_cap,
        mkt_cap_currency=mkt_cap_currency if mkt_cap_currency is not None else currency,
        mkt_cap_as_of="2026-11-20",
        mkt_cap_source="test",
        mkt_cap_is_historical=True,
        industrial=industrial,
        lot_count=1,
        status=status,
        error=error,
        FX_perUSD=fx,
    )


def _lot(
    *,
    lot_id: str,
    canonical_id: str,
    market: str,
    currency: str,
    signed: float,
    close: float,
    adv90: float | None = 1_000_000_000.0,
    hv90: float | None = 0.20,
    mkt_cap: float | None = 50_000_000_000.0,
    industrial: str | None = None,
    fx: float | None = None,
) -> NameMetrics:
    abs_q = abs(signed)
    if fx is None:
        fx = 1.0 if currency == "USD" else None
    adv_ok = adv90 is not None and adv90 > 0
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
        adv90=adv90,
        hv90=hv90,
        s_lq_days90=(abs_q / adv90) if adv_ok else None,
        mkt_cap=mkt_cap,
        mkt_cap_currency=currency,
        industrial=industrial,
        FX_perUSD=fx,
        status="ok",
    )


def _book(underlyings=None, lots=None) -> PortfolioResult:
    underlyings = list(underlyings or [])
    lots = list(lots or [])
    currencies = sorted(
        {
            *(u.trading_currency for u in underlyings if u.trading_currency),
            *(r.trading_currency for r in lots if r.trading_currency),
        }
    )
    return PortfolioResult(
        requested_as_of=date(2026, 11, 20),
        lots=lots,
        underlyings=underlyings,
        by_currency={},
        mixed_currency=len(currencies) > 1,
        currencies=currencies,
        parameters={},
    )


def test_packaged_base_developed_book_and_allocation():
    # Two US names, both large-cap so r=0, m=1.0. Long 80 + short 20, G=100.
    # M_market = 0.25*max(80-10, 20-40)=0.25*70=17.5
    # M_min = 0.125*100=12.5
    # M_conc = 0.50*80=40  ← binds
    # M_base=40, base_rate=0.40
    a = _underlying("AAPL.US", "US", "USD", net=8.0, close=10.0, mkt_cap=100e9)
    b = _underlying("MSFT.US", "US", "USD", net=-2.0, close=10.0, mkt_cap=200e9)
    result = apply_method_2_citi_19(_book([a, b]))
    assert result.method_id == METHOD_ID
    assert abs(result.m_market - 17.5) < 1e-12
    assert abs(result.m_min - 12.5) < 1e-12
    assert abs(result.m_conc - 40.0) < 1e-12
    assert abs(result.m_raw_max - 40.0) < 1e-12
    assert result.r == 0.0 and result.m_r == 1.0
    assert abs(result.m_base - 40.0) < 1e-12
    assert abs(result.base_rate - 0.40) < 1e-12
    by_id = {n.canonical_id: n for n in result.names}
    assert abs(by_id["AAPL.US"].base_i - 32.0) < 1e-12
    assert abs(by_id["MSFT.US"].base_i - 8.0) < 1e-12
    assert abs(sum(n.base_i for n in result.names) - result.m_base) < 1e-12
    assert abs(sum(n.im for n in result.names) - result.usd_im) < 1e-12
    usd = result.by_currency["USD"]
    assert abs(usd.combined_req - result.usd_im) < 1e-12


def test_emerging_shock_used_for_cny_book():
    a = _underlying("600519.SH", "CN", "CNY", net=10.0, close=10.0, mkt_cap=500e9, fx=7.0)
    result = apply_method_2_citi_19(_book([a]))
    # Local V=100 → USD V=100/7
    v_usd = 100.0 / 7.0
    assert abs(result.usd_gmv - v_usd) < 1e-12
    assert abs(result.m_em - 0.3125 * v_usd) < 1e-12
    assert abs(result.m_min - 0.188 * v_usd) < 1e-12
    assert abs(result.m_conc - 0.50 * v_usd) < 1e-12
    assert abs(result.m_dm - 0.0) < 1e-12


def test_mr_breakpoints_on_a_live_book():
    small = _underlying("SMALL.US", "US", "USD", net=10.0, close=10.0, mkt_cap=8_000_000_000.0)
    large = _underlying("LARGE.US", "US", "USD", net=10.0, close=10.0, mkt_cap=80_000_000_000.0)
    result = apply_method_2_citi_19(_book([small, large]))
    assert result.r == pytest.approx(0.50)
    assert result.m_r == 1.25
    missing = _underlying("MISS.US", "US", "USD", net=10.0, close=10.0, mkt_cap=None)
    result2 = apply_method_2_citi_19(_book([large, missing]))
    assert result2.r == pytest.approx(0.0)
    assert result2.m_r == 1.0
    miss = [n for n in result2.names if n.canonical_id == "MISS.US"][0]
    assert miss.excluded_from_r
    assert any("excluded from r" in f for f in miss.flags)
    only = apply_method_2_citi_19(_book([missing]))
    assert only.no_usable_mkt_cap
    assert only.m_r == 1.0
    assert only.names[0].base_i is not None


def test_all_blank_industrial_flat_10_on_full_v_i():
    a = _underlying("AAPL.US", "US", "USD", net=10.0, close=10.0, industrial=None)
    b = _underlying("MSFT.US", "US", "USD", net=5.0, close=10.0, industrial="")
    lots = [
        _lot(lot_id="L1", canonical_id="AAPL.US", market="US", currency="USD", signed=10, close=10, industrial=None),
        _lot(lot_id="L2", canonical_id="MSFT.US", market="US", currency="USD", signed=5, close=10, industrial=""),
    ]
    result = apply_method_2_citi_19(_book([a, b], lots=lots))
    assert result.sector_all_blank_flat_10
    for n in result.names:
        if n.status == "ok":
            assert n.a_sector == pytest.approx(0.10 * n.v_i)
    assert result.base_rate > 0


def test_mixed_industrial_unlisted_basket_and_pro_rata_split():
    names = [
        _underlying("T1.US", "US", "USD", net=10, close=10, industrial="Tech"),
        _underlying("T2.US", "US", "USD", net=10, close=10, industrial="Tech"),
        _underlying("B1.US", "US", "USD", net=10, close=10, industrial="Banks"),
        _underlying("N1.US", "US", "USD", net=10, close=10, industrial=None),
    ]
    lots = [
        _lot(
            lot_id=f"L{i}",
            canonical_id=u.canonical_id,
            market="US",
            currency="USD",
            signed=10,
            close=10,
            industrial=u.industrial,
        )
        for i, u in enumerate(names, start=1)
    ]
    result = apply_method_2_citi_19(_book(names, lots=lots))
    assert not result.sector_all_blank_flat_10
    by = {n.canonical_id: n for n in result.names}
    # Blank and unlisted "Tech" share the outside-list basket ind_unlisted.
    assert by["N1.US"].sector_tag == "ind_unlisted"
    assert by["T1.US"].sector_tag == "ind_unlisted"
    # "Banks" is an Industry Group of Financial → basket keyed by the sector.
    assert by["B1.US"].sector_tag == "ind_Financial"
    assert by["T1.US"].a_sector == pytest.approx(by["T2.US"].a_sector)
    # unlisted basket = T1 + T2 + blank N1 = 300 of 400 → p_k = 0.75
    unlisted_addon = sector_concentration_addon(p_k=0.75, gmv=400.0, base_rate_value=result.base_rate)
    assert by["T1.US"].a_sector + by["T2.US"].a_sector + by["N1.US"].a_sector == pytest.approx(
        unlisted_addon
    )
    assert by["N1.US"].a_sector == pytest.approx(unlisted_addon / 3)
    assert by["B1.US"].a_sector == pytest.approx(0.0)


def test_sector_baskets_cross_currencies_in_usd():
    """USD Tech + HKD Tech merge into one industry basket after FX conversion."""
    lots = [
        _lot(lot_id="L1", canonical_id="A.US", market="US", currency="USD", signed=3, close=10, industrial="Tech", fx=1.0),
        _lot(lot_id="L2", canonical_id="B.US", market="US", currency="USD", signed=7, close=10, industrial="Tech", fx=1.0),
        _lot(lot_id="L3", canonical_id="C.HK", market="HK", currency="HKD", signed=10, close=10, industrial="Tech", fx=5.0),
    ]
    # Underlyings unused when lots present; still provide empty list.
    result = apply_method_2_citi_19(_book([], lots=lots))
    # USD: 30+70=100; HKD local 100 / FX5 = 20 USD → Tech N_k = 120, G=120
    assert result.usd_gmv == pytest.approx(120.0)
    tech = [b for b in result.sector_baskets if b["sector_tag"] == "ind_unlisted"]
    assert len(tech) == 1
    assert tech[0]["n_k"] == pytest.approx(120.0)
    by = {n.canonical_id: n for n in result.names}
    # Pro-rata by USD MV: 30, 70, 20
    total_sector = sum(n.a_sector for n in result.names if n.status == "ok")
    assert by["A.US"].a_sector == pytest.approx(total_sector * 30 / 120)
    assert by["B.US"].a_sector == pytest.approx(total_sector * 70 / 120)
    assert by["C.HK"].a_sector == pytest.approx(total_sector * 20 / 120)


def test_no_netting_of_opposite_legs_same_security():
    """Long and short lots of the same canonical_id stay separate; Q uses abs sum."""
    lots = [
        _lot(lot_id="L_long", canonical_id="AAPL.US", market="US", currency="USD", signed=10, close=10, adv90=100.0),
        _lot(lot_id="L_short", canonical_id="AAPL.US", market="US", currency="USD", signed=-4, close=10, adv90=100.0),
    ]
    # Also plant a netted underlying that would wrongly collapse to +6 if preferred.
    netted = _underlying("AAPL.US", "US", "USD", net=6.0, close=10.0, adv90=100.0)
    result = apply_method_2_citi_19(_book([netted], lots=lots))
    ok = [n for n in result.names if n.status == "ok"]
    assert len(ok) == 2
    sides = sorted(n.residual_side for n in ok)
    assert sides == ["long", "short"]
    assert result.usd_gmv == pytest.approx(140.0)  # 100 + 40, not net 60
    # Liquidity Q = 10+4=14, d=14/100=0.14 <= 0.5 → 0 addon
    assert all(n.a_liq == pytest.approx(0.0) for n in ok)
    # Security-level concentration uses 140, not 60
    assert result.m_conc == pytest.approx(0.50 * 140.0)


def test_liquidity_uses_sum_of_absolute_shares():
    lots = [
        _lot(lot_id="L1", canonical_id="X.US", market="US", currency="USD", signed=100, close=1.0, adv90=50.0),
        _lot(lot_id="L2", canonical_id="X.US", market="US", currency="USD", signed=-50, close=1.0, adv90=50.0),
    ]
    result = apply_method_2_citi_19(_book([], lots=lots))
    # Q=150, d=150/50=3 → mid-band liquidity on V=150
    d = 3.0
    v = 150.0
    expected, _ = liquidity_addon(d=d, v_i=v, base_rate_value=0.0)
    assert sum(n.a_liq for n in result.names if n.status == "ok") == pytest.approx(expected)
    # Both legs share the same security d
    assert all(n.d_i == pytest.approx(3.0) for n in result.names if n.status == "ok")


def test_position_concentration_denominator_is_portfolio_usd_gmv():
    lots = [
        _lot(lot_id="U1", canonical_id="A.US", market="US", currency="USD", signed=10, close=10, fx=1.0),  # 100 USD
        _lot(lot_id="H1", canonical_id="B.HK", market="HK", currency="HKD", signed=10, close=10, fx=5.0),  # 20 USD
    ]
    result = apply_method_2_citi_19(_book([], lots=lots))
    assert result.usd_gmv == pytest.approx(120.0)
    by = {n.canonical_id: n for n in result.names}
    # A: p=100/120; B: p=20/120 — both vs portfolio G
    a_pos_a = position_concentration_addon(p_i=100 / 120, gmv=120.0, base_rate_value=result.base_rate)
    a_pos_b = position_concentration_addon(p_i=20 / 120, gmv=120.0, base_rate_value=result.base_rate)
    assert by["A.US"].a_pos == pytest.approx(a_pos_a)
    assert by["B.HK"].a_pos == pytest.approx(a_pos_b)


def test_usd_conversion_and_missing_fx_excluded():
    lots = [
        _lot(lot_id="U1", canonical_id="A.US", market="US", currency="USD", signed=10, close=10, fx=None),  # → 1
        _lot(lot_id="H1", canonical_id="B.HK", market="HK", currency="HKD", signed=10, close=10, fx=7.8),
        _lot(lot_id="C1", canonical_id="C.HK", market="HK", currency="HKD", signed=5, close=10, fx=None),  # missing
    ]
    result = apply_method_2_citi_19(_book([], lots=lots))
    ok = [n for n in result.names if n.status == "ok"]
    err = [n for n in result.names if n.status == "error"]
    assert {n.canonical_id for n in ok} == {"A.US", "B.HK"}
    assert {n.canonical_id for n in err} == {"C.HK"}
    assert result.usd_gmv == pytest.approx(100.0 + 100.0 / 7.8)
    assert any("missing FX_perUSD" in n for n in result.usd_notes)


def test_unified_dm_em_base_sum():
    """M_market = M_DM + M_EM; M_min = 0.125 G_DM + 0.188 G_EM on USD notionals."""
    lots = [
        _lot(lot_id="U1", canonical_id="A.US", market="US", currency="USD", signed=10, close=10, fx=1.0),  # 100
        _lot(lot_id="C1", canonical_id="600519.SH", market="CN", currency="CNY", signed=14, close=10, fx=7.0),  # 20 USD
    ]
    result = apply_method_2_citi_19(_book([], lots=lots))
    assert result.gmv_dm == pytest.approx(100.0)
    assert result.gmv_em == pytest.approx(20.0)
    assert result.m_dm == pytest.approx(0.25 * 100.0)
    assert result.m_em == pytest.approx(0.3125 * 20.0)
    assert result.m_market == pytest.approx(result.m_dm + result.m_em)
    assert result.m_min == pytest.approx(0.125 * 100.0 + 0.188 * 20.0)


def test_waterfall_data_sums_and_five_components():
    lots = [
        _lot(lot_id="L1", canonical_id="A.US", market="US", currency="USD", signed=10, close=10),
        _lot(lot_id="L2", canonical_id="B.US", market="US", currency="USD", signed=-5, close=10),
    ]
    m2 = apply_method_2_citi_19(_book([], lots=lots))
    wf = build_m2_waterfall_data(m2)
    assert wf.component_layout == "m2"
    assert wf.column_ratio == (2, 5, 3)
    assert wf.session_prefix == "m2_wf"
    mid = sum(s.im_usd for s in wf.top_segments) + (wf.others.im_usd if wf.others else 0.0)
    assert mid == pytest.approx(m2.usd_im)
    assert wf.gmv_usd == pytest.approx(m2.usd_gmv)
    seg = wf.top_segments[0]
    c = seg.components
    assert c.layout == "m2"
    assert c.im_usd == pytest.approx(
        c.base_usd + c.liquidity_usd + c.position_usd + c.sector_usd + c.volatility_usd
    )


def test_missing_adv90_and_hv90_on_a_name():
    a = _underlying(
        "ILLQ.US", "US", "USD", net=10, close=10,
        adv90=None, adv90_error="ADV90 needs at least 72 valid days",
        hv90=None, hv90_error="Need 91 closes",
        industrial=None,
    )
    result = apply_method_2_citi_19(_book([a]))
    n = result.names[0]
    assert n.status == "ok"
    assert n.a_liq == pytest.approx(n.v_i)
    assert n.a_vol == 0.0
    assert any("ADV90" in f or "d≥5" in f for f in n.flags)
    assert any("HV90" in f for f in n.flags)
    assert n.base_i == pytest.approx(result.base_rate * n.v_i)
    assert n.im == pytest.approx(n.base_i + n.a_liq + n.a_pos + n.a_vol + n.a_sector)


def test_market_class_lives_in_method_2_only():
    assert market_group_for("US", "USD") is DEVELOPED_PARAMS
    assert market_group_for("HK", "HKD") is DEVELOPED_PARAMS
    assert market_group_for("CN", "CNY") is EMERGING_PARAMS
    assert sector_tag("USD", "") == "ind_unlisted"
    assert sector_tag("CNY", "白酒") == "ind_unlisted"


def test_m1_waterfall_ratio_unchanged():
    """M1 must keep [2, 5, 3]; M2 also uses [2, 5, 3] on its own payload."""
    from demo_page import im_waterfall as wf_mod
    from rule_match.method_1_gs_1806 import visual as m1_vis
    import inspect

    src = inspect.getsource(wf_mod.render_im_waterfall)
    assert "(2, 5, 3)" in src or "[2, 5, 3]" in src
    assert "(2, 4, 4)" not in src and "[2, 4, 4]" not in src
    # Default path uses data.column_ratio; both builders set (2,5,3)
    from rule_match.method_2_citi_19 import visual as m2_vis
    assert "column_ratio=(2, 5, 3)" in inspect.getsource(m1_vis.build_m1_waterfall_data)
    assert "column_ratio=(2, 5, 3)" in inspect.getsource(m2_vis.build_m2_waterfall_data)


def _sector_lots(rows):
    """rows: list of (lot_id, canonical_id, currency, signed, close, industrial, fx)."""
    return [
        _lot(
            lot_id=r[0], canonical_id=r[1], market="HK" if r[2] == "HKD" else ("CN" if r[2] == "CNY" else "US"),
            currency=r[2], signed=r[3], close=r[4], industrial=r[5], fx=r[6],
        )
        for r in rows
    ]


def test_m2_two_groups_same_sector_share_one_basket():
    # Software + Semiconductors → Technology; Banks → Financial.
    lots = _sector_lots([
        ("L1", "A.US", "USD", 10, 10, "Software", 1.0),
        ("L2", "B.US", "USD", 10, 10, "Semiconductors", 1.0),
        ("L3", "C.HK", "HKD", 10, 10, "Banks", 5.0),
        ("L4", "D.US", "USD", 10, 10, "Insurance", 1.0),
    ])
    result = apply_method_2_citi_19(_book([], lots=lots))
    tags = sorted(b["sector_tag"] for b in result.sector_baskets)
    assert tags == ["ind_Financial", "ind_Technology"]
    tech = next(b for b in result.sector_baskets if b["sector_tag"] == "ind_Technology")
    assert tech["n_k"] == pytest.approx(200.0)
    # G = 100 + 100 + 20 (HKD/5) + 100 = 320
    assert tech["p_k"] == pytest.approx(200.0 / 320.0)
    by = {n.canonical_id: n for n in result.names}
    assert by["A.US"].sector_tag == by["B.US"].sector_tag == "ind_Technology"
    assert by["C.HK"].sector_tag == by["D.US"].sector_tag == "ind_Financial"
    # Raw Excel text is preserved on the leg.
    assert by["A.US"].industrial == "Software"
    assert by["A.US"].a_sector + by["B.US"].a_sector == pytest.approx(
        sector_concentration_addon(p_k=200.0 / 320.0, gmv=320.0, base_rate_value=result.base_rate)
    )


def test_m2_sector_name_maps_to_itself_and_joins_group_basket():
    for sector in (
        "Basic Materials", "Consumer Non-Cyclical", "Utilities", "Diversified",
        "Communications", "Industrial", "Technology", "Energy", "Financial",
        "Consumer Cyclical",
    ):
        assert map_industry_to_sector(sector) == sector
    assert map_industry_to_sector("Consumer, Non-cyclical") == "Consumer Non-Cyclical"
    assert map_industry_to_sector("Consumer, Cyclical") == "Consumer Cyclical"
    assert map_industry_to_sector("  semiconductors ") == "Technology"
    assert map_industry_to_sector("Aerospace / Defence") == "Industrial"
    assert map_industry_to_sector("Electrical Compo & Equip") == "Industrial"
    lots = _sector_lots([
        ("L1", "A.US", "USD", 10, 10, "Technology", 1.0),
        ("L2", "B.US", "USD", 10, 10, "Software", 1.0),
        ("L3", "C.US", "USD", 10, 10, "Banks", 1.0),
    ])
    result = apply_method_2_citi_19(_book([], lots=lots))
    tags = sorted(b["sector_tag"] for b in result.sector_baskets)
    assert tags == ["ind_Financial", "ind_Technology"]


def test_m2_unlisted_filled_values_share_one_outside_list_basket():
    assert map_industry_to_sector("Tech") == "unlisted"
    assert map_industry_to_sector("半导体") == "unlisted"
    assert industry_basket_key("银行") == "ind_unlisted"
    lots = _sector_lots([
        ("L1", "A.US", "USD", 10, 10, "Software", 1.0),
        ("L2", "B.US", "USD", 10, 10, "Tech", 1.0),
        ("L3", "C.US", "USD", 10, 10, "半导体", 1.0),
        ("L4", "D.US", "USD", 10, 10, "银行页", 1.0),
    ])
    result = apply_method_2_citi_19(_book([], lots=lots))
    tags = sorted(b["sector_tag"] for b in result.sector_baskets)
    assert tags == ["ind_Technology", "ind_unlisted"]
    unl = next(b for b in result.sector_baskets if b["sector_tag"] == "ind_unlisted")
    assert unl["n_k"] == pytest.approx(300.0)
    by = {n.canonical_id: n for n in result.names}
    # Original Excel text is kept on each leg.
    assert by["B.US"].industrial == "Tech"
    assert by["C.US"].industrial == "半导体"


def test_m2_partial_blank_joins_unlisted_and_all_blank_flat_10_kept():
    assert map_industry_to_sector("") == "unlisted"
    assert map_industry_to_sector(None) == "unlisted"
    assert sector_tag("USD", "") == "ind_unlisted"
    # Partly blank: blank legs join filled unlisted values in ind_unlisted.
    lots = _sector_lots([
        ("L1", "A.US", "USD", 10, 10, "Software", 1.0),
        ("L2", "B.US", "USD", 10, 10, None, 1.0),
        ("L3", "C.US", "USD", 10, 10, "", 1.0),
        ("L4", "D.US", "USD", 10, 10, "白酒", 1.0),
    ])
    result = apply_method_2_citi_19(_book([], lots=lots))
    assert not result.sector_all_blank_flat_10
    tags = sorted(b["sector_tag"] for b in result.sector_baskets)
    assert tags == ["ind_Technology", "ind_unlisted"]
    unl = next(b for b in result.sector_baskets if b["sector_tag"] == "ind_unlisted")
    assert unl["n_k"] == pytest.approx(300.0)
    # All blank → insurance flat 10% on each leg's full USD value (kept).
    blank = _sector_lots([
        ("L1", "A.US", "USD", 10, 10, None, 1.0),
        ("L2", "B.US", "USD", 10, 10, "", 1.0),
    ])
    r2 = apply_method_2_citi_19(_book([], lots=blank))
    assert r2.sector_all_blank_flat_10
    for n in r2.names:
        if n.status == "ok":
            assert n.a_sector == pytest.approx(0.10 * n.v_i)
            assert n.sector_tag is None


def test_m2_unlisted_basket_uses_m2_schedule_not_m5_9pct():
    # Two unlisted texts + blank = 100% of book. M2 top tranche is 15%, not M5's 9%.
    lots = _sector_lots([
        ("L1", "A.US", "USD", 10, 10, "银行", 1.0),
        ("L2", "B.US", "USD", 10, 10, "白酒", 1.0),
        ("L3", "C.US", "USD", 10, 10, None, 1.0),
        ("L4", "D.US", "USD", 10, 10, "Tech", 1.0),
    ])
    result = apply_method_2_citi_19(_book([], lots=lots))
    assert [b["sector_tag"] for b in result.sector_baskets] == ["ind_unlisted"]
    total = sum(n.a_sector for n in result.names if n.status == "ok")
    assert total == pytest.approx(
        sector_concentration_addon(p_k=1.0, gmv=400.0, base_rate_value=result.base_rate)
    )
    # schedule: 0.25*10% + 0.50*15% = 10% of G
    assert total == pytest.approx(0.10 * 400.0)
    assert total != pytest.approx(0.09 * 400.0)


def test_m2_mapping_covers_screenshot_groups_and_matches_m5_buckets():
    from rule_match.method_2_citi_19.config import SECTOR_INDUSTRY_GROUPS
    from rule_match.method_5_hsb2025 import config as m5

    total = sum(len(g) for g in SECTOR_INDUSTRY_GROUPS.values())
    assert total == 73
    for sector, groups in SECTOR_INDUSTRY_GROUPS.items():
        for g in groups:
            assert map_industry_to_sector(g) == sector
            assert m5.map_industrial(g)[0] == sector
