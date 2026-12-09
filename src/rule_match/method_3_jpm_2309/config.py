"""Maintainable parameters for Method_3_JPM_2309.

Narrative and formulas come from ``rules/Method_3_JPM_2309/M3.md``.
Worked calculation and open quoting questions in that file are not encoded here.

This package must not import method_1_gs_1806 or method_2_citi_19.
Change grids and rates here, not at call sites.
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
RULE_SPEC_PATH = PROJECT_ROOT / "rules" / "Method_3_JPM_2309" / "M3.md"

METHOD_ID = "Method_3_JPM_2309"
METHOD_LABEL = "M3_JPM_2309"
METHOD_TITLE = "Method_3_JPM_2309 (house margin: baseline + add-ons + stress + FX)"

CURRENCY_ORDER = ("USD", "HKD", "CNY")

# Parent-country baseline shock magnitudes (positive number; applied both ways via H_i).
BASELINE_SHOCK = {
    "CN": 0.15,
    "HK": 0.10,
    "US": 0.10,
    "GB": 0.10,
    "CA": 0.10,
}
DEFAULT_BASELINE_SHOCK = 0.10  # unrecognized country: no invented CN surcharge
COUNTRY_CONCENTRATION_ELIGIBLE = frozenset({"CN"})

# Volatility input: book stores annualized decimal HV (e.g. 0.30 = 30%).
# Portfolio vbar multiplies by 100 for the percent grid.
HV_WINDOW_DEFAULT = "hv90"  # one of hv20 / hv60 / hv90
HV_FIELD_BY_WINDOW = {
    "hv20": "hv20",
    "hv60": "hv60",
    "hv90": "hv90",
    "20": "hv20",
    "60": "hv60",
    "90": "hv90",
}

# Liquidity uses ADV20 / s_lq_days20 (identical to |Q|/ADV20).
ADV_FIELD = "adv20"
LQ_DAYS_FIELD = "s_lq_days20"

# Market-cap grid is in USD billions. Only USD mkt_cap is usable (no invented FX).
MKT_CAP_USD_UNIT = 1_000_000_000.0

# Issuer key fallback when the book has no dedicated issuer id.
ISSUER_KEY_RULE = (
    "Issuer group key = canonical_id (stable listing id). "
    "The v4.1 cash book has no separate issuer field; same-listing lots are already netted."
)

# ---------------------------------------------------------------------------
# Factor grids: percentages of underlier baseline. Divide by 100 before use.
# Band mode: lt / ge_lt / ge_le / gt  (see formulas.match_band).
# Stress tokens: "50%_stress" | "max_stress" → numeric factor 0 + D_i fallback.
# ---------------------------------------------------------------------------

# Liquidity days d_i
LIQ_BANDS = (
    (None, 0.25, 0.0, "lt"),
    (0.25, 0.5, 25.0, "ge_lt"),
    (0.5, 1.0, 50.0, "ge_lt"),
    (1.0, 1.5, 100.0, "ge_lt"),
    (1.5, 2.0, 150.0, "ge_lt"),
    (2.0, 3.0, 200.0, "ge_lt"),
    (3.0, 4.0, 250.0, "ge_lt"),
    (4.0, 5.0, 300.0, "ge_lt"),
    (5.0, 10.0, 500.0, "ge_le"),  # top numeric band includes 10; next is >
)
LIQ_TOP_GT = (10.0, "max_stress")
LIQ_MISSING = "50%_stress"

# Ownership o_i in percent (0.1% ownership → 0.1)
OWN_BANDS = (
    (None, 5.0, 0.0, "lt"),
    (5.0, 7.5, 50.0, "ge_lt"),
    (7.5, 10.0, 150.0, "ge_le"),
)
OWN_TOP_GT = (10.0, 200.0)
OWN_MISSING = "50%_stress"

# Side-weighted market cap Mbar_s in USD bn
CAP_BANDS = (
    (None, 0.5, (400.0, 500.0), "lt"),
    (0.5, 1.0, (300.0, 400.0), "ge_lt"),
    (1.0, 3.0, (100.0, 200.0), "ge_le"),
)
CAP_TOP_GT = (3.0, (0.0, 0.0))

# Portfolio weighted vol vbar in percent
VOL_BANDS = (
    (None, 40.0, 0.0, "lt"),
    (40.0, 55.0, 10.0, "ge_lt"),
    (55.0, 75.0, 25.0, "ge_lt"),
    (75.0, 100.0, 50.0, "ge_le"),
)
VOL_TOP_GT = (100.0, 75.0)

# Absolute portfolio lean n in percent
LEAN_BANDS = (
    (None, 10.0, 0.0, "lt"),
    (10.0, 20.0, 20.0, "ge_lt"),
    (20.0, 35.0, 35.0, "ge_lt"),
    (35.0, 50.0, 50.0, "ge_lt"),
    (50.0, 75.0, 75.0, "ge_le"),
)
LEAN_TOP_GT = (75.0, 100.0)

# Net issuer concentration C_g in percent
ISSUER_BANDS = (
    (None, 5.0, 0.0, "lt"),
    (5.0, 7.5, 50.0, "ge_lt"),
    (7.5, 10.0, 75.0, "ge_lt"),
    (10.0, 15.0, 100.0, "ge_lt"),
    (15.0, 25.0, 150.0, "ge_lt"),
    (25.0, 35.0, 200.0, "ge_lt"),
    (35.0, 50.0, 250.0, "ge_le"),
)
ISSUER_TOP_GT = (50.0, 300.0)

# Net industry concentration
INDUSTRY_BANDS = (
    (None, 10.0, 0.0, "lt"),
    (10.0, 15.0, 25.0, "ge_lt"),
    (15.0, 25.0, 50.0, "ge_lt"),
    (25.0, 50.0, 100.0, "ge_le"),
)
INDUSTRY_TOP_GT = (50.0, 200.0)

# Net CN country concentration (only CN is charged)
CN_BANDS = (
    (None, 15.0, 0.0, "lt"),
    (15.0, 25.0, 13.0, "ge_lt"),
    (25.0, 35.0, 25.0, "ge_lt"),
    (35.0, 50.0, 38.0, "ge_le"),
)
CN_TOP_GT = (50.0, 50.0)

# Stress fallback magnitudes for D_i = H_i(h)
STRESS_50_H = 0.50
STRESS_MAX_H = 1.00

# Portfolio stress scenarios (linear cash book: vol/rates P&L = 0).
# Spot factor applies to all names in the sleeve for market scenarios.
MARKET_SPOT_SCENARIOS = (
    ("equity_market_selloff", 0.80),
    ("market_rally_1", 1.15),
    ("market_rally_2", 1.15),  # vol×0.5 ignored on linear book
    ("equity_commodity_selloff_1", 0.90),
    ("equity_commodity_selloff_2", 0.85),
    ("equity_commodity_selloff_3", 0.80),
    ("equity_commodity_selloff_4", 0.80),
    ("equity_commodity_selloff_5", 0.80),
    ("broad_market_shock", 0.80),
)
# Rates-only / vol-only with base spot → 0 on linear book (listed for completeness).
ZERO_PNL_SCENARIOS = (
    "flight_to_quality",
    "rates_rise",
)
ISSUER_DEFAULT_SPOT = 0.00
ISSUER_RALLY_SPOT = 2.00

# FX schedule: factor by currency code. Margin currency charge is always 0.
MARGIN_CURRENCY_DEFAULT = "USD"
FX_RATE_3 = frozenset(
    {"AUD", "GBP", "CAD", "DKK", "EUR", "HKD", "JPY", "NZD", "NOK", "SEK", "CHF"}
)
FX_RATE_8 = frozenset(
    {"CLP", "CNY", "COP", "CZK", "INR", "ILS", "MYR", "MXN", "PHP", "PLN", "SGD"}
)
FX_RATE_10 = frozenset(
    {"ARS", "BRL", "HUF", "IDR", "KWD", "QAR", "SAR", "THB", "AED"}
)
# Crossed out in the schedule — treat like unlisted (need explicit rate input).
FX_CROSSED_OUT = frozenset({"TRY", "RUB"})

FX_FACTOR_BY_TIER = {
    3: 0.03,
    8: 0.08,
    10: 0.10,
}

# Optional explicit FX rates: units of margin currency per 1 unit of foreign c.
# Empty by default — do not invent rates. The rate is only used for
# R_FX_margin_ccy; local R_FX = f_c × |Z_c| is applied from the schedule
# without a rate.
# Example placeholder (commented): {"HKD": 0.128, "CNY": 0.14}
FX_RATES_TO_MARGIN: dict[str, float] = {}

CURRENCY_RULE = (
    "Each sleeve's equity IM is in its listing trading currency. "
    "Stress tests and the floor are run on the same-currency book only. "
    "No invented cross-currency grand total. "
    "After same-currency IM, a foreign sleeve (c ≠ margin currency, default USD) "
    "adds the local FX add-on R_FX = f_c × |NMV| from the schedule; "
    "margin-currency sleeves have R_FX = 0. "
    "An explicit FX rate in FX_RATES_TO_MARGIN is optional and only used "
    "for the margin-currency equivalent; it is not required to apply the local add-on."
)

LINEAR_BOOK_RULE = (
    "v4.1 book is cash/linear equity. H_i(h) = h × |E_i|; H_i(1) = |E_i|. "
    "Vol and rates shocks contribute 0 P&L. Issuer default uses spot ×0; "
    "issuer rally uses spot ×2."
)


def fx_factor_for(currency: str) -> float | None:
    """Return the schedule factor for a currency, or None if unlisted/crossed-out."""
    c = (currency or "").strip().upper()
    if not c or c in FX_CROSSED_OUT:
        return None
    if c in FX_RATE_3:
        return FX_FACTOR_BY_TIER[3]
    if c in FX_RATE_8:
        return FX_FACTOR_BY_TIER[8]
    if c in FX_RATE_10:
        return FX_FACTOR_BY_TIER[10]
    return None


def parent_country_for(market: str, exchange_region: str = "") -> str | None:
    """Map listing market / region to {HK, US, CN, GB, CA}. A-shares → CN."""
    m = (market or "").strip().upper()
    if m in BASELINE_SHOCK:
        return m
    # Common aliases
    if m in {"SH", "SZ", "A", "ASHARE", "A-SHARE"}:
        return "CN"
    region = (exchange_region or "").strip().upper()
    if region in BASELINE_SHOCK:
        return region
    if "CN" in region or "CHINA" in region or "ASHARE" in region.replace(" ", ""):
        return "CN"
    if region in {"US", "USA", "AMERICA"}:
        return "US"
    if region in {"HK", "HKG", "HONG KONG", "HONGKONG"}:
        return "HK"
    if region in {"GB", "UK", "UNITED KINGDOM"}:
        return "GB"
    if region in {"CA", "CAN", "CANADA"}:
        return "CA"
    return None


def baseline_shock_for(country: str | None) -> float:
    if country and country in BASELINE_SHOCK:
        return float(BASELINE_SHOCK[country])
    return float(DEFAULT_BASELINE_SHOCK)


def parameters_used() -> dict:
    return {
        "method_id": METHOD_ID,
        "method_label": METHOD_LABEL,
        "method_title": METHOD_TITLE,
        "rule_spec": str(RULE_SPEC_PATH.name),
        "rule_spec_path": str(RULE_SPEC_PATH),
        "currency_rule": CURRENCY_RULE,
        "linear_book_rule": LINEAR_BOOK_RULE,
        "issuer_key_rule": ISSUER_KEY_RULE,
        "baseline_shock": dict(BASELINE_SHOCK),
        "default_baseline_shock": DEFAULT_BASELINE_SHOCK,
        "country_concentration_eligible": sorted(COUNTRY_CONCENTRATION_ELIGIBLE),
        "hv_window_default": HV_WINDOW_DEFAULT,
        "adv_field": ADV_FIELD,
        "lq_days_field": LQ_DAYS_FIELD,
        "margin_currency_default": MARGIN_CURRENCY_DEFAULT,
        "fx_rates_to_margin": dict(FX_RATES_TO_MARGIN),
        "fx_tiers": {
            "3%": sorted(FX_RATE_3),
            "8%": sorted(FX_RATE_8),
            "10%": sorted(FX_RATE_10),
            "crossed_out": sorted(FX_CROSSED_OUT),
        },
        "stress_50_h": STRESS_50_H,
        "stress_max_h": STRESS_MAX_H,
        "market_spot_scenarios": [list(x) for x in MARKET_SPOT_SCENARIOS],
        "issuer_default_spot": ISSUER_DEFAULT_SPOT,
        "issuer_rally_spot": ISSUER_RALLY_SPOT,
        "grids": {
            "liquidity": "see LIQ_BANDS / LIQ_TOP_GT / LIQ_MISSING",
            "ownership": "see OWN_BANDS / OWN_TOP_GT / OWN_MISSING",
            "market_cap": "see CAP_BANDS / CAP_TOP_GT (long, short) %",
            "vol": "see VOL_BANDS / VOL_TOP_GT",
            "lean": "see LEAN_BANDS / LEAN_TOP_GT",
            "issuer": "see ISSUER_BANDS / ISSUER_TOP_GT",
            "industry": "see INDUSTRY_BANDS / INDUSTRY_TOP_GT",
            "cn": "see CN_BANDS / CN_TOP_GT",
        },
    }
