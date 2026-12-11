"""Maintainable parameters for Method_1_GS_1806.

Liquidity-layer *formulas* come from the user-imported desensitized file
``rules/Method_1_GS_1806/M1.md``. MDR rates and Core/New market tags come from
the user's instruction for this method (every name is assumed US, HK, or A-share).

Change numbers here, not at call sites. Do not copy rates into Streamlit widgets
as the only source of truth.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path

# Repo root: src/rule_match/method_1_gs_1806/config.py → parents[3]
PROJECT_ROOT = Path(__file__).resolve().parents[3]
RULE_SPEC_PATH = PROJECT_ROOT / "rules" / "Method_1_GS_1806" / "M1.md"

METHOD_ID = "Method_1_GS_1806"
METHOD_TITLE = "Method_1_GS_1806 (MDR + Liquidity Requirement)"

# M1.md's ADV footnote ("missing days assumed 0") is intentionally not used.
# L_days reuses step-1 ADV60 (NaN days skipped, then averaged; same valid-day rule).
L_DAYS_ADV_CONVENTION = (
    "L_days = |lot signed shares| / that lot's ADV60 (recomputed per leg; do not prefer "
    "a netted S_Lq_Days60). ADV60 skips NaN days then averages in fetch. "
    "If Excel adv60 == 0, LR = 100% of that leg's |MV|. Blank/negative adv60 is an error. "
    "M1.md's 'missing days assumed 0' convention is not used."
)


@dataclass(frozen=True)
class MarketRule:
    """Per-listing-market class and residual-side MDR rates."""

    label: str
    market_class: str  # CoreMarket / NewMarket
    long_mdr: float
    short_mdr: float


# Current assumption: every name is US, HK, or A-share.
MARKET_RULES: dict[str, MarketRule] = {
    "US": MarketRule(label="USA", market_class="CoreMarket", long_mdr=0.25, short_mdr=0.20),
    "HK": MarketRule(label="HK", market_class="CoreMarket", long_mdr=0.30, short_mdr=0.30),
    "CN": MarketRule(label="A-share", market_class="NewMarket", long_mdr=0.35, short_mdr=0.35),
}


@dataclass(frozen=True)
class SqrtLayer:
    """M1 second band: rate * sqrt(max(min(L, cap)-1, 0)) * (min(cap, L)-1) / L * |MV|."""

    name: str
    rate: float
    cap_days: float


@dataclass(frozen=True)
class LinearBandLayer:
    """M1 mid / tail band: rate * (min(L, hi) - min(L, lo)) / L * |MV|; hi=None means L itself."""

    name: str
    rate: float
    lo_days: float
    hi_days: float | None


@dataclass(frozen=True)
class LiquiditySchedule:
    market_class: str
    lr_lt_1_name: str
    sqrt_layer: SqrtLayer
    mid_layer: LinearBandLayer
    tail_layer: LinearBandLayer
    total_name: str = "LR_ttl"


# Formulas copied from M1.md (New Market prose typo says "one and ten days";
# the New Market formulas use 1 and 5 — we follow the formulas).
CORE_MARKET = LiquiditySchedule(
    market_class="CoreMarket",
    lr_lt_1_name="LR_<1",
    sqrt_layer=SqrtLayer(name="LR_<10", rate=0.03, cap_days=10),
    mid_layer=LinearBandLayer(name="LR_<30", rate=0.30, lo_days=10, hi_days=30),
    tail_layer=LinearBandLayer(name="LR_>30", rate=1.00, lo_days=30, hi_days=None),
)

NEW_MARKET = LiquiditySchedule(
    market_class="NewMarket",
    lr_lt_1_name="LR_<1",
    sqrt_layer=SqrtLayer(name="LR_<5", rate=0.06, cap_days=5),
    mid_layer=LinearBandLayer(name="LR_<30", rate=0.30, lo_days=5, hi_days=30),
    tail_layer=LinearBandLayer(name="LR_>30", rate=1.00, lo_days=30, hi_days=None),
)

SCHEDULES: dict[str, LiquiditySchedule] = {
    "CoreMarket": CORE_MARKET,
    "NewMarket": NEW_MARKET,
}

IM_DEFINITION = (
    "Default_Margin_Req = MDR + LR + Boxed Pairs. "
    "MDR and LR use each pre-pairing lot's own signed shares and |MV| = |shares| × close "
    "in the listing trading currency. Boxed addon attaches to the generating leg. "
    "Rate denominators use pre-pairing original GMV of that scope."
)

NETTING_RULE = (
    "M1 reads pre-pairing portfolio.lots. Same-security long and short are separate legs "
    "for MDR and LR (no canonical_id netting first). Identical-security Boxed pairing runs "
    "first on summed side quantities; remaining quantity may then DR-pair. "
    "Each lot uses its own side for the MDR rate."
)

CURRENCY_RULE = (
    "Each lot's MDR/LR/Boxed is reported in its listing trading currency. "
    "FX_perUSD is local currency per 1 USD (USD blank → 1). "
    "USD total IM = sum over currencies of (currency IM / FX_perUSD). "
    "Missing/invalid/inconsistent non-USD FX excludes that currency from the USD total."
)


def parameters_used() -> dict:
    """Snapshot of the parameters actually applied, for the UI / Excel / tests."""
    return {
        "method_id": METHOD_ID,
        "method_title": METHOD_TITLE,
        "rule_spec": str(RULE_SPEC_PATH.name),
        "rule_spec_path": str(RULE_SPEC_PATH),
        "l_days_adv_convention": L_DAYS_ADV_CONVENTION,
        "im_definition": IM_DEFINITION,
        "netting_rule": NETTING_RULE,
        "currency_rule": CURRENCY_RULE,
        "markets": {
            code: asdict(rule) for code, rule in MARKET_RULES.items()
        },
        "schedules": {
            name: {
                "market_class": sched.market_class,
                "LR_<1": 0.0,
                sched.sqrt_layer.name: {
                    "rate": sched.sqrt_layer.rate,
                    "cap_days": sched.sqrt_layer.cap_days,
                    "form": (
                        "Abs(MV) × [rate × √max(min(L_days, cap)−1, 0) "
                        "× (min(cap, L_days)−1) / L_days]"
                    ),
                },
                sched.mid_layer.name: {
                    "rate": sched.mid_layer.rate,
                    "lo_days": sched.mid_layer.lo_days,
                    "hi_days": sched.mid_layer.hi_days,
                    "form": (
                        "Abs(MV) × [rate × (min(L_days, hi)−min(L_days, lo)) / L_days]"
                    ),
                },
                sched.tail_layer.name: {
                    "rate": sched.tail_layer.rate,
                    "lo_days": sched.tail_layer.lo_days,
                    "form": "Abs(MV) × [rate × (L_days−min(L_days, lo)) / L_days]",
                },
            }
            for name, sched in SCHEDULES.items()
        },
    }
