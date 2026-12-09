"""Step 3 · Compare only: portfolio exposure banner and USD IM total cards.

Not used by Step 4 · Qty or Step 5 · Weight.
"""

from __future__ import annotations

import html
import textwrap

import streamlit as st

from demo_page.compare_cards import fmt_num
from demo_page.compare_fx import ExposureSummary, UsdImTotal
from demo_page.compare_theme import MUTED_COLOR, NUMBER_COLOR, TITLE_COLOR, theme_for


def _html(markup: str) -> None:
    html_fn = getattr(st, "html", None)
    if html_fn is not None:
        html_fn(markup)
    else:
        st.markdown(markup, unsafe_allow_html=True)


def _num(value, digits: int = 2) -> str:
    return html.escape(fmt_num(value, digits))


def exposure_banner_html(summary: ExposureSummary) -> str:
    usd_note = ""
    if summary.excluded:
        usd_note = (
            '<div style="font-size:0.8rem; color:#7c2d12; margin-top:0.4rem;">'
            f"Partial USD total: excludes {html.escape(', '.join(summary.excluded))} "
            "(see notes below).</div>"
        )
    top = f"""
    <div style="border:2px solid #1f2937; border-radius:10px; padding:0.9rem 1.1rem; background:#f8fafc;">
      <div style="font-size:0.95rem; font-weight:700; color:{MUTED_COLOR}; letter-spacing:0.03em;">
        Portfolio exposure — USD (via Excel FX_perUSD, local per 1 USD)
      </div>
      <div style="display:flex; flex-wrap:wrap; gap:2.5rem; margin-top:0.4rem;">
        <div>
          <div style="font-size:0.85rem; color:{MUTED_COLOR};">USD GMV</div>
          <div style="font-size:2rem; font-weight:800; color:{NUMBER_COLOR}; font-variant-numeric:tabular-nums;">{_num(summary.usd_gmv)}</div>
        </div>
        <div>
          <div style="font-size:0.85rem; color:{MUTED_COLOR};">USD NMV (signed)</div>
          <div style="font-size:2rem; font-weight:800; color:{NUMBER_COLOR}; font-variant-numeric:tabular-nums;">{_num(summary.usd_nmv)}</div>
        </div>
      </div>
      {usd_note}
    </div>
    """
    head = (
        "padding:0.45rem 0.7rem; text-align:right; font-size:0.8rem; color:#374151; "
        "border-bottom:2px solid #d1d5db; white-space:nowrap;"
    )
    cell = "padding:0.45rem 0.7rem; text-align:right; font-variant-numeric:tabular-nums; border-bottom:1px solid #e5e7eb;"
    body_rows = []
    for r in summary.rows:
        fx_txt = f"{r.fx.rate:g}" if r.fx.convertible else html.escape(r.fx.status)
        body_rows.append(
            f"""
            <tr>
              <td style="{cell} text-align:left; font-weight:700;">{html.escape(r.currency or "—")}</td>
              <td style="{cell}">{_num(r.lmv)}</td>
              <td style="{cell}">{_num(r.smv)}</td>
              <td style="{cell} font-weight:700;">{_num(r.gmv)}</td>
              <td style="{cell} font-weight:700;">{_num(r.nmv)}</td>
              <td style="{cell}">{fx_txt}</td>
              <td style="{cell}">{_num(r.gmv_usd)}</td>
              <td style="{cell}">{_num(r.nmv_usd)}</td>
            </tr>
            """
        )
    table = f"""
    <div style="margin-top:0.8rem; font-weight:700; color:{MUTED_COLOR};">By trading currency (step-1 books, netted underlyings)</div>
    <table style="width:100%; border-collapse:collapse; margin-top:0.3rem; font-size:0.95rem;">
      <thead><tr>
        <th style="{head} text-align:left;">Currency</th>
        <th style="{head}">LMV</th>
        <th style="{head}">SMV</th>
        <th style="{head}">GMV</th>
        <th style="{head}">NMV (signed)</th>
        <th style="{head}">FX_perUSD</th>
        <th style="{head}">GMV in USD</th>
        <th style="{head}">NMV in USD</th>
      </tr></thead>
      <tbody>{''.join(body_rows)}</tbody>
    </table>
    """
    notes = ""
    if summary.notes:
        items = "".join(f"<li>{html.escape(n)}</li>" for n in summary.notes)
        notes = f'<ul style="margin:0.4rem 0 0 1.1rem; font-size:0.85rem; color:#7c2d12;">{items}</ul>'
    return textwrap.dedent(top + table + notes)


def render_exposure_banner(summary: ExposureSummary) -> None:
    if not summary.rows:
        st.info("No step-1 currency book to show portfolio exposure.")
        return
    _html(exposure_banner_html(summary))


def usd_im_card_html(total: UsdImTotal) -> str:
    theme = theme_for(total.method_label)
    primary = theme["primary"]
    secondary = theme["secondary"]
    accent = theme["accent"]
    rows = []
    for ccy, combined, fx, usd, fx_status in total.parts:
        if combined is None:
            detail = "no Combined_Req on this sleeve"
        elif fx is None:
            detail = f"FX_perUSD {fx_status} — excluded"
        else:
            detail = f"{fmt_num(combined)} / {fx:g}"
        rows.append(
            f"""
            <div style="display:flex; justify-content:space-between; gap:0.6rem; margin-top:0.35rem; font-size:0.8rem;">
              <span style="font-weight:650; color:{primary};">{html.escape(ccy or "—")}</span>
              <span style="color:{MUTED_COLOR}; text-align:right; overflow-wrap:anywhere;">{html.escape(detail)}
                {"" if usd is None else " → " + html.escape(fmt_num(usd)) + " USD"}</span>
            </div>
            """
        )
    excl = ""
    if total.excluded:
        excl = (
            '<div style="margin-top:0.5rem; font-size:0.78rem; color:#7c2d12;">'
            f"Partial: excludes {html.escape(', '.join(total.excluded))}</div>"
        )
    return textwrap.dedent(
        f"""
        <div style="height:100%; box-sizing:border-box; border:2px dashed {primary};
                    border-left:10px solid {accent}; border-radius:10px; background:{secondary};">
          <div style="background:{primary}; color:{TITLE_COLOR}; font-size:1.05rem; font-weight:750;
                      padding:0.7rem 1rem;">
            {html.escape(total.method_label)} · USD IM total
          </div>
          <div style="padding:0.8rem 1rem 1rem 1rem;">
            <div style="font-size:0.72rem; color:{MUTED_COLOR};">USD IM = Σ (currency Combined_Req / FX_perUSD)</div>
            <div style="font-size:1.6rem; font-weight:800; color:{NUMBER_COLOR}; font-variant-numeric:tabular-nums;">
              {_num(total.usd_total)} <span style="font-size:0.9rem; font-weight:600;">USD</span>
            </div>
            {''.join(rows)}
            {excl}
          </div>
        </div>
        """
    ).strip()


def render_usd_im_cards(totals: list[UsdImTotal]) -> None:
    cols_per_row = 3
    for start in range(0, len(totals), cols_per_row):
        row = totals[start : start + cols_per_row]
        cols = st.columns(cols_per_row, gap="medium")
        for col, total in zip(cols, row):
            with col:
                _html(usd_im_card_html(total))
