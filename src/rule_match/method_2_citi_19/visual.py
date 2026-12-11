"""Method_2 visualization inputs: USD IM composition for the Step 2 waterfall.

Pure data prep. No Streamlit. Reads M2Result (already in USD) for the shared chart.
"""

from __future__ import annotations

from demo_page.waterfall_types import (
    OTHERS_KEY,
    TOP_N,
    ImSegment,
    SegmentComponents,
    WaterfallVizData,
    segment_key,
)
from rule_match.method_2_citi_19.models import M2NameResult, M2Result


def _aggregate_segments(names: list[M2NameResult]) -> list[ImSegment]:
    """Group ok legs by canonical_id + side; amounts are already USD."""
    buckets: dict[tuple[str, str], dict[str, float]] = {}
    for row in names:
        if row.status != "ok" or row.im is None:
            continue
        side = (row.residual_side or "").strip().lower()
        if side not in {"long", "short"}:
            continue
        cid = row.canonical_id or ""
        key = (cid, side)
        bucket = buckets.setdefault(
            key,
            {
                "base": 0.0,
                "liq": 0.0,
                "pos": 0.0,
                "sector": 0.0,
                "vol": 0.0,
                "im": 0.0,
            },
        )
        bucket["base"] += float(row.base_i or 0.0)
        bucket["liq"] += float(row.a_liq or 0.0)
        bucket["pos"] += float(row.a_pos or 0.0)
        bucket["sector"] += float(row.a_sector or 0.0)
        bucket["vol"] += float(row.a_vol or 0.0)
        bucket["im"] += float(row.im or 0.0)

    segments: list[ImSegment] = []
    for (cid, side), vals in buckets.items():
        comps = SegmentComponents(
            base_usd=vals["base"],
            liquidity_usd=vals["liq"],
            boxed_usd=0.0,
            im_usd=vals["im"],
            position_usd=vals["pos"],
            sector_usd=vals["sector"],
            volatility_usd=vals["vol"],
            layout="m2",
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


def build_m2_waterfall_data(
    m2: M2Result,
    *,
    top_n: int = TOP_N,
) -> WaterfallVizData:
    """Build USD GMV / IM / top-N segment / five-component payload for the shared chart."""
    notes = list(m2.usd_notes or [])
    segments = _aggregate_segments(list(m2.names or []))
    top = segments[: max(int(top_n), 0)]
    rest = segments[len(top) :]

    others: ImSegment | None = None
    if rest:
        base = sum(s.components.base_usd for s in rest)
        liq = sum(s.components.liquidity_usd for s in rest)
        pos = sum(s.components.position_usd for s in rest)
        sector = sum(s.components.sector_usd for s in rest)
        vol = sum(s.components.volatility_usd for s in rest)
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
                boxed_usd=0.0,
                im_usd=im,
                position_usd=pos,
                sector_usd=sector,
                volatility_usd=vol,
                layout="m2",
            ),
            selectable=False,
        )

    gmv_usd = m2.usd_gmv
    im_usd = m2.usd_im
    default_key = top[0].key if top else None

    return WaterfallVizData(
        gmv_usd=gmv_usd,
        im_usd=im_usd,
        top_segments=top,
        others=others,
        fx_notes=notes,
        default_selection_key=default_key,
        method_id=getattr(m2, "method_id", None) or "Method_2_CITI_19",
        component_layout="m2",
        column_ratio=(2, 5, 3),
        session_prefix="m2_wf",
    )
