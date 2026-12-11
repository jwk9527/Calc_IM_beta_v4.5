"""Apply Method_5_HSB_2025 to a step-1 PortfolioResult. Does not re-fetch market data.

This module must not import method_1 / method_2 / method_3 / method_4.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any, Iterable

from get_portfolio.models import PortfolioResult, UnderlyingMetrics
from rule_match.method_5_hsb2025 import config as cfg
from rule_match.method_5_hsb2025.config import (
    CURRENCY_ORDER,
    METHOD_ID,
    parameters_used,
)
from rule_match.method_5_hsb2025.formulas import (
    allocate_by_gmv,
    fx_base_charge,
    fx_liq_charge,
    hv_as_decimal,
    issuer_multiplier,
    liq_addon_amount,
    liq_volume,
    mkt_cap_usd,
    neutral_directional,
    parse_fx_per_usd,
    pos,
    to_base,
    truthy_flag,
    vol_addon_amount,
)
from rule_match.method_5_hsb2025.models import (
    M5CurrencyTotal,
    M5FxRow,
    M5NameResult,
    M5Result,
    M5UncoveredRow,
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


def resolve_country_of_risk(u: UnderlyingMetrics) -> tuple[str | None, list[str]]:
    notes: list[str] = []
    raw = _attr(u, "parent_country", None)
    canon = cfg.canonical_country(None if raw is None else str(raw))
    if canon is None and raw is not None and str(raw).strip():
        notes.append(
            f"{u.canonical_id}: unknown parent_country={raw!r}; "
            "excluded from rated country groups"
        )
        return None, notes
    if canon is None:
        # Try market / region aliases
        canon = cfg.canonical_country(u.market) or cfg.canonical_country(u.exchange_region)
        if canon is None:
            notes.append(
                f"{u.canonical_id}: missing Country of Risk; excluded from rated groups"
            )
    return canon, notes


def _resolve_fx(u: UnderlyingMetrics) -> float | None:
    return parse_fx_per_usd(_attr(u, "FX_perUSD", None), trading_currency=u.trading_currency or "")


def _read_stress_enabled(portfolio: PortfolioResult) -> bool:
    """Optional. Prefer meta/parameters; else first truthy name-level M5_stress_flag / stress_enabled."""
    params = portfolio.parameters or {}
    for key in ("M5_stress_flag", "stress_enabled", "m5_stress_flag"):
        if key in params and params.get(key) is not None and str(params.get(key)).strip() != "":
            return truthy_flag(params.get(key))
    for u in portfolio.underlyings:
        for key in ("M5_stress_flag", "stress_enabled"):
            val = _attr(u, key, None)
            if val is None or val == "":
                continue
            if truthy_flag(val):
                return True
            # explicit 0 on a name still counts as "provided"; keep scanning for any truthy
    # If any name column exists and all are falsey → OFF
    saw_col = False
    for u in portfolio.underlyings:
        for key in ("M5_stress_flag", "stress_enabled"):
            if hasattr(u, key) and _attr(u, key, None) not in (None, ""):
                saw_col = True
    if saw_col:
        return False
    return cfg.STRESS_ENABLED_DEFAULT


def _read_net_equity(portfolio: PortfolioResult) -> tuple[float | None, list[str]]:
    notes: list[str] = []
    params = portfolio.parameters or {}
    raw = params.get("Net_Equity", params.get("net_equity"))
    if raw is not None and str(raw).strip() != "":
        try:
            val = float(raw)
            if math.isfinite(val):
                return val, notes
        except (TypeError, ValueError):
            notes.append(f"Net_Equity meta value {raw!r} is not numeric; issuer-50% carve skipped")
            return None, notes
    # Optional column on underlyings / lots: first non-null
    for u in portfolio.underlyings:
        col = _attr(u, "Net_Equity", None)
        if col is None:
            col = _attr(u, "net_equity", None)
        if col is None or col == "":
            continue
        try:
            val = float(col)
        except (TypeError, ValueError):
            continue
        if math.isfinite(val):
            notes.append("Net_Equity taken from first non-null name column")
            return val, notes
    notes.append("Net_Equity missing; issuer-50% Net Equity uncovered test skipped")
    return None, notes


def _read_base_currency(portfolio: PortfolioResult) -> str:
    params = portfolio.parameters or {}
    raw = params.get("base_currency") or params.get("Base_Currency") or cfg.DEFAULT_BASE_CURRENCY
    text = str(raw).strip().upper()
    return text or cfg.DEFAULT_BASE_CURRENCY


class _Pos:
    __slots__ = (
        "u",
        "country",
        "base_group",
        "sector",
        "sector_unknown",
        "fx",
        "p_i",  # original Position MV (abs)
        "signed_mv",
        "covered_p",
        "uncovered_p",
        "uncovered_reasons",
        "g_i",
        "side_sign",
        "notes",
        "flags",
        "n_alloc",
        "d_alloc",
        "sector_alloc",
        "country_alloc",
        "vol_amt",
        "issuer_alloc",
        "liq_amt",
        "lv",
        "sigma",
        "flag_3pct",
    )

    def __init__(self, u: UnderlyingMetrics):
        self.u = u
        self.country, cnotes = resolve_country_of_risk(u)
        self.base_group = cfg.base_group_for(self.country)
        sector, unknown = cfg.map_industrial(_attr(u, "industrial", None))
        self.sector = sector
        self.sector_unknown = unknown
        self.fx = _resolve_fx(u)
        smv = float(u.signed_mv) if u.signed_mv is not None and math.isfinite(float(u.signed_mv)) else 0.0
        self.signed_mv = smv
        self.p_i = abs(smv)
        self.covered_p = self.p_i
        self.uncovered_p = 0.0
        self.uncovered_reasons: list[str] = []
        self.g_i = self.p_i
        self.side_sign = 1.0 if smv > 0 else (-1.0 if smv < 0 else 0.0)
        self.notes = list(cnotes)
        self.flags: list[str] = []
        if unknown:
            raw_ind = _attr(u, "industrial", None)
            self.notes.append(
                f"{u.canonical_id}: unknown/blank industrial={raw_ind!r}; "
                f"sector bucket={sector!r} at {cfg.UNKNOWN_SECTOR_RATE:.0%} sector rate"
            )
        self.n_alloc = 0.0
        self.d_alloc = 0.0
        self.sector_alloc = 0.0
        self.country_alloc = 0.0
        self.vol_amt = 0.0
        self.issuer_alloc = 0.0
        self.liq_amt = 0.0
        self.lv = None
        self.sigma = hv_as_decimal(_attr(u, cfg.HV_FIELD, None))
        self.flag_3pct = truthy_flag(_attr(u, "Uncovered_3pct_flag", 0))


def _apply_carve(row: _Pos, amount: float, reason: str) -> float:
    carve_amt = min(max(float(amount), 0.0), float(row.covered_p))
    if carve_amt <= 0:
        return 0.0
    row.covered_p -= carve_amt
    row.uncovered_p += carve_amt
    row.uncovered_reasons.append(reason)
    row.flags.append(f"uncovered:{reason}")
    return carve_amt


def _issuer_key(row: _Pos) -> str:
    """DR pair id when flagged; else canonical_id. Does not scale by DR_ratio."""
    flag = truthy_flag(_attr(row.u, "DR_hedge_flag", 0))
    pair = _attr(row.u, "DR_pair_id", None)
    if flag and pair is not None and str(pair).strip():
        return str(pair).strip()
    return row.u.canonical_id


def _equity_portfolio_gmv_usd(rows: list[_Pos]) -> tuple[float, list[str]]:
    """Sum original |Position MV| in USD across ok names that have FX_perUSD."""
    notes: list[str] = []
    total = 0.0
    for row in rows:
        if row.fx is None:
            notes.append(
                f"{row.u.canonical_id}: missing FX_perUSD; excluded from USD EquityPortfolioGMV "
                "and position >10% carve (no invented FX)"
            )
            continue
        total += to_base(row.p_i, row.fx)
    return total, notes


def _run_uncovered_3pct(rows: list[_Pos]) -> None:
    for row in rows:
        if row.flag_3pct and row.covered_p > 0:
            _apply_carve(row, row.covered_p, "cross_broker_3pct_flag")


def _run_uncovered_position_10pct(
    rows: list[_Pos],
    *,
    portfolio_gmv_usd: float,
) -> None:
    """Single listing (canonical_id) vs whole equity-portfolio GMV in USD."""
    if portfolio_gmv_usd <= 0:
        return
    threshold_usd = cfg.POSITION_GMV_SHARE_TRIGGER * portfolio_gmv_usd
    for row in rows:
        if row.fx is None:
            continue  # noted in _equity_portfolio_gmv_usd; do not fabricate FX
        if row.covered_p <= 0:
            continue
        p_usd = to_base(row.p_i, row.fx)
        excess_usd = pos(p_usd - threshold_usd)
        if excess_usd <= 0:
            continue
        excess_local = excess_usd * float(row.fx)
        _apply_carve(row, excess_local, "position_gt_10pct_gmv")


def _run_uncovered_issuer_50pct(
    rows: list[_Pos],
    *,
    net_equity: float | None,
    portfolio_notes: list[str],
) -> None:
    if net_equity is None:
        return  # note already recorded at portfolio level
    if not math.isfinite(float(net_equity)):
        portfolio_notes.append("Net_Equity not finite; issuer-50% carve skipped")
        return

    by_issuer: dict[str, list[_Pos]] = defaultdict(list)
    for row in rows:
        by_issuer[_issuer_key(row)].append(row)

    for issuer, group in by_issuer.items():
        convertible: list[_Pos] = []
        net_usd = 0.0
        for r in group:
            if r.fx is None:
                portfolio_notes.append(
                    f"{r.u.canonical_id}: missing FX_perUSD; excluded from issuer-50% "
                    f"Net Equity test for issuer={issuer!r}"
                )
                continue
            smv = float(r.u.signed_mv) if r.u.signed_mv is not None and math.isfinite(float(r.u.signed_mv)) else (
                r.side_sign * r.p_i
            )
            net_usd += to_base(smv, r.fx)
            convertible.append(r)
        if not convertible:
            continue
        excess_usd = pos(abs(net_usd) - cfg.ISSUER_NET_EQUITY_TRIGGER * float(net_equity))
        if excess_usd <= 0:
            continue
        weights = []
        for r in convertible:
            if r.covered_p <= 0 or r.fx is None:
                weights.append(0.0)
            else:
                weights.append(to_base(r.covered_p, r.fx))
        wsum = sum(weights)
        if wsum <= 0:
            continue
        for r, w in zip(convertible, weights):
            if w <= 0:
                continue
            share_usd = excess_usd * (w / wsum)
            share_local = share_usd * float(r.fx)
            _apply_carve(r, share_local, "issuer_gt_50pct_net_equity")


def _run_uncovered_small_issuer(
    rows: list[_Pos],
    *,
    gmv: float,
) -> None:
    """Small-issuer bucket still uses this sleeve's GMV (unchanged denominator)."""
    if gmv <= 0:
        return
    small: list[_Pos] = []
    for row in rows:
        mc = mkt_cap_usd(
            row.u.mkt_cap,
            row.u.mkt_cap_currency,
            row.u.trading_currency or "",
            row.fx,
        )
        if mc is None:
            if row.u.mkt_cap is None:
                row.notes.append(
                    f"{row.u.canonical_id}: missing mkt_cap; excluded from small-issuer set"
                )
            else:
                row.notes.append(
                    f"{row.u.canonical_id}: cannot convert mkt_cap to USD; "
                    "excluded from small-issuer set"
                )
            continue
        if mc < cfg.SMALL_ISSUER_MKT_CAP_USD and row.covered_p > 0:
            small.append(row)
    s = sum(r.covered_p for r in small)
    if s > cfg.SMALL_ISSUER_GMV_SHARE_TRIGGER * gmv and s > 0:
        excess = s - cfg.SMALL_ISSUER_GMV_SHARE_TRIGGER * gmv
        for r in small:
            share = (r.covered_p / s) * excess
            _apply_carve(r, share, "small_issuer_gt_15pct_gmv")


def _apply_issuer_concentration_cross_sleeve(
    rows: list[_Pos],
    *,
    portfolio_notes: list[str],
) -> None:
    """§2.7 issuer concentration across sleeves in USD, allocate add-on back to local."""
    by_issuer: dict[str, list[_Pos]] = defaultdict(list)
    for r in rows:
        if r.covered_p <= 0:
            continue
        if r.fx is None:
            portfolio_notes.append(
                f"{r.u.canonical_id}: missing FX_perUSD; excluded from §2.7 issuer concentration"
            )
            r.issuer_alloc = 0.0
            continue
        by_issuer[_issuer_key(r)].append(r)

    issuer_nets: dict[str, float] = {}
    for issuer, group in by_issuer.items():
        n_j = 0.0
        for r in group:
            n_j += r.side_sign * to_base(r.covered_p, r.fx)
        issuer_nets[issuer] = n_j
    T = sum(abs(n) for n in issuer_nets.values())

    for issuer, group in by_issuer.items():
        n_j = issuer_nets[issuer]
        w_j = (abs(n_j) / T) if T > 0 else 0.0
        m_j = issuer_multiplier(w_j, n_j) if T > 0 else 0.0
        b_usd_parts: list[float] = []
        g_usd_parts: list[float] = []
        for r in group:
            b_local = r.n_alloc + r.d_alloc + r.sector_alloc + r.country_alloc + r.vol_amt
            b_usd_parts.append(to_base(b_local, r.fx))
            g_usd_parts.append(to_base(r.covered_p, r.fx))
        b_j = sum(b_usd_parts)
        m_issuer_j = b_j * m_j
        g_sum = sum(g_usd_parts)
        for r, g_i_usd in zip(group, g_usd_parts):
            m_i_usd = allocate_by_gmv(m_issuer_j, g_i_usd, g_sum)
            r.issuer_alloc = m_i_usd * float(r.fx)


def _compute_sleeve_components(rows: list[_Pos], *, currency: str) -> None:
    """Fill N+D, sector, country, vol. Issuer/liq/cap happen later."""
    ok_rows = [r for r in rows if (r.u.status or "ok") == "ok"]

    # --- Base margin by country group (covered residuals) ---
    groups: dict[str, list[_Pos]] = defaultdict(list)
    ungrouped: list[_Pos] = []
    for r in ok_rows:
        if r.covered_p <= 0:
            continue
        if r.base_group:
            groups[r.base_group].append(r)
        else:
            ungrouped.append(r)

    for r in ungrouped:
        r.notes.append(
            f"{r.u.canonical_id}: no base Country Group; neutral/directional not charged"
        )

    for g, members in groups.items():
        g_long = sum(r.covered_p for r in members if r.side_sign > 0)
        g_short = sum(r.covered_p for r in members if r.side_sign < 0)
        largest = max((r.covered_p for r in members), default=0.0)
        n_rate = cfg.NEUTRAL_RATE.get(g, 0.0)
        d_rate = cfg.DIRECTIONAL_RATE.get(g, 0.0)
        _mnv, _dv, _dg, m_n, m_d = neutral_directional(
            g_long, g_short, neutral_rate=n_rate, directional_rate=d_rate, largest_p=largest
        )
        g_sum = sum(r.covered_p for r in members)  # G_i ≈ covered P for cash equity
        for r in members:
            r.n_alloc += allocate_by_gmv(m_n, r.covered_p, g_sum)
            r.d_alloc += allocate_by_gmv(m_d, r.covered_p, g_sum)

    # --- Sector add-on (DEV only) ---
    dev_members = [r for r in ok_rows if r.base_group == "DEV" and r.covered_p > 0]
    dgmv = sum(r.covered_p for r in dev_members)
    if dgmv > 0:
        by_sector: dict[str, list[_Pos]] = defaultdict(list)
        for r in dev_members:
            sector = r.sector or cfg.UNLISTED_INDUSTRIAL_BUCKET
            by_sector[sector].append(r)
        for sector, members in by_sector.items():
            sgm = sum(r.covered_p for r in members)
            if any(r.sector_unknown for r in members):
                rate = cfg.UNKNOWN_SECTOR_RATE
            else:
                rate = cfg.SECTOR_RATE.get(sector, 0.0)
            m_s = pos(sgm - cfg.SECTOR_THRESHOLD * dgmv) * rate
            if m_s <= 0:
                continue
            g_sum = sgm
            for r in members:
                r.sector_alloc += allocate_by_gmv(m_s, r.covered_p, g_sum)

    # --- Country concentration (EM only, rated countries) ---
    # Group GMV uses §2.5 grouping (Malaysia → APAC)
    em_members = [
        r for r in ok_rows
        if r.covered_p > 0 and r.country and r.country in cfg.COUNTRY_CONC
    ]
    conc_group_gmv: dict[str, float] = defaultdict(float)
    for r in em_members:
        gname, _rate = cfg.COUNTRY_CONC[r.country]  # type: ignore[index]
        conc_group_gmv[gname] += r.covered_p
    by_country: dict[str, list[_Pos]] = defaultdict(list)
    for r in em_members:
        by_country[r.country].append(r)  # type: ignore[arg-type]
    for country, members in by_country.items():
        gname, rate = cfg.COUNTRY_CONC[country]
        cgmv = sum(r.covered_p for r in members)
        group_gmv = conc_group_gmv.get(gname, 0.0)
        m_c = pos(cgmv - cfg.COUNTRY_THRESHOLD * group_gmv) * rate
        if m_c <= 0:
            continue
        for r in members:
            r.country_alloc += allocate_by_gmv(m_c, r.covered_p, cgmv)

    # --- Vol per name ---
    for r in ok_rows:
        if r.covered_p <= 0:
            continue
        if r.sigma is None:
            r.notes.append(f"{r.u.canonical_id}: missing hv90; vol add-on = 0")
            r.vol_amt = 0.0
        else:
            r.vol_amt = vol_addon_amount(r.covered_p, r.sigma)

    # §2.7 issuer concentration is applied cross-sleeve after all sleeves finish components.


def _finalize_sleeve(
    rows: list[_Pos],
    *,
    k_t: float,
    currency: str,
) -> tuple[list[M5NameResult], M5CurrencyTotal, list[M5UncoveredRow], list[str]]:
    notes: list[str] = []
    ok_rows = [r for r in rows if (r.u.status or "ok") == "ok"]
    err_rows = [r for r in rows if (r.u.status or "ok") != "ok"]

    long_mv = sum(r.p_i for r in ok_rows if r.side_sign > 0)
    short_abs = sum(r.p_i for r in ok_rows if r.side_sign < 0)
    gmv = long_mv + short_abs
    nmv = long_mv - short_abs
    covered_long = sum(r.covered_p for r in ok_rows if r.side_sign > 0)
    covered_short = sum(r.covered_p for r in ok_rows if r.side_sign < 0)
    covered_gmv = covered_long + covered_short

    # --- Liquidity per name ---
    for r in ok_rows:
        if r.covered_p <= 0:
            continue
        adv = _attr(r.u, cfg.ADV_FIELD, None)
        abs_qty = abs(float(r.u.net_signed_shares or 0.0))
        # Scale qty roughly by covered fraction of original P
        if r.p_i > 0 and r.covered_p < r.p_i:
            abs_qty = abs_qty * (r.covered_p / r.p_i)
        r.lv = liq_volume(abs_qty, adv if adv is not None else None)
        if r.lv is None:
            r.notes.append(f"{r.u.canonical_id}: missing/zero adv90; liq add-on = 0")
            r.liq_amt = 0.0
        else:
            r.liq_amt = liq_addon_amount(
                r.covered_p,
                r.lv,
                abs_qty,
                r.u.shares_outstanding,
            )

    # --- Cap and name results ---
    name_results: list[M5NameResult] = []
    equity_im_sum = 0.0
    uncovered_im_sum = 0.0
    uncovered_out: list[M5UncoveredRow] = []

    for r in ok_rows:
        # M5b §4/§5.1: k_t applies only to pre-stress N+D; add-ons A_i are not multiplied.
        # B_j / issuer_alloc already from pre-stress N+D+sector+country+vol (liq excluded from B_j).
        # FX margin and uncovered carve charges are also outside k_t (added later / separately).
        addons = r.sector_alloc + r.country_alloc + r.vol_amt + r.issuer_alloc + r.liq_amt
        precap = k_t * (r.n_alloc + r.d_alloc) + addons
        capped = min(precap, cfg.EQUITY_RATE_CAP * r.covered_p) if r.covered_p > 0 else 0.0
        # Uncovered charge
        u_rate = cfg.UNCOVERED_LONG_RATE if r.side_sign >= 0 else cfg.UNCOVERED_SHORT_RATE
        u_im = r.uncovered_p * u_rate
        if r.uncovered_p > 0:
            uncovered_out.append(
                M5UncoveredRow(
                    canonical_id=r.u.canonical_id,
                    trading_currency=currency,
                    reason="+".join(r.uncovered_reasons) or "uncovered",
                    carved_mv=r.uncovered_p,
                    uncovered_im=u_im,
                    notes=list(r.uncovered_reasons),
                )
            )
        im = capped + u_im
        equity_im_sum += capped
        uncovered_im_sum += u_im
        abs_mv = r.p_i
        name_results.append(
            M5NameResult(
                canonical_id=r.u.canonical_id,
                market=r.u.market,
                parent_country=_attr(r.u, "parent_country", None),
                country_of_risk=r.country,
                base_group=r.base_group,
                trading_currency=currency,
                residual_side=residual_side(float(r.u.net_signed_shares or 0.0)),
                net_signed_shares=float(r.u.net_signed_shares or 0.0),
                abs_net_shares=float(r.u.abs_net_shares or abs(r.u.net_signed_shares or 0.0)),
                used_as_of=r.u.used_as_of,
                close=r.u.close,
                signed_mv=r.signed_mv,
                abs_mv=abs_mv,
                covered_mv=r.covered_p,
                uncovered_mv=r.uncovered_p,
                uncovered_im=u_im,
                sector=r.sector,
                g_i=r.covered_p,
                n_i=r.n_alloc,
                d_i=r.d_alloc,
                sector_addon=r.sector_alloc,
                country_addon=r.country_alloc,
                vol_addon=r.vol_amt,
                issuer_addon=r.issuer_alloc,
                liq_addon=r.liq_amt,
                k_t=k_t,
                precap=precap,
                im_equity_capped=capped,
                im=im,
                im_pct_of_abs=(im / abs_mv) if abs_mv > 0 else None,
                hv90=r.sigma,
                adv90=_attr(r.u, cfg.ADV_FIELD, None),
                lv=r.lv,
                fx_per_usd=r.fx,
                flags=list(r.flags),
                status="ok",
                error=None,
                notes=list(r.notes),
            )
        )

    for r in err_rows:
        name_results.append(
            M5NameResult(
                canonical_id=r.u.canonical_id,
                market=r.u.market,
                parent_country=_attr(r.u, "parent_country", None),
                country_of_risk=r.country,
                base_group=r.base_group,
                trading_currency=currency,
                residual_side=residual_side(float(r.u.net_signed_shares or 0.0)),
                net_signed_shares=float(r.u.net_signed_shares or 0.0),
                abs_net_shares=float(r.u.abs_net_shares or 0.0),
                used_as_of=r.u.used_as_of,
                close=r.u.close,
                signed_mv=r.u.signed_mv,
                abs_mv=None,
                covered_mv=None,
                uncovered_mv=None,
                uncovered_im=None,
                sector=r.sector,
                g_i=None,
                n_i=None,
                d_i=None,
                sector_addon=None,
                country_addon=None,
                vol_addon=None,
                issuer_addon=None,
                liq_addon=None,
                k_t=k_t,
                precap=None,
                im_equity_capped=None,
                im=None,
                im_pct_of_abs=None,
                hv90=None,
                adv90=None,
                lv=None,
                fx_per_usd=r.fx,
                flags=[],
                status="error",
                error=r.u.error or "underlying status != ok",
                notes=list(r.notes),
            )
        )

    combined = equity_im_sum + uncovered_im_sum
    fx_vals = [r.fx for r in ok_rows if r.fx is not None]
    sleeve_fx = fx_vals[0] if fx_vals and all(x == fx_vals[0] for x in fx_vals) else (
        fx_vals[0] if len(fx_vals) == 1 else None
    )
    if not fx_vals and currency.upper() != "USD":
        notes.append(f"{currency}: missing FX_perUSD; no USD reporting conversion for this sleeve")
    elif currency.upper() == "USD":
        sleeve_fx = 1.0

    im_usd = None
    if sleeve_fx is not None and sleeve_fx > 0:
        im_usd = combined / sleeve_fx

    tot = M5CurrencyTotal(
        trading_currency=currency,
        n_names=len(rows),
        n_ok=len(ok_rows),
        n_error=len(err_rows),
        long_mv=long_mv,
        short_abs_mv=short_abs,
        gmv=gmv,
        nmv=nmv,
        covered_gmv=covered_gmv,
        uncovered_im=uncovered_im_sum,
        equity_im=equity_im_sum,
        combined_req=combined,
        combined_req_vs_gmv=(combined / gmv) if gmv > 0 else None,
        fx_per_usd=sleeve_fx if sleeve_fx is not None else (1.0 if currency.upper() == "USD" else None),
        im_usd_reporting=im_usd,
        notes=notes,
    )
    return name_results, tot, uncovered_out, notes


def _fx_margin(
    covered_by_ccy: dict[str, list[_Pos]],
    *,
    base_currency: str,
) -> tuple[list[M5FxRow], float, list[str]]:
    notes: list[str] = []
    rows_out: list[M5FxRow] = []
    total = 0.0
    base = base_currency.upper()

    for ccy in present_currencies(covered_by_ccy.keys()):
        members = covered_by_ccy.get(ccy) or []
        lmv = sum(r.covered_p for r in members if r.side_sign > 0)
        smv = sum(r.covered_p for r in members if r.side_sign < 0)
        d_local = lmv - smv  # SMV non-negative
        if ccy.upper() == base:
            rows_out.append(
                M5FxRow(
                    currency=ccy,
                    is_base=True,
                    lmv_local=lmv,
                    smv_local=smv,
                    d_fx_local=d_local,
                    fx_per_usd=1.0 if base == "USD" else None,
                    x_base=0.0,
                    base_rate=0.0,
                    fx_base_im=0.0,
                    liq_threshold_usd=None,
                    liq_rate=0.0,
                    fx_liq_im=0.0,
                    fx_im_total=0.0,
                    status="ok",
                    notes=["Base currency FX rate 0%"],
                )
            )
            continue

        fx_vals = [r.fx for r in members if r.fx is not None]
        fx = None
        if ccy.upper() == "USD":
            fx = 1.0
        elif fx_vals:
            fx = fx_vals[0]
            if any(abs(v - fx) > 1e-12 for v in fx_vals):
                notes.append(f"{ccy}: conflicting FX_perUSD on names; using first={fx}")
        if fx is None:
            notes.append(
                f"{ccy}: missing FX_perUSD; FX margin skipped for this currency "
                "(local equity IM still computed)"
            )
            rows_out.append(
                M5FxRow(
                    currency=ccy,
                    is_base=False,
                    lmv_local=lmv,
                    smv_local=smv,
                    d_fx_local=d_local,
                    fx_per_usd=None,
                    x_base=None,
                    base_rate=cfg.fx_base_rate(ccy, base_currency=base),
                    fx_base_im=None,
                    liq_threshold_usd=(cfg.fx_liq_params(ccy, base_currency=base)[0]),
                    liq_rate=(cfg.fx_liq_params(ccy, base_currency=base)[1]),
                    fx_liq_im=None,
                    fx_im_total=None,
                    status="skipped_missing_fx",
                    notes=[f"Missing FX_perUSD for {ccy}"],
                )
            )
            continue

        # Convert D to base (USD). C=S=F=O=0.
        d_base = to_base(d_local, fx)
        x_c = abs(d_base)
        rate = cfg.fx_base_rate(ccy, base_currency=base)
        if rate is None:
            notes.append(f"{ccy}: FX base rate case-by-case / unknown; FX base charge skipped")
            rate_used = None
            fx_base_im = 0.0
        else:
            rate_used = rate
            fx_base_im = fx_base_charge(x_c, rate)

        thr, liq_rate = cfg.fx_liq_params(ccy, base_currency=base)
        if thr is None and liq_rate is None:
            notes.append(f"{ccy}: FX liquidity case-by-case; liq charge skipped")
            fx_liq_im = 0.0
        elif thr is None:
            fx_liq_im = 0.0
        else:
            fx_liq_im = fx_liq_charge(x_c, thr, float(liq_rate or 0.0))

        fx_total = fx_base_im + fx_liq_im
        total += fx_total
        rows_out.append(
            M5FxRow(
                currency=ccy,
                is_base=False,
                lmv_local=lmv,
                smv_local=smv,
                d_fx_local=d_local,
                fx_per_usd=fx,
                x_base=x_c,
                base_rate=rate_used,
                fx_base_im=fx_base_im,
                liq_threshold_usd=thr,
                liq_rate=liq_rate,
                fx_liq_im=fx_liq_im,
                fx_im_total=fx_total,
                status="ok",
                notes=[],
            )
        )
    return rows_out, total, notes


def apply_method_5_hsb2025(portfolio: PortfolioResult) -> M5Result:
    """Compute HSBC 2025 L/S equity IM + FX for a PortfolioResult."""
    stress_enabled = _read_stress_enabled(portfolio)
    k_t = cfg.STRESS_K_ON if stress_enabled else cfg.STRESS_K_OFF
    base_currency = _read_base_currency(portfolio)
    net_equity, ne_notes = _read_net_equity(portfolio)

    params = parameters_used()
    params = dict(params)
    params["stress_enabled"] = stress_enabled
    params["k_t"] = k_t
    params["base_currency"] = base_currency
    params["net_equity"] = net_equity

    portfolio_notes: list[str] = list(ne_notes)
    if not stress_enabled:
        portfolio_notes.append("Stress multiplier OFF (k_t=1); set optional M5_stress_flag / stress_enabled=1 to enable")

    # Bucket by trading currency
    by_ccy_u: dict[str, list[UnderlyingMetrics]] = defaultdict(list)
    for u in portfolio.underlyings:
        ccy = (u.trading_currency or "").strip().upper() or "UNKNOWN"
        by_ccy_u[ccy].append(u)

    by_ccy_rows: dict[str, list[_Pos]] = {}
    for ccy in present_currencies(by_ccy_u.keys()):
        by_ccy_rows[ccy] = [_Pos(u) for u in by_ccy_u[ccy]]

    all_ok: list[_Pos] = [
        r
        for rows in by_ccy_rows.values()
        for r in rows
        if (r.u.status or "ok") == "ok"
    ]

    # Portfolio GMV in USD for position >10% test (before carve)
    portfolio_gmv_usd, gmv_notes = _equity_portfolio_gmv_usd(all_ok)
    portfolio_notes.extend(gmv_notes)
    params["equity_portfolio_gmv_usd"] = portfolio_gmv_usd

    # Carve order: 3% → 10% portfolio GMV → issuer 50% Net Equity → small-issuer (sleeve GMV)
    _run_uncovered_3pct(all_ok)
    _run_uncovered_position_10pct(all_ok, portfolio_gmv_usd=portfolio_gmv_usd)
    _run_uncovered_issuer_50pct(all_ok, net_equity=net_equity, portfolio_notes=portfolio_notes)
    for ccy, rows in by_ccy_rows.items():
        ok = [r for r in rows if (r.u.status or "ok") == "ok"]
        sleeve_gmv = sum(r.p_i for r in ok)
        _run_uncovered_small_issuer(ok, gmv=sleeve_gmv)

    all_names: list[M5NameResult] = []
    by_currency: dict[str, M5CurrencyTotal] = {}
    all_uncovered: list[M5UncoveredRow] = []
    covered_for_fx: dict[str, list[_Pos]] = {}

    # Pass 1: N+D / sector / country / vol
    for ccy, rows in by_ccy_rows.items():
        _compute_sleeve_components(rows, currency=ccy)

    # Pass 2: §2.7 issuer concentration across sleeves in USD
    _apply_issuer_concentration_cross_sleeve(all_ok, portfolio_notes=portfolio_notes)

    # Pass 3: liquidity + cap + name/currency totals
    for ccy, rows in by_ccy_rows.items():
        names, tot, unc_rows, sleeve_notes = _finalize_sleeve(rows, k_t=k_t, currency=ccy)
        tot.notes = list(tot.notes) + sleeve_notes
        all_names.extend(names)
        by_currency[ccy] = tot
        all_uncovered.extend(unc_rows)
        covered_for_fx[ccy] = [r for r in rows if (r.u.status or "ok") == "ok"]

    fx_rows, fx_im_base, fx_notes = _fx_margin(covered_for_fx, base_currency=base_currency)
    portfolio_notes.extend(fx_notes)

    currencies = present_currencies(by_currency.keys())
    mixed = len(currencies) > 1

    # Reporting IM in USD: sum sleeve equity IMs converted when every sleeve has FX
    reporting = None
    reporting_note = ""
    convertible = True
    total_usd = 0.0
    for ccy, tot in by_currency.items():
        if tot.im_usd_reporting is None:
            convertible = False
            break
        total_usd += float(tot.im_usd_reporting)
    if convertible and by_currency:
        reporting = total_usd + float(fx_im_base)
        reporting_note = (
            "reporting_im_usd = Σ (sleeve equity+uncovered IM / FX_perUSD) + FX_IM_base; "
            "all sleeves had FX_perUSD"
        )
    else:
        reporting_note = (
            "Not all sleeves have FX_perUSD; showing per-currency equity IM and FX_im_base separately"
        )

    cross_note = (
        "Equity IM per trading-currency sleeve (local). "
        f"FX margin in base={base_currency}: {fx_im_base}. "
        + (" ".join(portfolio_notes[:3]) if portfolio_notes else "")
    )

    return M5Result(
        method_id=METHOD_ID,
        names=all_names,
        by_currency=by_currency,
        uncovered=all_uncovered,
        fx_rows=fx_rows,
        fx_im_base=fx_im_base,
        mixed_currency=mixed,
        currencies=currencies,
        parameters=params,
        base_currency=base_currency,
        stress_enabled=stress_enabled,
        k_t=k_t,
        net_equity=net_equity,
        cross_currency_note=cross_note,
        reporting_im_usd=reporting,
        reporting_im_note=reporting_note,
    )

