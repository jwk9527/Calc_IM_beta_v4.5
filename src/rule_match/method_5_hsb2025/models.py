"""Result dataclasses for Method_5_HSB_2025. Independent of Method 1–4 models."""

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
class M5NameResult:
    canonical_id: str
    market: str
    parent_country: str | None
    country_of_risk: str | None
    base_group: str | None
    trading_currency: str
    residual_side: str | None
    net_signed_shares: float
    abs_net_shares: float
    used_as_of: date | None
    close: float | None
    signed_mv: float | None
    abs_mv: float | None  # P_i
    covered_mv: float | None  # remaining P after carve
    uncovered_mv: float | None
    uncovered_im: float | None
    sector: str | None
    g_i: float | None
    n_i: float | None  # allocated pre-stress neutral
    d_i: float | None  # allocated pre-stress directional
    sector_addon: float | None
    country_addon: float | None
    vol_addon: float | None
    issuer_addon: float | None
    liq_addon: float | None
    k_t: float | None
    precap: float | None
    im_equity_capped: float | None
    im: float | None  # equity capped + uncovered for this name (local)
    im_pct_of_abs: float | None
    hv90: float | None
    adv90: float | None
    lv: float | None
    fx_per_usd: float | None
    flags: list[str] = field(default_factory=list)
    status: str = "ok"
    error: str | None = None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if self.used_as_of is not None:
            payload["used_as_of"] = self.used_as_of.isoformat()
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M5NameResult":
        return _from_dict(cls, payload)


@dataclass
class M5UncoveredRow:
    canonical_id: str
    trading_currency: str
    reason: str
    carved_mv: float
    uncovered_im: float
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M5UncoveredRow":
        return _from_dict(cls, payload)


@dataclass
class M5FxRow:
    currency: str
    is_base: bool
    lmv_local: float | None
    smv_local: float | None
    d_fx_local: float | None
    fx_per_usd: float | None
    x_base: float | None
    base_rate: float | None
    fx_base_im: float | None
    liq_threshold_usd: float | None
    liq_rate: float | None
    fx_liq_im: float | None
    fx_im_total: float | None
    status: str = "ok"
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M5FxRow":
        return _from_dict(cls, payload)


@dataclass
class M5CurrencyTotal:
    trading_currency: str
    n_names: int
    n_ok: int
    n_error: int
    long_mv: float | None
    short_abs_mv: float | None
    gmv: float | None
    nmv: float | None
    covered_gmv: float | None
    uncovered_im: float | None
    equity_im: float | None  # capped covered equity IM (local)
    combined_req: float | None  # equity_im + uncovered_im (local sleeve)
    combined_req_vs_gmv: float | None
    fx_per_usd: float | None
    im_usd_reporting: float | None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M5CurrencyTotal":
        return _from_dict(cls, payload)


@dataclass
class M5Result:
    method_id: str
    names: list[M5NameResult]
    by_currency: dict[str, M5CurrencyTotal]
    uncovered: list[M5UncoveredRow]
    fx_rows: list[M5FxRow]
    fx_im_base: float
    mixed_currency: bool
    currencies: list[str]
    parameters: dict[str, Any]
    base_currency: str = "USD"
    stress_enabled: bool = False
    k_t: float = 1.0
    net_equity: float | None = None
    cross_currency_note: str = ""
    reporting_im_usd: float | None = None
    reporting_im_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "method_id": self.method_id,
            "names": [x.to_dict() for x in self.names],
            "by_currency": {k: v.to_dict() for k, v in self.by_currency.items()},
            "uncovered": [x.to_dict() for x in self.uncovered],
            "fx_rows": [x.to_dict() for x in self.fx_rows],
            "fx_im_base": self.fx_im_base,
            "mixed_currency": self.mixed_currency,
            "currencies": list(self.currencies),
            "parameters": self.parameters,
            "base_currency": self.base_currency,
            "stress_enabled": self.stress_enabled,
            "k_t": self.k_t,
            "net_equity": self.net_equity,
            "cross_currency_note": self.cross_currency_note,
            "reporting_im_usd": self.reporting_im_usd,
            "reporting_im_note": self.reporting_im_note,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M5Result":
        return cls(
            method_id=payload["method_id"],
            names=[M5NameResult.from_dict(x) for x in payload.get("names") or []],
            by_currency={
                k: M5CurrencyTotal.from_dict(v)
                for k, v in (payload.get("by_currency") or {}).items()
            },
            uncovered=[M5UncoveredRow.from_dict(x) for x in payload.get("uncovered") or []],
            fx_rows=[M5FxRow.from_dict(x) for x in payload.get("fx_rows") or []],
            fx_im_base=float(payload.get("fx_im_base") or 0.0),
            mixed_currency=bool(payload.get("mixed_currency")),
            currencies=list(payload.get("currencies") or []),
            parameters=dict(payload.get("parameters") or {}),
            base_currency=payload.get("base_currency") or "USD",
            stress_enabled=bool(payload.get("stress_enabled")),
            k_t=float(payload.get("k_t") if payload.get("k_t") is not None else 1.0),
            net_equity=payload.get("net_equity"),
            cross_currency_note=payload.get("cross_currency_note") or "",
            reporting_im_usd=payload.get("reporting_im_usd"),
            reporting_im_note=payload.get("reporting_im_note") or "",
        )
