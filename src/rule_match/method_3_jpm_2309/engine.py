"""Apply Method_3_JPM_2309 to a step-1 PortfolioResult. Does not re-fetch market data.

Linear cash-equity book only. This module must not import method_1 or method_2.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Iterable

from get_portfolio.models import PortfolioResult, UnderlyingMetrics, normalize_industrial
from rule_match.method_3_jpm_2309 import config as cfg
from rule_match.method_3_jpm_2309.config import (
    CURRENCY_ORDER,
    METHOD_ID,
    parameters_used,
)
from rule_match.method_3_jpm_2309.formulas import (
    assemble_R_i,
    capped_rules_amount,
    cap_factors_for_mbar,
    cn_country_factor,
    hv_as_decimal,
    industry_factor,
    issuer_factor,
    issuer_stress_loss,
    lean_factor,
    linear_H,
    linear_baseline,
    liquidity_lookup,
    mkt_cap_usd_bn,
    ownership_lookup,
    portfolio_market_stress_loss,
    stress_fallback_h,
    vol_factor,
)
from rule_match.method_3_jpm_2309.models import M3CurrencyTotal, M3NameResult, M3Result


def residual_side(net_signed_shares: float) -> str:
    if net_signed_shares > 0:
        return "long"
    if net_signed_shares < 0:
        return "short"
    return "flat"


def issuer_key_for(u: UnderlyingMetrics) -> str:
    """Stable issuer key. Book has no dedicated issuer id → canonical_id."""
    return (u.canonical_id or "").strip() or "unknown"


def _currency_sort_key(ccy: str) -> tuple[int, str]:
    if ccy in CURRENCY_ORDER:
        return (CURRENCY_ORDER.index(ccy), ccy)
    return (len(CURRENCY_ORDER), ccy or "")


def present_currencies(currencies: Iterable[str]) -> list[str]:
    seen = {c for c in currencies if c}
    ordered = [c for c in CURRENCY_ORDER if c in seen]
    rest = sorted(seen - set(CURRENCY_ORDER))
    return ordered + rest


def _abs_e(u: UnderlyingMetrics) -> float | None:
    if u.signed_mv is None or not math.isfinite(float(u.signed_mv)):
        return None
    return abs(float(u.signed_mv))


def _resolve_hv_field(hv_window: str) -> str:
    key = (hv_window or cfg.HV_WINDOW_DEFAULT).strip().lower()
    field = cfg.HV_FIELD_BY_WINDOW.get(key)
    if field is None:
        raise ValueError(
            f"Unsupported HV window {hv_window!r}; "
            f"expected one of {sorted(set(cfg.HV_FIELD_BY_WINDOW))}."
        )
    return field


def _hv_from_underlying(u: UnderlyingMetrics, hv_field: str) -> float | None:
    raw = getattr(u, hv_field, None)
    # Fall back to vol aliases for 20/60 when hv20/hv60 unset but vol20/vol60 present.
    if raw is None and hv_field == "hv20":
        raw = u.vol20
    if raw is None and hv_field == "hv60":
        raw = u.vol60
    return hv_as_decimal(raw if raw is None else float(raw))


def _d_i(u: UnderlyingMetrics) -> tuple[float | None, bool, list[str]]:
    """Liquidity days from ADV20. Prefer s_lq_days20 when it matches |Q|/ADV20."""
    flags: list[str] = []
    abs_q = abs(float(u.net_signed_shares or 0.0))
    adv = u.adv20
    adv_bad = (
        adv is None
        or (isinstance(adv, float) and not math.isfinite(adv))
        or float(adv) <= 0
    )
    if adv_bad:
        reason = u.adv20_error or "missing or non-positive ADV20"
        flags.append(f"unusable ADV20: {reason}")
        return None, True, flags
    d_from_adv = abs_q / float(adv)
    d_stored = u.s_lq_days20
    if (
        d_stored is not None
        and math.isfinite(float(d_stored))
        and abs(float(d_stored) - d_from_adv) > 1e-6 * max(1.0, d_from_adv)
    ):
        flags.append(
            f"s_lq_days20={d_stored} differs from |Q|/ADV20={d_from_adv}; using |Q|/ADV20"
        )
    return d_from_adv, False, flags


def _o_i(u: UnderlyingMetrics) -> tuple[float | None, bool, list[str]]:
    """Ownership in percent: 100 * |Q| / O. Prefer recompute; s_ownership is a fraction."""
    flags: list[str] = []
    abs_q = abs(float(u.net_signed_shares or 0.0))
    shares = u.shares_outstanding
    shares_bad = (
        shares is None
        or (isinstance(shares, float) and not math.isfinite(shares))
        or float(shares) <= 0
    )
    if shares_bad:
        # Try s_ownership fraction if present.
        if u.s_ownership is not None and math.isfinite(float(u.s_ownership)) and float(u.s_ownership) >= 0:
            return 100.0 * float(u.s_ownership), False, flags
        flags.append("missing or non-positive shares outstanding")
        return None, True, flags
    o = 100.0 * abs_q / float(shares)
    if u.s_ownership is not None and math.isfinite(float(u.s_ownership)):
        expected_frac = abs_q / float(shares)
        if abs(float(u.s_ownership) - expected_frac) > 1e-6 * max(1e-12, expected_frac):
            flags.append(
                f"s_ownership={u.s_ownership} differs from |Q|/O={expected_frac}; using |Q|/O"
            )
    return o, False, flags


def _fx_for_sleeve(
    currency: str,
    nmv: float,
    *,
    margin_currency: str,
    fx_rates: dict[str, float],
) -> tuple[float | None, float | None, str, list[str]]:
    """Return (R_FX_local_or_zero, R_FX_margin, status, notes).

    After same-currency equity IM, a foreign sleeve with a schedule factor
    always adds the local FX add-on R_FX = f_c × |Z_c| into Combined_Req
    (same currency as the sleeve). An explicit FX rate is optional and only
    used to report the margin-currency equivalent f_c × X_c × |Z_c|; it is
    not required to apply the local add-on, and X=1 is never assumed.
    Margin-currency sleeves have R_FX = 0. Unlisted or crossed-out currencies
    have no factor, so the add-on is not applied.
    """
    notes: list[str] = []
    c = (currency or "").strip().upper()
    m = (margin_currency or "").strip().upper() or cfg.MARGIN_CURRENCY_DEFAULT
    z = float(nmv or 0.0)
    if c == m:
        return 0.0, 0.0, "margin_currency", notes
    if abs(z) == 0.0:
        return 0.0, 0.0, "zero_net", notes
    factor = cfg.fx_factor_for(c)
    if factor is None:
        notes.append(
            f"{c}: currency is unlisted/crossed-out on the FX schedule; "
            "FX factor unavailable — local add-on not applied."
        )
        return None, None, "unlisted_schedule", notes
    r_local = factor * abs(z)
    rates = {k.upper(): float(v) for k, v in (fx_rates or {}).items()}
    if c not in rates:
        notes.append(
            f"{c}: R_FX local = {factor:.0%} × |NMV| added to Combined_Req. "
            f"Margin-ccy equivalent omitted — no explicit FX rate to {m} "
            f"(do not assume X=1)."
        )
        return r_local, None, "local_only", notes
    x = rates[c]
    if not math.isfinite(x) or x <= 0:
        notes.append(
            f"{c}: R_FX local = {factor:.0%} × |NMV| added to Combined_Req. "
            f"FX rate to {m} is non-positive or non-finite; margin-ccy equivalent unusable."
        )
        return r_local, None, "local_only", notes
    r_margin = factor * x * abs(z)
    notes.append(
        f"{c}: R_FX local = {factor:.0%} × |NMV|; margin-ccy equivalent uses X={x}."
    )
    return r_local, r_margin, "ok", notes


def _apply_currency_book(
    currency: str,
    rows: list[UnderlyingMetrics],
    *,
    margin_currency: str,
    hv_window: str,
    fx_rates: dict[str, float],
) -> tuple[list[M3NameResult], M3CurrencyTotal]:
    hv_field = _resolve_hv_field(hv_window)
    ok_u = [u for u in rows if u.status == "ok" and _abs_e(u) is not None]
    err_u = [u for u in rows if u not in ok_u]
    notes: list[str] = []

    gmv = float(sum(_abs_e(u) or 0.0 for u in ok_u))
    nmv = float(sum(float(u.signed_mv or 0.0) for u in ok_u))
    g_zero = gmv <= 0.0

    # Portfolio lean and vbar
    if g_zero:
        lean_n = 0.0
        vbar = 0.0
        notes.append(f"{currency}: G=0 — exposure-ratio add-ons set to zero.")
    else:
        lean_n = 100.0 * abs(nmv) / gmv
        # Gross-exposure-weighted vol in percent.
        hv_weight_sum = 0.0
        hv_notional = 0.0
        for u in ok_u:
            v = _hv_from_underlying(u, hv_field)
            ae = _abs_e(u) or 0.0
            if v is None:
                notes.append(f"{u.canonical_id}: missing {hv_field}; excluded from vbar.")
                continue
            hv_weight_sum += ae * v
            hv_notional += ae
        vbar = (100.0 * hv_weight_sum / hv_notional) if hv_notional > 0 else 0.0
        if hv_notional <= 0 and ok_u:
            notes.append(f"{currency}: no usable HV for vbar; a_vol=0.")

    a_vol = 0.0 if g_zero else vol_factor(vbar)
    a_lean = 0.0 if g_zero else lean_factor(lean_n)

    # Side-weighted market cap (USD bn)
    long_cap_w = 0.0
    long_cap_n = 0.0
    short_cap_w = 0.0
    short_cap_n = 0.0
    for u in ok_u:
        ae = _abs_e(u) or 0.0
        e = float(u.signed_mv or 0.0)
        bn, err = mkt_cap_usd_bn(u.mkt_cap, u.mkt_cap_currency)
        if bn is None:
            if ae > 0:
                notes.append(f"{u.canonical_id}: excluded from side-weighted mkt cap ({err}).")
            continue
        if e > 0:
            long_cap_w += ae * bn
            long_cap_n += ae
        elif e < 0:
            short_cap_w += ae * bn
            short_cap_n += ae
    mbar_long = (long_cap_w / long_cap_n) if long_cap_n > 0 else None
    mbar_short = (short_cap_w / short_cap_n) if short_cap_n > 0 else None
    long_caps = cap_factors_for_mbar(mbar_long) if mbar_long is not None else None
    short_caps = cap_factors_for_mbar(mbar_short) if mbar_short is not None else None
    if long_cap_n > 0 and long_caps is None:
        notes.append(f"{currency}: long side has exposure but no usable USD mkt cap; no long cap charge.")
    if short_cap_n > 0 and short_caps is None:
        notes.append(f"{currency}: short side has exposure but no usable USD mkt cap; no short cap charge.")

    # Concentration groups (net C_g = 100 * |sum e| / G)
    issuer_net: dict[str, float] = defaultdict(float)
    issuer_gross: dict[str, float] = defaultdict(float)
    industry_net: dict[str, float] = defaultdict(float)
    industry_members: dict[str, list[str]] = defaultdict(list)
    cn_net = 0.0
    group_rows: list[dict] = []

    for u in ok_u:
        e = float(u.signed_mv or 0.0)
        ae = abs(e)
        ik = issuer_key_for(u)
        issuer_net[ik] += e
        issuer_gross[ik] += ae
        ind = normalize_industrial(u.industrial)
        if ind:
            industry_net[ind] += e
            industry_members[ind].append(u.canonical_id)
        else:
            notes.append(
                f"{u.canonical_id}: missing industry — no industry concentration charge for this name."
            )
        country = cfg.parent_country_for(u.market, u.exchange_region)
        if country == "CN":
            cn_net += e

    issuer_factor_by_key: dict[str, float] = {}
    for ik, net_e in issuer_net.items():
        c_net = 0.0 if g_zero else 100.0 * abs(net_e) / gmv
        c_gross = 0.0 if g_zero else 100.0 * issuer_gross[ik] / gmv
        a_iss = 0.0 if g_zero else issuer_factor(c_net)
        issuer_factor_by_key[ik] = a_iss
        group_rows.append(
            {
                "group_type": "issuer",
                "group_id": ik,
                "net_concentration_pct": c_net,
                "gross_concentration_pct": c_gross,
                "factor": a_iss,
            }
        )

    industry_factor_by_key: dict[str, float] = {}
    for ind, net_e in industry_net.items():
        c_net = 0.0 if g_zero else 100.0 * abs(net_e) / gmv
        a_ind = 0.0 if g_zero else industry_factor(c_net)
        industry_factor_by_key[ind] = a_ind
        group_rows.append(
            {
                "group_type": "industry",
                "group_id": ind,
                "net_concentration_pct": c_net,
                "gross_concentration_pct": (
                    0.0
                    if g_zero
                    else 100.0
                    * sum(_abs_e(u) or 0.0 for u in ok_u if normalize_industrial(u.industrial) == ind)
                    / gmv
                ),
                "factor": a_ind,
                "members": list(industry_members[ind]),
            }
        )

    cn_conc = 0.0 if g_zero else 100.0 * abs(cn_net) / gmv
    a_cn = 0.0 if g_zero else cn_country_factor(cn_conc)
    group_rows.append(
        {
            "group_type": "country",
            "group_id": "CN",
            "net_concentration_pct": cn_conc,
            "gross_concentration_pct": None,
            "factor": a_cn,
            "note": "Only CN attracts a country concentration charge in this universe.",
        }
    )

    name_rows: list[M3NameResult] = []
    baseline_total = 0.0
    rules_total = 0.0

    for u in ok_u:
        flags: list[str] = []
        name_notes: list[str] = []
        e = float(u.signed_mv or 0.0)
        ae = abs(e)
        country = cfg.parent_country_for(u.market, u.exchange_region)
        if country is None:
            flags.append(
                f"unrecognized parent country for market={u.market!r} "
                f"region={u.exchange_region!r}; using default shock "
                f"{cfg.DEFAULT_BASELINE_SHOCK:.0%}"
            )
        shock = cfg.baseline_shock_for(country)
        B_i = linear_baseline(ae, shock)
        baseline_total += B_i

        d_i, d_missing, d_flags = _d_i(u)
        flags.extend(d_flags)
        a_liq, liq_stress, liq_flags = liquidity_lookup(d_i, missing=d_missing)
        flags.extend(liq_flags)

        o_i, o_missing, o_flags = _o_i(u)
        flags.extend(o_flags)
        a_own, own_stress, own_flags = ownership_lookup(o_i, missing=o_missing)
        flags.extend(own_flags)

        # Market-cap factor by sign of E_i
        a_cap = 0.0
        bn, cap_err = mkt_cap_usd_bn(u.mkt_cap, u.mkt_cap_currency)
        if e > 0:
            if long_caps is None:
                if cap_err:
                    flags.append(f"market-cap factor skipped ({cap_err})")
                else:
                    flags.append("market-cap factor skipped (no usable long-side Mbar)")
            else:
                a_cap = long_caps[0]
        elif e < 0:
            if short_caps is None:
                if cap_err:
                    flags.append(f"market-cap factor skipped ({cap_err})")
                else:
                    flags.append("market-cap factor skipped (no usable short-side Mbar)")
            else:
                a_cap = short_caps[1]
        else:
            # Flat after netting: B_i=0; no cap charge. Delta-neutral blend N/A on net book.
            a_cap = 0.0

        ik = issuer_key_for(u)
        a_issuer = issuer_factor_by_key.get(ik, 0.0)
        ind = normalize_industrial(u.industrial)
        if ind:
            a_industry = industry_factor_by_key.get(ind, 0.0)
        else:
            a_industry = 0.0
            name_notes.append("no industry charge (blank industrial)")

        a_country = a_cn if country == "CN" else 0.0

        R_i = assemble_R_i(
            B_i,
            a_liq=a_liq,
            a_own=a_own,
            a_cap=a_cap,
            a_vol=a_vol,
            a_lean=a_lean,
            a_issuer=a_issuer,
            a_industry=a_industry,
            a_country=a_country,
        )
        D_h = stress_fallback_h([liq_stress, own_stress])
        D_i = linear_H(ae, D_h)
        K_i = linear_H(ae, 1.0)
        rules_i = capped_rules_amount(R_i, D_i, K_i)
        rules_total += rules_i

        hv_used = _hv_from_underlying(u, hv_field)
        name_rows.append(
            M3NameResult(
                canonical_id=u.canonical_id,
                issuer_key=ik,
                market=u.market,
                parent_country=country,
                trading_currency=currency,
                residual_side=residual_side(u.net_signed_shares),
                net_signed_shares=u.net_signed_shares,
                abs_net_shares=u.abs_net_shares,
                used_as_of=u.used_as_of,
                close=u.close,
                signed_mv=u.signed_mv,
                abs_e=ae,
                industrial=ind or None,
                adv20=u.adv20,
                d_i=d_i,
                shares_outstanding=u.shares_outstanding,
                o_i=o_i,
                hv_used=hv_used,
                hv_field=hv_field,
                mkt_cap=u.mkt_cap,
                mkt_cap_currency=u.mkt_cap_currency,
                mkt_cap_usd_bn=bn,
                baseline_shock=shock,
                B_i=B_i,
                a_liq=a_liq,
                a_own=a_own,
                a_cap=a_cap,
                a_vol=a_vol,
                a_lean=a_lean,
                a_issuer=a_issuer,
                a_industry=a_industry,
                a_country=a_country,
                R_i=R_i,
                D_i=D_i,
                K_i=K_i,
                rules_i=rules_i,
                im=None,  # filled after stress/FX at sleeve level allocation below
                im_pct_of_abs_e=None,
                flags=flags,
                status="ok",
                notes=name_notes + list(u.notes or []),
            )
        )

    for u in err_u:
        name_rows.append(
            M3NameResult(
                canonical_id=u.canonical_id,
                issuer_key=issuer_key_for(u),
                market=u.market,
                parent_country=cfg.parent_country_for(u.market, u.exchange_region),
                trading_currency=currency,
                residual_side=residual_side(u.net_signed_shares or 0.0),
                net_signed_shares=u.net_signed_shares,
                abs_net_shares=u.abs_net_shares,
                used_as_of=u.used_as_of,
                close=u.close,
                signed_mv=u.signed_mv,
                abs_e=_abs_e(u),
                industrial=normalize_industrial(u.industrial) or None,
                adv20=u.adv20,
                d_i=u.s_lq_days20,
                shares_outstanding=u.shares_outstanding,
                o_i=None,
                hv_used=_hv_from_underlying(u, hv_field),
                hv_field=hv_field,
                mkt_cap=u.mkt_cap,
                mkt_cap_currency=u.mkt_cap_currency,
                mkt_cap_usd_bn=None,
                baseline_shock=None,
                B_i=None,
                a_liq=None,
                a_own=None,
                a_cap=None,
                a_vol=None,
                a_lean=None,
                a_issuer=None,
                a_industry=None,
                a_country=None,
                R_i=None,
                D_i=None,
                K_i=None,
                rules_i=None,
                im=None,
                im_pct_of_abs_e=None,
                flags=["excluded from IM (no usable signed_mv or step-1 error)"],
                status="error",
                error=u.error or "No usable signed_mv for Method 3.",
                notes=list(u.notes or []),
            )
        )

    # Portfolio stress floor (linear book)
    exposures = [float(u.signed_mv or 0.0) for u in ok_u]
    stress_details: list[dict] = []
    f_stress = 0.0
    binding = None
    for name, spot in cfg.MARKET_SPOT_SCENARIOS:
        loss = portfolio_market_stress_loss(exposures, spot)
        stress_details.append({"scenario": name, "spot_factor": spot, "loss": loss})
        if loss > f_stress:
            f_stress = loss
            binding = name
    for zname in cfg.ZERO_PNL_SCENARIOS:
        stress_details.append({"scenario": zname, "spot_factor": 1.0, "loss": 0.0})
    # Issuer default / rally — one run per issuer key
    by_issuer_exp: dict[str, float] = defaultdict(float)
    for u in ok_u:
        by_issuer_exp[issuer_key_for(u)] += float(u.signed_mv or 0.0)
    for ik, exp in by_issuer_exp.items():
        for label, spot in (
            (f"issuer_default:{ik}", cfg.ISSUER_DEFAULT_SPOT),
            (f"issuer_rally:{ik}", cfg.ISSUER_RALLY_SPOT),
        ):
            loss = issuer_stress_loss(exp, spot)
            stress_details.append({"scenario": label, "spot_factor": spot, "loss": loss, "issuer": ik})
            if loss > f_stress:
                f_stress = loss
                binding = label

    R_rules = float(rules_total) if ok_u else (0.0 if not rows else None)
    if R_rules is None:
        R_equity = None
    else:
        R_equity = max(R_rules, f_stress)

    r_fx, r_fx_m, fx_status, fx_notes = _fx_for_sleeve(
        currency, nmv, margin_currency=margin_currency, fx_rates=fx_rates
    )
    notes.extend(fx_notes)

    if R_equity is None:
        combined = None
    elif r_fx is None:
        # Unlisted/crossed-out schedule: no factor, so Combined_Req = equity only.
        combined = R_equity
        notes.append(
            f"{currency}: Combined_Req excludes FX (status={fx_status}); equity IM only."
        )
    else:
        combined = R_equity + r_fx

    # Allocate name-level IM: rules_i, then scale so sum matches R_equity when stress binds,
    # then FX is sleeve-level only (not pushed into names).
    ok_names = [n for n in name_rows if n.status == "ok" and n.rules_i is not None]
    if ok_names and R_equity is not None:
        rules_sum = sum(n.rules_i or 0.0 for n in ok_names)
        if R_equity > rules_sum + 1e-12 and rules_sum > 0:
            scale = R_equity / rules_sum
            for n in ok_names:
                n.im = (n.rules_i or 0.0) * scale
                n.flags.append(
                    f"scaled by {scale:.6g} so name IM sum equals max(R_rules, F_stress)"
                )
        elif R_equity > rules_sum + 1e-12 and rules_sum == 0 and gmv > 0:
            # Stress binds with zero rules (unusual); allocate by |E|.
            for n in ok_names:
                n.im = R_equity * ((n.abs_e or 0.0) / gmv)
                n.flags.append("allocated F_stress by |E| (R_rules=0)")
        else:
            for n in ok_names:
                n.im = n.rules_i
        for n in ok_names:
            n.im_pct_of_abs_e = (n.im / n.abs_e) if (n.im is not None and n.abs_e) else None

    if err_u:
        notes.append(
            f"{currency}: {len(err_u)} name(s) excluded from IM "
            f"({', '.join(u.canonical_id for u in err_u)})."
        )

    vs_gmv = (combined / gmv) if (combined is not None and gmv > 0) else None
    name_rows.sort(key=lambda r: r.canonical_id)
    total = M3CurrencyTotal(
        trading_currency=currency,
        n_names=len(name_rows),
        n_ok=len([n for n in name_rows if n.status == "ok"]),
        n_error=len(err_u),
        gmv=gmv if ok_u else (0.0 if not rows else None),
        nmv=nmv if ok_u else None,
        lean_n=lean_n if ok_u else None,
        vbar=vbar if ok_u else None,
        mbar_long=mbar_long,
        mbar_short=mbar_short,
        a_vol=a_vol if ok_u else None,
        a_lean=a_lean if ok_u else None,
        cn_concentration=cn_conc if ok_u else None,
        baseline_total=baseline_total if ok_u else None,
        R_rules=R_rules,
        F_stress=f_stress if ok_u else None,
        R_equity=R_equity,
        R_FX=r_fx,
        R_FX_margin_ccy=r_fx_m,
        fx_status=fx_status,
        margin_currency=(margin_currency or cfg.MARGIN_CURRENCY_DEFAULT).upper(),
        combined_req=combined,
        combined_req_vs_gmv=vs_gmv,
        stress_binding=binding,
        notes=notes,
        stress_details=stress_details,
        group_concentrations=group_rows,
    )
    return name_rows, total


def apply_method_3_jpm_2309(
    portfolio: PortfolioResult,
    *,
    margin_currency: str | None = None,
    hv_window: str | None = None,
    fx_rates: dict[str, float] | None = None,
) -> M3Result:
    """Consume a step-1 PortfolioResult; do not re-fetch market data."""
    m = (margin_currency or cfg.MARGIN_CURRENCY_DEFAULT).strip().upper()
    hv = hv_window or cfg.HV_WINDOW_DEFAULT
    rates = dict(cfg.FX_RATES_TO_MARGIN)
    if fx_rates:
        rates.update(fx_rates)

    names: list[M3NameResult] = []
    by_ccy: dict[str, M3CurrencyTotal] = {}
    grouped: dict[str, list[UnderlyingMetrics]] = defaultdict(list)
    for u in portfolio.underlyings:
        grouped[u.trading_currency or ""].append(u)

    for ccy, rows in grouped.items():
        book_names, total = _apply_currency_book(
            ccy, rows, margin_currency=m, hv_window=hv, fx_rates=rates
        )
        names.extend(book_names)
        by_ccy[ccy] = total

    names.sort(key=lambda r: (_currency_sort_key(r.trading_currency), r.canonical_id))
    by_ccy = dict(sorted(by_ccy.items(), key=lambda kv: _currency_sort_key(kv[0])))
    currencies = [c for c in by_ccy if c]
    return M3Result(
        method_id=METHOD_ID,
        names=names,
        by_currency=by_ccy,
        mixed_currency=len(currencies) > 1,
        currencies=currencies,
        parameters=parameters_used(),
        margin_currency=m,
        cross_currency_note=cfg.CURRENCY_RULE,
    )


def currency_sort_key(ccy: str) -> tuple[int, str]:
    return _currency_sort_key(ccy)
