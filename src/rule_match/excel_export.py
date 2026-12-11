"""Excel workbook with step-1 metrics and Method_1_GS_1806 breakdown."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

import pandas as pd

from get_portfolio.models import PortfolioResult
from rule_match.combined_req import SECTION_TITLE, build_combined_req, currency_rows, name_rows
from rule_match.models import M1Result
from rule_match.method_2_citi_19.models import M2Result
from rule_match.method_3_jpm_2309.models import M3Result
from rule_match.method_4_cs_clsa.models import M4Result
from rule_match.method_5_hsb2025.models import M5Result
from rule_match.method_6_bnp2025.models import M6Result

LOT_COLS = [
    "lot_id", "input_ticker", "canonical_id", "market", "exchange", "exchange_region",
    "trading_currency", "side", "quantity", "signed_shares", "industrial",
    "parent_country", "DR_hedge_flag", "DR_pair_id", "DR_leg", "DR_ratio", "FX_perUSD", "Uncovered_3pct_flag", "M5_stress_flag", "Net_Equity", "channel", "pb_leverage_allowed", "swap_leverage_allowed", "m6_local_docs_status", "m6_pb_custody_pledge_status", "m6_is_issuer_affiliate", "m6_long_sale_restricted", "m6_is_suspended", "m6_turnover_eligibility_status", "m6_financing_treatment", "m6_override_margin_rate", "m6_int_maturity", "m6_rH", "m6_rU", "m6_free_float", "m6_is_major_index", "m6_is_fx_cash_leg", "m6_em_income",
    "requested_as_of", "used_as_of", "close", "signed_mv",
    "adv20", "adv60", "adv90", "adv20_error", "adv60_error", "adv90_error",
    "vol20", "vol60", "hv20", "hv60", "hv90", "hv20_error", "hv60_error", "hv90_error", "s_lq_days20", "s_lq_days60", "s_lq_days90", "s_ownership",
    "price_source", "vol_source", "hist_source", "status", "error",
]

UNDERLYING_COLS = [
    "canonical_id", "market", "exchange", "exchange_region", "trading_currency", "industrial",
    "parent_country", "DR_hedge_flag", "DR_pair_id", "DR_leg", "DR_ratio", "FX_perUSD", "Uncovered_3pct_flag", "M5_stress_flag", "Net_Equity", "channel", "pb_leverage_allowed", "swap_leverage_allowed", "m6_local_docs_status", "m6_pb_custody_pledge_status", "m6_is_issuer_affiliate", "m6_long_sale_restricted", "m6_is_suspended", "m6_turnover_eligibility_status", "m6_financing_treatment", "m6_override_margin_rate", "m6_int_maturity", "m6_rH", "m6_rU", "m6_free_float", "m6_is_major_index", "m6_is_fx_cash_leg", "m6_em_income",
    "lot_count", "net_signed_shares", "abs_net_shares",
    "used_as_of", "close", "signed_mv",
    "adv20", "adv60", "adv90", "adv20_error", "adv60_error", "adv90_error",
    "vol20", "vol60", "hv20", "hv60", "hv90", "hv20_error", "hv60_error", "hv90_error", "vol_price_adjust",
    "s_lq_days20", "s_lq_days60", "s_lq_days90", "s_ownership",
    "shares_outstanding", "shares_outstanding_as_of",
    "shares_outstanding_is_historical", "shares_outstanding_source",
    "mkt_cap", "mkt_cap_currency", "mkt_cap_as_of",
    "mkt_cap_is_historical", "mkt_cap_source", "mkt_cap_error",
    "price_source", "vol_source", "status", "error",
]

M1_NAME_COLS = [
    "canonical_id", "market", "market_label", "market_class", "exchange_region",
    "trading_currency", "residual_side", "net_signed_shares", "abs_net_shares",
    "used_as_of", "close", "market_value", "adv60",
    "l_days", "s_lq_days60",
    "mdr_rate", "mdr_amount",
    "lr_lt_1", "lr_lt_5", "lr_lt_10", "lr_lt_30", "lr_gt_30", "lr_ttl",
    "boxed_amount", "im", "im_pct_of_mv", "lot_id", "status", "error",
]

M1_NAME_HEADERS = {
    "l_days": "L_days",
    "s_lq_days60": "S_Lq_Days60",
    "market_value": "Market_Value",
    "mdr_rate": "MDR_rate",
    "mdr_amount": "MDR_amount",
    "lr_lt_1": "LR_<1",
    "lr_lt_5": "LR_<5",
    "lr_lt_10": "LR_<10",
    "lr_lt_30": "LR_<30",
    "lr_gt_30": "LR_>30",
    "lr_ttl": "LR_ttl",
    "boxed_amount": "Boxed_amount",
    "im": "Default_Margin_Req",
    "im_pct_of_mv": "IM_pct_of_MV",
}


def _frame(rows: list[dict[str, Any]], columns: list[str]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=columns)
    keep = [c for c in columns if c in df.columns]
    extra = [c for c in df.columns if c not in keep and c != "notes"]
    return df[keep + extra]


def _notes_frame(portfolio: PortfolioResult, m1: M1Result | None, m2: "M2Result | None" = None, m3: "M3Result | None" = None, m4: "M4Result | None" = None, m5: "M5Result | None" = None, m6: "M6Result | None" = None) -> pd.DataFrame:
    rows: list[dict[str, str]] = []
    if portfolio.cross_currency_note:
        rows.append({"scope": "portfolio", "id": "", "note": portfolio.cross_currency_note})
    for lot in portfolio.lots:
        for note in lot.notes or []:
            rows.append({"scope": "lot", "id": lot.lot_id, "note": note})
    for u in portfolio.underlyings:
        for note in u.notes or []:
            rows.append({"scope": "underlying", "id": u.canonical_id, "note": note})
        for book in portfolio.by_currency.values():
            pass
    for ccy, book in portfolio.by_currency.items():
        for note in book.notes or []:
            rows.append({"scope": "portfolio_currency", "id": ccy, "note": note})
    if m1 is not None:
        if m1.cross_currency_note:
            rows.append({"scope": "M1", "id": m1.method_id, "note": m1.cross_currency_note})
        for name in m1.names:
            for note in name.notes or []:
                rows.append({"scope": "M1_name", "id": name.canonical_id, "note": note})
            if name.error:
                rows.append({"scope": "M1_name_error", "id": name.canonical_id, "note": name.error})
        for ccy, tot in m1.by_currency.items():
            for note in tot.notes or []:
                rows.append({"scope": "M1_currency", "id": ccy, "note": note})
    if m2 is not None:
        for name in m2.names:
            for note in (name.notes or []) + (name.flags or []):
                rows.append({"scope": "M2_name", "id": name.canonical_id, "note": note})
            if name.error:
                rows.append({"scope": "M2_name_error", "id": name.canonical_id, "note": name.error})
        for ccy, tot in m2.by_currency.items():
            for note in tot.notes or []:
                rows.append({"scope": "M2_currency", "id": ccy, "note": note})
    if m3 is not None:
        if m3.cross_currency_note:
            rows.append({"scope": "M3", "id": m3.method_id, "note": m3.cross_currency_note})
        for name in m3.names:
            for note in (name.notes or []) + (name.flags or []):
                rows.append({"scope": "M3_name", "id": name.canonical_id, "note": note})
            if name.error:
                rows.append({"scope": "M3_name_error", "id": name.canonical_id, "note": name.error})
        for ccy, tot in m3.by_currency.items():
            for note in tot.notes or []:
                rows.append({"scope": "M3_currency", "id": ccy, "note": note})
    if m4 is not None:
        if m4.cross_currency_note:
            rows.append({"scope": "M4", "id": m4.method_id, "note": m4.cross_currency_note})
        if m4.reporting_im_note:
            rows.append({"scope": "M4_reporting", "id": m4.method_id, "note": m4.reporting_im_note})
        for name in m4.names:
            for note in (name.notes or []) + (name.flags or []):
                rows.append({"scope": "M4_name", "id": name.canonical_id, "note": note})
            if name.error:
                rows.append({"scope": "M4_name_error", "id": name.canonical_id, "note": name.error})
        for ccy, tot in m4.by_currency.items():
            for note in tot.notes or []:
                rows.append({"scope": "M4_currency", "id": ccy, "note": note})
        for pair in m4.pairs or []:
            for note in pair.notes or []:
                rows.append({"scope": "M4_pair", "id": pair.pair_id, "note": note})
    if m5 is not None:
        if m5.cross_currency_note:
            rows.append({"scope": "M5", "id": m5.method_id, "note": m5.cross_currency_note})
        if m5.reporting_im_note:
            rows.append({"scope": "M5_reporting", "id": m5.method_id, "note": m5.reporting_im_note})
        for name in m5.names:
            for note in (name.notes or []) + (name.flags or []):
                rows.append({"scope": "M5_name", "id": name.canonical_id, "note": note})
            if name.error:
                rows.append({"scope": "M5_name_error", "id": name.canonical_id, "note": name.error})
        for ccy, tot in m5.by_currency.items():
            for note in tot.notes or []:
                rows.append({"scope": "M5_currency", "id": ccy, "note": note})
        for row in m5.uncovered or []:
            for note in row.notes or []:
                rows.append({"scope": "M5_uncovered", "id": row.canonical_id, "note": note})
        for row in m5.fx_rows or []:
            for note in row.notes or []:
                rows.append({"scope": "M5_fx", "id": row.currency, "note": note})
    if m6 is not None:
        if m6.cross_currency_note:
            rows.append({"scope": "M6", "id": m6.method_id, "note": m6.cross_currency_note})
        if m6.reporting_im_note:
            rows.append({"scope": "M6_reporting", "id": m6.method_id, "note": m6.reporting_im_note})
        for name in m6.names:
            for note in (name.notes or []) + (name.flags or []):
                rows.append({"scope": "M6_name", "id": name.canonical_id, "note": note})
            if name.error:
                rows.append({"scope": "M6_name_error", "id": name.canonical_id, "note": name.error})
        for ccy, tot in m6.by_currency.items():
            for note in tot.notes or []:
                rows.append({"scope": "M6_currency", "id": ccy, "note": note})
        for row in m6.fx_rows or []:
            for note in row.notes or []:
                rows.append({"scope": "M6_fx", "id": row.currency, "note": note})
        for row in m6.ir_rows or []:
            for note in row.notes or []:
                rows.append({"scope": "M6_ir", "id": row.currency, "note": note})
    return pd.DataFrame(rows, columns=["scope", "id", "note"])


def _parameters_frame(portfolio: PortfolioResult, m1: M1Result | None, m2: "M2Result | None" = None, m3: "M3Result | None" = None, m4: "M4Result | None" = None, m5: "M5Result | None" = None, m6: "M6Result | None" = None) -> pd.DataFrame:
    rows = []
    for key, value in (portfolio.parameters or {}).items():
        if key == "formulas":
            for fname, ftext in (value or {}).items():
                rows.append({"section": "step1_formula", "key": fname, "value": ftext})
        else:
            rows.append({"section": "step1", "key": key, "value": value if not isinstance(value, (dict, list)) else str(value)})
    if m1 is not None:
        params = m1.parameters or {}
        for key, value in params.items():
            if key in {"markets", "schedules"}:
                rows.append({"section": "M1", "key": key, "value": str(value)})
            else:
                rows.append({"section": "M1", "key": key, "value": value if not isinstance(value, (dict, list)) else str(value)})
    if m2 is not None:
        for key, value in (m2.parameters or {}).items():
            rows.append({"section": "M2", "key": key, "value": value if not isinstance(value, (dict, list)) else str(value)})
    if m3 is not None:
        for key, value in (m3.parameters or {}).items():
            rows.append({"section": "M3", "key": key, "value": value if not isinstance(value, (dict, list)) else str(value)})
    if m4 is not None:
        for key, value in (m4.parameters or {}).items():
            rows.append({"section": "M4", "key": key, "value": value if not isinstance(value, (dict, list)) else str(value)})
    if m5 is not None:
        for key, value in (m5.parameters or {}).items():
            rows.append({"section": "M5", "key": key, "value": value if not isinstance(value, (dict, list)) else str(value)})
    if m6 is not None:
        for key, value in (m6.parameters or {}).items():
            rows.append({"section": "M6", "key": key, "value": value if not isinstance(value, (dict, list)) else str(value)})
    return pd.DataFrame(rows, columns=["section", "key", "value"])


def _m1_names_frame(m1: M1Result) -> pd.DataFrame:
    df = _frame([x.to_dict() for x in m1.names], M1_NAME_COLS)
    return df.rename(columns=M1_NAME_HEADERS)


def _m1_currency_frame(m1: M1Result) -> pd.DataFrame:
    rows = []
    for ccy, tot in m1.by_currency.items():
        rec = tot.to_dict()
        rec["trading_currency"] = ccy
        rec["notes"] = " | ".join(tot.notes or [])
        rows.append(rec)
    cols = [
        "trading_currency", "n_names", "n_ok", "n_error",
        "market_value_total", "mdr_total", "lr_ttl_total", "boxed_total", "im_total", "gmv_total", "notes",
    ]
    return _frame(rows, cols).rename(columns={"im_total": "Default_Margin_Req_total", "lr_ttl_total": "LR_ttl_total", "boxed_total": "Boxed_total", "mdr_total": "MDR_total", "market_value_total": "Market_Value_total", "gmv_total": "GMV_total"})


def _portfolio_currency_frame(portfolio: PortfolioResult) -> pd.DataFrame:
    rows = []
    for ccy, book in portfolio.by_currency.items():
        rec = book.to_dict()
        rec["notes"] = " | ".join(book.notes or [])
        rows.append(rec)
    cols = [
        "trading_currency", "n_underlyings",
        "lmv", "smv", "gmv", "nmv",
        "p_ls_weighted_mkt_cap", "p_ls_weighted_vol",
        "p_ls_weighted_vol_20", "p_ls_weighted_vol_60",
        "p_neutrality", "notes",
    ]
    df = _frame(rows, cols)
    return df.rename(columns={
        "lmv": "LMV", "smv": "SMV", "gmv": "GMV", "nmv": "NMV",
        "p_ls_weighted_mkt_cap": "P_LS_weighted_mkt_cap",
        "p_ls_weighted_vol": "P_LS_weighted_vol",
        "p_ls_weighted_vol_20": "P_LS_weighted_vol_20",
        "p_ls_weighted_vol_60": "P_LS_weighted_vol_60",
        "p_neutrality": "P_neutrality",
    })


M2_NAME_COLS = [
    "canonical_id", "market", "trading_currency", "industrial", "sector_tag",
    "residual_side", "net_signed_shares", "abs_net_shares",
    "used_as_of", "close", "signed_mv", "v_i", "residual_notional",
    "adv90", "d_i", "hv90", "mkt_cap", "mkt_cap_currency",
    "excluded_from_r", "is_small_cap",
    "base_i", "a_liq", "a_pos", "a_vol", "a_sector",
    "im", "im_pct_of_v", "flags", "status", "error",
]


def _m2_names_frame(m2: M2Result) -> pd.DataFrame:
    rows = []
    for x in m2.names:
        rec = x.to_dict()
        rec["flags"] = " | ".join(x.flags or [])
        rows.append(rec)
    return _frame(rows, M2_NAME_COLS).rename(columns={
        "v_i": "Leg_abs_MV_USD",
        "residual_notional": "residual_notional",
        "d_i": "d_i",
        "hv90": "HV90",
        "base_i": "Leg_Base_USD",
        "a_liq": "Liquidity_USD",
        "a_pos": "Position_USD",
        "a_vol": "Volatility_USD",
        "a_sector": "Sector_USD",
        "im": "Leg_IM_USD",
        "im_pct_of_v": "IM_vs_Leg_abs_MV_USD",
    })


def _m2_currency_frame(m2: M2Result) -> pd.DataFrame:
    rows = []
    for ccy, tot in m2.by_currency.items():
        rec = tot.to_dict()
        rec["trading_currency"] = ccy
        rec["notes"] = " | ".join(tot.notes or [])
        rec.pop("sector_baskets", None)
        rows.append(rec)
    cols = [
        "trading_currency", "market_group", "shock_rate", "gains_factor",
        "n_names", "n_ok", "n_error",
        "gmv", "long_notional", "short_notional",
        "m_market", "m_min", "m_conc", "m_raw_max",
        "r", "m_r", "no_usable_mkt_cap", "m_base", "base_rate",
        "sector_all_blank_flat_10", "combined_req", "combined_req_vs_gmv", "notes",
    ]
    return _frame(rows, cols)



M3_NAME_COLS = [
    "canonical_id", "issuer_key", "market", "parent_country", "trading_currency",
    "industrial", "residual_side", "net_signed_shares", "abs_net_shares",
    "used_as_of", "close", "signed_mv", "abs_e",
    "adv20", "d_i", "shares_outstanding", "o_i", "hv_used", "hv_field",
    "mkt_cap", "mkt_cap_currency", "mkt_cap_usd_bn",
    "baseline_shock", "B_i",
    "a_liq", "a_own", "a_cap", "a_vol", "a_lean", "a_issuer", "a_industry", "a_country",
    "R_i", "D_i", "K_i", "rules_i", "im", "im_pct_of_abs_e",
    "flags", "status", "error",
]


def _m3_names_frame(m3: M3Result) -> pd.DataFrame:
    rows = []
    for x in m3.names:
        rec = x.to_dict()
        rec["flags"] = " | ".join(x.flags or [])
        rows.append(rec)
    return _frame(rows, M3_NAME_COLS).rename(columns={
        "abs_e": "|E_i|",
        "d_i": "d_i",
        "o_i": "o_i_pct",
        "B_i": "B_i",
        "R_i": "R_i",
        "D_i": "D_i",
        "K_i": "K_i",
        "rules_i": "rules_i",
        "im": "IM_i",
        "im_pct_of_abs_e": "IM_vs_|E|",
    })


def _m3_currency_frame(m3: M3Result) -> pd.DataFrame:
    rows = []
    for ccy, tot in m3.by_currency.items():
        rec = tot.to_dict()
        rec["trading_currency"] = ccy
        rec["notes"] = " | ".join(tot.notes or [])
        rec.pop("stress_details", None)
        rec.pop("group_concentrations", None)
        rows.append(rec)
    cols = [
        "trading_currency", "n_names", "n_ok", "n_error",
        "gmv", "nmv", "lean_n", "vbar", "mbar_long", "mbar_short",
        "a_vol", "a_lean", "cn_concentration",
        "baseline_total", "R_rules", "F_stress", "R_equity",
        "R_FX", "R_FX_margin_ccy", "fx_status", "margin_currency",
        "combined_req", "combined_req_vs_gmv", "stress_binding", "notes",
    ]
    return _frame(rows, cols)



M4_NAME_COLS = [
    "canonical_id", "market", "parent_country", "trading_currency",
    "residual_side", "net_signed_shares", "abs_net_shares",
    "used_as_of", "close", "signed_mv", "abs_mv",
    "unhedged_qty", "unhedged_mv", "matched_qty",
    "pair_id", "pair_role", "pair_status",
    "base_rate", "a_vol", "a_liq", "a_conc", "a_bias",
    "rate_uncapped", "rate_capped", "im_unhedged", "im", "im_pct_of_abs_u",
    "adv90", "d_i", "hv90", "fx_per_usd",
    "flags", "status", "error",
]


def _m4_names_frame(m4: M4Result) -> pd.DataFrame:
    rows = []
    for x in m4.names:
        rec = x.to_dict()
        rec["flags"] = " | ".join(x.flags or [])
        rows.append(rec)
    return _frame(rows, M4_NAME_COLS).rename(columns={
        "im": "IM_unhedged_i",
        "im_pct_of_abs_u": "IM_vs_|U|",
        "hv90": "HV90",
        "fx_per_usd": "FX_perUSD",
    })


def _m4_currency_frame(m4: M4Result) -> pd.DataFrame:
    rows = []
    for ccy, tot in m4.by_currency.items():
        rec = tot.to_dict()
        rec["trading_currency"] = ccy
        rec["notes"] = " | ".join(tot.notes or [])
        rows.append(rec)
    cols = [
        "trading_currency", "n_names", "n_ok", "n_error", "n_excluded",
        "long_mv", "short_abs_mv", "gmv", "nmv", "bias_beta",
        "unhedged_im", "same_ccy_pair_im", "combined_req", "combined_req_vs_gmv",
        "fx_per_usd", "im_usd_reporting", "notes",
    ]
    return _frame(rows, cols)


def _m4_pairs_frame(m4: M4Result) -> pd.DataFrame:
    rows = []
    for p in m4.pairs or []:
        rec = p.to_dict()
        rec["notes"] = " | ".join(p.notes or [])
        rows.append(rec)
    cols = [
        "pair_id", "status", "parent_country", "pair_rate",
        "dr_canonical_id", "ord_canonical_id", "dr_currency", "ord_currency",
        "ratio", "matched_qty_dr", "matched_qty_ord",
        "matched_mv_dr_local", "matched_mv_ord_local",
        "matched_mv_dr_usd", "matched_mv_ord_usd",
        "charge_currency", "pair_charge", "notes",
    ]
    return _frame(rows, cols)



M5_NAME_COLS = [
    "canonical_id", "market", "parent_country", "country_of_risk", "base_group",
    "trading_currency", "residual_side", "net_signed_shares", "abs_net_shares",
    "used_as_of", "close", "signed_mv", "abs_mv", "covered_mv", "uncovered_mv",
    "uncovered_im", "sector", "g_i", "n_i", "d_i",
    "sector_addon", "country_addon", "vol_addon", "issuer_addon", "liq_addon",
    "k_t", "precap", "im_equity_capped", "im", "im_pct_of_abs",
    "hv90", "adv90", "lv", "fx_per_usd", "flags", "status", "error",
]


def _m5_names_frame(m5: M5Result) -> pd.DataFrame:
    rows = []
    for x in m5.names:
        rec = x.to_dict()
        rec["flags"] = " | ".join(x.flags or [])
        rows.append(rec)
    return _frame(rows, M5_NAME_COLS).rename(columns={
        "im": "IM_i",
        "im_pct_of_abs": "IM_vs_|P|",
        "hv90": "HV90",
        "adv90": "ADV90",
        "fx_per_usd": "FX_perUSD",
    })


def _m5_currency_frame(m5: M5Result) -> pd.DataFrame:
    rows = []
    for ccy, tot in m5.by_currency.items():
        rec = tot.to_dict()
        rec["trading_currency"] = ccy
        rec["notes"] = " | ".join(tot.notes or [])
        rows.append(rec)
    cols = [
        "trading_currency", "n_names", "n_ok", "n_error",
        "long_mv", "short_abs_mv", "gmv", "nmv", "covered_gmv",
        "uncovered_im", "equity_im", "combined_req", "combined_req_vs_gmv",
        "fx_per_usd", "im_usd_reporting", "notes",
    ]
    return _frame(rows, cols)


def _m5_uncovered_frame(m5: M5Result) -> pd.DataFrame:
    rows = []
    for x in m5.uncovered or []:
        rec = x.to_dict()
        rec["notes"] = " | ".join(x.notes or [])
        rows.append(rec)
    cols = ["canonical_id", "trading_currency", "reason", "carved_mv", "uncovered_im", "notes"]
    return _frame(rows, cols)


def _m5_fx_frame(m5: M5Result) -> pd.DataFrame:
    rows = []
    for x in m5.fx_rows or []:
        rec = x.to_dict()
        rec["notes"] = " | ".join(x.notes or [])
        rows.append(rec)
    cols = [
        "currency", "is_base", "lmv_local", "smv_local", "d_fx_local", "fx_per_usd",
        "x_base", "base_rate", "fx_base_im", "liq_threshold_usd", "liq_rate",
        "fx_liq_im", "fx_im_total", "status", "notes",
    ]
    return _frame(rows, cols)



def build_sheets(
    portfolio: PortfolioResult,
    m1: M1Result | None = None,
    m2: M2Result | None = None,
    m3: M3Result | None = None,
    m4: M4Result | None = None,
    m5: M5Result | None = None,
    m6: M6Result | None = None,
) -> dict[str, pd.DataFrame]:
    sheets: dict[str, pd.DataFrame] = {
        "lots": _frame(
            [x.to_dict() for x in portfolio.lots],
            LOT_COLS,
        ),
        "underlyings": _frame(
            [x.to_dict() for x in portfolio.underlyings],
            UNDERLYING_COLS,
        ),
        "portfolio_by_currency": _portfolio_currency_frame(portfolio),
        "parameters": _parameters_frame(portfolio, m1, m2, m3, m4, m5, m6),
        "notes": _notes_frame(portfolio, m1, m2, m3, m4, m5, m6),
    }
    if m1 is not None:
        sheets["M1_per_name"] = _m1_names_frame(m1)
        sheets["M1_by_currency"] = _m1_currency_frame(m1)
        sheets["M1_parameters"] = _parameters_frame(portfolio, m1, m2, m3).query("section == 'M1'").reset_index(drop=True)
        combined = build_combined_req(portfolio, m1)
        # Excel sheet names max 31 chars; SECTION_TITLE is 28.
        sheets[SECTION_TITLE] = pd.DataFrame(currency_rows(combined))
        sheets["Combined_Req_per_name"] = pd.DataFrame(name_rows(combined))
    if m2 is not None:
        sheets["M2_per_name"] = _m2_names_frame(m2)
        sheets["M2_by_currency"] = _m2_currency_frame(m2)
        sheets["M2_parameters"] = _parameters_frame(portfolio, m1, m2, m3).query("section == 'M2'").reset_index(drop=True)
        m2_req_rows = []
        for ccy, tot in m2.by_currency.items():
            m2_req_rows.append(
                {
                    "trading_currency": ccy,
                    "Combined_Req": tot.combined_req,
                    "GMV": tot.gmv,
                    "Combined_Req_vs_GMV": tot.combined_req_vs_gmv,
                    "n_names": tot.n_names,
                    "n_ok": tot.n_ok,
                }
            )
        sheets["M2_Combined_Req"] = pd.DataFrame(m2_req_rows)
    if m3 is not None:
        sheets["M3_per_name"] = _m3_names_frame(m3)
        sheets["M3_by_currency"] = _m3_currency_frame(m3)
        sheets["M3_parameters"] = _parameters_frame(portfolio, m1, m2, m3).query("section == 'M3'").reset_index(drop=True)
        m3_req_rows = []
        for ccy, tot in m3.by_currency.items():
            m3_req_rows.append(
                {
                    "trading_currency": ccy,
                    "Combined_Req": tot.combined_req,
                    "GMV": tot.gmv,
                    "Combined_Req_vs_GMV": tot.combined_req_vs_gmv,
                    "R_rules": tot.R_rules,
                    "F_stress": tot.F_stress,
                    "R_FX": tot.R_FX,
                    "fx_status": tot.fx_status,
                    "n_names": tot.n_names,
                    "n_ok": tot.n_ok,
                }
            )
        sheets["M3_Combined_Req"] = pd.DataFrame(m3_req_rows)
    if m4 is not None:
        sheets["M4_per_name"] = _m4_names_frame(m4)
        sheets["M4_by_currency"] = _m4_currency_frame(m4)
        sheets["M4_pairs"] = _m4_pairs_frame(m4)
        sheets["M4_parameters"] = _parameters_frame(portfolio, m1, m2, m3, m4, m5).query("section == 'M4'").reset_index(drop=True)
        m4_req_rows = []
        for ccy, tot in m4.by_currency.items():
            m4_req_rows.append(
                {
                    "trading_currency": ccy,
                    "Combined_Req": tot.combined_req,
                    "GMV": tot.gmv,
                    "Combined_Req_vs_GMV": tot.combined_req_vs_gmv,
                    "unhedged_im": tot.unhedged_im,
                    "same_ccy_pair_im": tot.same_ccy_pair_im,
                    "n_names": tot.n_names,
                    "n_ok": tot.n_ok,
                }
            )
        sheets["M4_Combined_Req"] = pd.DataFrame(m4_req_rows)
        sheets["M4_cross_pair_usd"] = pd.DataFrame(
            [
                {
                    "cross_currency_pair_charges_usd": m4.cross_currency_pair_charges_usd,
                    "reporting_im_usd": m4.reporting_im_usd,
                    "reporting_im_note": m4.reporting_im_note,
                }
            ]
        )
    if m5 is not None:
        sheets["M5_per_name"] = _m5_names_frame(m5)
        sheets["M5_by_currency"] = _m5_currency_frame(m5)
        sheets["M5_uncovered"] = _m5_uncovered_frame(m5)
        sheets["M5_FX"] = _m5_fx_frame(m5)
        sheets["M5_parameters"] = _parameters_frame(portfolio, m1, m2, m3, m4, m5).query("section == 'M5'").reset_index(drop=True)
        m5_req_rows = []
        for ccy, tot in m5.by_currency.items():
            m5_req_rows.append(
                {
                    "trading_currency": ccy,
                    "Combined_Req": tot.combined_req,
                    "GMV": tot.gmv,
                    "Combined_Req_vs_GMV": tot.combined_req_vs_gmv,
                    "equity_im": tot.equity_im,
                    "uncovered_im": tot.uncovered_im,
                    "n_names": tot.n_names,
                    "n_ok": tot.n_ok,
                }
            )
        sheets["M5_Combined_Req"] = pd.DataFrame(m5_req_rows)
        sheets["M5_reporting"] = pd.DataFrame(
            [
                {
                    "fx_im_base": m5.fx_im_base,
                    "reporting_im_usd": m5.reporting_im_usd,
                    "reporting_im_note": m5.reporting_im_note,
                    "base_currency": m5.base_currency,
                    "stress_enabled": m5.stress_enabled,
                    "k_t": m5.k_t,
                    "net_equity": m5.net_equity,
                }
            ]
        )
    if m6 is not None:
        sheets["M6_per_name"] = _frame([x.to_dict() for x in m6.names], [
            "canonical_id", "market", "exchange_region", "parent_country", "market_key",
            "equity_tier", "is_em", "trading_currency", "residual_side",
            "fx_per_usd", "signed_mv_local", "signed_mv_base", "v_i", "h_i", "u_i",
            "rH", "rU", "naked_floor", "m_base", "a_em", "a_liq", "a_conc", "m_a1",
            "fully_margined_im", "eligibility_status", "eligibility_reason",
            "financing_treatment", "in_a1_basket", "days_volume", "adv90", "sector",
            "status", "error",
        ])
        sheets["M6_by_currency"] = _frame([v.to_dict() for v in m6.by_currency.values()], [
            "trading_currency", "n_names", "n_ok", "n_error", "long_mv", "short_abs_mv",
            "gmv", "nmv", "a1_im", "fully_margined_im", "combined_req", "combined_req_vs_gmv",
            "fx_per_usd",
        ])
        sheets["M6_FX"] = _frame([x.to_dict() for x in m6.fx_rows], [
            "currency", "is_base", "tier", "P_c", "F_c", "C_c", "X_c", "fx_rate",
            "fx_base_im", "fx_extra_im", "fx_im_total", "status",
        ])
        sheets["M6_IR"] = _frame([x.to_dict() for x in m6.ir_rows], [
            "currency", "tier", "L_ir", "S_ir", "M_ir",
        ])
        sheets["M6_parameters"] = _parameters_frame(portfolio, m1, m2, m3, m4, m5, m6).query("section == 'M6'").reset_index(drop=True)
        sheets["M6_Combined_Req"] = pd.DataFrame(
            [
                {
                    "trading_currency": ccy,
                    "Combined_Req": tot.combined_req,
                    "GMV": tot.gmv,
                    "Combined_Req_vs_GMV": tot.combined_req_vs_gmv,
                    "a1_im": tot.a1_im,
                    "n_names": tot.n_names,
                    "n_ok": tot.n_ok,
                }
                for ccy, tot in m6.by_currency.items()
            ]
        )
        sheets["M6_reporting"] = pd.DataFrame(
            [
                {
                    "base_currency": m6.base_currency,
                    "G": m6.G,
                    "R": m6.R,
                    "M_A1": m6.M_A1,
                    "M_FX_base": m6.M_FX_base,
                    "M_FX_extra": m6.M_FX_extra,
                    "M_IR": m6.M_IR,
                    "M_fully_margined": m6.M_fully_margined,
                    "M_total": m6.M_total,
                    "conc_chosen": m6.conc_chosen,
                    "A_pos": m6.A_pos,
                    "A_ind": m6.A_ind,
                    "A_5": m6.A_5,
                    "A_conc": m6.A_conc,
                }
            ]
        )
    return sheets


def write_excel(
    path: str | Path | BytesIO,
    portfolio: PortfolioResult,
    m1: M1Result | None = None,
    m2: M2Result | None = None,
    m3: M3Result | None = None,
    m4: M4Result | None = None,
    m5: M5Result | None = None,
    m6: M6Result | None = None,
) -> Path | BytesIO:
    sheets = build_sheets(portfolio, m1, m2, m3, m4, m5, m6)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name, index=False)
    return path


def excel_bytes(
    portfolio: PortfolioResult,
    m1: M1Result | None = None,
    m2: M2Result | None = None,
    m3: M3Result | None = None,
    m4: M4Result | None = None,
    m5: M5Result | None = None,
    m6: M6Result | None = None,
) -> bytes:
    buf = BytesIO()
    write_excel(buf, portfolio, m1, m2, m3, m4, m5, m6)
    return buf.getvalue()
