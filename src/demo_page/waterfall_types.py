"""Shared USD IM waterfall data shapes (no Streamlit). Used by M1/M2 visuals and drawing."""

from __future__ import annotations

from dataclasses import dataclass, field

OTHERS_KEY = "__others__"
TOP_N = 10


@dataclass(frozen=True)
class SegmentComponents:
    """USD components of one canonical_id + direction segment.

    layout \"m1\": Base / Liquidity / Boxed.
    layout \"m2\": Base / Liquidity / Position / Sector / Volatility.
    """

    base_usd: float
    liquidity_usd: float
    boxed_usd: float
    im_usd: float
    position_usd: float = 0.0
    sector_usd: float = 0.0
    volatility_usd: float = 0.0
    layout: str = "m1"  # "m1" | "m2"


@dataclass(frozen=True)
class ImSegment:
    key: str  # "{canonical_id}|{direction}" or OTHERS_KEY
    canonical_id: str
    direction: str  # long / short / "" for others
    label: str
    im_usd: float
    components: SegmentComponents
    selectable: bool


@dataclass
class WaterfallVizData:
    """Shared three-column waterfall payload (method-agnostic shape)."""

    gmv_usd: float | None
    im_usd: float | None
    top_segments: list[ImSegment]
    others: ImSegment | None
    fx_notes: list[str] = field(default_factory=list)
    default_selection_key: str | None = None
    method_id: str = ""
    component_layout: str = "m1"  # "m1" | "m2"
    column_ratio: tuple[int, int, int] = (2, 5, 3)
    session_prefix: str = "m1_wf"

    @property
    def selectable_segments(self) -> list[ImSegment]:
        return [s for s in self.top_segments if s.selectable]

    def segment_by_key(self, key: str | None) -> ImSegment | None:
        if not key:
            return None
        for seg in self.top_segments:
            if seg.key == key:
                return seg
        if self.others is not None and self.others.key == key:
            return self.others
        return None


def segment_key(canonical_id: str, direction: str) -> str:
    return f"{canonical_id}|{direction}"
