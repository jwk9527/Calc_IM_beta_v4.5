"""Streamlit step-1 page: live fetch and/or concise Excel portfolio-list I/O."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
import sys

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from get_portfolio.engine import build_portfolio
from get_portfolio.models import PositionInput
from get_portfolio.portfolio_excel import (
    FIXED_AY_COLUMNS,
    FORMAT_ID,
    PORTFOLIO_COLUMNS,
    portfolio_rows,
    portfolio_excel_bytes,
    read_portfolio_excel,
    write_portfolio_excel,
)
from rule_match.snapshot import save_snapshot


SAMPLE_ROWS = [
    {"ticker": "AIZ", "quantity": 10000, "side": "long", "market": "US", "industrial": "保险"},
    {"ticker": "C", "quantity": 10000, "side": "short", "market": "US", "industrial": "银行页"},
    {"ticker": "CSGP", "quantity": 10000, "side": "short", "market": "US", "industrial": "房地产服务"},
    {"ticker": "EXE", "quantity": 10000, "side": "long", "market": "US", "industrial": "油气供应链"},
    {"ticker": "VRTX", "quantity": 10000, "side": "short", "market": "US", "industrial": "生物科技于制药"},

    {"ticker": "301217", "quantity": 10000, "side": "long", "market": "CN", "industrial": "金属与矿业"},
    {"ticker": "601360", "quantity": 10000, "side": "short", "market": "CN", "industrial": "银行页"},
    {"ticker": "688981", "quantity": 10000, "side": "long", "market": "CN", "industrial": "半导体"},
    {"ticker": "600930", "quantity": 10000, "side": "long", "market": "CN", "industrial": "公共电力事业"},
    {"ticker": "981.HK", "quantity": 10000, "side": "short", "market": "US", "industrial": "半导体"},
]

POSITION_COLUMN_ORDER = ["ticker", "quantity", "side", "market", "industrial"]

LOT_DISPLAY_COLS = [
    "lot_id", "input_ticker", "canonical_id", "exchange", "exchange_region",
    "trading_currency", "side", "quantity", "signed_shares", "industrial",
    "requested_as_of", "used_as_of", "close", "signed_mv",
    "adv20", "adv60", "adv90", "s_lq_days20", "s_lq_days60", "s_lq_days90",
    "adv20_error", "adv60_error", "adv90_error",
    "hv20", "hv60", "hv90", "hv20_error", "hv60_error", "hv90_error",
    "price_source", "vol_source", "status", "error",
]

UNDERLYING_DISPLAY_COLS = [
    "canonical_id", "exchange", "exchange_region", "trading_currency", "industrial",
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


def _default_as_of() -> date:
    return date.today() - timedelta(days=10)


def _rows_to_positions(df: pd.DataFrame) -> list[PositionInput]:
    positions: list[PositionInput] = []
    errors: list[str] = []
    for i, rec in df.iterrows():
        ticker = rec.get("ticker")
        if ticker is None or str(ticker).strip() == "" or str(ticker).lower() == "nan":
            continue
        try:
            positions.append(
                PositionInput(
                    ticker=str(ticker),
                    quantity=rec.get("quantity", 0),
                    side=str(rec.get("side", "long")),
                    market=None if pd.isna(rec.get("market")) or 
                        str(rec.get("market")).strip() == "" else str(rec.get("market")),
                    industrial=None if "industrial" not in rec or 
                        pd.isna(rec.get("industrial")) else str(rec.get("industrial")),
                    lot_id=f"L{i+1}",
                )
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Row {i+1} ({ticker}): {exc}")
    if errors and not positions:
        raise ValueError("; ".join(errors))
    if errors:
        # Surface partial failures after a successful parse of other rows.
        st.warning("; ".join(errors))
    return positions


def _store_book(result, *, snapshot_dir: str | None = None, source: str) -> None:
    st.session_state["last_result"] = result
    st.session_state["last_book_source"] = source
    if snapshot_dir is not None:
        st.session_state["last_snapshot_dir"] = snapshot_dir
    else:
        st.session_state.pop("last_snapshot_dir", None)
    st.session_state.pop("last_m1", None)
    st.session_state.pop("last_m1_method", None)
    st.session_state.pop("last_method_result", None)
    st.session_state.pop("last_method_label", None)


def portfolio_ay_frame(result) -> pd.DataFrame:
    """A–Y block of the concise portfolio list: one row per net underlying.

    Same rows and values as columns A–Y of the downloadable portfolio_list.xlsx,
    so the table can be copied and pasted into an Excel test list.
    """
    return pd.DataFrame(portfolio_rows(result), columns=FIXED_AY_COLUMNS)


def _render_book(result) -> None:
    st.divider()
    source = st.session_state.get("last_book_source") or "unknown"
    st.subheader("Book status")
    n_ok = sum(1 for x in result.lots if x.status == "ok")
    n_err = sum(1 for x in result.lots if x.status == "error")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Lots ok", n_ok)
    c2.metric("Lots failed", n_err)
    c3.metric("Trading currencies", len(result.currencies) or 0)
    c4.metric("Requested as-of", result.requested_as_of.isoformat())
    st.caption(f"Book source: **{source}** · Excel format `{FORMAT_ID}`")
    if result.mixed_currency:
        st.warning(result.cross_currency_note)
    else:
        st.info(result.cross_currency_note)

    err_lots = [x for x in result.lots if x.status == "error"]
    if err_lots:
        st.error("Some names failed. The rest of the book is still shown.")
        st.table(pd.DataFrame([{"lot": x.lot_id, "ticker": x.input_ticker, "error": x.error} for x in err_lots]))

    st.subheader("Portfolio list · columns A–Y")
    st.caption(
        "One row per net underlying, same columns and order as A–Y of the portfolio Excel "
        "(`ticker` … `parent_country`). Select the table and copy (or use its download icon) "
        "to paste into the test list. `market` is the listing market; if the entered market "
        "differed from the ticker suffix (e.g. 981.HK with market=CN), the entered market is "
        "written to `parent_country`."
    )
    ay = portfolio_ay_frame(result)
    st.dataframe(ay, width="stretch", hide_index=True)
    with st.expander("Copy A–Y as tab-separated text (paste into Excel)"):
        st.code(ay.to_csv(sep="\t", index=False), language=None)

    st.subheader("Lots")
    lots = pd.DataFrame([x.to_dict() for x in result.lots])
    if not lots.empty:
        st.dataframe(
            lots[[c for c in LOT_DISPLAY_COLS if c in lots.columns]],
            width="stretch",
            hide_index=True,
        )

    st.subheader("Underlyings (lots netted before liquidity / ownership)")
    und = pd.DataFrame([x.to_dict() for x in result.underlyings])
    if not und.empty:
        st.dataframe(
            und[[c for c in UNDERLYING_DISPLAY_COLS if c in und.columns]],
            width="stretch",
            hide_index=True,
        )
        with st.expander("Shares outstanding and market-cap source labels"):
            src_cols = [
                "canonical_id", "trading_currency",
                "shares_outstanding", "shares_outstanding_as_of",
                "shares_outstanding_is_historical", "shares_outstanding_source",
                "mkt_cap", "mkt_cap_currency", "mkt_cap_as_of",
                "mkt_cap_is_historical", "mkt_cap_source",
                "price_source", "vol_source",
            ]
            st.dataframe(und[[c for c in src_cols if c in und.columns]], width="stretch", hide_index=True)

    st.subheader("Portfolio metrics by trading currency")
    st.caption("No cross-currency total is computed. Contract / reporting currency is not assumed.")
    books = []
    for ccy, book in result.by_currency.items():
        books.append(
            {
                "trading_currency": ccy,
                "n_underlyings": book.n_underlyings,
                "LMV": book.lmv,
                "SMV": book.smv,
                "GMV": book.gmv,
                "NMV": book.nmv,
                "P_LS_weighted_mkt_cap": book.p_ls_weighted_mkt_cap,
                "P_LS_weighted_vol (60d headline)": book.p_ls_weighted_vol,
                "P_LS_weighted_vol_20": book.p_ls_weighted_vol_20,
                "P_LS_weighted_vol_60": book.p_ls_weighted_vol_60,
                "P_neutrality": book.p_neutrality,
                "notes": " | ".join(book.notes),
            }
        )
    if books:
        st.dataframe(pd.DataFrame(books), width="stretch", hide_index=True)

    notes = []
    for row in result.lots + result.underlyings:
        notes.extend(row.notes or [])
    if notes:
        with st.expander("Notes and data-source caveats"):
            for note in dict.fromkeys(notes):
                st.write(f"- {note}")

    with st.expander("Parameters and formulas used", expanded=False):
        params = result.parameters
        st.markdown(
            f"""
- **ADV windows:** {params.get('adv20_window_trading_days')} / {params.get('adv60_window_trading_days')} / {params.get('adv90_window_trading_days')} trading days
- **Vol windows:** {params.get('vol20_window_trading_days')} / {params.get('vol60_window_trading_days')} trading days; HV90 = {params.get('hv90_window_trading_days')} trading days
- **Annualization:** √{params.get('annualization_factor')}, sample stdev ddof={params.get('vol_stdev_ddof')}
- **ADV definition:** {params.get('adv_definition')}
- **Vol definition:** {params.get('vol_definition')}
- **As-of rule:** {params.get('as_of_rule')}
- **Aggregation:** {params.get('aggregation_rule')}
- **Currency:** {params.get('currency_rule')}
- **Data source:** {params.get('data_source', source)}
"""
        )
        for name, text in (params.get("formulas") or {}).items():
            st.markdown(f"- **{name}:** {text}")

    st.subheader("Save concise portfolio Excel")
    st.caption(
        "Scalars only (close, ADV20/60/90, HV20/60/90, mkt_cap, signed shares, …). "
        "The 180-day lookback series used during live fetch stay in the program and are not written."
    )
    asof = result.requested_as_of.isoformat() if result.requested_as_of else "book"
    st.download_button(
        label="Download portfolio_list.xlsx",
        data=portfolio_excel_bytes(result),
        file_name=f"portfolio_list_asof_{asof}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
    )

    snap = st.session_state.get("last_snapshot_dir")
    if snap:
        st.success(
            f"Step-1 result is ready (snapshot `{snap}`). "
            "Open **Methods** / **Compare**, or **Qty** to tweak the locked book. "
            "Weight (Step 5) is hidden in v4.1."
        )
    else:
        st.info(
            "Open **Methods** or **Compare** to apply rules, or **Qty** to tweak quantities. "
            "Weight (Step 5) is hidden in v4.1."
        )


def render() -> None:
    st.title("Calc_IM_beta_v4.1 · Portfolio")
    st.caption(
        "Step 1 · load a book by **live market-data fetch** or by importing a **concise portfolio Excel**, "
        "then inspect it. Both paths produce the same in-memory book for Methods / Compare / Qty. "
        "Market values stay in the listing trading currency. No FX."
    )

    mode = st.radio(
        "Input mode",
        ["Live fetch", "Import Excel"],
        horizontal=True,
        key="step1_input_mode",
        help=(
            "Live fetch still looks back ~180 trading days for ADV/vol inside the program. "
            "Excel import assumes those scalars are already present and never calls APIs."
        ),
    )

    if mode == "Import Excel":
        st.subheader("Import concise portfolio list")
        st.markdown(
            f"Expected sheets: **`portfolio`** (one row per net name) and **`meta`**. "
            f"Format id: `{FORMAT_ID}`. "
            "Required-ish columns: `ticker` or `canonical_id`, `market`, `signed_shares` "
            "(or `quantity`+`side`), `close`, plus ADV / vol / mkt_cap scalars the methods need."
        )
        with st.expander("Column list", expanded=False):
            st.code("\n".join(PORTFOLIO_COLUMNS))
        uploaded = st.file_uploader(
            "Upload portfolio_list.xlsx",
            type=["xlsx"],
            key="portfolio_excel_upload",
        )
        template_path = ROOT / "samples" / "portfolio_list_template.xlsx"
        if template_path.exists():
            st.download_button(
                "Download empty/template portfolio_list.xlsx",
                data=template_path.read_bytes(),
                file_name="portfolio_list_template.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="tpl_dl",
            )
        if uploaded is not None and st.button("Load Excel into book", type="primary"):
            try:
                result = read_portfolio_excel(uploaded)
            except Exception as exc:  # noqa: BLE001
                st.error(f"Excel import failed: {exc}")
                return
            _store_book(result, source="excel_import")
            st.success(
                f"Loaded {len(result.underlyings)} underlying(s) from Excel "
                f"(as-of {result.requested_as_of.isoformat()}). No API calls were made."
            )

    else:
        with st.sidebar:
            st.header("Valuation")
            as_of = st.date_input("As-of date", value=_default_as_of())
            force = st.checkbox("Force refresh (ignore history cache)", value=False)
            st.markdown(
                "Tickers: `AAPL` or `AAPL.US`; `00700.HK` / `0700.HK` / `700.HK`; "
                "`000001.SZ` / `600519.SH` / `000001.SS`."
            )
            st.markdown(
                "Live fetch looks back ~180 calendar days of history **in memory** to derive "
                "ADV / vol scalars. Those bars are not written to the concise Excel export."
            )
            st.markdown(
                "Market values stay in the **listing trading currency**. "
                "No contract currency is assumed and no FX conversion is applied."
            )

        st.subheader("Positions")
        if "book_df" not in st.session_state:
            st.session_state.book_df = pd.DataFrame(SAMPLE_ROWS, columns=POSITION_COLUMN_ORDER)
        else:
            df = st.session_state.book_df
            if "industrial" not in df.columns:
                df = df.copy()
                df["industrial"] = ""
            ordered = [c for c in POSITION_COLUMN_ORDER if c in df.columns]
            extra = [c for c in df.columns if c not in ordered]
            st.session_state.book_df = df[ordered + extra]

        edited = st.data_editor(
            st.session_state.book_df,
            num_rows="dynamic",
            width="stretch",
            column_order=POSITION_COLUMN_ORDER,
            column_config={
                "ticker": st.column_config.TextColumn("Ticker", required=True),
                "quantity": st.column_config.NumberColumn("Q (shares)", min_value=0, step=1, required=True),
                "side": st.column_config.SelectboxColumn("Side", options=["long", "short"], required=True),
                "market": st.column_config.SelectboxColumn(
                    "Market", options=["US", "HK", "CN"], required=False,
                    help="US / HK / CN (A-share). Leave blank if the ticker suffix already identifies the market.",
                ),
                "industrial": st.column_config.TextColumn(
                    "Industrial", required=False,
                    help="Optional industry name (Chinese or English). " \
                    "Leave blank if unknown. Do not type currency tags.",
                ),
            },
            key="book_editor",
        )
        st.session_state.book_df = edited

        col_a, col_b = st.columns([1, 3])
        with col_a:
            run = st.button("Fetch and compute", type="primary")
        with col_b:
            st.caption("One failed ticker does not stop the rest of the book.")

        if run:
            try:
                positions = _rows_to_positions(edited)
            except Exception as exc:  # noqa: BLE001
                st.error(str(exc))
                return
            if not positions:
                st.warning("Add at least one ticker.")
                return

            progress = st.progress(0.0, text="Starting…")
            status = st.empty()
            n = max(1, len({p.ticker for p in positions}))
            seen = {"i": 0}

            def on_progress(msg: str) -> None:
                seen["i"] += 1
                progress.progress(min(1.0, seen["i"] / n), text=msg)
                status.write(msg)

            with st.spinner("Fetching from akshare (then yfinance / stooq if needed)…"):
                result = build_portfolio(
                    positions, as_of, force_refresh=force, progress=on_progress
                )
            progress.progress(1.0, text="Done")
            run_dir = save_snapshot(result)
            # Also drop a concise portfolio list next to the snapshot for reload without APIs.
            try:
                write_portfolio_excel(Path(run_dir) / "portfolio_list.xlsx", result)
            except Exception as exc:  # noqa: BLE001
                st.warning(f"Snapshot saved, but concise portfolio Excel failed: {exc}")
            _store_book(result, snapshot_dir=str(run_dir), source="live_fetch")

    result = st.session_state.get("last_result")
    if result is None:
        if mode == "Import Excel":
            st.info("Upload a concise portfolio Excel, then click **Load Excel into book**.")
        else:
            st.info("Enter the book, pick an as-of date, then click **Fetch and compute**.")
        return

    _render_book(result)


def main() -> None:
    render()


if __name__ == "__main__":
    main()
