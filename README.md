# Calc_IM_beta_v4.3

This folder is **`Calc_IM_beta_v4.3`**, copied from `Calc_IM_beta_v4.2` (kept as an unchanged archive).  
`Calc_IM_beta_v4.2` is **archived / unchanged**.

## What changed vs v4.2

- **M5 stress formula correction (M5b):** \(k_t\) multiplies only pre-stress Market Neutral + Directional (+ FI base if any). Equity Margin Add-ons are **not** multiplied. Single-name: \(M_{i,eq}^{precap}=k_t(N_i+D_i)+A_i\). `B_j` still uses pre-stress N+D+sector+country+vol. Uncovered carve and FX remain outside \(k_t\). Stress still driven by Excel/meta `M5_stress_flag` (default 0).
- **Streamlit Compare cards:** Step 3 / Step 4 (and shared Step 5 helper) render six method cards in a **2×3** grid; card metrics stack vertically so `Combined_Req` and `Combined_Req / GMV` stay fully visible.
- In-project `rules/Method_5_HSB_2025/M5_a.md` + `M5_b.md` refreshed from the reviewed rule_books (2026-12-09).
- **M5 §1.2.2 / §2.7 / industry (2026-12-09 in-place):** position >10% uses **whole-portfolio Equity GMV in USD** (still by `canonical_id` / listing; excess converted back to local). Issuer-50% Net Equity and §2.7 issuer concentration key = `DR_pair_id` when `DR_hedge_flag` + `DR_pair_id` are set (cross-currency legs net in USD; do not scale by `DR_ratio`); else `canonical_id`. `Net_Equity` missing still skips issuer-50%. Small-issuer >15% still uses **sleeve GMV**. `INDUSTRIAL_TO_SECTOR` completed from HSBC Industry Group screenshot; unknown/blank industrial → own bucket at **9%** (not Diversified 0%).

## Inherited from v4.2 (vs v4.1)

- **Method_5_HSB_2025** (dropdown `M5_HSB_2025`) under `src/rule_match/method_5_hsb2025/` from `rules/Method_5_HSB_2025/M5_a.md` + `M5_b.md`.
- Equity IM **per trading-currency sleeve**; then FX margin (§6) by non-base currency using `FX_perUSD` (do not invent FX).
- **Uncovered carve-outs** (§1.2.2): position >10% **portfolio GMV (USD)** by listing; issuer net >50% `Net_Equity` (meta/hand input; DR pair merges issuer); optional `Uncovered_3pct_flag`; small-issuer (<USD 250m) bucket >15% **sleeve** GMV. Trial: uncovered long **and** short charged at 100% of carved MV.
- Base + add-ons + stress hook + equity 100% cap + FX base + FX liquidity. **Stress**（默认关闭）仅作用于 `k_t * (neutral + directional)`，附加项 \(A_i\) 与 FX 均不乘 \(k_t\)。`k_t=1.5` when on。可选列/meta：`M5_stress_flag`（默认 0）。
- Vol / liq inputs: **HV90** / **ADV90**. `B_j` = pre-stress neutral+directional+sector+country+vol (liquidity excluded).
- Malaysia: base group **MEA**; country concentration **APAC**.
- New optional Excel/meta（均非必填）: `Net_Equity`, `Uncovered_3pct_flag` (default 0), `M5_stress_flag` / `stress_enabled` (default 0/false).
- **Method_6_BNP_2025** (dropdown `M6_BNP_2025`) under `src/rule_match/method_6_bnp2025/` from `rules/Method_6_BNP_2025/M6_BNP2025.md`.
  A1+A2 fully: convert to `base_currency` (default USD) via `FX_perUSD` first; financing gate; non-EM / EM hedge pairing; naked floor; EM add-ons; liquidity; **two-pass R** (base+EM+liq → concentration & large FX); FX base + IR (`m6_int_maturity`, default &lt;2y / 1.0y).
  Optional Excel cols (blank OK): `channel`, `pb_leverage_allowed`, `swap_leverage_allowed`, `m6_local_docs_status`, `m6_pb_custody_pledge_status`, `m6_is_issuer_affiliate`, `m6_long_sale_restricted`, `m6_is_suspended`, `m6_turnover_eligibility_status`, `m6_financing_treatment`, `m6_override_margin_rate`, `m6_int_maturity`, `m6_rH`, `m6_rU`, `m6_free_float`, `m6_is_major_index`, `m6_is_fx_cash_leg`.


## How to run (v4.3)

```bash
cd Calc_IM_beta_v4.3
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

---

# Calc_IM_beta_v4.1 (archived)

This folder is **`Calc_IM_beta_v4.1`**, copied from `Cal_IM_beta_v3` and extended.  
`Calc_IM_beta_v1`, `Cal_IM_beta_v2`, and `Cal_IM_beta_v3` are **unchanged**.

## What changed vs v3

- **Data-layer split** in `src/get_portfolio/`:
  - (a) live fetch + ~180-day lookback metric derivation (`engine` / `fetch` / `sources` / `metrics`)
  - (b) concise Excel portfolio-list I/O (`portfolio_excel.py`) — **no daily bars**
  - (c) unified `PortfolioResult` consumed by M1/M2 and Qty tweaks (calculation never calls APIs)
- **Step 1** can **live-fetch** or **import** a concise `portfolio_list.xlsx`. After a fetch it can also **export** that same Excel (and a copy is written under `data/outputs/.../portfolio_list.xlsx`).
- **Step 4 · Qty** kept; data comes from the loaded book (fetch or Excel).
- **Step 5 · Weight** code kept in `demo_page/tweak_app.py` but **hidden** from Streamlit navigation in this version.
- Method engines (`M1_GS_1806`, `M2_CITI_19`) are logically unchanged.
- **Method_3_JPM_2309** (dropdown `M3_JPM_2309`) added under `src/rule_match/method_3_jpm_2309/` from `rules/Method_3_JPM_2309/M3.md` (worked example / open quoting sections not encoded). Linear cash book; per-currency sleeves; ADV20 + HV90; CN-only country concentration; non-USD sleeves add local FX add-on \(f_c\times|NMV|\) from the schedule; `FX_RATES_TO_MARGIN` is optional and only for the margin-currency equivalent.
- **Method_4_CS_CLSA** (dropdown `M4_CS_CLSA`) added under `src/rule_match/method_4_cs_clsa/` from `rules/Method_4_CS_CLSA/M4.md`. Per-currency unhedged base + add-ons (ADV90/HV90); manual DR hedge flags; `FX_perUSD` only for cross-currency DR conversion / optional reporting; no standalone FX add-on; no invented FX or country tiers.

## Concise portfolio Excel

See `samples/portfolio_list_columns.md` and `samples/portfolio_list_template.xlsx`.

Sheets: `portfolio` (one row per net name) + `meta`.  
Typical scalars: ticker / canonical_id, market, trading_currency, signed_shares, close, ADV20/60/90, HV20/60/90, mkt_cap, shares_outstanding, industrial, status.

Method field map: **M1** reads **ADV60**; **M2** reads **ADV90** and **HV90**; **M3** reads **ADV20** and **HV90** (HV window configurable); **M4** reads **ADV90** and **HV90**, plus `parent_country` / manual `DR_*` / `DR_ratio` / `FX_perUSD`. HV20/HV60 are in the Excel list and feed book-level weighted vol (via internal vol20/vol60 aliases).

Live fetch still looks back ~180 trading days **in memory** for volume / volatility. Those series stay in the program and are **not** written to Excel.

## How to run (v4.1)

```bash
cd Calc_IM_beta_v4.1
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

CLI live fetch (also writes concise Excel beside the snapshot):

```bash
python run_portfolio.py --as-of 2026-11-20 --book samples/sample_book.csv
```

CLI offline from concise Excel (no API):

```bash
python run_portfolio.py --portfolio-excel samples/portfolio_list_template.xlsx --no-snapshot
```

Export only the concise list after a fetch:

```bash
python run_portfolio.py --as-of 2026-11-20 --book samples/sample_book.csv \
  --export-portfolio-excel /tmp/portfolio_list.xlsx --no-m1
```

---

# IM_Calculator
---
## v.beta 0.1
 Demostrative IM calculator for simple stock portfolio: long-short; major market: US\HK\CH

initially implemented 2 rules:

- GS 2018: Mkt_Default_R + Liq_R
- JPM 2023: BBG_base + Add_on(5_equity & 3_concentration)


---
# GS 2018
- Mkt Default Risk: fixed number, PDF given; 
- Liquidity Requirement: cumulative layered from $L_{days}$ by $Q/ADV_{60}$; (p8)



# Historical notes (from v2/v3)

The following handwritten / v3 notes are kept for reference. Prefer the v4.1 section above for current behaviour.


This is a simplified working copy of `Calc_IM_beta_v1`. Step 1 (portfolio fetch) and `Method_1_GS_1806` behave the same. Method 2 is not included.

What was stripped, relative to the local v1 folder:

- No virtualenv is shipped. The local v1 folder had four environments (`.venv` plus `.venv-1`, `.venv-2`, `.venv-3`); only one is needed, and it should be created on the machine that runs the app.
- Bytecode, pytest cache, fetched `data/cache/`, and live `data/outputs/` runs are not copied.
- `.gitignore` now also ignores `.venv-*` (v1 only ignored `.venv/`, so the numbered copies could have shown up in git).
- One sample snapshot is kept under `samples/example_output_asof_2026-11-20/` for reference.

The handwritten notes above are kept verbatim. Source layout is unchanged: the size of v1 was almost entirely virtualenvs, not extra Python modules. Do not merge the price-source adapters; they exist as fallbacks when akshare or Yahoo fail.

---
# Step 1: portfolio fetch and inspection

This appendix is added after the handwritten notes above. The handwritten text is kept verbatim. Broker rule functions (GS 2018, JPM 2023, etc.) are **not** implemented in this step; they wait for desensitized rule copies.

## How to run

From this folder (Python 3.10+ recommended):

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Inspect a book in the browser:

```bash
streamlit run app.py
```

The page lets you add / edit / remove names (ticker, market US/HK/CN, quantity Q in shares, long or short), pick a historical as-of date, and fetch. One failed ticker does not stop the rest of the book.

Fetch and print the same metrics without Streamlit:

```bash
python run_portfolio.py --as-of 2026-11-20 --book samples/sample_book.csv
# or: PYTHONPATH=src python -m get_portfolio --as-of 2026-11-20 --book samples/sample_book.csv
```

History is cached under `data/cache/` (keyed by vendor, ticker, and adjust mode). Calculations always slice `date <= as-of`, so a cache that also contains later bars cannot leak future data into a historical run. Use `--force-refresh` or the Streamlit checkbox to ignore the cache.

## Ticker conventions

| Listing | Accepted forms | Canonical id |
| --- | --- | --- |
| US stock | `AAPL`, `AAPL.US` | `AAPL.US` |
| Hong Kong | `00700.HK`, `0700.HK`, `700.HK`, `700` (1–5 digits, padded to 5) | `00700.HK` |
| A-share | `000001.SZ`, `600519.SH`, `000001.SS` (Yahoo SS = Shanghai), or a 6-digit code with market=CN | `000001.SZ`, `600519.SH` |

This step covers **individual stocks** in the US, Hong Kong, and A-share markets only (no warrants or ETFs yet).

## Exchange region and trading currency

After a successful fetch, every name is tagged with:

- **exchange region** of the listing venue: US → United States, HK → Hong Kong, A-share `.SH` / `.SZ` (and `.BJ`) → China
- **trading currency of that listing**: USD / HKD / CNY

These describe the *listing*, not the client's swap or prime-brokerage contract. The tool **does not assume** which currency the client uses in the contract, and **does not** convert position values into USD or any other reporting / contract currency.

Per-name market values (`signed_MV = sign × Q × close`) stay in the listing trading currency and are shown with that currency in the tables.

## Portfolio metrics and mixed-currency books

`P_LS_weighted_mkt_cap`, `P_LS_weighted_vol`, `P_neutrality`, and LMV / SMV / GMV / NMV are computed **only within a single trading currency**, after lots of the same listing have been netted so an issuer's market cap is not counted twice in the weight denominator.

If the book mixes currencies, the page and CLI show a **by-currency breakdown** and a clear note that a cross-currency total is **not** computed, because a contract currency is not assumed. No FX rate is applied to force a single-currency total.

## Metric definitions

As-of rule: if the requested date is not a trading day for that listing, the previous trading day is used and displayed.

Per listing, using bars on or before the used as-of date (no future data):

- **Close**: unadjusted official close in the listing currency.
- **ADV20 / ADV60**: average daily *share* volume over the last 20 / 60 trading days ending on the used as-of close.
- **vol20 / vol60**: sample standard deviation (ddof=1) of the last 20 / 60 log returns, times √252. A forward-adjusted (`qfq`) series is preferred when the window is all-positive; otherwise unadjusted closes are used. The series actually used is labeled.

Lots of the same underlying are netted first (signed shares; a long and a short on the same name offset). Then:

- **S_Lq_Days20** = \(|\sum \text{signed shares}| / \text{ADV20}\)
- **S_Lq_Days60** = \(|\sum \text{signed shares}| / \text{ADV60}\)
- **S_Ownership** = \(|\sum \text{signed shares}| / \text{shares outstanding}\)

If a name has mixed long/short lots, the tables show both the net quantity and the ratio based on \(|\text{net shares}|\).

Portfolio-level, **per trading currency**, after the same aggregation:

- **signed_MV_i** = net signed shares × close, in that listing's currency.
- **P_LS_weighted_mkt_cap** = \(\sum_i ((MktCap_i / \sum_j MktCap_j) \times signed\_MV_i)\). `MktCap_i` is the issuer's company market cap in the listing currency. Names missing a usable market cap are dropped from this metric only and listed in the notes.
- **P_LS_weighted_vol** = \(\sum (|signed\_MV_i| \times vol_i) / \sum |signed\_MV_i|\). Headline uses 60-day vol; 20-day is also shown. Absolute contract MV is used so shorts still add risk and the average cannot go negative.
- **P_neutrality** = \(|(L-S)/(L+S)| = |NMV|/GMV\), where L is the sum of long market values and S is the absolute short market value (S ≥ 0), in that currency.

Ordinary LMV, SMV, GMV and NMV are shown alongside.

Windows, 252, ddof, ADV/vol definitions and the formula text are listed on the Streamlit page and in the CLI "Parameters" block. Change them in `src/get_portfolio/config.py`, not in scattered call sites.

## Data sources

Price and volume history (akshare first; later sources are used when Sina or Yahoo fail or return a series too short for 60-day ADV/vol):

1. **akshare** is tried first (Sina daily; A-shares can fall back to Tencent `stock_zh_a_hist_tx`). A-share Sina / Tencent volume is in **shares**.
2. **East Money** daily kline via numbered `*.push2his.eastmoney.com` hosts (the un-numbered host is often rate-limited). Used for US, HK and A-shares. US symbols try secid prefixes 105/106/107. A-share 成交量 is in 手 and is converted ×100 to shares; the conversion is labeled.
3. **Nasdaq** official historical quotes (`api.nasdaq.com`, no API key) for **US** names — official close and share volume.
4. **Tencent Finance** `hkfqkline` for **HK** names (this endpoint only returns a full series when requested with the qfq flag; the source label says so).
5. **stooq** daily CSV for US/HK (HTTPS, then HTTP if TLS fails). Stooq prices are typically split-adjusted; labeled when used. This source may be unreachable from some networks.
6. **yfinance** is last for US/HK (often rate-limited or blocked). It remains a fallback for A-shares after akshare and East Money.

The **actual source used for each name** (and the as-of date actually used) is shown as `price_source` / `vol_source` on the Streamlit page and in the CLI. If ADV still cannot be computed, `adv20_error` / `adv60_error` show the concrete reason (missing volume column, too few valid days, etc.). ADV is not silently left blank when volume exists under another column or unit. Vendors are cached separately so series are never silently mixed in one file.

ADV rule: mean of valid (non-NaN) *share* volume in the last 20 / 60 sessions; at least max(10, ceil(0.8×N)) valid days required. NaN days are skipped and noted. If the volume column is missing but amount and close exist, volume may be inferred as amount/close and labeled as approximate.

Shares outstanding and market cap:

- **A-shares:** `outstanding_share` on the Sina daily history is treated as a **point-in-time** figure for the used as-of date; market cap = outstanding shares × unadjusted close. If that field is missing, baidu 总市值 (quoted in 亿 of CNY, converted × 1e8) on or before the as-of date may be used and is labeled.
- **HK:** historical baidu 总市值 (in 亿 of HKD, × 1e8) on or before the as-of date is preferred; shares outstanding are then implied as market cap / close and labeled as implied. If historical market cap is unavailable, a **latest** snapshot from akshare (`stock_hk_financial_indicator_em`) or yfinance may be used and is **explicitly labeled as latest available, not historical**.
- **US:** market cap is **SEC shares outstanding × unadjusted close on the used as-of session**. Shares come from the last EDGAR `EntityCommonStockSharesOutstanding` (or `CommonStockSharesOutstanding`) figure whose period end **and filing date** are on or before the as-of date (no look-ahead). The source label shows the period end, form, and filing date. This is not a daily shares series: buybacks between the report date and the as-of close are not reflected. If SEC is unavailable, fallbacks in order are: (1) baidu 总市值 on the as-of session, or shares implied from the last baidu point / close on that baidu date × as-of close (labeled when baidu has no as-of session point); (2) Nasdaq official summary latest MarketCap / PreviousClose as shares × as-of close, labeled as **latest shares, not historical**; (3) yfinance latest shares × as-of close, also labeled latest. A raw later-than-as-of snapshot is never silently used as the as-of market cap. If market cap still cannot be computed, `mkt_cap_error` shows the concrete reason (same idea as `adv20_error`).

The app does not search the open web for extra data beyond these configured libraries.

## Layout

- `src/get_portfolio/` — ticker parsing, source adapters (`sources/`), fetch, metrics, CLI
- `src/demo_page/portfolio_app.py` — Streamlit portfolio viewer
- `app.py` — `streamlit run app.py`
- `samples/sample_book.csv` — mixed long/short, three-market sample
- `data/cache/` — local history cache, created at runtime (not shipped)
- `samples/example_output_asof_2026-11-20/` — one saved sample snapshot for reference; live runs still write to `data/outputs/`

This step does not implement GS / JPM / other broker rule functions and does not read any prime-broker private manuals or ISDA methodology files.

---
# Step 2: snapshot middle layer and Method_1_GS_1806

This appendix is added after the handwritten notes and the step-1 appendix. The handwritten prefix is kept verbatim. JPM 2023 and other broker rules are still not implemented.

## Middle layer (save / replay / Excel)

After a successful fetch, step-1 results (lots, underlyings, per-currency portfolio metrics, sources, errors, used as-of, and all computed indicators) are written to a dated folder under `data/outputs/`:

```
data/outputs/<YYYYMMDD_HHMMSS>_asof_<YYYY-MM-DD>/
  manifest.json
  step1_snapshot.json
  method_1_gs_1806.json
  im_output.xlsx
```

Timestamps use Asia/Shanghai. Step-2 rules read this structured result in memory from the same run, or reload `step1_snapshot.json`; they do not scrape the Streamlit UI and do not re-fetch market data just to recover indicators step 1 already has.

The Excel workbook (also offered as a Streamlit download, and via `python run_portfolio.py … --excel path.xlsx`) contains:

- `lots`, `underlyings`, `portfolio_by_currency`, `parameters`, `notes` — step-1 metrics
- `M1_per_name`, `M1_by_currency`, `M1_parameters` — Method_1_GS_1806 breakdown (MDR rate/amount, L_days, each LR layer, LR_ttl, Default_Margin_Req / IM, currency, and per-currency totals)

## Method_1_GS_1806

Liquidity layer formulas are taken only from the user-imported desensitized file `rules/Method_1_GS_1806/M1.md`. Maintainable parameters (MDR rates, Core/New market tags, layer coefficients) live in `src/rule_match/method_1_gs_1806/config.py`. Entry point: `rule_match.method_1_gs_1806.apply_method_1_gs_1806(portfolio_result)`.

Current market assumption (every name is US, HK, or A-share):

- USA: CoreMarket, long MDR 25%, short MDR 20%
- HK: CoreMarket, long MDR 30%, short MDR 30%
- A-share: NewMarket, long MDR 35%, short MDR 35%

Per-name IM = Default_Margin_Req = MDR × Market_Value + LiquidityReq. Market_Value = |net shares| × used-as-of unadjusted close, in the listing trading currency. MDR is not applied to the portfolio-by-currency LMV / SMV / GMV / NMV aggregates. Lots of the same underlying are netted first; one IM is computed on the residual; the MDR rate follows the residual side.

`L_days` reuses step-1 ADV60 (NaN days skipped, then averaged; same valid-day rule) and equals `S_Lq_Days60`. M1.md's footnote that missing ADV days are assumed to be 0 is **not** used. If ADV60 is missing, `LR` / `IM` are left empty and a visible `error` is shown (same idea as `adv60_error`).

New Market prose in M1.md once says “one and ten days”; the New Market formulas use 1 to 5. The implementation follows the formulas (`LR_<5`, not a 1–10 band).

Portfolio IM is listed per name with its currency. Same-currency names may be summed. There is no FX conversion and no cross-currency total.

The ABC Inc. worked example (USA Core long, Q = 475,000, ADV = 11,875, MV = $9,500,000) has Combined / Default_Margin_Req = **$6,367,375**.

## Streamlit pages

`streamlit run app.py` opens two pages via `st.navigation` (sidebar):

- **Step 1 · Portfolio** (`src/demo_page/portfolio_app.py`) — enter the book, Fetch and compute, inspect lots / underlyings / per-currency metrics.
- **Step 2 · Methods** (`src/demo_page/method_app.py`) — choose a method from the dropdown (currently only `M1_GS_1806`). The page uses the in-session step-1 result, or you can load the latest saved snapshot under `data/outputs/`. It does not re-fetch market data just to apply the rule.

On the M1 result view, directly below **M1 IM totals by trading currency**, a prominent section titled **non-FX-adjusted_Combined_Req** compares Combined Requirement (sum of per-name Default_Margin_Req) with that currency’s GMV (`Σ|signed_mv|`) and NMV (`Σ signed_mv`), as values and percentages, and lists each name’s IM vs its signed_mv (percentage = IM / |signed_mv|). The same comparison is on the Excel sheets `non-FX-adjusted_Combined_Req` and `Combined_Req_per_name`. Excel download is on the Methods page.


---
# v2 additions: Method_2_CITI_19, 90-day metrics, and Compare

This short note is appended after the existing appendices. The handwritten prefix (including the spelling “Demostrative”) is unchanged.

Step 1 now accepts an optional **Industrial** free-text column (Ticker, Q, Side, Market, Industrial) and computes **ADV90**, **S_Lq_Days90**, and **HV90** with the same conventions as the 20/60 windows (ADV90 needs at least 72 valid volume days; HV90 is 90 log returns, sample stdev ddof=1, times √252). History lookback is 150 trading days so the 90-day window can form.

**Method_2_CITI_19** (dropdown `M2_CITI_19`) is implemented independently under `src/rule_match/method_2_citi_19/` from the desensitized math in `rules/Method_2_CITI_19/M2.md`. It does not import Method 1. IM stays in the listing currency (USD / HKD / CNY); there is no FX total. The packaged same-currency base, add-ons on full notional \(V_i\) / \(G\) (no \((1-\text{base\_rate})\) scaling), small-cap multiplier (endpoints step up), and industry insurance scheme (`ind_null` vs a flat 10% when every Industrial is blank) are documented in that rule file.

`streamlit run app.py` now has three pages: **Step 1 · Portfolio**, **Step 2 · Methods** (detailed composition of the selected method), and **Step 3 · Compare** (Combined_Req and Combined_Req/GMV only, one themed card per implemented method). JPM and other methods are still not implemented.
---
# v3 additions: Qty and Weight tweak workspaces

This short note is appended after the existing appendices. The handwritten prefix (including the spelling “Demostrative”) is unchanged. This folder is `Cal_IM_beta_v3`, copied from `Cal_IM_beta_v2`; the v1 and v2 folders are not modified.

After Step 1 has fetched and locked a book, **Step 4 · Qty** and **Step 5 · Weight** let the user fine-tune positions locally and watch M1 and M2 Combined_Req / securities GMV update immediately. Market data is not re-fetched on these pages. Qty and Weight are fully isolated (separate session state; no auto-conversion). Long/short is the sign of qty or weight. Tweaking one name does not rebalance the others. Cash in Weight mode is an accounting residual only (`w_long − w_short + w_cash = 1`) and is not included in IM or in the GMV denominator.

`streamlit run app.py` now has five pages: **Portfolio**, **Methods**, **Compare**, **Qty**, and **Weight**. A locked book can be rebuilt in memory with `get_portfolio.rebuild_portfolio_from_quantities` (new signed shares, size-dependent metrics only). JPM and other broker methods are still not implemented.

---
# v4.1 addition: Method_3_JPM_2309

**Method_3_JPM_2309** (dropdown `M3_JPM_2309`) is implemented independently under `src/rule_match/method_3_jpm_2309/` from the desensitized math in `rules/Method_3_JPM_2309/M3.md` (sections through FX; Worked calculation and Parameters to confirm before quoting are not encoded). It does not import Method 1 or Method 2.

On the current cash/linear equity book: baseline \(B_i=b_i|E_i|\) with CN ±15% and HK/US/GB/CA ±10%; additive factor grids (liquidity ADV20 days, ownership, side-weighted USD market-cap, portfolio HV, lean, net issuer/industry, CN country only); per-name cap \(K_i=|E_i|\) and 50%/Max stress fallbacks; portfolio stress floor (spot + issuer default/rally; vol/rates P&L = 0); FX add-on on non-margin sleeves is \(R_{FX}=f_c|NMV|\) in local currency from the schedule (HKD 3%, CNY 8%); an explicit rate in `config.FX_RATES_TO_MARGIN` is optional and only used for the margin-currency equivalent (no invented FX). Combined_Req is reported per trading-currency sleeve like M1/M2. Step 3 Compare shows three cards.

---
# v4.1 addition: Method_4_CS_CLSA

**Method_4_CS_CLSA** (dropdown `M4_CS_CLSA`) is implemented independently under `src/rule_match/method_4_cs_clsa/` from `rules/Method_4_CS_CLSA/M4.md`. It does not import Methods 1–3.

Per trading-currency sleeve: unhedged base by `parent_country` (HK/US/GB/CA 15%, CN 22.5%); volatility / liquidity (ADV90) / concentration / market-bias add-ons on **unhedged residual** quantities only; per-line rate capped at 100%. Manual DR hedge via Excel columns `DR_hedge_flag`, `DR_pair_id`, `DR_leg`, `DR_ratio` (no auto-detection; same-ticker long/short is never a DR hedge). Same-currency pair charge enters `IM_c`; cross-currency pair charge is kept in USD when both legs have `FX_perUSD` (local per 1 USD). No standalone FX add-on. Names outside {HK,US,GB,CA,CN} are flagged and excluded (no invented tier). Step 3 Compare shows four cards (M4 primary `#9a3412`).
