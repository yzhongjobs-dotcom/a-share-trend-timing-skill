# 第 2 轮策略研究（非现行规则）

阅读 [报告](ITERATION02_REPORT.md) 和 [事前实验协议](ITERATION02_PROTOCOL.md)。三种候选未达到升级门槛；V4 保留。公开内容仅代码、文档和聚合指标，不包含账户数据或原始行情。

从包含初版 `backtest.py` 的公开仓库根目录执行以下命令（Python ≥3.10，只用标准库）：

```sh
python fetch_data.py
python experiments/iteration-02/fetch_companion.py --baseline . --out private-data/iteration-02
python -m unittest discover -s experiments/iteration-02/tests -v
python experiments/iteration-02/iteration.py --data private-data --companion private-data/iteration-02 --out private-data/iteration-02/reproduced
```

独立下载目录时，先设置 `ASTAR_V4` 到冻结 v0.1.0 仓库根目录，并令 `--baseline` 指向同一目录。脚本验证冻结回测文件 SHA-256、主数据和伴随数据清单；各期间逐项断言未改策略的回放与原引擎一致。伴随数据缺失会明确记录，不抓任何券商数据、不提交订单。
