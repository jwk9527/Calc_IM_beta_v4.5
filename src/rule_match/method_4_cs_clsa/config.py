"""Maintainable parameters for Method_4_CS_CLSA.

Narrative and formulas come from ``rules/Method_4_CS_CLSA/M4.md``.
This package must not import method_1 / method_2 / method_3.
Change rates here, not at call sites. Do not invent FX rates or country tiers.
"""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
RULE_SPEC_PATH = PROJECT_ROOT / "rules" / "Method_4_CS_CLSA" / "M4.md"

METHOD_ID = "Method_4_CS_CLSA"
METHOD_LABEL = "M4_CS_CLSA"
METHOD_TITLE = "Method_4_CS_CLSA (unhedged base + add-ons; manual DR hedge)"

CURRENCY_ORDER = ("USD", "HKD", "CNY", "GBP", "CAD")

# Country-of-risk tiers. Exposure currency selects the calculation bucket.
KNOWN_PARENT_COUNTRIES = frozenset({"HK", "US", "GB", "CA", "CN"})
TIER1_COUNTRIES = frozenset({"HK", "US", "GB", "CA"})

UNHEDGED_BASE_RATE = {
    "HK": 0.15,
    "US": 0.15,
    "GB": 0.15,
    "CA": 0.15,
    "CN": 0.225,
}
PAIR_BASE_RATE = {
    "HK": 0.05,
    "US": 0.05,
    "GB": 0.05,
    "CA": 0.05,
    "CN": 0.10,
}

# Add-on parameters (decimals).
HV_REF = 0.50
LIQ_THRESHOLD = 0.20  # days of ADTV; at or below → zero
LIQ_COEFF = 0.03
CONC_THRESHOLD = 0.05  # |U|/G; at or below → zero
CONC_COEFF = 0.40
BIAS_THRESHOLD = 0.75  # dominant side share of G
BIAS_COEFF = 0.40
RATE_CAP = 1.0

ADV_FIELD = "adv90"
HV_FIELD = "hv90"

CURRENCY_RULE = (
    "Entire calculation is independent per trading-currency sleeve. "
    "No standalone FX add-on. FX_perUSD (local currency per 1 USD) is used only "
    "when converting matched legs of a flagged cross-currency DR pair to USD, "
    "and optionally for reporting. Do not invent FX rates. "
    "Per-currency IM remains the primary output; there is no mixed-unit official total."
)

DR_RULE = (
    "DR hedges are manual only (DR_hedge_flag / DR_pair_id / DR_leg / DR_ratio). "
    "Same ticker long/short is never a DR hedge. Incomplete or invalid flags "
    "leave both legs unhedged with a note. Cross-currency pairs need FX_perUSD "
    "on both legs; the pair charge is kept in USD and not double-counted into "
    "local books. Residuals stay unhedged in their own currency books. "
    "L/S/G use all security lines before splitting paired vs unhedged quantities."
)

PREFERRED_NOTE = (
    "Current books are ordinary equities. If a preferred appears, apply the same "
    "unhedged schedule; preferred-specific PB policy is out of scope this round."
)

CASE_BY_CASE_NOTE = (
    "MLP / SPAC / control-holder / unregistered case-by-case paths are skipped "
    "this round; listed lines are treated as ordinary equity unless DR-flagged."
)


def parent_country_for(market: str, exchange_region: str = "") -> str | None:
    """Map listing market / region to {HK, US, CN, GB, CA}. A-shares → CN."""
    m = (market or "").strip().upper()
    if m in KNOWN_PARENT_COUNTRIES:
        return m
    if m in {"SH", "SZ", "A", "ASHARE", "A-SHARE"}:
        return "CN"
    region = (exchange_region or "").strip().upper()
    if region in KNOWN_PARENT_COUNTRIES:
        return region
    compact = region.replace(" ", "")
    if "CN" in region or "CHINA" in region or "ASHARE" in compact:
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


def unhedged_base_for(country: str | None) -> float | None:
    if country and country in UNHEDGED_BASE_RATE:
        return float(UNHEDGED_BASE_RATE[country])
    return None


def pair_base_for(country: str | None) -> float | None:
    if country and country in PAIR_BASE_RATE:
        return float(PAIR_BASE_RATE[country])
    return None


def parameters_used() -> dict:
    return {
        "method_id": METHOD_ID,
        "method_label": METHOD_LABEL,
        "method_title": METHOD_TITLE,
        "rule_spec": str(RULE_SPEC_PATH.name),
        "rule_spec_path": str(RULE_SPEC_PATH),
        "currency_rule": CURRENCY_RULE,
        "dr_rule": DR_RULE,
        "preferred_note": PREFERRED_NOTE,
        "case_by_case_note": CASE_BY_CASE_NOTE,
        "unhedged_base_rate": dict(UNHEDGED_BASE_RATE),
        "pair_base_rate": dict(PAIR_BASE_RATE),
        "known_parent_countries": sorted(KNOWN_PARENT_COUNTRIES),
        "hv_ref": HV_REF,
        "liq_threshold": LIQ_THRESHOLD,
        "liq_coeff": LIQ_COEFF,
        "conc_threshold": CONC_THRESHOLD,
        "conc_coeff": CONC_COEFF,
        "bias_threshold": BIAS_THRESHOLD,
        "bias_coeff": BIAS_COEFF,
        "rate_cap": RATE_CAP,
        "adv_field": ADV_FIELD,
        "hv_field": HV_FIELD,
    }
