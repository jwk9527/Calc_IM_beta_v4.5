"""Focused unit tests for Method_6_BNP_2025. Does not import Method 1–5 formulas."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from get_portfolio.models import PortfolioResult, UnderlyingMetrics
from rule_match.method_6_bnp2025 import apply_method_6_bnp2025
from rule_match.method_6_bnp2025 import config as cfg
from rule_match.method_6_bnp2025.formulas import (
    em_addon_tier_b,
    fx_exposure_X,
    large_fx_extra,
    naked_floor,
    parse_fx_per_usd,
    to_base,
    top5_conc_amount,
    W,
)


def test_method_6_does_not_import_other_methods():
    import ast
    import rule_match.method_6_bnp2025 as pkg
    import rule_match.method_6_bnp2025.config as c
    import rule_match.method_6_bnp2025.engine as eng
    import rule_match.method_6_bnp2025.formulas as fml

    banned = {
        "rule_match.method_1_gs_1806",
        "rule_match.method_2_citi_19",
        "rule_match.method_3_jpm_2309",
        "rule_match.method_4_cs_clsa",
        "rule_match.method_5_hsb2025",
    }
    for mod in (pkg, c, eng, fml):
        tree = ast.parse(Path(mod.__file__).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not any(alias.name.startswith(b) for b in banned)
            if isinstance(node, ast.ImportFrom) and node.module:
                assert not any(node.module.startswith(b) for b in banned)


def test_fx_convert_to_base_and_usd_blank():
    assert parse_fx_per_usd(None, trading_currency="USD") == 1.0
    assert parse_fx_per_usd("", trading_currency="HKD") is None
    assert parse_fx_per_usd(7.8, trading_currency="HKD") == pytest.approx(7.8)
    assert to_base(780.0, 7.8) == pytest.approx(100.0)


def test_a2_fx_rulebook_example():
    # P=100, F=70, C=-20 → X=50; tier B 10% → base 5; R=7 → extra 8
    X = fx_exposure_X(100.0, 70.0, -20.0)
    assert X == pytest.approx(50.0)
    base = X * 0.10
    assert base == pytest.approx(5.0)
    extra = large_fx_extra(X, 7.0)
    assert extra == pytest.approx(8.0)


def test_naked_floor_and_em_slice():
    assert naked_floor(0.20) == 0.0
    assert naked_floor(0.40) == 0.25
    assert naked_floor(0.60) == 0.30
    # G=100, U_B=30 → 15*5% + 5*12.5% = 1.375
    assert em_addon_tier_b(30.0, 100.0) == pytest.approx(1.375)


def test_W_helper():
    assert W(30, 10, 25) == pytest.approx(15)
    assert W(5, 10, 25) == 0.0


def _u(
    canonical_id: str,
    market: str,
    currency: str,
    net: float,
    close: float,
    *,
    adv90: float | None = 1e9,
    parent_country: str | None = None,
    exchange_region: str | None = None,
    industrial: str | None = "Tech",
    FX_perUSD: float | None = None,
    **kwargs,
) -> UnderlyingMetrics:
    signed = net * close
    return UnderlyingMetrics(
        canonical_id=canonical_id,
        market=market,
        exchange=market,
        exchange_region=exchange_region or market,
        trading_currency=currency,
        net_signed_shares=net,
        abs_net_shares=abs(net),
        used_as_of=date(2026, 11, 20),
        close=close,
        signed_mv=signed,
        adv20=None,
        adv60=None,
        adv90=adv90,
        adv20_error=None,
        adv60_error=None,
        adv90_error=None if adv90 else "missing",
        vol20=None,
        vol60=None,
        hv20=None,
        hv60=None,
        hv90=None,
        vol_price_adjust=None,
        price_source="test",
        vol_source="test",
        s_lq_days20=None,
        s_lq_days60=None,
        s_lq_days90=(abs(net) / adv90) if adv90 else None,
        s_ownership=None,
        shares_outstanding=None,
        shares_outstanding_as_of=None,
        shares_outstanding_source=None,
        shares_outstanding_is_historical=None,
        mkt_cap=kwargs.pop("mkt_cap", None),
        mkt_cap_currency=currency,
        mkt_cap_as_of=None,
        mkt_cap_source=None,
        mkt_cap_is_historical=None,
        lot_count=1,
        industrial=industrial,
        parent_country=parent_country,
        FX_perUSD=FX_perUSD,
        status="ok",
        error=None,
        **kwargs,
    )


def _portfolio(underlyings, **params) -> PortfolioResult:
    currencies = sorted({u.trading_currency for u in underlyings})
    return PortfolioResult(
        requested_as_of=date(2026, 11, 20),
        lots=[],
        underlyings=underlyings,
        by_currency={},
        mixed_currency=len(currencies) > 1,
        currencies=currencies,
        parameters=dict(params),
        cross_currency_note="",
    )


def test_missing_optional_cols_still_runs():
    names = [
        _u("L1", "US", "USD", 10, 10, parent_country="US"),
        _u("S1", "US", "USD", -10, 10, parent_country="US"),
    ]
    res = apply_method_6_bnp2025(_portfolio(names))
    assert res.base_currency == "USD"
    assert res.M_total is not None and res.M_total > 0
    assert res.by_currency["USD"].combined_req == pytest.approx(res.M_total)
    # defaults Other Issuers
    assert all(n.rH == pytest.approx(0.19) for n in res.names)
    assert all(n.rU == pytest.approx(0.25) for n in res.names)


def test_fx_convert_hkd_before_calcs():
    # HKD 780 local @ 7.8 → 100 USD
    long = _u("HKL", "HK", "HKD", 10, 78.0, parent_country="Hong Kong", FX_perUSD=7.8, m6_rH=0.19, m6_rU=0.25)
    short = _u("HKS", "HK", "HKD", -5, 78.0, parent_country="Hong Kong", FX_perUSD=7.8, m6_rH=0.19, m6_rU=0.25)
    # also a USD name so pairing non-EM vs EM: HK is EM Tier B — same-country pairing
    res = apply_method_6_bnp2025(_portfolio([long, short]))
    by_id = {n.canonical_id: n for n in res.names}
    assert by_id["HKL"].v_i == pytest.approx(100.0)
    assert by_id["HKS"].v_i == pytest.approx(50.0)
    # EM same-country: H = 50
    assert by_id["HKL"].h_i == pytest.approx(50.0)
    assert by_id["HKL"].u_i == pytest.approx(50.0)
    assert by_id["HKS"].h_i == pytest.approx(50.0)
    assert by_id["HKS"].u_i == pytest.approx(0.0)


def test_non_em_vs_em_pairing():
    # Non-EM US long/short pair basket-wide; China long alone stays unhedged
    names = [
        _u("USL", "US", "USD", 10, 10, parent_country="US", m6_rH=0.15, m6_rU=0.20),
        _u("USS", "US", "USD", -8, 10, parent_country="US", m6_rH=0.15, m6_rU=0.20),
        _u("CNL", "CN", "USD", 5, 10, parent_country="China", m6_rH=0.11, m6_rU=0.15),
    ]
    res = apply_method_6_bnp2025(_portfolio(names))
    by_id = {n.canonical_id: n for n in res.names}
    assert by_id["USL"].is_em is False
    assert by_id["CNL"].is_em is True
    # Non-EM: L=100,S=80 → H=80
    assert by_id["USL"].h_i == pytest.approx(80.0)
    assert by_id["USL"].u_i == pytest.approx(20.0)
    assert by_id["USS"].h_i == pytest.approx(80.0)
    assert by_id["USS"].u_i == pytest.approx(0.0)
    # China alone: fully unhedged
    assert by_id["CNL"].h_i == pytest.approx(0.0)
    assert by_id["CNL"].u_i == pytest.approx(50.0)


def test_two_pass_R_excludes_concentration():
    # Build a book where concentration is positive; R should equal sum of capped base+EM+liq
    names = []
    for i in range(8):
        names.append(_u(f"L{i}", "US", "USD", 10, 10, parent_country="US", adv90=1e9, m6_rH=0.19, m6_rU=0.25))
    for i in range(2):
        names.append(_u(f"S{i}", "US", "USD", -10, 10, parent_country="US", adv90=1e9, m6_rH=0.19, m6_rU=0.25))
    # One oversized name to drive position concentration
    names.append(_u("BIG", "US", "USD", 50, 10, parent_country="US", adv90=1e9, m6_rH=0.19, m6_rU=0.25, industrial="Energy"))
    res = apply_method_6_bnp2025(_portfolio(names))
    assert res.R is not None and res.R > 0
    # R must not include concentration: sum of min(v, base+em+liq) over basket
    r_check = 0.0
    for n in res.names:
        if not n.in_a1_basket or n.v_i is None:
            continue
        r_check += min(n.v_i, (n.m_base or 0) + (n.a_em or 0) + (n.a_liq or 0))
    assert res.R == pytest.approx(r_check)
    # Concentration may be > 0 and chosen
    assert res.A_conc is not None
    assert res.A_conc >= 0


def test_concentration_max_of_three():
    assert top5_conc_amount(0.0, 100.0, 10.0, 100.0) == 0.0
    # T <= 0.25R → 0
    assert top5_conc_amount(2.0, 100.0, 10.0, 100.0) == 0.0


def test_liq_tables_incremental():
    from rule_match.method_6_bnp2025.formulas import liq_addon, choose_liq_table

    rates = choose_liq_table(any_name_over_2pct=False, b5_over_15pct=False, is_em=False)
    assert rates == cfg.LIQ_TABLE_GENERAL
    rates_em = choose_liq_table(any_name_over_2pct=True, b5_over_15pct=False, is_em=True)
    assert rates_em == cfg.LIQ_TABLE_EM_REPLACEMENT
    # d=2.5 on general: only first bucket full W(2.5;1,2.5)=1.5 → 0.025*1.5 * v/d
    amt = liq_addon(100.0, 2.5, cfg.LIQ_TABLE_GENERAL)
    assert amt == pytest.approx(100.0 / 2.5 * 0.025 * 1.5)


def test_eligibility_fail_fully_margined_out_of_gmv():
    ok = _u("OK", "US", "USD", 10, 10, parent_country="US", m6_rH=0.19, m6_rU=0.25)
    bad = _u(
        "TSM",
        "TW",
        "USD",
        10,
        10,
        parent_country="Taiwan",
        channel="Swap",
        m6_financing_treatment="FULLY_MARGINED",
        m6_rH=0.19,
        m6_rU=0.25,
    )
    short = _u("S", "US", "USD", -10, 10, parent_country="US", m6_rH=0.19, m6_rU=0.25)
    res = apply_method_6_bnp2025(_portfolio([ok, bad, short]))
    by_id = {n.canonical_id: n for n in res.names}
    assert by_id["TSM"].in_a1_basket is False
    assert by_id["TSM"].eligibility_status == "FAIL"
    assert by_id["TSM"].fully_margined_im == pytest.approx(100.0)
    # GMV excludes TSM
    assert res.G == pytest.approx(200.0)
    assert res.M_fully_margined == pytest.approx(100.0)


def test_ir_maturity_default_and_bucket():
    assert cfg.ir_bucket_index(cfg.DEFAULT_INT_MATURITY_YEARS) == 1  # 0.5<T<=2
    assert cfg.ir_rate("B", 1.0) == pytest.approx(0.02)
    # FX leg with missing maturity uses default; IR > 0 for Tier B at 1y
    leg = _u(
        "FX1",
        "US",
        "HKD",
        100,
        1.0,
        parent_country="Hong Kong",
        FX_perUSD=7.8,
        m6_is_fx_cash_leg=1,
        # no m6_int_maturity
    )
    # Need some equity so engine runs cleanly
    eq = _u("E1", "US", "USD", 10, 10, parent_country="US")
    res = apply_method_6_bnp2025(_portfolio([eq, leg]))
    assert res.M_IR is not None
    # signed_base ≈ 100/7.8, rate 2% → positive IR component for HKD
    assert res.M_IR > 0
    assert any(r.currency == "HKD" for r in res.ir_rows)


def test_missing_fx_flags_row():
    bad = _u("HKX", "HK", "HKD", 10, 10, parent_country="Hong Kong", FX_perUSD=None)
    ok = _u("US1", "US", "USD", -10, 10, parent_country="US")
    res = apply_method_6_bnp2025(_portfolio([bad, ok]))
    by_id = {n.canonical_id: n for n in res.names}
    assert by_id["HKX"].status == "error"
    assert by_id["HKX"].in_a1_basket is False


def test_registry_lists_m6():
    from demo_page.methods_registry import METHOD_OPTIONS, METHOD_IMPLEMENTATIONS

    assert "M6_BNP_2025" in METHOD_OPTIONS
    assert "M6_BNP_2025" in METHOD_IMPLEMENTATIONS
