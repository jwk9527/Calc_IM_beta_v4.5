"""Shared three-column USD IM waterfall (Altair + Streamlit selection).

Left: portfolio GMV and IM share one bar width, aligned on both sides (own y-axis).
Middle: top contribution segments + Others waterfall (own y-axis); top segments clickable.
Right: method-specific component waterfall for the selected segment (own y-axis).

Method-specific code only supplies WaterfallVizData; drawing stays here.
M1 uses column ratio [2, 5, 3] and Base/Liquidity/Boxed.
M2 uses column ratio [2, 5, 3] and Base/Liquidity/Position/Sector/Volatility.
"""

from __future__ import annotations

from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

from demo_page.waterfall_types import OTHERS_KEY, ImSegment, WaterfallVizData

IM_COLOR = "#1f4e79"
GMV_COLOR = "#94a3b8"
OTHERS_COLOR = "#cbd5e1"
BASE_COLOR = "#2563eb"
LIQ_COLOR = "#0d9488"
BOXED_COLOR = "#c2410c"
POS_COLOR = "#7c3aed"
SECTOR_COLOR = "#db2777"
VOL_COLOR = "#ea580c"
TOP_COLORS = ["#1d4ed8", "#7c3aed", "#db2777"]


def _fmt_usd(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:,.2f}"


def _state_keys(prefix: str) -> tuple[str, str, str]:
    return f"{prefix}_selected_key", f"{prefix}_fingerprint", f"{prefix}_middle_chart"


def _fingerprint(data: WaterfallVizData) -> str:
    parts = [s.key for s in data.top_segments]
    if data.others is not None:
        parts.append(f"{OTHERS_KEY}:{data.others.im_usd:.6f}")
    parts.append(f"im:{data.im_usd}")
    parts.append(f"gmv:{data.gmv_usd}")
    parts.append(f"layout:{data.component_layout}")
    return "|".join(parts)


def _ensure_selection(data: WaterfallVizData, selected_key: str, fingerprint_key: str) -> str | None:
    fp = _fingerprint(data)
    selectable = {s.key for s in data.selectable_segments}
    default = data.default_selection_key
    if st.session_state.get(fingerprint_key) != fp:
        st.session_state[fingerprint_key] = fp
        st.session_state[selected_key] = default if default in selectable else (
            next(iter(selectable), None)
        )
    current = st.session_state.get(selected_key)
    if current not in selectable:
        st.session_state[selected_key] = default if default in selectable else (
            next(iter(selectable), None)
        )
    return st.session_state.get(selected_key)


def _extract_clicked_key(event: Any) -> str | None:
    """Parse st.altair_chart on_select payload for selection_point name=seg_select."""
    if event is None:
        return None
    try:
        selection = event.selection
    except Exception:
        selection = event.get("selection") if hasattr(event, "get") else None
    if selection is None:
        return None

    payload = None
    if hasattr(selection, "seg_select"):
        payload = selection.seg_select
    elif hasattr(selection, "get"):
        payload = selection.get("seg_select")
    elif isinstance(selection, dict):
        payload = selection.get("seg_select")
    if payload is None:
        return None

    if isinstance(payload, list):
        if not payload:
            return None
        first = payload[0]
        if isinstance(first, dict) and "key" in first:
            return str(first["key"])
        return None
    if isinstance(payload, dict):
        if "key" in payload:
            val = payload["key"]
            if isinstance(val, list):
                return str(val[0]) if val else None
            if val is None or val == "":
                return None
            return str(val)
    return None


def _apply_middle_selection(
    event: Any,
    data: WaterfallVizData,
    selected_key: str,
) -> None:
    clicked = _extract_clicked_key(event)
    if not clicked or clicked == OTHERS_KEY:
        return
    selectable = {s.key for s in data.selectable_segments}
    if clicked in selectable:
        st.session_state[selected_key] = clicked


def _left_chart(gmv: float | None, im: float | None) -> alt.Chart:
    gmv_v = float(gmv or 0.0)
    im_v = float(im or 0.0)
    gmv_df = pd.DataFrame(
        [{"x": "Portfolio", "usd": gmv_v, "label": f"GMV {_fmt_usd(gmv_v)}", "kind": "GMV"}]
    )
    im_df = pd.DataFrame(
        [{"x": "Portfolio", "usd": im_v, "label": f"IM {_fmt_usd(im_v)}", "kind": "IM"}]
    )
    y_max = max(gmv_v, im_v, 0.0) * 1.12 if max(gmv_v, im_v, 0.0) > 0 else 1.0
    gmv_bar = (
        alt.Chart(gmv_df)
        .mark_bar(size=70, color=GMV_COLOR, opacity=0.95)
        .encode(
            x=alt.X("x:N", title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("usd:Q", title="USD", scale=alt.Scale(domain=[0, y_max])),
            tooltip=[alt.Tooltip("kind:N", title=""), alt.Tooltip("usd:Q", title="USD", format=",.2f")],
        )
    )
    im_bar = (
        alt.Chart(im_df)
        .mark_bar(size=70, color=IM_COLOR)
        .encode(
            x="x:N",
            y="usd:Q",
            tooltip=[alt.Tooltip("kind:N", title=""), alt.Tooltip("usd:Q", title="USD", format=",.2f")],
        )
    )
    gmv_text = (
        alt.Chart(gmv_df)
        .mark_text(dy=-8, color="#334155", fontSize=11, fontWeight="bold")
        .encode(x="x:N", y="usd:Q", text="label:N")
    )
    im_text = (
        alt.Chart(im_df)
        .mark_text(dy=-8, color="white", fontSize=11, fontWeight="bold")
        .encode(x="x:N", y="usd:Q", text="label:N")
    )
    if gmv_v > 0 and im_v > 0 and im_v / gmv_v < 0.12:
        im_text = (
            alt.Chart(im_df)
            .mark_text(dy=-10, color=IM_COLOR, fontSize=11, fontWeight="bold")
            .encode(x="x:N", y="usd:Q", text="label:N")
        )
    return (
        (gmv_bar + im_bar + gmv_text + im_text)
        .properties(title="GMV (USD) and IM (USD), same width", height=320)
        .configure_axis(labelFontSize=12, titleFontSize=12)
        .configure_title(fontSize=13, anchor="start")
    )


def _waterfall_rows(segments: list[tuple[str, str, float, bool, str]]) -> pd.DataFrame:
    """Build cumulative waterfall rows: (key, label, usd, selectable, color)."""
    rows = []
    cum = 0.0
    for key, label, usd, selectable, color in segments:
        y0 = cum
        y1 = cum + float(usd)
        rows.append(
            {
                "key": key,
                "label": label,
                "usd": float(usd),
                "y0": y0,
                "y1": y1,
                "mid": (y0 + y1) / 2.0,
                "selectable": selectable,
                "color": color,
                "text": _fmt_usd(usd),
            }
        )
        cum = y1
    return pd.DataFrame(rows)


def _middle_axis_label(key: str, label: str) -> str:
    """Middle x-axis: '+ticker' for long, '-ticker' for short, 'Others' for the rest."""
    key = str(key or "")
    if key == OTHERS_KEY or "|" not in key:
        return str(label)
    cid, side = key.rsplit("|", 1)
    if side == "long":
        return f"+{cid}"
    if side == "short":
        return f"-{cid}"
    return cid


def _middle_chart(data: WaterfallVizData, selected_key: str | None) -> alt.Chart:
    """Single-view waterfall so Streamlit on_select is allowed."""
    pieces: list[tuple[str, str, float, bool, str]] = []
    for i, seg in enumerate(data.top_segments):
        color = TOP_COLORS[i % len(TOP_COLORS)]
        pieces.append((seg.key, seg.label, seg.im_usd, True, color))
    if data.others is not None and abs(data.others.im_usd) > 0:
        pieces.append((data.others.key, data.others.label, data.others.im_usd, False, OTHERS_COLOR))
    df = _waterfall_rows(pieces)
    if df.empty:
        df = pd.DataFrame(
            [{"key": "", "label": "(none)", "usd": 0.0, "y0": 0.0, "y1": 0.0, "mid": 0.0,
              "selectable": False, "color": OTHERS_COLOR, "text": "0.00"}]
        )
    df = df.copy()
    df["axis_label"] = [_middle_axis_label(k, lab) for k, lab in zip(df["key"], df["label"])]
    df["selected"] = df["key"] == (selected_key or "")
    y_max = float(df["y1"].max()) * 1.12 if len(df) else 1.0
    if y_max <= 0:
        y_max = 1.0
    order = list(df["axis_label"])
    select = alt.selection_point(name="seg_select", fields=["key"])

    chart = (
        alt.Chart(df)
        .mark_bar(size=36, cursor="pointer")
        .encode(
            x=alt.X(
                "axis_label:N",
                sort=order,
                title=None,
                axis=alt.Axis(labelAngle=-30, labelLimit=220),
            ),
            y=alt.Y("y0:Q", title="USD", scale=alt.Scale(domain=[0, y_max])),
            y2="y1:Q",
            color=alt.Color("color:N", scale=None, legend=None),
            opacity=alt.condition(alt.datum.selected, alt.value(1.0), alt.value(0.78)),
            stroke=alt.condition(alt.datum.selected, alt.value("#f59e0b"), alt.value("#0f172a")),
            strokeWidth=alt.condition(alt.datum.selected, alt.value(3), alt.value(1)),
            tooltip=[
                alt.Tooltip("label:N", title="Segment"),
                alt.Tooltip("usd:Q", title="IM USD", format=",.2f"),
            ],
        )
        .add_params(select)
        .properties(
            title="IM (USD) → top 10 by canonical_id + side (+ long / − short)",
            height=320,
        )
    )
    return chart.configure_axis(labelFontSize=11, titleFontSize=12).configure_title(
        fontSize=13, anchor="start"
    )


def _right_component_rows(segment: ImSegment | None, layout: str) -> tuple[pd.DataFrame, str]:
    if layout == "m2":
        if segment is None:
            pieces = [
                ("base", "Base", 0.0, False, BASE_COLOR),
                ("liq", "Liquidity", 0.0, False, LIQ_COLOR),
                ("pos", "Position Concentration", 0.0, False, POS_COLOR),
                ("sector", "Sector Concentration", 0.0, False, SECTOR_COLOR),
                ("vol", "Volatility", 0.0, False, VOL_COLOR),
            ]
            title = "Select a top segment"
        else:
            c = segment.components
            pieces = [
                ("base", "Base", c.base_usd, False, BASE_COLOR),
                ("liq", "Liquidity", c.liquidity_usd, False, LIQ_COLOR),
                ("pos", "Position Concentration", c.position_usd, False, POS_COLOR),
                ("sector", "Sector Concentration", c.sector_usd, False, SECTOR_COLOR),
                ("vol", "Volatility", c.volatility_usd, False, VOL_COLOR),
            ]
            title = f"{segment.label} → components"
        return _waterfall_rows(pieces), title

    # M1 default
    if segment is None:
        pieces = [
            ("base", "Base (MDR)", 0.0, False, BASE_COLOR),
            ("liq", "Liquidity", 0.0, False, LIQ_COLOR),
            ("boxed", "Boxed-Paired", 0.0, False, BOXED_COLOR),
        ]
        title = "Select a top segment"
    else:
        c = segment.components
        pieces = [
            ("base", "Base (MDR)", c.base_usd, False, BASE_COLOR),
            ("liq", "Liquidity", c.liquidity_usd, False, LIQ_COLOR),
            ("boxed", "Boxed-Paired", c.boxed_usd, False, BOXED_COLOR),
        ]
        title = f"{segment.label} → components"
    return _waterfall_rows(pieces), title


def _right_chart(segment: ImSegment | None, layout: str = "m1") -> alt.Chart:
    df, title = _right_component_rows(segment, layout)
    y_max = float(df["y1"].max()) * 1.12 if len(df) and df["y1"].max() > 0 else 1.0
    order = list(df["label"])
    bars = (
        alt.Chart(df)
        .mark_bar(size=48 if layout != "m2" else 36, stroke="#0f172a", strokeWidth=1)
        .encode(
            x=alt.X("label:N", sort=order, title=None, axis=alt.Axis(labelAngle=-20)),
            y=alt.Y("y0:Q", title="USD", scale=alt.Scale(domain=[0, y_max])),
            y2="y1:Q",
            color=alt.Color("color:N", scale=None, legend=None),
            tooltip=[
                alt.Tooltip("label:N", title="Component"),
                alt.Tooltip("usd:Q", title="USD", format=",.2f"),
            ],
        )
    )
    labels = (
        alt.Chart(df)
        .mark_text(dy=-6, fontSize=10, color="#0f172a")
        .encode(x=alt.X("label:N", sort=order), y="y1:Q", text="text:N")
    )
    return (
        (bars + labels)
        .properties(title=title, height=320)
        .configure_axis(labelFontSize=11, titleFontSize=12)
        .configure_title(fontSize=13, anchor="start")
    )


def _right_caption(seg: ImSegment | None, layout: str) -> str:
    if seg is None:
        return "No selectable segment."
    c = seg.components
    if layout == "m2":
        return (
            f"Components sum {_fmt_usd(seg.components.im_usd)} "
            f"(Base {_fmt_usd(c.base_usd)} · "
            f"Liq {_fmt_usd(c.liquidity_usd)} · "
            f"Pos {_fmt_usd(c.position_usd)} · "
            f"Sector {_fmt_usd(c.sector_usd)} · "
            f"Vol {_fmt_usd(c.volatility_usd)})"
        )
    return (
        f"Components sum {_fmt_usd(seg.components.im_usd)} "
        f"(Base {_fmt_usd(c.base_usd)} · "
        f"LR {_fmt_usd(c.liquidity_usd)} · "
        f"Boxed {_fmt_usd(c.boxed_usd)})"
    )


def render_im_waterfall(data: WaterfallVizData) -> None:
    """Render the three-column interactive USD IM waterfall on Step 2."""
    layout = (data.component_layout or "m1").strip().lower()
    ratio = tuple(data.column_ratio or ((2, 5, 3) if layout == "m2" else (2, 5, 3)))
    if len(ratio) != 3:
        ratio = (2, 5, 3)
    prefix = data.session_prefix or ("m2_wf" if layout == "m2" else "m1_wf")
    selected_key, fingerprint_key, chart_key = _state_keys(prefix)

    if layout == "m2":
        st.subheader("USD IM composition (waterfall)")
        st.caption(
            "Left: portfolio GMV (USD) and IM (USD) share the same bar width. "
            "Middle: IM split into the top 10 segments by canonical_id + direction (clickable) and Others; "
            "x-axis shows +ticker for long and −ticker for short. "
            "Right: Base, Liquidity, Position Concentration, Sector Concentration, and Volatility "
            "for the selected segment. Each column uses its own y-axis. "
            "USD = local / FX_perUSD. Column ratio 2:5:3."
        )
    else:
        st.subheader("USD IM composition (waterfall)")
        st.caption(
            "Left: portfolio GMV (USD) and IM (USD) share the same bar width, aligned on both sides. "
            "Middle: IM split into the top 10 segments by canonical_id + direction (clickable) and Others; "
            "x-axis shows +ticker for long and −ticker for short. "
            "Right: Base (MDR), Liquidity, and Boxed-Paired for the selected segment. "
            "Each column uses its own y-axis. USD = local / FX_perUSD."
        )

    selected = _ensure_selection(data, selected_key, fingerprint_key)
    c1, c2, c3 = st.columns(list(ratio), gap="medium")

    with c1:
        st.altair_chart(_left_chart(data.gmv_usd, data.im_usd), width="stretch")
        st.caption(
            f"GMV {_fmt_usd(data.gmv_usd)} · IM {_fmt_usd(data.im_usd)}"
        )

    with c2:
        event = st.altair_chart(
            _middle_chart(data, selected),
            width="stretch",
            key=chart_key,
            on_select="rerun",
            selection_mode="seg_select",
        )
        before = selected
        _apply_middle_selection(event, data, selected_key)
        selected = st.session_state.get(selected_key)
        if selected != before:
            st.rerun()
        mid_sum = sum(s.im_usd for s in data.top_segments) + (
            data.others.im_usd if data.others is not None else 0.0
        )
        st.caption(
            f"Segments + Others = {_fmt_usd(mid_sum)} "
            f"(portfolio IM {_fmt_usd(data.im_usd)})"
        )

    with c3:
        seg = data.segment_by_key(selected)
        if seg is None or not seg.selectable:
            seg = data.segment_by_key(data.default_selection_key)
        st.altair_chart(_right_chart(seg, layout=layout), width="stretch")
        st.caption(_right_caption(seg, layout))

    if data.fx_notes:
        st.caption("FX notes: " + " · ".join(data.fx_notes))
