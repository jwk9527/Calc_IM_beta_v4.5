"""Step 3 · Compare USD exposure and USD IM totals (display-only FX_perUSD conversion)."""

from datetime import date

import pytest

from demo_page.compare_fx import (
    FX_CONFLICT,
    FX_INVALID,
    FX_MISSING,
    FX_OK,
    exposure_summary,
    resolve_currency_fx,
    usd_im_total,
)
from get_portfolio.metrics import metrics_for_currency_book
from get_portfolio.models import PortfolioResult, UnderlyingMetrics


def _u(cid, ccy, signed_mv, fx=None, status="ok"):
    return UnderlyingMetrics(
        canonical_id=cid,
        market={"USD": "US", "HKD": "HK", "CNY": "CN"}.get(ccy, ""),
        exchange="",
        exchange_region="",
        trading_currency=ccy,
        net_signed_shares=1.0 if signed_mv >= 0 else -1.0,
        abs_net_shares=1.0,
        used_as_of=date(2026, 12, 4),
        close=abs(signed_mv),
        signed_mv=signed_mv,
        adv20=None, adv60=None, adv90=None,
        adv20_error=None, adv60_error=None, adv90_error=None,
        vol20=None, vol60=None,
        vol_price_adjust=None, price_source=None, vol_source=None,
        shares_outstanding=None, shares_outstanding_as_of=None,
        shares_outstanding_source=None, shares_outstanding_is_historical=None,
        mkt_cap=None, mkt_cap_currency=None, mkt_cap_as_of=None,
        mkt_cap_source=None, mkt_cap_is_historical=None, lot_count=1,
        s_lq_days20=None, s_lq_days60=None, s_lq_days90=None,
        s_ownership=None,
        FX_perUSD=fx,
        status=status,
    )


def _book(us):
    ccys = sorted({u.trading_currency for u in us if u.status == "ok"})
    return PortfolioResult(
        requested_as_of=date(2026, 12, 4),
        lots=[],
        underlyings=list(us),
        by_currency={c: metrics_for_currency_book([u for u in us if u.trading_currency == c], c) for c in ccys},
        mixed_currency=len(ccys) > 1,
        currencies=ccys,
        parameters={},
    )


def test_usd_blank_fx_is_one_and_exposure_identity():
    p = _book([_u("A.US", "USD", 100.0), _u("B.US", "USD", -40.0)])
    fx = resolve_currency_fx(p)["USD"]
    assert fx.status == FX_OK and fx.rate == 1.0
    s = exposure_summary(p)
    assert s.usd_gmv == pytest.approx(140.0)
    assert s.usd_nmv == pytest.approx(60.0)
    assert s.excluded == []


def test_exposure_converts_by_currency_fx():
    p = _book([
        _u("A.US", "USD", 100.0),
        _u("C.HK", "HKD", 780.0, fx=7.8),
        _u("D.HK", "HKD", -390.0, fx=7.8),
        _u("E.SH", "CNY", 720.0, fx=7.2),
    ])
    s = exposure_summary(p)
    rows = {r.currency: r for r in s.rows}
    assert rows["HKD"].gmv == pytest.approx(1170.0)
    assert rows["HKD"].nmv == pytest.approx(390.0)
    assert rows["HKD"].gmv_usd == pytest.approx(150.0)
    assert rows["HKD"].nmv_usd == pytest.approx(50.0)
    assert s.usd_gmv == pytest.approx(100.0 + 150.0 + 100.0)
    assert s.usd_nmv == pytest.approx(100.0 + 50.0 + 100.0)


def test_missing_non_usd_fx_excluded_with_note():
    p = _book([_u("A.US", "USD", 100.0), _u("C.HK", "HKD", 780.0)])
    s = exposure_summary(p)
    assert resolve_currency_fx(p)["HKD"].status == FX_MISSING
    assert s.excluded == ["HKD"]
    assert s.usd_gmv == pytest.approx(100.0)
    assert any("HKD" in n and "missing" in n for n in s.notes)


def test_invalid_fx_excluded():
    p = _book([_u("C.HK", "HKD", 780.0, fx=-1.0)])
    assert resolve_currency_fx(p)["HKD"].status == FX_INVALID
    s = exposure_summary(p)
    assert s.usd_gmv is None
    assert s.excluded == ["HKD"]


def test_conflicting_fx_within_currency_not_converted():
    p = _book([
        _u("C.HK", "HKD", 780.0, fx=7.8),
        _u("D.HK", "HKD", 100.0, fx=7.9),
        _u("A.US", "USD", 50.0),
    ])
    fx = resolve_currency_fx(p)["HKD"]
    assert fx.status == FX_CONFLICT and fx.rate is None
    s = exposure_summary(p)
    assert "HKD" in s.excluded
    assert s.usd_gmv == pytest.approx(50.0)
    assert any("disagree" in n for n in s.notes)


def test_usd_row_with_non_one_fx_is_conflict():
    p = _book([_u("A.US", "USD", 100.0), _u("B.US", "USD", -10.0, fx=7.9)])
    assert resolve_currency_fx(p)["USD"].status == FX_CONFLICT


def test_blank_alongside_filled_non_usd_is_missing():
    p = _book([_u("C.HK", "HKD", 780.0, fx=7.8), _u("D.HK", "HKD", 100.0)])
    assert resolve_currency_fx(p)["HKD"].status == FX_MISSING


def test_usd_im_total_sums_converted_sleeves_and_skips_empty_sleeves():
    p = _book([
        _u("A.US", "USD", 100.0),
        _u("C.HK", "HKD", 780.0, fx=7.8),
        _u("E.SH", "CNY", 720.0),
    ])
    fx_map = resolve_currency_fx(p)
    figures = {
        "USD": (10.0, 100.0, 0.1),
        "HKD": (78.0, 780.0, 0.1),
        "CNY": (None, 0.0, None),  # e.g. M6 local sleeve: IM reported on base sleeve
    }
    t = usd_im_total("M2_CITI_19", figures, fx_map, ["USD", "HKD", "CNY"])
    assert t.usd_total == pytest.approx(20.0)
    assert t.excluded == []

    figures["CNY"] = (72.0, 720.0, 0.1)
    t2 = usd_im_total("M2_CITI_19", figures, fx_map, ["USD", "HKD", "CNY"])
    assert t2.usd_total == pytest.approx(20.0)
    assert t2.excluded == ["CNY"]
