# A股趋势择时 Skill
只做用户已经选好标的之后的择时。v0.1.0 把 V4 冻结为可复现的研究基线，验证后保留，不追求历史最高收益，也没有券商接口或自动下单功能。

- [Skill](SKILL.md)｜[正式规则](references/rules.md)｜[报告及局限](REPORT.md)｜[迭代标准](references/release.md)
- [净值曲线](results/equity.png)｜[分段聚合结果](results/summary.csv)

## 迭代记录

- [第 2 轮](experiments/iteration-02/ITERATION02_REPORT.md)：卖出后的再入场、突破确认、延迟普通退出。
- [第 3 轮](experiments/iteration-03/ITERATION03_REPORT.md)：用沪深300和创业板 ETF 检验跨标的适用范围。
- [第 4 轮](experiments/iteration-04/ITERATION04_REPORT.md)：检验上涨趋势中的回踩买点。
- [第 5 轮](experiments/iteration-05/ITERATION05_REPORT.md)：对比固定回踩事件与滚动换低点。
- [第 6 轮](experiments/iteration-06/ITERATION06_REPORT.md)：独立检验深回踩恢复和无明显回踩的再加速。

实验档案不代表现行交易规则。只有通过独立验证及发布闸门的规则变更才会更新 Skill。

## 复现
Python ≥3.10，核心无第三方依赖：

```sh
python -m unittest discover -s tests -v
python fetch_data.py
python backtest.py
```

源文件在被忽略的 `private-data/`，引用源行情供应商须遵守条款。四个核心聚合期和参数结果在 `results/`；不发布原始报价或逐日精确净值。数据截止和历史修订风险见报告。画图脚本生成约两位精度的月末 SVG，发布采用低分辨率 PNG。
