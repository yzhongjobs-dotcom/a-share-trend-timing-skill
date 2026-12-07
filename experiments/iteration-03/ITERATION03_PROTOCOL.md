# 第 3 轮事前协议：再入场确认和跨标的迁移

在读取 510300/159915 的策略输出前冻结本协议。主样本科创50与前两轮已见；二者仅是**本轮首见的迁移检验标的**，都非未来未见实盘。行业选择不进入策略。迭代 02 的 R 快速重入，4 次触发中只有 1 次 10 日相对增益为正，2026 年 6 月盈利、2025 年 10 月失败。假设短记忆过度追逐弱反弹，改检验更强的中期趋势条件，而不是对两笔历史样本选参数。另一独立假设是去掉成交额依赖，使用简单的价格趋势可降低市场间口径漂移。

## 候选与工作定义

- 现行 V4：原封不动，包括快反与统一趋势退出，硬/软不分仓。
- N：V4 原分支减去快反；基础突破、持有、退出均不变。检验去掉依赖金额和急速确认的路径是否牺牲少量收益换取迁移稳定。
- L：V4 加**限定再入场**，仅上一笔已执行盈利趋势退场（趋势状态至少 10 交易日）后 3–30 个交易日内、空仓且 V4 无其他入场时。收盘 **超过过去 30 天最高收盘、突破距离 ≥0.25×ATR14、在走升的 SMA60 之上**（SMA60 与五个交易日前比较），T+1 开盘尝试。ATR 量纲归一化使候选适用于不同价格尺度。重入后用原 V4 趋势退出。新成交消耗旧锚点。信用、量价其他规则均不变。
- C：以正好同样的 30 收盘高点、0.25×ATR14、SMA60 趋势门槛**替代整个买入端**（无快反或额外重入状态），统一原 V4 趋势退出。简单参照，不声称只改一个底层变量。
- L/C 的中心参数事前固定。仅扰动：长高点 25/35；L 窗口上限 25/35；突破缓冲 0/0.5 ATR；不从扰动中选版本。不组合或增加候选。

## 证据与门槛

- 2021-03-01 至 2026-12-04；开发截至 2022，检查 2023–24，后段 2025–26，各段从现金开始。只用早期数据的原定综合分选择至多一个挑战者，现行 V4 仍是候选。锁定后才做后段、年度及迁移重放。主要模拟同一 V4 引擎对齐复核。
- 迁移标的预先指定：510300（宽基沪深300）和 159915（创业板），**用自己 ETF 的日线发信号并模拟次日开盘成交**。不把本轮结果用于选参数；通过客户端/供应商校验日期、OHLC、付息/除权档口和适用规则，无法复核的数据如实降级。其他指数和跨资产收益仅实验。两产品股市风险仍相关，不能声称完全独立。同一 ETF 的现成回溯复权数据存在历史版本风险，价格结构可核验但不能声称逐日真实数据版本。量价口径不一致、除权当日无法确定精确成交限制时，报告保守延期、排除日数及是否影响交易。
- 必看收益、最大回撤、年化换手、主升腿中部暴露、前两笔占总正收益的比重，检查 10/25/50 bp 和额外延迟一个开盘的结果。单独显示 2025、2026；同时以事先设定的60交易日收益 ±10% 分层（前一日可得，只用于诊断），避免把高波动样本表象当因果规律。
- 晋级历史观察候选（不直接替换为实盘）：若开发分未挑中直接不晋级；主样本后段累计不低于 V4 超过 2pp，且回撤改善 ≥1pp 或主升段中部暴露改善 ≥5pp 且回撤不恶化超过 1pp；2025、2026 不得任一年相对落后 >3pp，且至少一年改善；主样本 25bp 与额外开盘均不能相对落后 >2pp；两个迁移后段都不能使回撤恶化超 2pp、收益低超 5pp，并至少一地降低回撤 ≥1pp 且不损失收益超 2pp；主窗口必须有足够信号，若改善由一笔或仅由参数邻域某一点支撑则不晋级。
- 过历史门槛也只是可继续并行观察。独立未来纸面样本、历史口径漂移和真实执行成本证据到足量后才讨论策略升版。失败均保留原因和可复现实验，不倒回同一段继续筛选。

### Numeric sample and robustness floors
- Each candidate considered for promotion requires ≥10 completed round trips in primary full sample, ≥5 in primary late sample, and ≥5 in each transfer late sample. In each asset's late sample, at least 30 sessions in each of up/flat/down when classifying by preceding 60-session close return (strictly >+10%, strictly <−10%, otherwise neutral). These bands are risk diagnostics, not candidate inputs. If this fails, label insufficient coverage irrespective of returns.
- Top-two profitable-trade log contribution / all profitable-trade log contributions must be ≤80% in primary full and late windows, and no more than 10 percentage points higher than V4 in each. Remain non-promoted if outcomes depend on a particular parameter: at least two-thirds of preregistered one-at-a-time neighbors must remain within 5pp return and 3pp max drawdown of late V4. N and V4 have no new tunable parameter; validate shared exit ATR multiplier 0.75/1.25 (same pressure for both, never select).
- Additionally include fixed buy-and-hold and single SMA30 as comparators in both transfer ETFs, reported separately with return, drawdown, turnover and capture. They are diagnostics, not new candidates. No gate pools returns across instruments or labels directional-capture exposure as direct return.
