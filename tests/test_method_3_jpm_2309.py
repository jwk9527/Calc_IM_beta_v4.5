"""Focused unit tests for Method_3_JPM_2309. Does not import Method 1 or 2 formulas."""

from datetime import date
from pathlib import Path

import pytest

from get_portfolio.models import PortfolioResult, UnderlyingMetrics
from rule_match.method_3_jpm_2309 import apply_method_3_jpm_2309
from rule_match.method_3_jpm_2309.config import METHOD_ID, fx_factor_for, parent_country_for
from rule_match.method_3_jpm_2309.formulas import (
    assemble_R_i,
    capped_rules_amount,
    cn_country_factor,
    industry_factor,
    issuer_factor,
    lean_factor,
    linear_H,
    liquidity_lookup,
    match_band,
    mkt_cap_usd_bn,
    ownership_lookup,
    portfolio_market_stress_loss,
    issuer_stress_loss,
    vol_factor,
)
from rule_match.method_3_jpm_2309 import config as cfg


def test_method_3_does_not_import_other_methods():
    import ast
    import rule_match.method_3_jpm_2309 as pkg
    import rule_match.method_3_jpm_2309.config as c
    import rule_match.method_3_jpm_2309.engine as eng
    import rule_match.method_3_jpm_2309.formulas as fml
    banned = {"rule_match.method_1_gs_1806", "rule_match.method_2_citi_19"}
    for mod in (pkg, c, eng, fml):
        tree = ast.parse(Path(mod.__file__).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not any(alias.name.startswith(b) for b in banned)
            if isinstance(node, ast.ImportFrom) and node.module:
                assert not any(node.module.startswith(b) for b in banned)


def test_band_edges_inclusive_exclusive():
    # Liquidity: 0.25 charged; 0.5 starts next band; 10 included in 500; >10 max stress
    assert match_band(0.24999, cfg.LIQ_BANDS, cfg.LIQ_TOP_GT) == 0.0
    assert match_band(0.25, cfg.LIQ_BANDS, cfg.LIQ_TOP_GT) == 25.0
    assert match_band(0.5, cfg.LIQ_BANDS, cfg.LIQ_TOP_GT) == 50.0
    assert match_band(10.0, cfg.LIQ_BANDS, cfg.LIQ_TOP_GT) == 500.0
    assert match_band(10.0001, cfg.LIQ_BANDS, cfg.LIQ_TOP_GT) == "max_stress"
    # Ownership exact 5% triggers
    a, stress, _ = ownership_lookup(5.0, missing=False)
    assert stress is None and abs(a - 0.50) < 1e-12
    a, stress, _ = ownership_lookup(10.0, missing=False)
    assert stress is None and abs(a - 1.50) < 1e-12
    a, stress, _ = ownership_lookup(10.0001, missing=False)
    assert stress is None and abs(a - 2.00) < 1e-12
    # Lean exact 10% triggers
    assert abs(lean_factor(10.0) - 0.20) < 1e-12
    assert lean_factor(9.999) == 0.0
    # CN exact 15% triggers
    assert abs(cn_country_factor(15.0) - 0.13) < 1e-12
    assert cn_country_factor(14.999) == 0.0


def test_liquidity_missing_and_max_stress():
    a, stress, flags = liquidity_lookup(None, missing=True)
    assert a == 0.0 and stress == "50%_stress"
    assert any("ADV20" in f for f in flags)
    a, stress, flags = liquidity_lookup(11.0, missing=False)
    assert a == 0.0 and stress == "max_stress"


def test_parent_country_and_baseline_cn_vs_others():
    assert parent_country_for("CN", "") == "CN"
    assert parent_country_for("US", "") == "US"
    assert parent_country_for("HK", "") == "HK"
    assert cfg.baseline_shock_for("CN") == 0.15
    assert cfg.baseline_shock_for("US") == 0.10
    assert cfg.baseline_shock_for("HK") == 0.10


def test_additive_factor_stacking_and_cap():
    B = 150_000.0
    R = assemble_R_i(
        B,
        a_liq=0.25,
        a_own=0.0,
        a_cap=0.0,
        a_vol=0.0,
        a_lean=1.0,
        a_issuer=3.0,
        a_industry=2.0,
        a_country=0.5,
    )
    assert abs(R - 150_000.0 * (1 + 6.75)) < 1e-6
    K = linear_H(1_000_000.0, 1.0)
    D = 0.0
    assert abs(capped_rules_amount(R, D, K) - 1_000_000.0) < 1e-6


def test_fx_schedule_tiers():
    assert fx_factor_for("HKD") == pytest.approx(0.03)
    assert fx_factor_for("CNY") == pytest.approx(0.08)
    assert fx_factor_for("BRL") == pytest.approx(0.10)
    assert fx_factor_for("TRY") is None
    assert fx_factor_for("CNH") is None


def test_mkt_cap_usd_only():
    bn, err = mkt_cap_usd_bn(5_000_000_000.0, "USD")
    assert abs(bn - 5.0) < 1e-12 and err is None
    bn, err = mkt_cap_usd_bn(5_000_000_000.0, "CNY")
    assert bn is None and err and "CNY" in err
    bn, err = mkt_cap_usd_bn(None, "USD")
    assert bn is None


def _underlying(
    canonical_id: str,
    market: str,
    currency: str,
    net: float,
    close: float,
    *,
    adv20: float | None = 1_000_000_000.0,
    hv90: float | None = 0.20,
    mkt_cap: float | None = 50_000_000_000.0,
    mkt_cap_currency: str | None = "USD",
    shares_outstanding: float | None = 10_000_000_000.0,
    industrial: str | None = "Tech",
    status: str = "ok",
    error: str | None = None,
) -> UnderlyingMetrics:
    signed = net * close
    abs_net = abs(net)
    adv_ok = adv20 is not None and adv20 > 0
    s_own = (abs_net / shares_outstanding) if shares_outstanding else None
    return UnderlyingMetrics(
        canonical_id=canonical_id,
        market=market,
        exchange=market,
        exchange_region=market,
        trading_currency=currency,
        net_signed_shares=net,
        abs_net_shares=abs_net,
        used_as_of=date(2026, 11, 20),
        close=close,
        signed_mv=signed,
        adv20=adv20,
        adv60=adv20,
        adv90=adv20,
        adv20_error=None if adv_ok else "missing",
        adv60_error=None,
        adv90_error=None,
        vol20=hv90,
        vol60=hv90,
        hv20=hv90,
        hv60=hv90,
        hv90=hv90,
        vol_price_adjust="test",
        price_source="test",
        vol_source="test",
        s_lq_days20=(abs_net / adv20) if adv_ok else None,
        s_lq_days60=(abs_net / adv20) if adv_ok else None,
        s_lq_days90=(abs_net / adv20) if adv_ok else None,
        s_ownership=s_own,
        shares_outstanding=shares_outstanding,
        shares_outstanding_as_of="2026-11-20",
        shares_outstanding_source="test",
        shares_outstanding_is_historical=True,
        mkt_cap=mkt_cap,
        mkt_cap_currency=mkt_cap_currency,
        mkt_cap_as_of="2026-11-20",
        mkt_cap_source="test",
        mkt_cap_is_historical=True,
        industrial=industrial,
        lot_count=1,
        status=status,
        error=error,
    )


def _book(underlyings) -> PortfolioResult:
    currencies = sorted({u.trading_currency for u in underlyings if u.trading_currency})
    return PortfolioResult(
        requested_as_of=date(2026, 11, 20),
        lots=[],
        underlyings=list(underlyings),
        by_currency={},
        mixed_currency=len(currencies) > 1,
        currencies=currencies,
        parameters={},
    )


def test_cn_baseline_and_single_name_engine():
    # CN long 1e6 notional, tiny liquidity/ownership, large cap, low vol → lean 100%
    u = _underlying("600519.SH", "CN", "CNY", net=100_000.0, close=10.0, adv20=1e12, hv90=0.20, mkt_cap=50e9)
    # |E|=1e6, d≈0, o tiny, Mbar>3, vbar=20, n=100 → lean 100%, issuer 300%, industry 200%, CN 50%
    result = apply_method_3_jpm_2309(_book([u]))
    assert result.method_id == METHOD_ID
    cny = result.by_currency["CNY"]
    name = result.names[0]
    assert abs(name.baseline_shock - 0.15) < 1e-12
    assert abs(name.B_i - 150_000.0) < 1e-6
    assert abs(name.a_lean - 1.0) < 1e-12
    assert abs(name.a_issuer - 3.0) < 1e-12
    assert abs(name.a_industry - 2.0) < 1e-12
    assert abs(name.a_country - 0.50) < 1e-12
    # R_i = 150k * (1+0+0+0+0+1+3+2+0.5) = 150k * 7.5 = 1,125,000 → capped at 1e6
    assert abs(name.K_i - 1_000_000.0) < 1e-6
    assert abs(name.rules_i - 1_000_000.0) < 1e-6
    # Issuer default stress = |E| = 1e6 also binds
    assert abs(cny.F_stress - 1_000_000.0) < 1e-6
    assert abs(cny.R_equity - 1_000_000.0) < 1e-6
    # No FX rate needed for the local add-on: R_FX = 8% × |NMV|, Combined = equity + R_FX
    assert cny.fx_status == "local_only"
    assert abs(cny.R_FX - 0.08 * 1_000_000.0) < 1e-6
    assert cny.R_FX_margin_ccy is None
    assert abs(cny.combined_req - (1_000_000.0 + 80_000.0)) < 1e-6


def test_fx_applies_when_rate_configured():
    u = _underlying("600519.SH", "CN", "CNY", net=100_000.0, close=10.0, adv20=1e12, hv90=0.20)
    result = apply_method_3_jpm_2309(_book([u]), fx_rates={"CNY": 0.14})
    cny = result.by_currency["CNY"]
    assert cny.fx_status == "ok"
    assert abs(cny.R_FX - 0.08 * 1_000_000.0) < 1e-6
    assert abs(cny.R_FX_margin_ccy - 0.08 * 0.14 * 1_000_000.0) < 1e-6
    assert abs(cny.combined_req - (1_000_000.0 + 80_000.0)) < 1e-6


def test_usd_margin_sleeve_fx_zero():
    u = _underlying("AAPL.US", "US", "USD", net=1_000.0, close=100.0, adv20=1e9, hv90=0.25)
    result = apply_method_3_jpm_2309(_book([u]), margin_currency="USD")
    usd = result.by_currency["USD"]
    assert usd.fx_status == "margin_currency"
    assert usd.R_FX == 0.0
    assert result.names[0].baseline_shock == pytest.approx(0.10)


def test_cn_only_country_addon():
    us = _underlying("AAPL.US", "US", "USD", net=1_000.0, close=100.0, industrial="Tech")
    result = apply_method_3_jpm_2309(_book([us]))
    assert result.names[0].a_country == 0.0
    assert result.by_currency["USD"].cn_concentration == pytest.approx(0.0)


def test_missing_adv_and_shares_fallback():
    u = _underlying(
        "X.US", "US", "USD", net=1_000.0, close=10.0,
        adv20=None, shares_outstanding=None,
    )
    u.s_ownership = None
    result = apply_method_3_jpm_2309(_book([u]))
    name = result.names[0]
    # |E|=10_000; 50% stress from both → D=5_000; max stress not triggered
    assert abs(name.D_i - 5_000.0) < 1e-6
    assert name.a_liq == 0.0 and name.a_own == 0.0
    assert any("ADV20" in f for f in name.flags)
    assert any("shares outstanding" in f for f in name.flags)


def test_g_zero_behavior():
    u = _underlying("FLAT.US", "US", "USD", net=0.0, close=10.0)
    u.signed_mv = 0.0
    result = apply_method_3_jpm_2309(_book([u]))
    usd = result.by_currency["USD"]
    assert usd.gmv == 0.0
    assert usd.lean_n == 0.0
    assert usd.a_vol == 0.0 and usd.a_lean == 0.0
    assert usd.R_rules == 0.0
    assert usd.F_stress == 0.0


def test_linear_stress_issuer_default_and_rally():
    # Long 100: default loss 100; rally loss 0
    assert issuer_stress_loss(100.0, 0.0) == pytest.approx(100.0)
    assert issuer_stress_loss(100.0, 2.0) == pytest.approx(0.0)
    # Short -100: default loss 0; rally loss 100
    assert issuer_stress_loss(-100.0, 0.0) == pytest.approx(0.0)
    assert issuer_stress_loss(-100.0, 2.0) == pytest.approx(100.0)
    # Market selloff 0.80 on net long 100: loss 20
    assert portfolio_market_stress_loss([100.0], 0.80) == pytest.approx(20.0)
    # Market rally 1.15 on net short -100: loss 15
    assert portfolio_market_stress_loss([-100.0], 1.15) == pytest.approx(15.0)


def test_per_currency_isolation_no_cross_sum():
    us = _underlying("AAPL.US", "US", "USD", net=1_000.0, close=10.0)
    hk = _underlying("0700.HK", "HK", "HKD", net=2_000.0, close=10.0)
    result = apply_method_3_jpm_2309(_book([us, hk]))
    assert set(result.by_currency) == {"USD", "HKD"}
    # Each sleeve Combined_Req is local; no grand total attribute
    assert not hasattr(result, "combined_req_total")
    assert result.by_currency["USD"].gmv == pytest.approx(10_000.0)
    assert result.by_currency["HKD"].gmv == pytest.approx(20_000.0)


def test_non_usd_mkt_cap_visible_error_no_silent_charge():
    u = _underlying(
        "600000.SH", "CN", "CNY", net=1_000.0, close=10.0,
        mkt_cap=200e9, mkt_cap_currency="CNY",
    )
    result = apply_method_3_jpm_2309(_book([u]))
    name = result.names[0]
    assert name.mkt_cap_usd_bn is None
    assert name.a_cap == 0.0
    assert any("mkt_cap" in f.lower() or "market-cap" in f.lower() for f in name.flags)


def test_missing_industry_no_charge():
    u = _underlying("AAPL.US", "US", "USD", net=1_000.0, close=10.0, industrial=None)
    result = apply_method_3_jpm_2309(_book([u]))
    assert result.names[0].a_industry == 0.0
    assert any("industry" in n.lower() for n in result.names[0].notes)


def test_vol_grid_uses_percent():
    # vbar 30% → factor 0; 40% → 10%
    assert vol_factor(39.999) == 0.0
    assert abs(vol_factor(40.0) - 0.10) < 1e-12
    assert abs(vol_factor(100.0) - 0.50) < 1e-12
    assert abs(vol_factor(100.1) - 0.75) < 1e-12


def test_issuer_industry_grids():
    assert issuer_factor(4.999) == 0.0
    assert abs(issuer_factor(5.0) - 0.50) < 1e-12
    assert abs(issuer_factor(50.0001) - 3.00) < 1e-12
    assert industry_factor(9.999) == 0.0
    assert abs(industry_factor(10.0) - 0.25) < 1e-12
