"""Streamlit step-2 page: apply a margin method to an existing step-1 result."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from rule_match.combined_req import (
    SECTION_TITLE,
    CombinedReqResult,
    CurrencyCombinedReq,
    build_combined_req,
)
from demo_page.methods_registry import METHOD_OPTIONS, apply_method
from demo_page.im_waterfall import render_im_waterfall
from rule_match.method_1_gs_1806.visual import build_m1_waterfall_data
from rule_match.method_2_citi_19.visual import build_m2_waterfall_data
from rule_match.excel_export import excel_bytes
from rule_match.method_1_gs_1806.config import parameters_used as m1_parameters_used
from rule_match.method_2_citi_19.config import parameters_used as m2_parameters_used
from rule_match.method_2_citi_19.engine import present_currencies
from rule_match.method_3_jpm_2309.config import parameters_used as m3_parameters_used
from rule_match.method_4_cs_clsa.config import parameters_used as m4_parameters_used
from rule_match.method_5_hsb2025.config import parameters_used as m5_parameters_used
from rule_match.method_5_hsb2025.engine import present_currencies as m5_present_currencies
from rule_match.method_6_bnp2025.config import parameters_used as m6_parameters_used
from rule_match.method_6_bnp2025.engine import present_currencies as m6_present_currencies
from rule_match.snapshot import OUTPUTS_DIR, latest_snapshot, list_snapshots, load_snapshot, save_snapshot


def _fmt_num(value, digits=4) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "—"
    return f"{value:,.{digits}f}"


def _fmt_pct(value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "—"
    return f"{value:.2%}"


def _apply_selected(method_label: str, portfolio):
    return apply_method(method_label, portfolio)


def _render_combined_req(block: CombinedReqResult) -> None:
    """Visually prominent Combined Requirement section. Title must be visible as-is."""
    st.markdown(
        f"""
<div style="
    margin-top: 0.75rem;
    padding: 1.1rem 1.2rem 0.4rem 1.2rem;
    border: 2px solid #1f4e79;
    border-radius: 8px;
    background: #f3f7fb;
">
  <div style="font-size: 1.65rem; font-weight: 750; color: #1f4e79; letter-spacing: 0.01em;">
    {SECTION_TITLE}
  </div>
  <div style="font-size: 0.95rem; color: #334; margin: 0.35rem 0 0.2rem 0;">
    No FX conversion. Combined_Req is the sum of per-name Default_Margin_Req (IM / DMR)
    in one listing trading currency, compared with that currency’s cumulative market value
    and with each name’s signed_mv.
  </div>
</div>
""",
        unsafe_allow_html=True,
    )
    st.caption(block.note)

    if not block.by_currency:
        st.warning("No Combined Requirement to show.")
        return

    for book in block.by_currency:
        _render_currency_combined(book)


def _render_currency_combined(book: CurrencyCombinedReq) -> None:
    st.markdown(f"#### {book.trading_currency}")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Combined_Req", _fmt_num(book.combined_req, 4))
    c2.metric("GMV  Σ|signed_mv|", _fmt_num(book.gmv, 4))
    c3.metric("Combined_Req / GMV", _fmt_pct(book.combined_req_vs_gmv))
    c4.metric("NMV  Σ signed_mv", _fmt_num(book.nmv, 4))
    c5.metric("Combined_Req / NMV", _fmt_pct(book.combined_req_vs_nmv))
    for note in book.notes:
        st.caption(note)

    name_rows = []
    for name in book.names:
        name_rows.append(
            {
                "canonical_id": name.canonical_id,
                "residual_side": name.residual_side,
                "signed_mv": name.signed_mv,
                "Default_Margin_Req": name.default_margin_req,
                "IM / |signed_mv|": name.im_vs_abs_signed_mv,
                "status": name.status,
                "error": name.error,
            }
        )
    st.markdown(f"**Names in {book.trading_currency}** — IM vs that name’s signed_mv")
    st.caption("Percentage = Default_Margin_Req / |signed_mv| (shorts stay non-negative). signed_mv keeps its sign.")
    st.dataframe(
        pd.DataFrame(name_rows),
        width="stretch",
        hide_index=True,
        column_config={
            "signed_mv": st.column_config.NumberColumn("signed_mv", format="%.4f"),
            "Default_Margin_Req": st.column_config.NumberColumn("Default_Margin_Req (IM / DMR)", format="%.4f"),
            "IM / |signed_mv|": st.column_config.NumberColumn("IM / |signed_mv|", format="%.2%"),
        },
    )


def _load_step1_from_session_or_prompt():
    """Return (portfolio, source_label). Never fetches market data."""
    result = st.session_state.get("last_result")
    if result is not None:
        snap = st.session_state.get("last_snapshot_dir")
        asof = result.requested_as_of.isoformat()
        label = f"In-session step-1 result (requested as-of {asof}"
        if snap:
            label += f"; snapshot `{snap}`"
        label += "). Rule applied in memory — no market-data refetch."
        return result, label

    st.warning(
        "No step-1 result is in this session yet. "
        "Open the **Portfolio** page, click **Fetch and compute**, then come back here. "
        "This page does not re-fetch market data just to apply a rule."
    )
    runs = list_snapshots()
    if not runs:
        st.info(f"No saved snapshots were found under `{OUTPUTS_DIR}`.")
        return None, None

    latest = latest_snapshot()
    options = [str(p) for p in runs]
    default_ix = 0 if latest is None else options.index(str(latest))
    st.markdown("Or load a previously saved snapshot (step-1 JSON only; the rule is re-applied in memory):")
    chosen = st.selectbox("Saved snapshot", options, index=default_ix)
    if st.button("Load snapshot", type="primary"):
        portfolio, _saved_m1 = load_snapshot(chosen)
        st.session_state["last_result"] = portfolio
        st.session_state["last_snapshot_dir"] = chosen
        # Drop a stale in-session M1 so the chosen method is applied fresh from step-1.
        st.session_state.pop("last_m1", None)
        st.session_state["last_m1_method"] = None
        st.session_state.pop("last_method_result", None)
        st.session_state["last_method_label"] = None
        st.rerun()
    return None, None


def render_methods() -> None:
    st.title("Methods")
    st.caption(
        "Step 2 · apply a margin method to the step-1 book already fetched (or to a saved snapshot). "
        "Market data is not fetched on this page."
    )

    method = st.selectbox(
        "Method",
        METHOD_OPTIONS,
        index=0,
        help="Choose one method to inspect in detail. Open the Compare page to see Combined_Req for every method.",
    )

    portfolio, source_label = _load_step1_from_session_or_prompt()
    if portfolio is None:
        return

    st.info(source_label)

    cached_method = st.session_state.get("last_method_label")
    result = st.session_state.get("last_method_result")
    if result is None or cached_method != method:
        result = _apply_selected(method, portfolio)
        st.session_state["last_method_result"] = result
        st.session_state["last_method_label"] = method
        if method == "M1_GS_1806":
            st.session_state["last_m1"] = result
            st.session_state["last_m1_method"] = method

    if method == "M1_GS_1806":
        _render_m1(portfolio, result)
        return
    if method == "M2_CITI_19":
        _render_m2(portfolio, result)
        return
    if method == "M3_JPM_2309":
        _render_m3(portfolio, result)
        return
    if method == "M4_CS_CLSA":
        _render_m4(portfolio, result)
        return
    if method == "M5_HSB_2025":
        _render_m5(portfolio, result)
        return
    if method == "M6_BNP_2025":
        _render_m6(portfolio, result)
        return
    st.error(f"{method} is listed but not implemented yet.")
    return



def _render_m1(portfolio, m1) -> None:
    st.subheader("M1_GS_1806 results")
    st.caption(
        "Per-name IM = Default_Margin_Req = MDR × Market_Value + LiquidityReq. "
        "Market_Value is |net shares| × used-as-of unadjusted close in the listing currency. "
        "Lots of the same name are netted first; the MDR rate follows the residual side. "
        "L_days uses step-1 ADV60 and equals S_Lq_Days60. No FX conversion."
    )

    asof = portfolio.requested_as_of.isoformat()
    xlsx = excel_bytes(portfolio, m1)
    st.download_button(
        "Download Excel (step-1 metrics + M1 breakdown + Combined_Req)",
        data=xlsx,
        file_name=f"IM_output_asof_{asof}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
    if st.button("Save snapshot with this M1 run"):
        run_dir = save_snapshot(portfolio, m1)
        st.session_state["last_snapshot_dir"] = str(run_dir)
        st.success(f"Snapshot written to `{run_dir}`.")

    name_cols = [
        "canonical_id", "lot_id", "market_label", "market_class", "trading_currency",
        "residual_side", "abs_net_shares", "used_as_of", "close", "market_value",
        "adv60", "l_days", "s_lq_days60", "mdr_rate", "mdr_amount",
        "lr_lt_1", "lr_lt_5", "lr_lt_10", "lr_lt_30", "lr_gt_30", "lr_ttl",
        "boxed_amount", "im", "im_pct_of_mv", "status", "error",
    ]
    names = pd.DataFrame([x.to_dict() for x in m1.names])
    if not names.empty:
        rename = {
            "l_days": "L_days", "s_lq_days60": "S_Lq_Days60",
            "market_value": "Market_Value", "mdr_rate": "MDR_rate",
            "mdr_amount": "MDR_amount",
            "lr_lt_1": "LR_<1", "lr_lt_5": "LR_<5", "lr_lt_10": "LR_<10",
            "lr_lt_30": "LR_<30", "lr_gt_30": "LR_>30", "lr_ttl": "LR_ttl",
            "boxed_amount": "Boxed", "im": "Default_Margin_Req", "im_pct_of_mv": "IM_pct_of_MV",
        }
        st.dataframe(
            names[[c for c in name_cols if c in names.columns]].rename(columns=rename),
            width="stretch",
            hide_index=True,
        )

    st.subheader("M1 IM totals by trading currency")
    st.caption(m1.cross_currency_note)
    if getattr(m1, "usd_im_total", None) is not None:
        st.caption(f"USD total IM (Σ IM_c / FX_perUSD): {m1.usd_im_total:,.4f}")
    ccy_rows = []
    for ccy, tot in m1.by_currency.items():
        ccy_rows.append(
            {
                "trading_currency": ccy,
                "n_names": tot.n_names,
                "n_ok": tot.n_ok,
                "n_error": tot.n_error,
                "Market_Value_total": tot.market_value_total,
                "MDR_total": tot.mdr_total,
                "LR_ttl_total": tot.lr_ttl_total,
                "Boxed_total": getattr(tot, "boxed_total", None),
                "Default_Margin_Req": tot.im_total,
                "notes": " | ".join(tot.notes or []),
            }
        )
    if ccy_rows:
        st.dataframe(pd.DataFrame(ccy_rows), width="stretch", hide_index=True)

    try:
        wf = build_m1_waterfall_data(m1, portfolio)
        render_im_waterfall(wf)
    except Exception as exc:  # visualization must not break the M1 page
        st.warning(f"USD IM waterfall unavailable: {exc}")

    err_names = [x for x in m1.names if x.status == "error"]
    if err_names:
        st.warning("Some names have no IM (for example missing ADV60). See the error column.")
        st.table(pd.DataFrame([{"canonical_id": x.canonical_id, "error": x.error} for x in err_names]))

    # Directly below the currency IM totals, as requested.
    combined = build_combined_req(portfolio, m1)
    _render_combined_req(combined)

    with st.expander("M1_GS_1806 parameters used", expanded=False):
        params = m1_parameters_used()
        st.markdown(
            f"""
- **Method:** {params['method_title']} (dropdown label: M1_GS_1806)
- **Rule file:** `{params['rule_spec']}`
- **IM:** {params['im_definition']}
- **L_days:** {params['l_days_adv_convention']}
- **Netting:** {params['netting_rule']}
- **Currency:** {params['currency_rule']}
- **USA:** CoreMarket, long MDR 25%, short MDR 20%
- **HK:** CoreMarket, long MDR 30%, short MDR 30%
- **A-share:** NewMarket, long MDR 35%, short MDR 35%
"""
        )
        st.caption("Edit rates and layer coefficients in src/rule_match/method_1_gs_1806/config.py.")
        st.json({"markets": params["markets"], "schedules": params["schedules"]})

    m1_notes = []
    for row in m1.names:
        m1_notes.extend(row.notes or [])
    for tot in m1.by_currency.values():
        m1_notes.extend(tot.notes or [])
    if m1_notes:
        with st.expander("M1 notes"):
            for note in dict.fromkeys(m1_notes):
                st.write(f"- {note}")


def _render_m2(portfolio, m2) -> None:
    """Unified USD packaged-base and add-on composition for Method 2."""
    st.subheader("M2_CITI_19 results")
    st.caption(
        "Unified USD portfolio: Base + Liquidity + Position Concentration + "
        "Sector Concentration + Volatility. Same-security long/short legs are not "
        "netted. Prefer lots when present. USD = local / FX_perUSD. "
        "Per-currency tables below show USD amounts attributed to that currency's legs."
    )

    asof = portfolio.requested_as_of.isoformat()
    xlsx = excel_bytes(portfolio, m2=m2)
    st.download_button(
        "Download Excel (step-1 metrics + M2 breakdown + Combined_Req)",
        data=xlsx,
        file_name=f"IM_output_M2_asof_{asof}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
    if st.button("Save snapshot with this M2 run"):
        run_dir = save_snapshot(portfolio, m2=m2)
        st.session_state["last_snapshot_dir"] = str(run_dir)
        st.success(f"Snapshot written to `{run_dir}`.")

    st.markdown("### Portfolio (USD)")
    g1, g2, g3, g4 = st.columns(4)
    g1.metric("USD Combined_Req", _fmt_num(m2.usd_im, 4))
    g2.metric("USD GMV", _fmt_num(m2.usd_gmv, 4))
    vs = (m2.usd_im / m2.usd_gmv) if (m2.usd_im is not None and m2.usd_gmv and m2.usd_gmv > 0) else None
    g3.metric("Combined_Req / GMV", _fmt_pct(vs))
    g4.metric("base_rate", _fmt_pct(m2.base_rate))
    if m2.cross_currency_note:
        st.caption(m2.cross_currency_note)

    st.markdown("**Packaged base sources (unified USD)**")
    binding = m2.m_raw_max
    def _mark(value, label):
        if value is None or binding is None:
            return label
        return f"{label}  ← max" if abs(value - binding) <= 1e-9 else label
    src_rows = [
        {
            "item": _mark(m2.m_market, "M_market = M_DM + M_EM"),
            "amount": m2.m_market,
            "note": (
                f"DM shock {0.25:.0%}/gains {0.50:.0%}: "
                f"B={_fmt_num(m2.long_notional_dm, 4)}, S={_fmt_num(m2.short_notional_dm, 4)}, "
                f"M_DM={_fmt_num(m2.m_dm, 4)}; "
                f"EM shock {0.3125:.2%}/gains {0.25:.0%}: "
                f"B={_fmt_num(m2.long_notional_em, 4)}, S={_fmt_num(m2.short_notional_em, 4)}, "
                f"M_EM={_fmt_num(m2.m_em, 4)}"
            ),
        },
        {
            "item": _mark(m2.m_min, "M_min (minimum margin)"),
            "amount": m2.m_min,
            "note": (
                f"0.125×G_DM + 0.188×G_EM; "
                f"G_DM={_fmt_num(m2.gmv_dm, 4)}, G_EM={_fmt_num(m2.gmv_em, 4)}"
            ),
        },
        {
            "item": _mark(m2.m_conc, "M_conc (concentration shock)"),
            "amount": m2.m_conc,
            "note": "0.50 × max security-level absolute USD notional (sum of leg |MV|)",
        },
        {
            "item": "max(M_market, M_min, M_conc)",
            "amount": m2.m_raw_max,
            "note": "",
        },
        {
            "item": "m(r) × that max = M_base",
            "amount": m2.m_base,
            "note": (
                f"r={_fmt_pct(m2.r)}, m(r)={m2.m_r:g}×"
                + ("; no usable mkt_cap, m(r)=1.0×" if m2.no_usable_mkt_cap else "")
            ),
        },
        {
            "item": "base_rate = M_base / G_USD",
            "amount": m2.base_rate,
            "note": "each leg Base (Leg Base USD) = base_rate × Leg |MV| USD",
        },
    ]
    st.dataframe(
        pd.DataFrame(src_rows),
        width="stretch",
        hide_index=True,
        column_config={
            "amount": st.column_config.NumberColumn("amount", format="%.6f"),
        },
    )
    for note in m2.usd_notes or []:
        st.caption(note)
    if m2.sector_baskets:
        st.markdown("**Sector baskets (unified USD)** — allocated to legs pro-rata by |MV| USD")
        st.dataframe(pd.DataFrame(m2.sector_baskets), width="stretch", hide_index=True)

    try:
        wf = build_m2_waterfall_data(m2)
        render_im_waterfall(wf)
    except Exception as exc:  # visualization must not break the M2 page
        st.warning(f"USD IM waterfall unavailable: {exc}")

    currencies = present_currencies(m2.currencies or list(m2.by_currency))
    for ccy in currencies:
        tot = m2.by_currency[ccy]
        st.markdown(f"### {ccy} (USD attributed)")
        g1, g2, g3, g4 = st.columns(4)
        g1.metric("Combined_Req (USD)", _fmt_num(tot.combined_req, 4))
        g2.metric("GMV (USD)", _fmt_num(tot.gmv, 4))
        g3.metric("Combined_Req / GMV", _fmt_pct(tot.combined_req_vs_gmv))
        g4.metric("base_rate (portfolio)", _fmt_pct(tot.base_rate))
        for note in tot.notes:
            st.caption(note)

        book_names = [n for n in m2.names if n.trading_currency == ccy]
        name_rows = []
        for n in book_names:
            name_rows.append(
                {
                    "canonical_id": n.canonical_id,
                    "lot_id": getattr(n, "lot_id", None),
                    "industrial": n.industrial,
                    "sector_tag": n.sector_tag,
                    "residual_side": n.residual_side,
                    "Leg |MV| USD": n.v_i,
                    "residual_notional": n.residual_notional,
                    "d_i": n.d_i,
                    "HV90": n.hv90,
                    "Leg Base USD": n.base_i,
                    "Liquidity USD": n.a_liq,
                    "Position USD": n.a_pos,
                    "Volatility USD": n.a_vol,
                    "Sector USD": n.a_sector,
                    "Leg IM USD": n.im,
                    "IM / Leg |MV| USD": n.im_pct_of_v,
                    "flags": " | ".join(n.flags or []),
                    "status": n.status,
                    "error": n.error,
                }
            )
        st.markdown(f"**Legs in {ccy}** — add-ons on full Leg |MV| USD; Leg IM USD = Leg Base USD + add-ons")
        st.dataframe(
            pd.DataFrame(name_rows),
            width="stretch",
            hide_index=True,
            column_config={
                "Leg |MV| USD": st.column_config.NumberColumn("Leg |MV| USD", format="%.4f"),
                "residual_notional": st.column_config.NumberColumn(
                    "Leg |MV| USD × (1 − base_rate) (info only, not the add-on base)", format="%.4f"
                ),
                "d_i": st.column_config.NumberColumn("d_i (ADV90 days)", format="%.4f"),
                "HV90": st.column_config.NumberColumn("HV90", format="%.4f"),
                "Leg Base USD": st.column_config.NumberColumn("Leg Base USD", format="%.4f"),
                "Liquidity USD": st.column_config.NumberColumn("Liquidity USD", format="%.4f"),
                "Position USD": st.column_config.NumberColumn("Position USD", format="%.4f"),
                "Volatility USD": st.column_config.NumberColumn("Volatility USD", format="%.4f"),
                "Sector USD": st.column_config.NumberColumn("Sector USD (allocated)", format="%.4f"),
                "Leg IM USD": st.column_config.NumberColumn("Leg IM USD", format="%.4f"),
                "IM / Leg |MV| USD": st.column_config.NumberColumn("IM / Leg |MV| USD", format="%.2%"),
            },
        )
        ok_sum = sum((n.im or 0.0) for n in book_names if n.status == "ok" and n.im is not None)
        if tot.combined_req is not None and abs(ok_sum - tot.combined_req) > 1e-6:
            st.error(
                f"{ccy}: name IM sum {_fmt_num(ok_sum)} does not equal Combined_Req {_fmt_num(tot.combined_req)}."
            )
        else:
            st.caption(f"{ccy} Combined_Req equals the sum of leg IMs ({_fmt_num(ok_sum, 4)}).")

    err_names = [x for x in m2.names if x.status == "error"]
    if err_names:
        st.warning("Some legs have no IM (for example missing FX or signed_mv). See the error column.")
        st.table(pd.DataFrame([{"canonical_id": x.canonical_id, "error": x.error} for x in err_names]))

    with st.expander("M2_CITI_19 parameters used", expanded=False):
        params = m2_parameters_used()
        st.markdown(
            f"""
- **Method:** {params['method_title']} (dropdown label: M2_CITI_19)
- **Rule file:** `{params['rule_spec']}`
- **Netting:** {params['netting_rule']}
- **Add-ons:** {params['addon_notional_rule']}
- **Industry:** {params['industrial_rule']}
- **Currency:** {params['currency_rule']}
"""
        )
        st.caption("Edit rates in src/rule_match/method_2_citi_19/config.py.")
        st.json({k: params[k] for k in params if k not in {"currency_rule", "netting_rule", "addon_notional_rule", "industrial_rule"}})

    m2_notes = []
    for row in m2.names:
        m2_notes.extend(row.notes or [])
        m2_notes.extend(row.flags or [])
    for tot in m2.by_currency.values():
        m2_notes.extend(tot.notes or [])
    m2_notes.extend(m2.usd_notes or [])
    if m2_notes:
        with st.expander("M2 notes and flags"):
            for note in dict.fromkeys(m2_notes):
                st.write(f"- {note}")




def _render_m3(portfolio, m3) -> None:
    """Detailed baseline / add-on / cap / stress / FX composition for Method 3."""
    st.subheader("M3_JPM_2309 results")
    st.caption(
        "Linear cash-equity book: baseline B_i = b_i × |E_i|, additive factor grids, "
        "per-name cap K_i = |E_i|, stress fallbacks, portfolio stress floor, then FX. "
        "ADV20 + HV90 (configurable). Country concentration only for CN. "
        "No invented FX rates — foreign-sleeve FX is flagged until configured."
    )

    asof = portfolio.requested_as_of.isoformat()
    xlsx = excel_bytes(portfolio, m3=m3)
    st.download_button(
        "Download Excel (step-1 metrics + M3 breakdown + Combined_Req)",
        data=xlsx,
        file_name=f"IM_output_M3_asof_{asof}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
    if st.button("Save snapshot with this M3 run"):
        run_dir = save_snapshot(portfolio, m3=m3)
        st.session_state["last_snapshot_dir"] = str(run_dir)
        st.success(f"Snapshot written to `{run_dir}`.")

    currencies = present_currencies(m3.currencies or list(m3.by_currency))
    for ccy in currencies:
        tot = m3.by_currency[ccy]
        st.markdown(f"### {ccy}")
        g1, g2, g3, g4 = st.columns(4)
        g1.metric("Combined_Req", _fmt_num(tot.combined_req, 4))
        g2.metric("GMV", _fmt_num(tot.gmv, 4))
        g3.metric("Combined_Req / GMV", _fmt_pct(tot.combined_req_vs_gmv))
        g4.metric("FX status", tot.fx_status or "—")

        st.markdown("**Sleeve build-up**")
        build_rows = [
            {"item": "Baseline Σ B_i", "amount": tot.baseline_total, "note": "parent-country shock × |E_i|"},
            {"item": "R_rules (capped)", "amount": tot.R_rules, "note": "Σ min(K_i, max(R_i, D_i))"},
            {"item": "F_stress", "amount": tot.F_stress, "note": tot.stress_binding or ""},
            {"item": "R_equity = max(R_rules, F_stress)", "amount": tot.R_equity, "note": ""},
            {"item": "R_FX (local)", "amount": tot.R_FX, "note": f"status={tot.fx_status}; margin={tot.margin_currency}"},
            {"item": "R_FX (margin-ccy equiv.)", "amount": tot.R_FX_margin_ccy, "note": "f × X × |NMV| when rate configured"},
            {"item": "Combined_Req", "amount": tot.combined_req, "note": "R_equity + R_FX (local add-on; margin equiv. only if rate set)"},
            {"item": "lean n (%)", "amount": tot.lean_n, "note": "100 × |N| / G"},
            {"item": "vbar (%)", "amount": tot.vbar, "note": "gross-weighted HV × 100"},
            {"item": "Mbar long (USD bn)", "amount": tot.mbar_long, "note": ""},
            {"item": "Mbar short (USD bn)", "amount": tot.mbar_short, "note": ""},
            {"item": "a_vol / a_lean", "amount": None, "note": f"a_vol={tot.a_vol}, a_lean={tot.a_lean}"},
            {"item": "CN concentration (%)", "amount": tot.cn_concentration, "note": "only CN charged"},
        ]
        st.dataframe(
            pd.DataFrame(build_rows),
            width="stretch",
            hide_index=True,
            column_config={"amount": st.column_config.NumberColumn("amount", format="%.6f")},
        )
        for note in tot.notes:
            st.caption(note)
        if tot.group_concentrations:
            st.markdown("**Concentration groups**")
            st.dataframe(pd.DataFrame(tot.group_concentrations), width="stretch", hide_index=True)

        book_names = [n for n in m3.names if n.trading_currency == ccy]
        name_rows = []
        for n in book_names:
            name_rows.append(
                {
                    "canonical_id": n.canonical_id,
                    "issuer_key": n.issuer_key,
                    "parent_country": n.parent_country,
                    "industrial": n.industrial,
                    "side": n.residual_side,
                    "|E_i|": n.abs_e,
                    "d_i": n.d_i,
                    "o_i_%": n.o_i,
                    "HV": n.hv_used,
                    "shock": n.baseline_shock,
                    "B_i": n.B_i,
                    "a_liq": n.a_liq,
                    "a_own": n.a_own,
                    "a_cap": n.a_cap,
                    "a_vol": n.a_vol,
                    "a_lean": n.a_lean,
                    "a_issuer": n.a_issuer,
                    "a_industry": n.a_industry,
                    "a_country": n.a_country,
                    "R_i": n.R_i,
                    "D_i": n.D_i,
                    "K_i": n.K_i,
                    "rules_i": n.rules_i,
                    "IM_i": n.im,
                    "IM/|E|": n.im_pct_of_abs_e,
                    "flags": " | ".join(n.flags or []),
                    "status": n.status,
                    "error": n.error,
                }
            )
        st.markdown(f"**Names in {ccy}**")
        st.dataframe(
            pd.DataFrame(name_rows),
            width="stretch",
            hide_index=True,
            column_config={
                "|E_i|": st.column_config.NumberColumn("|E_i|", format="%.4f"),
                "d_i": st.column_config.NumberColumn("d_i", format="%.4f"),
                "o_i_%": st.column_config.NumberColumn("o_i %", format="%.4f"),
                "HV": st.column_config.NumberColumn("HV", format="%.4f"),
                "B_i": st.column_config.NumberColumn("B_i", format="%.4f"),
                "R_i": st.column_config.NumberColumn("R_i", format="%.4f"),
                "D_i": st.column_config.NumberColumn("D_i", format="%.4f"),
                "K_i": st.column_config.NumberColumn("K_i", format="%.4f"),
                "rules_i": st.column_config.NumberColumn("rules_i", format="%.4f"),
                "IM_i": st.column_config.NumberColumn("IM_i", format="%.4f"),
                "IM/|E|": st.column_config.NumberColumn("IM/|E|", format="%.2%"),
            },
        )

    err_names = [x for x in m3.names if x.status == "error"]
    if err_names:
        st.warning("Some names have no IM. See the error column.")
        st.table(pd.DataFrame([{"canonical_id": x.canonical_id, "error": x.error} for x in err_names]))

    with st.expander("M3_JPM_2309 parameters used", expanded=False):
        params = m3_parameters_used()
        st.markdown(
            f"""
- **Method:** {params['method_title']} (dropdown label: M3_JPM_2309)
- **Rule file:** `{params['rule_spec']}`
- **Linear book:** {params['linear_book_rule']}
- **Issuer key:** {params['issuer_key_rule']}
- **Currency / FX:** {params['currency_rule']}
"""
        )
        st.caption("Edit grids and FX_RATES_TO_MARGIN in src/rule_match/method_3_jpm_2309/config.py.")
        st.json({k: params[k] for k in params if k not in {"currency_rule", "linear_book_rule", "issuer_key_rule"}})

    m3_notes = []
    for row in m3.names:
        m3_notes.extend(row.notes or [])
        m3_notes.extend(row.flags or [])
    for tot in m3.by_currency.values():
        m3_notes.extend(tot.notes or [])
    if m3_notes:
        with st.expander("M3 notes and flags"):
            for note in dict.fromkeys(m3_notes):
                st.write(f"- {note}")


def _render_m4(portfolio, m4) -> None:
    """Detailed unhedged / pair / add-on composition for Method 4."""
    st.subheader("M4_CS_CLSA results")
    st.caption(
        "Per trading-currency sleeve: unhedged base by parent_country "
        "(HK/US/GB/CA 15%, CN 22.5%), then volatility / liquidity / concentration / "
        "market-bias add-ons on unhedged residual quantities only; per-line rate capped at 100%. "
        "Manual DR hedge via DR_hedge_flag, DR_pair_id, DR_leg, DR_ratio. "
        "Same-currency pair charge enters IM_c; a cross-currency pair charge is kept in USD "
        "when both legs have FX_perUSD. No standalone FX add-on."
    )

    asof = portfolio.requested_as_of.isoformat()
    xlsx = excel_bytes(portfolio, m4=m4)
    st.download_button(
        "Download Excel (step-1 metrics + M4 breakdown + Combined_Req)",
        data=xlsx,
        file_name=f"IM_output_M4_asof_{asof}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
    if st.button("Save snapshot with this M4 run"):
        run_dir = save_snapshot(portfolio, m4=m4)
        st.session_state["last_snapshot_dir"] = str(run_dir)
        st.success(f"Snapshot written to `{run_dir}`.")

    if m4.cross_currency_pair_charges_usd:
        st.metric(
            "Cross-currency DR pair charges (USD)",
            _fmt_num(m4.cross_currency_pair_charges_usd, 4),
        )
    if m4.reporting_im_usd is not None:
        st.metric("Reporting IM (USD, optional)", _fmt_num(m4.reporting_im_usd, 4))
        if m4.reporting_im_note:
            st.caption(m4.reporting_im_note)
    if m4.cross_currency_note:
        st.caption(m4.cross_currency_note)

    currencies = present_currencies(m4.currencies or list(m4.by_currency))
    for ccy in currencies:
        tot = m4.by_currency[ccy]
        st.markdown(f"### {ccy}")
        g1, g2, g3, g4 = st.columns(4)
        g1.metric("Combined_Req (IM_c)", _fmt_num(tot.combined_req, 4))
        g2.metric("GMV", _fmt_num(tot.gmv, 4))
        g3.metric("Combined_Req / GMV", _fmt_pct(tot.combined_req_vs_gmv))
        g4.metric("Bias β", _fmt_pct(tot.bias_beta))

        st.markdown("**Sleeve build-up**")
        build_rows = [
            {"item": "Long MV", "amount": tot.long_mv, "note": "all lines before pairing"},
            {"item": "Short |MV|", "amount": tot.short_abs_mv, "note": "all lines before pairing"},
            {"item": "Unhedged IM", "amount": tot.unhedged_im, "note": "Σ |U_i| × capped rate"},
            {"item": "Same-currency pair IM", "amount": tot.same_ccy_pair_im, "note": "enters IM_c"},
            {"item": "Combined_Req = IM_c", "amount": tot.combined_req, "note": "unhedged + same-currency pairs"},
            {"item": "FX_perUSD", "amount": tot.fx_per_usd, "note": "local currency per 1 USD"},
            {"item": "IM in USD (reporting)", "amount": tot.im_usd_reporting, "note": "IM_c / FX_perUSD when rate present"},
        ]
        st.dataframe(
            pd.DataFrame(build_rows),
            width="stretch",
            hide_index=True,
            column_config={"amount": st.column_config.NumberColumn("amount", format="%.6f")},
        )
        for note in tot.notes:
            st.caption(note)

        same_pairs = [
            p for p in (m4.pairs or [])
            if p.status == "same_currency" and ccy in {p.dr_currency, p.ord_currency, p.charge_currency}
        ]
        if same_pairs:
            st.markdown(f"**Same-currency DR pairs in {ccy}**")
            st.dataframe(pd.DataFrame([p.to_dict() for p in same_pairs]), width="stretch", hide_index=True)

        book_names = [n for n in m4.names if n.trading_currency == ccy]
        name_rows = []
        for n in book_names:
            name_rows.append(
                {
                    "canonical_id": n.canonical_id,
                    "parent_country": n.parent_country,
                    "side": n.residual_side,
                    "|M|": n.abs_mv,
                    "unhedged_qty": n.unhedged_qty,
                    "|U|": None if n.unhedged_mv is None else abs(n.unhedged_mv),
                    "matched_qty": n.matched_qty,
                    "pair_id": n.pair_id,
                    "pair_role": n.pair_role,
                    "pair_status": n.pair_status,
                    "base": n.base_rate,
                    "a_vol": n.a_vol,
                    "a_liq": n.a_liq,
                    "a_conc": n.a_conc,
                    "a_bias": n.a_bias,
                    "rate_uncapped": n.rate_uncapped,
                    "rate_capped": n.rate_capped,
                    "IM_unhedged": n.im_unhedged,
                    "IM_i": n.im,
                    "IM/|U|": n.im_pct_of_abs_u,
                    "d_i": n.d_i,
                    "HV90": n.hv90,
                    "FX_perUSD": n.fx_per_usd,
                    "flags": " | ".join(n.flags or []),
                    "status": n.status,
                    "error": n.error,
                }
            )
        st.markdown(f"**Names in {ccy}**")
        st.dataframe(
            pd.DataFrame(name_rows),
            width="stretch",
            hide_index=True,
            column_config={
                "|M|": st.column_config.NumberColumn("|M|", format="%.4f"),
                "|U|": st.column_config.NumberColumn("|U|", format="%.4f"),
                "base": st.column_config.NumberColumn("base", format="%.4f"),
                "a_vol": st.column_config.NumberColumn("a_vol", format="%.4f"),
                "a_liq": st.column_config.NumberColumn("a_liq", format="%.4f"),
                "a_conc": st.column_config.NumberColumn("a_conc", format="%.4f"),
                "a_bias": st.column_config.NumberColumn("a_bias", format="%.4f"),
                "rate_capped": st.column_config.NumberColumn("rate_capped", format="%.4f"),
                "IM_unhedged": st.column_config.NumberColumn("IM_unhedged", format="%.4f"),
                "IM_i": st.column_config.NumberColumn("IM_i", format="%.4f"),
                "IM/|U|": st.column_config.NumberColumn("IM/|U|", format="%.2%"),
            },
        )

    cross_pairs = [p for p in (m4.pairs or []) if p.status == "cross_currency_usd"]
    rejected = [p for p in (m4.pairs or []) if p.status == "rejected"]
    if cross_pairs:
        st.markdown("### Cross-currency DR pairs (USD charge)")
        st.dataframe(pd.DataFrame([p.to_dict() for p in cross_pairs]), width="stretch", hide_index=True)
    if rejected:
        st.markdown("### Rejected DR pair candidates")
        st.dataframe(pd.DataFrame([p.to_dict() for p in rejected]), width="stretch", hide_index=True)

    err_names = [x for x in m4.names if x.status == "error"]
    if err_names:
        st.warning("Some names have no IM. See the error column.")
        st.table(pd.DataFrame([{"canonical_id": x.canonical_id, "error": x.error} for x in err_names]))

    with st.expander("M4_CS_CLSA parameters used", expanded=False):
        params = m4_parameters_used()
        st.markdown(
            f"""
- **Method:** {params.get('method_title', 'M4_CS_CLSA')} (dropdown label: M4_CS_CLSA)
- **Rule file:** `{params.get('rule_spec', 'M4.md')}`
- **DR hedge:** {params.get('dr_rule', '')}
- **Currency / FX:** {params.get('currency_rule', '')}
"""
        )
        st.caption("Edit rates in src/rule_match/method_4_cs_clsa/config.py. Excel column for the conversion ratio is DR_ratio.")
        skip = {"currency_rule", "dr_rule", "preferred_note", "case_by_case_note"}
        st.json({k: params[k] for k in params if k not in skip})

    m4_notes = []
    for row in m4.names:
        m4_notes.extend(row.notes or [])
        m4_notes.extend(row.flags or [])
    for tot in m4.by_currency.values():
        m4_notes.extend(tot.notes or [])
    for pair in m4.pairs or []:
        m4_notes.extend(pair.notes or [])
    if m4.reporting_im_note:
        m4_notes.append(m4.reporting_im_note)
    if m4.cross_currency_note:
        m4_notes.append(m4.cross_currency_note)
    if m4_notes:
        with st.expander("M4 notes and flags"):
            for note in dict.fromkeys(m4_notes):
                st.write(f"- {note}")



def _render_m5(portfolio, m5) -> None:
    """HSBC L/S equity + uncovered + FX breakdown for Method 5."""
    st.markdown(
        """
<div style="
    margin-top: 0.35rem;
    padding: 0.85rem 1.1rem;
    border-left: 6px solid #0e7490;
    border-radius: 6px;
    background: #ecfeff;
">
  <div style="font-size: 1.35rem; font-weight: 750; color: #0e7490;">M5_HSB_2025 results</div>
  <div style="font-size: 0.92rem; color: #334; margin-top: 0.25rem;">
    Per trading-currency equity sleeve (uncovered carve → L/S base + add-ons → k_t*(N+D)+A_i → 100% cap), then FX margin (not stressed). Stress default OFF (optional Excel M5_stress_flag). HV90 / ADV90. Net_Equity for issuer carve.
  </div>
</div>
""",
        unsafe_allow_html=True,
    )

    asof = portfolio.requested_as_of.isoformat()
    xlsx = excel_bytes(portfolio, m5=m5)
    st.download_button(
        "Download Excel (step-1 metrics + M5 breakdown)",
        data=xlsx,
        file_name=f"IM_output_M5_asof_{asof}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
    if st.button("Save snapshot with this M5 run"):
        run_dir = save_snapshot(portfolio, m5=m5)
        st.session_state["last_snapshot_dir"] = str(run_dir)
        st.success(f"Snapshot written to `{run_dir}`.")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Base currency", m5.base_currency)
    c2.metric("k_t (stress)", _fmt_num(m5.k_t, 2))
    c3.metric("FX IM (base)", _fmt_num(m5.fx_im_base, 4))
    c4.metric("Net Equity", _fmt_num(m5.net_equity, 4))
    if m5.reporting_im_usd is not None:
        st.metric("Reporting IM (USD)", _fmt_num(m5.reporting_im_usd, 4))
    if m5.reporting_im_note:
        st.caption(m5.reporting_im_note)
    if m5.cross_currency_note:
        st.caption(m5.cross_currency_note)

    currencies = m5_present_currencies(m5.currencies or list(m5.by_currency))
    for ccy in currencies:
        tot = m5.by_currency[ccy]
        st.markdown(f"### {ccy}")
        g1, g2, g3, g4 = st.columns(4)
        g1.metric("Combined_Req", _fmt_num(tot.combined_req, 4))
        g2.metric("GMV", _fmt_num(tot.gmv, 4))
        g3.metric("Equity IM", _fmt_num(tot.equity_im, 4))
        g4.metric("Uncovered IM", _fmt_num(tot.uncovered_im, 4))
        build_rows = [
            {"item": "Long MV", "amount": tot.long_mv},
            {"item": "Short |MV|", "amount": tot.short_abs_mv},
            {"item": "Covered GMV", "amount": tot.covered_gmv},
            {"item": "Equity IM (capped)", "amount": tot.equity_im},
            {"item": "Uncovered IM", "amount": tot.uncovered_im},
            {"item": "Combined_Req", "amount": tot.combined_req},
            {"item": "FX_perUSD", "amount": tot.fx_per_usd},
            {"item": "IM in USD (reporting)", "amount": tot.im_usd_reporting},
        ]
        st.dataframe(
            pd.DataFrame(build_rows),
            width="stretch",
            hide_index=True,
            column_config={"amount": st.column_config.NumberColumn("amount", format="%.6f")},
        )
        for note in tot.notes:
            st.caption(note)

        book_names = [n for n in m5.names if n.trading_currency == ccy]
        name_rows = []
        for n in book_names:
            name_rows.append(
                {
                    "canonical_id": n.canonical_id,
                    "country": n.country_of_risk,
                    "group": n.base_group,
                    "side": n.residual_side,
                    "|P|": n.abs_mv,
                    "covered": n.covered_mv,
                    "uncovered": n.uncovered_mv,
                    "N_i": n.n_i,
                    "D_i": n.d_i,
                    "sector": n.sector_addon,
                    "country_ao": n.country_addon,
                    "vol": n.vol_addon,
                    "issuer": n.issuer_addon,
                    "liq": n.liq_addon,
                    "precap": n.precap,
                    "IM_eq": n.im_equity_capped,
                    "IM_unc": n.uncovered_im,
                    "IM_i": n.im,
                    "HV90": n.hv90,
                    "ADV90": n.adv90,
                    "flags": " | ".join(n.flags or []),
                    "status": n.status,
                    "error": n.error,
                }
            )
        st.markdown(f"**Names in {ccy}**")
        st.dataframe(pd.DataFrame(name_rows), width="stretch", hide_index=True)

    if m5.uncovered:
        st.markdown("### Uncovered carve-outs")
        st.dataframe(pd.DataFrame([u.to_dict() for u in m5.uncovered]), width="stretch", hide_index=True)

    if m5.fx_rows:
        st.markdown("### FX margin")
        st.dataframe(pd.DataFrame([x.to_dict() for x in m5.fx_rows]), width="stretch", hide_index=True)

    err_names = [x for x in m5.names if x.status == "error"]
    if err_names:
        st.warning("Some names have no IM. See the error column.")
        st.table(pd.DataFrame([{"canonical_id": x.canonical_id, "error": x.error} for x in err_names]))

    with st.expander("M5_HSB_2025 parameters used", expanded=False):
        params = m5_parameters_used()
        st.markdown(
            f"""
- **Method:** {params.get('method_title', 'M5_HSB_2025')}
- **Rules:** `{params.get('rule_spec_a')}` + `{params.get('rule_spec_b')}`
- **Currency / FX:** {params.get('currency_rule', '')}
- **Uncovered:** {params.get('uncovered_rule', '')}
- **Assumptions:** {params.get('assumptions', '')}
"""
        )
        skip = {"currency_rule", "uncovered_rule", "assumptions"}
        st.json({k: params[k] for k in params if k not in skip})

    m5_notes = []
    for row in m5.names:
        m5_notes.extend(row.notes or [])
        m5_notes.extend(row.flags or [])
    for tot in m5.by_currency.values():
        m5_notes.extend(tot.notes or [])
    if m5.reporting_im_note:
        m5_notes.append(m5.reporting_im_note)
    if m5.cross_currency_note:
        m5_notes.append(m5.cross_currency_note)
    if m5_notes:
        with st.expander("M5 notes and flags"):
            for note in dict.fromkeys(m5_notes):
                st.write(f"- {note}")



def _render_m6(portfolio, m6) -> None:
    """BNP A1 + A2 breakdown for Method 6 (amounts in base currency)."""
    st.markdown(
        """
<div style="
    margin-top: 0.35rem;
    padding: 0.85rem 1.1rem;
    border-left: 6px solid #9f1239;
    border-radius: 6px;
    background: #fff1f2;
">
  <div style="font-size: 1.35rem; font-weight: 750; color: #9f1239;">M6_BNP_2025 results</div>
  <div style="font-size: 0.92rem; color: #334; margin-top: 0.25rem;">
    Convert to base_currency (default USD) via FX_perUSD first. A1: financing gate → hedge pairing (non-EM / EM) → base + naked floor + EM + liq → temporary R → concentration (max of three) → 100% cap.
    A2: FX base + large FX extras (uses R) + IR on FX legs (m6_int_maturity, default &lt;2y).
  </div>
</div>
""",
        unsafe_allow_html=True,
    )

    asof = portfolio.requested_as_of.isoformat()
    xlsx = excel_bytes(portfolio, m6=m6)
    st.download_button(
        "Download Excel (step-1 metrics + M6 breakdown)",
        data=xlsx,
        file_name=f"IM_output_M6_asof_{asof}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
    if st.button("Save snapshot with this M6 run"):
        run_dir = save_snapshot(portfolio, m6=m6)
        st.session_state["last_snapshot_dir"] = str(run_dir)
        st.success(f"Snapshot written to `{run_dir}`.")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Base currency", m6.base_currency)
    c2.metric("Basket GMV (base)", _fmt_num(m6.G, 4))
    c3.metric("Temporary R", _fmt_num(m6.R, 4))
    c4.metric("M_total", _fmt_num(m6.M_total, 4))
    d1, d2, d3, d4 = st.columns(4)
    d1.metric("M_A1", _fmt_num(m6.M_A1, 4))
    d2.metric("FX base+extra", _fmt_num((m6.M_FX_base or 0) + (m6.M_FX_extra or 0), 4))
    d3.metric("M_IR", _fmt_num(m6.M_IR, 4))
    d4.metric("Fully margined", _fmt_num(m6.M_fully_margined, 4))
    if m6.reporting_im_note:
        st.caption(m6.reporting_im_note)
    if m6.cross_currency_note:
        st.caption(m6.cross_currency_note)
    st.caption(
        f"Concentration chosen: {m6.conc_chosen or '—'} "
        f"(pos={_fmt_num(m6.A_pos, 4)}, ind={_fmt_num(m6.A_ind, 4)}, top5={_fmt_num(m6.A_5, 4)})"
    )

    currencies = m6_present_currencies(m6.currencies or list(m6.by_currency))
    for ccy in currencies:
        tot = m6.by_currency.get(ccy)
        if tot is None:
            continue
        st.markdown(f"### {ccy}")
        g1, g2, g3, g4 = st.columns(4)
        g1.metric("Combined_Req", _fmt_num(tot.combined_req, 4))
        g2.metric("GMV (base units)", _fmt_num(tot.gmv, 4))
        g3.metric("A1 IM", _fmt_num(tot.a1_im, 4))
        g4.metric("Combined / GMV", _fmt_pct(tot.combined_req_vs_gmv))
        for note in tot.notes:
            st.caption(note)

    name_rows = []
    for n in m6.names:
        name_rows.append(
            {
                "canonical_id": n.canonical_id,
                "ccy": n.trading_currency,
                "market_key": n.market_key,
                "EM": n.is_em,
                "side": n.residual_side,
                "v_i": n.v_i,
                "h_i": n.h_i,
                "u_i": n.u_i,
                "rH": n.rH,
                "rU": n.rU,
                "m_base": n.m_base,
                "a_em": n.a_em,
                "a_liq": n.a_liq,
                "a_conc": n.a_conc,
                "m_a1": n.m_a1,
                "fully": n.fully_margined_im,
                "elig": n.eligibility_status,
                "elig_reason": n.eligibility_reason,
                "in_A1": n.in_a1_basket,
                "d_vol": n.days_volume,
                "flags": " | ".join(n.flags or []),
                "status": n.status,
                "error": n.error,
            }
        )
    st.markdown("### Names (base currency)")
    st.dataframe(pd.DataFrame(name_rows), width="stretch", hide_index=True)

    if m6.fx_rows:
        st.markdown("### A2 FX by currency")
        st.dataframe(pd.DataFrame([x.to_dict() for x in m6.fx_rows]), width="stretch", hide_index=True)
    if m6.ir_rows:
        st.markdown("### A2 IR by currency")
        st.dataframe(pd.DataFrame([x.to_dict() for x in m6.ir_rows]), width="stretch", hide_index=True)

    err_names = [x for x in m6.names if x.status == "error"]
    if err_names:
        st.warning("Some names have no IM. See the error column.")
        st.table(pd.DataFrame([{"canonical_id": x.canonical_id, "error": x.error} for x in err_names]))

    with st.expander("M6_BNP_2025 parameters used", expanded=False):
        params = m6_parameters_used()
        st.markdown(
            f"""
- **Method:** {params.get('method_title', 'M6_BNP_2025')}
- **Rules:** `{params.get('rule_spec')}`
- **Currency:** {params.get('currency_rule', '')}
- **Assumptions:** {params.get('assumptions', '')}
"""
        )
        skip = {"currency_rule", "assumptions"}
        st.json({k: params[k] for k in params if k not in skip})

    m6_notes = []
    for row in m6.names:
        m6_notes.extend(row.notes or [])
        m6_notes.extend(row.flags or [])
    for tot in m6.by_currency.values():
        m6_notes.extend(tot.notes or [])
    if m6.reporting_im_note:
        m6_notes.append(m6.reporting_im_note)
    if m6.cross_currency_note:
        m6_notes.append(m6.cross_currency_note)
    if m6_notes:
        with st.expander("M6 notes and flags"):
            for note in dict.fromkeys(m6_notes):
                st.write(f"- {note}")


def render() -> None:
    render_methods()


def main() -> None:
    render_methods()


if __name__ == "__main__":
    main()
