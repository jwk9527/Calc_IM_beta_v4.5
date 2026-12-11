"""Method_1 visualization inputs: USD IM composition for the Step 2 waterfall.

Pure data prep. No Streamlit. Does not modify config.py or engine.py.
Reads M1Result plus step-1 PortfolioResult (lots, else underlyings) for FX_perUSD.
"""

from __future__ import annotations

import math
from typing import Any

from get_portfolio.models import PortfolioResult
from rule_match.models import M1NameResult, M1Result

from demo_page.waterfall_types import (  # re-exported for existing imports/tests
    OTHERS_KEY,
    TOP_N,
    ImSegment,
    SegmentComponents,
    WaterfallVizData,
    segment_key,
)

_FX_REL_TOL = 1e-9


def _parse_fx(value: Any, trading_currency: str) -> tuple[str, float | None]:
    """Mirror M1 engine: USD blank → 1; missing non-USD → missing; <=0 → invalid."""
    ccy = (trading_currency or "").strip().upper()
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return ("ok", 1.0) if ccy == "USD" else ("missing", None)
    try:
        fx = float(value)
    except (TypeError, ValueError):
        return "invalid", None
    if isinstance(value, float) and not math.isfinite(value):
        return "invalid", None
    if not math.isfinite(fx) or fx <= 0:
        return "invalid", None
    return "ok", fx


def _same_fx(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=_FX_REL_TOL, abs_tol=0.0)


def _lot_rows(portfolio: PortfolioResult) -> list[Any]:
    lots = list(portfolio.lots or [])
    if lots:
        return lots
    return list(portfolio.underlyings or [])


def currency_fx_map(portfolio: PortfolioResult) -> dict[str, tuple[str, float | None, list[float]]]:
    """Per trading currency: (status, fx, valid_values). status in ok/missing/invalid/conflict."""
    by_ccy: dict[str, list[tuple[str, float | None]]] = {}
    for row in _lot_rows(portfolio):
        ccy = (getattr(row, "trading_currency", "") or "").strip().upper()
        if not ccy:
            continue
        status, fx = _parse_fx(getattr(row, "FX_perUSD", None), ccy)
        by_ccy.setdefault(ccy, []).append((status, fx))

    out: dict[str, tuple[str, float | None, list[float]]] = {}
    for ccy, items in by_ccy.items():
        valids = [fx for status, fx in items if status == "ok" and fx is not None]
        if any(status == "invalid" for status, _ in items):
            out[ccy] = ("invalid", None, valids)
            continue
        if any(status == "missing" for status, _ in items):
            out[ccy] = ("missing", None, valids)
            continue
        if not valids:
            out[ccy] = ("missing", None, [])
            continue
        first = valids[0]
        if any(not _same_fx(first, v) for v in valids[1:]):
            out[ccy] = ("conflict", None, sorted(set(valids)))
            continue
        out[ccy] = ("ok", first, [first])
    return out


def _fx_notes(fx_map: dict[str, tuple[str, float | None, list[float]]]) -> list[str]:
    notes: list[str] = []
    for ccy, (status, _fx, values) in sorted(fx_map.items()):
        if status == "ok":
            continue
        if status == "missing":
            notes.append(f"{ccy}: missing FX_perUSD — excluded from USD totals")
        elif status == "invalid":
            notes.append(f"{ccy}: invalid FX_perUSD — excluded from USD totals")
        elif status == "conflict":
            shown = ", ".join(f"{v:g}" for v in values)
            notes.append(
                f"{ccy}: names disagree on FX_perUSD ({shown}) — excluded from USD totals"
            )
        else:
            notes.append(f"{ccy}: FX unavailable — excluded from USD totals")
    return notes


def _to_usd(local: float | None, fx: float) -> float:
    if local is None:
        return 0.0
    return float(local) / float(fx)


def _usable_fx(
    trading_currency: str,
    fx_map: dict[str, tuple[str, float | None, list[float]]],
) -> float | None:
    key = (trading_currency or "").strip().upper()
    if not key:
        return None
    status, fx, _ = fx_map.get(key, ("missing", None, []))
    if status != "ok" or fx is None or fx <= 0:
        return None
    return float(fx)


def _aggregate_segments(
    names: list[M1NameResult],
    fx_map: dict[str, tuple[str, float | None, list[float]]],
) -> list[ImSegment]:
    """Group ok names by canonical_id + residual_side; convert with usable FX only."""
    buckets: dict[tuple[str, str], dict[str, float]] = {}
    for row in names:
        if row.status != "ok" or row.im is None:
            continue
        side = (row.residual_side or "").strip().lower()
        if side not in {"long", "short"}:
            continue
        fx = _usable_fx(row.trading_currency, fx_map)
        if fx is None:
            continue
        cid = row.canonical_id or ""
        key = (cid, side)
        bucket = buckets.setdefault(
            key,
            {"base": 0.0, "liq": 0.0, "boxed": 0.0, "im": 0.0},
        )
        bucket["base"] += _to_usd(row.mdr_amount, fx)
        bucket["liq"] += _to_usd(row.lr_ttl, fx)
        bucket["boxed"] += _to_usd(row.boxed_amount if row.boxed_amount is not None else 0.0, fx)
        bucket["im"] += _to_usd(row.im, fx)

    segments: list[ImSegment] = []
    for (cid, side), vals in buckets.items():
        comps = SegmentComponents(
            base_usd=vals["base"],
            liquidity_usd=vals["liq"],
            boxed_usd=vals["boxed"],
            im_usd=vals["im"],
        )
        segments.append(
            ImSegment(
                key=segment_key(cid, side),
                canonical_id=cid,
                direction=side,
                label=f"{cid} {side}",
                im_usd=vals["im"],
                components=comps,
                selectable=True,
            )
        )
    segments.sort(key=lambda s: (-s.im_usd, s.canonical_id, s.direction))
    return segments


def _portfolio_gmv_usd(
    m1: M1Result,
    fx_map: dict[str, tuple[str, float | None, list[float]]],
) -> float | None:
    total = 0.0
    any_ok = False
    for ccy, tot in (m1.by_currency or {}).items():
        fx = _usable_fx(ccy, fx_map)
        if fx is None:
            continue
        gmv = tot.gmv_total
        if gmv is None:
            continue
        total += float(gmv) / fx
        any_ok = True
    return total if any_ok else None


def _portfolio_im_usd(
    m1: M1Result,
    fx_map: dict[str, tuple[str, float | None, list[float]]],
) -> float | None:
    """Recompute USD IM the same way as engine (currency IM / FX). Prefer m1.usd_im_total when set."""
    if m1.usd_im_total is not None:
        return float(m1.usd_im_total)
    total = 0.0
    any_ok = False
    for ccy, tot in (m1.by_currency or {}).items():
        fx = _usable_fx(ccy, fx_map)
        if fx is None or tot.im_total is None:
            continue
        total += float(tot.im_total) / fx
        any_ok = True
    return total if any_ok else None


def build_m1_waterfall_data(
    m1: M1Result,
    portfolio: PortfolioResult,
    *,
    top_n: int = TOP_N,
) -> WaterfallVizData:
    """Build USD GMV / IM / top-N segment / component payload for the shared waterfall chart."""
    fx_map = currency_fx_map(portfolio)
    notes = _fx_notes(fx_map)
    # Prefer engine's own exclusion notes when present (same wording).
    if m1.usd_notes:
        notes = list(m1.usd_notes)

    segments = _aggregate_segments(list(m1.names or []), fx_map)
    top = segments[: max(int(top_n), 0)]
    rest = segments[len(top) :]

    others: ImSegment | None = None
    if rest:
        base = sum(s.components.base_usd for s in rest)
        liq = sum(s.components.liquidity_usd for s in rest)
        boxed = sum(s.components.boxed_usd for s in rest)
        im = sum(s.im_usd for s in rest)
        others = ImSegment(
            key=OTHERS_KEY,
            canonical_id="",
            direction="",
            label="Others",
            im_usd=im,
            components=SegmentComponents(
                base_usd=base,
                liquidity_usd=liq,
                boxed_usd=boxed,
                im_usd=im,
            ),
            selectable=False,
        )

    gmv_usd = _portfolio_gmv_usd(m1, fx_map)
    im_usd = _portfolio_im_usd(m1, fx_map)
    default_key = top[0].key if top else None

    return WaterfallVizData(
        gmv_usd=gmv_usd,
        im_usd=im_usd,
        top_segments=top,
        others=others,
        fx_notes=notes,
        default_selection_key=default_key,
        method_id=getattr(m1, "method_id", None) or "Method_1_GS_1806",
        component_layout="m1",
        column_ratio=(2, 5, 3),
        session_prefix="m1_wf",
    )
