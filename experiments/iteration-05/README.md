# 第 5 轮：事件锚定回踩

[报告](ITERATION05_REPORT.md)｜[冻结协议](ITERATION05_PROTOCOL.md)｜[聚合证据](results/iteration05_summary.csv)。机制修复不等于提升策略，V4 保留原状；这是历史研究，不执行交易。

从包含冻结 v0.1.0 的 `backtest.py` 与 `experiments/iteration-04` 的公开仓库根目录运行（Python 3.10+，标准库）：

```sh
python fetch_data.py
python experiments/iteration-04/fetch_transfer04.py --out private-data/iteration-04
python -m unittest discover -s experiments/iteration-05/tests -v
python experiments/iteration-05/iteration05.py --data private-data --transfer private-data/iteration-04 --out private-data/iteration-05/reproduced
```

独立运行时用 `ASTAR_V4` 指向初版根，`ASTAR_ITER04` 指向第 4 轮资料目录。默认使用 04 冻结结果做数值重复检查，必要时用 `--reference` 指定已归档的相同文件。两只旧迁移标的必须自行从供应商获取；没有源数据时输出会标明未核验迁移。不要公开原始行情、私人账户信息、精确逐日净值或订单价格。
