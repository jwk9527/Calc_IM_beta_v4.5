"""Concise portfolio-list Excel I/O for Calc_IM_beta_v4.1.

Excel holds only already-computed scalar fields that M1/M2 (and local qty
tweaks) need. Live fetch still looks back ~180 trading days inside the
program; those raw bars are never written here.
"""

from __future__ import annotations

from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from typing import Any, BinaryIO

import pandas as pd

from get_portfolio.engine import CROSS_CURRENCY_NOTE
from get_portfolio.metrics import (
    liquidity_days,
    metrics_for_currency_book,
    ownership_ratio,
    parameters_used,
    signed_market_value,
)
from get_portfolio.models import (
    NameMetrics,
    PortfolioResult,
    UnderlyingMetrics,
    normalize_industrial,
)
from get_portfolio.tickers import parse_ticker


def default_parent_country(market: str, exchange_region: str = "") -> str | None:
    """Listing-market default for country-of-risk. Overridable in Excel (M4)."""
    m = (market or "").strip().upper()
    known = {"HK", "US", "GB", "CA", "CN"}
    if m in known:
        return m
    if m in {"SH", "SZ", "A", "ASHARE", "A-SHARE"}:
        return "CN"
    region = (exchange_region or "").strip().upper()
    if region in known:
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


def _dr_flag_default(value) -> int:
    if value is None or value == "":
        return 0
    try:
        import math
        if isinstance(value, float) and (value != value or not math.isfinite(value)):
            return 0
    except Exception:
        pass
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "y"}:
        return 1
    if text in {"0", "false", "no", "n", "nan", "none"}:
        return 0
    try:
        return 1 if float(value) != 0 else 0
    except Exception:
        return 0

FORMAT_ID = "Calc_IM_beta_v4.1_portfolio_list"
PORTFOLIO_SHEET = "portfolio"
META_SHEET = "meta"

# One row per net underlying. No daily history.
# Layout (A→BG):
#   A–Y  Step-1 market/position scalars (fixed block; do not rename / reorder)
#   Z    Shared FX            (M4 / M5 / M6)
#   AA–AD M4_CS_CLSA manual DR inputs
#   AE–AG M5_HSB_2025 optional inputs
#   AH–AY M6_BNP_2025 optional inputs
#   AZ–BG Step-1 diagnostics
# Import maps columns by header name, so older files with a different order still load.
FIXED_AY_COLUMNS = [
    "ticker",  # A
    "canonical_id",  # B
    "market",  # C
    "exchange",  # D
    "exchange_region",  # E
    "trading_currency",  # F
    "industrial",  # G
    "signed_shares",  # H
    "used_as_of",  # I
    "close",  # J
    "signed_mv",  # K
    "adv20",  # L
    "adv60",  # M
    "adv90",  # N
    "hv20",  # O
    "hv60",  # P
    "hv90",  # Q
    "shares_outstanding",  # R
    "mkt_cap",  # S
    "mkt_cap_currency",  # T
    "s_lq_days20",  # U
    "s_lq_days60",  # V
    "s_lq_days90",  # W
    "s_ownership",  # X
    "parent_country",  # Y
]
SHARED_FX_COLUMNS = [
    "FX_perUSD",  # Z
]
M4_COLUMNS = [
    "DR_hedge_flag",  # AA
    "DR_pair_id",  # AB
    "DR_leg",  # AC
    "DR_ratio",  # AD
]
M5_COLUMNS = [
    "Net_Equity",  # AE
    "Uncovered_3pct_flag",  # AF
    "M5_stress_flag",  # AG
]
M6_COLUMNS = [
    "channel",  # AH
    "pb_leverage_allowed",  # AI
    "swap_leverage_allowed",  # AJ
    "m6_local_docs_status",  # AK
    "m6_pb_custody_pledge_status",  # AL
    "m6_is_issuer_affiliate",  # AM
    "m6_long_sale_restricted",  # AN
    "m6_is_suspended",  # AO
    "m6_turnover_eligibility_status",  # AP
    "m6_financing_treatment",  # AQ
    "m6_override_margin_rate",  # AR
    "m6_int_maturity",  # AS
    "m6_rH",  # AT
    "m6_rU",  # AU
    "m6_free_float",  # AV
    "m6_is_major_index",  # AW
    "m6_is_fx_cash_leg",  # AX
    "m6_em_income",  # AY
]
DIAGNOSTIC_COLUMNS = [
    "status",  # AZ
    "error",  # BA
    "adv20_error",  # BB
    "adv60_error",  # BC
    "adv90_error",  # BD
    "hv20_error",  # BE
    "hv60_error",  # BF
    "hv90_error",  # BG
]
PORTFOLIO_COLUMN_GROUPS: dict[str, list[str]] = {
    "A-Y Step-1 fixed": FIXED_AY_COLUMNS,
    "Shared FX (M4/M5/M6)": SHARED_FX_COLUMNS,
    "M4_CS_CLSA": M4_COLUMNS,
    "M5_HSB_2025": M5_COLUMNS,
    "M6_BNP_2025": M6_COLUMNS,
    "Diagnostics": DIAGNOSTIC_COLUMNS,
}
PORTFOLIO_COLUMNS = [
    col for cols in PORTFOLIO_COLUMN_GROUPS.values() for col in cols
]

# Columns that would indicate a fat / time-series dump — rejected on import.
FORBIDDEN_SHEET_PREFIXES = (
    "hist",
    "history",
    "bars",
    "ohlc",
    "daily",
    "timeseries",
    "time_series",
    "lookback",
)
FORBIDDEN_COLUMN_HINTS = (
    "open",
    "high",
    "low",
    "volume",
    "成交量",
    "adj_close",
    "adjclose",
)


def _parse_date(value: Any) -> date | None:
    if value is None or value == "" or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, pd.Timestamp):
        if pd.isna(value):
            return None
        return value.date()
    text = str(value).strip()
    if not text or text.lower() in {"nan", "nat", "none"}:
        return None
    return date.fromisoformat(text[:10])


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    if not pd.notna(out):
        return None
    return out


def _str(value: Any) -> str | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "nat"}:
        return None
    return text


def _boolish_status(value: Any) -> str:
    text = (_str(value) or "ok").lower()
    if text in {"error", "err", "fail", "failed"}:
        return "error"
    return "ok"


def _ticker_for_underlying(portfolio: PortfolioResult, canonical_id: str) -> str:
    for lot in portfolio.lots or []:
        if lot.canonical_id == canonical_id and lot.input_ticker:
            return lot.input_ticker
    return canonical_id


def portfolio_rows(portfolio: PortfolioResult) -> list[dict[str, Any]]:
    """Build concise portfolio-list rows from a locked book (underlyings only)."""
    rows: list[dict[str, Any]] = []
    for u in portfolio.underlyings:
        rows.append(
            {
                "ticker": _ticker_for_underlying(portfolio, u.canonical_id),
                "canonical_id": u.canonical_id,
                "market": u.market,
                "exchange": u.exchange,
                "exchange_region": u.exchange_region,
                "trading_currency": u.trading_currency,
                "industrial": u.industrial or "",
                "signed_shares": u.net_signed_shares,
                "used_as_of": u.used_as_of.isoformat() if u.used_as_of else "",
                "close": u.close,
                "signed_mv": u.signed_mv,
                "adv20": u.adv20,
                "adv60": u.adv60,
                "adv90": u.adv90,
                "hv20": u.hv20 if u.hv20 is not None else u.vol20,
                "hv60": u.hv60 if u.hv60 is not None else u.vol60,
                "hv90": u.hv90,
                "shares_outstanding": u.shares_outstanding,
                "mkt_cap": u.mkt_cap,
                "mkt_cap_currency": u.mkt_cap_currency,
                "s_lq_days20": u.s_lq_days20,
                "s_lq_days60": u.s_lq_days60,
                "s_lq_days90": u.s_lq_days90,
                "s_ownership": u.s_ownership,
                "parent_country": (
                    u.parent_country
                    if u.parent_country not in (None, "")
                    else (default_parent_country(u.market, u.exchange_region) or "")
                ),
                "DR_hedge_flag": 0 if u.DR_hedge_flag in (None, "") else u.DR_hedge_flag,
                "DR_pair_id": u.DR_pair_id or "",
                "DR_leg": u.DR_leg or "",
                "DR_ratio": u.DR_ratio if u.DR_ratio is not None else "",
                "FX_perUSD": u.FX_perUSD if u.FX_perUSD is not None else "",
                "Uncovered_3pct_flag": 0 if getattr(u, "Uncovered_3pct_flag", None) in (None, "") else u.Uncovered_3pct_flag,
                "M5_stress_flag": 0 if getattr(u, "M5_stress_flag", None) in (None, "") else u.M5_stress_flag,
                "Net_Equity": getattr(u, "Net_Equity", None) if getattr(u, "Net_Equity", None) is not None else "",
                "channel": getattr(u, "channel", None) if getattr(u, "channel", None) is not None else "",
                "pb_leverage_allowed": getattr(u, "pb_leverage_allowed", None) if getattr(u, "pb_leverage_allowed", None) is not None else "",
                "swap_leverage_allowed": getattr(u, "swap_leverage_allowed", None) if getattr(u, "swap_leverage_allowed", None) is not None else "",
                "m6_local_docs_status": getattr(u, "m6_local_docs_status", None) if getattr(u, "m6_local_docs_status", None) is not None else "",
                "m6_pb_custody_pledge_status": getattr(u, "m6_pb_custody_pledge_status", None) if getattr(u, "m6_pb_custody_pledge_status", None) is not None else "",
                "m6_is_issuer_affiliate": getattr(u, "m6_is_issuer_affiliate", None) if getattr(u, "m6_is_issuer_affiliate", None) is not None else "",
                "m6_long_sale_restricted": getattr(u, "m6_long_sale_restricted", None) if getattr(u, "m6_long_sale_restricted", None) is not None else "",
                "m6_is_suspended": getattr(u, "m6_is_suspended", None) if getattr(u, "m6_is_suspended", None) is not None else "",
                "m6_turnover_eligibility_status": getattr(u, "m6_turnover_eligibility_status", None) if getattr(u, "m6_turnover_eligibility_status", None) is not None else "",
                "m6_financing_treatment": getattr(u, "m6_financing_treatment", None) if getattr(u, "m6_financing_treatment", None) is not None else "",
                "m6_override_margin_rate": getattr(u, "m6_override_margin_rate", None) if getattr(u, "m6_override_margin_rate", None) is not None else "",
                "m6_int_maturity": getattr(u, "m6_int_maturity", None) if getattr(u, "m6_int_maturity", None) is not None else "",
                "m6_rH": getattr(u, "m6_rH", None) if getattr(u, "m6_rH", None) is not None else "",
                "m6_rU": getattr(u, "m6_rU", None) if getattr(u, "m6_rU", None) is not None else "",
                "m6_free_float": getattr(u, "m6_free_float", None) if getattr(u, "m6_free_float", None) is not None else "",
                "m6_is_major_index": getattr(u, "m6_is_major_index", None) if getattr(u, "m6_is_major_index", None) is not None else "",
                "m6_is_fx_cash_leg": getattr(u, "m6_is_fx_cash_leg", None) if getattr(u, "m6_is_fx_cash_leg", None) is not None else "",
                "m6_em_income": getattr(u, "m6_em_income", None) if getattr(u, "m6_em_income", None) is not None else "",
                "status": u.status or "ok",
                "error": u.error or "",
                "adv20_error": u.adv20_error or "",
                "adv60_error": u.adv60_error or "",
                "adv90_error": u.adv90_error or "",
                "hv20_error": u.hv20_error or "",
                "hv60_error": u.hv60_error or "",
                "hv90_error": u.hv90_error or "",
            }
        )
    return rows


def meta_rows(portfolio: PortfolioResult) -> list[dict[str, str]]:
    params = portfolio.parameters or {}
    rows = [
        {"key": "format", "value": FORMAT_ID},
        {
            "key": "requested_as_of",
            "value": portfolio.requested_as_of.isoformat() if portfolio.requested_as_of else "",
        },
        {
            "key": "note",
            "value": (
                "Concise portfolio list for M1–M6 and Qty tweaks. "
                "Scalars only (ADV20/60/90, HV20/60/90, …). No 180-day history / OHLC / volume series. "
                "Optional meta/cols: Net_Equity, M5_stress_flag/stress_enabled, Uncovered_3pct_flag, base_currency, M6 financing/rates (channel, m6_rH/m6_rU, m6_int_maturity, …)."
            ),
        },
        {
            "key": "currencies",
            "value": ",".join(portfolio.currencies or []),
        },
        {
            "key": "mixed_currency",
            "value": str(bool(portfolio.mixed_currency)),
        },
    ]
    if params.get("Net_Equity") is not None and str(params.get("Net_Equity")).strip() != "":
        rows.append({"key": "Net_Equity", "value": str(params.get("Net_Equity"))})
    if params.get("M5_stress_flag") is not None and str(params.get("M5_stress_flag")).strip() != "":
        rows.append({"key": "M5_stress_flag", "value": str(params.get("M5_stress_flag"))})
    elif params.get("stress_enabled") is not None and str(params.get("stress_enabled")).strip() != "":
        rows.append({"key": "M5_stress_flag", "value": str(params.get("stress_enabled"))})
    if params.get("base_currency") is not None and str(params.get("base_currency")).strip() != "":
        rows.append({"key": "base_currency", "value": str(params.get("base_currency"))})
    return rows


def write_portfolio_excel(
    path: str | Path | BytesIO | BinaryIO,
    portfolio: PortfolioResult,
) -> Path | BytesIO | BinaryIO:
    """Write the concise portfolio list. Never dumps lookback bars."""
    frame = pd.DataFrame(portfolio_rows(portfolio), columns=PORTFOLIO_COLUMNS)
    meta = pd.DataFrame(meta_rows(portfolio), columns=["key", "value"])
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        frame.to_excel(writer, sheet_name=PORTFOLIO_SHEET, index=False)
        meta.to_excel(writer, sheet_name=META_SHEET, index=False)
    return path


def portfolio_excel_bytes(portfolio: PortfolioResult) -> bytes:
    buf = BytesIO()
    write_portfolio_excel(buf, portfolio)
    return buf.getvalue()


def _assert_no_history_dump(sheets: dict[str, pd.DataFrame]) -> None:
    for name in sheets:
        low = str(name).strip().lower().replace(" ", "_")
        if any(low.startswith(prefix) or low == prefix for prefix in FORBIDDEN_SHEET_PREFIXES):
            raise ValueError(
                f"Sheet {name!r} looks like a history / bars dump. "
                "The portfolio Excel must be a concise scalar list only."
            )
    portfolio = sheets.get(PORTFOLIO_SHEET)
    if portfolio is None:
        return
    cols = [str(c).strip().lower() for c in portfolio.columns]
    # A single 'date' column for used_as_of is fine; a full OHLCV set is not.
    hits = [c for c in cols if c in FORBIDDEN_COLUMN_HINTS]
    if hits and ("close" in cols and "volume" in cols):
        raise ValueError(
            "portfolio sheet contains OHLCV-style columns "
            f"({', '.join(hits)}). Use scalar ADV/vol fields, not daily bars."
        )


def _read_sheets(path: str | Path | BytesIO | BinaryIO) -> dict[str, pd.DataFrame]:
    book = pd.read_excel(path, sheet_name=None, engine="openpyxl")
    if not book:
        raise ValueError("Excel workbook is empty.")
    return {str(k): v for k, v in book.items()}


def _meta_map(meta_df: pd.DataFrame | None) -> dict[str, str]:
    if meta_df is None or meta_df.empty:
        return {}
    cols = {c.lower(): c for c in meta_df.columns}
    if "key" not in cols or "value" not in cols:
        return {}
    out: dict[str, str] = {}
    for _, rec in meta_df.iterrows():
        key = _str(rec[cols["key"]])
        if not key:
            continue
        val = rec[cols["value"]]
        out[key] = "" if val is None or (isinstance(val, float) and pd.isna(val)) else str(val)
    return out


def _resolve_identity(row: dict[str, Any]) -> tuple[str, str, str, str, str, str]:
    """Return canonical_id, market, exchange, exchange_region, trading_currency, ticker."""
    ticker = _str(row.get("ticker")) or _str(row.get("input_ticker"))
    canonical = _str(row.get("canonical_id"))
    market = _str(row.get("market"))
    exchange = _str(row.get("exchange"))
    region = _str(row.get("exchange_region"))
    ccy = _str(row.get("trading_currency"))

    parsed = None
    raw = canonical or ticker
    if raw:
        try:
            parsed = parse_ticker(raw, market)
        except Exception:
            parsed = None

    if parsed is not None:
        canonical = canonical or parsed.canonical_id
        market = market or parsed.market
        exchange = exchange or parsed.exchange
        region = region or parsed.exchange_region
        ccy = ccy or parsed.trading_currency
        ticker = ticker or parsed.canonical_id
    if not canonical:
        raise ValueError("Each portfolio row needs canonical_id or a parseable ticker.")
    if not market:
        raise ValueError(f"{canonical}: market is required (US / HK / CN).")
    if not ccy:
        # Fall back from market meta via parse when possible.
        try:
            parsed2 = parse_ticker(canonical, market)
            ccy = parsed2.trading_currency
            exchange = exchange or parsed2.exchange
            region = region or parsed2.exchange_region
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"{canonical}: trading_currency is required ({exc}).") from exc
    return (
        canonical,
        market.upper(),
        exchange or market.upper(),
        region or "",
        ccy.upper(),
        ticker or canonical,
    )


def _signed_shares_from_row(row: dict[str, Any], canonical_id: str) -> float:
    if "signed_shares" in row and row.get("signed_shares") is not None and str(row.get("signed_shares")).strip() != "":
        qty = _num(row.get("signed_shares"))
        if qty is None:
            raise ValueError(f"{canonical_id}: signed_shares is not numeric.")
        return float(qty)
    # Accept quantity + side as an alternative.
    if "quantity" in row and row.get("quantity") is not None and str(row.get("quantity")).strip() != "":
        qty = _num(row.get("quantity"))
        if qty is None:
            raise ValueError(f"{canonical_id}: quantity is not numeric.")
        side = (_str(row.get("side")) or "long").lower()
        if side in {"s", "short", "sell"}:
            return -abs(float(qty))
        if side in {"l", "long", "buy", "b"}:
            return abs(float(qty))
        raise ValueError(f"{canonical_id}: side must be long or short, got {side!r}.")
    raise ValueError(f"{canonical_id}: provide signed_shares (or quantity + side).")



def _underlying_from_row(row: dict[str, Any], requested_as_of: date) -> tuple[UnderlyingMetrics, str]:
    canonical, market, exchange, region, ccy, ticker = _resolve_identity(row)
    signed = _signed_shares_from_row(row, canonical)
    abs_net = abs(signed)
    close = _num(row.get("close"))
    adv20 = _num(row.get("adv20"))
    adv60 = _num(row.get("adv60"))
    adv90 = _num(row.get("adv90"))
    shares_out = _num(row.get("shares_outstanding"))
    # Prefer recomputed size fields from locked market scalars + signed shares.
    signed_mv = None
    if close is not None:
        try:
            c = float(close)
            if pd.notna(c) and c == c and c != 0:  # finite and non-zero
                signed_mv = signed_market_value(signed, c)
        except (TypeError, ValueError):
            signed_mv = None
    if signed_mv is None:
        signed_mv = _num(row.get("signed_mv"))

    # Prefer Excel-provided size ratios when present (methods consume these scalars
    # as-is). Recompute only when the cell is blank so a hand-edited file still works.
    s_lq20 = _num(row.get("s_lq_days20"))
    s_lq60 = _num(row.get("s_lq_days60"))
    s_lq90 = _num(row.get("s_lq_days90"))
    if s_lq20 is None:
        s_lq20 = liquidity_days(abs_net, adv20)
    if s_lq60 is None:
        s_lq60 = liquidity_days(abs_net, adv60)
    if s_lq90 is None:
        s_lq90 = liquidity_days(abs_net, adv90)
    s_own = _num(row.get("s_ownership"))
    if s_own is None:
        s_own = ownership_ratio(abs_net, shares_out)

    # HV20/60/90 are the Excel names; vol20/vol60 stay as internal aliases for book metrics.
    hv20 = _num(row.get("hv20"))
    hv60 = _num(row.get("hv60"))
    hv90 = _num(row.get("hv90"))
    vol20 = _num(row.get("vol20"))
    vol60 = _num(row.get("vol60"))
    if hv20 is None:
        hv20 = vol20
    if hv60 is None:
        hv60 = vol60
    if vol20 is None:
        vol20 = hv20
    if vol60 is None:
        vol60 = hv60
    hv20_error = _str(row.get("hv20_error"))
    hv60_error = _str(row.get("hv60_error"))
    hv90_error = _str(row.get("hv90_error"))

    used = _parse_date(row.get("used_as_of")) or requested_as_of
    industrial = normalize_industrial(row.get("industrial")) or None
    status = _boolish_status(row.get("status"))
    error = _str(row.get("error"))

    u = UnderlyingMetrics(
        canonical_id=canonical,
        market=market,
        exchange=exchange,
        exchange_region=region,
        trading_currency=ccy,
        net_signed_shares=float(signed),
        abs_net_shares=float(abs_net),
        used_as_of=used,
        close=close,
        signed_mv=signed_mv,
        adv20=adv20,
        adv60=adv60,
        adv90=adv90,
        adv20_error=_str(row.get("adv20_error")),
        adv60_error=_str(row.get("adv60_error")),
        adv90_error=_str(row.get("adv90_error")),
        vol20=vol20,
        vol60=vol60,
        hv20=hv20,
        hv60=hv60,
        hv90=hv90,
        hv20_error=hv20_error,
        hv60_error=hv60_error,
        hv90_error=hv90_error,
        vol_price_adjust=None,
        price_source="excel_import",
        vol_source="excel_import",
        s_lq_days20=s_lq20,
        s_lq_days60=s_lq60,
        s_lq_days90=s_lq90,
        s_ownership=s_own,
        shares_outstanding=shares_out,
        shares_outstanding_as_of=None,
        shares_outstanding_source="excel_import" if shares_out is not None else None,
        shares_outstanding_is_historical=None,
        mkt_cap=_num(row.get("mkt_cap")),
        mkt_cap_currency=_str(row.get("mkt_cap_currency")) or ccy,
        mkt_cap_as_of=None,
        mkt_cap_source="excel_import" if _num(row.get("mkt_cap")) is not None else None,
        mkt_cap_is_historical=None,
        lot_count=1,
        mkt_cap_error=None,
        industrial=industrial,
        DR_hedge_flag=_dr_flag_default(row.get("DR_hedge_flag") if "DR_hedge_flag" in row else 0),
        DR_pair_id=_str(row.get("DR_pair_id")) if "DR_pair_id" in row else None,
        DR_leg=_str(row.get("DR_leg")) if "DR_leg" in row else None,
        DR_ratio=_num(row.get("DR_ratio")) if "DR_ratio" in row else None,
        parent_country=(
            _str(row.get("parent_country"))
            if "parent_country" in row and _str(row.get("parent_country"))
            else default_parent_country(market, region)
        ),
        FX_perUSD=_num(row.get("FX_perUSD")) if "FX_perUSD" in row else None,
        Uncovered_3pct_flag=_dr_flag_default(row.get("Uncovered_3pct_flag") if "Uncovered_3pct_flag" in row else 0),
        M5_stress_flag=_dr_flag_default(
            row.get("M5_stress_flag") if "M5_stress_flag" in row else (
                row.get("stress_enabled") if "stress_enabled" in row else 0
            )
        ),
        Net_Equity=_num(row.get("Net_Equity")) if "Net_Equity" in row else None,
        channel=_str(row.get("channel")) if "channel" in row else None,
        pb_leverage_allowed=row.get("pb_leverage_allowed") if "pb_leverage_allowed" in row else None,
        swap_leverage_allowed=row.get("swap_leverage_allowed") if "swap_leverage_allowed" in row else None,
        m6_local_docs_status=_str(row.get("m6_local_docs_status")) if "m6_local_docs_status" in row else None,
        m6_pb_custody_pledge_status=_str(row.get("m6_pb_custody_pledge_status")) if "m6_pb_custody_pledge_status" in row else None,
        m6_is_issuer_affiliate=row.get("m6_is_issuer_affiliate") if "m6_is_issuer_affiliate" in row else None,
        m6_long_sale_restricted=row.get("m6_long_sale_restricted") if "m6_long_sale_restricted" in row else None,
        m6_is_suspended=row.get("m6_is_suspended") if "m6_is_suspended" in row else None,
        m6_turnover_eligibility_status=_str(row.get("m6_turnover_eligibility_status")) if "m6_turnover_eligibility_status" in row else None,
        m6_financing_treatment=_str(row.get("m6_financing_treatment")) if "m6_financing_treatment" in row else None,
        m6_override_margin_rate=_num(row.get("m6_override_margin_rate")) if "m6_override_margin_rate" in row else None,
        m6_int_maturity=_num(row.get("m6_int_maturity")) if "m6_int_maturity" in row else None,
        m6_rH=_num(row.get("m6_rH")) if "m6_rH" in row else None,
        m6_rU=_num(row.get("m6_rU")) if "m6_rU" in row else None,
        m6_free_float=_num(row.get("m6_free_float")) if "m6_free_float" in row else None,
        m6_is_major_index=row.get("m6_is_major_index") if "m6_is_major_index" in row else None,
        m6_is_fx_cash_leg=row.get("m6_is_fx_cash_leg") if "m6_is_fx_cash_leg" in row else None,
        m6_em_income=row.get("m6_em_income") if "m6_em_income" in row else None,
        notes=["Loaded from concise portfolio Excel (no live fetch)."],
        status=status,
        error=error,
    )
    return u, ticker


def _lot_from_underlying(u: UnderlyingMetrics, ticker: str, requested_as_of: date, index: int) -> NameMetrics:
    side = "short" if u.net_signed_shares < 0 else "long"
    return NameMetrics(
        lot_id=f"L{index}",
        input_ticker=ticker,
        canonical_id=u.canonical_id,
        market=u.market,
        exchange=u.exchange,
        exchange_region=u.exchange_region,
        trading_currency=u.trading_currency,
        side=side,
        quantity=abs(float(u.net_signed_shares)),
        signed_shares=float(u.net_signed_shares),
        requested_as_of=requested_as_of,
        used_as_of=u.used_as_of,
        close=u.close,
        signed_mv=u.signed_mv,
        adv20=u.adv20,
        adv60=u.adv60,
        adv90=u.adv90,
        adv20_error=u.adv20_error,
        adv60_error=u.adv60_error,
        adv90_error=u.adv90_error,
        vol20=u.vol20,
        vol60=u.vol60,
        hv20=u.hv20 if u.hv20 is not None else u.vol20,
        hv60=u.hv60 if u.hv60 is not None else u.vol60,
        hv90=u.hv90,
        hv20_error=u.hv20_error,
        hv60_error=u.hv60_error,
        hv90_error=u.hv90_error,
        vol_price_adjust=u.vol_price_adjust,
        price_source=u.price_source,
        vol_source=u.vol_source,
        s_lq_days20=u.s_lq_days20,
        s_lq_days60=u.s_lq_days60,
        s_lq_days90=u.s_lq_days90,
        s_ownership=u.s_ownership,
        net_signed_shares=u.net_signed_shares,
        abs_net_shares=u.abs_net_shares,
        shares_outstanding=u.shares_outstanding,
        shares_outstanding_as_of=u.shares_outstanding_as_of,
        shares_outstanding_source=u.shares_outstanding_source,
        shares_outstanding_is_historical=u.shares_outstanding_is_historical,
        mkt_cap=u.mkt_cap,
        mkt_cap_currency=u.mkt_cap_currency,
        mkt_cap_as_of=u.mkt_cap_as_of,
        mkt_cap_source=u.mkt_cap_source,
        mkt_cap_is_historical=u.mkt_cap_is_historical,
        mkt_cap_error=u.mkt_cap_error,
        industrial=u.industrial,
        DR_hedge_flag=u.DR_hedge_flag,
        DR_pair_id=u.DR_pair_id,
        DR_leg=u.DR_leg,
        DR_ratio=u.DR_ratio,
        parent_country=u.parent_country,
        FX_perUSD=u.FX_perUSD,
        Uncovered_3pct_flag=getattr(u, "Uncovered_3pct_flag", 0),
        M5_stress_flag=getattr(u, "M5_stress_flag", 0),
        Net_Equity=getattr(u, "Net_Equity", None),
        channel=getattr(u, "channel", None),
        pb_leverage_allowed=getattr(u, "pb_leverage_allowed", None),
        swap_leverage_allowed=getattr(u, "swap_leverage_allowed", None),
        m6_local_docs_status=getattr(u, "m6_local_docs_status", None),
        m6_pb_custody_pledge_status=getattr(u, "m6_pb_custody_pledge_status", None),
        m6_is_issuer_affiliate=getattr(u, "m6_is_issuer_affiliate", None),
        m6_long_sale_restricted=getattr(u, "m6_long_sale_restricted", None),
        m6_is_suspended=getattr(u, "m6_is_suspended", None),
        m6_turnover_eligibility_status=getattr(u, "m6_turnover_eligibility_status", None),
        m6_financing_treatment=getattr(u, "m6_financing_treatment", None),
        m6_override_margin_rate=getattr(u, "m6_override_margin_rate", None),
        m6_int_maturity=getattr(u, "m6_int_maturity", None),
        m6_rH=getattr(u, "m6_rH", None),
        m6_rU=getattr(u, "m6_rU", None),
        m6_free_float=getattr(u, "m6_free_float", None),
        m6_is_major_index=getattr(u, "m6_is_major_index", None),
        m6_is_fx_cash_leg=getattr(u, "m6_is_fx_cash_leg", None),
        m6_em_income=getattr(u, "m6_em_income", None),
        status=u.status,
        error=u.error,
        notes=list(u.notes or []),
    )


def read_portfolio_excel(path: str | Path | BytesIO | BinaryIO) -> PortfolioResult:
    """Load a concise portfolio list into a PortfolioResult. No API calls."""
    sheets = _read_sheets(path)
    _assert_no_history_dump(sheets)
    if PORTFOLIO_SHEET not in sheets:
        raise ValueError(f"Excel must contain a '{PORTFOLIO_SHEET}' sheet.")
    raw = sheets[PORTFOLIO_SHEET]
    if raw.empty:
        raise ValueError("portfolio sheet has no rows.")

    # Normalize column names (strip).
    raw = raw.rename(columns={c: str(c).strip() for c in raw.columns})
    meta = _meta_map(sheets.get(META_SHEET))
    requested = _parse_date(meta.get("requested_as_of"))
    if requested is None and "requested_as_of" in raw.columns and len(raw):
        requested = _parse_date(raw.iloc[0].get("requested_as_of"))
    if requested is None:
        # Fall back to max used_as_of, then today-like sentinel from first used_as_of.
        used_dates = [_parse_date(v) for v in raw.get("used_as_of", [])]
        used_dates = [d for d in used_dates if d is not None]
        requested = max(used_dates) if used_dates else date.today()

    underlyings: list[UnderlyingMetrics] = []
    lots: list[NameMetrics] = []
    for i, rec in enumerate(raw.to_dict(orient="records"), start=1):
        # Skip fully blank rows.
        if not any(_str(v) is not None or _num(v) is not None for v in rec.values()):
            continue
        u, ticker = _underlying_from_row(rec, requested)
        underlyings.append(u)
        lots.append(_lot_from_underlying(u, ticker, requested, i))

    if not underlyings:
        raise ValueError("portfolio sheet has no usable name rows.")

    currencies = sorted(
        {u.trading_currency for u in underlyings if u.trading_currency and u.status == "ok"}
    )
    by_currency = {
        ccy: metrics_for_currency_book(
            [u for u in underlyings if u.trading_currency == ccy],
            ccy,
        )
        for ccy in currencies
    }
    mixed = len(currencies) > 1
    if mixed:
        note = CROSS_CURRENCY_NOTE
    elif currencies:
        note = (
            "All successful names share one listing trading currency; portfolio metrics "
            "are shown in that currency. Loaded from concise portfolio Excel; no FX."
        )
    else:
        note = "No successful names; portfolio metrics are unavailable."

    params = parameters_used()
    params = dict(params)
    params["data_source"] = "excel_portfolio_list"
    params["portfolio_excel_format"] = FORMAT_ID
    if meta.get("Net_Equity") not in (None, ""):
        params["Net_Equity"] = meta.get("Net_Equity")
    else:
        # First non-null name-level Net_Equity
        for u in underlyings:
            ne = getattr(u, "Net_Equity", None)
            if ne is not None:
                params["Net_Equity"] = ne
                break
    if meta.get("M5_stress_flag") not in (None, ""):
        params["M5_stress_flag"] = meta.get("M5_stress_flag")
    elif meta.get("stress_enabled") not in (None, ""):
        params["M5_stress_flag"] = meta.get("stress_enabled")
    else:
        for u in underlyings:
            sf = getattr(u, "M5_stress_flag", None)
            if sf is not None and str(sf).strip() not in {"", "0", "False", "false"}:
                params["M5_stress_flag"] = sf
                break
    if meta.get("base_currency") not in (None, ""):
        params["base_currency"] = meta.get("base_currency")

    return PortfolioResult(
        requested_as_of=requested,
        lots=lots,
        underlyings=underlyings,
        by_currency=by_currency,
        mixed_currency=mixed,
        currencies=currencies,
        parameters=params,
        cross_currency_note=note,
    )


def excel_has_history_series(path: str | Path | BytesIO | BinaryIO) -> bool:
    """Return True if the workbook looks like it embeds daily lookback series."""
    try:
        sheets = _read_sheets(path)
    except Exception:
        return False
    for name, frame in sheets.items():
        low = str(name).strip().lower().replace(" ", "_")
        if any(low.startswith(prefix) or low == prefix for prefix in FORBIDDEN_SHEET_PREFIXES):
            return True
        cols = {str(c).strip().lower() for c in frame.columns}
        if {"date", "close", "volume"}.issubset(cols) or {"date", "open", "high", "low", "close"}.issubset(cols):
            # meta/portfolio won't have this combination with many rows of bars
            if name != META_SHEET and len(frame) > len(PORTFOLIO_COLUMNS):
                return True
            if name != PORTFOLIO_SHEET and name != META_SHEET and "volume" in cols:
                return True
    return False
