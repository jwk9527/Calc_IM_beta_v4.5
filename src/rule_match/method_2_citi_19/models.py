"""Result dataclasses for Method_2_CITI_19. Independent of Method 1 models."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from datetime import date, datetime
from typing import Any


def _parse_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _from_dict(cls, payload: dict[str, Any]):
    allowed = {f.name for f in fields(cls)}
    data = {k: v for k, v in (payload or {}).items() if k in allowed}
    for key in ("used_as_of", "requested_as_of"):
        if key in data:
            data[key] = _parse_date(data[key])
    return cls(**data)


@dataclass
class M2NameResult:
    """One IM row per input leg (lot preferred). Monetary IM fields are in USD."""

    canonical_id: str
    market: str
    trading_currency: str
    residual_side: str | None
    net_signed_shares: float
    abs_net_shares: float
    used_as_of: date | None
    close: float | None
    signed_mv: float | None  # local-currency signed MV (step-1 echo)
    v_i: float | None  # absolute USD MV of this leg
    # Informational: V_i × (1 − base_rate). Not the add-on base (add-ons use full V_i).
    residual_notional: float | None
    industrial: str | None
    sector_tag: str | None
    adv90: float | None
    d_i: float | None
    hv90: float | None
    mkt_cap: float | None
    mkt_cap_currency: str | None
    excluded_from_r: bool
    is_small_cap: bool | None
    base_i: float | None
    a_liq: float | None
    a_pos: float | None
    a_vol: float | None
    a_sector: float | None
    im: float | None
    im_pct_of_v: float | None
    flags: list[str] = field(default_factory=list)
    status: str = "ok"
    error: str | None = None
    notes: list[str] = field(default_factory=list)
    lot_id: str | None = None  # leg identity; not added to Excel column layout

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if self.used_as_of is not None:
            payload["used_as_of"] = self.used_as_of.isoformat()
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M2NameResult":
        return _from_dict(cls, payload)


@dataclass
class M2CurrencyTotal:
    """USD amounts attributed to legs of one trading currency (not a local book)."""

    trading_currency: str
    market_group: str
    shock_rate: float
    gains_factor: float
    n_names: int
    n_ok: int
    n_error: int
    gmv: float | None  # USD GMV of this currency's usable legs
    long_notional: float | None
    short_notional: float | None
    m_market: float | None  # portfolio-level echo (same on every currency row) or None
    m_min: float | None
    m_conc: float | None
    m_raw_max: float | None
    r: float | None
    m_r: float
    no_usable_mkt_cap: bool
    m_base: float | None
    base_rate: float
    sector_all_blank_flat_10: bool
    combined_req: float | None  # sum of this currency's leg IMs (USD)
    combined_req_vs_gmv: float | None
    notes: list[str] = field(default_factory=list)
    sector_baskets: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M2CurrencyTotal":
        return _from_dict(cls, payload)


@dataclass
class M2Result:
    method_id: str
    names: list[M2NameResult]
    by_currency: dict[str, M2CurrencyTotal]
    mixed_currency: bool
    currencies: list[str]
    parameters: dict[str, Any]
    sector_all_blank_flat_10: bool = False
    cross_currency_note: str = ""
    # Unified USD portfolio packaged base and totals
    usd_gmv: float | None = None
    usd_im: float | None = None
    usd_notes: list[str] = field(default_factory=list)
    m_dm: float | None = None
    m_em: float | None = None
    m_market: float | None = None
    m_min: float | None = None
    m_conc: float | None = None
    m_raw_max: float | None = None
    r: float | None = None
    m_r: float = 1.0
    no_usable_mkt_cap: bool = False
    m_base: float | None = None
    base_rate: float = 0.0
    long_notional_dm: float | None = None
    short_notional_dm: float | None = None
    long_notional_em: float | None = None
    short_notional_em: float | None = None
    gmv_dm: float | None = None
    gmv_em: float | None = None
    sector_baskets: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "method_id": self.method_id,
            "names": [x.to_dict() for x in self.names],
            "by_currency": {k: v.to_dict() for k, v in self.by_currency.items()},
            "mixed_currency": self.mixed_currency,
            "currencies": list(self.currencies),
            "parameters": self.parameters,
            "sector_all_blank_flat_10": self.sector_all_blank_flat_10,
            "cross_currency_note": self.cross_currency_note,
            "usd_gmv": self.usd_gmv,
            "usd_im": self.usd_im,
            "usd_notes": list(self.usd_notes),
            "m_dm": self.m_dm,
            "m_em": self.m_em,
            "m_market": self.m_market,
            "m_min": self.m_min,
            "m_conc": self.m_conc,
            "m_raw_max": self.m_raw_max,
            "r": self.r,
            "m_r": self.m_r,
            "no_usable_mkt_cap": self.no_usable_mkt_cap,
            "m_base": self.m_base,
            "base_rate": self.base_rate,
            "long_notional_dm": self.long_notional_dm,
            "short_notional_dm": self.short_notional_dm,
            "long_notional_em": self.long_notional_em,
            "short_notional_em": self.short_notional_em,
            "gmv_dm": self.gmv_dm,
            "gmv_em": self.gmv_em,
            "sector_baskets": list(self.sector_baskets),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M2Result":
        return cls(
            method_id=payload["method_id"],
            names=[M2NameResult.from_dict(x) for x in payload.get("names") or []],
            by_currency={
                k: M2CurrencyTotal.from_dict(v)
                for k, v in (payload.get("by_currency") or {}).items()
            },
            mixed_currency=bool(payload.get("mixed_currency")),
            currencies=list(payload.get("currencies") or []),
            parameters=dict(payload.get("parameters") or {}),
            sector_all_blank_flat_10=bool(payload.get("sector_all_blank_flat_10")),
            cross_currency_note=payload.get("cross_currency_note") or "",
            usd_gmv=payload.get("usd_gmv"),
            usd_im=payload.get("usd_im"),
            usd_notes=list(payload.get("usd_notes") or []),
            m_dm=payload.get("m_dm"),
            m_em=payload.get("m_em"),
            m_market=payload.get("m_market"),
            m_min=payload.get("m_min"),
            m_conc=payload.get("m_conc"),
            m_raw_max=payload.get("m_raw_max"),
            r=payload.get("r"),
            m_r=float(payload.get("m_r") if payload.get("m_r") is not None else 1.0),
            no_usable_mkt_cap=bool(payload.get("no_usable_mkt_cap")),
            m_base=payload.get("m_base"),
            base_rate=float(payload.get("base_rate") or 0.0),
            long_notional_dm=payload.get("long_notional_dm"),
            short_notional_dm=payload.get("short_notional_dm"),
            long_notional_em=payload.get("long_notional_em"),
            short_notional_em=payload.get("short_notional_em"),
            gmv_dm=payload.get("gmv_dm"),
            gmv_em=payload.get("gmv_em"),
            sector_baskets=list(payload.get("sector_baskets") or []),
        )
