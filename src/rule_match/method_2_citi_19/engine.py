"""Apply Method_2_CITI_19 to a step-1 PortfolioResult. Does not re-fetch market data.

Unified USD portfolio: prefer lots (no same-security long/short netting), convert
each usable leg with FX_perUSD, then compute packaged base + four add-ons.

This module must not import method_1_gs_1806 or its config.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Iterable

from get_portfolio.models import NameMetrics, PortfolioResult, normalize_industrial
from rule_match.method_2_citi_19.config import (
    CURRENCY_ORDER,
    DEVELOPED_PARAMS,
    EMERGING_PARAMS,
    MARKET_GROUP_EMERGING,
    METHOD_ID,
    industry_basket_key,
    market_group_for,
    parameters_used,
    sector_tag,
    small_cap_line_for,
)
from rule_match.method_2_citi_19.formulas import (
    base_rate as _base_rate,
    concentration_shock,
    flat_sector_addon,
    liquidity_addon,
    market_shock,
    packaged_base,
    position_concentration_addon,
    sector_concentration_addon,
    small_cap_multiplier,
    volatility_addon,
)
from rule_match.method_2_citi_19.models import M2CurrencyTotal, M2NameResult, M2Result


@dataclass
class _Leg:
    key: str
    lot_id: str | None
    canonical_id: str
    market: str
    trading_currency: str
    side: str  # long / short / flat
    abs_shares: float
    signed_shares: float
    local_signed_mv: float | None
    local_abs_mv: float | None
    usd_abs_mv: float
    usd_signed_mv: float
    fx: float
    close: float | None
    used_as_of: Any
    industrial: str | None
    adv90: float | None
    adv90_error: str | None
    hv90: float | None
    hv90_error: str | None
    mkt_cap: float | None
    mkt_cap_currency: str | None
    status: str
    error: str | None
    notes: list[str]


def residual_side(net_signed_shares: float) -> str:
    if net_signed_shares > 0:
        return "long"
    if net_signed_shares < 0:
        return "short"
    return "flat"


def positions_all_blank_industrial(portfolio: PortfolioResult) -> bool:
    """Insurance trigger: every name in the Positions table has empty Industrial.

    Prefer the lot (input) table when it is present; fall back to underlyings
    for fixtures / snapshots that only carry net names.
    """
    rows = list(portfolio.lots or [])
    if rows:
        return all(not normalize_industrial(r.industrial) for r in rows)
    return all(not normalize_industrial(u.industrial) for u in portfolio.underlyings or [])


def _parse_fx(value: Any, trading_currency: str) -> tuple[str, float | None]:
    """USD blank → 1; missing non-USD → missing; <=0 → invalid."""
    ccy = (trading_currency or "").strip().upper()
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return ("ok", 1.0) if ccy == "USD" else ("missing", None)
    try:
        fx = float(value)
    except (TypeError, ValueError):
        return "invalid", None
    if isinstance(value, float) and not math.isfinite(value):
        return "invalid", None
    if not math.isfinite(fx) or fx <= 0:
        return "invalid", None
    return "ok", fx


def _usable_mkt_cap(
    mkt_cap: float | None,
    mkt_cap_currency: str | None,
    trading_currency: str,
    flags: list[str],
) -> float | None:
    """Positive finite cap in the listing currency. No FX; currency mismatch is unusable for r."""
    cap = mkt_cap
    if cap is None or not math.isfinite(float(cap)) or float(cap) <= 0:
        flags.append("excluded from r (missing or non-positive mkt_cap)")
        return None
    cap_ccy = (mkt_cap_currency or "").strip().upper()
    book_ccy = (trading_currency or "").strip().upper()
    if cap_ccy and book_ccy and cap_ccy != book_ccy:
        flags.append(
            f"excluded from r (mkt_cap_currency {cap_ccy} ≠ listing {book_ccy}; no FX)"
        )
        return None
    return float(cap)


def _is_small_cap(cap: float, market: str, currency: str) -> bool | None:
    line = small_cap_line_for(market, currency)
    if line is None:
        return None
    return cap <= line


def _input_rows(portfolio: PortfolioResult) -> list[Any]:
    lots = list(portfolio.lots or [])
    if lots:
        return lots
    return list(portfolio.underlyings or [])


def _row_signed_shares(row: Any) -> float:
    if isinstance(row, NameMetrics):
        return float(row.signed_shares or 0.0)
    return float(getattr(row, "net_signed_shares", 0.0) or 0.0)


def _row_abs_shares(row: Any) -> float:
    if isinstance(row, NameMetrics):
        return abs(float(row.signed_shares or 0.0))
    abs_net = getattr(row, "abs_net_shares", None)
    if abs_net is not None:
        return abs(float(abs_net))
    return abs(_row_signed_shares(row))


def _build_legs(portfolio: PortfolioResult) -> tuple[list[_Leg], list[str], list[_Leg]]:
    """Return (usable_usd_legs, fx_notes, excluded_legs_for_echo)."""
    notes: list[str] = []
    usable: list[_Leg] = []
    excluded: list[_Leg] = []
    rows = _input_rows(portfolio)
    for i, row in enumerate(rows):
        ccy = (getattr(row, "trading_currency", "") or "").strip().upper()
        fx_status, fx = _parse_fx(getattr(row, "FX_perUSD", None), ccy)
        cid = getattr(row, "canonical_id", "") or ""
        lot_id = getattr(row, "lot_id", None)
        key = str(lot_id) if lot_id else f"u:{cid}:{i}"
        signed = _row_signed_shares(row)
        abs_shares = _row_abs_shares(row)
        local_signed = getattr(row, "signed_mv", None)
        if local_signed is not None and (
            isinstance(local_signed, float) and not math.isfinite(local_signed)
        ):
            local_signed = None
        local_abs = abs(float(local_signed)) if local_signed is not None else None
        side = residual_side(signed if signed != 0 else (float(local_signed or 0.0)))
        status = getattr(row, "status", "ok") or "ok"
        error = getattr(row, "error", None)
        industrial = normalize_industrial(getattr(row, "industrial", None)) or None

        if fx_status != "ok" or fx is None:
            reason = (
                f"{cid or key}: missing FX_perUSD — excluded from USD calculations"
                if fx_status == "missing"
                else f"{cid or key}: invalid FX_perUSD — excluded from USD calculations"
            )
            notes.append(reason)
            excluded.append(
                _Leg(
                    key=key,
                    lot_id=str(lot_id) if lot_id else None,
                    canonical_id=cid,
                    market=getattr(row, "market", "") or "",
                    trading_currency=ccy,
                    side=side,
                    abs_shares=abs_shares,
                    signed_shares=signed,
                    local_signed_mv=float(local_signed) if local_signed is not None else None,
                    local_abs_mv=local_abs,
                    usd_abs_mv=0.0,
                    usd_signed_mv=0.0,
                    fx=0.0,
                    close=getattr(row, "close", None),
                    used_as_of=getattr(row, "used_as_of", None),
                    industrial=industrial,
                    adv90=getattr(row, "adv90", None),
                    adv90_error=getattr(row, "adv90_error", None),
                    hv90=getattr(row, "hv90", None),
                    hv90_error=getattr(row, "hv90_error", None),
                    mkt_cap=getattr(row, "mkt_cap", None),
                    mkt_cap_currency=getattr(row, "mkt_cap_currency", None),
                    status="error",
                    error=error or reason,
                    notes=list(getattr(row, "notes", None) or []),
                )
            )
            continue

        if status != "ok" or local_abs is None:
            excluded.append(
                _Leg(
                    key=key,
                    lot_id=str(lot_id) if lot_id else None,
                    canonical_id=cid,
                    market=getattr(row, "market", "") or "",
                    trading_currency=ccy,
                    side=side,
                    abs_shares=abs_shares,
                    signed_shares=signed,
                    local_signed_mv=float(local_signed) if local_signed is not None else None,
                    local_abs_mv=local_abs,
                    usd_abs_mv=0.0,
                    usd_signed_mv=0.0,
                    fx=float(fx),
                    close=getattr(row, "close", None),
                    used_as_of=getattr(row, "used_as_of", None),
                    industrial=industrial,
                    adv90=getattr(row, "adv90", None),
                    adv90_error=getattr(row, "adv90_error", None),
                    hv90=getattr(row, "hv90", None),
                    hv90_error=getattr(row, "hv90_error", None),
                    mkt_cap=getattr(row, "mkt_cap", None),
                    mkt_cap_currency=getattr(row, "mkt_cap_currency", None),
                    status="error",
                    error=error or "No usable signed_mv for Method 2.",
                    notes=list(getattr(row, "notes", None) or []),
                )
            )
            continue

        usd_abs = float(local_abs) / float(fx)
        usd_signed = float(local_signed) / float(fx)
        usable.append(
            _Leg(
                key=key,
                lot_id=str(lot_id) if lot_id else None,
                canonical_id=cid,
                market=getattr(row, "market", "") or "",
                trading_currency=ccy,
                side=side,
                abs_shares=abs_shares,
                signed_shares=signed,
                local_signed_mv=float(local_signed),
                local_abs_mv=local_abs,
                usd_abs_mv=usd_abs,
                usd_signed_mv=usd_signed,
                fx=float(fx),
                close=getattr(row, "close", None),
                used_as_of=getattr(row, "used_as_of", None),
                industrial=industrial,
                adv90=getattr(row, "adv90", None),
                adv90_error=getattr(row, "adv90_error", None),
                hv90=getattr(row, "hv90", None),
                hv90_error=getattr(row, "hv90_error", None),
                mkt_cap=getattr(row, "mkt_cap", None),
                mkt_cap_currency=getattr(row, "mkt_cap_currency", None),
                status="ok",
                error=None,
                notes=list(getattr(row, "notes", None) or []),
            )
        )
    # de-dupe notes while preserving order
    notes = list(dict.fromkeys(notes))
    return usable, notes, excluded


def _group_params(market: str, currency: str):
    return market_group_for(market, currency)


def apply_method_2_citi_19(portfolio: PortfolioResult) -> M2Result:
    """Consume a step-1 PortfolioResult; do not re-fetch market data."""
    all_blank = positions_all_blank_industrial(portfolio)
    legs, fx_notes, excluded = _build_legs(portfolio)
    notes = list(fx_notes)

    g_usd = float(sum(leg.usd_abs_mv for leg in legs)) if legs else 0.0

    # --- Packaged base on unified USD portfolio ---
    long_dm = short_dm = long_em = short_em = 0.0
    g_dm = g_em = 0.0
    unknown_ids: list[str] = []
    for leg in legs:
        params = _group_params(leg.market, leg.trading_currency)
        mkt = (leg.market or "").strip().upper()
        ccy = (leg.trading_currency or "").strip().upper()
        if mkt not in {"US", "HK", "CN"} and ccy not in {"USD", "HKD", "CNY"}:
            unknown_ids.append(leg.canonical_id or leg.key)
        v = leg.usd_abs_mv
        if params.label == MARKET_GROUP_EMERGING:
            g_em += v
            if leg.usd_signed_mv > 0:
                long_em += v
            elif leg.usd_signed_mv < 0:
                short_em += v
        else:
            g_dm += v
            if leg.usd_signed_mv > 0:
                long_dm += v
            elif leg.usd_signed_mv < 0:
                short_dm += v
    if unknown_ids:
        notes.append(
            "unrecognized listing for "
            + ", ".join(dict.fromkeys(unknown_ids))
            + f"; treated via currency/market fallback (developed default)."
        )

    m_dm = market_shock(long_dm, short_dm, DEVELOPED_PARAMS.shock_rate, DEVELOPED_PARAMS.gains_factor)
    m_em = market_shock(long_em, short_em, EMERGING_PARAMS.shock_rate, EMERGING_PARAMS.gains_factor)
    m_market = m_dm + m_em
    m_min = (
        DEVELOPED_PARAMS.min_margin_rate * g_dm
        + EMERGING_PARAMS.min_margin_rate * g_em
    )

    # Security-level absolute USD notional (sum of leg abs MV); concentration uses this max.
    by_sec_v: dict[str, float] = defaultdict(float)
    by_sec_legs: dict[str, list[_Leg]] = defaultdict(list)
    for leg in legs:
        by_sec_v[leg.canonical_id] += leg.usd_abs_mv
        by_sec_legs[leg.canonical_id].append(leg)
    max_sec_v = max(by_sec_v.values()) if by_sec_v else 0.0
    m_conc = concentration_shock(max_sec_v)
    m_raw = max(m_market, m_min, m_conc) if legs else 0.0

    # Small-cap r: absolute USD MV across legs with usable listing-currency caps.
    r_num = 0.0
    r_den = 0.0
    cap_flags: dict[str, list[str]] = {leg.key: [] for leg in legs}
    small_flags: dict[str, bool | None] = {}
    excluded_from_r: set[str] = set()
    for leg in legs:
        flags = cap_flags[leg.key]
        cap = _usable_mkt_cap(leg.mkt_cap, leg.mkt_cap_currency, leg.trading_currency, flags)
        if cap is None:
            excluded_from_r.add(leg.key)
            small_flags[leg.key] = None
            continue
        v = leg.usd_abs_mv
        r_den += v
        is_small = _is_small_cap(cap, leg.market, leg.trading_currency)
        small_flags[leg.key] = is_small
        if is_small:
            r_num += v
        elif is_small is None:
            flags.append("mkt_cap present but no small-cap line for this listing; excluded from r")
            excluded_from_r.add(leg.key)
            r_den -= v

    no_usable = r_den <= 0
    if not legs:
        r = None
        m_r = 1.0
    elif no_usable:
        r = None
        m_r = 1.0
        notes.append("no usable mkt_cap in the USD book; m(r) = 1.0×.")
    else:
        r = r_num / r_den
        m_r = small_cap_multiplier(r)

    m_base = packaged_base(m_market, m_min, m_conc, m_r) if legs else 0.0
    rate = _base_rate(m_base, g_usd)

    # --- Liquidity per security (Q = sum abs shares), allocate to legs ---
    liq_alloc: dict[str, float] = {leg.key: 0.0 for leg in legs}
    sec_d: dict[str, float | None] = {}
    sec_d_missing: dict[str, bool] = {}
    sec_liq_flag: dict[str, str | None] = {}
    for cid, members in by_sec_legs.items():
        q = float(sum(m.abs_shares for m in members))
        # ADV90: take first positive finite among legs (same underlying).
        adv = None
        adv_err = None
        for m in members:
            if m.adv90 is not None and isinstance(m.adv90, float) and math.isfinite(m.adv90) and m.adv90 > 0:
                adv = float(m.adv90)
                break
            if m.adv90 is not None and not isinstance(m.adv90, float):
                try:
                    adv_f = float(m.adv90)
                except (TypeError, ValueError):
                    adv_f = None
                if adv_f is not None and math.isfinite(adv_f) and adv_f > 0:
                    adv = adv_f
                    break
            if m.adv90_error:
                adv_err = m.adv90_error
        d_missing = adv is None
        d = None if d_missing else (q / adv if adv else None)
        if d is not None and (not math.isfinite(d)):
            d_missing = True
            d = None
        v_sec = float(sum(m.usd_abs_mv for m in members))
        a_liq, liq_flag = liquidity_addon(
            d=d, v_i=v_sec, base_rate_value=rate, d_missing=d_missing
        )
        if liq_flag and adv_err:
            liq_flag = adv_err if "missing ADV90" in adv_err or "d≥5" in adv_err else f"missing ADV90: {adv_err}"
        sec_d[cid] = d
        sec_d_missing[cid] = d_missing
        sec_liq_flag[cid] = liq_flag
        for m in members:
            share = (m.usd_abs_mv / v_sec) if v_sec > 0 else 0.0
            liq_alloc[m.key] = a_liq * share

    # --- Position concentration per security; G = portfolio USD GMV ---
    pos_alloc: dict[str, float] = {leg.key: 0.0 for leg in legs}
    for cid, members in by_sec_legs.items():
        v_sec = float(by_sec_v[cid])
        p_i = (v_sec / g_usd) if g_usd > 0 else 0.0
        a_pos = position_concentration_addon(p_i=p_i, gmv=g_usd, base_rate_value=rate)
        for m in members:
            share = (m.usd_abs_mv / v_sec) if v_sec > 0 else 0.0
            pos_alloc[m.key] = a_pos * share

    # --- Sector concentration: Industry Group → Industry Sector, across currencies, USD ---
    sector_alloc: dict[str, float] = {leg.key: 0.0 for leg in legs}
    sector_baskets: list[dict] = []
    if all_blank:
        for leg in legs:
            sector_alloc[leg.key] = flat_sector_addon(leg.usd_abs_mv, rate)
        notes.append("all Positions Industrial blank — flat 10% sector add-on on full Leg |MV| USD.")
    else:
        baskets: dict[str, list[_Leg]] = defaultdict(list)
        for leg in legs:
            baskets[industry_basket_key(leg.industrial or "")].append(leg)
        for tag, members in sorted(baskets.items()):
            n_k = float(sum(m.usd_abs_mv for m in members))
            p_k = (n_k / g_usd) if g_usd > 0 else 0.0
            a_k = sector_concentration_addon(p_k=p_k, gmv=g_usd, base_rate_value=rate)
            sector_baskets.append(
                {
                    "sector_tag": tag,
                    "n_k": n_k,
                    "p_k": p_k,
                    "a_sector": a_k,
                    "names": [m.canonical_id for m in members],
                    "leg_keys": [m.key for m in members],
                }
            )
            for m in members:
                share = (m.usd_abs_mv / n_k) if n_k > 0 else 0.0
                sector_alloc[m.key] = a_k * share

    # --- Per-leg results ---
    name_rows: list[M2NameResult] = []
    for leg in legs:
        flags = list(cap_flags.get(leg.key) or [])
        v = leg.usd_abs_mv
        residual = v * max(0.0, 1.0 - rate)
        industry = leg.industrial
        tag = None if all_blank else sector_tag(leg.trading_currency, industry or "")

        d = sec_d.get(leg.canonical_id)
        d_missing = sec_d_missing.get(leg.canonical_id, True)
        a_liq = liq_alloc.get(leg.key, 0.0)
        liq_flag = sec_liq_flag.get(leg.canonical_id)
        if liq_flag:
            reason = liq_flag
            flags.append(
                reason
                if "missing ADV90" in reason or "d≥5" in reason
                else f"missing ADV90: {reason}"
            )

        a_pos = pos_alloc.get(leg.key, 0.0)

        hv_missing = leg.hv90 is None or (
            isinstance(leg.hv90, float) and not math.isfinite(leg.hv90)
        )
        a_vol, vol_flag = volatility_addon(
            hv90=leg.hv90, v_i=v, base_rate_value=rate, missing=hv_missing
        )
        if vol_flag:
            reason = leg.hv90_error or vol_flag
            flags.append(reason if "missing HV90" in reason else f"missing HV90: {reason}")

        a_sector = sector_alloc.get(leg.key, 0.0)
        base_i = rate * v
        im = base_i + a_liq + a_pos + a_vol + a_sector
        name_rows.append(
            M2NameResult(
                canonical_id=leg.canonical_id,
                market=leg.market,
                trading_currency=leg.trading_currency,
                residual_side=leg.side,
                net_signed_shares=leg.signed_shares,
                abs_net_shares=leg.abs_shares,
                used_as_of=leg.used_as_of,
                close=leg.close,
                signed_mv=leg.local_signed_mv,
                v_i=v,
                residual_notional=residual,
                industrial=industry,
                sector_tag=tag,
                adv90=leg.adv90,
                d_i=None if d_missing else d,
                hv90=leg.hv90,
                mkt_cap=leg.mkt_cap,
                mkt_cap_currency=leg.mkt_cap_currency,
                excluded_from_r=leg.key in excluded_from_r,
                is_small_cap=small_flags.get(leg.key),
                base_i=base_i,
                a_liq=a_liq,
                a_pos=a_pos,
                a_vol=a_vol,
                a_sector=a_sector,
                im=im,
                im_pct_of_v=(im / v) if v else None,
                flags=flags,
                status="ok",
                notes=list(leg.notes or []),
                lot_id=leg.lot_id,
            )
        )

    for leg in excluded:
        name_rows.append(
            M2NameResult(
                canonical_id=leg.canonical_id,
                market=leg.market,
                trading_currency=leg.trading_currency,
                residual_side=leg.side,
                net_signed_shares=leg.signed_shares,
                abs_net_shares=leg.abs_shares,
                used_as_of=leg.used_as_of,
                close=leg.close,
                signed_mv=leg.local_signed_mv,
                v_i=None,
                residual_notional=None,
                industrial=leg.industrial,
                sector_tag=None,
                adv90=leg.adv90,
                d_i=None,
                hv90=leg.hv90,
                mkt_cap=leg.mkt_cap,
                mkt_cap_currency=leg.mkt_cap_currency,
                excluded_from_r=True,
                is_small_cap=None,
                base_i=None,
                a_liq=None,
                a_pos=None,
                a_vol=None,
                a_sector=None,
                im=None,
                im_pct_of_v=None,
                flags=["excluded from IM (FX or signed_mv unusable for unified USD M2)"],
                status="error",
                error=leg.error or "Excluded from unified USD Method 2.",
                notes=list(leg.notes or []),
                lot_id=leg.lot_id,
            )
        )

    name_rows.sort(
        key=lambda r: (_currency_sort_key(r.trading_currency), r.canonical_id, r.lot_id or "")
    )

    # Per-currency attribution (USD amounts of that currency's legs)
    by_ccy: dict[str, M2CurrencyTotal] = {}
    grouped: dict[str, list[M2NameResult]] = defaultdict(list)
    for n in name_rows:
        grouped[n.trading_currency or ""].append(n)

    for ccy, rows in grouped.items():
        ok_names = [n for n in rows if n.status == "ok" and n.im is not None]
        err_names = [n for n in rows if n not in ok_names]
        gmv_c = float(sum(n.v_i or 0.0 for n in ok_names))
        long_n = float(sum((n.v_i or 0.0) for n in ok_names if (n.signed_mv or 0.0) > 0))
        short_n = float(sum((n.v_i or 0.0) for n in ok_names if (n.signed_mv or 0.0) < 0))
        combined = float(sum(n.im or 0.0 for n in ok_names)) if ok_names else (0.0 if not rows else None)
        vs_gmv = (combined / gmv_c) if (combined is not None and gmv_c > 0) else None
        ccy_notes = [
            f"{ccy}: figures are USD amounts attributed from the unified USD M2 book "
            "(not an independently computed local-currency book)."
        ]
        if err_names:
            ccy_notes.append(
                f"{ccy}: {len(err_names)} leg(s) excluded from IM "
                f"({', '.join(n.canonical_id for n in err_names)})."
            )
        # Market group label for display: currency-level fallback.
        group = market_group_for("", ccy)
        by_ccy[ccy] = M2CurrencyTotal(
            trading_currency=ccy,
            market_group=group.label,
            shock_rate=group.shock_rate,
            gains_factor=group.gains_factor,
            n_names=len(rows),
            n_ok=len(ok_names),
            n_error=len(err_names),
            gmv=gmv_c if ok_names else (0.0 if not rows else None),
            long_notional=long_n,
            short_notional=short_n,
            # Echo portfolio packaged base so existing UI/excel columns stay populated.
            m_market=m_market if legs else None,
            m_min=m_min if legs else None,
            m_conc=m_conc if legs else None,
            m_raw_max=m_raw if legs else None,
            r=r if legs else None,
            m_r=m_r,
            no_usable_mkt_cap=no_usable if legs else True,
            m_base=m_base if legs else None,
            base_rate=rate,
            sector_all_blank_flat_10=all_blank,
            combined_req=combined,
            combined_req_vs_gmv=vs_gmv,
            notes=ccy_notes,
            sector_baskets=[],  # portfolio baskets live on M2Result.sector_baskets
        )

    by_ccy = dict(sorted(by_ccy.items(), key=lambda kv: _currency_sort_key(kv[0])))
    currencies = [c for c in by_ccy if c]
    ok_all = [n for n in name_rows if n.status == "ok" and n.im is not None]
    usd_im = float(sum(n.im or 0.0 for n in ok_all)) if ok_all else (0.0 if not name_rows else None)

    return M2Result(
        method_id=METHOD_ID,
        names=name_rows,
        by_currency=by_ccy,
        mixed_currency=len(currencies) > 1,
        currencies=currencies,
        parameters=parameters_used(),
        sector_all_blank_flat_10=all_blank,
        cross_currency_note=(
            "Unified USD portfolio. Per-currency Combined_Req / GMV are USD amounts "
            "attributed to that currency's legs (local / FX_perUSD). "
            "Same-security long/short legs are not netted."
        ),
        usd_gmv=g_usd if legs else (0.0 if not name_rows else None),
        usd_im=usd_im,
        usd_notes=notes,
        m_dm=m_dm if legs else None,
        m_em=m_em if legs else None,
        m_market=m_market if legs else None,
        m_min=m_min if legs else None,
        m_conc=m_conc if legs else None,
        m_raw_max=m_raw if legs else None,
        r=r if legs else None,
        m_r=m_r,
        no_usable_mkt_cap=no_usable if legs else True,
        m_base=m_base if legs else None,
        base_rate=rate,
        long_notional_dm=long_dm if legs else None,
        short_notional_dm=short_dm if legs else None,
        long_notional_em=long_em if legs else None,
        short_notional_em=short_em if legs else None,
        gmv_dm=g_dm if legs else None,
        gmv_em=g_em if legs else None,
        sector_baskets=sector_baskets,
    )


def _currency_sort_key(ccy: str) -> tuple[int, str]:
    if ccy in CURRENCY_ORDER:
        return (CURRENCY_ORDER.index(ccy), ccy)
    return (len(CURRENCY_ORDER), ccy or "")


def currency_sort_key(ccy: str) -> tuple[int, str]:
    return _currency_sort_key(ccy)


def present_currencies(currencies: Iterable[str]) -> list[str]:
    """Fixed display order of currencies that actually appear in the book."""
    seen = {c for c in currencies if c}
    ordered = [c for c in CURRENCY_ORDER if c in seen]
    rest = sorted(seen - set(CURRENCY_ORDER))
    return ordered + rest
