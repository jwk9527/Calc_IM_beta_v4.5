"""Result dataclasses for Method_6_BNP_2025. Independent of Method 1–5 models."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from typing import Any


def _from_dict(cls, payload: dict[str, Any]):
    allowed = {f.name for f in fields(cls)}
    data = {k: v for k, v in (payload or {}).items() if k in allowed}
    return cls(**data)


@dataclass
class M6NameResult:
    canonical_id: str
    market: str
    exchange_region: str | None
    parent_country: str | None
    market_key: str | None
    equity_tier: str | None
    is_em: bool
    trading_currency: str
    residual_side: str | None
    net_signed_shares: float
    abs_net_shares: float
    fx_per_usd: float | None
    signed_mv_local: float | None
    abs_mv_local: float | None
    signed_mv_base: float | None
    v_i: float | None  # abs MV in base
    h_i: float | None
    u_i: float | None
    rH: float | None
    rU: float | None
    naked_floor: float | None
    m_base: float | None
    a_em: float | None
    a_liq: float | None
    a_conc: float | None
    m_a1: float | None  # capped A1 for this name (0 if fully margined handled separately)
    fully_margined_im: float | None
    eligibility_status: str  # PASS / FAIL / UNKNOWN
    eligibility_reason: str
    financing_treatment: str
    in_a1_basket: bool
    days_volume: float | None
    adv90: float | None
    sector: str | None
    flags: list[str] = field(default_factory=list)
    status: str = "ok"
    error: str | None = None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M6NameResult":
        return _from_dict(cls, payload)


@dataclass
class M6FxRow:
    currency: str
    is_base: bool
    tier: str | None
    P_c: float
    F_c: float
    C_c: float
    X_c: float
    fx_rate: float | None
    fx_base_im: float
    fx_extra_im: float
    fx_im_total: float
    status: str = "ok"
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M6FxRow":
        return _from_dict(cls, payload)


@dataclass
class M6IrRow:
    currency: str
    tier: str | None
    L_ir: float
    S_ir: float
    M_ir: float
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M6IrRow":
        return _from_dict(cls, payload)


@dataclass
class M6CurrencyTotal:
    """Reporting sleeve. M6 primary path is base currency; local sleeves optional."""

    trading_currency: str
    n_names: int
    n_ok: int
    n_error: int
    long_mv: float | None
    short_abs_mv: float | None
    gmv: float | None
    nmv: float | None
    a1_im: float | None
    fully_margined_im: float | None
    combined_req: float | None
    combined_req_vs_gmv: float | None
    fx_per_usd: float | None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M6CurrencyTotal":
        return _from_dict(cls, payload)


@dataclass
class M6Result:
    method_id: str
    names: list[M6NameResult]
    by_currency: dict[str, M6CurrencyTotal]
    fx_rows: list[M6FxRow]
    ir_rows: list[M6IrRow]
    mixed_currency: bool
    currencies: list[str]
    parameters: dict[str, Any]
    base_currency: str = "USD"
    G: float | None = None  # A1 basket GMV in base
    R: float | None = None  # temporary Adjusted House Requirement (base+EM+liq)
    M_A1: float | None = None
    M_FX_base: float | None = None
    M_FX_extra: float | None = None
    M_IR: float | None = None
    M_fully_margined: float | None = None
    M_total: float | None = None
    conc_chosen: str | None = None  # pos / ind / top5
    A_pos: float | None = None
    A_ind: float | None = None
    A_5: float | None = None
    A_conc: float | None = None
    cross_currency_note: str = ""
    reporting_im_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "method_id": self.method_id,
            "names": [x.to_dict() for x in self.names],
            "by_currency": {k: v.to_dict() for k, v in self.by_currency.items()},
            "fx_rows": [x.to_dict() for x in self.fx_rows],
            "ir_rows": [x.to_dict() for x in self.ir_rows],
            "mixed_currency": self.mixed_currency,
            "currencies": list(self.currencies),
            "parameters": self.parameters,
            "base_currency": self.base_currency,
            "G": self.G,
            "R": self.R,
            "M_A1": self.M_A1,
            "M_FX_base": self.M_FX_base,
            "M_FX_extra": self.M_FX_extra,
            "M_IR": self.M_IR,
            "M_fully_margined": self.M_fully_margined,
            "M_total": self.M_total,
            "conc_chosen": self.conc_chosen,
            "A_pos": self.A_pos,
            "A_ind": self.A_ind,
            "A_5": self.A_5,
            "A_conc": self.A_conc,
            "cross_currency_note": self.cross_currency_note,
            "reporting_im_note": self.reporting_im_note,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "M6Result":
        return cls(
            method_id=payload["method_id"],
            names=[M6NameResult.from_dict(x) for x in payload.get("names") or []],
            by_currency={
                k: M6CurrencyTotal.from_dict(v)
                for k, v in (payload.get("by_currency") or {}).items()
            },
            fx_rows=[M6FxRow.from_dict(x) for x in payload.get("fx_rows") or []],
            ir_rows=[M6IrRow.from_dict(x) for x in payload.get("ir_rows") or []],
            mixed_currency=bool(payload.get("mixed_currency")),
            currencies=list(payload.get("currencies") or []),
            parameters=dict(payload.get("parameters") or {}),
            base_currency=payload.get("base_currency") or "USD",
            G=payload.get("G"),
            R=payload.get("R"),
            M_A1=payload.get("M_A1"),
            M_FX_base=payload.get("M_FX_base"),
            M_FX_extra=payload.get("M_FX_extra"),
            M_IR=payload.get("M_IR"),
            M_fully_margined=payload.get("M_fully_margined"),
            M_total=payload.get("M_total"),
            conc_chosen=payload.get("conc_chosen"),
            A_pos=payload.get("A_pos"),
            A_ind=payload.get("A_ind"),
            A_5=payload.get("A_5"),
            A_conc=payload.get("A_conc"),
            cross_currency_note=payload.get("cross_currency_note") or "",
            reporting_im_note=payload.get("reporting_im_note") or "",
        )
