"""Result dataclasses for Method_3_JPM_2309. Independent of Method 1 / Method 2 models."""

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
class M3NameResult:
    canonical_id: str
    issuer_key: str
    market: str
    parent_country: str | None
    trading_currency: str
    residual_side: str | None
    net_signed_shares: float
    abs_net_shares: float
    used_as_of: date | None
    close: float | None
    signed_mv: float | None
    abs_e: float | None
    industrial: str | None
    adv20: float | None
    d_i: float | None
    shares_outstanding: float | None
    o_i: float | None
    hv_used: float | None
    hv_field: str | None
    mkt_cap: float | None
    mkt_cap_currency: str | None
    mkt_cap_usd_bn: float | None
    baseline_shock: float | None
    B_i: float | None
    a_liq: float | None
    a_own: float | None
    a_cap: float | None
    a_vol: float | None
    a_lean: float | None
    a_issuer: float | None
    a_industry: float | None
    a_country: float | None
    R_i: float | None
    D_i: float | None
    K_i: float | None
    rules_i: float | None
    im: float | None
    im_pct_of_abs_e: float | None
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
    def from_dict(cls, payload: dict[str, Any]) -> "M3NameResult":
        return _from_dict(cls, payload)


@dataclass
class M3CurrencyTotal:
    trading_currency: str
    n_names: int
    n_ok: int
    n_error: int
    gmv: float | None
    nmv: float | None
    lean_n: float | None
    vbar: float | None
    mbar_long: float | None
    mbar_short: float | None
    a_vol: float | None
    a_lean: float | None
    cn_concentration: float | None
    baseline_total: float | None
    R_rules: float | None
    F_stress: float | None
    R_equity: float | None
    R_FX: float | None
    R_FX_margin_ccy: float | None
    fx_status: str
    margin_currency: str
    combined_req: float | None
    combined_req_vs_gmv: float | None
    stress_binding: str | None = None
    notes: list[str] = field(default_factory=list)
    stress_details: list[dict[str, Any]] = field(default_factory=list)
    group_concentrations: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M3CurrencyTotal":
        return _from_dict(cls, payload)


@dataclass
class M3Result:
    method_id: str
    names: list[M3NameResult]
    by_currency: dict[str, M3CurrencyTotal]
    mixed_currency: bool
    currencies: list[str]
    parameters: dict[str, Any]
    margin_currency: str
    cross_currency_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "method_id": self.method_id,
            "names": [x.to_dict() for x in self.names],
            "by_currency": {k: v.to_dict() for k, v in self.by_currency.items()},
            "mixed_currency": self.mixed_currency,
            "currencies": list(self.currencies),
            "parameters": self.parameters,
            "margin_currency": self.margin_currency,
            "cross_currency_note": self.cross_currency_note,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M3Result":
        return cls(
            method_id=payload["method_id"],
            names=[M3NameResult.from_dict(x) for x in payload.get("names") or []],
            by_currency={
                k: M3CurrencyTotal.from_dict(v)
                for k, v in (payload.get("by_currency") or {}).items()
            },
            mixed_currency=bool(payload.get("mixed_currency")),
            currencies=list(payload.get("currencies") or []),
            parameters=dict(payload.get("parameters") or {}),
            margin_currency=payload.get("margin_currency") or cfg_default_margin(),
            cross_currency_note=payload.get("cross_currency_note") or "",
        )


def cfg_default_margin() -> str:
    from rule_match.method_3_jpm_2309.config import MARGIN_CURRENCY_DEFAULT

    return MARGIN_CURRENCY_DEFAULT
