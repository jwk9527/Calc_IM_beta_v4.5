"""Shared Combined_Req compare cards (Step 3, Step 4, Step 5)."""

from __future__ import annotations

import html
import textwrap

import streamlit as st

from demo_page.compare_theme import MUTED_COLOR, NUMBER_COLOR, TITLE_COLOR, theme_for
from demo_page.methods_registry import METHOD_OPTIONS, apply_method
from rule_match.method_2_citi_19.engine import present_currencies


def fmt_num(value, digits=4) -> str:
    if value is None:
        return "—"
    try:
        return f"{float(value):,.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def fmt_pct(value) -> str:
    if value is None:
        return "—"
    try:
        return f"{float(value):.2%}"
    except (TypeError, ValueError):
        return "—"


def combined_by_currency(method_label: str, result) -> dict[str, tuple[float | None, float | None, float | None]]:
    """Return {ccy: (combined_req, gmv, combined_req/gmv)} for one method result."""
    out: dict[str, tuple[float | None, float | None, float | None]] = {}
    if method_label in {"M2_CITI_19", "M3_JPM_2309", "M4_CS_CLSA", "M5_HSB_2025", "M6_BNP_2025"}:
        for ccy, tot in (result.by_currency or {}).items():
            out[ccy] = (tot.combined_req, tot.gmv, tot.combined_req_vs_gmv)
        return out
    for ccy, tot in (result.by_currency or {}).items():
        combined = getattr(tot, "combined_req", None)
        if combined is None:
            combined = getattr(tot, "im_total", None)
        gmv = getattr(tot, "gmv", None)
        vs = getattr(tot, "combined_req_vs_gmv", None)
        out[ccy] = (combined, gmv, vs)
    return out


def m1_gmv_from_names(result, portfolio) -> dict[str, tuple[float | None, float | None, float | None]]:
    """M1 currency totals do not store GMV; pair Combined_Req with the book's GMV."""
    from rule_match.combined_req import build_combined_req

    block = build_combined_req(portfolio, result)
    out: dict[str, tuple[float | None, float | None, float | None]] = {}
    for book in block.by_currency:
        out[book.trading_currency] = (
            book.combined_req,
            book.gmv,
            book.combined_req_vs_gmv,
        )
    return out



def _m2_attributed_usd_to_local(portfolio, figures: dict) -> dict:
    """Turn M2 USD-attributed currency totals back into local-currency amounts."""
    from demo_page.compare_fx import resolve_currency_fx

    fx_map = resolve_currency_fx(portfolio)
    out = {}
    for ccy, (combined, gmv, vs) in figures.items():
        fx = fx_map.get((ccy or "").strip().upper())
        if fx is not None and fx.convertible and fx.rate:
            rate = float(fx.rate)
            combined = None if combined is None else float(combined) * rate
            gmv = None if gmv is None else float(gmv) * rate
        out[ccy] = (combined, gmv, vs)
    return out


def figures_for_methods(
    portfolio,
    *,
    method_labels: list[str] | None = None,
    currencies: list[str] | None = None,
) -> tuple[list[tuple[str, dict]], list[str], list[str]]:
    """Apply each method in memory and return (cards, currency order, errors).

    GMV is securities GMV (sum of |signed MV|). Cash is never included.
    """
    labels = list(method_labels or METHOD_OPTIONS)
    ccy = list(currencies) if currencies is not None else present_currencies(portfolio.currencies or [])
    if not ccy:
        ccy = present_currencies(u.trading_currency for u in portfolio.underlyings)
    cards: list[tuple[str, dict]] = []
    errors: list[str] = []
    for method_label in labels:
        try:
            result = apply_method(method_label, portfolio)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{method_label}: {exc}")
            continue
        if method_label == "M1_GS_1806":
            figures = m1_gmv_from_names(result, portfolio)
        else:
            figures = combined_by_currency(method_label, result)
        if method_label == "M2_CITI_19":
            # M2 by_currency stores USD amounts attributed to that currency's legs.
            # Compare cards and the USD total still treat by-currency Combined_Req
            # as local currency and divide by FX_perUSD, so convert the attribution
            # back to local: local = USD × FX_perUSD.
            figures = _m2_attributed_usd_to_local(portfolio, figures)
        cards.append((method_label, figures))
    return cards, ccy, errors


def card_html(method_label: str, figures: dict, currencies: list[str]) -> str:
    theme = theme_for(method_label)
    primary = theme["primary"]
    secondary = theme["secondary"]
    accent = theme["accent"]
    rows = []
    for ccy in currencies:
        combined, _gmv, vs = figures.get(ccy, (None, None, None))
        rows.append(
            textwrap.dedent(
                f"""
                <div style="margin-top:0.85rem; padding-top:0.7rem; border-top:1px solid {primary}33;">
                  <div style="font-size:0.85rem; font-weight:650; color:{primary}; letter-spacing:0.04em;">{html.escape(ccy)}</div>
                  <div style="display:flex; flex-direction:column; gap:0.55rem; margin-top:0.45rem; overflow:visible;">
                    <div style="min-width:0; overflow:visible;">
                      <div style="font-size:0.72rem; color:{MUTED_COLOR}; white-space:normal; word-break:break-word;">Combined_Req</div>
                      <div style="font-size:1.15rem; font-weight:700; color:{NUMBER_COLOR}; font-variant-numeric:tabular-nums; line-height:1.25; white-space:normal; overflow-wrap:anywhere;">{html.escape(fmt_num(combined))}</div>
                    </div>
                    <div style="min-width:0; overflow:visible;">
                      <div style="font-size:0.72rem; color:{MUTED_COLOR}; white-space:normal; word-break:break-word;">Combined_Req / GMV</div>
                      <div style="font-size:1.15rem; font-weight:700; color:{NUMBER_COLOR}; font-variant-numeric:tabular-nums; line-height:1.25; white-space:normal; overflow-wrap:anywhere;">{html.escape(fmt_pct(vs))}</div>
                    </div>
                  </div>
                </div>
                """
            ).strip()
        )
    body = "".join(rows) if rows else (
        f'<div style="margin-top:0.8rem; color:{MUTED_COLOR};">No currency book to compare.</div>'
    )
    return textwrap.dedent(
        f"""
        <div style="
            height:100%;
            box-sizing:border-box;
            border:2px solid {primary};
            border-left:10px solid {accent};
            border-radius:10px;
            background:{secondary};
            overflow:visible;
            display:flex;
            flex-direction:column;
        ">
          <div style="
              background:{primary};
              color:{TITLE_COLOR};
              font-size:1.15rem;
              font-weight:750;
              letter-spacing:0.01em;
              padding:0.75rem 1rem;
              white-space:normal;
              overflow-wrap:anywhere;
          ">
            {html.escape(method_label)}
          </div>
          <div style="padding:0 1rem 1rem 1rem; overflow:visible;">
            {body}
          </div>
        </div>
        """
    ).strip()


def render_card(method_label: str, figures: dict, currencies: list[str]) -> None:
    # st.html avoids Markdown treating indented tags as a code block.
    card = card_html(method_label, figures, currencies)
    html_fn = getattr(st, "html", None)
    if html_fn is not None:
        html_fn(card)
    else:
        st.markdown(card, unsafe_allow_html=True)


def render_method_cards(
    portfolio,
    *,
    currencies: list[str] | None = None,
    method_labels: list[str] | None = None,
) -> None:
    cards, ccy, errors = figures_for_methods(
        portfolio, method_labels=method_labels, currencies=currencies
    )
    if errors:
        for msg in errors:
            st.error(msg)
    if not cards:
        st.warning("No method results to compare.")
        return
    render_cards_grid(cards, ccy)


def render_cards_grid(cards: list[tuple[str, dict]], currencies: list[str]) -> None:
    """2 rows × 3 columns of by-currency method cards."""
    cols_per_row = 3
    for start in range(0, len(cards), cols_per_row):
        row = cards[start : start + cols_per_row]
        cols = st.columns(cols_per_row, gap="medium")
        for col, (method_label, figures) in zip(cols, row):
            with col:
                render_card(method_label, figures, currencies)
