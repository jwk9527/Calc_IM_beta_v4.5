"""Maintainable parameters for Method_5_HSB_2025 (HSBC L/S equity + FX).

Narrative: ``rules/Method_5_HSB_2025/M5_a.md`` and ``M5_b.md``.
This package must not import method_1–4. Do not invent FX rates or market data.
"""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
RULE_SPEC_A = PROJECT_ROOT / "rules" / "Method_5_HSB_2025" / "M5_a.md"
RULE_SPEC_B = PROJECT_ROOT / "rules" / "Method_5_HSB_2025" / "M5_b.md"

METHOD_ID = "Method_5_HSB_2025"
METHOD_LABEL = "M5_HSB_2025"
METHOD_TITLE = "Method_5_HSB_2025 (HSBC L/S equity + uncovered carve + FX)"

CURRENCY_ORDER = ("USD", "HKD", "CNY", "CNH", "GBP", "EUR", "JPY", "SGD", "AUD", "CAD")

DEFAULT_BASE_CURRENCY = "USD"
STRESS_ENABLED_DEFAULT = False
STRESS_K_ON = 1.5  # 1 + 0.50 when enabled
STRESS_K_OFF = 1.0

EQUITY_RATE_CAP = 1.0  # §5.1: min(precap, 1.00 * P_i)
UNCOVERED_LONG_RATE = 1.0
UNCOVERED_SHORT_RATE = 1.0  # trial assumption: short also 100% of carved MV

POSITION_GMV_SHARE_TRIGGER = 0.10
ISSUER_NET_EQUITY_TRIGGER = 0.50
SMALL_ISSUER_MKT_CAP_USD = 250_000_000.0
SMALL_ISSUER_GMV_SHARE_TRIGGER = 0.15
ISSUER_WEIGHT_FLOOR = 0.07
ISSUER_WEIGHT_CAP = 0.50

SECTOR_THRESHOLD = 0.25  # of DGMV
COUNTRY_THRESHOLD = 0.25  # of group GMV
VOL_SIGMA_FLOOR = 0.50
VOL_COEFF = 0.40
VOL_CAP = 0.20
LIQ_LV_FLOOR = 0.50
LIQ_OWNERSHIP_FLOOR = 0.05
LIQ_RATE_LOW = 0.03
LIQ_RATE_HIGH = 0.05

ADV_FIELD = "adv90"
HV_FIELD = "hv90"

# --- Country of Risk → base-margin Country Group (§2.2–§2.3) ---
# Malaysia is MEA for base margin; APAC for country concentration (§2.5).
BASE_GROUP_COUNTRIES: dict[str, str] = {
    # DEV
    "Australia": "DEV",
    "Austria": "DEV",
    "Belgium": "DEV",
    "Canada": "DEV",
    "Denmark": "DEV",
    "Finland": "DEV",
    "France": "DEV",
    "Germany": "DEV",
    "Hong Kong": "DEV",
    "Ireland": "DEV",
    "Italy": "DEV",
    "Japan": "DEV",
    "Luxembourg": "DEV",
    "Netherlands": "DEV",
    "New Zealand": "DEV",
    "Norway": "DEV",
    "Singapore": "DEV",
    "Spain": "DEV",
    "Sweden": "DEV",
    "Switzerland": "DEV",
    "UK": "DEV",
    "USA": "DEV",
    # APAC (emerging) — Malaysia excluded here for base
    "China": "APAC",
    "India": "APAC",
    "Indonesia": "APAC",
    "Philippines": "APAC",
    "South Korea": "APAC",
    "Taiwan": "APAC",
    "Thailand": "APAC",
    "Vietnam": "APAC",
    # MEA
    "Bahrain": "MEA",
    "Israel": "MEA",
    "Jordan": "MEA",
    "Kuwait": "MEA",
    "Lebanon": "MEA",
    "Malaysia": "MEA",
    "Oman": "MEA",
    "Qatar": "MEA",
    "Saudi Arabia": "MEA",
    "South Africa": "MEA",
    "Turkey": "MEA",
    "UAE": "MEA",
    # LATAM
    "Argentina": "LATAM",
    "Brazil": "LATAM",
    "Chile": "LATAM",
    "Colombia": "LATAM",
    "Mexico": "LATAM",
    "Peru": "LATAM",
    # CEE
    "Czech Republic": "CEE",
    "Greece": "CEE",
    "Hungary": "CEE",
    "Poland": "CEE",
    "Portugal": "CEE",
    "Slovenia": "CEE",
    "Slovak Republic": "CEE",
}

NEUTRAL_RATE = {
    "DEV": 0.085,
    "APAC": 0.085,
    "MEA": 0.10,
    "LATAM": 0.10,
    "CEE": 0.10,
}
DIRECTIONAL_RATE = {
    "DEV": 0.11,
    "APAC": 0.11,
    "MEA": 0.11,
    "LATAM": 0.11,
    "CEE": 0.13,
}

# Country concentration add-on (§2.5): country → (group_for_threshold, rate)
# Malaysia uses APAC group / 3% here (not MEA).
COUNTRY_CONC: dict[str, tuple[str, float]] = {
    "South Korea": ("APAC", 0.00),
    "Taiwan": ("APAC", 0.00),
    "Indonesia": ("APAC", 0.03),
    "Malaysia": ("APAC", 0.03),
    "Thailand": ("APAC", 0.03),
    "China": ("APAC", 0.08),
    "India": ("APAC", 0.08),
    "Philippines": ("APAC", 0.12),
    "Vietnam": ("APAC", 0.12),
    "Czech Republic": ("CEE", 0.00),
    "Hungary": ("CEE", 0.00),
    "Poland": ("CEE", 0.00),
    "Slovak Republic": ("CEE", 0.06),
    "Slovakia": ("CEE", 0.06),
    "Slovenia": ("CEE", 0.06),
    "Portugal": ("CEE", 0.12),
    "Greece": ("CEE", 0.20),
    "Brazil": ("LATAM", 0.03),
    "Chile": ("LATAM", 0.03),
    "Mexico": ("LATAM", 0.03),
    "Argentina": ("LATAM", 0.07),
    "Colombia": ("LATAM", 0.07),
    "Peru": ("LATAM", 0.07),
    "South Africa": ("MEA", 0.00),
    "Israel": ("MEA", 0.07),
    "Saudi Arabia": ("MEA", 0.16),
    "Turkey": ("MEA", 0.16),
    "Jordan": ("MEA", 0.24),
    "Kuwait": ("MEA", 0.24),
    "Lebanon": ("MEA", 0.24),
    "Qatar": ("MEA", 0.24),
    "Bahrain": ("MEA", 0.36),
    "Oman": ("MEA", 0.36),
    "UAE": ("MEA", 0.36),
}

SECTOR_RATE = {
    "Consumer Non-Cyclical": 0.00,
    "Diversified": 0.00,
    "Industrial": 0.00,
    "Utilities": 0.00,
    "Communications": 0.06,
    "Consumer Cyclical": 0.06,
    "Basic Materials": 0.09,
    "Energy": 0.09,
    "Financial": 0.09,
    "Technology": 0.09,
}

# Map `industrial` (Industry Group or Industry Sector name printed in the screenshot
# table) → HSBC Industry Sector.
# Filled industrial not in the table → one shared bucket UNLISTED_INDUSTRIAL_BUCKET
# at UNKNOWN_SECTOR_RATE (9%). Blank industrial joins the same outside-list bucket.
UNKNOWN_SECTOR_RATE = 0.09
# Kept as an alias of the shared outside-list bucket (blank is outside the list).
BLANK_INDUSTRIAL_BUCKET = "Unknown:unlisted"
UNLISTED_INDUSTRIAL_BUCKET = "Unknown:unlisted"

INDUSTRIAL_TO_SECTOR: dict[str, str] = {
    # --- Industry Groups from HSBC screenshot ---
    # Basic Materials
    "chemicals": "Basic Materials",
    "forest products & paper": "Basic Materials",
    "iron / steel": "Basic Materials",
    "mining": "Basic Materials",
    # Consumer Non-Cyclical
    "agriculture": "Consumer Non-Cyclical",
    "beverages": "Consumer Non-Cyclical",
    "biotechnology": "Consumer Non-Cyclical",
    "commercial services": "Consumer Non-Cyclical",
    "cosmetics / personal care": "Consumer Non-Cyclical",
    "food": "Consumer Non-Cyclical",
    "healthcare-products": "Consumer Non-Cyclical",
    "healthcare-services": "Consumer Non-Cyclical",
    "household products/wares": "Consumer Non-Cyclical",
    "pharmaceuticals": "Consumer Non-Cyclical",
    # Utilities
    "electric": "Utilities",
    "gas": "Utilities",
    "water": "Utilities",
    # Diversified
    "holding companies-diversified": "Diversified",
    # Communications
    "advertising": "Communications",
    "internet": "Communications",
    "media": "Communications",
    "telecommunications": "Communications",
    # Industrial
    "aerospace / defence": "Industrial",
    "building materials": "Industrial",
    "electrical compo & equip": "Industrial",
    "electronics": "Industrial",
    "engineering & construction": "Industrial",
    "environmental control": "Industrial",
    "hand/machine tools": "Industrial",
    "machinery-construct & mining": "Industrial",
    "machinery-diversified": "Industrial",
    "metal fabricate / hardware": "Industrial",
    "miscellaneous manufacturing": "Industrial",
    "packaging & containers": "Industrial",
    "shipbuilding": "Industrial",
    "transportation": "Industrial",
    "trucking & leasing": "Industrial",
    # Technology
    "computers": "Technology",
    "office / business equip": "Technology",
    "semiconductors": "Technology",
    "software": "Technology",
    # Energy
    "coal": "Energy",
    "energy-alternate sources": "Energy",
    "oil & gas": "Energy",
    "oil & gas services": "Energy",
    "pipelines": "Energy",
    # Financial
    "banks": "Financial",
    "closed-end funds": "Financial",
    "country funds - closed-end": "Financial",
    "diversified financial services": "Financial",
    "insurance": "Financial",
    "investment companies": "Financial",
    "real estate": "Financial",
    "reits": "Financial",
    "savings & loans": "Financial",
    "venture capital": "Financial",
    # Consumer Cyclical
    "airlines": "Consumer Cyclical",
    "apparel": "Consumer Cyclical",
    "auto manufacturers": "Consumer Cyclical",
    "auto parts & equipment": "Consumer Cyclical",
    "distribution / wholesale": "Consumer Cyclical",
    "entertainment": "Consumer Cyclical",
    "food service": "Consumer Cyclical",
    "home builders": "Consumer Cyclical",
    "home furnishings": "Consumer Cyclical",
    "housewares": "Consumer Cyclical",
    "leisure time": "Consumer Cyclical",
    "lodging": "Consumer Cyclical",
    "office furnishings": "Consumer Cyclical",
    "retail": "Consumer Cyclical",
    "storage / warehousing": "Consumer Cyclical",
    "textiles": "Consumer Cyclical",
    "toys / games / hobbies": "Consumer Cyclical",
    # --- Industry Sector names as printed in the screenshot table ---
    # Former common aliases not printed on the table (e.g. Tech, Financials,
    # Industrials, healthcare, staples, oil, bank) are NOT in the table and go to
    # the shared outside-list bucket UNLISTED_INDUSTRIAL_BUCKET.
    "consumer non-cyclical": "Consumer Non-Cyclical",
    "consumer, non-cyclical": "Consumer Non-Cyclical",
    "diversified": "Diversified",
    "industrial": "Industrial",
    "utilities": "Utilities",
    "communications": "Communications",
    "consumer cyclical": "Consumer Cyclical",
    "consumer, cyclical": "Consumer Cyclical",
    "basic materials": "Basic Materials",
    "energy": "Energy",
    "financial": "Financial",
    "technology": "Technology",
}

# Aliases → canonical Country of Risk names used in tables.
COUNTRY_ALIASES: dict[str, str] = {
    "US": "USA",
    "USA": "USA",
    "UNITED STATES": "USA",
    "UNITED STATES OF AMERICA": "USA",
    "HK": "Hong Kong",
    "HKG": "Hong Kong",
    "HONG KONG": "Hong Kong",
    "HONGKONG": "Hong Kong",
    "CN": "China",
    "CHN": "China",
    "CHINA": "China",
    "PRC": "China",
    "GB": "UK",
    "UK": "UK",
    "GBR": "UK",
    "UNITED KINGDOM": "UK",
    "CA": "Canada",
    "CAN": "Canada",
    "CANADA": "Canada",
    "JP": "Japan",
    "JPN": "Japan",
    "JAPAN": "Japan",
    "SG": "Singapore",
    "SGP": "Singapore",
    "SINGAPORE": "Singapore",
    "AU": "Australia",
    "AUS": "Australia",
    "AUSTRALIA": "Australia",
    "NZ": "New Zealand",
    "NZL": "New Zealand",
    "NEW ZEALAND": "New Zealand",
    "DE": "Germany",
    "DEU": "Germany",
    "GERMANY": "Germany",
    "FR": "France",
    "FRA": "France",
    "FRANCE": "France",
    "IT": "Italy",
    "ITA": "Italy",
    "ITALY": "Italy",
    "ES": "Spain",
    "ESP": "Spain",
    "SPAIN": "Spain",
    "NL": "Netherlands",
    "NLD": "Netherlands",
    "NETHERLANDS": "Netherlands",
    "BE": "Belgium",
    "BEL": "Belgium",
    "BELGIUM": "Belgium",
    "AT": "Austria",
    "AUT": "Austria",
    "AUSTRIA": "Austria",
    "CH": "Switzerland",
    "CHE": "Switzerland",
    "SWITZERLAND": "Switzerland",
    "SE": "Sweden",
    "SWE": "Sweden",
    "SWEDEN": "Sweden",
    "NO": "Norway",
    "NOR": "Norway",
    "NORWAY": "Norway",
    "DK": "Denmark",
    "DNK": "Denmark",
    "DENMARK": "Denmark",
    "FI": "Finland",
    "FIN": "Finland",
    "FINLAND": "Finland",
    "IE": "Ireland",
    "IRL": "Ireland",
    "IRELAND": "Ireland",
    "LU": "Luxembourg",
    "LUX": "Luxembourg",
    "LUXEMBOURG": "Luxembourg",
    "MY": "Malaysia",
    "MYS": "Malaysia",
    "MALAYSIA": "Malaysia",
    "TW": "Taiwan",
    "TWN": "Taiwan",
    "TAIWAN": "Taiwan",
    "KR": "South Korea",
    "KOR": "South Korea",
    "SOUTH KOREA": "South Korea",
    "KOREA": "South Korea",
    "IN": "India",
    "IND": "India",
    "INDIA": "India",
    "ID": "Indonesia",
    "IDN": "Indonesia",
    "INDONESIA": "Indonesia",
    "TH": "Thailand",
    "THA": "Thailand",
    "THAILAND": "Thailand",
    "PH": "Philippines",
    "PHL": "Philippines",
    "PHILIPPINES": "Philippines",
    "VN": "Vietnam",
    "VNM": "Vietnam",
    "VIETNAM": "Vietnam",
    "BR": "Brazil",
    "BRA": "Brazil",
    "BRAZIL": "Brazil",
    "MX": "Mexico",
    "MEX": "Mexico",
    "MEXICO": "Mexico",
    "AR": "Argentina",
    "ARG": "Argentina",
    "ARGENTINA": "Argentina",
    "CL": "Chile",
    "CHL": "Chile",
    "CHILE": "Chile",
    "CO": "Colombia",
    "COL": "Colombia",
    "COLOMBIA": "Colombia",
    "PE": "Peru",
    "PER": "Peru",
    "PERU": "Peru",
    "ZA": "South Africa",
    "ZAF": "South Africa",
    "SOUTH AFRICA": "South Africa",
    "TR": "Turkey",
    "TUR": "Turkey",
    "TURKEY": "Turkey",
    "SA": "Saudi Arabia",
    "SAU": "Saudi Arabia",
    "SAUDI ARABIA": "Saudi Arabia",
    "AE": "UAE",
    "ARE": "UAE",
    "UAE": "UAE",
    "UNITED ARAB EMIRATES": "UAE",
    "IL": "Israel",
    "ISR": "Israel",
    "ISRAEL": "Israel",
    "PL": "Poland",
    "POL": "Poland",
    "POLAND": "Poland",
    "CZ": "Czech Republic",
    "CZE": "Czech Republic",
    "CZECH REPUBLIC": "Czech Republic",
    "CZECHIA": "Czech Republic",
    "HU": "Hungary",
    "HUN": "Hungary",
    "HUNGARY": "Hungary",
    "GR": "Greece",
    "GRC": "Greece",
    "GREECE": "Greece",
    "PT": "Portugal",
    "PRT": "Portugal",
    "PORTUGAL": "Portugal",
    "SI": "Slovenia",
    "SVN": "Slovenia",
    "SLOVENIA": "Slovenia",
    "SK": "Slovak Republic",
    "SVK": "Slovak Republic",
    "SLOVAKIA": "Slovak Republic",
    "SLOVAK REPUBLIC": "Slovak Republic",
    "BH": "Bahrain",
    "BHR": "Bahrain",
    "BAHRAIN": "Bahrain",
    "JO": "Jordan",
    "JOR": "Jordan",
    "JORDAN": "Jordan",
    "KW": "Kuwait",
    "KWT": "Kuwait",
    "KUWAIT": "Kuwait",
    "LB": "Lebanon",
    "LBN": "Lebanon",
    "LEBANON": "Lebanon",
    "OM": "Oman",
    "OMN": "Oman",
    "OMAN": "Oman",
    "QA": "Qatar",
    "QAT": "Qatar",
    "QATAR": "Qatar",
}

# FX base rates (§6.1). Base currency itself is always 0%.
FX_BASE_RATE: dict[str, float] = {
    "USD": 0.03,
    "EUR": 0.03,
    "CHF": 0.03,
    "GBP": 0.03,
    "JPY": 0.03,
    "CNY": 0.035,
    "CNH": 0.035,
    "HKD": 0.035,
    "INR": 0.035,
    "SGD": 0.035,
    "AUD": 0.05,
    "DKK": 0.05,
    "CAD": 0.05,
    "MXN": 0.05,
    "NOK": 0.05,
    "NZD": 0.05,
    "RUB": 0.05,
    "SEK": 0.05,
    "AED": 0.07,
    "CLP": 0.07,
    "CZK": 0.07,
    "IDR": 0.07,
    "ILS": 0.07,
    "KWD": 0.07,
    "MYR": 0.07,
    "OMR": 0.07,
    "PHP": 0.07,
    "QAR": 0.07,
    "SAR": 0.07,
    "THB": 0.07,
    "TWD": 0.07,
    "BRL": 0.08,
    "HUF": 0.08,
    "KRW": 0.08,
    "PLN": 0.08,
    "TRY": 0.08,
    "ZAR": 0.08,
    "ARS": 0.105,
    "COP": 0.105,
    "EGP": 0.105,
    "PEN": 0.105,
    "RON": 0.105,
    "BHD": 0.14,
    "JOD": 0.14,
    "KZT": 0.14,
    "MAD": 0.14,
    "TND": 0.14,
    "VND": 0.14,
}

# FX liquidity: currency → (threshold_usd, rate). Thresholds in USD units (not millions).
FX_LIQ: dict[str, tuple[float, float]] = {
    "USD": (5_000_000_000.0, 0.005),
    "EUR": (5_000_000_000.0, 0.005),
    "GBP": (3_000_000_000.0, 0.005),
    "JPY": (3_000_000_000.0, 0.005),
    "CHF": (2_000_000_000.0, 0.005),
    "HKD": (1_000_000_000.0, 0.005),
    "SGD": (750_000_000.0, 0.005),
    "CNY": (300_000_000.0, 0.005),
    "CNH": (300_000_000.0, 0.005),
    "INR": (300_000_000.0, 0.005),
    "AUD": (2_000_000_000.0, 0.005),
    "CAD": (2_000_000_000.0, 0.005),
    "DKK": (500_000_000.0, 0.005),
    "MXN": (500_000_000.0, 0.005),
    "NOK": (500_000_000.0, 0.005),
    "NZD": (500_000_000.0, 0.005),
    "RUB": (500_000_000.0, 0.005),
    "SEK": (500_000_000.0, 0.005),
    "AED": (100_000_000.0, 0.005),
    "CLP": (100_000_000.0, 0.005),
    "CZK": (100_000_000.0, 0.005),
    "IDR": (100_000_000.0, 0.005),
    "ILS": (100_000_000.0, 0.005),
    "KWD": (100_000_000.0, 0.005),
    "MYR": (100_000_000.0, 0.005),
    "OMR": (100_000_000.0, 0.005),
    "PHP": (100_000_000.0, 0.005),
    "QAR": (100_000_000.0, 0.005),
    "SAR": (100_000_000.0, 0.005),
    "THB": (100_000_000.0, 0.005),
    "TWD": (100_000_000.0, 0.005),
    "BRL": (500_000_000.0, 0.01),
    "KRW": (500_000_000.0, 0.01),
    "TRY": (500_000_000.0, 0.01),
    "PLN": (300_000_000.0, 0.01),
    "ZAR": (300_000_000.0, 0.01),
    "HUF": (200_000_000.0, 0.01),
    "ARS": (50_000_000.0, 0.0075),
    "COP": (50_000_000.0, 0.0075),
    "EGP": (50_000_000.0, 0.0075),
    "PEN": (50_000_000.0, 0.0075),
    "RON": (50_000_000.0, 0.0075),
    "BHD": (50_000_000.0, 0.01),
    "JOD": (50_000_000.0, 0.01),
    "KZT": (50_000_000.0, 0.01),
    "MAD": (50_000_000.0, 0.01),
    "TND": (50_000_000.0, 0.01),
    "VND": (50_000_000.0, 0.01),
}

CURRENCY_RULE = (
    "Equity IM is independent per trading-currency sleeve (local). "
    "FX margin (§6) is computed per non-base currency from covered LMV−SMV "
    "(C=S=F=O=0 for cash equity book), converted via FX_perUSD (local per 1 USD; "
    "USD blank→1). Do not invent FX. Missing FX_perUSD → skip that sleeve's FX "
    "conversion / reporting add-on with a note; local equity IM still computed."
)

UNCOVERED_RULE = (
    "Carve order: Uncovered_3pct_flag → position >10% EquityPortfolioGMV (USD) → "
    "issuer net >50% Net_Equity → small-issuer (<USD 250m) bucket >15% sleeve GMV. "
    "10% uses canonical_id per listing and whole-portfolio GMV in USD (local/FX_perUSD); "
    "issuer-50% and §2.7 issuer key = DR_pair_id when DR_hedge_flag and DR_pair_id set, else canonical_id. "
    "Uncovered residual margin: long 100% and short 100% of carved MV (short rate is a trial assumption). "
    "Cross-broker 3% has no forced disclosure workflow; optional Uncovered_3pct_flag only."
)

ASSUMPTIONS = (
    "ETF rows assumed pre-split into single-name equities. "
    "Filled industrial not in the Industry Sector / Industry Group table → one shared "
    "outside-list sector bucket (Unknown:unlisted) at 9% sector rate; blank industrial "
    "joins that same bucket at 9% (not Diversified 0%). "
    "Unknown Country of Risk → excluded from rated base/country groups with note. "
    "Stress multiplier default OFF (k_t=1); Excel/meta M5_stress_flag enables k_t=1.5. "
    "k_t multiplies only pre-stress N+D (and FI base if present); equity add-ons, FX, and uncovered carve are outside k_t. "
    "B_j = pre-stress allocated neutral+directional+sector+country+vol; liquidity excluded; issuer add-on treated as independent input. "
    "Short uncovered charge = 100% of carved MV (trial). "
    "Issuer-50% excess allocated pro-rata by USD Position MV among that issuer's convertible legs; "
    "§2.7 issuer nets/weights/B_j use USD across sleeves, then allocate issuer add-on back to local."
)


def canonical_country(raw: str | None) -> str | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text.lower() in {"nan", "none", "null", ""}:
        return None
    key = text.upper().replace("_", " ")
    if key in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[key]
    # Title-case match against known full names
    titled = text.strip().title() if text != text.upper() else text
    for name in BASE_GROUP_COUNTRIES:
        if name.upper() == key or name == titled:
            return name
    # Try original as-is if already canonical
    if text in BASE_GROUP_COUNTRIES:
        return text
    return None


def base_group_for(country: str | None) -> str | None:
    if not country:
        return None
    return BASE_GROUP_COUNTRIES.get(country)


def _industrial_lookup_key(text: str) -> str:
    return " ".join(text.split()).lower()


def map_industrial(raw: str | None) -> tuple[str, bool]:
    """Return (sector_bucket_key, unknown_flag).

    Industry Group / Industry Sector name printed in the table → HSBC sector name,
    unknown_flag=False (case and extra spaces ignored).
    Filled text not in the table → shared UNLISTED_INDUSTRIAL_BUCKET, unknown_flag=True (9%).
    Blank → same UNLISTED_INDUSTRIAL_BUCKET, unknown_flag=True (9%).
    """
    if raw is None:
        return UNLISTED_INDUSTRIAL_BUCKET, True
    text = str(raw).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return UNLISTED_INDUSTRIAL_BUCKET, True
    key = _industrial_lookup_key(text)
    if key in INDUSTRIAL_TO_SECTOR:
        return INDUSTRIAL_TO_SECTOR[key], False
    # Direct HSBC sector name
    for sector in SECTOR_RATE:
        if _industrial_lookup_key(sector) == key:
            return sector, False
    # All filled values outside the table share one bucket
    return UNLISTED_INDUSTRIAL_BUCKET, True


def fx_base_rate(ccy: str, *, base_currency: str) -> float | None:
    c = (ccy or "").strip().upper()
    b = (base_currency or "").strip().upper() or DEFAULT_BASE_CURRENCY
    if c == b:
        return 0.0
    if c in FX_BASE_RATE:
        # USD is 3% only when it is NOT the base currency
        return float(FX_BASE_RATE[c])
    return None


def fx_liq_params(ccy: str, *, base_currency: str) -> tuple[float | None, float | None]:
    c = (ccy or "").strip().upper()
    b = (base_currency or "").strip().upper() or DEFAULT_BASE_CURRENCY
    if c == b:
        return None, 0.0
    if c in FX_LIQ:
        return FX_LIQ[c]
    return None, None


def parameters_used() -> dict:
    return {
        "method_id": METHOD_ID,
        "method_label": METHOD_LABEL,
        "method_title": METHOD_TITLE,
        "rule_spec_a": str(RULE_SPEC_A.name),
        "rule_spec_b": str(RULE_SPEC_B.name),
        "rule_spec_a_path": str(RULE_SPEC_A),
        "rule_spec_b_path": str(RULE_SPEC_B),
        "currency_rule": CURRENCY_RULE,
        "uncovered_rule": UNCOVERED_RULE,
        "assumptions": ASSUMPTIONS,
        "default_base_currency": DEFAULT_BASE_CURRENCY,
        "stress_enabled_default": STRESS_ENABLED_DEFAULT,
        "equity_rate_cap": EQUITY_RATE_CAP,
        "uncovered_long_rate": UNCOVERED_LONG_RATE,
        "uncovered_short_rate": UNCOVERED_SHORT_RATE,
        "adv_field": ADV_FIELD,
        "hv_field": HV_FIELD,
        "neutral_rate": dict(NEUTRAL_RATE),
        "directional_rate": dict(DIRECTIONAL_RATE),
        "sector_rate": dict(SECTOR_RATE),
    }
