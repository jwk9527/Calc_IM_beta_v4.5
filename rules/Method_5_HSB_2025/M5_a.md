# M5_HSB2025_a | 多空股权组合保证金

范围为 §1.2.2–§1.5 的相关定义、§2.1 计提框架及 §2.2–§2.8 的计算规则。试算输入限于原表列明的市场。 [12091000 review 1]

## 1. 组合计提资格与汇总（§1.2.2–§1.5、§2.1）

记 $([x]_+=\max(x,0))$。$(P_i)$ 为第 \(i\) 笔仓位的非负 Position MV，\(G_i\) 为 Position GMV，\(s_i\) 为方向（多头 \(+1\)，空头 \(-1\)）。金额统一以基准币种表示，默认 USD，ISDA MA 可另行指定。非基准币种金额使用 HSB 善意且商业合理地确定的当时即期汇率折算。

| 转入 Uncovered Product 的条件 | 转出的敞口 |
|---|---|
| 单笔股权仓位超过组合 GMV 的 10% | $([P_i-0.10\,\mathrm{EquityPortfolioGMV}]_+)$ |
| 单发行人净市值超过 Net Equity 的 50% | $([\mathrm{IssuerNetMV}_j-0.50\,\mathrm{NetEquity}]_+)$，其中净市值和 Net Equity 取 §1.2.2 的合同口径 |
| HSBC 善意地有理由认为同一证券的跨服务商持仓超过其已发行股份的 3%，已要求披露，且客户在 2 个营业日内未披露 | 该证券的整个仓位。披露违约后持续适用，即使持仓比例随后降至门槛以下 |
| 市值低于 USD 250m 的发行人所对应仓位，其 Position MV 合计超过组合 GMV 的 15% | 令 $(S=\sum_{i\in\mathcal L}P_i)$，其中 $(\mathcal L)$ 为符合该市值条件的仓位。若 $(S>0)$，各仓位转出 $((P_i/S)[S-0.15\,\mathrm{EquityPortfolioGMV}]_+)$ |

---

3% 检查覆盖现金头寸、swap、期权和 CFD。§1.3 下，HSB 可通知客户后酌情实施或调整逐仓保证金，多头最高 100%，空头由 HSB 单方决定。多个转出条件同时触发时的顺序、§1.2.2 发行人超额如何映射至仓位，以及 Net Equity 和净空头的适用细节待合同定义确认。

普通多空股权规则适用于分配至 §2 的敞口。Equity Pairs、CB Strategies 和逐仓计提适用各自规则。若 HSB 认定 Country of Risk 与主要上市地不同，可采用前者对应的费率。

对按子组合 $(S_k)$ 计算的保证金项目金额 $(M_k)$，分摊至其中的仓位 $(i)$：

$$
M_{ik}=M_k\frac{G_i}{\sum_{h\in S_k}G_h}.
$$

逐仓计算的项目直接归属对应仓位。FX Margin 按各非基准币种的总敞口分摊给对该币种有敞口的仓位及余额。令 $(A_i)$ 为按 §2 归属至仓位 $(i)$ 的全部金额，则该仓位封顶后：

$$
M_i^{\mathrm{cap}}=\min\{A_i,\ G_i\,r_i^{\mathrm{cap}}\},
$$

其中 $(r_i^{\mathrm{cap}})$ 为适用的 Equity Margin Rate Cap。总保证金为整个 Scheme 下各计提路径的应计金额与附加项之和（以基准币种计量）。FX Margin 的计算公式、单仓上限费率及封顶差额的处理待后续条款确认。

## 2. 基础保证金（§2.2–§2.3）

按下表的 Country Group $(g)$ 分组，在组内计算多头市值 $(L_g)$ 和空头市值的绝对金额 $(S_g)$：

$$
\begin{aligned}
\mathrm{MNV}_g &= \min(L_g,S_g),&
\mathrm{DV}_g &= |L_g-S_g|,\\
M^{\mathrm{neutral}}_g &= 2\,\mathrm{MNV}_g\,r^{\mathrm{neutral}}_g\,d_g,&
M^{\mathrm{directional}}_g &= \mathrm{DV}_g\,r^{\mathrm{directional}}_g.
\end{aligned}
$$

$(2\,\mathrm{MNV}_g)$ 同时计入对冲部分的多头腿与空头腿。基础保证金为各组两项金额之和。

| 市场 | Country Group | Country of Risk（按 §2.2–§2.3 原表） | 中性费率 | 方向费率 |
|---|---|---|---:|---:|
| 发达 | DEV | Australia, Austria, Belgium, Canada, Denmark, Finland, France, Germany, Hong Kong, Ireland, Italy, Japan, Luxembourg, Netherlands, New Zealand, Norway, Singapore, Spain, Sweden, Switzerland, UK, USA | 8.5% | 11% |
| 新兴 | APAC | China, India, Indonesia, Philippines, South Korea, Taiwan, Thailand, Vietnam | 8.5% | 11% |
| 新兴 | MEA | Bahrain, Israel, Jordan, Kuwait, Lebanon, Malaysia, Oman, Qatar, Saudi Arabia, South Africa, Turkey, UAE | 10% | 11% |
| 新兴 | LATAM | Argentina, Brazil, Chile, Colombia, Mexico, Peru | 10% | 11% |
| 新兴 | CEE | Czech Republic, Greece, Hungary, Poland, Portugal, Slovenia, Slovak Republic | 10% | 13% |

当 \(\mathrm{MNV}_g>0\) 时，最大仓位比例 \(p_g\) 与中性费率折扣因子 \(d_g\) 为：

$$
p_g=\frac{\max_{i\in E_g} P_i}{2\,\mathrm{MNV}_g},
\qquad
d_g=
\begin{cases}
0.50 & p_g<15\%,\\
0.75 & 15\%\le p_g<30\%,\\
1.00 & p_g\ge30\%.
\end{cases}
$$

\(E_g\) 为参与最大仓位比例计算的仓位。未拆分的指数、ETF 和单位信托计入 MNV，排除在 \(E_g\) 之外。若进行成分拆分，成分股同时参与两项计算。若 \(\mathrm{MNV}_g=0\)，中性保证金为零，无需求 \(p_g\)。若 \(\mathrm{MNV}_g>0\) 且 \(E_g\) 为空，原文未给出折扣档位，待确认。

**当前实施假设（ETF）**。所有 ETF 均在调用 M5 前完成成分股拆分。输入组合仅包含拆分后的成分股敞口，原 ETF 整笔敞口不传入 M5。成分股同时纳入 MNV 和 Largest Position % 的计算。

## 3. 行业集中度附加项（§2.4）

仅适用于发达市场。令 \(\mathrm{DGMV}\) 为发达市场仓位总 GMV，\(\mathrm{SGMV}_s\) 为其中行业 \(s\) 的 GMV：

$$
M^{\mathrm{sector}}_s=[\mathrm{SGMV}_s-0.25\,\mathrm{DGMV}]_+\,r_s.
$$

| Industry Sector | \(r_s\) |
|---|---:|
| Consumer Non-Cyclical, Diversified, Industrial, Utilities | 0% |
| Communications, Consumer Cyclical | 6% |
| Basic Materials, Energy, Financial, Technology | 9% |

## 4. 国家集中度附加项（§2.5）

仅适用于新兴市场。令 $(\mathrm{CGMV}_c)$ 为风险国家 \(c\) 的 GMV，$(\mathrm{CG\text{-}GMV}_{g(c)})$ 为该国**按本节费率表归组**后所属 Country Group 的 GMV：

$$
M^{\mathrm{country}}_c=[\mathrm{CGMV}_c-0.25\,\mathrm{CG\text{-}GMV}_{g(c)}]_+\,r_c.
$$

| Country Group | Country of Risk | \(r_c\) |
|---|---|---:|
| APAC | South Korea, Taiwan | 0% |
| APAC | Indonesia, Malaysia, Thailand | 3% |
| APAC | China, India | 8% |
| APAC | Philippines, Vietnam | 12% |
| CEE | Czech Republic, Hungary, Poland | 0% |
| CEE | Slovakia, Slovenia | 6% |
| CEE | Portugal | 12% |
| CEE | Greece | 20% |
| LATAM | Brazil, Chile, Mexico | 3% |
| LATAM | Argentina, Colombia, Peru | 7% |
| MEA | South Africa | 0% |
| MEA | Israel | 7% |
| MEA | Saudi Arabia, Turkey | 16% |
| MEA | Jordan, Kuwait, Lebanon, Qatar | 24% |
| MEA | Bahrain, Oman, UAE | 36% |

Malaysia 按各节原表处理，基础保证金归 MEA，国家集中度附加项归 APAC。

## 5. 单仓波动率附加项（§2.6）

适用于发达及新兴市场，逐仓计提。以 \(\sigma_i\) 表示年化波动率：

$$
M^{\mathrm{vol}}_i=P_i\min\{0.40[\sigma_i-0.50]_+,\ 0.20\}.
$$

**原文数据口径**为 Bloomberg 52 周波动率（BBG_52周波动率）。**当前试算口径**为近 90 个交易日对数日收益率的样本标准差乘 \(\sqrt{252}\)：

$$
\sigma^{(90)}_i=\sqrt{252}\,\operatorname{sd}_{90}\!\left(\log\frac{C_{i,t}}{C_{i,t-1}}\right),
$$

其中 $(C_{i,t})$ 为试算所用日收盘价。

## 6. 发行人集中度附加项（§2.7）

适用于发达及新兴市场。令 $(Issure_j)$ 为组合中参考发行人 $(j)$ 的仓位集合。同一发行人的多空市值先按方向净额计算$(NetMarketValue, N_j)$，再取绝对值加总作为$(T)$用于计算占比：

$$
N_j=\sum_{i\in I_j}s_iP_i,\qquad
T=\sum_j|N_j|,\qquad
w_j=\frac{|N_j|}{T}\quad(T>0).
$$

$$
\begin{aligned}
k_j&=\begin{cases}1,&N_j>0,\\2,&N_j\le0,\end{cases}\\
m_j&=\min\!\left\{k_j,\ k_j\frac{[w_j-0.07]_+}{0.50-0.07}\right\}.
\end{aligned}
$$

$(B_j)$ 为该发行人各仓位归属的 **§2.2–§2.6 五项金额之和**，包括中性、方向、行业集中度、国家集中度及单仓波动率。发行人附加项及其单仓分摊额为：

$$
M^{\mathrm{issuer}}_j=B_jm_j,\qquad
M^{\mathrm{issuer}}_i=M^{\mathrm{issuer}}_j\frac{G_i}{\sum_{h\in I_j}G_h},\quad i\in I_j.
$$

ps. 当 $(T=0)$ 时，所有发行人自身的净市值均为零，$(w_j)$ 为 $(0/0)$，HSB似乎未规定该情形的处理。

§2.7 的 50% 是附加项达到乘数上限的占比，所用分母为 \(T\)。

§1.2.2 的发行人超额测试使用 Net Equity。

## 7. 单仓流动性附加项（§2.8）

适用于发达及新兴市场，逐仓计提。令 $(q_i)$ 为带方向的仓位股数，$(\mathrm{OS}_i)$ 为已发行股份数，$(\mathrm{LV}_i)$ 为 Liquidation Volume：

$$
M^{\mathrm{liq}}_i=P_i[\mathrm{LV}_i-0.5]_+\,r_i^{\mathrm{liq}}.
$$

| 条件 | $(r_i^{\mathrm{liq}})$ |
|---|---:|
| $(\mathrm{LV}_i\le0.5)$ | 0% |
| $(\mathrm{LV}_i>0.5)$，且 $(\lvert q_i\rvert\le0.05\,\mathrm{OS}_i)$ | 3% |
| $(\mathrm{LV}_i>0.5)$，且 $(\lvert q_i\rvert>0.05\,\mathrm{OS}_i)$ | 5% |

**原文数据口径为 Bloomberg 30 日窗口 DTV。当前试算口径** (12091000)

使用近 90 个交易日平均日成交股数 $(\mathrm{DTV}^{(90)}_i)$，并按股数口径近似清算量：

$$
\mathrm{DTV}^{(90)}_i=\frac1{90}\sum_{t=1}^{90}V_{i,t},
\qquad
\mathrm{LV}^{(90)}_i=\frac{|q_i|}{\mathrm{DTV}^{(90)}_i}.
$$

$(V_{i,t})$ 为日成交股数。

上述清算量公式与多空统一按股数绝对值计量均为试算口径。衍生品股数换算及 DTV 缺失或为零时的处理待确认。

原规则注释：

- DTV: BBG Feild "VOLUME_AVG_30D"
- %chg 1y high: "CHG_PCT_HIGH_52WEEK"/100
- %chg 1y low: "CHG_PCT_LOW_52WEEK"/100 (p24)
  

---


- MV: Q*Spot_Price, then convert in to BASE CURRENCY
- Net Currency Position: "Each of which (non base Currency position) shall consittute a separate currency position...will attract an incremental margin requirement" 
- please see in M5b