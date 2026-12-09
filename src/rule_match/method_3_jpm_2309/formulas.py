"""Pure helpers for Method_3_JPM_2309. No I/O. No imports from other methods."""

from __future__ import annotations

import math
from typing import Any

from rule_match.method_3_jpm_2309 import config as cfg


def match_band(
    x: float,
    bands: tuple,
    top_gt: tuple | None = None,
) -> Any:
    """Match x against ordered bands.

    Each band is (lo, hi, value, mode) with mode in {lt, ge_lt, ge_le, gt}.
    ``top_gt`` is (threshold, value) for a strict greater-than top band.
    Exact lower endpoints of charged buckets are included (grid convention).
    """
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        raise ValueError("band input must be a finite number")
    for lo, hi, value, mode in bands:
        if mode == "lt":
            if x < hi:
                return value
        elif mode == "ge_lt":
            if lo <= x < hi:
                return value
        elif mode == "ge_le":
            if lo <= x <= hi:
                return value
        elif mode == "gt":
            if x > lo:
                return value
        else:
            raise ValueError(f"unknown band mode {mode!r}")
    if top_gt is not None:
        thr, value = top_gt
        if x > thr:
            return value
    raise ValueError(f"no band matched for value {x}")


def factor_decimal(pct_or_token: Any) -> tuple[float, str | None]:
    """Convert a grid percent or stress token to (decimal factor, stress_token|None)."""
    if pct_or_token in ("50%_stress", "max_stress"):
        return 0.0, str(pct_or_token)
    return float(pct_or_token) / 100.0, None


def linear_H(abs_e: float, h: float) -> float:
    """H_i(h) for linear exposure = h × |E_i|; 100% down uses |E_i|."""
    if abs_e is None or not math.isfinite(abs_e) or abs_e < 0:
        return 0.0
    if h is None or not math.isfinite(h) or h < 0:
        return 0.0
    return float(h) * float(abs_e)


def linear_baseline(abs_e: float, shock: float) -> float:
    return linear_H(abs_e, shock)


def liquidity_lookup(d_i: float | None, *, missing: bool) -> tuple[float, str | None, list[str]]:
    """Return (a_liq decimal, stress_token|None, flags)."""
    flags: list[str] = []
    if missing or d_i is None or not math.isfinite(float(d_i)) or float(d_i) < 0:
        flags.append("missing or unusable ADV20 → 50% Stress")
        return 0.0, cfg.LIQ_MISSING, flags
    raw = match_band(float(d_i), cfg.LIQ_BANDS, cfg.LIQ_TOP_GT)
    a, stress = factor_decimal(raw)
    if stress == "max_stress":
        flags.append("liquidity days > 10 → Max Stress")
    return a, stress, flags


def ownership_lookup(o_i: float | None, *, missing: bool) -> tuple[float, str | None, list[str]]:
    """o_i in percent. Return (a_own decimal, stress_token|None, flags)."""
    flags: list[str] = []
    if missing or o_i is None or not math.isfinite(float(o_i)) or float(o_i) < 0:
        flags.append("missing or unusable shares outstanding → 50% Stress")
        return 0.0, cfg.OWN_MISSING, flags
    raw = match_band(float(o_i), cfg.OWN_BANDS, cfg.OWN_TOP_GT)
    a, stress = factor_decimal(raw)
    return a, stress, flags


def cap_factors_for_mbar(mbar: float | None) -> tuple[float, float] | None:
    """Return (long_factor_decimal, short_factor_decimal) for a side-weighted USD-bn Mbar."""
    if mbar is None or not math.isfinite(float(mbar)):
        return None
    raw = match_band(float(mbar), cfg.CAP_BANDS, cfg.CAP_TOP_GT)
    long_pct, short_pct = raw
    return long_pct / 100.0, short_pct / 100.0


def vol_factor(vbar_pct: float | None) -> float:
    if vbar_pct is None or not math.isfinite(float(vbar_pct)):
        return 0.0
    raw = match_band(float(vbar_pct), cfg.VOL_BANDS, cfg.VOL_TOP_GT)
    a, _ = factor_decimal(raw)
    return a


def lean_factor(n_pct: float | None) -> float:
    if n_pct is None or not math.isfinite(float(n_pct)):
        return 0.0
    raw = match_band(float(n_pct), cfg.LEAN_BANDS, cfg.LEAN_TOP_GT)
    a, _ = factor_decimal(raw)
    return a


def issuer_factor(c_pct: float | None) -> float:
    if c_pct is None or not math.isfinite(float(c_pct)) or float(c_pct) < 0:
        return 0.0
    raw = match_band(float(c_pct), cfg.ISSUER_BANDS, cfg.ISSUER_TOP_GT)
    a, _ = factor_decimal(raw)
    return a


def industry_factor(c_pct: float | None) -> float:
    if c_pct is None or not math.isfinite(float(c_pct)) or float(c_pct) < 0:
        return 0.0
    raw = match_band(float(c_pct), cfg.INDUSTRY_BANDS, cfg.INDUSTRY_TOP_GT)
    a, _ = factor_decimal(raw)
    return a


def cn_country_factor(c_pct: float | None) -> float:
    if c_pct is None or not math.isfinite(float(c_pct)) or float(c_pct) < 0:
        return 0.0
    raw = match_band(float(c_pct), cfg.CN_BANDS, cfg.CN_TOP_GT)
    a, _ = factor_decimal(raw)
    return a


def stress_fallback_h(tokens: list[str | None]) -> float:
    """Largest applicable stress h among tokens; 0 if none."""
    h = 0.0
    for t in tokens:
        if t == "50%_stress":
            h = max(h, cfg.STRESS_50_H)
        elif t == "max_stress":
            h = max(h, cfg.STRESS_MAX_H)
    return h


def assemble_R_i(
    B_i: float,
    *,
    a_liq: float,
    a_own: float,
    a_cap: float,
    a_vol: float,
    a_lean: float,
    a_issuer: float,
    a_industry: float,
    a_country: float,
) -> float:
    return float(B_i) * (
        1.0
        + a_liq
        + a_own
        + a_cap
        + a_vol
        + a_lean
        + a_issuer
        + a_industry
        + a_country
    )


def capped_rules_amount(R_i: float, D_i: float, K_i: float) -> float:
    return min(float(K_i), max(float(R_i), float(D_i)))


def linear_spot_pnl(signed_mv: float, spot_factor: float) -> float:
    """P&L when local spot is multiplied by spot_factor (linear)."""
    return float(signed_mv) * (float(spot_factor) - 1.0)


def positive_loss(delta_v: float) -> float:
    return max(-float(delta_v), 0.0)


def portfolio_market_stress_loss(exposures: list[float], spot_factor: float) -> float:
    delta = sum(linear_spot_pnl(e, spot_factor) for e in exposures)
    return positive_loss(delta)


def issuer_stress_loss(issuer_exposure: float, spot_factor: float) -> float:
    return positive_loss(linear_spot_pnl(issuer_exposure, spot_factor))


def mkt_cap_usd_bn(
    mkt_cap: float | None,
    mkt_cap_currency: str | None,
) -> tuple[float | None, str | None]:
    """Return (USD billions, error). Non-USD caps are unusable (no invented FX)."""
    if mkt_cap is None or not math.isfinite(float(mkt_cap)) or float(mkt_cap) <= 0:
        return None, "missing or non-positive mkt_cap"
    ccy = (mkt_cap_currency or "").strip().upper()
    if ccy != "USD":
        if not ccy:
            return None, "mkt_cap_currency missing; market-cap factor needs USD"
        return None, (
            f"mkt_cap_currency {ccy} ≠ USD; no FX conversion for market-cap factor"
        )
    return float(mkt_cap) / cfg.MKT_CAP_USD_UNIT, None


def hv_as_decimal(hv: float | None) -> float | None:
    """Book stores annualized decimal (0.30). Guard against percent-scaled inputs."""
    if hv is None or not math.isfinite(float(hv)) or float(hv) < 0:
        return None
    v = float(hv)
    # If someone stored 30 meaning 30%, normalize; genuine 3000% vol is implausible.
    if v > 5.0:
        v = v / 100.0
    return v
