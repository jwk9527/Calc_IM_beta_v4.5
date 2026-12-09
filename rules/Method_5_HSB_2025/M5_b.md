# M5_HSB2025_b | 市场压力倍数、单仓封顶与 FX 保证金

承接 [M5_HSB2025_a.md](M5_HSB2025_a.md)，覆盖 §4、§5.1、§6.1 和 §6.2。(12091000 review 1)

CB Margin、CB Liquidity Add-on 及可转债专属 FX 敞口字段留待可转债模块处理。

## 1. 市场压力倍数（§4）

人工开关。当触发任一适用指标时，可对total margin启用压力倍数。设 $(h_t)$ 为 HSB 已启用且尚未解除压力倍数的状态（是为 1，否为 0），则 $(k_t=1+0.50h_t)$。启用后，须所有适用指标**连续 10 个营业日均严格低于**各自阈值才解除。指标等于阈值既不触发启用，也不计入解除所需的连续天数。单日读数不足以判断倍数是否生效。

| 指标 | 适用序列 | 阈值 |
|---|---|---:|
| 股权隐含波动率指数 | VIX、VFTSE 或 VSTOXX、VHSI、VNKY | 40% |
| CDS 利差 | iTraxx Europe、CDX NA IG | 140 bp |
| 外汇隐含波动率 | BRL、JPY、KRW、TRY、ZAR 各自对 USD 的 1 个月 ATM 隐含波动率 | 25% |


$$
M_{\mathrm{base}}^{\mathrm{stress}}
=k_t\bigl(M_{\mathrm{neutral}}+M_{\mathrm{directional}}+M_{\mathrm{FI,base}}\bigr).
$$

- 1.5X Market Stress Multiplier in applied to the Market Neutral Margin, Directional Margin, Fixed Income Base Margin only, and DO NOT apply to any Margin Add-ons. (p20, 12091000 review)

---

$(M_{\mathrm{FI,base}})$ 为固定收益基础保证金(来自HSB独有的CB可转债策略)，纯股权试算中为零。倍数直接作用于上述三项基础保证金。各附加项和 §6 的外汇保证金无需直接乘以 \(k_t\)。启用时增加的是上述合计基础保证金的 **50%**。

## 2. 单仓股权保证金封顶（§5.1）

沿用 §2.1 的分摊机制，将各项目分摊到仓位。设 $(N_i,D_i)$ 为仓位 $(i)$ 分摊到的压力调整前中性及方向保证金，$(A_i)$ 为该仓位适用的 §2.4–§2.8 附加项之和（行业集中度、国家集中度、波动率、发行人集中度、流动性）。令 $(P_i^{\mathrm{cap}})$ 为 §5.1 所称的该仓位 Market Value，取非负金额：

$$
M_{i,\mathrm{eq}}^{\mathrm{precap}}=k_t(N_i+D_i)+A_i,
\qquad
M_{i,\mathrm{eq}}^{\mathrm{cap}}
=\min\{M_{i,\mathrm{eq}}^{\mathrm{precap}},\,1.00\,P_i^{\mathrm{cap}}\}.
$$

- **封顶以单仓为单位，在压力调整及股权附加项计入后应用。** 股权期权不适用该上限。已设定 case-by-case 保证金的仓位按个别约定处理。
- **§6 的 FX 保证金另加。** 应归属的外汇保证金不占单仓股权封顶额度。若股权应计额为 110、上限基数为 100，另有 5 的 FX 保证金，则合计为 \(100+5=105\)。
- §2.1 使用 Position GMV 描述上限计算，§5.1 使用 Position Market Value。这里保留 §5.1 的封顶基数名称。两者在具体产品映射中如有差异，须确认合同口径。

## 3. 基础 FX 保证金（§6.1）

对每一种非基准币种 $(c)$ 单独汇总。各金额先按 §1.5 的即期汇率折为基准币种。令 $(C_c)$ 为现金余额，$(S_c)$ 为合成现金余额（如股权互换相关余额），$(F_c)$ 为净 FX 名义敞口，$(D_c^{\mathrm{FX}})$ 为该币种下适用仓位的 DV 项，$(O_c)$ 为该币种普通股权或股指期权的 MTM。现金、合成现金、净 FX 名义敞口及期权 MTM 均按对应敞口的方向输入。

DV,Directional Value 是整个组合或指定子组合内 LMV 与 SMV 之差。§6.1 采用以币种 $(c)$ 计价的适用仓位作为指定子组合。执行口径为 $(D_c^{\mathrm{FX}}=\mathrm{LMV}_c-\mathrm{SMV}_c)$，其中 $(\mathrm{SMV}_c)$ 以空头市值的非负金额表示。该差值保留多空方向，待同币种的各项敞口相加后统一取绝对值。此处的符号处理依据 §6.1 的外层绝对值公式 (p22)。

- 计算Net Currency Position:

$$
X_c=\left|C_c+S_c+F_c+D_c^{\mathrm{FX}}+O_c\right|,
\qquad
M_{c,\mathrm{FX}}^{\mathrm{base}}=X_c\,r_{c,\mathrm{FX}}.
$$

$(X_c)$ 为 Net Currency Position。抵销在同一币种的括号内进行。不同币种分别取绝对值、计提并加总，CNY 与 CNH 分开计算。基准币种优先适用 0% 档，例如 USD 仅在基准币种为其他币种时才适用 3%。

| Group | 币种 | 基础 FX 费率 |
|---|---|---:|
| 0 | 基准币种 | 0% |
| 1 | USD, EUR, CHF, GBP, JPY | 3.00% |
| 2 | CNY, CNH, HKD, INR, SGD | 3.50% |
| 3 | AUD, DKK, CAD, MXN, NOK, NZD, RUB, SEK | 5.00% |
| 4 | AED, CLP, CZK, IDR, ILS, KWD, MYR, OMR, PHP, QAR, SAR, THB, TWD | 7.00% |
| 5 | BRL, HUF, KRW, PLN, TRY, ZAR | 8.00% |
| 6 | ARS, COP, EGP, PEN, RON | 10.50% |
| 7 | BHD, JOD, KZT, MAD, TND, VND | 14.00% |
| — | 其他币种 | Case by case |

## 4. FX 流动性附加项（§6.2）

令 $(T_c)$ 为流动性阈值，$(r_{c,\mathrm{liq}})$ 为流动性费率。阈值表以 USD 百万列示，$(X_c)$ 与 $(T_c)$ 必须以同一币种比较,非USD币种阈值按照excel中的即期汇率换算。暂不考虑基准货币不为USD的情况（12091100 Review 1）。

$$
\mathrm{FXLV}_c=\frac{X_c}{T_c},
\qquad
M_{c,\mathrm{FX}}^{\mathrm{liq}}
=X_c\left[\frac{X_c}{T_c}-1\right]_+r_{c,\mathrm{liq}}
=\frac{X_c}{T_c}[X_c-T_c]_+r_{c,\mathrm{liq}}.
$$

$(X_c\le T_c)$ 时附加项为零。超限时，超额 $([X_c-T_c]_+)$ 须再乘以清算量比率 $(X_c/T_c)$ 与费率。

| Group | 币种 | 阈值（USD 百万） | 流动性费率 |
|---|---|---:|---:|
| 0 | 基准币种 | — | 0% |
| 1a | USD, EUR | 5,000 | 0.50% |
| 1b | GBP, JPY | 3,000 | 0.50% |
| 1c | CHF | 2,000 | 0.50% |
| 2a | HKD | 1,000 | 0.50% |
| 2b | SGD | 750 | 0.50% |
| 2c | CNY, CNH, INR | 300 | 0.50% |
| 3a | AUD, CAD | 2,000 | 0.50% |
| 3b | DKK, MXN, NOK, NZD, RUB, SEK | 500 | 0.50% |
| 4 | AED, CLP, CZK, IDR, ILS, KWD, MYR, OMR, PHP, QAR, SAR, THB, TWD | 100 | 0.50% |
| 5a | BRL, KRW, TRY | 500 | 1.00% |
| 5b | PLN, ZAR | 300 | 1.00% |
| 5c | HUF | 200 | 1.00% |
| 6 | ARS, COP, EGP, PEN, RON | 50 | 0.75% |
| 7 | BHD, JOD, KZT, MAD, TND, VND | 50 | 1.00% |
| — | 其他币种 | Case by case | Case by case |

以 USD 为基准，若 HKD 的 \(X_c\) 为 **USD 1,200m 等值**，则基础 FX 保证金为 \(1{,}200\times3.50\%=42\) 百万美元，流动性附加项为 \(1{,}200\times(1.20-1)\times0.50\%=1.2\) 百万美元，合计 **USD 43.2m**。

## 5. 汇总与待确认口径

对于本文件覆盖的普通股权仓位及 FX addon，计算顺序为股权基础保证金施加压力倍数，逐仓合并股权附加项并封顶，再加全组合 FX 保证金：

$$
M_{\mathrm{eq+FX}}
=\sum_i M_{i,\mathrm{eq}}^{\mathrm{req}}
+\sum_{c\ne\mathrm{Base}}\bigl(M_{c,\mathrm{FX}}^{\mathrm{base}}+M_{c,\mathrm{FX}}^{\mathrm{liq}}\bigr).
$$

其中 $(M_{i,\mathrm{eq}}^{\mathrm{req}})$ 为适用的单仓股权应计额，常规仓位取封顶值，例外仓位按对应规则取值。其他适用的计提路径按 §1.4 另行汇总。若按 §2.1 把 FX Margin 分摊回仓位和余额，分摊仅用于归属，汇总时按币种计提或按分摊结果择一加总。

| 待确认 | 本文处理 |
|---|---|
| §2.7 的 Issuer Baseline Margin 是否使用压力调整后的中性和方向保证金 | §4 只明确限制倍数的直接适用范围。暂将发行人附加项作为独立输入，是否通过计算基数间接受压力倍数影响待确认 |
| 股权期权、case-by-case 及封顶基数的产品映射 | 期权和个别约定按适用规则输入。Position Market Value 与 GMV 的映射待产品定义确认 |
