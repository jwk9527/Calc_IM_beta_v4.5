"""Apply Method_1_GS_1806 to a step-1 PortfolioResult (in memory or loaded snapshot).

v4.4: reads pre-pairing lots, recomputes L per leg, supports adv60==0 → LR=100% MV,
Boxed Pairs (identical + DR), and USD totals via FX_perUSD.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any

from get_portfolio.metrics import liquidity_days
from get_portfolio.models import NameMetrics, PortfolioResult, UnderlyingMetrics
from rule_match.method_1_gs_1806.config import (
    CURRENCY_RULE,
    IM_DEFINITION,
    MARKET_RULES,
    METHOD_ID,
    SCHEDULES,
    LiquiditySchedule,
    MarketRule,
    parameters_used,
)
from rule_match.models import M1CurrencyTotal, M1NameResult, M1Result

IDENTICAL_HEDGE_RATE = 0.02
DR_HEDGE_RATE = 0.05
EXCESS_SHORT_RATE = 0.30
_FX_REL_TOL = 1e-9

CROSS_CURRENCY_NOTE = (
    "Method_1_GS_1806 reports MDR/LR/Boxed in each listing trading currency. "
    "FX_perUSD is local currency per 1 USD (USD blank → 1). "
    "USD total IM = Σ (currency IM / FX_perUSD) for currencies with a usable FX."
)


def _layer_sqrt(abs_mv: float, l_days: float, rate: float, cap: float) -> float:
    """Abs(MV) × [rate × √max(min(L, cap)−1, 0) × (min(cap, L)−1) / L]."""
    width = min(l_days, cap) - 1.0
    pos = max(width, 0.0)
    return abs_mv * (rate * math.sqrt(pos) * pos / l_days)


def _layer_band(abs_mv: float, l_days: float, rate: float, lo: float, hi: float | None) -> float:
    """Abs(MV) × [rate × (min(L, hi) − min(L, lo)) / L]; hi=None uses L itself."""
    upper = l_days if hi is None else min(l_days, hi)
    span = upper - min(l_days, lo)
    return abs_mv * (rate * span / l_days)


def liquidity_layers(
    *,
    abs_mv: float,
    l_days: float,
    schedule: LiquiditySchedule,
) -> dict[str, float]:
    """Return named LR layers and LR_ttl. ``l_days`` must be > 0; caller handles 0/missing."""
    if l_days <= 0:
        out = {
            schedule.lr_lt_1_name: 0.0,
            schedule.sqrt_layer.name: 0.0,
            schedule.mid_layer.name: 0.0,
            schedule.tail_layer.name: 0.0,
            schedule.total_name: 0.0,
        }
        return out
    lr_lt_1 = 0.0
    lr_sqrt = _layer_sqrt(abs_mv, l_days, schedule.sqrt_layer.rate, schedule.sqrt_layer.cap_days)
    lr_mid = _layer_band(
        abs_mv, l_days, schedule.mid_layer.rate, schedule.mid_layer.lo_days, schedule.mid_layer.hi_days
    )
    lr_tail = _layer_band(
        abs_mv, l_days, schedule.tail_layer.rate, schedule.tail_layer.lo_days, schedule.tail_layer.hi_days
    )
    return {
        schedule.lr_lt_1_name: lr_lt_1,
        schedule.sqrt_layer.name: lr_sqrt,
        schedule.mid_layer.name: lr_mid,
        schedule.tail_layer.name: lr_tail,
        schedule.total_name: lr_lt_1 + lr_sqrt + lr_mid + lr_tail,
    }


def residual_side(net_signed_shares: float) -> str:
    if net_signed_shares > 0:
        return "long"
    if net_signed_shares < 0:
        return "short"
    return "flat"


def mdr_rate_for(rule: MarketRule, side: str) -> float | None:
    if side == "long":
        return rule.long_mdr
    if side == "short":
        return rule.short_mdr
    return None


def _parse_adv60(adv60: float | None) -> tuple[str, float | None]:
    """Return (kind, value) where kind is zero / positive / missing / invalid."""
    if adv60 is None:
        return "missing", None
    if isinstance(adv60, str) and adv60.strip() == "":
        return "missing", None
    try:
        value = float(adv60)
    except (TypeError, ValueError):
        return "invalid", None
    if not math.isfinite(value):
        return "invalid", None
    if value == 0.0:
        return "zero", 0.0
    if value < 0.0:
        return "invalid", value
    return "positive", value


def compute_name_im(
    *,
    market: str,
    net_signed_shares: float,
    close: float | None,
    adv60: float | None,
    s_lq_days60: float | None = None,
    adv60_error: str | None = None,
    canonical_id: str = "",
    exchange_region: str = "",
    trading_currency: str = "",
    used_as_of=None,
    lot_id: str | None = None,
) -> M1NameResult:
    """Compute one lot/leg Default_Margin_Req (MDR + LR; Boxed added later)."""
    notes: list[str] = []
    abs_q = abs(float(net_signed_shares))
    side = residual_side(net_signed_shares)
    rule = MARKET_RULES.get(market)
    empty = dict(
        canonical_id=canonical_id,
        market=market,
        exchange_region=exchange_region,
        trading_currency=trading_currency,
        residual_side=side,
        net_signed_shares=float(net_signed_shares),
        abs_net_shares=abs_q,
        used_as_of=used_as_of,
        close=close,
        market_value=None,
        adv60=adv60,
        l_days=None,
        s_lq_days60=s_lq_days60,
        market_class=rule.market_class if rule else None,
        market_label=rule.label if rule else None,
        mdr_rate=None,
        mdr_amount=None,
        lr_lt_1=None,
        lr_lt_5=None,
        lr_lt_10=None,
        lr_lt_30=None,
        lr_gt_30=None,
        lr_ttl=None,
        boxed_amount=0.0,
        im=None,
        im_pct_of_mv=None,
        lot_id=lot_id,
    )

    if rule is None:
        err = (
            f"{canonical_id or market}: Method_1_GS_1806 has no MDR / market-class "
            f"mapping for market {market!r} (expected US, HK, or CN)."
        )
        return M1NameResult(**empty, status="error", error=err, notes=notes)

    if side == "flat":
        notes.append(f"{canonical_id or market}: quantity is 0; IM = 0.")
        return M1NameResult(
            **{
                **empty,
                "market_value": 0.0,
                "l_days": 0.0,
                "mdr_rate": None,
                "mdr_amount": 0.0,
                "lr_lt_1": 0.0,
                "lr_lt_5": 0.0 if rule.market_class == "NewMarket" else None,
                "lr_lt_10": 0.0 if rule.market_class == "CoreMarket" else None,
                "lr_lt_30": 0.0,
                "lr_gt_30": 0.0,
                "lr_ttl": 0.0,
                "boxed_amount": 0.0,
                "im": 0.0,
                "im_pct_of_mv": None,
            },
            status="ok",
            error=None,
            notes=notes,
        )

    if close is None or not (close > 0):
        err = (
            f"{canonical_id or market}: no used-as-of unadjusted close, so Market_Value "
            "and IM cannot be computed."
        )
        return M1NameResult(**empty, status="error", error=err, notes=notes)

    market_value = abs_q * float(close)
    rate = mdr_rate_for(rule, side)
    mdr_amount = rate * market_value
    schedule = SCHEDULES[rule.market_class]
    is_core = rule.market_class == "CoreMarket"

    adv_kind, adv_value = _parse_adv60(adv60)
    if adv_kind == "zero":
        notes.append(f"{canonical_id or market}: adv60=0 → LR = 100% of |MV|.")
        lr_ttl = market_value
        im = mdr_amount + lr_ttl
        pct = (im / market_value) if market_value else None
        return M1NameResult(
            canonical_id=canonical_id,
            market=market,
            exchange_region=exchange_region,
            trading_currency=trading_currency,
            residual_side=side,
            net_signed_shares=float(net_signed_shares),
            abs_net_shares=abs_q,
            used_as_of=used_as_of,
            close=float(close),
            market_value=market_value,
            adv60=adv60,
            l_days=None,
            s_lq_days60=None,
            market_class=rule.market_class,
            market_label=rule.label,
            mdr_rate=rate,
            mdr_amount=mdr_amount,
            lr_lt_1=0.0,
            lr_lt_5=0.0 if not is_core else None,
            lr_lt_10=0.0 if is_core else None,
            lr_lt_30=0.0,
            lr_gt_30=market_value,
            lr_ttl=lr_ttl,
            boxed_amount=0.0,
            im=im,
            im_pct_of_mv=pct,
            lot_id=lot_id,
            status="ok",
            error=None,
            notes=notes,
        )

    # Always recompute L from this leg's shares / adv60 (ignore netted s_lq_days60).
    l_days = liquidity_days(abs_q, adv_value) if adv_kind == "positive" else None
    if l_days is None:
        if adv_kind == "missing":
            reason = adv60_error or "ADV60 is missing or not positive"
        elif adv_kind == "invalid":
            reason = adv60_error or "ADV60 is invalid or negative"
        else:
            reason = adv60_error or "ADV60 is missing or not positive"
        err = (
            f"{canonical_id or market}: cannot compute L_days / LiquidityReq because {reason}. "
            "LR and IM are left empty (not silently set to 0)."
        )
        return M1NameResult(
            **{
                **empty,
                "market_value": market_value,
                "mdr_rate": rate,
                "mdr_amount": mdr_amount,
                "s_lq_days60": s_lq_days60,
                "boxed_amount": 0.0,
            },
            status="error",
            error=err,
            notes=notes,
        )

    layers = liquidity_layers(abs_mv=market_value, l_days=float(l_days), schedule=schedule)
    lr_ttl = layers[schedule.total_name]
    im = mdr_amount + lr_ttl
    pct = (im / market_value) if market_value else None

    return M1NameResult(
        canonical_id=canonical_id,
        market=market,
        exchange_region=exchange_region,
        trading_currency=trading_currency,
        residual_side=side,
        net_signed_shares=float(net_signed_shares),
        abs_net_shares=abs_q,
        used_as_of=used_as_of,
        close=float(close),
        market_value=market_value,
        adv60=adv60,
        l_days=float(l_days),
        s_lq_days60=float(l_days),
        market_class=rule.market_class,
        market_label=rule.label,
        mdr_rate=rate,
        mdr_amount=mdr_amount,
        lr_lt_1=layers.get("LR_<1"),
        lr_lt_5=layers.get("LR_<5") if not is_core else None,
        lr_lt_10=layers.get("LR_<10") if is_core else None,
        lr_lt_30=layers.get("LR_<30"),
        lr_gt_30=layers.get("LR_>30"),
        lr_ttl=lr_ttl,
        boxed_amount=0.0,
        im=im,
        im_pct_of_mv=pct,
        lot_id=lot_id,
        status="ok",
        error=None,
        notes=notes,
    )


def _truthy_flag(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            return False
        return float(value) != 0.0
    text = str(value).strip().lower()
    if text in {"", "0", "false", "no", "n", "nan", "none", "null"}:
        return False
    if text in {"1", "true", "yes", "y"}:
        return True
    return False


def _normalize_leg(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip().upper()
    if text in {"", "NAN", "NONE", "NULL"}:
        return None
    if text in {"DR", "ADR", "ADS", "GDR"}:
        return "DR"
    if text in {"ORD", "ORDINARY", "COMMON", "LOCAL", "SHARE", "SHARES"}:
        return "ORD"
    return None


def _parse_ratio(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        ratio = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(ratio) or ratio <= 0:
        return None
    return ratio


def _parse_fx(value: Any, trading_currency: str) -> tuple[str, float | None]:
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


@dataclass
class _LegPos:
    index: int
    canonical_id: str
    trading_currency: str
    market: str
    close: float | None
    signed: float
    remaining: float
    lot: Any
    fx_status: str
    fx: float | None
    flag: bool
    pair_id: str | None
    leg: str | None
    ratio: float | None


def _lot_inputs(portfolio: PortfolioResult) -> list[Any]:
    lots = list(portfolio.lots or [])
    if lots:
        return lots
    # Compatibility for fixtures that only populate underlyings.
    return list(portfolio.underlyings or [])


def _signed_of(row: Any) -> float:
    if hasattr(row, "signed_shares") and row.signed_shares is not None:
        return float(row.signed_shares)
    return float(getattr(row, "net_signed_shares", 0.0) or 0.0)


def _lot_id_of(row: Any, index: int) -> str | None:
    return getattr(row, "lot_id", None) or f"lot-{index+1}"


def _build_positions(rows: list[Any]) -> list[_LegPos]:
    out: list[_LegPos] = []
    for i, row in enumerate(rows):
        ccy = getattr(row, "trading_currency", "") or ""
        fx_status, fx = _parse_fx(getattr(row, "FX_perUSD", None), ccy)
        pair_raw = getattr(row, "DR_pair_id", None)
        pair_id = None
        if pair_raw is not None and str(pair_raw).strip() not in {"", "None", "nan", "NaN"}:
            pair_id = str(pair_raw).strip()
        signed = _signed_of(row)
        out.append(
            _LegPos(
                index=i,
                canonical_id=getattr(row, "canonical_id", "") or "",
                trading_currency=ccy,
                market=getattr(row, "market", "") or "",
                close=getattr(row, "close", None),
                signed=signed,
                remaining=signed,
                lot=row,
                fx_status=fx_status,
                fx=fx,
                flag=_truthy_flag(getattr(row, "DR_hedge_flag", 0)),
                pair_id=pair_id,
                leg=_normalize_leg(getattr(row, "DR_leg", None)),
                ratio=_parse_ratio(getattr(row, "DR_ratio", None)),
            )
        )
    return out


def _consume_side(positions: list[_LegPos], indices: list[int], amount: float, *, long_side: bool) -> None:
    """Reduce remaining absolute quantity on one side by ``amount`` shares."""
    left = float(amount)
    for idx in indices:
        if left <= 0:
            break
        pos = positions[idx]
        if long_side:
            if pos.remaining <= 0:
                continue
            take = min(pos.remaining, left)
            pos.remaining -= take
            left -= take
        else:
            if pos.remaining >= 0:
                continue
            avail = -pos.remaining
            take = min(avail, left)
            pos.remaining += take
            left -= take


def _side_indices(positions: list[_LegPos], group_idx: list[int], *, long_side: bool) -> list[int]:
    out = []
    for i in group_idx:
        rem = positions[i].remaining
        if long_side and rem > 0:
            out.append(i)
        elif (not long_side) and rem < 0:
            out.append(i)
    return out


def _sum_abs_remaining(positions: list[_LegPos], indices: list[int]) -> float:
    return float(sum(abs(positions[i].remaining) for i in indices))


def _attach_charge(charges: dict[int, float], indices: list[int], amount: float, positions: list[_LegPos]) -> None:
    if amount == 0 or not indices:
        return
    # Prefer the lot with the largest absolute remaining contribution; else first.
    best = max(indices, key=lambda i: abs(positions[i].signed))
    charges[best] = charges.get(best, 0.0) + float(amount)


def _usable_close(close: float | None) -> float | None:
    if close is None:
        return None
    try:
        value = float(close)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or value <= 0:
        return None
    return value


def _compute_boxed_charges(positions: list[_LegPos]) -> tuple[dict[int, float], list[str]]:
    charges: dict[int, float] = {}
    notes: list[str] = []

    # 1) Identical-security pairing by canonical_id.
    by_cid: dict[str, list[int]] = {}
    for pos in positions:
        if pos.canonical_id:
            by_cid.setdefault(pos.canonical_id, []).append(pos.index)

    for cid, idxs in by_cid.items():
        long_idx = _side_indices(positions, idxs, long_side=True)
        short_idx = _side_indices(positions, idxs, long_side=False)
        q_l = _sum_abs_remaining(positions, long_idx)
        q_s = _sum_abs_remaining(positions, short_idx)
        if q_l <= 0 or q_s <= 0:
            continue
        q_h = min(q_l, q_s)
        close = None
        for i in idxs:
            close = _usable_close(positions[i].close)
            if close is not None:
                break
        if close is None:
            notes.append(f"{cid}: identical-security pair skipped (missing close).")
            continue
        v_h_l = q_h * close
        v_e_s = (q_s - q_h) * close
        long_charge = IDENTICAL_HEDGE_RATE * v_h_l
        short_charge = EXCESS_SHORT_RATE * v_e_s
        _attach_charge(charges, long_idx, long_charge, positions)
        _attach_charge(charges, short_idx, short_charge, positions)
        _consume_side(positions, long_idx, q_h, long_side=True)
        _consume_side(positions, short_idx, q_h, long_side=False)
        notes.append(
            f"{cid}: identical boxed q_H={q_h:g}; "
            f"long addon {long_charge:g}; excess-short addon {short_charge:g}."
        )

    # 2) DR pairing on remaining quantity.
    by_pair: dict[str, list[int]] = {}
    for pos in positions:
        if pos.flag and pos.pair_id:
            by_pair.setdefault(pos.pair_id, []).append(pos.index)
        elif pos.flag and not pos.pair_id:
            notes.append(f"{pos.canonical_id}: DR_hedge_flag set but DR_pair_id blank; no DR pair.")
        elif pos.pair_id and not pos.flag:
            notes.append(
                f"{pos.canonical_id}: DR_pair_id={pos.pair_id!r} without DR_hedge_flag; no DR pair."
            )

    for pair_id, idxs in by_pair.items():
        cids = {positions[i].canonical_id for i in idxs}
        if len(cids) != 2:
            notes.append(
                f"DR pair {pair_id!r}: need exactly two different canonical_id, got {sorted(cids)}; skipped."
            )
            continue
        # Collapse to one position record per canonical_id using remaining sums.
        by_leg_cid: dict[str, list[int]] = {}
        for i in idxs:
            by_leg_cid.setdefault(positions[i].canonical_id, []).append(i)
        legs_meta = []
        ok = True
        for cid, c_idxs in by_leg_cid.items():
            legs = {positions[i].leg for i in c_idxs}
            legs.discard(None)
            if len(legs) != 1:
                notes.append(f"DR pair {pair_id!r}: {cid} missing/conflict DR_leg; skipped.")
                ok = False
                break
            leg = next(iter(legs))
            ratios = [positions[i].ratio for i in c_idxs if positions[i].ratio is not None]
            ratio = None
            if ratios:
                ratio = ratios[0]
                if any(not _same_fx(ratio, r) for r in ratios[1:]):
                    notes.append(f"DR pair {pair_id!r}: conflicting DR_ratio on {cid}; skipped.")
                    ok = False
                    break
            net_rem = float(sum(positions[i].remaining for i in c_idxs))
            close = None
            ccy = positions[c_idxs[0]].trading_currency
            for i in c_idxs:
                close = _usable_close(positions[i].close)
                if close is not None:
                    break
            legs_meta.append(
                {
                    "cid": cid,
                    "idxs": c_idxs,
                    "leg": leg,
                    "ratio": ratio,
                    "net_rem": net_rem,
                    "close": close,
                    "ccy": ccy,
                }
            )
        if not ok:
            continue
        leg_types = {m["leg"] for m in legs_meta}
        if leg_types != {"ORD", "DR"}:
            notes.append(f"DR pair {pair_id!r}: need one ORD and one DR leg; skipped.")
            continue
        if legs_meta[0]["cid"] == legs_meta[1]["cid"]:
            notes.append(f"DR pair {pair_id!r}: same canonical_id; skipped.")
            continue
        # Directions: net remaining must be opposite signs and non-zero.
        if legs_meta[0]["net_rem"] == 0 or legs_meta[1]["net_rem"] == 0:
            notes.append(f"DR pair {pair_id!r}: a leg has no remaining quantity; skipped.")
            continue
        if (legs_meta[0]["net_rem"] > 0) == (legs_meta[1]["net_rem"] > 0):
            notes.append(f"DR pair {pair_id!r}: same direction remaining; skipped.")
            continue
        ratios = [m["ratio"] for m in legs_meta if m["ratio"] is not None]
        if not ratios:
            notes.append(f"DR pair {pair_id!r}: missing DR_ratio (>0); skipped.")
            continue
        ratio = ratios[0]
        if any(not _same_fx(ratio, r) for r in ratios[1:]):
            notes.append(f"DR pair {pair_id!r}: conflicting DR_ratio values; skipped.")
            continue
        if any(m["close"] is None for m in legs_meta):
            notes.append(f"DR pair {pair_id!r}: missing close; skipped.")
            continue

        def ord_equiv(meta: dict) -> float:
            q = abs(meta["net_rem"])
            return q if meta["leg"] == "ORD" else q * ratio

        long_meta = next(m for m in legs_meta if m["net_rem"] > 0)
        short_meta = next(m for m in legs_meta if m["net_rem"] < 0)
        eq_l = ord_equiv(long_meta)
        eq_s = ord_equiv(short_meta)
        h = min(eq_l, eq_s)
        if h <= 0:
            continue

        def units_from_ord_equiv(meta: dict, ord_qty: float) -> float:
            return ord_qty if meta["leg"] == "ORD" else ord_qty / ratio

        long_hedged_units = units_from_ord_equiv(long_meta, h)
        short_hedged_units = units_from_ord_equiv(short_meta, h)
        excess_short_ord = eq_s - h
        excess_short_units = units_from_ord_equiv(short_meta, excess_short_ord)

        v_h_l = long_hedged_units * float(long_meta["close"])
        v_e_s = excess_short_units * float(short_meta["close"])
        long_charge = DR_HEDGE_RATE * v_h_l
        short_charge = EXCESS_SHORT_RATE * v_e_s
        _attach_charge(charges, long_meta["idxs"], long_charge, positions)
        _attach_charge(charges, short_meta["idxs"], short_charge, positions)

        # Consume remaining in each leg's native units.
        _consume_side(positions, long_meta["idxs"], long_hedged_units, long_side=True)
        _consume_side(positions, short_meta["idxs"], short_hedged_units, long_side=False)
        notes.append(
            f"DR pair {pair_id!r}: h_ord={h:g}; long addon {long_charge:g} on {long_meta['cid']}; "
            f"excess-short addon {short_charge:g} on {short_meta['cid']}."
        )

    return charges, notes


def _from_row(row: Any, *, index: int) -> M1NameResult:
    signed = _signed_of(row)
    lot_id = _lot_id_of(row, index)
    if getattr(row, "status", "ok") != "ok":
        rule = MARKET_RULES.get(getattr(row, "market", ""), None)
        return M1NameResult(
            canonical_id=getattr(row, "canonical_id", "") or "",
            market=getattr(row, "market", "") or "",
            exchange_region=getattr(row, "exchange_region", "") or "",
            trading_currency=getattr(row, "trading_currency", "") or "",
            residual_side=residual_side(signed),
            net_signed_shares=signed,
            abs_net_shares=abs(signed),
            used_as_of=getattr(row, "used_as_of", None),
            close=getattr(row, "close", None),
            market_value=None,
            adv60=getattr(row, "adv60", None),
            l_days=None,
            s_lq_days60=getattr(row, "s_lq_days60", None),
            market_class=rule.market_class if rule else None,
            market_label=rule.label if rule else None,
            mdr_rate=None,
            mdr_amount=None,
            lr_lt_1=None,
            lr_lt_5=None,
            lr_lt_10=None,
            lr_lt_30=None,
            lr_gt_30=None,
            lr_ttl=None,
            boxed_amount=0.0,
            im=None,
            im_pct_of_mv=None,
            lot_id=lot_id,
            status="error",
            error=getattr(row, "error", None)
            or f"{getattr(row, 'canonical_id', '')}: step-1 fetch failed; IM not computed.",
            notes=list(getattr(row, "notes", None) or []),
        )
    return compute_name_im(
        market=getattr(row, "market", "") or "",
        net_signed_shares=signed,
        close=getattr(row, "close", None),
        adv60=getattr(row, "adv60", None),
        s_lq_days60=getattr(row, "s_lq_days60", None),
        adv60_error=getattr(row, "adv60_error", None),
        canonical_id=getattr(row, "canonical_id", "") or "",
        exchange_region=getattr(row, "exchange_region", "") or "",
        trading_currency=getattr(row, "trading_currency", "") or "",
        used_as_of=getattr(row, "used_as_of", None),
        lot_id=lot_id,
    )


def _currency_fx_map(positions: list[_LegPos]) -> dict[str, tuple[str, float | None, list[float]]]:
    by_ccy: dict[str, list[tuple[str, float | None]]] = {}
    for pos in positions:
        ccy = (pos.trading_currency or "").strip().upper()
        if not ccy:
            continue
        by_ccy.setdefault(ccy, []).append((pos.fx_status, pos.fx))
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


def _currency_totals(names: list[M1NameResult]) -> dict[str, M1CurrencyTotal]:
    by: dict[str, list[M1NameResult]] = {}
    for row in names:
        by.setdefault(row.trading_currency or "", []).append(row)
    out: dict[str, M1CurrencyTotal] = {}
    for ccy, rows in by.items():
        ok = [x for x in rows if x.status == "ok" and x.im is not None]
        err = [x for x in rows if x.status == "error"]
        notes: list[str] = []
        if err:
            notes.append(
                f"{ccy or '(no currency)'}: {len(err)} name(s) excluded from IM total "
                f"({', '.join(x.canonical_id for x in err)})."
            )

        def _sum(attr: str) -> float | None:
            vals = [getattr(x, attr) for x in ok if getattr(x, attr) is not None]
            return float(sum(vals)) if ok else (0.0 if not rows else None)

        gmv_vals = [x.market_value for x in ok if x.market_value is not None]
        gmv = float(sum(gmv_vals)) if gmv_vals else (0.0 if ok else None)
        out[ccy] = M1CurrencyTotal(
            trading_currency=ccy,
            n_names=len(rows),
            n_ok=len(ok),
            n_error=len(err),
            market_value_total=_sum("market_value") if ok else None,
            mdr_total=_sum("mdr_amount") if ok else None,
            lr_ttl_total=_sum("lr_ttl") if ok else None,
            boxed_total=_sum("boxed_amount") if ok else None,
            im_total=_sum("im") if ok else None,
            gmv_total=gmv,
            notes=notes,
        )
    return dict(sorted(out.items(), key=lambda kv: kv[0]))


def apply_method_1_gs_1806(portfolio: PortfolioResult) -> M1Result:
    """Consume a step-1 PortfolioResult; do not re-fetch market data."""
    rows = _lot_inputs(portfolio)
    names = [_from_row(row, index=i) for i, row in enumerate(rows)]
    positions = _build_positions(rows)
    charges, pair_notes = _compute_boxed_charges(positions)

    for idx, amount in charges.items():
        if idx < 0 or idx >= len(names):
            continue
        row = names[idx]
        boxed = float(amount)
        if row.status != "ok" or row.im is None:
            # Still record the charge note; do not invent IM on an error row.
            row.notes = list(row.notes or []) + [
                f"Boxed addon {boxed:g} computed but IM row is not ok; not applied."
            ]
            continue
        row.boxed_amount = float(row.boxed_amount or 0.0) + boxed
        row.im = float(row.mdr_amount or 0.0) + float(row.lr_ttl or 0.0) + float(row.boxed_amount or 0.0)
        if row.market_value:
            row.im_pct_of_mv = row.im / row.market_value
        row.notes = list(row.notes or []) + [f"Boxed addon {boxed:g} attached to this leg."]

    # Portfolio-level pairing notes (dedupe lightly).
    portfolio_notes = list(dict.fromkeys(pair_notes))

    names.sort(key=lambda r: (r.trading_currency, r.canonical_id, r.lot_id or ""))
    by_ccy = _currency_totals(names)
    for tot in by_ccy.values():
        if portfolio_notes:
            # Keep only notes that mention this currency's names lightly: attach all at portfolio level via result.
            pass

    currencies = [c for c in by_ccy if c]
    fx_map = _currency_fx_map(positions)
    usd_notes: list[str] = []
    usd_total = 0.0
    usd_ok = False
    for ccy, tot in by_ccy.items():
        if not ccy or tot.im_total is None:
            continue
        key = ccy.strip().upper()
        status, fx, values = fx_map.get(key, ("missing", None, []))
        if status != "ok" or fx is None or fx <= 0:
            if status == "missing":
                usd_notes.append(f"{ccy}: missing FX_perUSD — excluded from USD totals")
            elif status == "invalid":
                usd_notes.append(f"{ccy}: invalid FX_perUSD — excluded from USD totals")
            elif status == "conflict":
                shown = ", ".join(f"{v:g}" for v in values)
                usd_notes.append(
                    f"{ccy}: names disagree on FX_perUSD ({shown}) — excluded from USD totals"
                )
            else:
                usd_notes.append(f"{ccy}: FX unavailable — excluded from USD totals")
            continue
        usd_total += float(tot.im_total) / float(fx)
        usd_ok = True
        # Rate notes vs pre-pairing GMV.
        if tot.gmv_total and tot.gmv_total > 0:
            tot.notes = list(tot.notes or []) + [
                (
                    f"{ccy}: r_MDR={((tot.mdr_total or 0)/tot.gmv_total):.6%}, "
                    f"r_LR={((tot.lr_ttl_total or 0)/tot.gmv_total):.6%}, "
                    f"r_Boxed={((tot.boxed_total or 0)/tot.gmv_total):.6%}, "
                    f"r_IM={((tot.im_total or 0)/tot.gmv_total):.6%} "
                    f"(denom=pre-pairing GMV {tot.gmv_total:g})."
                )
            ]

    note = CROSS_CURRENCY_NOTE
    if portfolio_notes:
        note = note + " " + " ".join(portfolio_notes)
    if usd_notes:
        note = note + " " + " ".join(usd_notes)

    return M1Result(
        method_id=METHOD_ID,
        names=names,
        by_currency=by_ccy,
        mixed_currency=len(currencies) > 1,
        currencies=currencies,
        parameters=parameters_used(),
        cross_currency_note=note,
        usd_im_total=usd_total if usd_ok else None,
        usd_notes=usd_notes,
    )


# Re-export for tests that tweak a result.
replace_name = replace
