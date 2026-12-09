# 组合表 Excel（`portfolio_list.xlsx`）列说明 — Calc_IM_beta_v4.2

- Format id：`Calc_IM_beta_v4.1_portfolio_list`（沿用，未改；导入时不因列顺序报错）
- 工作表：
  - `portfolio`：每个**净标的**一行（不是每笔 lot），只有标量。
  - `meta`：`format`、`requested_as_of`、`note`、`currencies`、`mixed_currency`，以及可选的组合级参数 `Net_Equity`、`M5_stress_flag`（别名 `stress_enabled`）、`base_currency`（M6 基准币，默认 USD）。
- 列顺序由 `src/get_portfolio/portfolio_excel.py` 的 `PORTFOLIO_COLUMNS` 决定（由 `PORTFOLIO_COLUMN_GROUPS` 按组拼接）。**导入按表头名称映射**，旧版列顺序（例如 DR_* 在 FX 之前、M5/M6 列缺失）仍可读取；缺失的可选列按默认值处理。
- 模板：`samples/portfolio_list_template.xlsx`（仅表头）；完整列样例：`samples/1204_test_portfolio_full_cols.xlsx`（A–Y 及原有 Z 以后的值来自 1204 组合样本 `data/outputs/sample_pre_m5m6.xlsx`）。

表头底色（模板与样例中）：灰 = A–Y 固定；黄 = 共用 FX；蓝 = M4；绿 = M5；橙 = M6；浅灰 = 诊断。鼠标悬停表头可看到列组批注。

---

## 1. A–Y：Step-1 固定列（不改名、不改顺序、数据不变）

| 列 | 字段 | 含义 |
| --- | --- | --- |
| A | `ticker` | 输入代码 |
| B | `canonical_id` | 标准化代码（如 `09988.HK`、`AAPL.US`） |
| C | `market` | 市场（US / HK / CN …） |
| D | `exchange` | 交易所（US / HKEX / SH / SZ …） |
| E | `exchange_region` | 交易所地区（United States / Hong Kong / China …） |
| F | `trading_currency` | 交易币种（USD / HKD / CNY） |
| G | `industrial` | 行业（自由文本，可空） |
| H | `signed_shares` | 带方向股数（多头 +，空头 −） |
| I | `used_as_of` | 实际使用的行情日期 |
| J | `close` | 收盘价（本币） |
| K | `signed_mv` | 带方向市值 = signed_shares × close（本币） |
| L | `adv20` | 20 日平均**成交股数** |
| M | `adv60` | 60 日平均成交股数 |
| N | `adv90` | 90 日平均成交股数 |
| O | `hv20` | 20 日年化历史波动率（内部别名 `vol20`） |
| P | `hv60` | 60 日年化历史波动率（内部别名 `vol60`） |
| Q | `hv90` | 90 日年化历史波动率 |
| R | `shares_outstanding` | 总股本 |
| S | `mkt_cap` | 市值 |
| T | `mkt_cap_currency` | 市值币种 |
| U | `s_lq_days20` | 流动性天数 = \|signed_shares\| / ADV20 |
| V | `s_lq_days60` | 流动性天数 = \|signed_shares\| / ADV60 |
| W | `s_lq_days90` | 流动性天数 = \|signed_shares\| / ADV90 |
| X | `s_ownership` | 持股占比 = \|signed_shares\| / shares_outstanding |
| Y | `parent_country` | 风险国别（默认由上市市场推得，可手改；M4/M5/M6 用） |

---

## 2. Y 之后：按方法分组的新排列

| 列 | 字段 | 列组 | 填写方式 / 默认值 |
| --- | --- | --- | --- |
| **Z** | `FX_perUSD` | 共用 FX（M4 / M5 / M6） | 手工。1 USD 兑多少本币；USD 行留空 = 1。非美行留空 → M6 无法折算基准币（该行排除）；M5 仅影响非美袖折美元汇报 |
| **AA** | `DR_hedge_flag` | M4_CS_CLSA | 手工 0/1，默认 0（完全不对冲） |
| **AB** | `DR_pair_id` | M4_CS_CLSA | 手工；同一 id 连接 DR 与普通股两腿；留空 = 无配对 |
| **AC** | `DR_leg` | M4_CS_CLSA | `DR` 或 `ORD`；留空默认 |
| **AD** | `DR_ratio` | M4_CS_CLSA | 1 份 ADR/ADS 对应的普通股数；留空默认 |
| **AE** | `Net_Equity` | M5_HSB_2025 | 可选，组合级 Net Equity 的名称级回显；**优先读 meta 的 `Net_Equity`**，否则取第一行非空值；都缺 → 跳过 issuer-50% Net Equity 未覆盖测试 |
| **AF** | `Uncovered_3pct_flag` | M5_HSB_2025 | 可选 0/1，默认 0；=1 时该仓触发 3% 未覆盖口径 |
| **AG** | `M5_stress_flag` | M5_HSB_2025 | 可选 0/1，默认 0 → 压力乘数 k_t = 1；meta 的 `M5_stress_flag` / `stress_enabled` 优先 |
| **AH** | `channel` | M6_BNP_2025 | 可选；如 `PB` / `Swap`，推导 PB/Swap 渠道；含 FX/cash/forward 字样可标记 FX 现金腿 |
| **AI** | `pb_leverage_allowed` | M6_BNP_2025 | 可选；留空 → 用 config 中 B4 市场表的 PB 值 |
| **AJ** | `swap_leverage_allowed` | M6_BNP_2025 | 可选；留空 → 用 config 中 B4 市场表的 Swap 值 |
| **AK** | `m6_local_docs_status` | M6_BNP_2025 | 可选 PASS/FAIL/NA/UNKNOWN；FAIL → 融资不合格（fully margined） |
| **AL** | `m6_pb_custody_pledge_status` | M6_BNP_2025 | 可选；同上 |
| **AM** | `m6_is_issuer_affiliate` | M6_BNP_2025 | 可选 0/1；=1 → 融资不合格 |
| **AN** | `m6_long_sale_restricted` | M6_BNP_2025 | 可选 0/1；=1 → 融资不合格 |
| **AO** | `m6_is_suspended` | M6_BNP_2025 | 可选 0/1；=1 → 融资不合格 |
| **AP** | `m6_turnover_eligibility_status` | M6_BNP_2025 | 可选 PASS/FAIL/…；FAIL → 融资不合格 |
| **AQ** | `m6_financing_treatment` | M6_BNP_2025 | 可选 STANDARD / FULLY_MARGINED / CASE_BY_CASE；留空 = 由上述检查推导 |
| **AR** | `m6_override_margin_rate` | M6_BNP_2025 | 可选；fully margined 仓的保证金率，留空 = 100% |
| **AS** | `m6_int_maturity` | M6_BNP_2025 | 可选（年）；留空 = 1.0 年（0.5 < T ≤ 2 利率桶） |
| **AT** | `m6_rH` | M6_BNP_2025 | 可选；对冲部分费率，留空 = Other Issuers 19% |
| **AU** | `m6_rU` | M6_BNP_2025 | 可选；未对冲部分费率，留空 = Other Issuers 25% |
| **AV** | `m6_free_float` | M6_BNP_2025 | 可选；自由流通市值，用于发行人持仓占 min(mkt_cap, free_float) 的门槛；留空 → 该门槛 UNKNOWN（保留待判） |
| **AW** | `m6_is_major_index` | M6_BNP_2025 | 可选 0/1；=1 时在单仓 / Top5 集中度中豁免 |
| **AX** | `m6_is_fx_cash_leg` | M6_BNP_2025 | 可选 0/1；=1 时作为 FX/现金腿计入 C_c，不进股票篮子 |
| **AY** | `m6_em_income` | M6_BNP_2025 | 可选 0/1；=1 时发行人持仓门槛用 EM income 的 5%（否则 9%） |
| **AZ** | `status` | 诊断（Step-1） | ok / error |
| **BA** | `error` | 诊断（Step-1） | 行级错误信息 |
| **BB** | `adv20_error` | 诊断（Step-1） | ADV20 取数错误 |
| **BC** | `adv60_error` | 诊断（Step-1） | ADV60 取数错误 |
| **BD** | `adv90_error` | 诊断（Step-1） | ADV90 取数错误 |
| **BE** | `hv20_error` | 诊断（Step-1） | HV20 计算错误 |
| **BF** | `hv60_error` | 诊断（Step-1） | HV60 计算错误 |
| **BG** | `hv90_error` | 诊断（Step-1） | HV90 计算错误 |

分组一览：**Z** 共用 FX ｜ **AA–AD** M4 ｜ **AE–AG** M5 ｜ **AH–AY** M6 ｜ **AZ–BG** 诊断。共 59 列。

---

## 3. 六个方法各自需要的列

图例：**必需** = 缺失会导致该仓/该币种无法计算或被排除；**使用** = 参与计算，但缺失时有回退或记 0；**可选** = 手工输入，留空走默认。

### 3.1 A–Y 固定列的使用情况

| 列 | 字段 | M1_GS_1806 | M2_CITI_19 | M3_JPM_2309 | M4_CS_CLSA | M5_HSB_2025 | M6_BNP_2025 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A/B | `ticker` / `canonical_id` | 标识 | 标识 | 标识 | 标识 | 标识 | 标识 |
| C | `market` | 使用（市场规则 Core/New → MDR 费率） | 使用 | 使用（国家映射） | 使用（parent_country 回退） | 使用（国家回退） | 使用（B3 市场映射回退） |
| E | `exchange_region` | 展示 | — | 使用（国家映射） | 使用（回退） | 使用（回退） | 使用（B3 市场映射） |
| F | `trading_currency` | 分币种汇总 | 分币种汇总 | 分币种汇总 | 分币种；跨币种 DR 判断 | 分币种 | **必需**（折算基准币 / 外汇敞口） |
| G | `industrial` | — | 使用（行业） | 使用（行业集中度） | — | 使用（行业） | 使用（行业；FX 腿识别辅助） |
| H | `signed_shares` | 使用（\|Q\|、方向） | 使用 | 使用 | 使用（DR 配对数量） | 使用 | 使用（方向；流动性天数） |
| I | `used_as_of` | 展示 | 展示 | 展示 | 展示 | 展示 | 展示 |
| J | `close` | 使用（市值 = \|Q\| × close） | 展示 | 展示 | 使用（DR 配对价格 / 未对冲 IM） | 展示 | 使用（美股 < 1 USD 检查） |
| K | `signed_mv` | — | 使用（V） | 使用（E） | 使用 | 使用 | 使用（v_i） |
| L | `adv20` | — | — | **使用（流动性天数）** | — | — | — |
| M | `adv60` | **使用（流动性天数）** | — | — | — | — | — |
| N | `adv90` | — | **使用（流动性天数）** | — | **使用（流动性附加）** | **使用（流动性附加）** | **使用（流动性附加）** |
| O | `hv20` | — | — | — | — | — | — |
| P | `hv60` | — | — | — | — | — | — |
| Q | `hv90` | — | **使用（波动率附加）** | **使用（波动率窗口，可配置）** | **使用（波动率附加）** | **使用（波动率附加）** | — |
| R | `shares_outstanding` | — | — | 使用（持股占比） | — | 使用（流动性附加） | — |
| S/T | `mkt_cap` / `mkt_cap_currency` | — | 使用（市值权重 r） | 使用（规模 / 集中度） | — | 使用（小发行人桶） | 使用（发行人持仓门槛） |
| U | `s_lq_days20` | — | — | 使用（与 \|Q\|/ADV20 核对） | — | — | — |
| V | `s_lq_days60` | 使用（流动性天数，空则重算） | — | — | — | — | — |
| W | `s_lq_days90` | — | 使用 | — | — | — | — |
| X | `s_ownership` | — | — | 使用（持股占比附加） | — | — | — |
| Y | `parent_country` | — | — | — | **使用（国家层级费率）** | 使用（国家） | 使用（市场 / EM 判断） |

说明：`hv20`（O）、`hv60`（P）、`adv60`（M，除 M1 外）等保留在固定块中，用于 Step-1 检查和组合层面的加权波动率（`P_LS_weighted_vol_*`）。`D exchange` 仅为标识。

### 3.2 Y 之后的手工 / 可选列

| 方法 | 使用的 Y 之后列 | 必需 / 可选 |
| --- | --- | --- |
| **M1_GS_1806** | 无 | — |
| **M2_CITI_19** | 无 | — |
| **M3_JPM_2309** | 无 | — |
| **M4_CS_CLSA** | `FX_perUSD`（Z）；`DR_hedge_flag`（AA）、`DR_pair_id`（AB）、`DR_leg`（AC）、`DR_ratio`（AD） | 全部可选。DR_* 默认 0 / 空 = 完全不对冲；`FX_perUSD` 仅跨币种 DR 配对需要，缺失则该配对按未对冲处理 |
| **M5_HSB_2025** | `FX_perUSD`（Z）；`Net_Equity`（AE）、`Uncovered_3pct_flag`（AF）、`M5_stress_flag`（AG） | 全部可选。压力默认关（k_t=1）；`Net_Equity` 缺失 → 跳过 issuer-50% 测试；`FX_perUSD` 仅用于非美袖折美元汇报 |
| **M6_BNP_2025** | `FX_perUSD`（Z）；`channel`…`m6_em_income`（AH–AY，共 18 列） | `FX_perUSD`：非基准币行**必需**（缺失 → 该行排除，不编造汇率）；AH–AY 全部可选，留空走 config 默认（rH/rU = 19%/25%，期限 1 年，资料缺失 → UNKNOWN 保留待判） |

---

## 4. 数据来源与规则常数

- **持仓与市场量价（A–Y）**：由 Step-1 抓取 / 计算后写入组合 Excel；程序内部回看约 180 个交易日推导 ADV / HV，日线**不写入**本文件。
- **Y 之后手工列**：由用户在 Excel 中填写；留空即默认。
- **费率表与规则常数**：内嵌在各方法的 `src/rule_match/method_*/config.py`（如 M5 中性 / 方向 / 行业 / 国家费率、Uncovered 门槛；M6 的 B4 市场表 PB/Swap、流动性表、FX/IR 档位、rH/rU 默认值等）。`rules/` 下的规则书 markdown 仅供对照，**运行时不解析**。
- 数量调整（Step 4）只改 `signed_shares`；市场标量保持锁定。`signed_shares` 的替代写法：`quantity` + `side`（long / short）。
