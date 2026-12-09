"""Apply Method_4_CS_CLSA to a step-1 PortfolioResult. Does not re-fetch market data.

This module must not import method_1 / method_2 / method_3.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any, Iterable

from get_portfolio.models import PortfolioResult, UnderlyingMetrics
from rule_match.method_4_cs_clsa import config as cfg
from rule_match.method_4_cs_clsa.config import (
    CURRENCY_ORDER,
    METHOD_ID,
    parameters_used,
)
from rule_match.method_4_cs_clsa.formulas import (
    bias_addon_for_side,
    bias_beta,
    capped_rate,
    conc_addon,
    hv_as_decimal,
    liq_addon,
    liquidity_days,
    match_quantities,
    normalize_leg,
    parse_fx_per_usd,
    parse_ratio,
    pos,
    to_usd,
    truthy_flag,
    vol_addon,
)
from rule_match.method_4_cs_clsa.models import (
    M4CurrencyTotal,
    M4NameResult,
    M4PairResult,
    M4Result,
)


def residual_side(net_signed_shares: float) -> str:
    if net_signed_shares > 0:
        return "long"
    if net_signed_shares < 0:
        return "short"
    return "flat"


def _currency_sort_key(ccy: str) -> tuple[int, str]:
    if ccy in CURRENCY_ORDER:
        return (CURRENCY_ORDER.index(ccy), ccy)
    return (len(CURRENCY_ORDER), ccy or "")


def present_currencies(currencies: Iterable[str]) -> list[str]:
    seen = {c for c in currencies if c}
    ordered = [c for c in CURRENCY_ORDER if c in seen]
    rest = sorted(seen - set(CURRENCY_ORDER))
    return ordered + rest


def _attr(u: UnderlyingMetrics, name: str, default: Any = None) -> Any:
    return getattr(u, name, default)


def resolve_parent_country(u: UnderlyingMetrics) -> str | None:
    raw = _attr(u, "parent_country", None)
    if raw is not None and str(raw).strip() != "":
        text = str(raw).strip().upper()
        if text in {"NAN", "NONE", "NULL"}:
            return cfg.parent_country_for(u.market, u.exchange_region)
        # Accept aliases
        mapped = cfg.parent_country_for(text, "")
        return mapped or text
    return cfg.parent_country_for(u.market, u.exchange_region)


def _book_ls_g(rows: list[UnderlyingMetrics]) -> tuple[float, float, float, float]:
    """L, S, G, NMV from ALL security lines before pairing split."""
    long_mv = 0.0
    short_abs = 0.0
    for u in rows:
        if (u.status or "ok") != "ok":
            continue
        if u.signed_mv is None or not math.isfinite(float(u.signed_mv)):
            continue
        mv = float(u.signed_mv)
        if mv > 0:
            long_mv += mv
        elif mv < 0:
            short_abs += -mv
    gmv = long_mv + short_abs
    nmv = long_mv - short_abs
    return long_mv, short_abs, gmv, nmv


def _resolve_fx(u: UnderlyingMetrics) -> float | None:
    return parse_fx_per_usd(_attr(u, "FX_perUSD", None), trading_currency=u.trading_currency or "")


class _LegView:
    __slots__ = (
        "u",
        "parent_country",
        "fx",
        "flag",
        "pair_id",
        "leg",
        "ratio",
        "matched_qty",
        "unhedged_qty",
        "pair_status",
        "pair_notes",
    )

    def __init__(self, u: UnderlyingMetrics):
        self.u = u
        self.parent_country = resolve_parent_country(u)
        self.fx = _resolve_fx(u)
        self.flag = truthy_flag(_attr(u, "DR_hedge_flag", 0))
        pid = _attr(u, "DR_pair_id", None)
        self.pair_id = None if pid is None or str(pid).strip() == "" else str(pid).strip()
        self.leg = normalize_leg(_attr(u, "DR_leg", None))
        self.ratio = parse_ratio(_attr(u, "DR_ratio", None))
        self.matched_qty = 0.0
        self.unhedged_qty = float(u.net_signed_shares or 0.0)
        self.pair_status = "unhedged"
        self.pair_notes: list[str] = []


def _reject_pair(legs: list[_LegView], reason: str) -> M4PairResult:
    for leg in legs:
        leg.matched_qty = 0.0
        leg.unhedged_qty = float(leg.u.net_signed_shares or 0.0)
        leg.pair_status = "unhedged"
        leg.pair_notes.append(reason)
    ids = [x.u.canonical_id for x in legs]
    return M4PairResult(
        pair_id=legs[0].pair_id or "",
        status="rejected",
        parent_country=None,
        pair_rate=None,
        dr_canonical_id=next((x.u.canonical_id for x in legs if x.leg == "DR"), None),
        ord_canonical_id=next((x.u.canonical_id for x in legs if x.leg == "ORD"), None),
        dr_currency=next((x.u.trading_currency for x in legs if x.leg == "DR"), None),
        ord_currency=next((x.u.trading_currency for x in legs if x.leg == "ORD"), None),
        ratio=None,
        matched_qty_dr=None,
        matched_qty_ord=None,
        matched_mv_dr_local=None,
        matched_mv_ord_local=None,
        matched_mv_dr_usd=None,
        matched_mv_ord_usd=None,
        charge_currency=None,
        pair_charge=None,
        notes=[reason, f"legs={ids}"],
    )


def _process_pair_group(legs: list[_LegView]) -> M4PairResult:
    pair_id = legs[0].pair_id or ""
    if len(legs) != 2:
        return _reject_pair(
            legs,
            f"DR pair {pair_id!r}: need exactly two flagged legs, found {len(legs)}; treat as unhedged",
        )
    a, b = legs
    if not (a.flag and b.flag):
        return _reject_pair(legs, f"DR pair {pair_id!r}: both legs need DR_hedge_flag truthy; unhedged")
    legs_set = {a.leg, b.leg}
    if legs_set != {"DR", "ORD"}:
        return _reject_pair(
            legs,
            f"DR pair {pair_id!r}: DR_leg must be DR on one leg and ORD on the other; unhedged",
        )
    dr = a if a.leg == "DR" else b
    ord_leg = b if a.leg == "DR" else a
    if (dr.u.canonical_id or "").strip() == (ord_leg.u.canonical_id or "").strip():
        return _reject_pair(
            legs,
            f"DR pair {pair_id!r}: same ticker / same security long-short is never a DR hedge; unhedged",
        )
    # Prefer ratio from either leg (must be > 0). If both set and differ, reject.
    ratios = [r for r in (dr.ratio, ord_leg.ratio) if r is not None]
    if not ratios:
        return _reject_pair(legs, f"DR pair {pair_id!r}: missing DR_ratio (>0); unhedged")
    if len(ratios) == 2 and abs(ratios[0] - ratios[1]) > 1e-12:
        return _reject_pair(
            legs,
            f"DR pair {pair_id!r}: conflicting DR_ratio values {ratios[0]} vs {ratios[1]}; unhedged",
        )
    ratio = ratios[0]
    q_dr = float(dr.u.net_signed_shares or 0.0)
    q_ord = float(ord_leg.u.net_signed_shares or 0.0)
    if q_dr == 0.0 or q_ord == 0.0:
        return _reject_pair(legs, f"DR pair {pair_id!r}: a leg has zero quantity; unhedged")
    if q_dr * q_ord > 0:
        return _reject_pair(
            legs,
            f"DR pair {pair_id!r}: legs must have opposite signed quantities; unhedged",
        )
    if dr.parent_country != ord_leg.parent_country:
        return _reject_pair(
            legs,
            f"DR pair {pair_id!r}: parent_country tiers differ "
            f"({dr.parent_country} vs {ord_leg.parent_country}); unhedged",
        )
    country = dr.parent_country
    pair_rate = cfg.pair_base_for(country)
    if pair_rate is None:
        return _reject_pair(
            legs,
            f"DR pair {pair_id!r}: parent_country {country!r} outside known tiers; unhedged",
        )

    q_matched_dr, q_matched_ord = match_quantities(abs(q_dr), abs(q_ord), ratio)
    # Apply matched qty reducing absolute position, keep sign on residual.
    dr.matched_qty = q_matched_dr
    ord_leg.matched_qty = q_matched_ord
    dr.unhedged_qty = math.copysign(abs(q_dr) - q_matched_dr, q_dr) if abs(q_dr) > q_matched_dr else 0.0
    ord_leg.unhedged_qty = (
        math.copysign(abs(q_ord) - q_matched_ord, q_ord) if abs(q_ord) > q_matched_ord else 0.0
    )

    p_dr = float(dr.u.close) if dr.u.close is not None else None
    p_ord = float(ord_leg.u.close) if ord_leg.u.close is not None else None
    if p_dr is None or p_ord is None or not math.isfinite(p_dr) or not math.isfinite(p_ord):
        return _reject_pair(legs, f"DR pair {pair_id!r}: missing close on a leg; unhedged")

    # Matched MV keeps the leg's sign.
    m_dr = math.copysign(q_matched_dr * p_dr, q_dr)
    m_ord = math.copysign(q_matched_ord * p_ord, q_ord)

    same_ccy = (dr.u.trading_currency or "").upper() == (ord_leg.u.trading_currency or "").upper()
    if same_ccy:
        charge = pair_rate * max(abs(m_dr), abs(m_ord))
        dr.pair_status = "paired_same_ccy"
        ord_leg.pair_status = "paired_same_ccy"
        note = (
            f"DR pair {pair_id}: same-currency hedge at {pair_rate:.1%} of larger matched |MV|; "
            f"charge={charge:.6f} {dr.u.trading_currency}"
        )
        dr.pair_notes.append(note)
        ord_leg.pair_notes.append(note)
        return M4PairResult(
            pair_id=pair_id,
            status="same_currency",
            parent_country=country,
            pair_rate=pair_rate,
            dr_canonical_id=dr.u.canonical_id,
            ord_canonical_id=ord_leg.u.canonical_id,
            dr_currency=dr.u.trading_currency,
            ord_currency=ord_leg.u.trading_currency,
            ratio=ratio,
            matched_qty_dr=q_matched_dr,
            matched_qty_ord=q_matched_ord,
            matched_mv_dr_local=m_dr,
            matched_mv_ord_local=m_ord,
            matched_mv_dr_usd=None,
            matched_mv_ord_usd=None,
            charge_currency=(dr.u.trading_currency or "").upper(),
            pair_charge=charge,
            notes=[note],
        )

    # Cross-currency: require FX on both legs.
    if dr.fx is None or ord_leg.fx is None:
        # Roll back match — leave fully unhedged.
        for leg in (dr, ord_leg):
            leg.matched_qty = 0.0
            leg.unhedged_qty = float(leg.u.net_signed_shares or 0.0)
            leg.pair_status = "unhedged"
        reason = (
            f"DR pair {pair_id!r}: cross-currency candidate needs FX_perUSD on both legs; "
            "left unhedged"
        )
        return _reject_pair(legs, reason)

    m_dr_usd = to_usd(m_dr, dr.fx)
    m_ord_usd = to_usd(m_ord, ord_leg.fx)
    charge = pair_rate * max(abs(m_dr_usd), abs(m_ord_usd))
    dr.pair_status = "paired_cross_ccy"
    ord_leg.pair_status = "paired_cross_ccy"
    note = (
        f"DR pair {pair_id}: cross-currency hedge; USD pair charge={charge:.6f} "
        f"(= {pair_rate:.1%} × max(|{abs(m_dr_usd):.6f}|, |{abs(m_ord_usd):.6f}|)); "
        "not added into local currency books"
    )
    dr.pair_notes.append(note)
    ord_leg.pair_notes.append(note)
    return M4PairResult(
        pair_id=pair_id,
        status="cross_currency_usd",
        parent_country=country,
        pair_rate=pair_rate,
        dr_canonical_id=dr.u.canonical_id,
        ord_canonical_id=ord_leg.u.canonical_id,
        dr_currency=dr.u.trading_currency,
        ord_currency=ord_leg.u.trading_currency,
        ratio=ratio,
        matched_qty_dr=q_matched_dr,
        matched_qty_ord=q_matched_ord,
        matched_mv_dr_local=m_dr,
        matched_mv_ord_local=m_ord,
        matched_mv_dr_usd=m_dr_usd,
        matched_mv_ord_usd=m_ord_usd,
        charge_currency="USD",
        pair_charge=charge,
        notes=[note],
    )


def _build_pair_plan(underlyings: list[UnderlyingMetrics]) -> tuple[dict[str, _LegView], list[M4PairResult]]:
    views = {u.canonical_id: _LegView(u) for u in underlyings}
    by_pair: dict[str, list[_LegView]] = defaultdict(list)
    for v in views.values():
        if v.pair_id and v.flag:
            by_pair[v.pair_id].append(v)
        elif v.flag and not v.pair_id:
            v.pair_notes.append("DR_hedge_flag set but DR_pair_id blank; treated as unhedged")
        elif v.pair_id and not v.flag:
            v.pair_notes.append(
                f"DR_pair_id={v.pair_id!r} without DR_hedge_flag; treated as unhedged"
            )

    pair_results: list[M4PairResult] = []
    for pair_id, legs in sorted(by_pair.items(), key=lambda kv: kv[0]):
        pair_results.append(_process_pair_group(legs))
    return views, pair_results


def _name_result_for(
    view: _LegView,
    *,
    long_mv: float,
    short_abs: float,
    gmv: float,
    beta: float,
) -> M4NameResult:
    u = view.u
    notes = list(u.notes or []) + list(view.pair_notes)
    flags: list[str] = []
    country = view.parent_country
    base = cfg.unhedged_base_for(country)

    signed_mv = float(u.signed_mv) if u.signed_mv is not None and math.isfinite(float(u.signed_mv)) else None
    abs_mv = abs(signed_mv) if signed_mv is not None else None
    close = float(u.close) if u.close is not None and math.isfinite(float(u.close)) else None

    if (u.status or "ok") != "ok":
        return M4NameResult(
            canonical_id=u.canonical_id,
            market=u.market,
            parent_country=country,
            trading_currency=u.trading_currency,
            residual_side=residual_side(float(u.net_signed_shares or 0.0)),
            net_signed_shares=float(u.net_signed_shares or 0.0),
            abs_net_shares=float(u.abs_net_shares or abs(u.net_signed_shares or 0.0)),
            used_as_of=u.used_as_of,
            close=close,
            signed_mv=signed_mv,
            abs_mv=abs_mv,
            unhedged_qty=view.unhedged_qty,
            unhedged_mv=None,
            matched_qty=view.matched_qty,
            pair_id=view.pair_id,
            pair_role=view.leg,
            pair_status=view.pair_status,
            base_rate=None,
            a_vol=None,
            a_liq=None,
            a_conc=None,
            a_bias=None,
            rate_uncapped=None,
            rate_capped=None,
            im_unhedged=None,
            im=None,
            im_pct_of_abs_u=None,
            adv90=u.adv90,
            d_i=None,
            hv90=hv_as_decimal(u.hv90),
            fx_per_usd=view.fx,
            flags=flags,
            status="error",
            error=u.error or "underlying status is error",
            notes=notes,
        )

    if base is None:
        msg = (
            f"parent_country {country!r} outside {{HK,US,GB,CA,CN}}; "
            "no invented rate — excluded from IM"
        )
        flags.append(msg)
        notes.append(msg)
        return M4NameResult(
            canonical_id=u.canonical_id,
            market=u.market,
            parent_country=country,
            trading_currency=u.trading_currency,
            residual_side=residual_side(float(u.net_signed_shares or 0.0)),
            net_signed_shares=float(u.net_signed_shares or 0.0),
            abs_net_shares=float(u.abs_net_shares or abs(u.net_signed_shares or 0.0)),
            used_as_of=u.used_as_of,
            close=close,
            signed_mv=signed_mv,
            abs_mv=abs_mv,
            unhedged_qty=view.unhedged_qty,
            unhedged_mv=None,
            matched_qty=view.matched_qty,
            pair_id=view.pair_id,
            pair_role=view.leg,
            pair_status="excluded",
            base_rate=None,
            a_vol=None,
            a_liq=None,
            a_conc=None,
            a_bias=None,
            rate_uncapped=None,
            rate_capped=None,
            im_unhedged=0.0,
            im=0.0,
            im_pct_of_abs_u=None,
            adv90=u.adv90,
            d_i=None,
            hv90=hv_as_decimal(u.hv90),
            fx_per_usd=view.fx,
            flags=flags,
            status="excluded",
            error=msg,
            notes=notes,
        )

    if close is None or signed_mv is None:
        msg = "missing close or signed_mv; cannot compute unhedged IM"
        return M4NameResult(
            canonical_id=u.canonical_id,
            market=u.market,
            parent_country=country,
            trading_currency=u.trading_currency,
            residual_side=residual_side(float(u.net_signed_shares or 0.0)),
            net_signed_shares=float(u.net_signed_shares or 0.0),
            abs_net_shares=float(u.abs_net_shares or abs(u.net_signed_shares or 0.0)),
            used_as_of=u.used_as_of,
            close=close,
            signed_mv=signed_mv,
            abs_mv=abs_mv,
            unhedged_qty=view.unhedged_qty,
            unhedged_mv=None,
            matched_qty=view.matched_qty,
            pair_id=view.pair_id,
            pair_role=view.leg,
            pair_status=view.pair_status,
            base_rate=base,
            a_vol=None,
            a_liq=None,
            a_conc=None,
            a_bias=None,
            rate_uncapped=None,
            rate_capped=None,
            im_unhedged=None,
            im=None,
            im_pct_of_abs_u=None,
            adv90=u.adv90,
            d_i=None,
            hv90=hv_as_decimal(u.hv90),
            fx_per_usd=view.fx,
            flags=flags,
            status="error",
            error=msg,
            notes=notes + [msg],
        )

    u_qty = float(view.unhedged_qty)
    u_mv = u_qty * close
    abs_u = abs(u_mv)

    if abs_u == 0.0 or abs(u_qty) < 1e-15:
        return M4NameResult(
            canonical_id=u.canonical_id,
            market=u.market,
            parent_country=country,
            trading_currency=u.trading_currency,
            residual_side=residual_side(float(u.net_signed_shares or 0.0)),
            net_signed_shares=float(u.net_signed_shares or 0.0),
            abs_net_shares=float(u.abs_net_shares or abs(u.net_signed_shares or 0.0)),
            used_as_of=u.used_as_of,
            close=close,
            signed_mv=signed_mv,
            abs_mv=abs_mv,
            unhedged_qty=0.0,
            unhedged_mv=0.0,
            matched_qty=view.matched_qty,
            pair_id=view.pair_id,
            pair_role=view.leg,
            pair_status=view.pair_status,
            base_rate=base,
            a_vol=0.0,
            a_liq=0.0,
            a_conc=0.0,
            a_bias=0.0,
            rate_uncapped=0.0,
            rate_capped=0.0,
            im_unhedged=0.0,
            im=0.0,
            im_pct_of_abs_u=None,
            adv90=u.adv90,
            d_i=0.0,
            hv90=hv_as_decimal(u.hv90),
            fx_per_usd=view.fx,
            flags=flags,
            status="ok",
            error=None,
            notes=notes,
        )

    hv = hv_as_decimal(u.hv90)
    if hv is None:
        flags.append("missing or unusable HV90; vol add-on = 0")
    a_vol = vol_addon(base, hv)

    d_i = liquidity_days(abs(u_qty), u.adv90)
    if d_i is None:
        flags.append("missing or unusable ADV90; liquidity add-on = 0")
        a_liq = 0.0
    else:
        a_liq = liq_addon(d_i)

    a_conc = conc_addon(abs_u, gmv)
    a_bias = bias_addon_for_side(u_mv, long_mv=long_mv, short_abs_mv=short_abs, beta=beta)
    uncapped, capped = capped_rate(base, a_vol, a_liq, a_conc, a_bias)
    im_u = abs_u * capped

    return M4NameResult(
        canonical_id=u.canonical_id,
        market=u.market,
        parent_country=country,
        trading_currency=u.trading_currency,
        residual_side=residual_side(float(u.net_signed_shares or 0.0)),
        net_signed_shares=float(u.net_signed_shares or 0.0),
        abs_net_shares=float(u.abs_net_shares or abs(u.net_signed_shares or 0.0)),
        used_as_of=u.used_as_of,
        close=close,
        signed_mv=signed_mv,
        abs_mv=abs_mv,
        unhedged_qty=u_qty,
        unhedged_mv=u_mv,
        matched_qty=view.matched_qty,
        pair_id=view.pair_id,
        pair_role=view.leg,
        pair_status=view.pair_status,
        base_rate=base,
        a_vol=a_vol,
        a_liq=a_liq,
        a_conc=a_conc,
        a_bias=a_bias,
        rate_uncapped=uncapped,
        rate_capped=capped,
        im_unhedged=im_u,
        im=im_u,
        im_pct_of_abs_u=(im_u / abs_u) if abs_u else None,
        adv90=u.adv90,
        d_i=d_i,
        hv90=hv,
        fx_per_usd=view.fx,
        flags=flags,
        status="ok",
        error=None,
        notes=notes,
    )


def apply_method_4_cs_clsa(portfolio: PortfolioResult) -> M4Result:
    """Consume a step-1 PortfolioResult; do not re-fetch market data."""
    views, pair_results = _build_pair_plan(list(portfolio.underlyings))

    # Same-currency pair charges by currency; cross-currency USD charges separate.
    same_ccy_pair_im: dict[str, float] = defaultdict(float)
    cross_usd = 0.0
    for pr in pair_results:
        if pr.status == "same_currency" and pr.pair_charge is not None and pr.charge_currency:
            same_ccy_pair_im[pr.charge_currency] += float(pr.pair_charge)
        elif pr.status == "cross_currency_usd" and pr.pair_charge is not None:
            cross_usd += float(pr.pair_charge)

    grouped: dict[str, list[UnderlyingMetrics]] = defaultdict(list)
    for u in portfolio.underlyings:
        grouped[u.trading_currency or ""].append(u)

    names: list[M4NameResult] = []
    by_ccy: dict[str, M4CurrencyTotal] = {}

    for ccy, rows in grouped.items():
        long_mv, short_abs, gmv, nmv = _book_ls_g(rows)
        beta = bias_beta(long_mv, short_abs, gmv) if gmv > 0 else 0.0
        book_notes: list[str] = []
        if gmv <= 0:
            book_notes.append("Zero GMV currency book contributes 0 IM.")

        book_names: list[M4NameResult] = []
        for u in rows:
            view = views[u.canonical_id]
            book_names.append(
                _name_result_for(view, long_mv=long_mv, short_abs=short_abs, gmv=gmv, beta=beta)
            )

        unhedged_im = 0.0
        n_ok = n_err = n_excl = 0
        fx_vals: list[float] = []
        for n in book_names:
            if n.status == "ok":
                n_ok += 1
                if n.im_unhedged is not None:
                    unhedged_im += float(n.im_unhedged)
            elif n.status == "excluded":
                n_excl += 1
            else:
                n_err += 1
            if n.fx_per_usd is not None:
                fx_vals.append(float(n.fx_per_usd))

        pair_im = float(same_ccy_pair_im.get((ccy or "").upper(), 0.0))
        if gmv <= 0:
            im_c = 0.0
            unhedged_im = 0.0
            pair_im = 0.0
        else:
            im_c = unhedged_im + pair_im

        # Representative FX for the sleeve (for optional reporting only).
        fx_book = None
        if fx_vals:
            # Prefer a common value; if mixed within sleeve, leave None.
            if max(fx_vals) - min(fx_vals) < 1e-12:
                fx_book = fx_vals[0]
            else:
                book_notes.append(
                    "Mixed FX_perUSD within this currency sleeve; USD reporting skipped for the sleeve."
                )
        elif (ccy or "").upper() == "USD":
            fx_book = 1.0

        im_usd = None
        if fx_book is not None and fx_book > 0 and im_c is not None:
            im_usd = im_c / fx_book

        if pair_im:
            book_notes.append(f"Same-currency DR pair charges included: {pair_im:.6f} {ccy}")

        vs = (im_c / gmv) if gmv > 0 else None
        total = M4CurrencyTotal(
            trading_currency=ccy,
            n_names=len(book_names),
            n_ok=n_ok,
            n_error=n_err,
            n_excluded=n_excl,
            long_mv=long_mv,
            short_abs_mv=short_abs,
            gmv=gmv,
            nmv=nmv,
            bias_beta=beta,
            unhedged_im=unhedged_im,
            same_ccy_pair_im=pair_im,
            combined_req=im_c,
            combined_req_vs_gmv=vs,
            fx_per_usd=fx_book,
            im_usd_reporting=im_usd,
            notes=book_notes,
        )
        names.extend(book_names)
        by_ccy[ccy] = total

    names.sort(key=lambda r: (_currency_sort_key(r.trading_currency), r.canonical_id))
    by_ccy = dict(sorted(by_ccy.items(), key=lambda kv: _currency_sort_key(kv[0])))
    currencies = [c for c in by_ccy if c]

    # Optional USD reporting: only when every sleeve with IM has FX_perUSD.
    reporting = None
    reporting_note = ""
    sleeves_with_im = [t for t in by_ccy.values() if (t.combined_req or 0) > 0]
    if sleeves_with_im and all(t.fx_per_usd is not None and t.fx_per_usd > 0 for t in sleeves_with_im):
        reporting = sum(float(t.combined_req) / float(t.fx_per_usd) for t in by_ccy.values() if t.combined_req) + cross_usd
        reporting_note = (
            "Optional USD reporting = Σ(IM_c / FX_perUSD_c) + cross-currency DR pair charges in USD. "
            "Per-currency IM remains primary; this is not an official mixed-unit total."
        )
    elif cross_usd:
        reporting_note = (
            f"Cross-currency DR pair charges in USD: {cross_usd:.6f}. "
            "Currency sleeves missing FX_perUSD; optional consolidated USD reporting not computed."
        )
    elif any(t.combined_req for t in by_ccy.values()):
        reporting_note = (
            "Optional consolidated USD reporting not computed: one or more sleeves with IM lack FX_perUSD."
        )

    return M4Result(
        method_id=METHOD_ID,
        names=names,
        by_currency=by_ccy,
        pairs=pair_results,
        cross_currency_pair_charges_usd=cross_usd,
        mixed_currency=len(currencies) > 1,
        currencies=currencies,
        parameters=parameters_used(),
        cross_currency_note=cfg.CURRENCY_RULE,
        reporting_im_usd=reporting,
        reporting_im_note=reporting_note,
    )


def currency_sort_key(ccy: str) -> tuple[int, str]:
    return _currency_sort_key(ccy)
