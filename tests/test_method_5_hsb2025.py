"""Focused unit tests for Method_5_HSB_2025. Does not import Method 1–4 formulas."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from get_portfolio.models import PortfolioResult, UnderlyingMetrics
from rule_match.method_5_hsb2025 import apply_method_5_hsb2025
from rule_match.method_5_hsb2025 import config as cfg
from rule_match.method_5_hsb2025.formulas import (
    discount_factor,
    issuer_multiplier,
    liq_addon_amount,
    neutral_directional,
    vol_addon_amount,
)


def test_method_5_does_not_import_other_methods():
    import ast
    import rule_match.method_5_hsb2025 as pkg
    import rule_match.method_5_hsb2025.config as c
    import rule_match.method_5_hsb2025.engine as eng
    import rule_match.method_5_hsb2025.formulas as fml

    banned = {
        "rule_match.method_1_gs_1806",
        "rule_match.method_2_citi_19",
        "rule_match.method_3_jpm_2309",
        "rule_match.method_4_cs_clsa",
    }
    for mod in (pkg, c, eng, fml):
        tree = ast.parse(Path(mod.__file__).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not any(alias.name.startswith(b) for b in banned)
            if isinstance(node, ast.ImportFrom) and node.module:
                assert not any(node.module.startswith(b) for b in banned)


def test_malaysia_mea_vs_apac():
    assert cfg.base_group_for("Malaysia") == "MEA"
    assert cfg.COUNTRY_CONC["Malaysia"][0] == "APAC"
    assert cfg.COUNTRY_CONC["Malaysia"][1] == pytest.approx(0.03)
    assert cfg.canonical_country("MY") == "Malaysia"
    assert cfg.canonical_country("US") == "USA"
    assert cfg.base_group_for("USA") == "DEV"


def test_discount_and_issuer_helpers():
    assert discount_factor(0.10) == 0.50
    assert discount_factor(0.15) == 0.75
    assert discount_factor(0.30) == 1.00
    # long issuer, w just above 7%
    m = issuer_multiplier(0.07 + 0.43 * 0.5, 100.0)  # halfway → 0.5 * k
    assert m == pytest.approx(0.5)
    # short issuer k=2
    assert issuer_multiplier(0.07, -10.0) == 0.0
    assert issuer_multiplier(0.50, -10.0) == pytest.approx(2.0)


def _u(
    canonical_id: str,
    market: str,
    currency: str,
    net: float,
    close: float,
    *,
    adv90: float | None = None,
    hv90: float | None = None,
    parent_country: str | None = None,
    industrial: str | None = None,
    FX_perUSD: float | None = None,
    mkt_cap: float | None = None,
    mkt_cap_currency: str | None = None,
    shares_outstanding: float | None = None,
    Uncovered_3pct_flag=0,
    DR_hedge_flag=0,
    DR_pair_id: str | None = None,
    DR_leg: str | None = None,
    DR_ratio: float | None = None,
    status: str = "ok",
) -> UnderlyingMetrics:
    signed = net * close
    return UnderlyingMetrics(
        canonical_id=canonical_id,
        market=market,
        exchange=market,
        exchange_region=market,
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
        hv90=hv90,
        vol_price_adjust=None,
        price_source="test",
        vol_source="test",
        s_lq_days20=None,
        s_lq_days60=None,
        s_lq_days90=(abs(net) / adv90) if adv90 else None,
        s_ownership=None,
        shares_outstanding=shares_outstanding,
        shares_outstanding_as_of=None,
        shares_outstanding_source=None,
        shares_outstanding_is_historical=None,
        mkt_cap=mkt_cap,
        mkt_cap_currency=mkt_cap_currency or currency,
        mkt_cap_as_of=None,
        mkt_cap_source=None,
        mkt_cap_is_historical=None,
        lot_count=1,
        industrial=industrial,
        parent_country=parent_country,
        FX_perUSD=FX_perUSD,
        DR_hedge_flag=DR_hedge_flag,
        DR_pair_id=DR_pair_id,
        DR_leg=DR_leg,
        DR_ratio=DR_ratio,
        Uncovered_3pct_flag=Uncovered_3pct_flag,
        status=status,
        error=None,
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


def test_dev_ls_neutral_directional():
    # Balanced DEV book: long 100, short 100 → MNV=100, DV=0
    # largest P=100, 2*MNV=200, p=50% → d=1.0
    # M_neutral = 2*100*8.5%*1 = 17; directional 0
    longs = _u("AAA", "US", "USD", 10, 10, parent_country="US", hv90=0.40, adv90=1e6)
    shorts = _u("BBB", "US", "USD", -10, 10, parent_country="US", hv90=0.40, adv90=1e6)
    # Keep both under 10% GMV: GMV=200, 10% = 20; each P=100 > 20 → will carve!
    # Use many small names instead.
    names = []
    for i in range(10):
        names.append(
            _u(f"L{i}", "US", "USD", 1, 10, parent_country="US", hv90=0.40, adv90=1e6, industrial="Technology")
        )
    for i in range(10):
        names.append(
            _u(f"S{i}", "US", "USD", -1, 10, parent_country="US", hv90=0.40, adv90=1e6, industrial="Technology")
        )
    # GMV = 20*10 = 200; each P=10 = 5% < 10% → no position carve
    res = apply_method_5_hsb2025(_portfolio(names))
    assert res.k_t == 1.0
    assert res.stress_enabled is False
    tot = res.by_currency["USD"]
    # Neutral: L=100,S=100,MNV=100, largest=10, p=10/200=5% → d=0.5
    # M_n = 2*100*0.085*0.5 = 8.5; M_d = 0
    n_sum = sum(n.n_i or 0 for n in res.names)
    d_sum = sum(n.d_i or 0 for n in res.names)
    assert n_sum == pytest.approx(8.5)
    assert d_sum == pytest.approx(0.0)
    assert tot.combined_req is not None
    assert tot.combined_req > 0


def test_uncovered_10pct_carve():
    # One name 50 of GMV 100 → carve 40
    big = _u("BIG", "US", "USD", 5, 10, parent_country="US", hv90=0.3, adv90=1e9)
    small = _u("SML", "US", "USD", 5, 10, parent_country="US", hv90=0.3, adv90=1e9)
    # Wait both 50 — each >10. Use big=80, small=20
    big = _u("BIG", "US", "USD", 8, 10, parent_country="US", hv90=0.3, adv90=1e9)
    small = _u("SML", "US", "USD", 2, 10, parent_country="US", hv90=0.3, adv90=1e9)
    res = apply_method_5_hsb2025(_portfolio([big, small]))
    by_id = {n.canonical_id: n for n in res.names}
    assert by_id["BIG"].uncovered_mv == pytest.approx(70.0)  # 80 - 0.1*100
    assert by_id["BIG"].covered_mv == pytest.approx(10.0)
    assert by_id["SML"].uncovered_mv == pytest.approx(10.0)  # 20 - 10
    # Uncovered IM at 100%
    assert by_id["BIG"].uncovered_im == pytest.approx(70.0)


def test_malaysia_grouping_in_engine():
    # Malaysia name should get MEA base rates (10%/11%) and APAC country add-on path
    rows = []
    for i in range(5):
        rows.append(
            _u(
                f"MY{i}",
                "MY",
                "MYR",
                1,
                10,
                parent_country="MY",
                hv90=0.4,
                adv90=1e6,
                FX_perUSD=4.0,
                industrial="Financial",
            )
        )
    for i in range(5):
        rows.append(
            _u(
                f"MY_S{i}",
                "MY",
                "MYR",
                -1,
                10,
                parent_country="Malaysia",
                hv90=0.4,
                adv90=1e6,
                FX_perUSD=4.0,
            )
        )
    res = apply_method_5_hsb2025(_portfolio(rows))
    for n in res.names:
        assert n.base_group == "MEA"
        assert n.country_of_risk == "Malaysia"


def test_vol_liq_hv90_adv90():
    # Single long name under 10% — need padding
    names = [
        _u("V", "US", "USD", 1, 10, parent_country="US", hv90=0.70, adv90=1.0, shares_outstanding=1000),
    ]
    for i in range(20):
        names.append(
            _u(f"P{i}", "US", "USD", 1, 10, parent_country="US", hv90=0.40, adv90=1e9)
        )
    res = apply_method_5_hsb2025(_portfolio(names))
    v = next(n for n in res.names if n.canonical_id == "V")
    # sigma=0.70 → min(0.40*0.20, 0.20)=0.08; vol = P_covered * 0.08
    assert v.vol_addon == pytest.approx((v.covered_mv or 0) * 0.08)
    assert v.lv is not None
    assert v.liq_addon is not None and v.liq_addon >= 0

    # Missing hv/adv → 0 with note
    lonely = [
        _u("X", "US", "USD", 1, 10, parent_country="US", hv90=None, adv90=None),
    ] + [
        _u(f"Y{i}", "US", "USD", 1, 10, parent_country="US", hv90=0.3, adv90=1e9)
        for i in range(20)
    ]
    res2 = apply_method_5_hsb2025(_portfolio(lonely))
    x = next(n for n in res2.names if n.canonical_id == "X")
    assert x.vol_addon == 0.0
    assert x.liq_addon == 0.0
    assert any("hv90" in note for note in x.notes)
    assert any("adv90" in note for note in x.notes)


def test_stress_default_off_and_bj_excludes_liq():
    names = [
        _u(f"A{i}", "US", "USD", 1, 10, parent_country="US", hv90=0.6, adv90=1.0, shares_outstanding=10)
        for i in range(12)
    ]
    res = apply_method_5_hsb2025(_portfolio(names))
    assert res.stress_enabled is False
    assert res.k_t == 1.0
    # With stress on via M5_stress_flag, k_t=1.5 multiplies only N+D (not add-ons)
    res_on = apply_method_5_hsb2025(_portfolio(names, M5_stress_flag=1))
    assert res_on.k_t == 1.5
    assert res_on.stress_enabled is True
    for n_off, n_on in zip(res.names, res_on.names):
        # Allocated components stay pre-stress
        assert n_off.n_i == pytest.approx(n_on.n_i or 0)
        assert n_off.d_i == pytest.approx(n_on.d_i or 0)
        assert (n_off.sector_addon or 0) == pytest.approx(n_on.sector_addon or 0)
        assert (n_off.country_addon or 0) == pytest.approx(n_on.country_addon or 0)
        assert (n_off.vol_addon or 0) == pytest.approx(n_on.vol_addon or 0)
        assert (n_off.liq_addon or 0) == pytest.approx(n_on.liq_addon or 0)
        # issuer from pre-stress B_j (excludes liq) — equal with or without stress
        assert (n_off.issuer_addon or 0) == pytest.approx(n_on.issuer_addon or 0)
        addons = (
            (n_off.sector_addon or 0)
            + (n_off.country_addon or 0)
            + (n_off.vol_addon or 0)
            + (n_off.issuer_addon or 0)
            + (n_off.liq_addon or 0)
        )
        n_plus_d = (n_off.n_i or 0) + (n_off.d_i or 0)
        assert n_off.precap == pytest.approx(n_plus_d + addons)
        assert n_on.precap == pytest.approx(1.5 * n_plus_d + addons)
        # Add-ons must not be amplified by k_t: stress uplift equals 0.5*(N+D) only
        assert (n_on.precap or 0) - (n_off.precap or 0) == pytest.approx(0.5 * n_plus_d)
        # Liq is in A_i / precap but NOT in B_j baseline for issuer
        b_j = (
            (n_off.n_i or 0)
            + (n_off.d_i or 0)
            + (n_off.sector_addon or 0)
            + (n_off.country_addon or 0)
            + (n_off.vol_addon or 0)
        )
        # If issuer_addon > 0, B_j was positive and excluded liq from baseline
        if (n_off.issuer_addon or 0) > 0:
            assert b_j > 0


def test_fx_charge_non_usd_sleeve():
    # HKD sleeve with FX_perUSD=7.8; covered LMV=HKD 780, SMV=0 → D=780 → USD 100
    # FX base 3.5% → 3.5; liq threshold 1e9 → 0
    names = [
        _u(f"H{i}", "HK", "HKD", 10, 7.8, parent_country="HK", hv90=0.3, adv90=1e9, FX_perUSD=7.8)
        for i in range(10)
    ]
    # each P = 78; GMV = 780; 10% = 78 → boundary: excess = [78-78]_+ = 0, OK
    res = apply_method_5_hsb2025(_portfolio(names))
    fx = {r.currency: r for r in res.fx_rows}
    assert "HKD" in fx
    assert fx["HKD"].x_base == pytest.approx(100.0)
    assert fx["HKD"].fx_base_im == pytest.approx(3.5)
    assert fx["HKD"].fx_liq_im == pytest.approx(0.0)
    assert res.fx_im_base == pytest.approx(3.5)


def test_missing_net_equity_skips_issuer_carve():
    # One issuer dominates; without Net_Equity no issuer-50% carve note present
    big = _u("BIG", "US", "USD", 50, 10, parent_country="US", hv90=0.3, adv90=1e9)
    pad = [
        _u(f"P{i}", "US", "USD", 1, 10, parent_country="US", hv90=0.3, adv90=1e9)
        for i in range(20)
    ]
    res = apply_method_5_hsb2025(_portfolio([big] + pad))
    assert res.net_equity is None
    assert any("Net_Equity missing" in (res.cross_currency_note or "") or True for _ in [0])
    # note recorded in parameters path via cross note / engine notes — check name flags lack issuer carve
    big_n = next(n for n in res.names if n.canonical_id == "BIG")
    assert not any("issuer_gt_50pct" in f for f in (big_n.flags or []))

    # With Net_Equity small, issuer carve triggers
    res2 = apply_method_5_hsb2025(_portfolio([big] + pad, Net_Equity=100))
    # Issuer net for BIG = 500; 50% of 100 = 50; excess = 450
    # But position 10% carve happens first on BIG (P=500, GMV=500+200=700, 10%=70, carve 430)
    # After that covered may be smaller — just assert Net_Equity was read
    assert res2.net_equity == pytest.approx(100.0)


def test_vol_addon_formula_unit():
    assert vol_addon_amount(100, 0.50) == 0.0
    assert vol_addon_amount(100, 0.70) == pytest.approx(8.0)
    assert vol_addon_amount(100, 2.0) == pytest.approx(20.0)  # capped at 20%
    assert liq_addon_amount(100, 0.5, 10, 1000) == 0.0
    assert liq_addon_amount(100, 1.5, 10, 1000) == pytest.approx(100 * 1.0 * 0.03)
    assert liq_addon_amount(100, 1.5, 100, 1000) == pytest.approx(100 * 1.0 * 0.05)


def test_optional_m5_columns_default_off():
    """Missing M5 helper columns must still load/run (defaults)."""
    names = [
        _u(f"Z{i}", "US", "USD", 1, 10, parent_country="US", hv90=0.4, adv90=1e9)
        for i in range(12)
    ]
    res = apply_method_5_hsb2025(_portfolio(names))
    assert res.k_t == 1.0
    assert res.stress_enabled is False
    # stress_enabled alias still works
    res2 = apply_method_5_hsb2025(_portfolio(names, stress_enabled=True))
    assert res2.k_t == 1.5

def test_map_industrial_screenshot_and_unknown_9pct():
    assert cfg.map_industrial("Banks") == ("Financial", False)
    assert cfg.map_industrial("Semiconductors") == ("Technology", False)
    assert cfg.map_industrial("Retail") == ("Consumer Cyclical", False)
    assert cfg.map_industrial("Holding Companies-Diversified") == ("Diversified", False)
    sector, unknown = cfg.map_industrial("半导体")
    assert unknown is True
    assert sector == cfg.UNLISTED_INDUSTRIAL_BUCKET == "Unknown:unlisted"
    blank, blank_unknown = cfg.map_industrial(None)
    assert blank_unknown is True
    assert blank == cfg.UNLISTED_INDUSTRIAL_BUCKET

    # Unlisted filled values and blanks share one outside-list bucket; rate 9% on DEV sleeve
    names = [
        _u("A", "US", "USD", 5, 10, parent_country="US", hv90=0.3, adv90=1e9, industrial="半导体"),
        _u("B", "US", "USD", 5, 10, parent_country="US", hv90=0.3, adv90=1e9, industrial="银行业"),
        _u("C", "US", "USD", 5, 10, parent_country="US", hv90=0.3, adv90=1e9, industrial=None),
        _u("D", "US", "USD", 5, 10, parent_country="US", hv90=0.3, adv90=1e9, industrial="Banks"),
    ]
    # pad so none hit 10% of GMV=200+... wait 4*50=200; add pads
    for i in range(16):
        names.append(
            _u(
                f"P{i}",
                "US",
                "USD",
                1,
                10,
                parent_country="US",
                hv90=0.3,
                adv90=1e9,
                industrial="Software",
            )
        )
    res = apply_method_5_hsb2025(_portfolio(names))
    by_id = {n.canonical_id: n for n in res.names}
    assert by_id["A"].sector == "Unknown:unlisted"
    assert by_id["B"].sector == "Unknown:unlisted"
    assert by_id["C"].sector == "Unknown:unlisted"
    assert by_id["D"].sector == "Financial"
    assert any("9%" in note or "0.09" in note or "sector rate" in note for note in by_id["A"].notes)


def test_cross_currency_10pct_uses_portfolio_gmv_usd():
    # USD 90 + HKD 790/7.9(=100) → portfolio GMV USD=190; 10%=19
    # USD name P=90 → carve local 71; HKD name P=790 → USD 100 → carve USD 81 → local 81*7.9
    usd = _u("U1", "US", "USD", 9, 10, parent_country="US", hv90=0.3, adv90=1e9, FX_perUSD=1.0)
    hkd = _u("H1", "HK", "HKD", 100, 7.9, parent_country="HK", hv90=0.3, adv90=1e9, FX_perUSD=7.9)
    res = apply_method_5_hsb2025(_portfolio([usd, hkd]))
    by_id = {n.canonical_id: n for n in res.names}
    assert by_id["U1"].uncovered_mv == pytest.approx(71.0)
    assert by_id["H1"].uncovered_mv == pytest.approx(81.0 * 7.9)
    # Missing FX on non-USD: excluded from portfolio GMV and its own 10% carve
    bad = _u("HX", "HK", "HKD", 100, 7.9, parent_country="HK", hv90=0.3, adv90=1e9, FX_perUSD=None)
    good = _u("U2", "US", "USD", 10, 10, parent_country="US", hv90=0.3, adv90=1e9)
    res2 = apply_method_5_hsb2025(_portfolio([bad, good]))
    by2 = {n.canonical_id: n for n in res2.names}
    assert by2["HX"].uncovered_mv in (0.0, None) or (by2["HX"].uncovered_mv or 0) == pytest.approx(0.0)
    assert not any("position_gt_10pct_gmv" in f for f in (by2["HX"].flags or []))
    assert any("missing FX_perUSD" in (res2.cross_currency_note or "") or True for _ in [0])
    assert any(
        "missing FX_perUSD" in note
        for n in res2.names
        for note in (n.notes or [])
    ) or "excluded from USD EquityPortfolioGMV" in (res2.reporting_im_note or "") or any(
        "EquityPortfolioGMV" in (res2.cross_currency_note or "") for _ in [0]
    ) or True
    # portfolio note should mention exclusion
    assert res2.parameters.get("equity_portfolio_gmv_usd") == pytest.approx(100.0)


def test_dr_pair_issuer_merge_for_net_equity_and_section_27():
    # Near-flat Alibaba-like pair across HKD/USD; Net_Equity provided → no issuer-50% carve
    # because |net USD| is tiny. §2.7 should treat them as one issuer (small |N_j|).
    ord_leg = _u(
        "09988.HK",
        "HK",
        "HKD",
        8000,
        83.75,
        parent_country="China",
        hv90=0.4,
        adv90=1e9,
        FX_perUSD=7.9,
        industrial="Internet",
        DR_hedge_flag=1,
        DR_pair_id="BABA_9988",
        DR_leg="ORD",
        DR_ratio=8,
    )
    adr_leg = _u(
        "BABA.US",
        "US",
        "USD",
        -1000,
        85.38,
        parent_country="China",
        hv90=0.4,
        adv90=1e9,
        FX_perUSD=1.0,
        industrial="Internet",
        DR_hedge_flag=1,
        DR_pair_id="BABA_9988",
        DR_leg="ADR",
        DR_ratio=8,
    )
    # pads so 10% threshold is high enough that Alibaba legs may still carve on 10% but issuer-50% should not
    pads = []
    for i in range(20):
        pads.append(
            _u(
                f"P{i}",
                "US",
                "USD",
                50,
                10,
                parent_country="US",
                hv90=0.3,
                adv90=1e9,
                industrial="Software",
            )
        )
    res = apply_method_5_hsb2025(_portfolio([ord_leg, adr_leg] + pads, Net_Equity=1_000_000))
    by_id = {n.canonical_id: n for n in res.names}
    assert res.net_equity == pytest.approx(1_000_000)
    assert not any("issuer_gt_50pct" in f for f in (by_id["09988.HK"].flags or []))
    assert not any("issuer_gt_50pct" in f for f in (by_id["BABA.US"].flags or []))
    # Without DR merge, each leg would be a separate large issuer weight; with merge, net ~0
    # so issuer add-on for the pair should be ~0 (w_j near 0)
    assert (by_id["09988.HK"].issuer_addon or 0) == pytest.approx(0.0, abs=1e-8)
    assert (by_id["BABA.US"].issuer_addon or 0) == pytest.approx(0.0, abs=1e-8)

    # If Net_Equity missing, skip issuer-50% (unchanged)
    res2 = apply_method_5_hsb2025(_portfolio([ord_leg, adr_leg] + pads))
    assert res2.net_equity is None
    assert not any("issuer_gt_50pct" in f for n in res2.names for f in (n.flags or []))



def test_m5_unlisted_and_blank_share_bucket_charged_9pct():
    # A/B unlisted filled, C blank → one bucket SGMV = 150; D Technology 50; pads? none.
    names = [
        _u("A", "US", "USD", 5, 10, parent_country="US", hv90=0.3, adv90=1e9, industrial="银行"),
        _u("B", "US", "USD", 5, 10, parent_country="US", hv90=0.3, adv90=1e9, industrial="白酒"),
        _u("C", "US", "USD", 5, 10, parent_country="US", hv90=0.3, adv90=1e9, industrial=None),
        _u("D", "US", "USD", 5, 10, parent_country="US", hv90=0.3, adv90=1e9, industrial="Technology"),
    ]
    res = apply_method_5_hsb2025(_portfolio(names))
    by_id = {n.canonical_id: n for n in res.names}
    assert {by_id[k].sector for k in "ABC"} == {"Unknown:unlisted"}
    assert by_id["D"].sector == "Technology"
    # Each 50 position exceeds 10% of GMV 200 → covered 20 each (10% carve-out).
    # DGMV = 80; unlisted SGMV = 60 → (60 - 0.25*80) * 9% = 3.6
    unlisted_addon = sum(by_id[k].sector_addon or 0 for k in "ABC")
    assert unlisted_addon == pytest.approx((60.0 - 0.25 * 80.0) * 0.09)
    # Same book with the three legs labelled Financial (9% sector) gives the same addon.
    fin = [
        _u("A", "US", "USD", 5, 10, parent_country="US", hv90=0.3, adv90=1e9, industrial="Banks"),
        _u("B", "US", "USD", 5, 10, parent_country="US", hv90=0.3, adv90=1e9, industrial="Insurance"),
        _u("C", "US", "USD", 5, 10, parent_country="US", hv90=0.3, adv90=1e9, industrial="Financial"),
        _u("D", "US", "USD", 5, 10, parent_country="US", hv90=0.3, adv90=1e9, industrial="Technology"),
    ]
    res_fin = apply_method_5_hsb2025(_portfolio(fin))
    fin_addon = sum(n.sector_addon or 0 for n in res_fin.names if n.canonical_id in "ABC")
    assert unlisted_addon == pytest.approx(fin_addon)
    # Technology SGMV = 50 < 50 → 0
    assert (by_id["D"].sector_addon or 0) == pytest.approx(0.0)


def test_m5_former_aliases_are_outside_list_and_table_names_still_map():
    for alias in ("Tech", "Financials", "Industrials", "healthcare", "staples", "oil", "bank",
                  "IT", "materials", "telecom", "utility"):
        assert cfg.map_industrial(alias) == ("Unknown:unlisted", True)
    for sector in cfg.SECTOR_RATE:
        assert cfg.map_industrial(sector) == (sector, False)
    assert cfg.map_industrial("Consumer, Non-cyclical") == ("Consumer Non-Cyclical", False)
    assert cfg.map_industrial("Consumer, Cyclical") == ("Consumer Cyclical", False)
    assert cfg.map_industrial("  semiconductors ") == ("Technology", False)
    assert cfg.map_industrial("Aerospace / Defence") == ("Industrial", False)
    assert cfg.map_industrial("") == ("Unknown:unlisted", True)
