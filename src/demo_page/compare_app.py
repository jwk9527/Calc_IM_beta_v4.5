"""Step 3 · Compare: Combined_Req and Combined_Req/GMV for every implemented method."""

from __future__ import annotations

import streamlit as st

from demo_page.compare_cards import figures_for_methods, render_cards_grid
from demo_page.compare_fx import exposure_summary, resolve_currency_fx, usd_im_total
from demo_page.compare_usd_view import render_exposure_banner, render_usd_im_cards
from demo_page.session_book import current_portfolio, render_missing_book_prompt


def render_compare() -> None:
    st.title("Compare")
    st.caption(
        "Step 3 · run every implemented method on the same Step-1 book. "
        "Only Combined_Req and Combined_Req / GMV are shown, by listing currency. "
        "Market data is not fetched on this page."
    )

    portfolio = current_portfolio()
    if portfolio is None:
        render_missing_book_prompt(widget_key="compare_snapshot")
        return

    render_exposure_banner(exposure_summary(portfolio))

    asof = portfolio.requested_as_of.isoformat()
    snap = st.session_state.get("last_snapshot_dir")
    label = f"In-session step-1 result (requested as-of {asof}"
    if snap:
        label += f"; snapshot `{snap}`"
    label += "). Each method is applied independently in memory."
    st.info(label)

    cards, ccy, errors = figures_for_methods(portfolio)
    for msg in errors:
        st.error(msg)
    if not cards:
        st.warning("No method results to compare.")
        return

    st.subheader("Combined_Req by trading currency")
    render_cards_grid(cards, ccy)

    st.subheader("USD IM totals (Σ currency Combined_Req / FX_perUSD)")
    st.caption(
        "Each card converts that method's by-currency Combined_Req to USD with the Excel "
        "FX_perUSD of that trading currency and sums them. Currencies with missing, invalid "
        "or conflicting FX_perUSD are excluded and noted."
    )
    fx_map = resolve_currency_fx(portfolio)
    totals = [usd_im_total(label, figures, fx_map, ccy) for label, figures in cards]
    render_usd_im_cards(totals)
    notes = list(dict.fromkeys(n for t in totals for n in t.notes))
    for note in notes:
        st.caption(note)


def render() -> None:
    render_compare()
