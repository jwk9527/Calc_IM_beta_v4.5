"""Result dataclasses for Method_4_CS_CLSA. Independent of Method 1–3 models."""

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
class M4NameResult:
    canonical_id: str
    market: str
    parent_country: str | None
    trading_currency: str
    residual_side: str | None
    net_signed_shares: float
    abs_net_shares: float
    used_as_of: date | None
    close: float | None
    signed_mv: float | None
    abs_mv: float | None
    unhedged_qty: float | None
    unhedged_mv: float | None
    matched_qty: float | None
    pair_id: str | None
    pair_role: str | None  # DR / ORD / None
    pair_status: str | None  # paired / unhedged / excluded / …
    base_rate: float | None
    a_vol: float | None
    a_liq: float | None
    a_conc: float | None
    a_bias: float | None
    rate_uncapped: float | None
    rate_capped: float | None
    im_unhedged: float | None
    im: float | None  # unhedged contribution in local ccy (pair amount is separate)
    im_pct_of_abs_u: float | None
    adv90: float | None
    d_i: float | None
    hv90: float | None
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
    def from_dict(cls, payload: dict[str, Any]) -> "M4NameResult":
        return _from_dict(cls, payload)


@dataclass
class M4PairResult:
    pair_id: str
    status: str  # same_currency / cross_currency_usd / rejected
    parent_country: str | None
    pair_rate: float | None
    dr_canonical_id: str | None
    ord_canonical_id: str | None
    dr_currency: str | None
    ord_currency: str | None
    ratio: float | None
    matched_qty_dr: float | None
    matched_qty_ord: float | None
    matched_mv_dr_local: float | None
    matched_mv_ord_local: float | None
    matched_mv_dr_usd: float | None
    matched_mv_ord_usd: float | None
    charge_currency: str | None  # local ccy or USD for cross
    pair_charge: float | None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M4PairResult":
        return _from_dict(cls, payload)


@dataclass
class M4CurrencyTotal:
    trading_currency: str
    n_names: int
    n_ok: int
    n_error: int
    n_excluded: int
    long_mv: float | None
    short_abs_mv: float | None
    gmv: float | None
    nmv: float | None
    bias_beta: float | None
    unhedged_im: float | None
    same_ccy_pair_im: float | None
    combined_req: float | None  # IM_c
    combined_req_vs_gmv: float | None
    fx_per_usd: float | None
    im_usd_reporting: float | None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M4CurrencyTotal":
        return _from_dict(cls, payload)


@dataclass
class M4Result:
    method_id: str
    names: list[M4NameResult]
    by_currency: dict[str, M4CurrencyTotal]
    pairs: list[M4PairResult]
    cross_currency_pair_charges_usd: float
    mixed_currency: bool
    currencies: list[str]
    parameters: dict[str, Any]
    cross_currency_note: str = ""
    reporting_im_usd: float | None = None
    reporting_im_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "method_id": self.method_id,
            "names": [x.to_dict() for x in self.names],
            "by_currency": {k: v.to_dict() for k, v in self.by_currency.items()},
            "pairs": [x.to_dict() for x in self.pairs],
            "cross_currency_pair_charges_usd": self.cross_currency_pair_charges_usd,
            "mixed_currency": self.mixed_currency,
            "currencies": list(self.currencies),
            "parameters": self.parameters,
            "cross_currency_note": self.cross_currency_note,
            "reporting_im_usd": self.reporting_im_usd,
            "reporting_im_note": self.reporting_im_note,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M4Result":
        return cls(
            method_id=payload["method_id"],
            names=[M4NameResult.from_dict(x) for x in payload.get("names") or []],
            by_currency={
                k: M4CurrencyTotal.from_dict(v)
                for k, v in (payload.get("by_currency") or {}).items()
            },
            pairs=[M4PairResult.from_dict(x) for x in payload.get("pairs") or []],
            cross_currency_pair_charges_usd=float(
                payload.get("cross_currency_pair_charges_usd") or 0.0
            ),
            mixed_currency=bool(payload.get("mixed_currency")),
            currencies=list(payload.get("currencies") or []),
            parameters=dict(payload.get("parameters") or {}),
            cross_currency_note=payload.get("cross_currency_note") or "",
            reporting_im_usd=payload.get("reporting_im_usd"),
            reporting_im_note=payload.get("reporting_im_note") or "",
        )
