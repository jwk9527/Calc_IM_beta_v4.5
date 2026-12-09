"""Pure helpers for Method_4_CS_CLSA. No I/O. No imports from other methods."""

from __future__ import annotations

import math
from typing import Any

from rule_match.method_4_cs_clsa import config as cfg


def pos(x: float) -> float:
    return max(float(x), 0.0)


def hv_as_decimal(hv: float | None) -> float | None:
    """Book stores annualized decimal (0.50 = 50%). Guard percent-scaled inputs."""
    if hv is None or not math.isfinite(float(hv)) or float(hv) < 0:
        return None
    v = float(hv)
    if v > 5.0:
        v = v / 100.0
    return v


def vol_addon(base_rate: float, hv: float | None) -> float:
    if hv is None or not math.isfinite(hv) or hv < 0:
        return 0.0
    return float(base_rate) * pos(float(hv) / cfg.HV_REF - 1.0)


def liquidity_days(abs_unhedged_qty: float, adv90: float | None) -> float | None:
    if adv90 is None or not math.isfinite(float(adv90)) or float(adv90) <= 0:
        return None
    return float(abs_unhedged_qty) / float(adv90)


def liq_addon(d_i: float | None) -> float:
    if d_i is None or not math.isfinite(float(d_i)) or float(d_i) <= cfg.LIQ_THRESHOLD:
        return 0.0
    return cfg.LIQ_COEFF * float(d_i)


def conc_addon(abs_u: float, gmv: float) -> float:
    if gmv is None or not math.isfinite(float(gmv)) or float(gmv) <= 0:
        return 0.0
    w = float(abs_u) / float(gmv)
    if w <= cfg.CONC_THRESHOLD:
        return 0.0
    return cfg.CONC_COEFF * w


def bias_beta(long_mv: float, short_abs_mv: float, gmv: float) -> float:
    if gmv is None or not math.isfinite(float(gmv)) or float(gmv) <= 0:
        return 0.0
    dominant = max(float(long_mv), float(short_abs_mv))
    return cfg.BIAS_COEFF * pos(dominant / float(gmv) - cfg.BIAS_THRESHOLD)


def bias_addon_for_side(
    unhedged_mv: float,
    *,
    long_mv: float,
    short_abs_mv: float,
    beta: float,
) -> float:
    if beta <= 0:
        return 0.0
    if unhedged_mv > 0 and long_mv > short_abs_mv:
        return float(beta)
    if unhedged_mv < 0 and short_abs_mv > long_mv:
        return float(beta)
    return 0.0


def capped_rate(base: float, a_vol: float, a_liq: float, a_conc: float, a_bias: float) -> tuple[float, float]:
    uncapped = float(base) + float(a_vol) + float(a_liq) + float(a_conc) + float(a_bias)
    return uncapped, min(cfg.RATE_CAP, uncapped)


def truthy_flag(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            return False
        return float(value) != 0.0
    text = str(value).strip().lower()
    if text in {"", "0", "false", "no", "n", "nan", "none", "null"}:
        return False
    if text in {"1", "true", "yes", "y"}:
        return True
    return False


def normalize_leg(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip().upper()
    if text in {"", "NAN", "NONE", "NULL"}:
        return None
    if text in {"DR", "ADR", "ADS", "GDR"}:
        return "DR"
    if text in {"ORD", "ORDINARY", "COMMON", "LOCAL", "SHARE", "SHARES"}:
        return "ORD"
    return None


def parse_ratio(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        r = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(r) or r <= 0:
        return None
    return r


def parse_fx_per_usd(value: Any, *, trading_currency: str) -> float | None:
    """Local currency units per 1 USD. USD blank → 1. Do not invent other rates."""
    ccy = (trading_currency or "").strip().upper()
    if value is None or value == "":
        if ccy == "USD":
            return 1.0
        return None
    try:
        if isinstance(value, float) and not math.isfinite(value):
            return 1.0 if ccy == "USD" else None
        fx = float(value)
    except (TypeError, ValueError):
        return 1.0 if ccy == "USD" else None
    if not math.isfinite(fx) or fx <= 0:
        return 1.0 if ccy == "USD" else None
    return fx


def to_usd(local_mv: float, fx_per_usd: float) -> float:
    return float(local_mv) / float(fx_per_usd)


def match_quantities(abs_q_dr: float, abs_q_ord: float, ratio: float) -> tuple[float, float]:
    """Return (Q_matched_DR, Q_matched_ord) as positive quantities."""
    q_matched_ord = min(float(ratio) * float(abs_q_dr), float(abs_q_ord))
    q_matched_dr = q_matched_ord / float(ratio)
    return q_matched_dr, q_matched_ord
