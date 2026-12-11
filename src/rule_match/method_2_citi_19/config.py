"""Maintainable parameters for Method_2_CITI_19.

Formulas and locked conventions come from the desensitized rule text
``rules/Method_2_CITI_19/M2.md``. Market class (developed / emerging) lives
only in this method, not in a global or Step-1 config.

This package must not import ``method_1_gs_1806`` or its config.
Change numbers here, not at call sites.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
RULE_SPEC_PATH = PROJECT_ROOT / "rules" / "Method_2_CITI_19" / "M2.md"

METHOD_ID = "Method_2_CITI_19"
METHOD_LABEL = "M2_CITI_19"
METHOD_TITLE = "Method_2_CITI_19 (packaged base + add-ons)"

# Developed: US / HK listings (USD, HKD). Emerging: A-share (CNY).
DEVELOPED_MARKETS = frozenset({"US", "HK"})
EMERGING_MARKETS = frozenset({"CN"})
DEVELOPED_CURRENCIES = frozenset({"USD", "HKD"})
EMERGING_CURRENCIES = frozenset({"CNY"})

MARKET_GROUP_DEVELOPED = "developed"
MARKET_GROUP_EMERGING = "emerging"

# Market-shock rate and Gains Factor on the opposing side.
DM_SHOCK_RATE = 0.25
DM_GAINS_FACTOR = 0.50
EM_SHOCK_RATE = 0.3125
EM_GAINS_FACTOR = 0.25

DM_MIN_MARGIN_RATE = 0.125
EM_MIN_MARGIN_RATE = 0.188

CONCENTRATION_SHOCK_RATE = 0.50

# Small-cap lines, in listing-currency units. At or below the line is 微盘及小盘.
# 80亿 USD, 100亿 HKD, 200亿 CNY.
YI = 100_000_000
SMALL_CAP_LINE = {
    "US": 80 * YI,
    "HK": 100 * YI,
    "CN": 200 * YI,
}
SMALL_CAP_LINE_BY_CURRENCY = {
    "USD": SMALL_CAP_LINE["US"],
    "HKD": SMALL_CAP_LINE["HK"],
    "CNY": SMALL_CAP_LINE["CN"],
}

# m(r) breakpoints; endpoints step UP into the higher bucket.
# r < 0.25 → 1.0; 0.25 ≤ r < 0.50 → 1.125; 0.50 ≤ r < 0.75 → 1.25; r ≥ 0.75 → 1.5
SMALL_CAP_MULTIPLIER_BREAKS = (
    (0.25, 1.0),
    (0.50, 1.125),
    (0.75, 1.25),
)
SMALL_CAP_MULTIPLIER_TOP = 1.5

# Liquidity days bands.
LIQ_D_ZERO = 0.5          # d <= 0.5 → 0
LIQ_D_FULL = 5.0          # d >= 5 → 100% of full V_i
LIQ_MID_COEFF = 0.04      # 0.04(d-0.5) × [V_i × (d-0.5)/d]

# Position-concentration tranches: (lo, hi, rate). T(x;a,b)=[min(x,b)-a]_+
POSITION_CONC_TRANCHES = (
    (0.00, 0.05, 0.00),
    (0.05, 0.15, 0.10),
    (0.15, 0.30, 0.20),
    (0.30, 0.50, 0.30),
    (0.50, 1.00, 1.00),
)

# Sector-concentration tranches (used when the Positions table is not all-blank).
SECTOR_CONC_TRANCHES = (
    (0.00, 0.25, 0.00),
    (0.25, 0.50, 0.10),
    (0.50, 1.00, 0.15),
)
SECTOR_ALL_BLANK_RATE = 0.10

# Volatility add-on: 0.50 × [HV90 - 0.80]_+ × full V_i.
VOL_RATE = 0.50
VOL_THRESHOLD = 0.80

CURRENCY_ORDER = ("USD", "HKD", "CNY")

CURRENCY_RULE = (
    "M2 computes a unified USD portfolio. Each usable leg is converted with "
    "FX_perUSD (local per 1 USD; USD blank → 1). Missing/non-positive FX on a "
    "non-USD row excludes that row from USD calculations. Per-currency totals, "
    "when shown, are USD amounts attributed back to that currency's legs — not "
    "independently computed local-currency books."
)

NETTING_RULE = (
    "Same-security long and short legs are not netted. Prefer portfolio.lots when "
    "non-empty (else underlyings). Each leg keeps its sign. Security-level measures "
    "(liquidity Q, position Leg |MV| USD, concentration max, small-cap r) sum absolute values "
    "across that security's legs. ADR marked by DR_hedge_flag is not merged into the "
    "same security's long/short legs."
)

ADDON_NOTIONAL_RULE = (
    "Every add-on (liquidity, position concentration, sector concentration, volatility) "
    "is applied to full notional Leg |MV| USD / G, not to residual notional Leg |MV| USD × (1 − base_rate). "
    "base_rate = M_base / G is used only to allocate Leg Base USD = base_rate × Leg |MV| USD. "
    "Total IM may exceed Leg |MV| USD."
)

INDUSTRIAL_RULE = (
    "Industrial is optional free text (as typed, after trim) and is read as an Industry "
    "Group. It is mapped to an Industry Sector using the Industry Sector / Industry Group "
    "table (M5_a screenshot; rates of that table are NOT used by M2). An input that is "
    "already an Industry Sector name maps to that sector. Sector baskets are grouped by "
    "the mapped sector across currencies in unified USD (no currency-split baskets). "
    "Filled text not in the table (including former free-text / alias labels) is packed "
    "into one shared outside-list basket ind_unlisted; no M5 r_s rate is applied. Blank "
    "industrial also belongs to that outside-list basket (no separate ind_null basket). "
    "Internal display tags look like ind_…. If every Positions row is blank, a flat 10% "
    "sector add-on applies on each leg's full Leg |MV| USD (insurance; unchanged). "
    "Otherwise blank legs join ind_unlisted and go through the official sector schedule "
    "on portfolio USD GMV."
)

# Industry Sector → Industry Groups (HSBC Industry Sector / Industry Group table).
# Only the classification is used by M2; the table's r_s rates belong to M5 only.
SECTOR_INDUSTRY_GROUPS: dict[str, tuple[str, ...]] = {
    "Basic Materials": (
        "Chemicals", "Forest Products & Paper", "Iron / Steel", "Mining",
    ),
    "Consumer Non-Cyclical": (
        "Agriculture", "Beverages", "Biotechnology", "Commercial Services",
        "Cosmetics / Personal Care", "Food", "Healthcare-Products",
        "Healthcare-Services", "Household Products/Wares", "Pharmaceuticals",
    ),
    "Utilities": ("Electric", "Gas", "Water"),
    "Diversified": ("Holding Companies-Diversified",),
    "Communications": ("Advertising", "Internet", "Media", "Telecommunications"),
    "Industrial": (
        "Aerospace / Defence", "Building Materials", "Electrical Compo & Equip",
        "Electronics", "Engineering & Construction", "Environmental Control",
        "Hand/Machine Tools", "Machinery-Construct & Mining", "Machinery-Diversified",
        "Metal Fabricate / Hardware", "Miscellaneous Manufacturing",
        "Packaging & Containers", "Shipbuilding", "Transportation", "Trucking & Leasing",
    ),
    "Technology": ("Computers", "Office / Business Equip", "Semiconductors", "Software"),
    "Energy": (
        "Coal", "Energy-Alternate Sources", "Oil & Gas", "Oil & Gas Services", "Pipelines",
    ),
    "Financial": (
        "Banks", "Closed-end Funds", "Country Funds - Closed-end",
        "Diversified Financial Services", "Insurance", "Investment Companies",
        "Real Estate", "REITS", "Savings & Loans", "Venture Capital",
    ),
    "Consumer Cyclical": (
        "Airlines", "Apparel", "Auto Manufacturers", "Auto Parts & Equipment",
        "Distribution / Wholesale", "Entertainment", "Food Service", "Home Builders",
        "Home Furnishings", "Housewares", "Leisure Time", "Lodging",
        "Office Furnishings", "Retail", "Storage / Warehousing", "Textiles",
        "Toys / Games / Hobbies",
    ),
}

# Spellings of sector names as printed in the table (with comma).
SECTOR_NAME_ALIASES: dict[str, str] = {
    "Consumer, Non-cyclical": "Consumer Non-Cyclical",
    "Consumer, Cyclical": "Consumer Cyclical",
}


def _industry_lookup_key(text: str) -> str:
    return " ".join(text.split()).lower()


# Shared basket label for filled industrial values outside the table.
UNLISTED_SECTOR_LABEL = "unlisted"

INDUSTRY_TO_SECTOR: dict[str, str] = {}
for _sector, _groups in SECTOR_INDUSTRY_GROUPS.items():
    INDUSTRY_TO_SECTOR[_industry_lookup_key(_sector)] = _sector
    for _g in _groups:
        INDUSTRY_TO_SECTOR[_industry_lookup_key(_g)] = _sector
for _alias, _sector in SECTOR_NAME_ALIASES.items():
    INDUSTRY_TO_SECTOR[_industry_lookup_key(_alias)] = _sector
del _sector, _groups, _g, _alias


def map_industry_to_sector(industry: str | None) -> str:
    """Industry Group (or sector name) → Industry Sector label used as basket key.

    Blank → UNLISTED_SECTOR_LABEL as well (blank counts as outside the list).
    Filled text that is not in the table (not one of the 73 Industry Groups or 10
    Industry Sector names) → UNLISTED_SECTOR_LABEL, the same shared outside-list basket.
    The all-blank flat 10% insurance is decided by the engine before baskets are formed.
    """
    label = (industry or "").strip()
    if not label:
        return UNLISTED_SECTOR_LABEL
    return INDUSTRY_TO_SECTOR.get(_industry_lookup_key(label), UNLISTED_SECTOR_LABEL)


@dataclass(frozen=True)
class MarketGroupParams:
    label: str
    shock_rate: float
    gains_factor: float
    min_margin_rate: float


DEVELOPED_PARAMS = MarketGroupParams(
    label=MARKET_GROUP_DEVELOPED,
    shock_rate=DM_SHOCK_RATE,
    gains_factor=DM_GAINS_FACTOR,
    min_margin_rate=DM_MIN_MARGIN_RATE,
)
EMERGING_PARAMS = MarketGroupParams(
    label=MARKET_GROUP_EMERGING,
    shock_rate=EM_SHOCK_RATE,
    gains_factor=EM_GAINS_FACTOR,
    min_margin_rate=EM_MIN_MARGIN_RATE,
)


def market_group_for(market: str, currency: str) -> MarketGroupParams:
    """Classify a name or book. Listing market code is preferred; currency is the fallback.

    US/HK → developed; CN (A-share) → emerging. If the market code is missing,
    USD/HKD → developed and CNY → emerging. An unrecognized listing is treated
    as developed (no invented emerging surcharge) and should be flagged by the caller.
    """
    m = (market or "").strip().upper()
    c = (currency or "").strip().upper()
    if m in DEVELOPED_MARKETS:
        return DEVELOPED_PARAMS
    if m in EMERGING_MARKETS:
        return EMERGING_PARAMS
    if c in EMERGING_CURRENCIES:
        return EMERGING_PARAMS
    if c in DEVELOPED_CURRENCIES:
        return DEVELOPED_PARAMS
    return DEVELOPED_PARAMS


def small_cap_line_for(market: str, currency: str) -> float | None:
    m = (market or "").strip().upper()
    if m in SMALL_CAP_LINE:
        return float(SMALL_CAP_LINE[m])
    c = (currency or "").strip().upper()
    if c in SMALL_CAP_LINE_BY_CURRENCY:
        return float(SMALL_CAP_LINE_BY_CURRENCY[c])
    return None


def sector_tag(currency: str, industry: str) -> str:
    """Internal display tag, e.g. ind_Technology or ind_unlisted.

    ``currency`` is accepted for call compatibility and does not split baskets;
    sector concentration groups by mapped Industry Sector across the unified USD
    book. Blank or filled text outside the table shares the tag ``ind_unlisted``.
    """
    label = map_industry_to_sector(industry) or "null"
    return f"ind_{label}"


def industry_basket_key(industry: str) -> str:
    """Grouping key for sector concentration (cross-currency, unified USD)."""
    return sector_tag("", industry)


def parameters_used() -> dict:
    return {
        "method_id": METHOD_ID,
        "method_label": METHOD_LABEL,
        "method_title": METHOD_TITLE,
        "rule_spec": str(RULE_SPEC_PATH.name),
        "rule_spec_path": str(RULE_SPEC_PATH),
        "currency_rule": CURRENCY_RULE,
        "netting_rule": NETTING_RULE,
        "addon_notional_rule": ADDON_NOTIONAL_RULE,
        "industrial_rule": INDUSTRIAL_RULE,
        "developed": asdict(DEVELOPED_PARAMS),
        "emerging": asdict(EMERGING_PARAMS),
        "concentration_shock_rate": CONCENTRATION_SHOCK_RATE,
        "small_cap_line": dict(SMALL_CAP_LINE),
        "small_cap_multiplier_breaks": list(SMALL_CAP_MULTIPLIER_BREAKS),
        "small_cap_multiplier_top": SMALL_CAP_MULTIPLIER_TOP,
        "liquidity": {
            "d_zero": LIQ_D_ZERO,
            "d_full": LIQ_D_FULL,
            "mid_coeff": LIQ_MID_COEFF,
        },
        "position_conc_tranches": [list(t) for t in POSITION_CONC_TRANCHES],
        "sector_conc_tranches": [list(t) for t in SECTOR_CONC_TRANCHES],
        "sector_all_blank_rate": SECTOR_ALL_BLANK_RATE,
        "volatility": {"rate": VOL_RATE, "threshold": VOL_THRESHOLD},
    }
