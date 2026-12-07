# 第 4 轮：上涨趋势中的回踩确认

[实验报告](ITERATION04_REPORT.md)｜[事前协议](ITERATION04_PROTOCOL.md)｜[聚合结果](results/iteration04_summary.csv)。此分支未通过升版，V4 规则未改变。

从公开仓库根目录执行（Python ≥3.10、仅标准库；工作目录应有 v0.1.0 的 backtest.py，如不在根目录，用 ASTAR_V4 指定）：

```sh
python fetch_data.py
python experiments/iteration-04/fetch_transfer04.py --out private-data/iteration-04
python -m unittest discover -s experiments/iteration-04/tests -v
python experiments/iteration-04/iteration04.py --data private-data --transfer private-data/iteration-04 --out private-data/iteration-04/reproduced
```

仅发布文档、代码及以上聚合指标。策略研究范围仅择时，不包含行业/标的筛选、高频或券商执行。若源日期、原始行情或公司行动输入有差异，先查证并另存结果，不覆写这次冻结。
