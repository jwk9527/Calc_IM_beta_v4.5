"""Maintainable parameters for Method_6_BNP_2025 (BNP A1 equity basket + A2 FX/IR).

Narrative: ``rules/Method_6_BNP_2025/M6_BNP2025.md``.
This package must not import method_1–5. Do not invent FX rates or market data.
"""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
RULE_SPEC = PROJECT_ROOT / "rules" / "Method_6_BNP_2025" / "M6_BNP2025.md"

METHOD_ID = "Method_6_BNP_2025"
METHOD_LABEL = "M6_BNP_2025"
METHOD_TITLE = "Method_6_BNP_2025 (BNP A1 equity basket + A2 FX/IR)"

CURRENCY_ORDER = ("USD", "HKD", "CNY", "CNH", "GBP", "EUR", "JPY", "SGD", "AUD", "CAD", "KRW", "TWD")

DEFAULT_BASE_CURRENCY = "USD"
EQUITY_RATE_CAP = 1.0  # A.7: per-name IM ≤ 100% of v_i

# Selection Universe defaults when m6_rH / m6_rU missing (Other Issuers).
DEFAULT_RH = 0.19
DEFAULT_RU = 0.25

# Missing m6_int_maturity → treat as 1.0y (falls in 0.5 < T ≤ 2 IR bucket).
DEFAULT_INT_MATURITY_YEARS = 1.0

ADV_FIELD = "adv90"

# Naked floor f(z) on unhedged share of basket GMV (A.3).
NAKED_FLOOR_BANDS = (
    (0.25, 0.0),
    (0.50, 0.25),
    (float("inf"), 0.30),
)

# 1% neutrality tolerance for non-EM groups (trial).
NON_EM_NEUTRAL_TOL = 0.01

# EM add-on (A.4).
EM_TIER_B = "B"
EM_TIER_C = "C"

# Liquidity day-volume tables (A.6): (r1, r2, r3, r4) for buckets 1–2.5, 2.5–5, 5–10, >10.
LIQ_TABLE_GENERAL = (0.025, 0.15, 0.25, 1.0)
LIQ_TABLE_DM_REPLACEMENT = (0.05, 0.20, 0.30, 1.0)
LIQ_TABLE_EM_REPLACEMENT = (0.10, 0.25, 0.40, 1.0)
LIQ_NAME_SHARE_TRIGGER = 0.02  # v_i/G
LIQ_B5_SHARE_TRIGGER = 0.15  # B5/G where B5 = sum v_i for d_i > 5

# FX currency tier rates (B.1 / B3 Currency).
FX_TIER_RATE = {"A": 0.04, "B": 0.10, "C": 0.15, "D": 0.25}
DEFAULT_FX_TIER = "D"  # unknown non-base currency: conservative D; base → skip FX

# Large FX extra: X_c > 6R → (X_c - 6R) (B.2).
LARGE_FX_MULTIPLE = 6.0

# IR maturity buckets and rates by currency tier (B.3).
# Buckets: T<=0.5, 0.5<T<=2, 2<T<=5, T>5
IR_RATES = {
    "A": (0.0, 0.01, 0.02, 0.03),
    "B": (0.0, 0.02, 0.03, 0.05),
    "C": (0.0, 0.04, 0.06, 0.08),
    "D": (0.0, 0.08, 0.10, 0.12),
}

# Issuer ownership financing thresholds (A.2).
ISSUER_OWN_LIMIT = 0.09
ISSUER_OWN_LIMIT_EM_INCOME = 0.05

# --- B3 market extract: Equity / Currency / Leverage PB / Leverage Swap ---
# Equity A = non-EM; B/C = EM tiers for pairing & EM add-on.
MARKET_TABLE: dict[str, dict[str, str]] = {
    "Canada": {"equity": "A", "debt": "A", "currency": "A", "pb": "Yes", "swap": "Yes"},
    "China": {"equity": "B", "debt": "B", "currency": "B", "pb": "No", "swap": "Yes"},
    "France": {"equity": "A", "debt": "A", "currency": "A", "pb": "Yes", "swap": "Yes"},
    "Germany": {"equity": "A", "debt": "A", "currency": "A", "pb": "Yes", "swap": "Yes"},
    "Great Britain": {"equity": "A", "debt": "A", "currency": "A", "pb": "Yes", "swap": "Yes"},
    "Hong Kong": {"equity": "B", "debt": "B", "currency": "B", "pb": "Yes", "swap": "Yes"},
    "Japan": {"equity": "A", "debt": "A", "currency": "A", "pb": "Yes", "swap": "Yes"},
    "Netherlands": {"equity": "A", "debt": "A", "currency": "A", "pb": "Yes", "swap": "Yes"},
    "Singapore": {"equity": "B", "debt": "B", "currency": "B", "pb": "Yes", "swap": "Yes"},
    "South Korea": {"equity": "B", "debt": "B", "currency": "B", "pb": "No", "swap": "No"},
    "Taiwan": {"equity": "B", "debt": "B", "currency": "B", "pb": "No", "swap": "No"},
    "USA": {"equity": "A", "debt": "A", "currency": "A", "pb": "Yes", "swap": "Yes"},
}

# Country / region aliases → canonical MARKET_TABLE key.
COUNTRY_ALIASES: dict[str, str] = {
    "US": "USA",
    "USA": "USA",
    "UNITED STATES": "USA",
    "UNITED STATES OF AMERICA": "USA",
    "AMERICA": "USA",
    "CA": "Canada",
    "CAN": "Canada",
    "CANADA": "Canada",
    "CN": "China",
    "CHN": "China",
    "CHINA": "China",
    "PRC": "China",
    "A-SHARE": "China",
    "ASHARE": "China",
    "FR": "France",
    "FRA": "France",
    "FRANCE": "France",
    "DE": "Germany",
    "DEU": "Germany",
    "GERMANY": "Germany",
    "GB": "Great Britain",
    "GBR": "Great Britain",
    "UK": "Great Britain",
    "UNITED KINGDOM": "Great Britain",
    "GREAT BRITAIN": "Great Britain",
    "HK": "Hong Kong",
    "HKG": "Hong Kong",
    "HONG KONG": "Hong Kong",
    "HONGKONG": "Hong Kong",
    "JP": "Japan",
    "JPN": "Japan",
    "JAPAN": "Japan",
    "NL": "Netherlands",
    "NLD": "Netherlands",
    "NETHERLANDS": "Netherlands",
    "SG": "Singapore",
    "SGP": "Singapore",
    "SINGAPORE": "Singapore",
    "KR": "South Korea",
    "KOR": "South Korea",
    "SOUTH KOREA": "South Korea",
    "KOREA": "South Korea",
    "TW": "Taiwan",
    "TWN": "Taiwan",
    "TAIWAN": "Taiwan",
    "AU": "Australia",  # not in extract; handled as unknown
    "AUSTRALIA": "Australia",
}

# Currency code → B3 Currency tier (from market Currency column + common codes).
CURRENCY_TIER: dict[str, str] = {
    "USD": "A",
    "CAD": "A",
    "EUR": "A",
    "GBP": "A",
    "JPY": "A",
    "CHF": "A",
    "AUD": "A",
    "NZD": "A",
    "HKD": "B",
    "CNY": "B",
    "CNH": "B",
    "SGD": "B",
    "KRW": "B",
    "TWD": "B",
    "INR": "C",
    "BRL": "C",
    "MXN": "C",
    "ZAR": "C",
    "TRY": "D",
    "RUB": "D",
    "ARS": "D",
}

ASSUMPTIONS = (
    "Amounts converted to base_currency (default USD) via Excel FX_perUSD before all M6 steps; "
    "USD blank FX_perUSD → 1; missing FX for non-base → row skipped/flagged (no invented FX). "
    "Missing m6_rH/m6_rU → Other Issuers 19%/25%. "
    "Missing m6_int_maturity → 1.0y (0.5<T≤2 IR bucket). "
    "Non-EM long/short paired basket-wide; EM paired same-country (parent_country / exchange_region). "
    "Unknown equity market → treated as non-EM for pairing (noted). "
    "Two-pass R: base+EM+liq → temporary R; then concentration and large FX extras. "
    "Optional financing columns blank → UNKNOWN; UNKNOWN keeps name in A1 basket for now. "
    "FULLY_MARGINED / failed financing → 100% (or override) and out of A1 GMV. "
    "C_c = 0 unless m6_is_fx_cash_leg / channel marks FX/cash/forward legs. "
    "IR risk only when FX-leg rows provide exposure (+ maturity). "
    "Issuer % of free-float/mkt-cap financing gate skipped (UNKNOWN) when those scalars missing. "
    "Major-index exclusion for pos/Top5 concentration only when m6_is_major_index=1."
)

CURRENCY_RULE = (
    "All M6 calcs in base_currency using FX_perUSD (local units per 1 USD). "
    "Compare card exposes combined_req under the base currency key."
)


def canonical_market(raw: str | None) -> str | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if text in MARKET_TABLE:
        return text
    key = text.upper().replace("_", " ").strip()
    compact = key.replace(" ", "")
    if key in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[key]
    if compact in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[compact]
    # Title-case lookup
    titled = text.strip().title()
    if titled in MARKET_TABLE:
        return titled
    return COUNTRY_ALIASES.get(key)


def market_row(raw: str | None) -> dict[str, str] | None:
    canon = canonical_market(raw)
    if canon is None:
        return None
    return MARKET_TABLE.get(canon)


def equity_tier(raw: str | None) -> str | None:
    row = market_row(raw)
    if row is None:
        return None
    return row.get("equity")


def is_em_market(raw: str | None) -> bool:
    tier = equity_tier(raw)
    return tier in {"B", "C"}


def currency_tier(ccy: str | None, *, base_currency: str = DEFAULT_BASE_CURRENCY) -> str | None:
    c = (ccy or "").strip().upper()
    b = (base_currency or "").strip().upper() or DEFAULT_BASE_CURRENCY
    if not c:
        return None
    if c == b:
        return None  # no FX charge on base
    if c in CURRENCY_TIER:
        return CURRENCY_TIER[c]
    return DEFAULT_FX_TIER


def fx_rate_for_tier(tier: str | None) -> float:
    if tier is None:
        return 0.0
    return float(FX_TIER_RATE.get(tier, FX_TIER_RATE[DEFAULT_FX_TIER]))


def ir_rate(tier: str | None, maturity_years: float) -> float:
    t = tier or DEFAULT_FX_TIER
    rates = IR_RATES.get(t, IR_RATES[DEFAULT_FX_TIER])
    m = float(maturity_years)
    if m <= 0.5:
        return rates[0]
    if m <= 2.0:
        return rates[1]
    if m <= 5.0:
        return rates[2]
    return rates[3]


def ir_bucket_index(maturity_years: float) -> int:
    m = float(maturity_years)
    if m <= 0.5:
        return 0
    if m <= 2.0:
        return 1
    if m <= 5.0:
        return 2
    return 3


def parameters_used() -> dict:
    return {
        "method_id": METHOD_ID,
        "method_label": METHOD_LABEL,
        "method_title": METHOD_TITLE,
        "rule_spec": str(RULE_SPEC.name),
        "rule_spec_path": str(RULE_SPEC),
        "currency_rule": CURRENCY_RULE,
        "assumptions": ASSUMPTIONS,
        "default_base_currency": DEFAULT_BASE_CURRENCY,
        "default_rH": DEFAULT_RH,
        "default_rU": DEFAULT_RU,
        "default_int_maturity_years": DEFAULT_INT_MATURITY_YEARS,
        "equity_rate_cap": EQUITY_RATE_CAP,
        "adv_field": ADV_FIELD,
        "fx_tier_rate": dict(FX_TIER_RATE),
        "liq_tables": {
            "general": LIQ_TABLE_GENERAL,
            "dm_replacement": LIQ_TABLE_DM_REPLACEMENT,
            "em_replacement": LIQ_TABLE_EM_REPLACEMENT,
        },
        "market_extract_keys": sorted(MARKET_TABLE.keys()),
    }
