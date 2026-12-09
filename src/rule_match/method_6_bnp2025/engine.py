"""Apply Method_6_BNP_2025 to a step-1 PortfolioResult. Does not re-fetch market data.

This module must not import method_1 / method_2 / method_3 / method_4 / method_5.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any, Iterable

from get_portfolio.models import PortfolioResult, UnderlyingMetrics
from rule_match.method_6_bnp2025 import config as cfg
from rule_match.method_6_bnp2025.config import (
    CURRENCY_ORDER,
    METHOD_ID,
    parameters_used,
)
from rule_match.method_6_bnp2025.formulas import (
    W,
    allocate_by_share,
    apply_non_em_neutral_tolerance,
    choose_liq_table,
    days_volume,
    derive_channel_flags,
    em_addon_tier_b,
    em_addon_tier_c,
    fx_exposure_X,
    hedge_pair_amounts,
    industry_conc_amount,
    ir_currency_margin,
    large_fx_extra,
    liq_addon,
    naked_floor,
    parse_fx_per_usd,
    parse_rate,
    parse_status_token,
    parse_treatment,
    pos,
    position_conc_amount,
    position_conc_thresholds,
    to_base,
    top5_conc_amount,
    truthy_tri,
)
from rule_match.method_6_bnp2025.models import (
    M6CurrencyTotal,
    M6FxRow,
    M6IrRow,
    M6NameResult,
    M6Result,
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


def _read_base_currency(portfolio: PortfolioResult) -> str:
    params = portfolio.parameters or {}
    raw = params.get("base_currency") or params.get("Base_Currency") or cfg.DEFAULT_BASE_CURRENCY
    text = str(raw).strip().upper()
    return text or cfg.DEFAULT_BASE_CURRENCY


def _resolve_market_key(u: UnderlyingMetrics) -> tuple[str | None, list[str]]:
    notes: list[str] = []
    for raw in (
        _attr(u, "parent_country", None),
        u.exchange_region,
        u.market,
    ):
        key = cfg.canonical_market(None if raw is None else str(raw))
        if key is not None:
            if key not in cfg.MARKET_TABLE:
                notes.append(
                    f"{u.canonical_id}: market key {key!r} not in B3 extract; "
                    "treated as non-EM for pairing"
                )
                return key, notes
            return key, notes
    notes.append(
        f"{u.canonical_id}: unknown market/region; treated as non-EM for pairing"
    )
    return None, notes


def _is_fx_cash_leg(u: UnderlyingMetrics) -> bool:
    flag = truthy_tri(_attr(u, "m6_is_fx_cash_leg", None))
    if flag is True:
        return True
    if flag is False:
        return False
    channel = str(_attr(u, "channel", "") or "").strip().lower()
    industrial = str(_attr(u, "industrial", "") or "").strip().lower()
    blob = f"{channel} {industrial}"
    for token in ("fx forward", "fx_fwd", "fxfwd", "fx leg", "cash leg", "currency leg", "fx_cash"):
        if token in blob:
            return True
    if channel in {"fx", "cash", "forward", "fx_forward", "currency"}:
        return True
    return False


def _eligibility(u: UnderlyingMetrics, *, market_key: str | None, v_base: float, side: str) -> tuple[str, str, str, bool]:
    """Return (status, reason, treatment, in_a1_basket).

    FULLY_MARGINED / FAIL financing → out of A1 basket.
    UNKNOWN with missing data → keep in basket (user: 仅凭资料缺失先保留待判).
    """
    treatment = parse_treatment(_attr(u, "m6_financing_treatment", None))
    reasons: list[str] = []
    hard_fail = False
    unknown = False

    if treatment == "FULLY_MARGINED":
        return "FAIL", "m6_financing_treatment=FULLY_MARGINED", treatment, False

    # Channel / leverage table
    is_pb, is_swap = derive_channel_flags(_attr(u, "channel", None))
    row = cfg.MARKET_TABLE.get(market_key) if market_key else None
    pb_allowed = truthy_tri(_attr(u, "pb_leverage_allowed", None))
    swap_allowed = truthy_tri(_attr(u, "swap_leverage_allowed", None))

    if pb_allowed is None and row is not None:
        pb_allowed = row["pb"].lower() == "yes"
    if swap_allowed is None and row is not None:
        swap_allowed = row["swap"].lower() == "yes"

    if is_pb is True and pb_allowed is False:
        hard_fail = True
        reasons.append("PB leverage not allowed for market/channel")
    elif is_swap is True and swap_allowed is False:
        hard_fail = True
        reasons.append("Swap leverage not allowed for market/channel")
    elif is_pb is None and is_swap is None:
        # If both PB and Swap are No in table → fail
        if row is not None and row["pb"].lower() == "no" and row["swap"].lower() == "no":
            hard_fail = True
            reasons.append(f"{market_key} B4 leverage PB/Swap both No")
        elif pb_allowed is None and swap_allowed is None and row is None:
            unknown = True
            reasons.append("channel/leverage unknown")

    # Docs / custody
    docs = parse_status_token(_attr(u, "m6_local_docs_status", None))
    if docs == "FAIL":
        hard_fail = True
        reasons.append("local docs FAIL")
    elif docs == "UNKNOWN":
        unknown = True

    custody = parse_status_token(_attr(u, "m6_pb_custody_pledge_status", None))
    if custody == "FAIL":
        hard_fail = True
        reasons.append("custody/pledge FAIL")
    elif custody == "UNKNOWN" and (is_pb is True or is_pb is None):
        unknown = True

    # Security-level flags
    for key, label in (
        ("m6_is_issuer_affiliate", "issuer affiliate"),
        ("m6_long_sale_restricted", "long sale restricted"),
        ("m6_is_suspended", "suspended"),
    ):
        tri = truthy_tri(_attr(u, key, None))
        if tri is True:
            hard_fail = True
            reasons.append(label)
        elif tri is None and _attr(u, key, None) not in (None, ""):
            unknown = True

    turnover = parse_status_token(_attr(u, "m6_turnover_eligibility_status", None))
    if turnover == "FAIL":
        hard_fail = True
        reasons.append("turnover eligibility FAIL")
    elif turnover == "UNKNOWN":
        unknown = True

    # Issuer ownership vs free float / mkt cap
    free_float = _attr(u, "m6_free_float", None)
    if free_float is None:
        free_float = _attr(u, "free_float", None)
    mkt_cap = _attr(u, "mkt_cap", None)
    try:
        ff = float(free_float) if free_float not in (None, "") else None
        mc = float(mkt_cap) if mkt_cap not in (None, "") else None
    except (TypeError, ValueError):
        ff, mc = None, None
    if ff is not None and (not math.isfinite(ff) or ff <= 0):
        ff = None
    if mc is not None and (not math.isfinite(mc) or mc <= 0):
        mc = None
    if ff is None or mc is None:
        if v_base > 0:
            unknown = True
            reasons.append("free_float/mkt_cap missing; issuer % gate UNKNOWN")
    else:
        F_j = min(ff, mc)
        em_income = truthy_tri(_attr(u, "m6_em_income", None))
        limit = cfg.ISSUER_OWN_LIMIT_EM_INCOME if em_income is True else cfg.ISSUER_OWN_LIMIT
        if F_j > 0 and v_base > limit * F_j:
            hard_fail = True
            reasons.append(f"issuer position > {limit:.0%} of min(mkt_cap, free_float)")

    # US sub-$1 (only when USD close known)
    ccy = (u.trading_currency or "").strip().upper()
    close = u.close
    if ccy == "USD" and close is not None:
        try:
            if math.isfinite(float(close)) and 0 < float(close) < 1.0:
                hard_fail = True
                reasons.append("US price < USD 1")
        except (TypeError, ValueError):
            pass

    if hard_fail:
        return "FAIL", "; ".join(reasons) or "financing FAIL", "FULLY_MARGINED", False
    if treatment == "CASE_BY_CASE":
        # Keep in basket but note; still financed unless override says otherwise
        reasons.append("CASE_BY_CASE treatment")
        return ("UNKNOWN" if unknown else "PASS"), "; ".join(reasons) or "CASE_BY_CASE", treatment, True
    if unknown:
        return "UNKNOWN", "; ".join(reasons) or "missing financing inputs", treatment, True
    return "PASS", "; ".join(reasons) or "financing OK", treatment, True


class _Pos:
    __slots__ = (
        "u",
        "market_key",
        "equity_tier",
        "is_em",
        "fx",
        "signed_local",
        "v_local",
        "signed_base",
        "v_i",
        "side_sign",
        "side",
        "sector",
        "rH",
        "rU",
        "h_i",
        "u_i",
        "m_base",
        "a_em",
        "a_liq",
        "a_conc",
        "m_a1",
        "fully_im",
        "elig_status",
        "elig_reason",
        "treatment",
        "in_basket",
        "d_i",
        "is_major_index",
        "is_fx_leg",
        "int_maturity",
        "notes",
        "flags",
        "status",
        "error",
    )

    def __init__(self, u: UnderlyingMetrics, *, base_currency: str):
        self.u = u
        self.notes: list[str] = []
        self.flags: list[str] = []
        self.status = u.status or "ok"
        self.error = u.error
        self.market_key, mnotes = _resolve_market_key(u)
        self.notes.extend(mnotes)
        tier = None
        if self.market_key and self.market_key in cfg.MARKET_TABLE:
            tier = cfg.MARKET_TABLE[self.market_key]["equity"]
        self.equity_tier = tier
        self.is_em = tier in {"B", "C"}
        self.fx = parse_fx_per_usd(
            _attr(u, "FX_perUSD", None),
            trading_currency=u.trading_currency or "",
            base_currency=base_currency,
        )
        smv = float(u.signed_mv) if u.signed_mv is not None and math.isfinite(float(u.signed_mv)) else 0.0
        self.signed_local = smv
        self.v_local = abs(smv)
        self.side_sign = 1.0 if smv > 0 else (-1.0 if smv < 0 else 0.0)
        self.side = residual_side(float(u.net_signed_shares or 0.0) if smv == 0 else smv)
        self.sector = (_attr(u, "industrial", None) or "Unknown")
        self.rH = parse_rate(_attr(u, "m6_rH", None), cfg.DEFAULT_RH)
        self.rU = parse_rate(_attr(u, "m6_rU", None), cfg.DEFAULT_RU)
        if _attr(u, "m6_rH", None) in (None, "") or _attr(u, "m6_rU", None) in (None, ""):
            self.notes.append(
                f"{u.canonical_id}: m6_rH/m6_rU missing → Other Issuers "
                f"{cfg.DEFAULT_RH:.0%}/{cfg.DEFAULT_RU:.0%}"
            )
        self.h_i = 0.0
        self.u_i = 0.0
        self.m_base = 0.0
        self.a_em = 0.0
        self.a_liq = 0.0
        self.a_conc = 0.0
        self.m_a1 = 0.0
        self.fully_im = 0.0
        self.d_i = None
        self.is_major_index = truthy_tri(_attr(u, "m6_is_major_index", None)) is True
        self.is_fx_leg = _is_fx_cash_leg(u)
        raw_mat = _attr(u, "m6_int_maturity", None)
        if raw_mat in (None, ""):
            self.int_maturity = cfg.DEFAULT_INT_MATURITY_YEARS
            if self.is_fx_leg:
                self.notes.append(
                    f"{u.canonical_id}: m6_int_maturity missing → default "
                    f"{cfg.DEFAULT_INT_MATURITY_YEARS}y (0.5<T≤2 bucket)"
                )
        else:
            try:
                self.int_maturity = float(raw_mat)
                if not math.isfinite(self.int_maturity) or self.int_maturity < 0:
                    self.int_maturity = cfg.DEFAULT_INT_MATURITY_YEARS
            except (TypeError, ValueError):
                self.int_maturity = cfg.DEFAULT_INT_MATURITY_YEARS

        if self.fx is None:
            self.signed_base = None
            self.v_i = None
            self.status = "error"
            self.error = (
                f"FX_perUSD missing for {u.trading_currency}; cannot convert to {base_currency}"
            )
            self.elig_status = "UNKNOWN"
            self.elig_reason = "missing FX_perUSD"
            self.treatment = "STANDARD"
            self.in_basket = False
            self.flags.append("missing_FX_perUSD")
            return

        self.signed_base = to_base(smv, self.fx)
        self.v_i = abs(self.signed_base)
        self.elig_status, self.elig_reason, self.treatment, self.in_basket = _eligibility(
            u, market_key=self.market_key, v_base=self.v_i, side=self.side
        )
        if self.is_fx_leg:
            # FX/cash legs are not equity-basket names for A1 pairing
            self.in_basket = False
            self.flags.append("fx_cash_leg")


def apply_method_6_bnp2025(portfolio: PortfolioResult) -> M6Result:
    base_ccy = _read_base_currency(portfolio)
    params = parameters_used()
    params["base_currency"] = base_ccy

    positions: list[_Pos] = []
    for u in portfolio.underlyings:
        positions.append(_Pos(u, base_currency=base_ccy))

    equity_basket = [p for p in positions if p.in_basket and p.v_i is not None and p.v_i > 0 and not p.is_fx_leg]
    fully_rows = [
        p for p in positions
        if (not p.in_basket) and p.v_i is not None and p.v_i > 0 and not p.is_fx_leg
        and p.elig_status == "FAIL"
    ]
    # Also treat explicit FULLY_MARGINED even if somehow still flagged
    for p in positions:
        if p.is_fx_leg or p.v_i is None:
            continue
        if p.treatment == "FULLY_MARGINED" and p not in fully_rows and p not in equity_basket:
            fully_rows.append(p)

    # Fully margined IM
    for p in fully_rows:
        override = _attr(p.u, "m6_override_margin_rate", None)
        rate = parse_rate(override, 1.0) if override not in (None, "") else 1.0
        p.fully_im = float(p.v_i) * rate
        p.flags.append("fully_margined")

    G = sum(float(p.v_i) for p in equity_basket)
    # Portfolio-level L_P / S_P for Top5 denominator (full book sides in base among equity basket)
    L_P = sum(float(p.v_i) for p in equity_basket if p.side_sign > 0)
    S_P = sum(float(p.v_i) for p in equity_basket if p.side_sign < 0)

    # --- Hedge pairing ---
    groups: dict[str, list[_Pos]] = defaultdict(list)
    for p in equity_basket:
        if p.is_em:
            country = p.market_key or cfg.canonical_market(p.u.exchange_region) or p.u.canonical_id
            groups[f"EM::{country}"].append(p)
        else:
            groups["NON_EM"].append(p)

    for gkey, members in groups.items():
        L = sum(float(p.v_i) for p in members if p.side_sign > 0)
        S = sum(float(p.v_i) for p in members if p.side_sign < 0)
        if gkey == "NON_EM" and apply_non_em_neutral_tolerance(L, S):
            for p in members:
                p.h_i = float(p.v_i)
                p.u_i = 0.0
            continue
        H, _, _ = hedge_pair_amounts(L, S)
        for p in members:
            if p.side_sign > 0:
                V = L
            elif p.side_sign < 0:
                V = S
            else:
                p.h_i = 0.0
                p.u_i = 0.0
                continue
            p.h_i = float(p.v_i) * (H / V) if V > 0 else 0.0
            p.u_i = float(p.v_i) - p.h_i

    # Naked floor z
    if G > 0:
        net_u = sum((1.0 if p.side_sign >= 0 else -1.0) * p.u_i for p in equity_basket)
        z = abs(net_u) / G
    else:
        z = 0.0
    f_z = naked_floor(z)

    for p in equity_basket:
        p.m_base = p.h_i * p.rH + p.u_i * max(p.rU, f_z)

    # --- EM add-ons ---
    U_B = sum(p.u_i for p in equity_basket if p.equity_tier == "B")
    U_C = sum(p.u_i for p in equity_basket if p.equity_tier == "C")
    A_B = em_addon_tier_b(U_B, G) if G > 0 else 0.0
    A_C = em_addon_tier_c(U_C, G) if G > 0 else 0.0
    for p in equity_basket:
        if p.equity_tier == "B" and U_B > 0:
            p.a_em = allocate_by_share(A_B, p.u_i, U_B)
        elif p.equity_tier == "C" and U_C > 0:
            p.a_em = allocate_by_share(A_C, p.u_i, U_C)
        else:
            p.a_em = 0.0

    # --- Liquidity ---
    for p in equity_basket:
        p.d_i = days_volume(float(p.u.abs_net_shares or 0.0), _attr(p.u, "adv90", None))

    B5 = sum(float(p.v_i) for p in equity_basket if p.d_i is not None and p.d_i > 5.0)
    any_over_2 = any((float(p.v_i) / G) >= cfg.LIQ_NAME_SHARE_TRIGGER for p in equity_basket) if G > 0 else False
    b5_over = (B5 / G) >= cfg.LIQ_B5_SHARE_TRIGGER if G > 0 else False

    for p in equity_basket:
        if p.d_i is None:
            p.a_liq = 0.0
            p.notes.append(f"{p.u.canonical_id}: ADV90 missing; liquidity add-on 0")
            continue
        rates = choose_liq_table(
            any_name_over_2pct=any_over_2,
            b5_over_15pct=b5_over,
            is_em=p.is_em,
        )
        # Per-name: if this name itself triggers replacement via share, already covered by any_over_2
        p.a_liq = liq_addon(float(p.v_i), float(p.d_i), rates)

    # --- Pass 1: temporary R = sum min(v, base+EM+liq) ---
    R = 0.0
    for p in equity_basket:
        uncapped = p.m_base + p.a_em + p.a_liq
        R += min(float(p.v_i), uncapped)

    # --- Concentration (pass 2 inputs use R) ---
    A_pos = 0.0
    pos_alloc: dict[str, float] = defaultdict(float)
    for p in equity_basket:
        if p.is_major_index:
            continue
        a, b = position_conc_thresholds("long" if p.side_sign > 0 else "short", G, R)
        amt = position_conc_amount(float(p.v_i), a, b)
        if amt > 0:
            pos_alloc[p.u.canonical_id] += amt
            A_pos += amt

    A_ind = 0.0
    ind_alloc: dict[str, float] = defaultdict(float)
    by_sector: dict[str, list[_Pos]] = defaultdict(list)
    for p in equity_basket:
        by_sector[str(p.sector)].append(p)
    for sector, members in by_sector.items():
        L_j = sum(float(p.v_i) for p in members if p.side_sign > 0)
        S_j = sum(float(p.v_i) for p in members if p.side_sign < 0)
        net = abs(L_j - S_j)
        amt = industry_conc_amount(net, G, R)
        if amt <= 0:
            continue
        A_ind += amt
        # Allocate to the side that carries the net
        if L_j >= S_j:
            side_members = [p for p in members if p.side_sign > 0]
            weight_sum = L_j
        else:
            side_members = [p for p in members if p.side_sign < 0]
            weight_sum = S_j
        for p in side_members:
            ind_alloc[p.u.canonical_id] += allocate_by_share(amt, float(p.v_i), weight_sum)

    def _top5(side_sign: float) -> tuple[float, list[_Pos]]:
        pool = [
            p for p in equity_basket
            if (p.side_sign > 0 if side_sign > 0 else p.side_sign < 0) and not p.is_major_index
        ]
        pool_sorted = sorted(pool, key=lambda x: float(x.v_i), reverse=True)[:5]
        T = sum(float(p.v_i) for p in pool_sorted)
        return T, pool_sorted

    T_long, top_long = _top5(1.0)
    T_short, top_short = _top5(-1.0)
    A5_long = top5_conc_amount(T_long, L_P, R, G)
    A5_short = top5_conc_amount(T_short, S_P, R, G)
    A_5 = A5_long + A5_short
    top_alloc: dict[str, float] = defaultdict(float)
    if A5_long > 0 and T_long > 0:
        for p in top_long:
            top_alloc[p.u.canonical_id] += allocate_by_share(A5_long, float(p.v_i), T_long)
    if A5_short > 0 and T_short > 0:
        for p in top_short:
            top_alloc[p.u.canonical_id] += allocate_by_share(A5_short, float(p.v_i), T_short)

    # Choose max of three
    candidates = [("pos", A_pos, pos_alloc), ("ind", A_ind, ind_alloc), ("top5", A_5, top_alloc)]
    candidates.sort(key=lambda x: x[1], reverse=True)
    conc_chosen, A_conc, chosen_alloc = candidates[0]
    if A_conc <= 0:
        conc_chosen = None
        chosen_alloc = {}

    for p in equity_basket:
        p.a_conc = float(chosen_alloc.get(p.u.canonical_id, 0.0))
        uncapped = p.m_base + p.a_em + p.a_conc + p.a_liq
        p.m_a1 = min(float(p.v_i), uncapped)

    M_A1 = sum(p.m_a1 for p in equity_basket)
    M_fully = sum(p.fully_im for p in fully_rows)

    # --- A2 FX ---
    # P_c / F_c from securities (equity + fully margined securities); C_c from fx/cash legs
    P: dict[str, float] = defaultdict(float)
    F: dict[str, float] = defaultdict(float)
    C: dict[str, float] = defaultdict(float)

    for p in positions:
        if p.signed_base is None:
            continue
        ccy = (p.u.trading_currency or "").strip().upper()
        if not ccy:
            continue
        if p.is_fx_leg:
            C[ccy] += float(p.signed_base)
            continue
        # Securities
        P[ccy] += float(p.signed_base)
        # Financed: in A1 basket with PASS/UNKNOWN STANDARD → financed; FAIL/FULLY → not in F
        if p.in_basket and p.treatment != "FULLY_MARGINED" and p.elig_status != "FAIL":
            F[ccy] += float(p.signed_base)

    fx_rows: list[M6FxRow] = []
    M_FX_base = 0.0
    M_FX_extra = 0.0
    all_ccy = sorted(set(P) | set(F) | set(C), key=_currency_sort_key)
    for ccy in all_ccy:
        is_base = ccy == base_ccy
        Pc, Fc, Cc = float(P.get(ccy, 0.0)), float(F.get(ccy, 0.0)), float(C.get(ccy, 0.0))
        X = fx_exposure_X(Pc, Fc, Cc)
        tier = cfg.currency_tier(ccy, base_currency=base_ccy)
        if is_base:
            fx_rows.append(
                M6FxRow(
                    currency=ccy,
                    is_base=True,
                    tier=None,
                    P_c=Pc,
                    F_c=Fc,
                    C_c=Cc,
                    X_c=X,
                    fx_rate=0.0,
                    fx_base_im=0.0,
                    fx_extra_im=0.0,
                    fx_im_total=0.0,
                    notes=["base currency: no FX risk charge"],
                )
            )
            continue
        rate = cfg.fx_rate_for_tier(tier)
        base_im = X * rate
        extra = large_fx_extra(X, R)
        M_FX_base += base_im
        M_FX_extra += extra
        notes = []
        if tier == cfg.DEFAULT_FX_TIER and ccy not in cfg.CURRENCY_TIER:
            notes.append(f"currency {ccy} not in tier map; using default tier {cfg.DEFAULT_FX_TIER}")
        fx_rows.append(
            M6FxRow(
                currency=ccy,
                is_base=False,
                tier=tier,
                P_c=Pc,
                F_c=Fc,
                C_c=Cc,
                X_c=X,
                fx_rate=rate,
                fx_base_im=base_im,
                fx_extra_im=extra,
                fx_im_total=base_im + extra,
                notes=notes,
            )
        )

    # --- A2 IR ---
    # Bucket-weighted B_{c,b} from FX legs: E_ell * r_IR (signed base exposure)
    bucket_sums: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    for p in positions:
        if not p.is_fx_leg or p.signed_base is None:
            continue
        ccy = (p.u.trading_currency or "").strip().upper()
        if not ccy:
            continue
        tier = cfg.CURRENCY_TIER.get(ccy, cfg.DEFAULT_FX_TIER)
        # For IR, base currency legs still participate (term mismatch)
        b_idx = cfg.ir_bucket_index(p.int_maturity)
        r = cfg.ir_rate(tier, p.int_maturity)
        bucket_sums[ccy][b_idx] += float(p.signed_base) * r

    ir_rows: list[M6IrRow] = []
    M_IR = 0.0
    for ccy, buckets in sorted(bucket_sums.items(), key=lambda x: _currency_sort_key(x[0])):
        L = sum(b for b in buckets if b > 0)
        S = sum(-b for b in buckets if b < 0)
        M = ir_currency_margin(buckets)
        M_IR += M
        ir_rows.append(
            M6IrRow(
                currency=ccy,
                tier=cfg.CURRENCY_TIER.get(ccy, cfg.DEFAULT_FX_TIER),
                L_ir=L,
                S_ir=S,
                M_ir=M,
            )
        )

    M_total = M_A1 + M_FX_base + M_FX_extra + M_IR + M_fully

    # --- Name results ---
    name_results: list[M6NameResult] = []
    for p in positions:
        name_results.append(
            M6NameResult(
                canonical_id=p.u.canonical_id,
                market=p.u.market,
                exchange_region=p.u.exchange_region,
                parent_country=_attr(p.u, "parent_country", None),
                market_key=p.market_key,
                equity_tier=p.equity_tier,
                is_em=bool(p.is_em),
                trading_currency=p.u.trading_currency or "",
                residual_side=p.side,
                net_signed_shares=float(p.u.net_signed_shares or 0.0),
                abs_net_shares=float(p.u.abs_net_shares or 0.0),
                fx_per_usd=p.fx,
                signed_mv_local=p.signed_local,
                abs_mv_local=p.v_local,
                signed_mv_base=p.signed_base,
                v_i=p.v_i,
                h_i=p.h_i if p.in_basket else None,
                u_i=p.u_i if p.in_basket else None,
                rH=p.rH,
                rU=p.rU,
                naked_floor=f_z if p.in_basket else None,
                m_base=p.m_base if p.in_basket else None,
                a_em=p.a_em if p.in_basket else None,
                a_liq=p.a_liq if p.in_basket else None,
                a_conc=p.a_conc if p.in_basket else None,
                m_a1=p.m_a1 if p.in_basket else None,
                fully_margined_im=p.fully_im if p.fully_im else None,
                eligibility_status=p.elig_status,
                eligibility_reason=p.elig_reason,
                financing_treatment=p.treatment,
                in_a1_basket=p.in_basket,
                days_volume=p.d_i,
                adv90=_attr(p.u, "adv90", None),
                sector=str(p.sector) if p.sector else None,
                flags=list(p.flags),
                status=p.status,
                error=p.error,
                notes=list(p.notes),
            )
        )

    # by_currency: primary reporting under base; also local GMV sleeves for compare UX
    by_currency: dict[str, M6CurrencyTotal] = {}
    # Base sleeve carries full combined requirement
    base_gmv = G
    vs = (M_total / base_gmv) if base_gmv > 0 else None
    by_currency[base_ccy] = M6CurrencyTotal(
        trading_currency=base_ccy,
        n_names=sum(1 for p in positions if (p.u.trading_currency or "").upper() == base_ccy or True),
        n_ok=sum(1 for n in name_results if n.status == "ok"),
        n_error=sum(1 for n in name_results if n.status == "error"),
        long_mv=L_P,
        short_abs_mv=S_P,
        gmv=base_gmv,
        nmv=L_P - S_P,
        a1_im=M_A1,
        fully_margined_im=M_fully,
        combined_req=M_total,
        combined_req_vs_gmv=vs,
        fx_per_usd=1.0,
        notes=[
            f"M6 primary path in {base_ccy}: M_A1={M_A1:.6g} + FX_base={M_FX_base:.6g} "
            f"+ FX_extra={M_FX_extra:.6g} + IR={M_IR:.6g} + fully={M_fully:.6g}",
            f"Temporary R (base+EM+liq)={R:.6g}; conc chosen={conc_chosen}; naked f(z)={f_z} (z={z:.4f})",
        ],
    )
    # Fix n_names for base sleeve to total names (book is cross-currency converted)
    by_currency[base_ccy].n_names = len(name_results)

    # Optional per-local-currency GMV view (IM allocated only on base sleeve for compare)
    local_ccys = sorted(
        {(p.u.trading_currency or "").strip().upper() for p in positions if p.u.trading_currency},
        key=_currency_sort_key,
    )
    for ccy in local_ccys:
        if ccy == base_ccy:
            continue
        members = [p for p in positions if (p.u.trading_currency or "").upper() == ccy]
        long_l = sum(float(p.v_i or 0.0) for p in members if p.side_sign > 0 and p.v_i is not None)
        short_l = sum(float(p.v_i or 0.0) for p in members if p.side_sign < 0 and p.v_i is not None)
        gmv_l = long_l + short_l
        fx_vals = [p.fx for p in members if p.fx is not None]
        by_currency[ccy] = M6CurrencyTotal(
            trading_currency=ccy,
            n_names=len(members),
            n_ok=sum(1 for p in members if p.status == "ok"),
            n_error=sum(1 for p in members if p.status == "error"),
            long_mv=long_l,
            short_abs_mv=short_l,
            gmv=gmv_l,
            nmv=long_l - short_l,
            a1_im=None,
            fully_margined_im=None,
            combined_req=None,  # IM lives on base sleeve
            combined_req_vs_gmv=None,
            fx_per_usd=fx_vals[0] if fx_vals else None,
            notes=[f"Local sleeve in base units; Combined_Req reported under {base_ccy}"],
        )

    note = (
        f"Method_6 amounts in {base_ccy} via FX_perUSD before all steps. "
        "Concentration and large FX use two-pass temporary R = base+EM+liq."
    )

    return M6Result(
        method_id=METHOD_ID,
        names=name_results,
        by_currency=by_currency,
        fx_rows=fx_rows,
        ir_rows=ir_rows,
        mixed_currency=len(local_ccys) > 1,
        currencies=present_currencies(local_ccys or [base_ccy]),
        parameters=params,
        base_currency=base_ccy,
        G=G,
        R=R,
        M_A1=M_A1,
        M_FX_base=M_FX_base,
        M_FX_extra=M_FX_extra,
        M_IR=M_IR,
        M_fully_margined=M_fully,
        M_total=M_total,
        conc_chosen=conc_chosen,
        A_pos=A_pos,
        A_ind=A_ind,
        A_5=A_5,
        A_conc=A_conc,
        cross_currency_note=note,
        reporting_im_note=f"M_total ({base_ccy}) = {M_total}",
    )
