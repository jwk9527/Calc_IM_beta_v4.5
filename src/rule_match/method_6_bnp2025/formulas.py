"""Pure helpers for Method_6_BNP_2025. No I/O. No imports from other methods."""

from __future__ import annotations

import math
from typing import Any, Iterable

from rule_match.method_6_bnp2025 import config as cfg


def pos(x: float) -> float:
    return max(float(x), 0.0)


def W(x: float, a: float, b: float) -> float:
    """Segment amount: [min(x,b) - a]+."""
    return pos(min(float(x), float(b)) - float(a))


def parse_fx_per_usd(value: Any, *, trading_currency: str, base_currency: str = "USD") -> float | None:
    """Local currency units per 1 USD (or per 1 base when base is USD).

    USD / base-currency blank → 1. Do not invent other rates.
    """
    ccy = (trading_currency or "").strip().upper()
    base = (base_currency or "").strip().upper() or cfg.DEFAULT_BASE_CURRENCY
    if value is None or value == "":
        if ccy == base or ccy == "USD" and base == "USD":
            return 1.0
        if ccy == base:
            return 1.0
        return None
    try:
        if isinstance(value, float) and not math.isfinite(value):
            return 1.0 if ccy == base else None
        fx = float(value)
    except (TypeError, ValueError):
        return 1.0 if ccy == base else None
    if not math.isfinite(fx) or fx <= 0:
        return 1.0 if ccy == base else None
    return fx


def to_base(local_amount: float, fx_per_usd: float) -> float:
    """Convert local amount to USD/base when FX_perUSD is local units per 1 USD."""
    return float(local_amount) / float(fx_per_usd)


def truthy_tri(value: Any) -> bool | None:
    """Return True/False/None (None = blank / unknown)."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            return None
        return float(value) != 0.0
    text = str(value).strip().lower()
    if text in {"", "nan", "none", "null", "na", "n/a", "unknown", "?"}:
        return None
    if text in {"0", "false", "no", "n", "fail"}:
        return False
    if text in {"1", "true", "yes", "y", "pass"}:
        return True
    return None


def parse_status_token(value: Any) -> str:
    """Normalize PASS/FAIL/NA/UNKNOWN (blank → UNKNOWN)."""
    if value is None or value == "":
        return "UNKNOWN"
    text = str(value).strip().upper()
    if text in {"", "NAN", "NONE", "NULL", "?", "UNK"}:
        return "UNKNOWN"
    if text in {"PASS", "OK", "YES", "Y", "1", "TRUE"}:
        return "PASS"
    if text in {"FAIL", "NO", "N", "0", "FALSE"}:
        return "FAIL"
    if text in {"NA", "N/A", "NOT_APPLICABLE", "NOT APPLICABLE"}:
        return "NA"
    if text == "UNKNOWN":
        return "UNKNOWN"
    return "UNKNOWN"


def parse_treatment(value: Any) -> str:
    if value is None or value == "":
        return "STANDARD"
    text = str(value).strip().upper().replace(" ", "_")
    if text in {"FULLY_MARGINED", "FULLY-MARGINED", "FULL", "100%"}:
        return "FULLY_MARGINED"
    if text in {"CASE_BY_CASE", "CASE-BY-CASE", "CBC"}:
        return "CASE_BY_CASE"
    if text in {"STANDARD", "STD", "FINANCED"}:
        return "STANDARD"
    return "STANDARD"


def parse_rate(value: Any, default: float) -> float:
    if value is None or value == "":
        return float(default)
    try:
        if isinstance(value, float) and not math.isfinite(value):
            return float(default)
        v = float(value)
    except (TypeError, ValueError):
        return float(default)
    if not math.isfinite(v) or v < 0:
        return float(default)
    # Allow 19 meaning 19% or 0.19
    if v > 1.0:
        v = v / 100.0
    return v


def naked_floor(z: float) -> float:
    """f(z) from A.3. z = |sum s_i u_i| / G."""
    zz = float(z)
    if zz <= 0.25:
        return 0.0
    if zz <= 0.50:
        return 0.25
    return 0.30


def allocate_by_share(amount: float, weight: float, weight_sum: float) -> float:
    if weight_sum is None or not math.isfinite(float(weight_sum)) or float(weight_sum) <= 0:
        return 0.0
    return float(amount) * float(weight) / float(weight_sum)


def hedge_pair_amounts(long_mv: float, short_abs: float) -> tuple[float, float, float]:
    """Return (H, L_unhedged, S_unhedged) with H=min(L,S)."""
    L = max(float(long_mv), 0.0)
    S = max(float(short_abs), 0.0)
    H = min(L, S)
    return H, L - H, S - H


def apply_non_em_neutral_tolerance(long_mv: float, short_abs: float, tol: float = cfg.NON_EM_NEUTRAL_TOL) -> bool:
    """True when |L-S| ≤ tol * max(L,S) → treat both sides fully hedged."""
    L = max(float(long_mv), 0.0)
    S = max(float(short_abs), 0.0)
    m = max(L, S)
    if m <= 0:
        return True
    return abs(L - S) <= float(tol) * m


def em_addon_tier_b(U_B: float, G: float) -> float:
    if G <= 0:
        return 0.0
    return 0.05 * W(U_B, 0.10 * G, 0.25 * G) + 0.125 * pos(U_B - 0.25 * G)


def em_addon_tier_c(U_C: float, G: float) -> float:
    if G <= 0:
        return 0.0
    return 0.20 * W(U_C, 0.075 * G, 0.25 * G) + 0.30 * pos(U_C - 0.25 * G)


def position_conc_thresholds(side: str, G: float, R: float) -> tuple[float, float]:
    """Return (a, b) thresholds for single-name concentration."""
    g, r = float(G), float(R)
    if side == "long":
        return min(0.10 * g, 0.80 * r), min(0.20 * g, 1.60 * r)
    return min(0.075 * g, 0.60 * r), min(0.15 * g, 1.20 * r)


def position_conc_amount(v_i: float, a: float, b: float) -> float:
    return 0.25 * W(v_i, a, b) + pos(v_i - b)


def industry_conc_amount(net_abs: float, G: float, R: float) -> float:
    return 0.30 * pos(float(net_abs) - min(0.20 * float(G), 1.60 * float(R)))


def top5_conc_amount(T_s: float, V_s: float, R: float, G: float) -> float:
    """A_5,s when T_s > 0.25 R and V_s > 0."""
    if R is None or not math.isfinite(float(R)) or float(R) <= 0:
        return 0.0
    if float(T_s) <= 0.25 * float(R) or float(V_s) <= 0:
        return 0.0
    lam = float(G) / float(R) if float(R) > 0 else 0.0
    if lam <= 0:
        return 0.0
    a5 = min(0.40, 4.0 / lam)
    b5 = min(0.50, 5.0 / lam)
    span = b5 - a5
    if span <= 0:
        frac = 1.0 if (T_s / V_s) > a5 else 0.0
    else:
        frac = min(1.0, pos(T_s / V_s - a5) / span)
    return 0.30 * float(T_s) * frac


def days_volume(abs_qty: float, adv90: float | None) -> float | None:
    if adv90 is None or not math.isfinite(float(adv90)) or float(adv90) <= 0:
        return None
    return float(abs_qty) / float(adv90)


def liq_addon(v_i: float, d_i: float, rates: tuple[float, float, float, float]) -> float:
    """Incremental day-volume liquidity add-on (A.6). First day free."""
    if d_i is None or not math.isfinite(float(d_i)) or float(d_i) <= 0:
        return 0.0
    d = float(d_i)
    if d <= 0:
        return 0.0
    r1, r2, r3, r4 = rates
    slice_amt = (
        r1 * W(d, 1.0, 2.5)
        + r2 * W(d, 2.5, 5.0)
        + r3 * W(d, 5.0, 10.0)
        + r4 * pos(d - 10.0)
    )
    return float(v_i) / d * slice_amt


def choose_liq_table(
    *,
    any_name_over_2pct: bool,
    b5_over_15pct: bool,
    is_em: bool,
) -> tuple[float, float, float, float]:
    if any_name_over_2pct or b5_over_15pct:
        return cfg.LIQ_TABLE_EM_REPLACEMENT if is_em else cfg.LIQ_TABLE_DM_REPLACEMENT
    return cfg.LIQ_TABLE_GENERAL


def fx_exposure_X(P_c: float, F_c: float, C_c: float) -> float:
    return min(abs(float(F_c) + float(C_c)), abs(float(P_c) + float(C_c)))


def large_fx_extra(X_c: float, R: float, multiple: float = cfg.LARGE_FX_MULTIPLE) -> float:
    if R is None or not math.isfinite(float(R)) or float(R) <= 0:
        return 0.0
    return pos(float(X_c) - float(multiple) * float(R))


def ir_currency_margin(bucket_weighted: Iterable[float]) -> float:
    """Given per-bucket B_{c,b} values, compute M_c^IR with L/S netting."""
    L = 0.0
    S = 0.0
    for b in bucket_weighted:
        if b > 0:
            L += float(b)
        elif b < 0:
            S += -float(b)
    return 0.50 * min(L, S) + abs(L - S)


def derive_channel_flags(channel: Any) -> tuple[bool | None, bool | None]:
    """Return (is_pb, is_swap); None = unknown."""
    if channel is None or str(channel).strip() == "":
        return None, None
    text = str(channel).strip().lower()
    is_swap = "swap" in text
    is_pb = ("pb" in text) or ("prime" in text) or text in {"pb", "prime", "prime brokerage"}
    if is_swap and not is_pb:
        return False, True
    if is_pb and not is_swap:
        return True, False
    if is_pb and is_swap:
        return True, True
    return None, None
