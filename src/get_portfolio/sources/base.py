"""Shared types and helpers for price-history adapters."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

import pandas as pd

from get_portfolio.config import HISTORY_LOOKBACK_TRADING_DAYS, VOL_WINDOW_LONG
from get_portfolio.tickers import ParsedTicker


class HistoryError(RuntimeError):
    pass


@dataclass
class HistoryResult:
    frame: pd.DataFrame
    source: str  # stable label shown in the UI / CLI, e.g. akshare.stock_us_hist_sina
    adjust: str  # unadjusted / qfq / stooq-default
    notes: list[str] = field(default_factory=list)


class HistoryAdapter(Protocol):
    name: str

    def fetch(
        self,
        parsed: ParsedTicker,
        as_of: date,
        *,
        adjust: str,
    ) -> HistoryResult:
        ...


def normalize_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        raise HistoryError("History is empty.")
    work = df.copy()
    mapping = {
        "date": "date",
        "日期": "date",
        "datetime": "date",
        "open": "open",
        "开盘": "open",
        "high": "high",
        "最高": "high",
        "low": "low",
        "最低": "low",
        "close": "close",
        "收盘": "close",
        "adj close": "adj_close",
        "adjclose": "adj_close",
        "volume": "volume",
        "vol": "volume",
        "volumn": "volume",
        "成交量": "volume",
        "成交量(股)": "volume",
        "成交量（股）": "volume",
        "成交量(手)": "volume",
        "成交量（手）": "volume",
        "amount": "amount",
        "成交额": "amount",
        "outstanding_share": "outstanding_share",
        "turnover": "turnover",
    }
    rename = {}
    for col in work.columns:
        key = str(col).strip().lower()
        if key in mapping:
            rename[col] = mapping[key]
    work = work.rename(columns=rename)
    if "date" not in work.columns or "close" not in work.columns:
        raise HistoryError(f"History missing date/close columns: {list(df.columns)}")
    work["date"] = pd.to_datetime(work["date"], errors="coerce").dt.normalize()
    work = work.dropna(subset=["date"])
    for col in ("open", "high", "low", "close", "adj_close", "volume", "amount", "outstanding_share"):
        if col in work.columns:
            work[col] = pd.to_numeric(work[col], errors="coerce")
    work = work.sort_values("date").drop_duplicates(subset=["date"], keep="last")
    return work.reset_index(drop=True)


def history_is_sufficient(
    frame: pd.DataFrame,
    as_of: date,
    *,
    min_trading_days: int | None = None,
) -> tuple[bool, str]:
    """A series is usable if it has a close on/before as-of and enough lookback bars."""
    need = min_trading_days or (VOL_WINDOW_LONG + 1)
    if frame is None or frame.empty or "date" not in frame.columns:
        return False, "empty history"
    work = frame.copy()
    work["date"] = pd.to_datetime(work["date"], errors="coerce").dt.normalize()
    work = work.dropna(subset=["date"])
    work = work[work["date"] <= pd.Timestamp(as_of)]
    if work.empty:
        return False, f"no bars on or before {as_of}"
    if "close" not in work.columns or pd.isna(work.iloc[-1]["close"]):
        return False, "close missing on used as-of"
    if len(work) < need:
        return False, f"only {len(work)} bars on or before {as_of}, need {need}"
    return True, "ok"


def lookback_start(as_of: date) -> date:
    from datetime import timedelta
    from get_portfolio.config import HISTORY_CALENDAR_BUFFER_DAYS

    days = HISTORY_LOOKBACK_TRADING_DAYS * 2 + HISTORY_CALENDAR_BUFFER_DAYS
    return as_of - timedelta(days=days)


VOLUME_ALIASES = (
    "volume",
    "vol",
    "Volume",
    "VOLUME",
    "share_volume",
    "成交量",
    "成交量(股)",
    "成交量（股）",
    "成交量(手)",
    "成交量（手）",
    "volumn",  # common typo in some feeds
)

AMOUNT_ALIASES = ("amount", "成交额", "Amount", "turnover_amount", "amt")


def find_column(df: pd.DataFrame, aliases: tuple[str, ...]) -> str | None:
    if df is None or df.empty:
        return None
    cols = {str(c).strip(): c for c in df.columns}
    lower = {str(c).strip().lower(): c for c in df.columns}
    for name in aliases:
        if name in cols:
            return cols[name]
        if name.lower() in lower:
            return lower[name.lower()]
    return None


def _typical_price(row) -> float | None:
    parts = []
    for key in ("high", "low", "close", "最高", "最低", "收盘"):
        if key in row and pd.notna(row[key]) and float(row[key]) > 0:
            parts.append(float(row[key]))
    if not parts:
        return None
    return sum(parts) / len(parts)


def _is_tx_source(source: str) -> bool:
    return "stock_zh_a_hist_tx" in (source or "").lower()


def _prior_text(prior_notes: list[str] | None) -> str:
    if not prior_notes:
        return ""
    return " | ".join(str(n) for n in prior_notes)


def _was_inferred_amount_over_close(source: str, prior_notes: list[str] | None) -> bool:
    blob = f"{source or ''} | {_prior_text(prior_notes)}".lower()
    return "inferred as amount/close" in blob


def _cn_code(symbol: str | None) -> str | None:
    if not symbol:
        return None
    text = str(symbol).strip().upper()
    if not text:
        return None
    # Accept 600519 / 600519.SH / sh600519
    if "." in text:
        text = text.split(".", 1)[0]
    if text.startswith(("SH", "SZ", "BJ")) and len(text) > 2:
        text = text[2:]
    digits = "".join(ch for ch in text if ch.isdigit())
    if len(digits) >= 6:
        return digits[-6:]
    if digits:
        return digits.zfill(6)
    return None


def _tx_volume_already_in_shares(symbol: str | None) -> bool:
    """Old-schema TX volume unit by board.

    Main board / ChiNext TX ``amount`` (6th field) is 手. STAR (688) is already 股.
    689 is not treated as shares here (not cross-checked).
    """
    code = _cn_code(symbol)
    if code is None:
        raise HistoryError(
            "akshare.stock_zh_a_hist_tx volume unit needs a CN symbol "
            "(688* = shares; other boards = lots×100); symbol was missing."
        )
    return code.startswith("688")


def _median_ratio(numer: pd.Series, denom: pd.Series) -> float | None:
    mask = numer.notna() & denom.notna() & (denom != 0)
    if int(mask.sum()) < 5:
        return None
    return float((numer[mask] / denom[mask]).median())


def _looks_near(value: float | None, target: float, tol: float) -> bool:
    return value is not None and abs(value - target) <= tol


def _repair_tx_old_schema_volume(
    work: pd.DataFrame,
    *,
    source: str,
    symbol: str | None,
    amt_col: str,
    close_col: str | None,
    vol_col: str | None,
    was_inferred: bool,
) -> tuple[pd.DataFrame, list[str], bool]:
    """Treat old-schema TX ``amount`` as volume; never use amount/close.

    Returns (frame, notes, handled_as_old_schema).
    ``handled_as_old_schema`` is True when volume was taken from the TX volume field
    (live old schema or poisoned cache). False means a real volume column should be
    kept (newer TX schema) and the normal path should continue.
    """
    notes: list[str] = []
    amt = pd.to_numeric(work[amt_col], errors="coerce")
    if int(amt.notna().sum()) < 5:
        # Amount already cleared after a prior repair, or unusable.
        if vol_col is not None:
            work = work.copy()
            work["volume"] = pd.to_numeric(work[vol_col], errors="coerce")
            notes.append(
                f"{source or 'history'}: TX amount unusable/cleared; keeping existing share volume."
            )
            return work, notes, True
        raise HistoryError(
            f"{source or 'history'}: TX amount/volume missing; refusing amount/close inference."
        )

    price = (
        pd.to_numeric(work[close_col], errors="coerce")
        if close_col is not None
        else None
    )
    vol = (
        pd.to_numeric(work[vol_col], errors="coerce")
        if vol_col is not None
        else None
    )

    already_shares = _tx_volume_already_in_shares(symbol)
    mult = 1.0 if already_shares else 100.0
    board = "STAR shares" if already_shares else "lots (手)×100"

    # Idempotent: volume already equals amount × board multiplier (and not amount/close).
    if vol is not None:
        ratio_to_amt = _median_ratio(vol, amt)
        inferred_ratio = (
            _median_ratio(vol, amt / price.replace(0, pd.NA))
            if price is not None
            else None
        )
        if _looks_near(ratio_to_amt, mult, max(0.05, 0.05 * mult)) and not _looks_near(
            inferred_ratio, 1.0, 0.05
        ):
            work = work.copy()
            work["volume"] = vol
            work["amount"] = pd.NA
            notes.append(
                f"{source or 'history'}: TX old-schema volume already in shares "
                f"({board}); left unchanged."
            )
            notes.append(
                f"{source or 'history'}: cleared amount (TX old-schema amount is volume, not turnover)."
            )
            return work, notes, True

    # Newer TX schema: a real volume column exists and was not amount/close-inferred.
    # Do not replace volume with amount (amount is turnover).
    if vol_col is not None and not was_inferred:
        return work, notes, False

    # Live old schema (no volume) or poisoned cache (inferred as amount/close).
    raw = amt
    share_vol = raw * mult
    work = work.copy()
    work["volume"] = share_vol
    work["amount"] = pd.NA
    notes.append(
        f"{source or 'history'}: TX old-schema amount treated as volume ({board}); "
        "converted to shares. Never used amount/close."
    )
    notes.append(
        f"{source or 'history'}: cleared amount (TX old-schema amount is volume, not turnover)."
    )
    return work, notes, True


def _basic_share_volume_check(
    work: pd.DataFrame,
    *,
    source: str,
    market: str | None,
    adjust_hint: str,
    tx_old_schema: bool,
    notes: list[str],
) -> None:
    """Reject clearly wrong share volume so the chain can fall back.

    Does not add export columns; raises HistoryError on failure.
    """
    if work is None or work.empty or "volume" not in work.columns:
        return
    vol = pd.to_numeric(work["volume"], errors="coerce")
    if int(vol.notna().sum()) < 5:
        return
    if (vol.fillna(0) < 0).any():
        raise HistoryError(f"{source or 'history'}: share volume has negative values.")

    # TX old schema: volume must not still look like amount/close; amount cleared.
    if tx_old_schema:
        amt_col = find_column(work, AMOUNT_ALIASES)
        close_col = find_column(work, ("close", "收盘", "Close"))
        if amt_col is not None and close_col is not None:
            amt = pd.to_numeric(work[amt_col], errors="coerce")
            price = pd.to_numeric(work[close_col], errors="coerce")
            # If amount survived and still matches volume≈amount/close, repair failed.
            if amt.notna().sum() >= 5 and price.notna().sum() >= 5:
                inferred = _median_ratio(vol, amt / price.replace(0, pd.NA))
                if _looks_near(inferred, 1.0, 0.05):
                    raise HistoryError(
                        f"{source or 'history'}: TX volume still looks like amount/close "
                        f"(median ratio={inferred:.4g}); refusing ADV."
                    )
        # Volume should be on a share scale (at least hundreds for liquid names).
        # Do not hard-threshold by ticker; only catch absurd fractional leftovers.
        med = float(vol.dropna().median())
        if med < 1.0:
            raise HistoryError(
                f"{source or 'history'}: TX share volume median {med:.4g} is implausibly small."
            )
        notes.append(f"{source or 'history'}: internal ADV check ok (TX old-schema share volume).")
        return

    # Genuine turnover check when amount looks like 成交额 and prices are unadjusted.
    if (adjust_hint or "").lower() in {"qfq", "hfq"}:
        return
    if "qfq" in (source or "").lower() or "hfq" in (source or "").lower():
        return

    amt_col = find_column(work, AMOUNT_ALIASES)
    close_col = find_column(work, ("close", "收盘", "Close"))
    if amt_col is None or close_col is None:
        return
    amt = pd.to_numeric(work[amt_col], errors="coerce")
    price = pd.to_numeric(work[close_col], errors="coerce")
    mask = vol.notna() & amt.notna() & price.notna() & (vol > 0) & (price > 0) & (amt > 0)
    if int(mask.sum()) < 5:
        return
    ratio_shares = float((amt[mask] / (vol[mask] * price[mask])).median())
    # If amount is sparse/NaN after TX clear, skip. If amount is not turnover-like, skip.
    # Accept near 1 on share units. Lots leftover would be ~100.
    if 0.5 <= ratio_shares <= 2.0:
        notes.append(
            f"{source or 'history'}: internal ADV check ok "
            f"(median amount/(share_vol×price)={ratio_shares:.3g})."
        )
        return
    if market == "CN" and 50 <= ratio_shares <= 200:
        raise HistoryError(
            f"{source or 'history'}: volume still looks like 手 after normalization "
            f"(median amount/(vol×price)={ratio_shares:.3g}); refusing ADV."
        )
    # Non-CN or inconclusive: do not reject solely on a loose ratio (feeds vary).
    if market == "CN" and (ratio_shares < 0.05 or ratio_shares > 500):
        raise HistoryError(
            f"{source or 'history'}: share-volume sanity check failed "
            f"(median amount/(vol×price)={ratio_shares:.3g}); refusing ADV."
        )


def ensure_share_volume(
    df: pd.DataFrame,
    *,
    market: str | None = None,
    source: str = "",
    symbol: str | None = None,
    prior_notes: list[str] | None = None,
    adjust: str | None = None,
) -> tuple[pd.DataFrame, list[str]]:
    """Make sure a ``volume`` column exists and is in *shares*.

    - Accepts common aliases (volume / 成交量 / 成交量(手) / …).
    - akshare ``stock_zh_a_hist_tx`` old schema: the field named ``amount`` is volume
      (手 on main/ChiNext, 股 on STAR 688). Never infer volume as amount/close for TX.
    - Poisoned TX caches that already stored volume=amount/close are repaired on read.
    - If amount and price imply a non-TX series is in 手 (lots of 100), multiply by 100.
    - If volume is missing but amount and price exist on a non-TX feed, infer
      volume ≈ amount / price and label it.
    - Runs a basic internal sanity check; raises HistoryError when volume is clearly wrong
      so callers can fall back. Does not add export/source columns.
    """
    notes: list[str] = []
    if df is None or df.empty:
        return df, notes
    work = df.copy()
    vol_col = find_column(work, VOLUME_ALIASES)
    amt_col = find_column(work, AMOUNT_ALIASES)
    close_col = find_column(work, ("close", "收盘", "Close"))
    tx_old_schema = False
    adjust_hint = (adjust or "").strip().lower()
    if not adjust_hint:
        src_l = (source or "").lower()
        if "qfq" in src_l:
            adjust_hint = "qfq"
        elif "hfq" in src_l:
            adjust_hint = "hfq"
        elif "unadjusted" in src_l or "raw" in src_l:
            adjust_hint = "unadjusted"

    # --- TX old-schema / poisoned-cache path ---------------------------------
    if _is_tx_source(source) and amt_col is not None:
        was_inferred = _was_inferred_amount_over_close(source, prior_notes)
        # Newer TX schema: real volume present and not the amount/close inference.
        if vol_col is not None and not was_inferred:
            # Fall through to normal alias / lots detection using true turnover amount.
            pass
        else:
            work, tx_notes, tx_old_schema = _repair_tx_old_schema_volume(
                work,
                source=source,
                symbol=symbol,
                amt_col=amt_col,
                close_col=close_col,
                vol_col=vol_col,
                was_inferred=was_inferred,
            )
            notes.extend(tx_notes)
            if tx_old_schema:
                work["volume_unit"] = "shares"
                _basic_share_volume_check(
                    work,
                    source=source,
                    market=market,
                    adjust_hint=adjust_hint,
                    tx_old_schema=True,
                    notes=notes,
                )
                return work, notes
            # If repair decided this is new-schema (returned False), continue below.
            vol_col = find_column(work, VOLUME_ALIASES)
            amt_col = find_column(work, AMOUNT_ALIASES)

    if _is_tx_source(source) and vol_col is None and amt_col is None:
        raise HistoryError(
            f"{source or 'history'}: TX history has neither volume nor amount; "
            "refusing amount/close inference."
        )

    if vol_col is None and amt_col is not None and close_col is not None:
        # Non-TX (or TX new-schema without volume — should not happen): amount/close.
        if _is_tx_source(source):
            raise HistoryError(
                f"{source or 'history'}: TX volume missing; refusing amount/close inference "
                "so the chain can fall back."
            )
        amt = pd.to_numeric(work[amt_col], errors="coerce")
        price = pd.to_numeric(work[close_col], errors="coerce")
        inferred = amt / price.replace(0, pd.NA)
        work["volume"] = inferred
        vol_col = "volume"
        notes.append(
            f"{source or 'history'}: volume was missing; inferred as amount/close "
            f"(columns {amt_col}/{close_col}). Treat ADV as approximate."
        )
    elif vol_col is None:
        work["volume"] = pd.NA
        notes.append(
            f"{source or 'history'}: no volume column among {list(work.columns)}; "
            "ADV cannot be computed unless amount and close are present."
        )
        return work, notes
    elif vol_col != "volume":
        work["volume"] = pd.to_numeric(work[vol_col], errors="coerce")
        notes.append(f"{source or 'history'}: mapped volume from column {vol_col!r}.")
    else:
        work["volume"] = pd.to_numeric(work["volume"], errors="coerce")

    # Detect 手 (lots of 100) vs shares using amount ≈ volume × price.
    if amt_col is not None and close_col is not None:
        vol = pd.to_numeric(work["volume"], errors="coerce")
        amt = pd.to_numeric(work[amt_col], errors="coerce")
        price = pd.to_numeric(work[close_col], errors="coerce")
        mask = vol.notna() & amt.notna() & price.notna() & (vol > 0) & (price > 0) & (amt > 0)
        if int(mask.sum()) >= 5:
            ratio_shares = (amt[mask] / (vol[mask] * price[mask])).median()
            ratio_lots = (amt[mask] / (vol[mask] * 100.0 * price[mask])).median()
            # If treating the series as shares is badly off but lots-of-100 is near 1, convert.
            if (abs(ratio_lots - 1.0) < 0.35) and (abs(ratio_shares - 1.0) > 0.5):
                work["volume"] = vol * 100.0
                notes.append(
                    f"{source or 'history'}: volume looks like A-share lots (手); "
                    f"converted ×100 to shares (median amount/(vol×price)={ratio_shares:.3g}, "
                    f"amount/(vol×100×price)={ratio_lots:.3g})."
                )
            elif market == "CN" and "eastmoney" in (source or "").lower() and abs(ratio_lots - 1.0) < 0.35:
                # EM A-share 成交量 is documented as 手; convert even if the shares ratio
                # is inconclusive, as long as the lots ratio is close to 1.
                work["volume"] = vol * 100.0
                notes.append(
                    f"{source or 'history'}: East Money A-share 成交量 treated as 手 and converted ×100 to shares."
                )

    # Column names in 成交量(手) without amount still need conversion for EM A-shares.
    if vol_col and "手" in str(vol_col) and (work["volume"] > 0).any():
        # If we didn't already convert, ×100 once.
        already = any("converted ×100" in n or "lots (手)" in n for n in notes)
        if not already:
            work["volume"] = pd.to_numeric(work["volume"], errors="coerce") * 100.0
            notes.append(f"{source or 'history'}: column {vol_col} is in 手; converted ×100 to shares.")

    work["volume_unit"] = "shares"
    _basic_share_volume_check(
        work,
        source=source,
        market=market,
        adjust_hint=adjust_hint,
        tx_old_schema=False,
        notes=notes,
    )
    return work, notes
