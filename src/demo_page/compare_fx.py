"""Compare-page display conversion to USD via Excel FX_perUSD. Display only.

FX_perUSD is local currency units per 1 USD, so USD amount = local / FX_perUSD.
USD rows with a blank FX_perUSD count as 1. No rate is invented: a non-USD
currency with missing / invalid FX_perUSD, or a currency whose names disagree on
FX_perUSD, is not converted.

Exposure uses the step-1 currency books (netted underlyings):
GMV = LMV + SMV, NMV = LMV − SMV.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from rule_match.method_2_citi_19.engine import present_currencies

FX_OK = "ok"
FX_MISSING = "missing"
FX_INVALID = "invalid"
FX_CONFLICT = "conflict"
_FX_REL_TOL = 1e-9


@dataclass
class CurrencyFx:
    currency: str
    rate: float | None
    status: str  # ok / missing / invalid / conflict
    values: list[float] = field(default_factory=list)

    @property
    def convertible(self) -> bool:
        return self.status == FX_OK and self.rate is not None and self.rate > 0

    @property
    def note(self) -> str:
        if self.status == FX_MISSING:
            return f"{self.currency}: missing FX_perUSD — excluded from USD totals"
        if self.status == FX_INVALID:
            return f"{self.currency}: invalid FX_perUSD — excluded from USD totals"
        if self.status == FX_CONFLICT:
            shown = ", ".join(f"{v:g}" for v in self.values)
            return (
                f"{self.currency}: names disagree on FX_perUSD ({shown}) — "
                "not converted, excluded from USD totals"
            )
        return ""


@dataclass
class ExposureRow:
    currency: str
    lmv: float | None
    smv: float | None
    gmv: float | None
    nmv: float | None
    fx: CurrencyFx
    gmv_usd: float | None
    nmv_usd: float | None


@dataclass
class ExposureSummary:
    rows: list[ExposureRow]
    usd_gmv: float | None
    usd_nmv: float | None
    excluded: list[str]
    notes: list[str]


def _is_blank(value) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and value.strip() == "":
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return False


def _row_fx(value, currency: str) -> tuple[str, float | None]:
    ccy = (currency or "").strip().upper()
    if _is_blank(value):
        return (FX_OK, 1.0) if ccy == "USD" else (FX_MISSING, None)
    try:
        fx = float(value)
    except (TypeError, ValueError):
        return FX_INVALID, None
    if not math.isfinite(fx) or fx <= 0:
        return FX_INVALID, None
    return FX_OK, fx


def _same(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=_FX_REL_TOL, abs_tol=0.0)


def resolve_currency_fx(portfolio) -> dict[str, CurrencyFx]:
    """One FX_perUSD decision per trading currency, from underlying and lot rows.

    - USD blank → 1.
    - Any invalid (non-numeric, ≤ 0, non-finite) FX on a non-USD row → invalid.
    - Any blank FX on a non-USD row → missing.
    - Two or more distinct valid rates in one currency → conflict.
    """
    rows_by_ccy: dict[str, list] = {}
    for row in list(getattr(portfolio, "underlyings", None) or []) + list(getattr(portfolio, "lots", None) or []):
        ccy = (getattr(row, "trading_currency", "") or "").strip().upper()
        if not ccy:
            continue
        rows_by_ccy.setdefault(ccy, []).append(getattr(row, "FX_perUSD", None))

    out: dict[str, CurrencyFx] = {}
    for ccy, values in rows_by_ccy.items():
        valid: list[float] = []
        saw_missing = False
        saw_invalid = False
        for value in values:
            status, fx = _row_fx(value, ccy)
            if status == FX_OK and fx is not None:
                if not any(_same(fx, v) for v in valid):
                    valid.append(fx)
            elif status == FX_MISSING:
                saw_missing = True
            else:
                saw_invalid = True
        if len(valid) > 1:
            out[ccy] = CurrencyFx(ccy, None, FX_CONFLICT, sorted(valid))
        elif saw_invalid:
            out[ccy] = CurrencyFx(ccy, None, FX_INVALID, valid)
        elif saw_missing or not valid:
            out[ccy] = CurrencyFx(ccy, None, FX_MISSING, valid)
        else:
            out[ccy] = CurrencyFx(ccy, valid[0], FX_OK, valid)
    return out


def _finite(value) -> bool:
    try:
        return value is not None and math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _book_exposure_from_underlyings(portfolio, ccy: str) -> tuple[float | None, float | None, float | None, float | None]:
    lmv = smv = 0.0
    any_ok = False
    for u in getattr(portfolio, "underlyings", None) or []:
        if (u.trading_currency or "").strip().upper() != ccy or u.status != "ok" or not _finite(u.signed_mv):
            continue
        any_ok = True
        mv = float(u.signed_mv)
        if mv >= 0:
            lmv += mv
        else:
            smv += -mv
    if not any_ok:
        return None, None, None, None
    return lmv, smv, lmv + smv, lmv - smv


def exposure_summary(portfolio) -> ExposureSummary:
    """Step-1 currency books (netted underlyings) plus USD GMV / NMV."""
    fx_map = resolve_currency_fx(portfolio)
    books = getattr(portfolio, "by_currency", None) or {}
    books_upper = {(k or "").strip().upper(): v for k, v in books.items()}
    ccys = present_currencies(list(books_upper) or [u.trading_currency for u in portfolio.underlyings])
    rows: list[ExposureRow] = []
    usd_gmv = 0.0
    usd_nmv = 0.0
    n_converted = 0
    excluded: list[str] = []
    notes: list[str] = []
    for ccy in ccys:
        book = books_upper.get(ccy)
        if book is not None:
            lmv, smv, gmv, nmv = book.lmv, book.smv, book.gmv, book.nmv
        else:
            lmv, smv, gmv, nmv = _book_exposure_from_underlyings(portfolio, ccy)
        fx = fx_map.get(ccy) or CurrencyFx(ccy, None, FX_MISSING)
        gmv_usd = nmv_usd = None
        if _finite(gmv):
            if fx.convertible:
                gmv_usd = float(gmv) / fx.rate
                nmv_usd = float(nmv) / fx.rate if _finite(nmv) else None
                usd_gmv += gmv_usd
                usd_nmv += nmv_usd or 0.0
                n_converted += 1
            else:
                excluded.append(ccy)
                if fx.note:
                    notes.append(fx.note)
        rows.append(ExposureRow(ccy, lmv, smv, gmv, nmv, fx, gmv_usd, nmv_usd))
    return ExposureSummary(
        rows=rows,
        usd_gmv=usd_gmv if n_converted else None,
        usd_nmv=usd_nmv if n_converted else None,
        excluded=excluded,
        notes=notes,
    )


@dataclass
class UsdImTotal:
    method_label: str
    usd_total: float | None
    parts: list[tuple[str, float | None, float | None, float | None, str]]  # ccy, combined, fx, usd, fx status
    excluded: list[str]
    notes: list[str]


def usd_im_total(method_label: str, figures: dict, fx_map: dict[str, CurrencyFx], currencies: list[str]) -> UsdImTotal:
    """Σ (currency Combined_Req / FX_perUSD) over the currencies shown on the method card.

    A sleeve whose Combined_Req is None carries no IM of its own (e.g. an M6 local
    sleeve, whose IM is reported on the base sleeve) and is skipped without a note.
    """
    total = 0.0
    n = 0
    parts = []
    excluded: list[str] = []
    notes: list[str] = []
    for ccy in currencies:
        combined = figures.get(ccy, (None, None, None))[0]
        fx = fx_map.get((ccy or "").strip().upper()) or CurrencyFx(ccy, None, FX_MISSING)
        usd = None
        if _finite(combined):
            if fx.convertible:
                usd = float(combined) / fx.rate
                total += usd
                n += 1
            else:
                excluded.append(ccy)
                if fx.note:
                    notes.append(fx.note)
        parts.append((ccy, combined, fx.rate if fx.convertible else None, usd, fx.status))
    return UsdImTotal(
        method_label=method_label,
        usd_total=total if n else None,
        parts=parts,
        excluded=excluded,
        notes=notes,
    )
