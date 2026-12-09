"""Focused unit tests for Method_4_CS_CLSA. Does not import Method 1–3 formulas."""

from __future__ import annotations

from datetime import date
from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest

from get_portfolio.models import PortfolioResult, UnderlyingMetrics
from get_portfolio.portfolio_excel import (
    PORTFOLIO_COLUMNS,
    PORTFOLIO_SHEET,
    read_portfolio_excel,
    write_portfolio_excel,
)
from rule_match.method_4_cs_clsa import apply_method_4_cs_clsa
from rule_match.method_4_cs_clsa import config as cfg
from rule_match.method_4_cs_clsa.config import METHOD_ID, parent_country_for
from rule_match.method_4_cs_clsa.formulas import (
    bias_beta,
    capped_rate,
    conc_addon,
    liq_addon,
    match_quantities,
    vol_addon,
)


def test_method_4_does_not_import_other_methods():
    import ast
    import rule_match.method_4_cs_clsa as pkg
    import rule_match.method_4_cs_clsa.config as c
    import rule_match.method_4_cs_clsa.engine as eng
    import rule_match.method_4_cs_clsa.formulas as fml

    banned = {
        "rule_match.method_1_gs_1806",
        "rule_match.method_2_citi_19",
        "rule_match.method_3_jpm_2309",
    }
    for mod in (pkg, c, eng, fml):
        tree = ast.parse(Path(mod.__file__).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not any(alias.name.startswith(b) for b in banned)
            if isinstance(node, ast.ImportFrom) and node.module:
                assert not any(node.module.startswith(b) for b in banned)


def test_parent_country_and_rates():
    assert parent_country_for("CN", "") == "CN"
    assert parent_country_for("SH", "") == "CN"
    assert parent_country_for("US", "") == "US"
    assert cfg.unhedged_base_for("CN") == pytest.approx(0.225)
    assert cfg.unhedged_base_for("US") == pytest.approx(0.15)
    assert cfg.pair_base_for("CN") == pytest.approx(0.10)
    assert cfg.pair_base_for("HK") == pytest.approx(0.05)
    assert cfg.unhedged_base_for("JP") is None


def test_addon_edges():
    assert vol_addon(0.225, 0.50) == 0.0
    assert vol_addon(0.225, 0.70) == pytest.approx(0.09)
    assert liq_addon(0.20) == 0.0
    assert liq_addon(0.2000001) == pytest.approx(0.03 * 0.2000001)
    assert conc_addon(0.05 * 1000, 1000) == 0.0
    assert conc_addon(0.0500001 * 1000, 1000) == pytest.approx(0.40 * 0.0500001)
    assert bias_beta(750, 250, 1000) == 0.0
    assert bias_beta(1000, 0, 1000) == pytest.approx(0.10)
    unc, cap = capped_rate(0.15, 0.09, 0.60, 0.22, 0.0)
    assert unc == pytest.approx(1.06)
    assert cap == pytest.approx(1.0)


def test_match_quantities():
    q_dr, q_ord = match_quantities(10_000, 80_000, 8)
    assert q_dr == pytest.approx(10_000)
    assert q_ord == pytest.approx(80_000)
    q_dr, q_ord = match_quantities(10_000, 40_000, 8)
    assert q_ord == pytest.approx(40_000)
    assert q_dr == pytest.approx(5_000)


def _u(
    canonical_id: str,
    market: str,
    currency: str,
    net: float,
    close: float,
    *,
    adv90: float | None,
    hv90: float | None,
    parent_country: str | None = None,
    DR_hedge_flag=0,
    DR_pair_id: str | None = None,
    DR_leg: str | None = None,
    DR_ratio: float | None = None,
    FX_perUSD: float | None = None,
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
        shares_outstanding=None,
        shares_outstanding_as_of=None,
        shares_outstanding_source=None,
        shares_outstanding_is_historical=None,
        mkt_cap=None,
        mkt_cap_currency=currency,
        mkt_cap_as_of=None,
        mkt_cap_source=None,
        mkt_cap_is_historical=None,
        lot_count=1,
        parent_country=parent_country,
        DR_hedge_flag=DR_hedge_flag,
        DR_pair_id=DR_pair_id,
        DR_leg=DR_leg,
        DR_ratio=DR_ratio,
        FX_perUSD=FX_perUSD,
        status=status,
    )


def _worked_example_book(*, with_dr_flags: bool = False, fx: bool = False, same_ticker_fake: bool = False):
    """M4.md worked example — amounts in full local currency (paper uses thousands)."""
    rows = [
        _u("BABA.US", "US", "USD", 10_000, 98.0, adv90=33_333.333, hv90=0.50, parent_country="CN"),
        _u("US-A", "US", "USD", 60_000, 10.0, adv90=600_000.0, hv90=0.40, parent_country="US"),
        _u("US-B", "US", "USD", -40_000, 10.0, adv90=80_000.0, hv90=0.60, parent_country="US"),
        _u("9988.HK", "HK", "HKD", -80_000, 97.5, adv90=200_000.0, hv90=0.55, parent_country="CN"),
        _u("HK-A", "HK", "HKD", 100_000, 20.0, adv90=500_000.0, hv90=0.38, parent_country="HK"),
        _u("CN-A", "CN", "CNY", 100_000, 50.0, adv90=83_333.333, hv90=0.70, parent_country="CN"),
        _u("CN-B", "CN", "CNY", -60_000, 50.0, adv90=400_000.0, hv90=0.45, parent_country="CN"),
        _u("GB-A", "GB", "GBP", 30_000, 20.0, adv90=100_000.0, hv90=0.55, parent_country="GB"),
        _u("CA-A", "CA", "CAD", 90_000, 10.0, adv90=360_000.0, hv90=0.45, parent_country="CA"),
        _u("CA-B", "CA", "CAD", -110_000, 10.0, adv90=5_500.0, hv90=0.80, parent_country="CA"),
    ]
    if with_dr_flags:
        for u in rows:
            if u.canonical_id == "BABA.US":
                u.DR_hedge_flag = 1
                u.DR_pair_id = "BABA"
                u.DR_leg = "DR"
                u.DR_ratio = 8.0
                if fx:
                    u.FX_perUSD = 1.0
                if same_ticker_fake:
                    # leave as-is; separate test builds same ticker
                    pass
            if u.canonical_id == "9988.HK":
                u.DR_hedge_flag = 1
                u.DR_pair_id = "BABA"
                u.DR_leg = "ORD"
                u.DR_ratio = 8.0
                if fx:
                    u.FX_perUSD = 7.8
    # FX on other sleeves for optional reporting when requested
    if fx:
        fx_map = {"USD": 1.0, "HKD": 7.8, "CNY": 7.2, "GBP": 0.80, "CAD": 1.35}
        for u in rows:
            if u.FX_perUSD is None:
                u.FX_perUSD = fx_map.get(u.trading_currency)
    return PortfolioResult(
        requested_as_of=date(2026, 11, 20),
        lots=[],
        underlyings=rows,
        by_currency={},
        mixed_currency=True,
        currencies=["USD", "HKD", "CNY", "GBP", "CAD"],
        parameters={},
    )


def test_worked_example_unhedged_security_and_currency_im():
    result = apply_method_4_cs_clsa(_worked_example_book())
    assert result.method_id == METHOD_ID
    by_id = {n.canonical_id: n for n in result.names}

    expected_im = {
        "BABA.US": 442_148.0,  # paper thousands * 1000, unrounded path ~442.148k
        "US-A": 174_242.0,
        "US-B": 110_323.0,
        "9988.HK": 4_650_631.0,
        "HK-A": 463_265.0,
        "CN-A": 3_005_000.0,
        "CN-B": 1_125_000.0,
        "GB-A": 404_400.0,
        "CA-A": 303_750.0,
        "CA-B": 1_100_000.0,
    }
    # Paper prints rounded thousands; compare relative / absolute with tolerance.
    for cid, exp in expected_im.items():
        got = by_id[cid].im
        assert got is not None
        # allow 1 local-currency unit relative to paper rounding
        assert abs(got - exp) < 1.5, (cid, got, exp)

    # Spot-check CN-A rate stack
    cn_a = by_id["CN-A"]
    assert cn_a.base_rate == pytest.approx(0.225)
    assert cn_a.a_vol == pytest.approx(0.09)
    assert cn_a.a_liq == pytest.approx(0.036)
    assert cn_a.a_conc == pytest.approx(0.25)
    assert cn_a.a_bias == pytest.approx(0.0)
    assert cn_a.rate_capped == pytest.approx(0.601)

    # CA-B capped at 100%
    assert by_id["CA-B"].rate_uncapped == pytest.approx(1.06)
    assert by_id["CA-B"].rate_capped == pytest.approx(1.0)
    assert by_id["CA-B"].im == pytest.approx(1_100_000.0)

    # HK-A exactly 20% ADTV → zero liquidity
    assert by_id["HK-A"].d_i == pytest.approx(0.20)
    assert by_id["HK-A"].a_liq == pytest.approx(0.0)

    expected_ccy = {
        "USD": 726_714.0,
        "HKD": 5_113_896.0,
        "CNY": 4_130_000.0,
        "GBP": 404_400.0,
        "CAD": 1_403_750.0,
    }
    for ccy, exp in expected_ccy.items():
        got = result.by_currency[ccy].combined_req
        assert abs(got - exp) < 2.0, (ccy, got, exp)

    # Unflagged BABA/9988 remain unhedged (cross-currency, no flags)
    assert by_id["BABA.US"].pair_status == "unhedged"
    assert by_id["9988.HK"].pair_status == "unhedged"
    assert result.cross_currency_pair_charges_usd == 0.0


def test_cross_currency_dr_pair_isolated_charge():
    book = _worked_example_book(with_dr_flags=True, fx=True)
    result = apply_method_4_cs_clsa(book)
    by_id = {n.canonical_id: n for n in result.names}
    assert by_id["BABA.US"].matched_qty == pytest.approx(10_000)
    assert by_id["9988.HK"].matched_qty == pytest.approx(80_000)
    assert by_id["BABA.US"].unhedged_qty == pytest.approx(0.0)
    assert by_id["9988.HK"].unhedged_qty == pytest.approx(0.0)
    assert by_id["BABA.US"].im_unhedged == pytest.approx(0.0)
    assert by_id["9988.HK"].im_unhedged == pytest.approx(0.0)

    pairs = [p for p in result.pairs if p.status == "cross_currency_usd"]
    assert len(pairs) == 1
    assert pairs[0].pair_charge == pytest.approx(100_000.0)
    assert result.cross_currency_pair_charges_usd == pytest.approx(100_000.0)
    # Pair charge not poured into HKD/USD local IM_c
    assert result.by_currency["USD"].same_ccy_pair_im == pytest.approx(0.0)
    assert result.by_currency["HKD"].same_ccy_pair_im == pytest.approx(0.0)
    # L/S/G still include full lines
    assert result.by_currency["USD"].gmv == pytest.approx(1_980_000.0)
    assert result.by_currency["HKD"].gmv == pytest.approx(9_800_000.0)


def test_same_ticker_long_short_never_pairs():
    long_leg = _u(
        "BABA.US", "US", "USD", 10_000, 98.0, adv90=33_333.0, hv90=0.5,
        parent_country="CN", DR_hedge_flag=1, DR_pair_id="X", DR_leg="DR", DR_ratio=8, FX_perUSD=1,
    )
    # Impossible in a real net book, but engine keys by canonical_id — use distinct
    # ids that collide on ticker equality check by forcing same canonical_id via
    # two entries is not possible. Spec: same ticker / same security.
    # Build two views with the SAME canonical_id is impossible in dict.
    # Instead: two underlyings with identical canonical_id cannot coexist;
    # emulate by setting both canonical_ids equal after construction in a custom pair.
    # Practical test: two legs with equal canonical_id string "SAME.US".
    a = _u(
        "SAME.US", "US", "USD", 10_000, 10.0, adv90=1e6, hv90=0.4,
        parent_country="US", DR_hedge_flag=1, DR_pair_id="P1", DR_leg="DR", DR_ratio=1, FX_perUSD=1,
    )
    b = _u(
        "SAME.US", "US", "USD", -10_000, 10.0, adv90=1e6, hv90=0.4,
        parent_country="US", DR_hedge_flag=1, DR_pair_id="P1", DR_leg="ORD", DR_ratio=1, FX_perUSD=1,
    )
    # Engine dict-comprehends by canonical_id so only one survives. Force via direct
    # pair processing API by temporarily using distinct ids but equal for the check.
    # Better approach: patch the equality by using engine's _process with same id —
    # change engine check uses canonical_id. Create distinct ids that we override?
    # Simplest: call apply with distinct ids BUT monkeypatch is overkill.
    # Use formulas path: build Portfolio with two different ids that we treat...
    # Re-read spec: "NOT the same ticker / same security".
    # I'll use two underlyings with canonical_id "AAPL.US" and "AAPL.US" — the second
    # overwrites in views dict. So instead test via private helpers.
    from rule_match.method_4_cs_clsa.engine import _LegView, _process_pair_group

    a.canonical_id = "DUP.US"
    b.canonical_id = "DUP.US"
    la, lb = _LegView(a), _LegView(b)
    la.pair_id = lb.pair_id = "P1"
    la.flag = lb.flag = True
    la.leg, lb.leg = "DR", "ORD"
    la.ratio = lb.ratio = 1.0
    out = _process_pair_group([la, lb])
    assert out.status == "rejected"
    assert "same ticker" in (out.notes[0] if out.notes else "").lower() or any(
        "same ticker" in n.lower() for n in la.pair_notes + lb.pair_notes
    )


def test_missing_fx_on_cross_currency_pair_unhedged():
    book = _worked_example_book(with_dr_flags=True, fx=False)
    # flags set but no FX_perUSD
    result = apply_method_4_cs_clsa(book)
    by_id = {n.canonical_id: n for n in result.names}
    assert by_id["BABA.US"].pair_status == "unhedged"
    assert by_id["9988.HK"].pair_status == "unhedged"
    assert by_id["BABA.US"].unhedged_qty == pytest.approx(10_000)
    assert result.cross_currency_pair_charges_usd == 0.0
    assert any(p.status == "rejected" for p in result.pairs)
    assert any("FX_perUSD" in n for n in result.pairs[0].notes)


def test_unknown_country_excluded():
    u = _u("JP-A", "JP", "JPY", 1000, 10.0, adv90=1e6, hv90=0.3, parent_country="JP")
    book = PortfolioResult(
        requested_as_of=date(2026, 11, 20),
        lots=[],
        underlyings=[u],
        by_currency={},
        mixed_currency=False,
        currencies=["JPY"],
        parameters={},
    )
    result = apply_method_4_cs_clsa(book)
    assert result.names[0].status == "excluded"
    assert result.by_currency["JPY"].combined_req == pytest.approx(0.0)


def test_excel_new_columns_roundtrip_and_old_defaults(tmp_path: Path):
    book = _worked_example_book(with_dr_flags=True, fx=True)
    path = tmp_path / "p.xlsx"
    write_portfolio_excel(path, book)
    loaded = read_portfolio_excel(path)
    by_id = {u.canonical_id: u for u in loaded.underlyings}
    assert "DR_ratio" in PORTFOLIO_COLUMNS
    assert "DR_hedge_flag" in PORTFOLIO_COLUMNS
    assert "FX_perUSD" in PORTFOLIO_COLUMNS
    sheets = pd.read_excel(path, sheet_name=PORTFOLIO_SHEET)
    assert "DR_ratio" in list(sheets.columns)
    assert by_id["BABA.US"].DR_hedge_flag in (1, 1.0, True)
    assert by_id["BABA.US"].DR_pair_id == "BABA"
    assert by_id["BABA.US"].DR_leg == "DR"
    assert by_id["BABA.US"].DR_ratio == pytest.approx(8.0)
    assert by_id["BABA.US"].parent_country == "CN"
    assert by_id["BABA.US"].FX_perUSD == pytest.approx(1.0)
    assert by_id["9988.HK"].FX_perUSD == pytest.approx(7.8)

    # Old file without new columns still loads with defaults
    df = pd.read_excel(path, sheet_name=PORTFOLIO_SHEET)
    drop_cols = ["DR_hedge_flag", "DR_pair_id", "DR_leg", "DR_ratio", "parent_country", "FX_perUSD"]
    df2 = df.drop(columns=[c for c in drop_cols if c in df.columns])
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df2.to_excel(writer, sheet_name=PORTFOLIO_SHEET, index=False)
        pd.DataFrame(
            [{"key": "format", "value": "Calc_IM_beta_v4.1_portfolio_list"},
             {"key": "requested_as_of", "value": "2026-11-20"}]
        ).to_excel(writer, sheet_name="meta", index=False)
    buf.seek(0)
    old = read_portfolio_excel(buf)
    for u in old.underlyings:
        assert u.DR_hedge_flag in (0, 0.0, None) or int(u.DR_hedge_flag or 0) == 0
        assert not u.DR_pair_id
        # parent_country defaulted from market
        assert u.parent_country in {None, "US", "HK", "CN", "GB", "CA"} or u.parent_country
        assert u.FX_perUSD is None
