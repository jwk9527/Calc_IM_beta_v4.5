"""Pure helpers for Method_5_HSB_2025. No I/O. No imports from other methods."""

from __future__ import annotations

import math
from typing import Any

from rule_match.method_5_hsb2025 import config as cfg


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


def to_base(local_amount: float, fx_per_usd: float) -> float:
    """Convert local currency amount to USD/base when FX_perUSD is local per 1 USD."""
    return float(local_amount) / float(fx_per_usd)


def discount_factor(p_g: float) -> float:
    if p_g < 0.15:
        return 0.50
    if p_g < 0.30:
        return 0.75
    return 1.00


def neutral_directional(
    long_mv: float,
    short_abs: float,
    *,
    neutral_rate: float,
    directional_rate: float,
    largest_p: float,
) -> tuple[float, float, float, float, float]:
    """Return (MNV, DV, d_g, M_neutral, M_directional)."""
    mnv = min(float(long_mv), float(short_abs))
    dv = abs(float(long_mv) - float(short_abs))
    if mnv <= 0:
        return 0.0, dv, 1.0, 0.0, float(dv) * float(directional_rate)
    denom = 2.0 * mnv
    p_g = float(largest_p) / denom if denom > 0 else 1.0
    d_g = discount_factor(p_g)
    m_n = 2.0 * mnv * float(neutral_rate) * d_g
    m_d = float(dv) * float(directional_rate)
    return mnv, dv, d_g, m_n, m_d


def vol_addon_amount(p_i: float, sigma: float | None) -> float:
    if sigma is None or not math.isfinite(float(sigma)):
        return 0.0
    excess = pos(float(sigma) - cfg.VOL_SIGMA_FLOOR)
    rate = min(cfg.VOL_COEFF * excess, cfg.VOL_CAP)
    return float(p_i) * rate


def liq_volume(abs_qty: float, adv90: float | None) -> float | None:
    if adv90 is None or not math.isfinite(float(adv90)) or float(adv90) <= 0:
        return None
    return float(abs_qty) / float(adv90)


def liq_addon_amount(
    p_i: float,
    lv: float | None,
    abs_qty: float,
    shares_outstanding: float | None,
) -> float:
    if lv is None or not math.isfinite(float(lv)) or float(lv) <= cfg.LIQ_LV_FLOOR:
        return 0.0
    rate = cfg.LIQ_RATE_LOW
    if (
        shares_outstanding is not None
        and math.isfinite(float(shares_outstanding))
        and float(shares_outstanding) > 0
        and float(abs_qty) > cfg.LIQ_OWNERSHIP_FLOOR * float(shares_outstanding)
    ):
        rate = cfg.LIQ_RATE_HIGH
    return float(p_i) * pos(float(lv) - cfg.LIQ_LV_FLOOR) * rate


def issuer_multiplier(w_j: float, n_j: float) -> float:
    k_j = 1.0 if n_j > 0 else 2.0
    excess = pos(float(w_j) - cfg.ISSUER_WEIGHT_FLOOR)
    span = cfg.ISSUER_WEIGHT_CAP - cfg.ISSUER_WEIGHT_FLOOR
    if span <= 0:
        return 0.0
    return min(k_j, k_j * excess / span)


def allocate_by_gmv(amount: float, g_i: float, g_sum: float) -> float:
    if g_sum is None or not math.isfinite(float(g_sum)) or float(g_sum) <= 0:
        return 0.0
    return float(amount) * float(g_i) / float(g_sum)


def fx_base_charge(x_c: float, rate: float) -> float:
    return float(x_c) * float(rate)


def fx_liq_charge(x_c: float, threshold: float, rate: float) -> float:
    if threshold is None or not math.isfinite(float(threshold)) or float(threshold) <= 0:
        return 0.0
    if float(x_c) <= float(threshold):
        return 0.0
    return float(x_c) * (float(x_c) / float(threshold) - 1.0) * float(rate)


def mkt_cap_usd(
    mkt_cap: float | None,
    mkt_cap_currency: str | None,
    trading_currency: str,
    fx_per_usd: float | None,
) -> float | None:
    """Convert mkt_cap to USD when possible; else None (exclude from small-issuer set)."""
    if mkt_cap is None or not math.isfinite(float(mkt_cap)) or float(mkt_cap) <= 0:
        return None
    ccy = (mkt_cap_currency or trading_currency or "").strip().upper()
    if ccy in {"", "USD"}:
        return float(mkt_cap)
    if fx_per_usd is None or not math.isfinite(float(fx_per_usd)) or float(fx_per_usd) <= 0:
        return None
    return float(mkt_cap) / float(fx_per_usd)
