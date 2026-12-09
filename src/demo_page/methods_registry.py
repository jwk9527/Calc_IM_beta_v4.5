"""UI method registry. Implementations stay in their own packages."""

from __future__ import annotations

from collections.abc import Callable

from rule_match.method_1_gs_1806 import apply_method_1_gs_1806
from rule_match.method_2_citi_19 import apply_method_2_citi_19
from rule_match.method_3_jpm_2309 import apply_method_3_jpm_2309
from rule_match.method_4_cs_clsa import apply_method_4_cs_clsa
from rule_match.method_5_hsb2025 import apply_method_5_hsb2025
from rule_match.method_6_bnp2025 import apply_method_6_bnp2025

METHOD_OPTIONS = ["M1_GS_1806", "M2_CITI_19", "M3_JPM_2309", "M4_CS_CLSA", "M5_HSB_2025", "M6_BNP_2025"]

METHOD_IMPLEMENTATIONS: dict[str, Callable] = {
    "M1_GS_1806": apply_method_1_gs_1806,
    "M2_CITI_19": apply_method_2_citi_19,
    "M3_JPM_2309": apply_method_3_jpm_2309,
    "M4_CS_CLSA": apply_method_4_cs_clsa,
    "M5_HSB_2025": apply_method_5_hsb2025,
    "M6_BNP_2025": apply_method_6_bnp2025,
}


def apply_method(method_label: str, portfolio):
    fn = METHOD_IMPLEMENTATIONS.get(method_label)
    if fn is None:
        raise ValueError(f"No implementation registered for {method_label!r}.")
    return fn(portfolio)
