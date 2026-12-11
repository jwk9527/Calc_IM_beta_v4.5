# Calc_IM_beta_v4.4

股票组合初始保证金（Initial Margin, IM）计算工具。Step 1 先准备组合数据（内置取数或导入 Excel），再在 Step 2–4 套用各券商 method，查看并比较 Combined_Req。

**多空轧差（项目层面）：** 无特殊规定，不对相同股票做多空轧差；具体办法最终由各 method 内部规定。

> 数据层面的说明：内置取数会把同一 `canonical_id` 的多笔 lot 汇总为一行，写入 `underlyings`；逐笔仓位保留在 `lots`。M1 读取的是 `lots`（见第二部分）。

---

# 第一部分：程序操作

## 1. 安装与启动

项目用 `requirements.txt` 管理依赖，可用 uv 建环境：

```bash
cd Calc_IM_beta_v4.4
uv venv
source .venv/bin/activate
uv pip install -r requirements.txt
streamlit run app.py
```

也可以用 `python3 -m venv .venv` + `pip install -r requirements.txt`。

运行测试：

```bash
uv run pytest        # 或 python -m pytest
```

命令行（可选）：

```bash
# 内置取数（--book 为 CSV：ticker, quantity, side，可选 market, industrial）
python run_portfolio.py --as-of 2026-11-20 --book samples/sample_book.csv

# 从组合 Excel 离线载入（不调用行情接口）
python run_portfolio.py --portfolio-excel samples/portfolio_list_template.xlsx --no-snapshot
```

## 2. 页面总览

`streamlit run app.py` 左侧导航有四个页面：

| 导航 | 页面 | 作用 |
| --- | --- | --- |
| Step 1 | Portfolio | 载入组合：内置取数（Live fetch）或导入组合 Excel |
| Step 2 | Methods | 选一个 method，查看逐腿 / 逐名的 IM 构成 |
| Step 3 | Compare | 同一组合上比较全部 method 的 Combined_Req 与 Combined_Req / GMV |
| Step 4 | Qty | 在锁定的组合上本地调整 signed qty，观察各 method 的变化 |

Step 2–4 都使用 Step 1 已载入的组合，不会重新取行情。如果当前会话还没有 Step 1 结果，这些页面会提示先去 Portfolio 页，并可以从 `data/outputs/` 下已保存的 snapshot 中选择一个载入（**Load snapshot**）。

市值按上市地交易币种（`trading_currency`：USD / HKD / CNY）记录，Step 1 不做 FX 换算。

## 3. Step 1 · Portfolio

页面顶部 **Input mode** 可选 **Live fetch** 或 **Import Excel**。

### 3.1 Live fetch（内置取数）

1. 左侧边栏 **Valuation**：
   - **As-of date**：估值日，默认今天往前 10 天。实际使用的是该日或之前最近的交易日（`used_as_of`）。
   - **Force refresh (ignore history cache)**：勾选后忽略 `data/cache/` 中的历史行情缓存。
2. **Positions** 表逐行填写：

   | 列 | 说明 |
   | --- | --- |
   | `ticker` | 代码，如 `AAPL` / `AAPL.US`；`00700.HK` / `0700.HK`；`000001.SZ` / `600519.SH` |
   | `quantity` | 股数（非负） |
   | `side` | `long` / `short` |
   | `market` | `US` / `HK` / `CN`，可空（代码后缀已能识别市场时） |
   | `industrial` | 行业，可空 |

   表中预置了一组示例持仓，可直接修改或增删行。
3. 点击 **Fetch and compute**。程序回看约 180 个日历日的历史行情，计算 `close`、ADV20/60/90、HV20/60/90、市值、股本等标量；单个 ticker 失败不影响其余持仓。
4. 每次取数会在 `data/outputs/<时间戳>_asof_<日期>/` 保存 snapshot，并在同目录写出 `portfolio_list.xlsx`。

关于 `market`：带交易所后缀的代码以**上市地**为准。例如 `981.HK` 填 `market=CN` 时，`market` 仍为 `HK`，填入的 `CN` 写入 `parent_country`。

### 3.2 Import Excel

1. 上传 `portfolio_list.xlsx`，点击 **Load Excel into book**，不调用行情接口。
2. 可先点 **Download empty/template portfolio_list.xlsx** 下载模板（`samples/portfolio_list_template.xlsx`）。列说明见 `samples/portfolio_list_columns.md`，完整列样例见 `samples/1204_test_portfolio_full_cols.xlsx`。
3. Excel 需包含 `portfolio` 表（每个净标的一行）和 `meta` 表。导入按表头名称匹配列，列顺序不同也能读取。
4. 列布局：

   | 列 | 内容 |
   | --- | --- |
   | A–Y | Step 1 固定列：`ticker` … `parent_country`（含 `signed_shares`、`close`、`adv20/60/90`、`hv20/60/90` 等） |
   | Z | `FX_perUSD`（1 USD 对应的原币数量） |
   | AA–AD | `DR_hedge_flag`、`DR_pair_id`、`DR_leg`、`DR_ratio` |
   | AE–AG | M5 可选输入 |
   | AH–AY | M6 可选输入 |
   | AZ–BG | 诊断列（`status`、`error` 等） |

   Excel 导入按行读取：每一行同时写成一条 lot 和一条 underlying。

### 3.3 结果展示

载入后页面依次显示：

- **Book status**：Lots ok、Lots failed、Trading currencies、Requested as-of，以及 Book source（`live_fetch` / `excel_import`）。失败的 lot 会单独列出。
- **Portfolio list · columns A–Y**：每个净标的一行，列和顺序与导出 Excel 的 A–Y 相同。选中表格复制，或展开 **Copy A–Y as tab-separated text (paste into Excel)** 复制 tab 分隔文本，可直接粘贴到 Excel 测试名单。
- **Lots**：逐笔持仓，含 `lot_id`、`input_ticker`、`canonical_id`、`side`、`signed_shares`、行情与指标。
- **Underlyings**：按 `canonical_id` 汇总后的净标的。下方可展开查看股本与市值的数据来源。
- **Portfolio metrics by trading currency**：按交易币种分别给出 LMV、SMV、GMV、NMV、加权市值、加权波动率、`P_neutrality`，不计算跨币种合计。
- 可展开的 **Notes and data-source caveats** 与 **Parameters and formulas used**。
- **Save concise portfolio Excel**：**Download portfolio_list.xlsx** 下载只含标量的组合 Excel（历史日线不写入）。

载入完成后，可前往 **Methods** / **Compare** 套用规则，或到 **Qty** 调整数量。

## 4. Step 2 · Methods

- 顶部 **Method** 下拉框可选 `M1_GS_1806`、`M2_CITI_19`、`M3_JPM_2309`、`M4_CS_CLSA`、`M5_HSB_2025`、`M6_BNP_2025`。
- 每个 method 都有 **Download Excel (…)** 下载结果工作簿，以及 **Save snapshot with this … run** 保存 snapshot。
- 选择 `M1_GS_1806` 时页面显示：
  - 逐腿结果表：`lot_id`、`canonical_id`、市场类别、`residual_side`、`Market_Value`、`adv60`、`L_days`、`MDR_rate`、`MDR_amount`、各段 LR、`LR_ttl`、`Boxed`、`Default_Margin_Req`、`IM_pct_of_MV` 等。
  - **M1 IM totals by trading currency**：每个币种的 `Market_Value_total`、`MDR_total`、`LR_ttl_total`、`Boxed_total`、`Default_Margin_Req`；如可折算，另显示 USD total IM（Σ IM_c / FX_perUSD）。
  - **USD IM composition (waterfall)**：三栏瀑布图。左栏为组合 GMV (USD) 与 IM (USD)；中栏把 IM 拆成按 `canonical_id` + 方向划分的前 10 个 segment 加 Others，横轴 `+ticker` 表示多头、`−ticker` 表示空头，点击某个 segment 可选中；右栏显示所选 segment 的 Base (MDR)、Liquidity、Boxed-Paired 构成。USD = 原币 / `FX_perUSD`。
  - **non-FX-adjusted_Combined_Req**：按币种显示 Combined_Req、GMV、Combined_Req / GMV、NMV、Combined_Req / NMV，以及逐腿的 IM / |signed_mv|。
  - 可展开的 **M1_GS_1806 parameters used** 和 **M1 notes**。

## 5. Step 3 · Compare

- 在同一 Step 1 组合上分别运行全部已实现的 method。
- **Combined_Req by trading currency**：六个 method 卡片以 2×3 排列，按交易币种列出 Combined_Req 与 Combined_Req / GMV。
- **USD IM totals (Σ currency Combined_Req / FX_perUSD)**：各 method 的分币种 Combined_Req 按该币种的 `FX_perUSD` 折成 USD 后相加。`FX_perUSD` 缺失、无效或同一币种内不一致的币种不计入，并给出说明。

## 6. Step 4 · Qty

- 对锁定的组合按 `canonical_id` 调整 `signed_qty`（正数为多头，负数为空头），不重新取行情。
- 调整方式：直接编辑表格中的 **Signed qty**，或在 **Selected name** 中选一个标的后点击 **▲ +100** / **▼ −100**。
- **符号锁定**：调整后的数量不能改变锁定组合中的初始方向。初始多头保持 ≥ 0，初始空头保持 ≤ 0，初始为 0 的保持 0；越界的输入会被截回边界并提示。
- 下方 **Combined_Req / GMV** 显示调整后各 method 的卡片。调整只在本页生效，不改写 Step 1 的组合。

---

# 第二部分：各 method 的计算

目前只有 **M1** 已审核，下面只写 M1。M2–M6 暂不展开。

M1 的内部规则见 `rules/Method_1_GS_1806/M1.md`，参数见 `src/rule_match/method_1_gs_1806/config.py`，计算见同目录 `engine.py`。

## M1_GS_1806

### 输入

- M1 读取配对前的逐笔仓位 `portfolio.lots`（`lots` 为空时才回退到 `underlyings`）。MDR 和 LR 按每条原始腿计算后相加，MDR 费率按该腿自身的多空方向取。
- 腿的市值 \(V_i = |Q_i| \times close\)，`close` 为 `used_as_of` 的不复权收盘价，单位为上市地交易币种。

### 总公式

$$
M_{\mathrm{IM}} = M_{\mathrm{MDR}} + M_{\mathrm{LR}} + M_{\mathrm{Boxed}}
$$

费率分母为该范围内配对前的原始 GMV，\(G=\sum_i V_i\)。

### 1. 基础保证金（MDR）

| `market` | 市场类别 | 多头 MDR | 空头 MDR |
| --- | --- | ---: | ---: |
| US | CoreMarket | 25% | 20% |
| HK | CoreMarket | 30% | 30% |
| CN（A 股） | NewMarket | 35% | 35% |

其他 `market` 会报错，该腿不计算 IM。

### 2. 流动性附加项（LR）

- \(L = |Q| / \mathrm{ADV}_{60}\)，按该腿自己的股数和 `adv60` 计算。
- \(L \le 1\) 时 LR 为 0；\(L > 1\) 时：

$$
\mathrm{LR}=\frac{V}{L}\left[
k[\min(L,b)-1]_+^{3/2}
+30\%\bigl(\min(L,30)-\min(L,b)\bigr)
+100\%[L-30]_+
\right]
$$

  - CoreMarket：\((b,k)=(10,\ 3\%)\)
  - NewMarket：\((b,k)=(5,\ 6\%)\)
- `adv60` = 0 时，该腿 LR = 100% × 该腿市值。`adv60` 为空白、负数或非法时，该腿 LR 和 IM 留空并报错，不当作 0。

### 3. 配对附加项（Boxed Pairs）

$$
M_{\mathrm{pair}} = r_H V_{H,L} + 30\%\,V_{E,S}
$$

- \(V_{H,L}\)：已对冲多头市值；\(V_{E,S}\)：超额空头市值。已对冲空头和超额多头的配对附加为 0。
- **同一证券**：按 `canonical_id` 分组，\(q_H=\min(q_L,q_S)\)，\(r_H = 2\%\)；超额空头 \(q_S-q_H\) 收 30%。
- **普通股与对应 ADR**：使用 `DR_hedge_flag`、`DR_pair_id`、`DR_leg`、`DR_ratio`。有效条件是同一 `DR_pair_id` 下恰好两个不同的 `canonical_id`，一腿 `ORD`、一腿 `DR`，方向相反，`DR_ratio > 0`（1 份 ADR 对应的普通股股数）。先换成普通股等效数量，\(r_H = 5\%\)。
- 顺序：先做同一证券配对，剩余数量再做 DR 配对。
- Boxed 附加记在产生该费用的腿上，计入该腿的 `trading_currency`。

### 4. 币种与汇率

- 每条腿的 MDR、LR、Boxed 都按该腿的上市地交易币种计算，并按币种汇总输出。
- `FX_perUSD` 定义为 **1 USD 对应的原币数量**；USD 留空时按 1 处理。
- USD total IM \(=\sum_c \mathrm{IM}_c / \mathrm{FX\_perUSD}_c\)。非 USD 币种的 `FX_perUSD` 缺失、无效或同一币种内不一致时，该币种不计入 USD 合计，并给出说明。
